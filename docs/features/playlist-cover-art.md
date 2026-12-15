---
icon: lucide/image
---

# Playlist cover art

Downtify can save a playlist's own cover next to its [M3U file](m3u-export.md), so media servers and file browsers show the real artwork for the playlist instead of a generic icon.

On by default. Turn it off in **Settings → Downloads & files → Save playlist cover art**.

## Where the file goes

The cover is written with the **same name and in the same folder as the playlist's M3U**, with a `.jpg` extension instead:

```
<downloads>/<playlist-name>/<playlist-name>.m3u
<downloads>/<playlist-name>/<playlist-name>.jpg
```

With *Organize by artist* or *Organize by album* on, tracks are spread across artist folders and the M3U goes to a central `Playlists/` directory (see [File organization](file-organization.md)) — the cover follows it:

```
<downloads>/Playlists/<playlist-name>.m3u
<downloads>/Playlists/<playlist-name>.jpg
```

::: info It needs the M3U
With **Write M3U playlists** off, no cover is saved either: Downtify places the image by the M3U's path, so without one there is nowhere to put it. The setting is hidden while M3U writing is off.
:::

## Sources and resolution

| Source | Resolution |
|--------|-----------|
| **Spotify** | The largest size Spotify has: 1280×1280 for its own playlists and mixes ("Disney Hits", "Chill Mix", "This Is …"), even though their page only lists 640 or 320. Other playlists get the largest size their page offers |
| **YouTube Music** | Always requested at 1200×1200, independently of [Cover art resolution](download-settings.md#cover-art-resolution), which only affects per-track covers |
| **Deezer** | 1200×1200, although Deezer lists 1000 at most |

The services serve JPEG for these URLs even when the original artwork was a PNG, so the file is always saved as `.jpg`. When the bigger size isn't there for a picture, the largest listed one is used.

## When it downloads

**Before the tracks**, in both cases — the folder already looks like the playlist while it fills up, and a media server that scans mid-download finds the artwork rather than a bare folder:

- **A manual playlist download** — once, as soon as the playlist name is resolved, before the first track starts.
- **[Playlist Monitor](playlist-monitor.md)** — on every check, before that check's first track, even when no song is new. When the picture changed on the service, the saved one is replaced; when it didn't, nothing is downloaded again.

Failing to resolve or download the cover (a network error, a playlist with no artwork) is logged and skipped — it never holds up or fails the download itself, and a picture saved earlier stays.

A saved picture is never swapped for a smaller copy of the same picture, for example when the bigger size didn't answer on one check. A new picture on the service replaces the old one whatever its size.

A Spotify playlist without a picture of its own gets a mosaic of its first four albums' covers, and that is what Downtify saves. To show a picture of your own instead, set one for the playlist in Spotify. The next check of the watch replaces the saved mosaic, and Navidrome shows the new picture too.

## Upgrading older pictures

Pictures saved by an older Downtify can be smaller than what the service has now: 300 or 320 pixels where 1280 is there. A watched playlist's picture catches up by itself at its next check. To do them all at once, use **Check covers** or **Upgrade covers**. You find the same buttons in three places: **Settings → Downloads & files**, under **Save playlist cover art**; the **Small playlist and album covers** section of the [Doctor](doctor.md); and the **Start a job** list of the [Maintenance](maintenance.md) page, which always upgrades.

- **Check covers** lists every picture that can be bigger, with its size now and after, and changes nothing. **Upgrade N covers** below the list then does it.
- **Upgrade covers** looks and replaces in one go.

It looks at every watched playlist with a saved picture, and at every album folder in the download folder that has a `cover.jpg`. An album's `cover.jpg` is replaced by the biggest cover inside its songs when that one is bigger, so after [Upgrade library](library-upgrade.md) gave the songs 1200-pixel art, the folder picture follows. Downloads and the library upgrade also do that by themselves from now on. Folders of an [existing music folder](external-library.md) are left alone. The check takes its turn with the other big jobs, and **Stop** ends it between two pictures.

## In the Downtify interface

A playlist that has its own artwork (downloaded with a Spotify or YouTube playlist) shows it everywhere the Library lists playlists — the grid, the playlist page, the sidebar and the player. Playlists without one, and playlists you create in the Library, show a mosaic of up to four distinct track covers: two side by side, three as a tall left tile plus two stacked on the right, four as a 2×2 grid. The same collage is written as `<playlist-name>.jpg` beside a manual playlist's M3U so Navidrome sees it too, and it is rebuilt whenever you add or remove songs.

On a playlist you created, choose **Upload cover** to use your own JPEG, PNG or WebP image (up to 10 MiB). Downtify converts it to the `.jpg` sidecar beside the M3U, and shows it in the Library, on the playlist page and in the player's playlist context. Only the playlist owner and admins can upload or remove it. **Remove cover** restores the generated track mosaic.

## Navidrome

Nothing to configure: Navidrome resolves playlist artwork from a **sidecar image** — a file named after the playlist, in the same folder — which is exactly what Downtify writes. As long as Navidrome's music folder covers your downloads folder, the artwork appears on its next scan, and a replaced picture shows after the scan that follows. A watch whose picture changed asks for that scan, like a check that downloaded songs.

The playlist Downtify makes in Navidrome itself (when Navidrome doesn't import the M3U) has no sidecar, so Navidrome would show a mosaic of its songs' covers. Downtify uploads the saved picture to that playlist instead, again whenever it changes. This needs a Navidrome that takes playlist pictures (0.64 does). On an older one the upload is skipped and noted in the log. See [slskd & Navidrome](slskd-navidrome.md#navidrome).

## Cleanup

Deleting a playlist from the Library page removes its cover along with its M3U and tracks — see [Deleting a playlist](slskd-navidrome.md#deleting-a-playlist).
