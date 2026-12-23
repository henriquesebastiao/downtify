---
icon: lucide/life-buoy
---

# Troubleshooting

Common problems and what fixes them. Most download failures come down to one of the first two entries.

## A track with explicit content won't download

**Symptom** — the download fails and the queue shows a message about the track being age-restricted, or (on older versions) a raw error like:

```
Error: ERROR: [youtube] <id>: Sign in to confirm your age.
This video may be inappropriate for some users.
```

**Cause** — YouTube only serves age-restricted (explicit) tracks to a signed-in adult account. Downtify downloads anonymously by default, so YouTube refuses.

**Fix** — supply YouTube cookies: **Settings** (⚙️) → **YouTube cookies** → **Upload cookies.txt**. See [YouTube Cookies](features/youtube-cookies.md) for how to export the file.

If it still fails with cookies configured, the cookies are stale or the account itself hasn't completed Google's age verification. Export a fresh file from a browser logged into a verified account and upload it again.

## Downloads fail, time out, or never start

**Symptom** — downloads fail for seemingly ordinary tracks, sometimes with "Sign in to confirm you're not a bot" or a format/extraction error.

**Cause** — YouTube throttles and challenges requests it considers automated. This is much more common on a VPS or behind a VPN than on a home connection.

**Fix**, in order of how often it helps:

1. **Upload a `cookies.txt`** ([YouTube Cookies](features/youtube-cookies.md)). An authenticated session is challenged far less often. This is the single most effective fix.
2. **Add a delay between downloads** — **Settings** → _Delay between downloads_ (try 5–15 s) and lower _Parallel downloads_. Hammering YouTube with a whole playlist at once is what triggers rate limiting.
3. **Force IPv4** — set `DOWNTIFY_FORCE_IPV4=1` if your host advertises IPv6 but can't actually route it (shows up as DNS/`EAI_AGAIN` errors).
4. **Update the image** — `docker compose pull && docker compose up -d`. YouTube changes its defenses often and each release ships a newer `yt-dlp`.

## A cookies.txt on Windows / Docker Desktop isn't picked up

**Symptom** — `DOWNTIFY_COOKIES_FILE` is set but Downtify behaves as if there were no cookies.

**Cause** — the path is a _container_ path. A Windows path like `C:\Users\me\cookies.txt` means nothing inside the container, and the file must be bind-mounted before the variable can point at it.

**Fix** — skip the variable entirely and upload the file through **Settings** → **YouTube cookies**. That path needs no mounts and works identically on every platform.

If you'd rather keep the variable, mount the file and point at the mount target, not the host path:

```yaml
volumes:
  - ./cookies.txt:/cookies.txt:ro
environment:
  - DOWNTIFY_COOKIES_FILE=/cookies.txt
```

## The cookie upload button is greyed out

`DOWNTIFY_COOKIES_FILE` is set, so that deployment manages its own cookie file and the web UI stays read-only on purpose. Remove the variable (and recreate the container) to manage cookies from the UI.

## Uploaded cookies disappeared after updating the container

The uploaded file lives in Downtify's data directory (`/data`). If that directory isn't a named volume or bind mount, everything in it — settings and the Playlist Monitor database included — is lost when the container is recreated:

```yaml
volumes:
  - ./downloads:/downloads
  - downtify_data:/data # ← keep this
```

## "cookies.txt is invalid" when uploading

Downtify validates the file on upload. It must be a **Netscape** cookie jar: one cookie per line, fields separated by tabs, optionally with `#` comments. A JSON export, a spreadsheet, or a copied `Cookie:` header is rejected.

Use a browser extension that exports the Netscape format (see [YouTube Cookies](features/youtube-cookies.md)) and export while the tab is on `youtube.com`.

## A playlist re-downloads tracks I already have

Downtify records every auto-downloaded track in its database, so moving files elsewhere on disk does not trigger a re-download. A track is only re-downloaded after an hourly check finds its file genuinely missing from the downloads directory. See [Playlist Monitor](features/playlist-monitor.md#how-it-works).

With **Download again if the file exists** off, a song the library already holds under another Spotify id (a remaster or re-release swapped into the playlist) is linked rather than downloaded again; with it on, every new id is downloaded. A file that a playlist refresh deletes because its tags don't match the playlist's song is re-downloaded from a different upload, not the same one again (for files downloaded since 3.12, which record the upload they came from).

If files vanish on every restart, the `/downloads` volume isn't persisted — same fix as above.

## A Spotify mix downloads songs that aren't in my mix

Daily Mixes, Discover Weekly, Release Radar and Spotify's other "made for you" playlists show your songs only to you, signed in. Downtify reads Spotify without an account, so it gets the version Spotify shows someone who isn't signed in, which can hold completely different songs. Copy the mix's songs into a playlist of your own on Spotify and watch that one instead. See [Spotify mixes made for you](features/playlist-monitor.md#spotify-mixes-made-for-you).

## Spotify playlists stop loading

Downtify reads Spotify signed out, the way Spotify's own web player does. Each request names its query by a code from that player, and Spotify changes those codes now and then. When Spotify stops accepting one (it answers `PersistedQueryNotFound`), Downtify:

1. opens `open.spotify.com`, reads the player's script (and, for an artist's full discography, the part of the player that loads it) and finds the current code;
2. sends the request again with it, and keeps the code in `<data>/spotify_hashes.json` so it is used from then on, also after a restart.

The log says `Spotify changed the fetchPlaylist query; using its new code …`, and the **Spotify** [notification](features/notifications.md) says "Fixed by itself". Looking for a code happens at most once every 10 minutes per query.

If the player no longer has that query at all, the log says `Spotify refuses the … query and no new code was found` and the notification says "Reading Spotify is broken". Then Spotify playlists, watches and artist pages fail until a Downtify update follows Spotify's change. A learnt code is only used over the built-in code it replaced, so an update that ships newer codes uses those.

## Deezer features stop working

Deezer announced that in January 2027 it ends access to its public API (`api.deezer.com`) for apps without an account. Downtify reads that API without an account. From that day, other free services take its place by themselves:

- an album's track list (**Complete album** and the Doctor's incomplete albums) comes from Apple Music, or YouTube Music when Apple Music doesn't have the album;
- an artist watch with **Artist Watch also reads Deezer** on reads the artist's releases from Apple Music. A watch you already had doesn't download what was out by then, and label compilations, live albums and remixes follow the watch's release kinds;
- an ISRC comes from Spotify for a song from Spotify, otherwise from Apple Music, by the same rules as before: when it isn't certain, none is written;
- the 30-second clip of a song without one of its own comes from Apple Music;
- Deemix finds a Deezer song with your own Deemix server's search.

These stop, because nothing else knows what a Deezer link points at or how popular a song is on Deezer:

- pasted Deezer links and watched Deezer playlists (the songs you have stay);
- star ratings.

Downtify asks Apple Music at most once a second, so the Doctor's first check of a big library takes longer than with Deezer: a little over a second per album.

[Discover](features/discover.md), the [Finder](features/finder.md) and [Charts](features/charts.md) keep working. They change over by themselves: search, artist pages, similar artists and albums come from YouTube Music, and Charts shows what Apple Music plays most in the country of your browser's language, with YouTube Music's top artists and playlists. YouTube Music has no record label, genres or exact release date, so those lines are missing from an album.

When Deezer answers twice in a row that it wants a sign-in, Downtify counts its API as closed. A notice at the top of every page says so, the **Deezer** [notification](features/notifications.md) is sent once, a Deezer link says why it no longer opens, artist watches read Apple Music instead and scheduled star-rating runs wait. Downtify then asks Deezer once an hour. As soon as it answers, everything starts again by itself and the notification says "answers again".

## "Could not find a YouTube match for '…'"

Neither YouTube Music nor standard YouTube returned a result that passed the matcher's checks — title resembling the source, at least one shared artist, not a karaoke/cover/live/other-language version, and a duration within 30 seconds of Spotify's. See [How it works](how-it-works.md#fallback-to-standard-youtube).

This usually means the song genuinely isn't on YouTube, or is only uploaded under a very different title or artist credit. If you can find the right video yourself, paste its YouTube URL into the search bar to download that exact video.

## Downloaded audio has the wrong metadata or cover

Downtify resolves metadata from Spotify and matches the audio on YouTube Music. A mismatch usually means the match landed on a cover, remix or live version. Downloading from the Spotify **album** link rather than a search result gives the matcher much more to work with (track number, album, release type).

## Still stuck?

Open an issue at [github.com/henriquesebastiao/downtify/issues](https://github.com/henriquesebastiao/downtify/issues) with:

- the Downtify version (shown at the bottom of the sidebar, and in **Settings → About**),
- the container logs around the failure (`docker compose logs downtify`),
- and whether cookies are configured.

The quickest way to give all of that at once: **Settings → About → Export diagnostics** downloads one file with the version, settings and recent logs, secrets removed (see [Export Diagnostics](features/diagnostics.md)). Attach it to the issue.
