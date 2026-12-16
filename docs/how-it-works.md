---
icon: lucide/cog
---

# How It Works

Downtify's download pipeline has three stages:

```
Spotify embed  →  YouTube Music search  →  yt-dlp + ffmpeg + mutagen
  (metadata)         (audio match)          (download & tag)
```

## 1. Metadata — Spotify embed scraping

When you paste a Spotify URL, Downtify fetches the public `open.spotify.com/embed` page for that track, album or playlist. No Spotify account, API key or Premium subscription is needed — the embed page is publicly accessible.

For **tracks**, the embed returns: title, artist(s), album name, release year, duration and the cover image URL.

For **albums and playlists**, the embed returns the track list. Playlist embeds are capped at roughly 50–100 entries, so Downtify also requests the full list from Spotify's anonymous `api.spotify.com` endpoint with pagination to handle playlists with hundreds of songs.

::: info Per-track metadata enrichment
Playlist embed entries are missing the release year and use the playlist cover instead of each track's own album cover. For the [Playlist Monitor](features/playlist-monitor.md), Downtify re-fetches every new track individually to get the correct cover and year before downloading.
:::

## 2. Audio match — YouTube Music, then YouTube

Downtify uses [`ytmusicapi`](https://ytmusicapi.readthedocs.io/) to search YouTube Music for the best audio match. The search query is built from the track title and artist name.

A result is only accepted if its title resembles the source title and it shares at least one artist. Spotify's dash-style version suffix and YouTube Music's parenthesised one are treated as the same (`Tubarões - Ao Vivo` matches `Tubarões (Ao Vivo)`), and an artist credit YouTube Music packs into one entry (`A, B, and C`) is split before comparing. A leading "The" in artist names is ignored (`Eden Project` matches `The Eden Project`), and a title may match one ` - `-separated part of an upload's title (`くちづけDiamond - Kuchizuke Diamond`, `Game OST - Song Title - Artist`) as long as the other parts don't name a different version. Guest credits written into a title (`(feat. X)`, `[ft. X]`, `feat. X`) are left out when the titles don't match as written: the catalogs put them in different places and don't always name the same guests (`Song (feat. X, Y) (Metal Cover)` matches `Song (Metal Cover) (feat. X)`). Karaoke, cover, instrumental, sped-up/slowed, live (incl. `Ao Vivo`/`En Vivo`), acoustic, remix and other-language versions (e.g. `(Spanish Version)`) are rejected unless the source track is itself that version. Among the remaining results, the one whose duration is closest to Spotify's wins, with a bonus for a matching album name. If no result qualifies, the search is repeated with the words in the other order (`<title> <artist>` instead of `<artist> <title>`) — YouTube Music ranks results differently depending on word order, and some songs only show up near the top one way. If that also finds nothing and the album is known, the album's tracklist is scanned directly.

### Fallback to standard YouTube

Some songs are missing from YouTube Music, or only exist there as a different recording. So standard YouTube is searched too when:

- YouTube Music has **no acceptable match**, or
- its best match's duration is **more than 10 seconds** off from Spotify's — a strong hint that it's a different recording (e.g. a dubbed version with the same title).

Standard-YouTube results go through the same title, artist and version checks, and are never accepted more than 30 seconds off from Spotify's duration. A YouTube result replaces a weak YouTube Music match only when its duration is strictly closer; otherwise the YouTube Music match is kept, since its catalog uploads usually have the cleanest audio.

If neither site has an acceptable match, the track fails with `Could not find a YouTube match for '<title>'` rather than downloading the wrong song.

For YouTube URLs entered directly, this step is skipped — Downtify downloads that specific video.

**SoundCloud** is an optional audio source too (Settings → Audio sources, off by default): at its place in the source order it searches SoundCloud with its own title, artist and length checks, and for a pasted SoundCloud track link — whose title, artist and cover come from SoundCloud itself — it downloads that exact track. The SoundCloud page under Features has the details.

::: info Deezer links
A pasted Deezer track/album/playlist/artist link (`deezer.com/track/…`) works the same way a Spotify one does: Deezer's public REST API supplies the title, artist(s), album and cover, every track streams in full from YouTube before you download it, and this same step then matches it on YouTube Music/YouTube. Downtify has no Deezer discography resolver of its own beyond what Deezer's API already returns, so a Deezer link downloads and (for a playlist) gets its own M3U and cover art, but can't be watched by the [Playlist Monitor](features/playlist-monitor.md).
:::

## 3. Download & tag — yt-dlp + ffmpeg + mutagen

### Download

[yt-dlp](https://github.com/yt-dlp/yt-dlp) downloads the audio from YouTube (or SoundCloud, for a SoundCloud track). For YouTube, Downtify configures it to try several player clients in order (`tv_samsung`, `visionos`, `ios`, `android`, `web_embedded`, `mweb`, `web`, `tv`) to work around YouTube's bot-detection challenges. See [Environment Variables](getting-started/environment-variables.md) for advanced anti-bot options.

### Conversion

[ffmpeg](https://ffmpeg.org/) converts the raw audio to the selected format (MP3, FLAC, M4A, OGG or OPUS) at the selected bitrate.

### Tagging

[mutagen](https://mutagen.readthedocs.io/) writes the metadata into the converted file:

| Tag | Written |
|-----|---------|
| Title | Yes |
| Artist(s) | Yes, every credited artist, also one per value in an `ARTISTS` tag |
| Album artist | Yes, the album's own artist as the source credits it, else the first artist |
| Compilation flag | Only for an album the source credits to "Various Artists", or that an admin marks as one |
| Album | Yes |
| Year | Yes |
| Album art (JPEG) | Yes |
| Lyrics (plain + synced) | Yes, if lrclib returns a result |
| Explicit mark | Yes, when the song is flagged explicit (see [Explicit Marker](features/explicit-marker.md)) |

The exact ID3/Vorbis/MP4 tags used depend on the output format. See [Lyrics](features/lyrics.md) for details on how lyrics are embedded.

## Real-time progress

Downtify streams download progress to the browser over a **WebSocket** connection (`/api/ws`). As yt-dlp reports progress, the server broadcasts percentage and status updates to all connected clients. This means you see the progress bar move in real time — no polling, no page reload needed.

## File naming and organisation

The output filename is built from the template configured in Settings (default: `{artists} - {title}`). Characters that are invalid in filenames are stripped.

When *Organize by artist* is enabled, the file is placed inside a subfolder named after the album artist — or, for a track from a various-artists compilation, its first artist. Otherwise, single tracks go into the root of the downloads directory and playlist/album tracks go into a per-playlist or per-album subfolder. See [Several artists and compilations](features/file-organization.md#several-artists-and-compilations).
