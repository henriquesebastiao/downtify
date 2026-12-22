---
icon: lucide/sliders-horizontal
---

# Download Settings

Open **Settings** from the sidebar (on phones: **More → Settings**). The page is split into sections — General, Audio sources, Downloads & files, Tags & lyrics, Navidrome, Library and About. Changes are held until you press **Save changes** in the bar that appears at the bottom; leaving the page with unsaved changes asks first. Settings are saved to disk and survive container restarts.

To find one setting, type a few words of its name — or of what it does — into **Search settings** at the top of the page, for example *cover*, *Discord* or *diagnostics*. Results list settings, buttons such as **Export diagnostics**, and whole sections, each with the section it lives in. Pick one (or press **Enter** for the first) and the page opens that section, scrolls to it and lights it up for a moment. Only the sections you can open are searched.

## Format

| Format | Extension | Notes |
|--------|-----------|-------|
| MP3 | `.mp3` | Default. Universal compatibility. |
| FLAC | `.flac` | Lossless. Bitrate setting is ignored. |
| M4A | `.m4a` | AAC in an MPEG-4 container. Good for Apple devices. |
| OGG | `.ogg` | Ogg Vorbis. Open format, good quality-to-size ratio. |
| OPUS | `.opus` | Best compression at low bitrates. |
| Original | varies | Keeps the best available audio stream without re-encoding it. The extension follows the source audio (for example, `.opus` or `.m4a`). |

## Bitrate

Available for lossy formats (MP3, M4A, OGG, OPUS). FLAC and Original ignore this setting.

| Option | Kbps |
|--------|------|
| Low | 128 |
| Medium | 192 |
| High | 256 |
| Best | **320** (default) |

The downloaded audio is encoded at the bitrate you pick, for every lossy format. If the audio YouTube serves already has the target codec at roughly that bitrate (e.g. its ~128 kbps AAC stream for **M4A @ 128**), it's kept as-is instead of being re-encoded, since a re-encode would only lose quality.

::: info A higher bitrate doesn't add quality
YouTube's audio tops out at roughly **128–160 kbps** (AAC or Opus), and Downtify always downloads the best stream available. Encoding it at 256 or 320 kbps gives larger files that preserve that source faithfully, but can't restore detail the source never had. Pick a lower bitrate if file size matters more to you.
:::

## YouTube quality and keeping the original

What YouTube really gives you, and what keeping the original means:

- **What YouTube downloads.** With a free account (cookies or not), Opus at about 130–160 kbps, or AAC at 128 kbps. YouTube never serves MP3. Premium adds AAC 256.
- **After Downtify converts it to “MP3 320”.** The file says 320, but it still sounds like the Opus it came from (about Mid or Low on the slskd bands) or a touch worse, because converting one lossy format into another loses a little more. The file is about 2.5× bigger than the original (a 4-minute song: about 3.9 MB as Opus vs about 9.6 MB as MP3 320).
- **So.** Choosing a higher MP3 bitrate for YouTube downloads makes files bigger, not better.
- **Keeping the original (Opus) instead.** Check that every app, player and speaker you use can play Opus. Sonos speakers can't play Opus files at all. Navidrome and player apps can convert on the fly when casting, but that is another lossy conversion and can cause playback glitches.

**Keep YouTube’s original audio** (Settings → Downloads & files → Audio, off by default) turns this on: YouTube songs keep their own Opus (or M4A when Opus is in [Formats to avoid](#formats-to-avoid)) with no conversion. The **Format** above then applies only to other sources, and **Bitrate** doesn't apply to YouTube songs.

Turning keep-original on (or changing the **Format**) and then re-downloading with **Download again if the file exists** on and **Only replace with equal or better audio** off can leave `Song.mp3` next to `Song.opus`. See [A different format leaves the old file behind](#overwrite-existing-files).

## Formats to avoid

Downloads never bring a file in these formats into your library, whatever the source. slskd leaves out files in them when it picks one, whatever its [quality ladder](slskd-navidrome.md#the-quality-ladder) says, and a source that hands one over anyway (Deemix, or a file slskd already had) counts as having found nothing, so the next source is tried. YouTube and SoundCloud downloads are converted to the **Format** above, so they never produce one. The Downloads format itself can't be avoided. Files already in the library are converted by the Doctor's **Formats to convert**. The exception is **Keep YouTube’s original audio**: with it on, YouTube songs aren't converted, but it never keeps an avoided format.

## Check downloaded audio

**Settings → Downloads & files → Check downloaded audio** (on by default) decodes every song downloaded from YouTube or SoundCloud once, right after the download and before it is converted to the **Format** above, so the check works whatever format you keep. It compares the length that actually decodes with the length the file's header states and with the length YouTube (or SoundCloud) gives for the video. Now and then YouTube serves a damaged stream — mostly its Premium Opus format (774, which yt-dlp picks when your cookies belong to a YouTube Premium account): the header says 59 minutes while only two and a half decode, or decoding runs into thousands of errors. Converted as it is, such a stream would become a clean-looking file that is cut short or glitchy. Instead it is deleted and the next best format of the same video is downloaded, up to three more; the queue shows *Checking audio* meanwhile. When every format comes out damaged, the download fails with a message saying so, and nothing is kept.

A download counts as damaged when it decodes more than 3 seconds or 10 % (whichever is more) shorter than its header or the video's length says, or when decoding reports 50 errors or more; a clean download reports none. The check adds a moment per song. If ffmpeg can't run it, the file is kept and the reason is logged. **Replace audio** goes through the same check; files from slskd and Deemix aren't decoded. Turn the setting off to keep every download as it arrives.

## Output filename template

The default filename template is:

```
{artists} - {title}
```

Which produces filenames like `The Night Owls - Do I Still Recall.mp3`.

Available tokens:

| Token | Description |
|-------|-------------|
| `{title}` | Track title |
| `{artists}` | Every credited artist, comma-separated (e.g. `Christina Aguilera, Lil' Kim, Mýa, P!nk`) |
| `{artist}` | The first credited artist only (e.g. `Christina Aguilera`). A name that contains a comma, like `Earth, Wind & Fire`, stays whole. |
| `{album}` | Album name |
| `{tracknumber}` | Track's position on its album, zero-padded to 2 digits (e.g. `01`, `12`). Empty when the source has no track number (e.g. a free-text/YouTube search result). |
| `{year}` | Release year (e.g. `2025`). Empty when the source has no release date (e.g. a free-text/YouTube search result). |

The template can also include `/` to build subfolders. For example, to lay out a library as `Artist/Album (2025)/01 - Title.mp3` — handy when downloading a full discography, since each album lands in its own folder alongside its release year:

```
{artist}/{album} ({year})/{tracknumber} - {title}
```

Use `{artist}` rather than `{artists}` in a folder: with `{artists}`, a song with guests gets a folder of its own (`Christina Aguilera, Lil' Kim, Mýa, P!nk/`) instead of landing in the first artist's.

::: info
This is independent of the **Organize by artist** / **Organize by album** toggles — those route playlist/album downloads into shared per-artist or per-album folders across your whole library (see [File Organization](file-organization.md)). `{tracknumber}` and `{year}` just let a template like the one above build that same layout manually, track by track, without turning those toggles on.
:::

::: tip Compilations
The template applies to a track from a various-artists compilation like to any other: `{artist}` is the track's own first artist, never "Various Artists". See [Several artists and compilations](file-organization.md#several-artists-and-compilations).
:::

## Parallel downloads

Controls how many songs are downloaded simultaneously. Pick a preset (1, 2, 3, 5, 8) or type any custom value from **1 to 30** into the number field next to the presets.

| Value | Behaviour |
|-------|-----------|
| **1** | Sequential — one song at a time (safest, lowest resource use) |
| **3** | Default. Good balance of speed and stability. |
| **8** | Faster for large playlists |
| **up to 30** | Best for very fast connections; uses more CPU and bandwidth, and increases the chance of YouTube rate-limiting you. |

The limit applies to every batch download — playlist/album downloads, the batch queue endpoint, and CSV [library imports](library-import.md) — and to **[Existing music folders](external-library.md)** Sync lookups (lyrics, covers, genre). It applies to [Playlist Monitor](playlist-monitor.md) checks too: a watch's downloads wait for a free slot like any other, showing as waiting in the queue, so adding many watches at once, **Check now** or **Download all missing** never runs more downloads than this. Each watch also uses every free slot: an artist or playlist watch downloads as many of its songs at once as this allows, rather than one after another. Changing this value in Settings takes effect immediately without a restart; the server clamps any value outside `1–30`.

## Slots for maintenance

Download slots kept only for maintenance jobs: replacing songs from the [low-bitrate report](low-bitrate-report.md) and [Upgrade YouTube downloads](youtube-upgrade.md). **Replace audio** in the Library is a fix you make by hand, so it keeps using the normal slots. Choose **Off (shared)**, the default, or **1 to 8**.

- **Off**: these jobs share the **Parallel downloads** slots with every other download, as before.
- **1 to 8**: they get that many slots of their own, on top of **Parallel downloads**. Normal downloads never use them, and maintenance jobs never use the normal ones, so a long upgrade doesn't wait for your downloads and your downloads never wait for it. With 8 parallel downloads and 2 slots for maintenance, up to 10 songs download at once.

**Upgrade YouTube downloads** then works on as many songs at once as there are slots, and no longer waits for your own downloads to finish (a paused download queue still holds it). The slskd searches and transfers of these jobs use the same slots. The recommended container limit on the [Maintenance](maintenance.md) page counts these slots as downloads. A change takes effect without a restart.

While [Focus mode](maintenance.md#focus-mode) is on, these jobs and **Replace audio** use every slot together.

## Delay between downloads

Makes Downtify wait a configurable number of seconds after finishing one song before starting the next one, instead of firing requests back-to-back.

| Value | Behaviour |
|-------|-----------|
| **0** | Default — off, no delay. |
| **5 / 15 / 30 / 60** | Presets, or type any custom value from **0 to 300 seconds**. |

This applies to playlist, album and batch downloads, CSV [library imports](library-import.md), and Playlist Monitor's automatic sweeps. It is skipped for a single manual track download (there's no "next" song to wait for), and skipped after the *last* track in any batch so a run doesn't trail off with a pointless wait at the end.

Combined with a lower **Parallel downloads** value, this is the main tool for avoiding YouTube rate-limiting when downloading a large playlist or an imported library unattended.

## Pause between sync lookups

The same idea, for **[Existing music folders](external-library.md)** rather than downloads. Sync looks up lyrics, missing covers and genre in batches of **[Parallel downloads](#parallel-downloads)** tracks at a time, then waits this many seconds before the next batch. Default **0** (lookups keep running concurrently, still capped by Parallel downloads). Use a few seconds on a large collection so LRCLIB, cover sources and iTunes aren't hit all at once.

## Quiet hours

In **Settings → Downloads & files**, set a daily time when automatic work waits, for example while you stream films over the same connection. It is **off** by default. **From** and **Until** are the server's local time, and the end may be after midnight. Choose what waits:

- **Hold scheduled watch checks**: no new scheduled check starts, and one that is running starts no new song. The watches stay due and carry on when quiet hours end.
- **Hold scheduled maintenance jobs**: jobs the timetable starts wait in the [Maintenance](maintenance.md) queue. A job that is already running goes on.

What you start yourself is never held: pasted links, **Check now**, jobs started from the Maintenance page, and the download queue. [Focus mode](maintenance.md#focus-mode), which you turn on by hand, goes before quiet hours. Playlists read through the [Spotify companion](spotify-companion.md) are checked when the companion brings them, also during quiet hours.

## Download cover art

Controls whether Downtify embeds album art at all. On by default. Turn it off to skip fetching cover art entirely — every other tag (title, artist, album, year, lyrics) still embeds normally, but files end up smaller and download slightly faster since the cover image is never requested or written.

Turning this off also skips writing the standalone `cover.jpg` that the *Organize by album* option (see [File Organization](file-organization.md)) produces, and the [player](player.md)/library will show no artwork for tracks downloaded this way (the fallback music-note icon instead).

That `cover.jpg` is shared by every track in the album folder. Deleting a track from the Library page removes it too, but only once it's the **last** track left in that folder — as long as another track from the same album is still there, the cover stays.

## Cover art resolution

Only relevant when **Download cover art** (above) is on. **Cover size** is the size every download's embedded cover aims for, in pixels (width and height). Pick a preset (600, 1000, 1200, 1400, 2000) or type any value from **300 to 3000**. Default is 1200.

When the cover a track's own source offers is smaller — Spotify's largest is 640 px, Deezer's 1000 px — Downtify asks Spotify, iTunes, YouTube Music and Deezer at once for the same song's cover, each at the cover size, and embeds the largest. A cover only counts when its artist and title match the track, so another song's art is never used.

Covers are never enlarged. iTunes and YouTube Music scale their original artwork down to the size asked for, and send the original itself when it is smaller — most releases have 1400 px or more there. Deezer only offers four fixed sizes (56, 250, 500 and 1000 px); the smallest one that reaches the cover size is used. When no source reaches the cover size, the largest cover found is embedded and the log says so.

**Minimum cover size** (off by default) raises that goal: a cover has to reach the larger of the two, and **Cover size** buttons below the minimum are greyed out.

To bring covers already in your library up to this size, run **Upgrade library** with the artwork category; it upgrades covers under 1200 px by default.

Changing this value in Settings takes effect immediately — it does not require re-downloading anything already on disk.

## Overwrite existing files

On by default, matching Downtify's historical behavior: every download runs through the pipeline (audio fetch, tagging, cover art, lyrics) and overwrites whatever file already sits at the computed output path.

On an album's page (a pasted album link), a song only counts as already in your library when you have it on that album: one you only have from another release — a greatest hits, a single — is offered for download, so the album can be completed. **Keep every album complete**, further down, does the same for Artist Watch, which otherwise links the copy you already have. The two switches after it, **Artist Watch also reads Deezer** and **Artist Watch also reads MusicBrainz**, choose which catalogues an artist watch reads besides YouTube Music (see the Playlist Monitor page).

### What "again" actually means

With it on, a re-download is a **completely fresh run**, not a repair of the existing file. Downtify does not look at what you already have (unless **Only replace with equal or better audio** is on, see below): it searches your [audio sources](#audio-provider) in their configured order — so if slskd is first, slskd is tried first, not only as a fallback — fetches the audio from whichever source answers, and writes today's tags, cover art and lyrics onto it.

That has one consequence worth knowing before re-downloading a large library:

::: warning A different format leaves the old file behind
The new file is written at the path the [filename template](#output-filename-template) produces, with the **new** audio's extension. Downtify overwrites the old file only when both end up with the same extension. With **Only replace with equal or better audio** on, a new file with another extension is only added when its audio is at least as good as the old file's.

So re-downloading `Artist - Song.mp3` when slskd answers with a FLAC gives you **both** `Artist - Song.mp3` (the old one, untouched) and `Artist - Song.flac`. With [Leave slskd files in place](slskd-navidrome.md#leave-files-in-place) on — the default — the slskd file isn't even copied into your downloads folder, so the old file stays exactly where it was and the new one lives under `slskd/`.

Nothing is lost, but you get duplicates. To actually replace a file, see [Replace audio](replace-audio.md), which keeps the path, the format and the tags.
:::

A file whose audio you replaced — with **Replace audio**, or by saving another version over it yourself under the same name — is never written over by a download, even with this option on. The download counts it as already downloaded, and the upload the old audio came from is never picked again for that song.

**Only replace with equal or better audio**, the switch shown below this one while it is on (off by default), keeps a re-download from making a song sound worse — say, with **Original**, YouTube's ~256 kbps Premium Opus stream replaced by its ~130 kbps regular one once your cookies stop working, or an MP3 320 by an MP3 128 after you changed the bitrate. The run is the same, but a download that would take the place of a file of the same name (any audio extension, in the folder the download goes to) is saved under a temporary name first and compared with that file:

- Lossless audio (FLAC, ALAC, WAV) beats lossy, and two lossless files count as equal.
- Between lossy files the bitrate decides, and codecs aren't weighed against each other: Opus and MP3 at the same bitrate count as equal. A new file up to 10 % below yours still counts as equal, because the same quality never measures quite the same twice (a variable-bitrate encode, a re-encode), while a real step down (320 to 256 kbps, 256 to 192) is more than that.
- When either file can't be read or measured, the download goes ahead as it would without the option. A file of yours that can't be read is always replaced.

When the new audio is at least as good, it takes your file's place exactly as it would without the option, with today's tags, cover art and lyrics. When it isn't, it is deleted and your file stays exactly as it is — audio, tags and modification time. The queue shows the song as already downloaded, playlists and watches point at your file, and the log names both, e.g. `Kept Artist/Album/01 - Song.opus (opus 256 kbit/s); the new download (opus 130 kbit/s) is not as good`. A Soulseek file that isn't as good isn't copied in and stays in slskd's own folder. Files slskd leaves in place and Deemix files never land on yours, so they aren't compared; **Replace audio** (you pick the version yourself) and **Upgrade library** (which never touches the audio) work as before.

The comparison looks at what the files hold. With a fixed format and bitrate (MP3 320, say), every YouTube download is encoded at that bitrate whatever stream YouTube served, so two downloads of the same song look alike to it. With **Original** the file keeps the stream as YouTube served it, so a better and a worse stream are told apart.

### Cover art comes from Spotify or YouTube Music, not from the file

Whatever artwork the downloaded audio carries — including a high-resolution cover embedded in an slskd file — is **discarded and replaced** during tagging. Downtify always embeds the cover it fetches for the track from Spotify or YouTube Music (or SoundCloud's artwork, for a SoundCloud link), at the [cover art resolution](#cover-art-resolution) you configured (600 px by default). The same applies to the title, artists, album and the rest of the tags: the source's own tags are not kept. The one exception is **Keep the file's own cover when it's bigger** (Settings → Audio sources → slskd, off by default): with it on, an slskd file keeps the cover it came with when that one is larger than the fetched cover. Shared files often carry the album's full-size artwork, so this gets the best of both.

If what you want is bigger artwork on files you already have, re-downloading is the long way around. [Upgrade library](library-upgrade.md) does exactly that — it compares each file's embedded cover against Spotify, iTunes and YouTube Music, writes the largest one, fills in missing lyrics and tags, and never touches the audio.

Turn this off to never download a song that is already on disk. This matters most when downloading a playlist, importing a [CSV library](library-import.md), or letting the [Playlist Monitor](playlist-monitor.md) sync playlists that share tracks with each other or with songs already in your library — with the option on, every one of those duplicates is downloaded again.

With it off, Downtify looks for the song **anywhere in the download folder**, not just where the new download would go:

- the library root (single-track downloads),
- any playlist's folder (playlist downloads, CSV imports, Playlist Monitor),
- an artist/album folder, or the flat layout from before you turned *Organize by artist/album* on or off.

A song counts as already downloaded when an audio file (`.mp3`, `.flac`, `.m4a`, `.ogg`, `.opus`) has the name the [output filename template](#output-filename-template) produces for it, compared case-insensitively. A leftover `.lrc` lyrics file alone doesn't count. If the template contains folders (e.g. `{artists}/{title}`), those folders must match too, so another artist's song with the same title isn't mistaken for this one. Because files don't carry a Spotify/YouTube track ID, matching is by name: a file you renamed, or one saved under a different filename template, won't be recognized.

When a song is skipped:

- Nothing is fetched: no audio, no cover art, no lyrics, no re-tagging. For Spotify tracks the check runs before the YouTube Music search too, so already-downloaded songs don't cost any search requests.
- The queue shows the song as finished, and playlist [M3U files](m3u-export.md) point at the existing file wherever it lives (e.g. `../Artist - Title.mp3`), so the playlist still plays in full.
- If the same song is queued twice at the same time (listed twice in one playlist, or in two playlists downloading in parallel), only one copy is downloaded. The other waits for it and then skips.

## Long tracks

**Settings → Downloads → Longest track taken** caps the track length for downloads *and* streams alike (default **10 minutes**, `0` takes everything). Longer songs are refused before anything is fetched, with a *"tracks over … are not downloaded"* queue error — hour-long mixes and uploads are never what a library track should be. The same cap guards streaming: a longer track is refused with a `400` (callers that know its length pass `duration`, and the cached file is probed either way), so long uploads never accumulate in the stream cache either. Already-downloaded files and podcast episodes (which are routinely longer) are unaffected.

## Audio provider

The default audio provider is **YouTube Music**. Downtify uses [`ytmusicapi`](https://ytmusicapi.readthedocs.io/) to search for the best match by comparing track duration. When YouTube Music has no acceptable match, or only one whose duration is far off (a likely different recording), Downtify automatically falls back to searching standard YouTube — see [How it works](../how-it-works.md#fallback-to-standard-youtube).

**Settings → Audio source** can also use standard **YouTube** only, **SoundCloud**, **slskd** (Soulseek) or **Deemix**, as an ordered fallback list — see [slskd & Navidrome](slskd-navidrome.md#audio-sources-and-fallback-order).

### Force a specific audio source

If Downtify picks the wrong YouTube Music video (e.g. a cover instead of the original), you can override it per track:

**Option A — paste a YouTube Music URL directly**

Paste `https://music.youtube.com/watch?v=…` (or a regular `youtube.com/watch?v=…` URL) into the search bar and hit download. Downtify fetches the audio from that exact video.

::: info
When downloading via YouTube URL, metadata (title, artist, cover) comes from YouTube rather than Spotify. For clean tags, use Option B.
:::

**Option B — force audio on a failed track**

1. In the **Download Queue**, click **Force audio source** under a failed track.
2. Paste a YouTube or YouTube Music URL into the input that appears — or a SoundCloud track URL, when the **SoundCloud** source is on.
3. Press **Enter** or click **Apply**.

Downtify re-downloads the track using that exact video (or SoundCloud track) while keeping all Spotify metadata (title, artist, album, cover art, lyrics).

## Embedded metadata

Downtify embeds the following tags in every downloaded file, regardless of format:

| Tag | Source |
|-----|--------|
| Title | Spotify embed |
| Artist(s) | Spotify embed |
| Album | Spotify embed — for a single-track download, the album the track's public Spotify page names (the track embed itself has none) |
| Year | Spotify embed (track-level fetch) |
| Album art | Spotify embed (track-level cover) for Spotify-resolved tracks; YouTube Music thumbnail or Deezer cover otherwise. Optional — see [Download cover art](#download-cover-art) and [Cover art resolution](#cover-art-resolution) |
| Lyrics | lrclib (if enabled) |
| ISRC | Deezer, only when it is certain. Optional — **Write ISRC codes** (see below) |

The **ISRC** is the code a record label gives one recording, such as `USCM51600061`. With **Settings → Tags & lyrics → Write ISRC codes** on (the default), each new download is looked up on Deezer: a Deezer download takes its own track’s code; any other is searched by artist, title and length, and the code is written only when every match agrees. A song Deezer can’t pin down gets no code rather than a wrong one. Artist Watch and the duplicate check match songs by this code first, so the same recording is recognised even when two catalogues name it differently. Files already in your library are not changed, and Navidrome doesn’t identify songs by the ISRC, so writing it changes nothing there.

**ReplayGain** tags let other players level songs: Navidrome and its Subsonic apps, and most desktop players, turn each song up or down by the gain written in the file. Downtify's own player doesn't need them (its volume normalization keeps its measurements to itself). With **Settings → Tags & lyrics → Write ReplayGain tags** on (it is off by default), each new download — from YouTube or Soulseek alike — is measured once its other tags are written, with FFmpeg's EBU R128 loudness measurement (the same one volume normalization uses), and gets a ReplayGain 2.0 track gain relative to -18 LUFS (written like `-6.52 dB`) and its peak as a linear ratio (like `0.977237`):

- MP3: the ID3 frames `TXXX:REPLAYGAIN_TRACK_GAIN` and `TXXX:REPLAYGAIN_TRACK_PEAK`;
- FLAC and Ogg Vorbis: the Vorbis comments `REPLAYGAIN_TRACK_GAIN` and `REPLAYGAIN_TRACK_PEAK`;
- M4A: the iTunes atoms `----:com.apple.iTunes:replaygain_track_gain` and `----:com.apple.iTunes:replaygain_track_peak`;
- Opus: only `R128_TRACK_GAIN`, as the Opus standard (RFC 7845) asks — the gain to -23 LUFS in 1/256 dB steps. The file's own output gain is left alone.

Measuring reads the whole file, so each song takes a few seconds longer. A song that can't be measured, or is silent, is still downloaded, just without these tags. Deemix downloads keep the tags Deemix wrote and aren't measured. Only the track gain is written: songs arrive one at a time, so there is no album gain. When you replace a song's audio (**Replace audio**, see above), the old track gain is dropped and, with the setting on, the new audio is measured. Files already in your library get the tags from **Library → Upgrade library → ReplayGain for older songs**. Writing them changes the file, so volume normalization measures it again the next time the library is analyzed.
