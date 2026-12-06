---
icon: lucide/folders
---

# A Folder for Each User

By default every song goes straight into the music folder (`/downloads`), whoever asked for it. With **Settings → Library → Separate folder for each user** on, each account's downloads are saved in a folder of its own **inside** the music folder instead:

```
/downloads/
├── alice/
│   └── Daft Punk/Discovery/Daft Punk - One More Time.mp3
├── bob/
│   └── Daft Punk/Discovery/Daft Punk - One More Time.mp3
└── Daft Punk/...            ← songs from before stay where they are
```

Another app can then read each person's music apart: a [Navidrome](https://www.navidrome.org/) library per person pointed at `/music/alice`, a phone syncing one folder, a media server with one share per family member. Nothing new to map in Docker: the folders are created under the volume you already mount at `/downloads`.

The setting is off on new and upgraded servers alike, so nothing moves until an admin turns it on.

## How the folders are named

- An account gets its folder the first time it downloads something with the setting on, named after its username (`alice`).
- The name is kept from then on: renaming the account doesn't move its music, so a media server pointed at the folder keeps finding it.
- When a folder of that name already holds something (an artist's folder from before, say), the account id is added: `queen-3`. An empty folder is taken over, so you can create the folders by hand before pointing another app at them.
- Admins see each account's folder in **Settings → Users**, next to its last sign-in.

## What goes where

- Everything an account asks for lands in its folder: searches, links, albums, playlists, and the songs its [Playlist Monitor](playlist-monitor.md) watches bring in.
- The usual layout applies **inside** the folder: organize by artist and album, playlist folders and the file name template work as before (`alice/Road Trip/…` for a playlist folder).
- Downloads nobody asked for (a watch with no owner, the server on its own) still go to the music folder itself.
- A song someone else already has isn't downloaded again: it is linked into the account's folder, with its `.lrc` and the album's `cover.jpg`. It is a hard link when the disk allows one, so it takes no extra space; otherwise it is a copy.
- Soulseek songs are copied into the folder even with **Leave files in the slskd folder** on. Deemix keeps its own folder.
- M3U playlists stay where they were: in `Playlists/`, or in the playlist's own folder.

::: tip Pair it with Each user has their own library
**Each user has their own library** (same section) makes Downtify itself show each person only their songs. With both on, a user sees what is in their folder, plus the songs of the playlists they can open. Without it, everyone still browses the whole library, and the copies in each folder show up once per folder.
:::

## Deleting songs

A song in an account's folder is that account's alone. Its owner (or an admin) can delete it; deleting it leaves everybody else's copy in their own folder. Copies in different folders are not reported as [duplicates](storage-usage.md) either.

## Songs from before

Turning the setting on moves nothing: the songs already in the library stay where they are and keep their owners. Only new downloads go into the folders. To give someone their older songs, move the files into their folder by hand, then press **Settings → Library → Fix paths** so playlists follow them (see [Fix library paths](library-catalog.md#fix-library-paths)).

Turning it off again sends new downloads back to the music folder; the folders and what is in them stay.
