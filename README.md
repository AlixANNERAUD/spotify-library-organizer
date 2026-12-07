# spotify-library-organizer

A script that sorts Spotify liked songs into season playlists and genre playlists.

## How it works

The `sort` command does these steps for each liked song that is not yet in the liked songs copy playlist:

1. It adds the song to the liked songs copy (`liked_songs_copy`). This playlist is a copy of the liked songs. It lets you download the liked songs on a device that cannot download the real liked songs, such as an Apple Watch. It is also the memory of the script: a song in this copy is already processed.
2. It adds the song to the playlist of its season, for example `🍂 Automne 2026` for September to November 2026. Seasons are meteorological: winter is December to February, spring is March to May, summer is June to August and autumn is September to November. December belongs to the winter that continues in the next year, for example `❄️ Hiver 2026-27`. If this playlist does not exist, the script creates it at the top of the seasons folder (`seasons_folder`).
3. It looks up the genre of the main artist in `artists.json`. For a genre in `era_splits`, it reads the release year of the album and selects the playlist for that era. A compilation or a remaster gives the year of that album, not the year of the original song. If it finds a genre, it adds the song to the playlist of this genre. If not, it adds the song to the to-sort playlist (`to_sort_playlist`).
4. For each artist of the song, it adds the song to the artist playlist (`artist_playlist_name`), if this playlist exists. The script does not create artist playlists. Create one by hand when you want to follow an artist, and the script fills it from then on.
5. It removes from the to-sort playlist the songs that are already in a genre playlist. It also moves a song from the to-sort playlist to its genre playlist when the main artist now has a genre in `artists.json`. To sort an unknown artist, add it to `artists.json` by hand, for example `"Ravidson": {"latino_reggae": 1}`.

An artist can make songs in several genres. For each artist, `artists.json` therefore gives the number of songs in each genre. The script selects a genre only if this genre has at least 80 % of the songs of the artist (`minimum_share`). If not, the song goes to the to-sort playlist, and you select the genre.

The `learn` command rebuilds `artists.json` from the current content of the genre playlists. After you move songs by hand into genre playlists, run `learn` so that the script uses your decisions.

## Requirements

- Python 3.9 or later. The script uses only the standard library.
- `curl`.
- Optional: [mise](https://mise.jdx.dev) and [uv](https://docs.astral.sh/uv/). `mise install` installs Python and uv. The tasks `mise run simulation`, `mise run sort` and `mise run learn` replace the commands below.
- The playlists in `configuration.json` must exist in your library. The season playlists and the to-sort playlist are an exception: the script creates them.

## Usage

1. Open https://open.spotify.com and log in.
2. Open the developer tools (F12), Network tab.
3. Open a playlist. Right-click a request to `api-partner.spotify.com/pathfinder` and select "Copy as cURL".
4. Paste the text into the file `request.txt`, next to the script.
5. Show what the script will do:

   ```sh
   python3 organize.py sort --simulation
   ```

6. Apply the changes:

   ```sh
   python3 organize.py sort
   ```

7. After you sort songs by hand into the genre playlists:

   ```sh
   python3 organize.py learn
   ```

The file `request.txt` contains an access token for your account. Git ignores it (`.gitignore`). Do not share it. The token expires after approximately one hour.

## Configuration

`configuration.json` contains these keys. The playlist names in the file are the names of the author's library. Change them to match your library.

| Key | Purpose |
|---|---|
| `application_version` | Web player version, sent in the `spotify-app-version` header. |
| `liked_songs_copy` | Name of the liked songs copy playlist. |
| `to_sort_playlist` | Name of the playlist for songs without a genre. |
| `seasons_folder` | Name of the folder for season playlists. |
| `season_names` | Name templates for the four season playlists (`winter`, `spring`, `summer`, `autumn`). The script replaces `{year}` in spring, summer and autumn, and `{start_year}`, `{end_year}` and `{end_year_short}` in winter. |
| `genres_folder` | Name of the folder for genre playlists. |
| `artists_folder` | Name of the folder for artist playlists. |
| `artist_playlist_name` | Name template for artist playlists. The script replaces `{artist}` with the artist name. |
| `minimum_tracks` | Minimum number of known songs of an artist to select a genre. |
| `minimum_share` | Minimum share of the main genre of an artist, from 0 to 1. |
| `genres` | Map from a genre key to the name of its playlist. |
| `genre_fallbacks` | Map from a sub-genre key to its parent genre key. If an artist has no dominant genre, the script adds the sub-genre counts to the parent genre and tries again. Example: an artist with tropical and club house tracks goes to the club house playlist. |
| `era_splits` | Split of a genre by release year. A song of genre `pop_intl` released before `before_year` goes to the genre in `genre`, and the reverse. |

## Limitations

- The script uses the private API of the Spotify web player, not the public Spotify Web API. The public Web API applies a very low rate limit to the web player token. The private API can change without notice.
- The `pathfinder` requests use persisted query hashes (`sha256Hash`). When Spotify updates the web player, a hash can become invalid and the script shows an error. Copy the new hash from a browser request with the same `operationName` and replace it in `organize.py`.
- The genre depends only on the main artist. A featured artist does not change the genre.
- The first version of `artists.json` comes from a song-by-song classification of the author's library. It is not the Spotify genre classification.
