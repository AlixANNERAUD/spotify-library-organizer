#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Sort new Spotify liked songs into season and genre playlists.

The script uses the private API of the Spotify web player, because the
public Web API applies a low rate limit to the web player token. The
authentication comes from a request that you copy from the browser as
cURL. See README.md.

Only the Python standard library is necessary.
"""

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.parse
from collections import Counter
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent
PATHFINDER_URL = "https://api-partner.spotify.com/pathfinder/v2/query"
PLAYLIST_URL = "https://spclient.wg.spotify.com/playlist/v2"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64; rv:161.0) Gecko/20100101 Firefox/161.0"

# Persisted query hashes of the web player. Spotify can change them when it
# updates the web player. If a query fails, copy the new hash from a request
# with the same operationName in the browser network tab.
QUERY_LIBRARY = ("libraryV3", "83c39c86ce0bd2f045ba068154ef1bf7a75483951fa1c7f1bf28a77b9540f38c")
QUERY_LIKED_SONGS = ("fetchLibraryTracks", "8474ec383b530ce3e54611fca2d8e3da57ef5612877838b8dbf00bd9fc692dfb")
QUERY_PLAYLIST = ("fetchPlaylist", "19ff1327c29e99c208c86d7a9d8f1929cfdf3d3202a0ff4253c821f1901aa94d")


class Client:
    """Send authenticated requests to the web player API."""

    def __init__(self, request_text, application_version):
        self.authorization = _header(request_text, "authorization")
        self.client_token = _header(request_text, "client-token")
        self.application_version = application_version
        if not self.authorization or not self.client_token:
            sys.exit("The request must contain the 'authorization' and 'client-token' headers.")

    def call(self, method, url, body=None):
        command = [
            "curl", "--silent", "--compressed", "--request", method, url,
            "--write-out", "\n%{http_code}",
            "--header", f"User-Agent: {USER_AGENT}",
            "--header", "Accept: application/json",
            "--header", "Content-Type: application/json;charset=UTF-8",
            "--header", "app-platform: WebPlayer",
            "--header", f"spotify-app-version: {self.application_version}",
            "--header", f"client-token: {self.client_token}",
            "--header", f"authorization: {self.authorization}",
            "--header", "Origin: https://open.spotify.com",
            "--header", "Referer: https://open.spotify.com/",
        ]
        if body is not None:
            command += ["--data-raw", json.dumps(body)]
        # Spotify sometimes answers with a temporary server error (5xx) or a rate limit (429).
        # Retry these up to 4 times, with a longer wait each time.
        for attempt in range(5):
            output = subprocess.run(command, capture_output=True, check=True).stdout.decode("utf-8", "replace")
            text, _, status = output.rpartition("\n")
            if status != "429" and not status.startswith("5"):
                break
            time.sleep(2 ** attempt)
        if status == "401":
            sys.exit("The token has expired. Copy a new request from the web player.")
        if status != "200":
            sys.exit(f"{method} {url} failed with HTTP status {status}: {text[:300]}")
        return json.loads(text) if text else None

    def query(self, operation, variables):
        name, sha256 = operation
        body = {
            "variables": variables,
            "operationName": name,
            "extensions": {"persistedQuery": {"version": 1, "sha256Hash": sha256}},
        }
        response = self.call("POST", PATHFINDER_URL, body)
        if response.get("errors"):
            sys.exit(f"Query {name} failed: {response['errors']}. The hash can be outdated.")
        return response["data"]

    def playlist_changes(self, path, operations, base_revision=None):
        body = {
            "deltas": [{"ops": operations, "info": {"source": {"client": 5}}}],
            "wantResultingRevisions": False,
            "wantSyncResult": False,
            "nonces": [],
        }
        if base_revision:
            body["baseRevision"] = base_revision
        return self.call("POST", f"{PLAYLIST_URL}/{path}/changes", body)


def _header(request_text, name):
    match = re.search(rf"['\"]{name}:\s*([^'\"]+)['\"]", request_text, re.IGNORECASE)
    return match.group(1).strip() if match else None


def _item(uri, timestamp):
    return {"uri": uri, "attributes": {"timestamp": str(timestamp), "formatAttributes": [], "availableSignals": []}}


class Library:
    """Read and change the playlists of the user."""

    def __init__(self, client, user, simulation):
        self.client = client
        self.user = user
        self.simulation = simulation
        self.rootlist = None
        self.names = {}
        self.refresh()

    def refresh(self):
        self.rootlist = self.client.call(
            "GET", f"{PLAYLIST_URL}/user/{self.user}/rootlist?decorate=revision,attributes&from=0&length=2000")
        contents = self.rootlist["contents"]
        self.names = {}
        for item, metadata in zip(contents["items"], contents.get("metaItems", [])):
            name = (metadata or {}).get("attributes", {}).get("name")
            if name and item["uri"].startswith("spotify:playlist:"):
                self.names.setdefault(name, item["uri"])

    def playlist(self, name):
        return self.names.get(name)

    def tracks(self, uri):
        result, offset = [], 0
        while True:
            data = self.client.query(QUERY_PLAYLIST, {"uri": uri, "offset": offset, "limit": 100,
                                                      "enableWatchFeedEntrypoint": False})
            content = data["playlistV2"]["content"]
            for entry in content["items"]:
                data = (entry.get("itemV2") or {}).get("data") or {}
                if data.get("uri"):
                    artists = (data.get("artists") or {}).get("items", [])
                    result.append({"uri": data["uri"], "artists": [artist["profile"]["name"] for artist in artists]})
            offset += 100
            if offset >= content["totalCount"]:
                return result

    def add(self, uri, tracks):
        if self.simulation or not tracks:
            return
        identifier = uri.split(":")[-1]
        now = int(time.time() * 1000)
        for start in range(0, len(tracks), 100):
            operation = {"kind": 2, "add": {"items": [_item(track, now) for track in tracks[start:start + 100]],
                                            "addFirst": False, "addLast": True}}
            self.client.playlist_changes(f"playlist/{identifier}", [operation])

    def remove(self, uri, tracks):
        if self.simulation or not tracks:
            return
        identifier = uri.split(":")[-1]
        for start in range(0, len(tracks), 100):
            operation = {"kind": 3, "rem": {"items": [{"uri": track} for track in tracks[start:start + 100]],
                                            "itemsAsKey": True}}
            self.client.playlist_changes(f"playlist/{identifier}", [operation])

    def create_in_folder(self, name, folder_name):
        """Create a playlist and put it first in the folder, or at the top of the library."""
        if self.simulation:
            uri = f"spotify:playlist:simulation-{len(self.names)}"
            self.names[name] = uri
            return uri
        operation = {"kind": 6, "updateListAttributes": {"newAttributes": {
            "values": {"name": name, "formatAttributes": [], "pictureSize": []}, "noValue": []}}}
        uri = self.client.call("POST", f"{PLAYLIST_URL}/playlist", {"ops": [operation]})["uri"]
        index = 0
        prefix = "spotify:start-group:"
        encoded = urllib.parse.quote_plus(folder_name)
        for position, item in enumerate(self.rootlist["contents"]["items"]):
            if item["uri"].startswith(prefix) and item["uri"].endswith(":" + encoded):
                index = position + 1
                break
        add = {"kind": 2, "add": {"fromIndex": index, "items": [_item(uri, int(time.time() * 1000))]}}
        self.client.playlist_changes(f"user/{self.user}/rootlist", [add], self.rootlist["revision"])
        self.refresh()
        return uri


def find_user(client):
    """Return the user name from a folder or an owned playlist of the library."""
    data = client.query(QUERY_LIBRARY, {
        "order": None, "textFilter": "", "features": ["LIKED_SONGS"], "limit": 50, "offset": 0,
        "flatten": True, "expandedFolders": [], "folderUri": None, "includeFoldersWhenFlattening": True})
    for entry in data["me"]["libraryV3"]["items"]:
        match = re.match(r"spotify:user:([^:]+):folder:", entry["item"].get("_uri", ""))
        if match:
            return match.group(1)
        item = entry["item"].get("data", {})
        if item.get("currentUserCapabilities", {}).get("canEditItems"):
            owner = (item.get("ownerV2") or {}).get("data", {}).get("username")
            if owner:
                return owner
    sys.exit("Cannot find the user name. Give it with --user.")


def liked_songs(client):
    result, offset = [], 0
    while True:
        page = client.query(QUERY_LIKED_SONGS, {"offset": offset, "limit": 50})["me"]["library"]["tracks"]
        for entry in page["items"]:
            data = entry["track"]["data"]
            artists = (data.get("artists") or data["albumOfTrack"]["artists"])["items"]
            result.append({
                "uri": entry["track"]["_uri"],
                "name": data.get("name"),
                "artists": [artist["profile"]["name"] for artist in artists],
                "added": entry["addedAt"]["isoString"],
            })
        offset += 50
        if not page["items"] or offset >= page.get("totalCount", 0):
            return sorted(result, key=lambda track: track["added"])


BASE62 = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def release_year(client, uri):
    """Return the release year of the album of a track, or None.

    The library queries do not contain the release date, so this function reads the
    track metadata endpoint. A compilation or a remaster gives the year of that album,
    not the year of the original song.
    """
    number = 0
    for character in uri.split(":")[-1]:
        number = number * 62 + BASE62.index(character)
    metadata = client.call("GET", f"https://spclient.wg.spotify.com/metadata/4/track/{number:032x}?market=from_token")
    return ((metadata or {}).get("album", {}).get("date") or {}).get("year")


def season_name(configuration, added):
    """Return the name of the season playlist for a song liked at the date 'added'.

    Seasons are meteorological: winter is December to February, spring is March to May,
    summer is June to August and autumn is September to November. December belongs to the
    winter that continues in the next year.
    """
    year, month = int(added[:4]), int(added[5:7])
    names = configuration["season_names"]
    if month == 12:
        return names["winter"].format(start_year=year, end_year=year + 1, end_year_short=f"{(year + 1) % 100:02d}")
    if month <= 2:
        return names["winter"].format(start_year=year - 1, end_year=year, end_year_short=f"{year % 100:02d}")
    season = "spring" if month <= 5 else "summer" if month <= 8 else "autumn"
    return names[season].format(year=year)


def _dominant(counts, configuration):
    genre, count = max(counts.items(), key=lambda pair: pair[1])
    total = sum(counts.values())
    if total < configuration["minimum_tracks"] or count / total < configuration["minimum_share"]:
        return None
    return genre


def genre_of(artists_table, configuration, track):
    """Return the genre of the main artist, or None if the artist is unknown or has several genres.

    If no genre has enough of the artist's tracks, the counts of each genre in
    'genre_fallbacks' are added to its parent genre and the test runs again. For example,
    an artist with half 'house_tropical' and half 'house' tracks gives 'house'.
    The result is then adjusted to the release year of the track with 'era_splits'.
    """
    if not track["artists"]:
        return None
    counts = artists_table.get(track["artists"][0])
    if not counts:
        return None
    genre = _dominant(counts, configuration)
    if genre is None:
        merged = Counter()
        for key, count in counts.items():
            merged[configuration.get("genre_fallbacks", {}).get(key, key)] += count
        genre = _dominant(merged, configuration)
    year = track.get("release_year")
    for base, split in configuration.get("era_splits", {}).items():
        if genre in (base, split["genre"]) and year:
            genre = split["genre"] if year < split["before_year"] else base
    return genre


def command_sort(library, configuration, arguments):
    artists_table = json.loads((DIRECTORY / "artists.json").read_text(encoding="utf-8"))
    copy_uri = library.playlist(configuration["liked_songs_copy"])
    if not copy_uri:
        sys.exit(f"Playlist '{configuration['liked_songs_copy']}' not found.")
    processed = {track["uri"] for track in library.tracks(copy_uri)}
    new_tracks = [track for track in liked_songs(library.client) if track["uri"] not in processed]
    print(f"{len(new_tracks)} new liked songs.")

    targets = {}

    def target(name, folder):
        if name not in targets:
            uri = library.playlist(name)
            if not uri:
                print(f"Create playlist '{name}'.")
                uri = library.create_in_folder(name, folder)
            targets[name] = {"uri": uri, "tracks": []}
        return targets[name]

    to_sort = configuration["to_sort_playlist"]
    for track in new_tracks:
        if configuration.get("era_splits"):
            track["release_year"] = release_year(library.client, track["uri"])
        target(configuration["liked_songs_copy"], "")["tracks"].append(track["uri"])
        target(season_name(configuration, track["added"]), configuration["seasons_folder"])["tracks"].append(track["uri"])
        genre = genre_of(artists_table, configuration, track)
        playlist = configuration["genres"].get(genre) if genre else None
        if playlist:
            target(playlist, configuration["genres_folder"])["tracks"].append(track["uri"])
        else:
            target(to_sort, "")["tracks"].append(track["uri"])
        # An artist playlist receives the song only if the playlist already exists.
        # The script never creates artist playlists: you decide which artists get one.
        artist_playlists = []
        for artist in track["artists"]:
            name = configuration["artist_playlist_name"].format(artist=artist)
            if library.playlist(name):
                target(name, configuration["artists_folder"])["tracks"].append(track["uri"])
                artist_playlists.append(name)
        destinations = [playlist or to_sort] + artist_playlists
        print(f"  {', '.join(track['artists'])} - {track['name']} -> {', '.join(destinations)}")

    for name, entry in targets.items():
        existing = {track["uri"] for track in library.tracks(entry["uri"])} if not entry["uri"].startswith("spotify:playlist:simulation") else set()
        tracks = [uri for uri in dict.fromkeys(entry["tracks"]) if uri not in existing]
        print(f"{name}: +{len(tracks)}")
        library.add(entry["uri"], tracks)

    clean_to_sort(library, configuration, artists_table)
    if arguments.simulation:
        print("Simulation: no change was written.")


def genre_tracks(library, configuration):
    result = {}
    for genre, name in configuration["genres"].items():
        uri = library.playlist(name)
        if uri:
            result[genre] = (uri, library.tracks(uri))
    return result


def clean_to_sort(library, configuration, artists_table):
    """Empty the to-sort playlist as far as possible.

    Remove the tracks that are already in a genre playlist. Move to their genre playlist
    the tracks whose main artist now has a genre in artists.json, for example after you
    add an artist by hand or run 'learn'.
    """
    uri = library.playlist(configuration["to_sort_playlist"])
    if not uri or uri.startswith("spotify:playlist:simulation"):
        return
    sorted_tracks = {track["uri"] for _, tracks in genre_tracks(library, configuration).values() for track in tracks}
    done, moves = [], {}
    for track in library.tracks(uri):
        if track["uri"] in sorted_tracks:
            done.append(track["uri"])
            continue
        genre = genre_of(artists_table, configuration, track)
        playlist = configuration["genres"].get(genre) if genre else None
        if playlist and library.playlist(playlist):
            moves.setdefault(playlist, []).append(track["uri"])
            done.append(track["uri"])
    for playlist, tracks in moves.items():
        print(f"{configuration['to_sort_playlist']} -> {playlist}: {len(tracks)}")
        library.add(library.playlist(playlist), tracks)
    if done:
        print(f"{configuration['to_sort_playlist']}: -{len(done)}")
        library.remove(uri, done)


def command_learn(library, configuration, arguments):
    """Rebuild artists.json from the current content of the genre playlists."""
    table = {}
    for genre, (_, tracks) in genre_tracks(library, configuration).items():
        for track in tracks:
            if track["uri"].startswith("spotify:track:") and track["artists"]:
                table.setdefault(track["artists"][0], Counter())[genre] += 1
    result = {artist: dict(counts.most_common()) for artist, counts in sorted(table.items(), key=lambda pair: pair[0].lower())}
    print(f"{len(result)} artists.")
    if not arguments.simulation:
        (DIRECTORY / "artists.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["sort", "learn"], nargs="?", default="sort",
                        help="sort: sort the new liked songs (default). learn: rebuild artists.json.")
    parser.add_argument("--request", default=str(DIRECTORY / "request.txt"),
                        help="file that contains a request copied as cURL from open.spotify.com, or '-' for standard input")
    parser.add_argument("--user", help="Spotify user name (found automatically if not given)")
    parser.add_argument("--simulation", action="store_true", help="show the changes without writing them")
    arguments = parser.parse_args()

    configuration = json.loads((DIRECTORY / "configuration.json").read_text(encoding="utf-8"))
    request_text = sys.stdin.read() if arguments.request == "-" else Path(arguments.request).read_text(encoding="utf-8")
    client = Client(request_text, configuration["application_version"])
    user = arguments.user or find_user(client)
    library = Library(client, user, arguments.simulation)
    {"sort": command_sort, "learn": command_learn}[arguments.command](library, configuration, arguments)


if __name__ == "__main__":
    main()
