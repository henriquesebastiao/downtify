---
icon: lucide/share-2
---

# slskd & Navidrome

Two optional integrations for self-hosted libraries:

- **[slskd](https://github.com/slskd/slskd)** — download tracks from the Soulseek network through your own slskd server, as an extra audio source next to YouTube Music and YouTube.
- **[Navidrome](https://www.navidrome.org/)** — mirror the playlists you download into Navidrome, so they show up in any Subsonic client.

Both are off by default and configured in **Settings**.

## Audio sources and fallback order

**Settings → Audio source** is an ordered list. Tap a source to add or remove it; with more than one selected, use the arrows to reorder them. Each track tries the sources in that order and stops at the first one that yields audio:

| Source | What it does |
|--------|-------------|
| **YouTube Music** | The default. Searches YouTube Music, falling back to standard YouTube when there's no acceptable match — see [How it works](../how-it-works.md#fallback-to-standard-youtube). |
| **YouTube** | Searches standard YouTube only. |
| **SoundCloud** | Off by default. Searches SoundCloud, and downloads the exact track of a pasted SoundCloud link — see [SoundCloud](soundcloud.md). |
| **slskd** | Searches Soulseek through slskd and downloads the best matching file. |

What each needs: **slskd** your own slskd server on the free Soulseek network (no subscription; quality is whatever people share, often FLAC or MP3 320). **Deemix** your own Deemix server and your own Deezer account: a free account only gets MP3 128 kbps, MP3 320 and FLAC need a paid Deezer plan. **YouTube Music**, **YouTube** and **SoundCloud** need nothing set up and stream lossy audio, about 128–160 kbps. Whatever the source, the embedded cover is the one Downtify fetches for the song, at the cover size from the download settings.

Enabling slskd puts it first in the list. To download from Soulseek only, switch YouTube Music and YouTube off and leave slskd on: the list is saved exactly as you set it, so a track slskd can't find fails (the queue says why) instead of coming from YouTube. The page warns about this while only your own servers (slskd, Deemix) are on; switch YouTube Music back on to have it as a fallback again. The download queue shows which source served each track.

Songs downloaded from the search bar use the result's title, artist and duration to try each source in this same order. The selected YouTube Music video is not pinned, so slskd can supply a different version or a lossless file before YouTube is used as a fallback.

## slskd

### Setup

1. Run slskd and create an API key for Downtify (see slskd's documentation).
2. Mount slskd's download folder into the Downtify container — the same host folder slskd writes to. See [Docker Compose → With slskd](../getting-started/docker-compose.md#with-slskd-soulseek).
3. In **Settings → slskd (Soulseek)**, enable slskd and fill in:
    - **slskd URL** — e.g. `http://slskd:5030` when both containers share a Docker network.
    - **API key**.
    - **Download folder** — the path *inside the Downtify container* where that folder is mounted (default `/slskd`), not the host path.

Saving is rejected with an error message if slskd is enabled without a URL or API key.

### Testing the connection

Press **Test connection** under the fields to check them before you save — it uses what is typed in the form, saved or not, and changes nothing. It reports:

| Result | What it means |
|--------|---------------|
| **Connected to slskd 0.21.4.** | The address is right and the API key was accepted |
| **slskd is logged in to Soulseek.** / **isn't logged in** | Whether slskd itself is signed in to the Soulseek network. If it isn't, searches find nothing until it is — a warning, since the settings themselves are right |
| **Downtify can read `/slskd`.** / **can't read** | Whether the download folder above exists inside *this* container and is readable. The usual cause of a warning is a folder that isn't mounted — see [Setup](#setup) |
| **slskd rejected the API key.** | The server answered, but not to this key |
| **Can't reach … / didn't answer in time.** | Wrong address or port, the server is down, or it isn't reachable from the Downtify container |
| **Doesn't look like slskd.** | Something answered, but not slskd — often a wrong port, or a base path missing from the address |
| **The HTTPS certificate isn't trusted.** | Use `http://` on your own network, or a certificate from a trusted authority; Downtify doesn't skip certificate checks |

Editing any field clears the last result, since it no longer describes what is in the form. The button stays disabled until both the address and the key are filled in.

### How a track is matched

Downtify searches slskd with the track's title and artist and ranks the results by how well the file name and duration match the track. By default, match score comes first; the configured format order only breaks ties. The default order is MP3, then FLAC, and results reporting a bitrate below 256 kbps are skipped. It tries up to five candidates total, one after another. When a transfer finishes, Downtify checks the file's tags and duration against the track before keeping it. A file whose name or folder names another version of the song — a mix, edit, dub, VIP, mashup, demo, session or acoustic version such as `(Josh Harris Mix)` or `(Radio Edit)` — is skipped unless the track's own title, album or artist has that word; `(Original Mix)`, `(Album Version)`, remasters and edition folders such as `Hot Fuss (Deluxe Version)` are kept.

In **Settings → Audio source → slskd**, set **Format priority** to a comma-separated list such as `flac, mp3`. Turn on **Strict format priority** to try each format as a separate tier in that order; matches are still ranked by score within a tier. **Candidate attempts** then applies per format, so `5` tries up to five FLAC files before moving on to up to five MP3 files. In strict mode, **Minimum lossy bitrate** rejects lossy files below the threshold and files that don't report a bitrate; FLAC is exempt.

By default, formats not in the list remain eligible as a final catch-all tier. Turn on **Only allow listed formats** to reject those results instead. This whitelist also works with strict priority disabled, where the normal score-first selection remains unchanged. If all acceptable slskd candidates fail or are exhausted, Downtify continues to the next configured audio source.

For example, `flac, mp3` with strict priority and the whitelist enabled, a minimum lossy bitrate of `320`, and five candidate attempts per format tries FLAC first, then MP3 at 320 kbps or higher. If neither tier succeeds, the next configured provider is tried.

Without strict priority, **Minimum lossy bitrate** still skips files that report a lower bitrate, but files that don't report one are allowed.

**Quality profile** fills in the format list for you: **Default** (`mp3, flac`), **Lossless first** (`flac, mp3`) or **Lossy only** (`mp3, m4a, ogg, opus` with **Only allow listed formats** on). Editing the list afterwards is fine; no profile is highlighted when the list matches none of them.

Turn on **Fine-tune quality and matching** for extra rules. While it is off, the rules below are not used, but their values are kept:

- **Files with no listed bitrate** — **Default** keeps the rule above (rejected only in strict mode with a minimum). **Allow** keeps them in strict mode too; **Reject** skips them everywhere.
- **Try the highest bitrate first** — among files that pass the match score, tries the highest bitrate first instead of the closest file name.
- **Minimum bitrate per format** — overrides the minimum for one lossy format, e.g. `192` for `m4a` while MP3 keeps `256`. Blank uses the main minimum.
- **Maximum bitrate** — skips files above it. `0` turns it off; around `400` skips lossless ALAC hidden in `.m4a` files.

**Candidate attempts**, **Total timeout** and **Queued timeout** also live in this section. They apply whether it is on or off.

If nothing acceptable turns up, the transfer doesn't finish within **Total timeout**, or it sits queued on the remote peer without progress for longer than **Queued timeout**, Downtify moves on to the next audio source.

**Polling and resource use.**

Downtify polls every 5 seconds while the requested transfer exists, and every 60 seconds when it is absent from slskd. An idle transfer can therefore take up to 60 seconds to appear in the queue progress. Timeouts still bound the wait, and cancellation is checked during the idle sleep without additional network requests.

- `DOWNTIFY_POLL_INTERVAL` (default `5`): active interval in seconds (1–30). When unset, the existing `poll_interval_seconds` setting is honored.
- `DOWNTIFY_POLL_IDLE_INTERVAL` (default `60`): interval when no matching transfer exists, in seconds (1–60).
- `DOWNTIFY_TRANSFERS_TTL` (default `3`): lifetime of a shared transfer-list snapshot in seconds (0–60); `0` disables caching. Snapshots are isolated by server URL and API credentials, bounded to 32 entries, and invalidated after enqueue. Failed requests are not cached.
- `DOWNTIFY_POLL_DEEP_SCAN_EVERY` (default `12`): recursive disk lookup every N ticks (1–300) when the transfer is absent. The first tick and ticks with a matching transfer also allow a deep scan. A time limit of 60 seconds between deep scans prevents idle backoff from hiding a finalized file for twelve minutes.

Predictable file locations are probed every tick; throttling affects only recursive fallback searches, including renamed files. The final fallback scan, tag matching, rejected/failed transfer handling and provider fallback remain in place. Backoff does not multiply the existing attempt/time budget. Invalid environment values use the defaults and out-of-range values are bounded.

`httpx` and `httpcore` request logs are restricted to WARNING. `uvicorn.access` is WARNING too, except with `--log-level DEBUG`. Downtify's own progress and failure logs remain available. Counting request log lines is not a reliable measure of HTTP traffic once INFO logs are suppressed: use the slskd-side access log or a counting test client when comparing request rates.

### When slskd is off the Soulseek network

slskd's own web page can be up while slskd is cut off from the Soulseek network: the Soulseek server is down, or slskd was disconnected and can't log back in. slskd then refuses every search, and each song would be fetched from the next source (YouTube Music, YouTube…) instead — for a long queue or a batch of new [artist watches](playlist-monitor.md), thousands of songs.

Before searching, Downtify asks slskd whether it is logged in to Soulseek. If it isn't, the song goes straight to the next source, and the [Why slskd wasn't used](download-queue.md#why-slskd-wasnt-used) panel counts it as **slskd was off the Soulseek network**.

**Pause downloads when slskd is down** (Settings → Audio sources → slskd, `25` by default) stops that run. After that many songs in a row that slskd could not search for (off the network, unreachable, or refusing searches), Downtify [pauses the download queue](download-queue.md#pausing-and-resuming) and tells the [notification](notifications.md) channels. Songs slskd searched for but didn't find don't count, and any song slskd searches for starts the count over.

While the queue is paused this way, Downtify asks slskd every minute and resumes the queue once slskd is logged in again, with a second message. Pressing **Resume downloads** (or **Pause downloads**) yourself takes over: Downtify stops waiting for slskd. After a restart the queue stays paused until you resume it. `0` turns this off.

### Leave files in place

With **Leave slskd files in place** on (the default), the downloaded file stays in the slskd folder: Downtify writes the metadata, cover art and lyrics into it there and registers it in the library under a `slskd/…` path. The Library, player and M3U files use that path, and it's served through `/media/slskd/…`.

Turn it off to copy the file next to your other downloads instead, following your filename template and [file organization](file-organization.md) settings.
After the copy is tagged and verified as readable audio, Downtify removes the original from the configured slskd source folder. If copying, tagging or verification fails, the source is kept and the download reports an error. If removing the source fails, the imported library file remains successful and Downtify logs a warning with both paths. When the source and destination are the same file, or the source is outside the configured folder, it is not removed. Existing leftovers and failed cleanups are counted as [slskd working copies](storage-usage.md#the-library-not-its-working-copies).

::: info
slskd files keep their original format — they aren't transcoded to the format chosen in Settings.
:::

## Navidrome

### Setup

1. Make sure Navidrome's music folder includes Downtify's downloads folder (and the slskd folder, if you leave slskd files in place). Navidrome can only add tracks to a playlist once it has scanned them.
2. In **Settings → Navidrome**, enable Navidrome and enter its URL, username and password.
3. Optionally, add an **admin** username and password. Downtify then asks Navidrome to scan the library before matching new tracks, instead of waiting for Navidrome's own scheduled scan.

### Testing the connection

Press **Test connection** under the fields to check them before you save — it uses what is typed in the form, saved or not, and changes nothing. It reports:

| Result | What it means |
|--------|---------------|
| **Connected to navidrome 0.53.3.** | The address is right and the username and password were accepted |
| **This account can start library scans.** | The account used for scans is an admin. That is the admin username you filled in, or the normal one when you left it empty |
| **This account can't start library scans.** | Navidrome only lets admins start a scan, and it doesn't say so when Downtify tries — new songs simply show up late. Fill in an admin username and password |
| **The admin account isn't an admin.** | The admin login you entered works but belongs to a normal user |
| **Navidrome rejected the admin username or password.** | The scan account's login is wrong; the main login is reported separately |
| **Navidrome hides where its files are.** | Navidrome answers with a made-up path (album artist / album / track - title) unless *Report Real Path* is on for Downtify's player, so songs can only be matched by title and some quietly stay out of playlists. In Navidrome open **Players**, edit the one named after Downtify's client name (`Downtify` by default) and turn on **Report Real Path**. The check looks at the first songs of the library, so an empty library skips it |
| **Navidrome rejected the username or password.** | The server answered, but not to this login |
| **Can't reach … / didn't answer in time.** | Wrong address or port, the server is down, or it isn't reachable from the Downtify container |
| **Doesn't look like Navidrome.** | Something answered, but not the Subsonic API — often a wrong port, or a base URL that is missing from the address |
| **The HTTPS certificate isn't trusted.** | Use `http://` on your own network, or a certificate from a trusted authority; Downtify doesn't skip certificate checks |

The scan rights are only looked up — testing never starts a scan. Editing any field clears the last result, and the button stays disabled until the address, username and password are filled in.

::: info Nothing is sent back to the page
The answer carries only what was found — a version, a path, a status — never your password or the request Downtify made.
:::

### Playlist sync

Mirroring is configured by admins (Settings → Navidrome); regular accounts cannot create mirrors, though their downloads are mirrored like anyone else’s once the integration is on.

With **Create playlists in Navidrome** on, Downtify creates (or updates) a Navidrome playlist with the same name after:

- a Spotify playlist download finishes,
- a [Playlist Monitor](playlist-monitor.md) sweep adds tracks,
- tracks are deleted from the Library, or [library paths are fixed](library-catalog.md#fix-library-paths).

Tracks are matched to Navidrome songs by path first, then by tags. **Make Navidrome playlists public** controls the playlist's visibility in Navidrome.

Navidrome also imports every M3U file in its music folder as a playlist of its own (with the cover beside it), so with both on, each playlist appears twice. Turn on **Let Navidrome import the M3U playlists** to keep only Navidrome's import: Downtify then has Navidrome rescan instead of creating a playlist, and removes the copy it created earlier. **Maintenance → Doctor** finds and removes the existing duplicates.

**Use Navidrome plays in Discover** lets the plays and starred songs of this Navidrome account shape admins' Discover suggestions (see *What counts as a listen* on the Discover page).

A library scan can make playback stutter or stop on some setups. **Wait for scans until nobody is listening** (off by default) holds the scan Downtify starts after downloads while any Navidrome app is playing (Navidrome's *now playing* list, for every user). It checks every minute and starts one scan once nothing is playing; scans asked for meanwhile become that one scan. The download and playlist sync don't wait for it, so new songs show up in Navidrome once playback stops. A Navidrome that can't be asked counts as nobody listening, so scans are never held by an error. Scans you start yourself in **Maintenance → Doctor** aren't held.

::: warning Files whose tags don't match the playlist are deleted
When a playlist is refreshed (after deletes, **Fix library paths**, or **Download missing** on an already complete playlist), a library file registered for a Spotify track is **deleted from disk** if its embedded title/artist clearly don't match that track — Downtify treats it as a wrong download. Keep this in mind if you edit tags by hand.
:::

### When a song is missing from a Navidrome playlist

Admins can open **Song details** from a song's menu in the Library. It shows what Downtify saved about the file: where it is on the server, its tags, its Spotify track, which source downloaded it, how many watches hold it and the Navidrome song id saved for it. **Check in Navidrome now** makes the same searches playlist sync makes and lists the songs Navidrome offered, with the checks each passed (path, title, artist, length) and how the match was made, or why none was. If Navidrome found nothing, it may not have scanned the folder yet; if every song fails the path check, see *Navidrome hides where its files are* above.

### Playlist cover art

Nothing to set up: with [Save playlist cover art](playlist-cover-art.md) on, Navidrome picks up the `.jpg` Downtify writes next to the playlist's M3U as a **sidecar image** — its own way of resolving playlist artwork — as long as its music folder covers that file. Downtify makes no API call for it.

## Playlist downloads

The **Library** page lists the Spotify playlists you've downloaded through Downtify under **Playlist downloads**. Expand it to see, for each playlist, how many tracks are in your library against the current Spotify track list. From there you can:

- **Download missing** — queue only the tracks not in your library yet.
- **Play** the tracks already downloaded.
- Expand a playlist to see and download individual missing tracks.
- **Delete** the playlist — see below.

### Deleting a playlist

Deleting a playlist (from this panel, or with **Delete playlist** next to the Library's playlist filter) removes from disk every track registered to it — **including tracks other playlists also contain** — plus its M3U file and the [cover art](playlist-cover-art.md) saved beside it, and stops tracking it. Other playlists that shared those tracks get their M3U and Navidrome playlist rewritten in the background.
