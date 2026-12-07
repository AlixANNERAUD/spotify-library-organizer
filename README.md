# rangement-spotify

Un script qui range les titres likés Spotify dans des playlists par saison et par genre.

Spotify propose 50 façons de créer une playlist et zéro façon de la ranger. Ce script comble le trou, à coups de requêtes internes.

## Fonctionnement

La commande `trier` fait ces opérations pour chaque titre liké qui n'est pas encore dans la playlist `Titres likés` :

1. Elle ajoute le titre à la playlist `Titres likés`. Cette playlist est une copie des titres likés. Elle permet de télécharger les titres likés sur une Apple Watch. Elle sert aussi de mémoire : un titre qui est dans cette copie est déjà traité.
2. Elle ajoute le titre à la playlist de sa saison, par exemple `📅 2026 T4` pour octobre à décembre 2026. Si la playlist n'existe pas, le script la crée en tête du dossier `📅 Saisons`.
3. Elle cherche le genre de l'artiste principal dans `artistes.json`. Si elle trouve un genre, elle ajoute le titre à la playlist de ce genre. Sinon, elle ajoute le titre à `📥 À trier`.
4. Elle retire de `📥 À trier` les titres qui sont déjà dans une playlist de genre.

Un artiste peut faire plusieurs genres. `artistes.json` donne donc, pour chaque artiste, le nombre de titres par genre. Le script choisit un genre seulement si ce genre représente au moins 80 % des titres de l'artiste (`minimum_share`). Sinon, le titre va dans `📥 À trier`, et c'est toi qui choisis.

La commande `apprendre` reconstruit `artistes.json` à partir du contenu actuel des playlists de genre. Quand tu ranges un titre à la main, lance `apprendre` pour que le script s'en souvienne.

## Prérequis

- Python 3.9 ou plus récent. Le script utilise seulement la bibliothèque standard.
- `curl`.
- Optionnel : [mise](https://mise.jdx.dev) et [uv](https://docs.astral.sh/uv/). `mise install` installe Python et uv. Les tâches `mise run simulation`, `mise run trier` et `mise run apprendre` remplacent les commandes ci-dessous.
- Les playlists de `configuration.json` doivent exister dans ta bibliothèque, sauf les playlists de saison et `📥 À trier`, que le script crée.

## Utilisation

1. Ouvre https://open.spotify.com et connecte-toi.
2. Ouvre les outils de développement (F12), onglet Réseau.
3. Ouvre une playlist. Clique avec le bouton droit sur une requête vers `api-partner.spotify.com/pathfinder`, puis choisis « Copier en tant que cURL ».
4. Colle le texte dans le fichier `requete.txt`, à côté du script.
5. Vérifie ce que le script va faire :

   ```sh
   python3 ranger.py trier --simulation
   ```

6. Applique les changements :

   ```sh
   python3 ranger.py trier
   ```

7. Après un rangement à la main dans les playlists de genre :

   ```sh
   python3 ranger.py apprendre
   ```

Le fichier `requete.txt` contient un jeton d'accès à ton compte. Git l'ignore (`.gitignore`). Ne le partage pas. Le jeton expire au bout d'environ une heure.

## Configuration

`configuration.json` contient :

| Clé | Rôle |
|---|---|
| `application_version` | Version du lecteur web envoyée dans l'en-tête `spotify-app-version`. |
| `liked_songs_copy` | Nom de la copie des titres likés. |
| `to_sort_playlist` | Nom de la playlist des titres sans genre. |
| `seasons_folder` | Nom du dossier des playlists de saison. |
| `season_name` | Modèle de nom des playlists de saison. `{year}` et `{quarter}` sont remplacés. |
| `genres_folder` | Nom du dossier des playlists de genre. |
| `minimum_tracks` | Nombre minimum de titres connus d'un artiste pour choisir un genre. |
| `minimum_share` | Part minimum du genre principal d'un artiste, entre 0 et 1. |
| `genres` | Correspondance entre une clé de genre et le nom de sa playlist. |

## Limites

- Le script utilise l'API privée du lecteur web, pas l'API publique de Spotify. L'API publique applique une limite de débit très basse au jeton du lecteur web. L'API privée peut changer sans préavis.
- Les requêtes `pathfinder` utilisent des empreintes de requêtes enregistrées (`sha256Hash`). Quand Spotify met à jour le lecteur web, une empreinte peut devenir invalide. Le script affiche alors une erreur. Copie la nouvelle empreinte depuis une requête du navigateur avec le même `operationName`, et remplace-la dans `ranger.py`.
- Le genre dépend seulement de l'artiste principal. Un featuring ne change pas le genre.
- La première version de `artistes.json` vient d'un classement titre par titre de la bibliothèque d'origine. Ce n'est pas la classification de Spotify.
