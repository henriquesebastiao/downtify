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

Downtify searches slskd with the track's title and artist and ranks the results by how well the file name and duration match the track. Which of the matching files it may pick, and in what order, is set by the [quality ladder](#the-quality-ladder). It tries up to **Candidate attempts** files (5 by default) in each step, one after another. When a transfer finishes, Downtify checks the file's tags and duration against the track before keeping it. A file whose name or folder names another version of the song — a mix, edit, dub, VIP, mashup, demo, session or acoustic version such as `(Josh Harris Mix)` or `(Radio Edit)` — is skipped unless the track's own title, album or artist has that word; `(Original Mix)`, `(Album Version)`, remasters and edition folders such as `Hot Fuss (Deluxe Version)` are kept.

Someone who just kept a transfer queued or stalled is asked after the others who have an equally good file. Nobody is skipped for it: if they alone have the song, or have the better file, they are asked as always. One such time counts for half an hour, a second separate one for three hours, and only someone who keeps doing it goes last for a day. A file that arrives from them, a week without trouble or your reply to their message clears it. A restart does not.

**Unreliable Soulseek users**, at the end of the slskd group in the settings, lists who is asked last right now: how often they stalled, when they last did, and until when they are asked last. Several songs stuck within the same hour count as one time. **Clear** gives one person a fresh start, and **Clear all** everyone: their count starts over, and the files of theirs that just failed are tried again at once instead of an hour or a day later. That helps when someone only looked unreliable, for example because they hold downloads until you have written to them on Soulseek. Nobody on the list is blocked. The list is kept in `slskd_peers.json` in the data folder; deleting that file while Downtify is stopped empties it.

If nothing acceptable turns up, the transfer doesn't finish within its step's time limit, or it sits queued on the remote peer without progress for longer than **Queued timeout**, Downtify moves on to the next audio source.

**Polling and resource use.**

Downtify polls every 5 seconds while the requested transfer exists, and every 60 seconds when it is absent from slskd. An idle transfer can therefore take up to 60 seconds to appear in the queue progress. Timeouts still bound the wait, and cancellation is checked during the idle sleep without additional network requests.

- `DOWNTIFY_POLL_INTERVAL` (default `5`): active interval in seconds (1–30). When unset, the existing `poll_interval_seconds` setting is honored.
- `DOWNTIFY_POLL_IDLE_INTERVAL` (default `60`): interval when no matching transfer exists, in seconds (1–60).
- `DOWNTIFY_TRANSFERS_TTL` (default `3`): lifetime of a shared transfer-list snapshot in seconds (0–60); `0` disables caching. Snapshots are isolated by server URL and API credentials, bounded to 32 entries, and invalidated after enqueue. Failed requests are not cached.
- `DOWNTIFY_POLL_DEEP_SCAN_EVERY` (default `12`): recursive disk lookup every N ticks (1–300) when the transfer is absent. The first tick and ticks with a matching transfer also allow a deep scan. A time limit of 60 seconds between deep scans prevents idle backoff from hiding a finalized file for twelve minutes.

Predictable file locations are probed every tick; throttling affects only recursive fallback searches, including renamed files. The final fallback scan, tag matching, rejected/failed transfer handling and provider fallback remain in place. Backoff does not multiply the existing attempt/time budget. Invalid environment values use the defaults and out-of-range values are bounded.

`httpx` and `httpcore` request logs are restricted to WARNING. `uvicorn.access` is WARNING too, except with `--log-level DEBUG`. Downtify's own progress and failure logs remain available. Counting request log lines is not a reliable measure of HTTP traffic once INFO logs are suppressed: use the slskd-side access log or a counting test client when comparing request rates.

### The quality ladder

**Settings → Downloads & files → slskd quality** decides which Soulseek files slskd may pick. Files are sorted into bands by how they sound. Every number means "sounds like MP3 at this bitrate", and other formats are converted with a built-in table, so you edit everything in MP3 terms. The group is always shown and applies once slskd is switched on.

| Band | Sounds like MP3 | Examples |
|------|-----------------|----------|
| **Lossless** | — | FLAC, WAV, AIFF, APE, WavPack and ALAC (an `.m4a` above 500 kbps) |
| **High** | 300 kbps and up | MP3 320, AAC 320 |
| **Mid** | 240–299 kbps | MP3 256, AAC 256, MP3 V0 (it averages about 245) |
| **Low** | 180–239 kbps | MP3 192–224, AAC 192 |
| **Poor** | 96–179 kbps | MP3 96–160 |
| **Trash** | below 96 kbps | Anything lower |
| **Unknown** | no bitrate reported | Files whose peer shares no bitrate |

A variable-bitrate (VBR) file passes a band's lowest bitrate at 85 % of it, which is why MP3 V0 counts as Mid. MP3, M4A/AAC and OGG Vorbis count 1:1; Opus counts 1.6 times (Opus 160 sounds like MP3 256). Press **Edit per format** to see and change the lowest bitrate of every band in each format's own kbps; a blank cell follows the band list.

The list runs from the best band to the worst:

- Tick a band to accept it. An unticked band is never used. **Lossless**, **Trash** and **Unknown** are off by default.
- Two lines split the list, and you can move each of them with the arrows. Above **Search harder before going below this line** is the **Normal search**: the highest ticked band is the aim and the lowest one above the line is the minimum.
- Between the two lines is the **Last resort**. It is tried only after the normal search found nothing and, if **Search harder** is on, after searching harder: the search runs again with more wordings, and each of those searches runs longer and accepts more answers.
- At **YouTube (next source)** the song goes to the next source in the [source order](#audio-sources-and-fallback-order). The bands below this line are the **Backup**: they run only when the later sources can't find the song either. A YouTube download that breaks after a match does not come back to slskd.
- If slskd is the only source, the Backup bands simply follow the Last resort.

The **Formats** list holds MP3, M4A, OGG, Opus and the lossless formats. Tick the ones you accept and set their order with the arrows (at least one stays ticked): inside each band, formats are tried in that order. By default the band comes first, so every format of the best band is tried before the next band. **Starting point** fills in the whole ladder: **Lossy (recommended)** or **Lossless first** (Lossless ticked, FLAC first); it reads **Custom** once you change anything. **Try the highest bitrate first** picks the higher bitrate within a band and format, instead of the closest file name.

The default ladder is: High and Mid, then the **Search harder** line, then Low, then the **YouTube** line, then Poor, with the formats MP3, M4A, OGG and Opus in that order. A song is looked for at High and Mid. Failing that, slskd searches harder and accepts Low. Then the song goes to YouTube, and Poor is used only if YouTube can't find it either.

Each step has its own time limit, so a slow normal search can't use up the time for the later steps:

| Step | Time limit |
|------|------------|
| **Normal search** | 10 minutes by default, starting when the song gets a download slot |
| **Search harder + last resort** | 5 minutes by default |
| **Backup bands** | 3 minutes by default; uses the results already found, with no new search |

**Queued timeout** and **Candidate attempts** are in the same group. A peer that already kept the song queued in an earlier step is skipped in the later ones.

::: info Where YouTube sits on the bands
The bands list marks **YouTube's best ≈ here**, between Mid and Low.

- **What YouTube downloads:** Opus at about 130–160 kbps, which sounds roughly between Mid and Low.
- **After converting to "MP3 320":** it still sounds Mid or Low, or slightly worse, and takes more space.
- **So:** a Soulseek file at Low or below sounds no better than YouTube's. The reason to accept one is that it is far more likely to be the right song. Put the YouTube line where that trade stops being worth it for you.
:::

::: warning Formats to avoid applies on top
[Formats to avoid](download-settings.md#formats-to-avoid) in **Settings → Downloads & files** applies to every download, slskd included, on top of the format list. A format ticked in the ladder but listed there is never picked, and its row shows **Avoided in Formats to avoid — slskd will skip it**. If every ticked format is avoided, slskd can never pick a file. Check there first when a song that should be on Soulseek isn't found. Sonos speakers can't play Opus files at all; if you use them, avoid Opus there. A `.ogg` file that turns out to hold Opus is dropped too when Opus is avoided.
:::

When slskd found the song but only in bands you didn't tick, the [Why slskd wasn't used](download-queue.md#why-slskd-wasnt-used) panel says which band it saw (for example **found only Poor**), so you know which tick to change.

**Upgrading.** Your old settings (format priority, minimum bitrates, strict format priority, **Only allow listed formats** and the rule for files with no bitrate) are converted when you update, so slskd accepts the same files as before. A maximum bitrate you had set decides whether **Lossless** stays off. What changes is the order of trying: the best quality band comes first. If you had **Strict format priority** on, every band of the first format is still tried before the next format (the list shows a note) until you pick a **Starting point**. A new install starts with the default ladder.

### When slskd is off the Soulseek network

slskd's own web page can be up while slskd is cut off from the Soulseek network: the Soulseek server is down, or slskd was disconnected and can't log back in. slskd then refuses every search, and each song would be fetched from the next source (YouTube Music, YouTube…) instead — for a long queue or a batch of new [artist watches](playlist-monitor.md), thousands of songs.

Before searching, Downtify asks slskd whether it is logged in to Soulseek. If it isn't, the song goes straight to the next source, and the [Why slskd wasn't used](download-queue.md#why-slskd-wasnt-used) panel counts it as **slskd was off the Soulseek network**.

**Pause downloads when slskd is down** (Settings → Audio sources → slskd, `25` by default) stops that run. After that many songs in a row that slskd could not search for (off the network, unreachable, or refusing searches), Downtify [pauses the download queue](download-queue.md#pausing-and-resuming) and tells the [notification](notifications.md) channels. Songs slskd searched for but didn't find don't count, and any song slskd searches for starts the count over.

While the queue is paused this way, Downtify asks slskd every minute and resumes the queue once slskd is logged in again, with a second message. Pressing **Resume downloads** (or **Pause downloads**) yourself takes over: Downtify stops waiting for slskd. After a restart the queue stays paused until you resume it. `0` turns this off.

### When a Soulseek user wants a reply first

Some Soulseek users let nobody download before a person answered them, for example by typing a word in the chat. Until someone does, their files never arrive. Once a minute, Downtify looks in slskd at the chats with the people it asked for a file, and only those:

- Admins get a [notification](notifications.md) with the message and the songs asked for, and **Queue** lists it with a box for your reply. You can also answer in slskd.
- Until then, other people with the song are asked first. Nobody is blocked.
- After your reply, Downtify tries that person's files and the songs that failed again. If they repeat the same message, your reply did not work, and you are told again.

**Downtify never answers for you.** These messages ask for a person, so every reply is what you typed.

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
