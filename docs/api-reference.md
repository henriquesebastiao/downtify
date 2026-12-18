---
icon: material/api
---

# API Reference

Downtify exposes a JSON REST API used by the web UI and the mobile apps. All endpoints are served on the same port as the web UI (default: **8000**).

Every endpoint needs a signed-in user except a few public ones — see [Server and sign-in](#server-and-sign-in) for which credentials each needs (admins can do everything, normal users less), [Accounts and activity](#accounts-and-activity) for users and the activity log, and [Mobile API (v1)](#mobile-api-v1) for the apps' own routes.

## General

### `POST /api/proxy/test`

Admin. Checks the configured outbound proxy by requesting the Tor Project's status endpoint. The response includes whether the route was reachable and whether the exit was recognized as Tor; it never includes the observed public IP. It does not make a direct request when no proxy is configured or the test host is bypassed.

### `GET /api/health`

Liveness probe: the Docker `HEALTHCHECK` polls it. No credentials needed.

**Response:** `200` with `{"status": "ok", "version": "3.10.0"}` once the server answers requests.

With PostgreSQL ([`DATABASE_URL`](../getting-started/environment-variables.md#database)), the server also checks that the database answers. When it can't be reached, the response is `503` with `{"status": "database_unavailable"}`. On SQLite nothing changes: the answer is always `200` as above.

### `GET /api/version`

Returns the current Downtify version as a plain string.

**Response:** `"2.6.0"`

---

### `GET /api/check_update`

Result of the last hourly check against [GitHub Releases](https://github.com/henriquesebastiao/downtify/releases) — powers the update notice in the sidebar (and the **More** sheet on phones). The request to GitHub happens on a background loop, never on this endpoint's own request; this just reads whatever that loop last found.

**Response:**

```json
{
  "current_version": "2.11.0",
  "latest_version": "2.12.0",
  "update_available": true,
  "release_url": "https://github.com/henriquesebastiao/downtify/releases/tag/2.12.0",
  "last_checked": "2026-09-13T07:06:16.610181+00:00"
}
```

Returns `null` in the brief window right after startup, before the first check has completed. If the check to GitHub fails (network issue, rate limit), the previous result — or `latest_version: null` if there hasn't been a successful one yet — carries over until the next hourly attempt; this endpoint itself never fails because of it.

---

## Search & resolve

### `GET /api/songs/search`

Search YouTube Music by free text.

| Parameter | Type   | Required | Description  |
| --------- | ------ | -------- | ------------ |
| `query`   | string | yes      | Search query |

**Response:** Array of song objects (up to 20 results). Each YouTube Music row also carries `album_url` (its album on YouTube Music, `""` when it has none) and `artist_urls` (`{name: YouTube Music channel URL}` for each credited artist that has a channel); the search page links a row's album and artist names to them.

When YouTube Music returns nothing and slskd is an enabled audio source, the response is a single placeholder song built from the query itself (`"source": "text_search"`; `Artist - Title` is split into artist and title), so it can still be downloaded from Soulseek.

---

### `GET /api/discover/chart`

Deezer's own global chart (no genre filter, no auth) — top tracks, albums, artists and playlists, for the [Charts](features/charts.md) page.

| Parameter | Type    | Required | Description                         |
| --------- | ------- | -------- | ----------------------------------- |
| `limit`   | integer | no       | Rows per section, 1–50 (default 25) |

**Response:**

```json
{
  "tracks": [
    /* song objects, "source": "deezer", plus "preview_url" when Deezer offers a 30s clip */
  ],
  "albums": [
    {
      "album_id": "…",
      "name": "…",
      "artist": "…",
      "cover_url": "https://…",
      "url": "https://www.deezer.com/album/…",
      "source": "deezer"
    }
  ],
  "artists": [
    {
      "artist_id": "…",
      "name": "…",
      "cover_url": "https://…",
      "url": "https://www.deezer.com/artist/…",
      "source": "deezer"
    }
  ],
  "playlists": [
    {
      "playlist_id": "…",
      "name": "…",
      "owner": "…",
      "cover_url": "https://…",
      "url": "https://www.deezer.com/playlist/…",
      "source": "deezer"
    }
  ]
}
```

Track rows download the same way a search result does — Downtify has no Deezer discography resolver, so `POST /api/download/url` takes a `"source": "deezer"` row's body as-is instead of trying to parse its `url` as a Spotify/YouTube link (the same escape hatch a `text_search` row above uses), and matches it on YouTube Music/YouTube by title, artist and length. A track's `preview_url`, when present, is a 30-second MP3 clip Deezer streams directly (`https://` only) — the web UI plays it with the same preview player an artist's Spotify top songs use; it's `""` when Deezer has no clip for that track. Album, artist and playlist rows are read-only summaries — their `url` only opens the item on `deezer.com`. `502` when Deezer can't be reached or refuses the request.

---

### `GET /api/finder/search`

Free-text search on Deezer alone, for the [Finder](features/finder.md) page.

| Parameter | Type    | Required | Description                                              |
| --------- | ------- | -------- | -------------------------------------------------------- |
| `query`   | string  | yes      | Search query (blank → empty lists, no request to Deezer) |
| `limit`   | integer | no       | Rows per section, 1–50 (default 25)                      |

**Response:**

```json
{
  "songs": [
    /* song objects like /api/discover/chart's tracks, plus "deezer_artist_id" and "deezer_album_id" */
  ],
  "albums": [
    {
      "album_id": "…",
      "name": "…",
      "artist": "…",
      "artist_id": "…",
      "cover_url": "https://…",
      "release_type": "Album",
      "track_count": 14,
      "explicit": false,
      "url": "https://www.deezer.com/album/…",
      "source": "deezer"
    }
  ],
  "artists": [
    {
      "artist_id": "…",
      "name": "…",
      "cover_url": "https://…",
      "fans": 5212632,
      "album_count": 36,
      "url": "https://www.deezer.com/artist/…",
      "source": "deezer"
    }
  ]
}
```

Songs download the same way chart tracks do. Albums and artists are extras: when their part of the search fails they come back empty, while a failed song search is a `502`.

---

### `GET /api/finder/artist`

Everything the Finder's artist column shows.

| Parameter   | Type   | Required | Description                        |
| ----------- | ------ | -------- | ---------------------------------- |
| `artist_id` | string | yes      | Deezer artist id (digits)          |
| `lang`      | string | no       | Language of the bio (default `en`) |

**Response:** `{artist_id, name, cover_url, fans, album_count, url, source, bio, social, related, top_songs}`. `bio` is plain text, paragraphs separated by a blank line (the same cleanup a saved [artist bio](features/artist-images.md) gets). `social` holds `twitter`, `facebook`, `website` and `instagram` links. `related` lists up to 20 artists shaped like the search's artists, and `top_songs` lists their 10 most-played tracks shaped like the search's songs. Only the artist itself is required: the bio, related artists and top songs come back empty when fetching them fails. `502` when the artist doesn't resolve.

---

### `GET /api/finder/artist/songs`

A Deezer artist's songs, shaped like a Finder search — Discover's **Find songs**.

| Parameter   | Type   | Required | Description                     |
| ----------- | ------ | -------- | ------------------------------- |
| `artist_id` | string | yes      | Deezer artist id (digits)       |
| `name`      | string | yes      | The artist's name, searched for |

**Response:** `{songs, albums, artists}` like [`GET /api/finder/search`](#get-apifindersearch), with `albums` and `artists` always empty. Deezer is searched for `name` (up to 3 pages of 100 results) and only the songs whose main artist is `artist_id` are kept, in Deezer's order. Deezer's field search (`artist:"..."`) would be the direct way, but it finds no tracks at all today. `502` when Deezer can't be reached or refuses.

---

### `GET /api/finder/artist/albums`

| Parameter   | Type   | Required | Description               |
| ----------- | ------ | -------- | ------------------------- |
| `artist_id` | string | yes      | Deezer artist id (digits) |

**Response:** The artist's whole discography, most recent first, as album rows like the search's, plus `release_date`, `year` and `fans`. Deezer's discography listing carries no track count, so `track_count` is `null` until Downtify has looked it up (see below).

---

### `GET /api/finder/albums/track_counts`

| Parameter | Type   | Required | Description                                  |
| --------- | ------ | -------- | -------------------------------------------- |
| `ids`     | string | yes      | Comma-separated Deezer album ids, 50 at most |

**Response:** `{"<album id>": <track count>}`, for the albums Deezer answered for. A lookup that fails, such as a rate limit, is left out so it can be asked again. It costs one small request per album, throttled to stay under Deezer's quota of 50 requests per 5 seconds, and counts are cached for the life of the process.

---

### `GET /api/finder/album`

| Parameter  | Type   | Required | Description              |
| ---------- | ------ | -------- | ------------------------ |
| `album_id` | string | yes      | Deezer album id (digits) |

**Response:** `{album_id, name, artist, artist_id, cover_url, release_date, year, label, genres, duration, track_count, fans, release_type, explicit, upc, url, contributors, source, tracks}`. `contributors` is a list of `{artist_id, name, role}` objects. `tracks` holds song objects numbered like a resolved album's (`track_number`, `album_track_total`), each with its `preview_url`. `502` when the album doesn't resolve.

---

### `GET /api/song/url`

Resolve a Spotify, YouTube Music, Deezer or SoundCloud URL to metadata.

| Parameter | Type   | Required | Description                                                                                                                                                                                                                                                             |
| --------- | ------ | -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `url`     | string | yes      | Spotify track, album or playlist URL; a YouTube / YouTube Music video, album, playlist or artist URL; a Deezer track, album, playlist or artist URL (`deezer.com/track/…`); or a SoundCloud track URL (`soundcloud.com/<user>/<track>`, or a private `…/s-<token>` one) |

**Response:**

- **Track URL** → single song object. A Deezer track's song object also carries `preview_url` - a 30-second MP3 clip Deezer streams (`https://` only), or `""` when it has none. A SoundCloud track's has `"source": "soundcloud"`, `song_id` `soundcloud:<id>`, and `url`/`soundcloud_url` set to the canonical track URL (no query string); its `album_name` is the title unless SoundCloud names an album. See [SoundCloud](features/soundcloud.md).
- **Album URL** → array of song objects
- **Playlist URL** → array of song objects. For a YouTube Music playlist (`…/playlist?list=…`), every song is pinned to the playlist's own video (`youtube_id`), and for uploads the artist/title are taken from an `Artist - Title` video title. See [YouTube Music playlists](features/playlist-monitor.md#youtube-music-playlists).
- **Artist URL** (YouTube Music `…/channel/UC…`/`…/@handle`, or Deezer `deezer.com/artist/…`) → array of release summaries. `404` if a YouTube Music handle doesn't belong to an artist.

`GET /api/url` is an alias for this endpoint.

---

### `GET /api/url/resolve`

Resolve a pasted link to a single object describing what it points at — used by the web UI's link page. Accepts the same URLs as [`GET /api/song/url`](#get-apisongurl), plus Spotify artist URLs.

| Parameter | Type   | Required | Description                                                                                                                                                                                             |
| --------- | ------ | -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `url`     | string | yes      | Spotify track, album, playlist or artist URL; a YouTube / YouTube Music video, album, playlist or artist URL; a Deezer track, album, playlist or artist URL; or a SoundCloud track URL (`kind` `track`) |

**Response:**

```json
{
  "kind": "album",
  "name": "Whenever You Need Somebody",
  "subtitle": "Rick Astley",
  "cover_url": "https://…",
  "year": "1987",
  "tracks": [/* song objects */],
  "albums": []
}
```

`kind` is `track`, `album`, `playlist` or `artist`. A track or collection fills `tracks` (Spotify songs carry `preview_url`, their 30-second clip, or `""` — for a long playlist only the first tracks the embed lists have one; see [`GET /api/preview`](#get-apipreview) for the rest; Deezer songs carry Deezer's own clip); an artist fills `albums` with release summaries instead, and, for YouTube Music, `subtitle` carries the artist description (it is empty for Spotify and Deezer). A Spotify artist's releases come from the Spotify web player's discography query; if that stops resolving, a shorter list (every album, the latest singles) is returned instead, and `albums` is empty when both fail. YouTube Music and Deezer both have a real discography endpoint, so neither needs that fallback. An artist's songs come from [`GET /api/artists/top_songs/url`](#get-apiartiststop_songsurl). `400` for a URL that isn't a supported link, `404` when the link resolves to nothing (e.g. a handle that isn't an artist, or a Deezer id Deezer doesn't recognize), `502` when the upstream lookup fails.

---

### `GET /api/artists/top_songs/url`

An artist's most popular songs, for the web UI's [Top Songs](features/top-songs.md) page.

| Parameter | Type   | Required | Description                                                                                                                                             |
| --------- | ------ | -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `url`     | string | yes      | Spotify artist URL (`open.spotify.com/artist/…`), YouTube Music artist URL (`/channel/UC…` or `/@handle`), or Deezer artist URL (`deezer.com/artist/…`) |

**Response:**

```json
{
  "source": "spotify",
  "artist_id": "0p4nmQO2msCgU4IF37Wi3j",
  "name": "Avril Lavigne",
  "cover_url": "https://…",
  "songs": [/* song objects, most popular first */]
}
```

`source` is `spotify`, `youtube` or `deezer`. Songs also carry `play_count`, an integer, when the source reports one (left out otherwise - Deezer never does). Spotify's is the exact total. YouTube Music only reports a rounded figure (`4.4M plays`), so its `play_count` is an approximation (`4400000`) and the song also has `play_count_approx: true`. Spotify returns the artist's own _Popular_ shelf (up to 10 songs); YouTube Music returns the head of the artist's _Top songs_ playlist (up to 50); Deezer returns its own "top" ranking (up to 50). `400` for a URL that isn't an artist link, `404` when a YouTube Music handle doesn't resolve to an artist, `502` when the upstream lookup fails.

---

### `GET /api/artists/top_songs/spotify`

The first five Spotify top songs of an artist in your Library, for the [Top songs tab](features/top-songs.md#on-an-artists-library-page) of their page. They're read from `<downloads>/.metadata/ArtistTopSongs/<Artist>.topsongs.json` while that file is fresh (7 days); with no file yet they're fetched from Spotify and saved (a few seconds), and a file older than that is returned right away with `"stale": true` while a refresh runs in the background (ask again a few seconds later for the fresh one, as the web UI does). The Spotify artist comes from the artist's profile (`platforms_id.spotify`).

| Parameter | Type   | Required | Description                                  |
| --------- | ------ | -------- | -------------------------------------------- |
| `name`    | string | yes      | Artist name, exactly as shown in the Library |

**Response:** the same shape as [`GET /api/artists/top_songs/url`](#get-apiartiststop_songsurl) for Spotify, plus when the songs were fetched:

```json
{
  "schema": 2,
  "source": "spotify",
  "artist_id": "6XyY86QOPPrYVGvF9ch6wz",
  "name": "Linkin Park",
  "cover_url": "https://…",
  "fetched_at": "2026-09-24T10:12:03+00:00",
  "stale": false,
  "songs": [/* five song objects, most popular first */]
}
```

Each song object also has `preview_url`: the 30-second clip Spotify's own player offers for the song (`https://p.scdn.co/mp3-preview/…`, MP3), or `""` when there is none. Downtify only passes on an `https` link on `p.scdn.co`. `schema` is the file's layout; a file of an older one is treated as stale.

| Status | When                                        |
| ------ | ------------------------------------------- |
| `400`  | `name` is blank.                            |
| `404`  | The artist has no Spotify id saved yet.     |
| `502`  | Nothing saved and Spotify couldn't be read. |

---

## Artist photo, banner & bio

Manual picker for an artist's profile photo and banner, plus their profile data (bio, social links, related artists) — see [Artist photo, banner & bio](features/artist-images.md). Images are saved as sidecar files under `<downloads>/.metadata/ArtistImage/` and `<downloads>/.metadata/ArtistBannerImage/`, served directly from the existing `/downloads` static mount; profile data lives in `<downloads>/.metadata/ArtistData/`.

### `GET /api/artists/art`

Whether an artist has a saved photo and/or banner.

| Parameter | Type   | Required | Description                                  |
| --------- | ------ | -------- | -------------------------------------------- |
| `name`    | string | yes      | Artist name, exactly as shown in the Library |

**Response:**

```json
{
  "photo_url": "/downloads/.metadata/ArtistImage/Avril Lavigne.jpg",
  "photo_version": 1758700000123,
  "banner_url": null,
  "banner_version": null
}
```

Either URL is `null` (and its version with it) when that image hasn't been saved yet.

A saved image keeps the same URL every time it's replaced, so a browser that already has it would never ask for the new one. `photo_version` and `banner_version` - the file's modified time, in milliseconds - change exactly when the file does: put them in the URL as `?v=<version>` (the web UI does) and a replaced photo shows up at once, while an untouched one stays cached.

---

### `POST /api/artists/art/bulk`

The same answer for many artists at once, so a page listing them (the Library's _Artists_ tab) doesn't send one request per tile.

**Request body:** `{ "names": ["Avril Lavigne", "Evanescence"] }`

**Response:** `{ "<name>": { "photo_url": …, "photo_version": …, "banner_url": …, "banner_version": … } }`, one entry per distinct, non-blank name, each shaped like the response above. A body without a `names` list gets `{}`.

---

### `GET /api/artists/art/search`

Free-text artist photo candidates from YouTube Music and Deezer.

| Parameter | Type   | Required | Description                              |
| --------- | ------ | -------- | ---------------------------------------- |
| `name`    | string | yes      | Search query (usually the artist's name) |

**Response:** array of `{ "source": "youtube" | "deezer", "name": "…", "image_url": "…" }`, largest image each source offers.

---

### `GET /api/artists/art/spotify_candidate`

A Spotify photo or banner candidate. The artist is resolved from one already-downloaded track when that track came from Spotify (the most reliable route), otherwise from an exact-name search on Spotify - see [Artist photo, banner & bio](features/artist-images.md#spotify).

| Parameter | Type   | Required | Description                                                                                                 |
| --------- | ------ | -------- | ----------------------------------------------------------------------------------------------------------- |
| `file`    | string | no       | Library-relative path of one of the artist's tracks (as returned by `GET /tracks`)                          |
| `name`    | string | no       | Artist name, used for an exact-name Spotify search when `file` is missing or wasn't downloaded from Spotify |
| `kind`    | string | no       | `"photo"` (default) or `"banner"` - these are different Spotify images, not the same one reused             |

**Response:** `{ "source": "spotify", "name": "…", "image_url": "…" }`, or `{}` when neither `file` nor `name` resolves a Spotify artist, or (for `kind=banner`) the artist has no banner set.

---

### `POST /api/artists/art/from_url`

Fetch an image and save it as an artist's photo or banner — used both for a picked search result and a pasted image link.

**Request body:**

```json
{ "name": "Avril Lavigne", "kind": "photo", "image_url": "https://…" }
```

`kind` is `"photo"` or `"banner"`.

**Response:** `{ "url": "/downloads/.metadata/ArtistImage/Avril Lavigne.jpg" }`. `400` when `name`/`kind` are missing or invalid, or the URL doesn't resolve to a real image.

---

### `POST /api/artists/art/upload`

Save an uploaded photo or banner. The body is the **raw image file**, not multipart form-data — same idea as `POST /api/cookies`.

| Parameter | Type   | Required | Description             |
| --------- | ------ | -------- | ----------------------- |
| `name`    | string | yes      | Artist name             |
| `kind`    | string | yes      | `"photo"` or `"banner"` |

**Response:** `{ "url": "…" }`.

| Status | Meaning                                                        |
| ------ | -------------------------------------------------------------- |
| `400`  | `kind` isn't `photo`/`banner`, or the body isn't a real image. |
| `413`  | Larger than 15 MB.                                             |

---

### `DELETE /api/artists/art`

Remove a saved photo or banner.

| Parameter | Type   | Required | Description             |
| --------- | ------ | -------- | ----------------------- |
| `name`    | string | yes      | Artist name             |
| `kind`    | string | yes      | `"photo"` or `"banner"` |

**Response:** `{ "removed": true }` when a file was deleted, `{ "removed": false }` when there was nothing to remove. `400` when `kind` isn't `photo`/`banner`.

---

### `GET /api/artists/photo-proxy`

A **display-only** photo for an artist that has no saved photo, used for the tiles in the artist page's _Related_ tab, for the artists in the Library's _Artists_ grid, for the round photo on an artist's own page, for the artists on the Monitor's _Artists_ tab, for the artists Discover suggests and the Finder shows, for the artists in the search page's results, and for the photo of a pasted artist link, whenever nobody picked a photo for them. It is a relay, not a way to get a photo to keep: the image is fetched from Deezer (or, for a search result or an artist link, the platform it came from), sent to your browser and forgotten - nothing is written to your downloads folder, and only the artist-name → Deezer image link is remembered (in memory, for three hours). To actually save a photo for an artist use the picker (`POST /api/artists/art/from_url`).

| Parameter | Type   | Required | Description                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| --------- | ------ | -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `name`    | string | yes      | Artist name - matched against Deezer's results exactly (ignoring case and the characters a file name can't hold, so `ACDC` finds `AC/DC`), so a near-match never shows someone else's face. When several Deezer artists share the name, the one with the most fans is used                                                                                                                                                                                                                                                                                                                                                                                                                |
| `url`     | string | no       | The artist's picture, when the page already has it — Deezer's (Discover's suggestions, the Finder), YouTube Music's (the search page) or Spotify's, Deezer's or YouTube Music's (a pasted artist link) — **base64url-encoded** (RFC 4648 §5, `=` padding optional) so the address travels as one plain query value. It is relayed as the photo, with no search by name. Only an `https://` address on Deezer's image CDN (`*.dzcdn.net`), one of YouTube Music's image hosts (`lh3.googleusercontent.com`, `yt3.googleusercontent.com`, `yt3.ggpht.com`) or Spotify's (`i.scdn.co`, `image-cdn-*.spotifycdn.com`) is accepted; anything else, or a value that isn't base64url, is a `400` |

**Response:** the image bytes with `Cache-Control: public, max-age=10800` and an `ETag`, so the browser holds on to it for three hours. If a photo is already saved for that artist, that local file is sent instead, without browser caching (`Cache-Control: no-cache`), so a newly picked photo shows up right away. `404` (also cacheable for three hours) when Deezer has no exact match, or when the matched artist has no photo on Deezer (it only has a generic placeholder picture, which is never returned).

Only a real answer is ever cached. If something goes wrong - Deezer can't be reached, it refuses because of its limit of 50 requests per 5 seconds, or the image download breaks - the answer is `503` with `Cache-Control: no-store`: nothing about it is kept, by the server or by the browser, so the next time the page asks (opening it again, or a reload) the photo simply comes through.

---

### `GET /api/artists/profile`

An artist's saved profile: bio, origin, formation year, genre, group flag, banner hero colour, social links, related artists, platform ids, and which image their current photo/banner is (`current_cover`/`current_cover_banner`: the path of the URL it was downloaded from, e.g. `/image/ab67…`, without host or query; `upload` for an uploaded one; empty for none - an older profile may still hold the source name, such as `spotify`, instead) — see [Artist photo, banner & bio](features/artist-images.md#fetching-a-bio-automatically).

| Parameter | Type   | Required | Description                                  |
| --------- | ------ | -------- | -------------------------------------------- |
| `name`    | string | yes      | Artist name, exactly as shown in the Library |

**Response:**

```json
{
  "name": "Avril Lavigne",
  "bio": "",
  "origin": "",
  "born_or_formed": "",
  "genre": "",
  "is_group": null,
  "banner_bg_color": "",
  "platforms_id": {
    "spotify": "",
    "youtubemusic": "",
    "deezer": "",
    "applemusic": ""
  },
  "social": {
    "twitter": "",
    "facebook": "",
    "website": "",
    "instagram": "",
    "youtube": ""
  },
  "related_artists": [],
  "current_cover": "",
  "current_cover_banner": ""
}
```

A blank skeleton (as above) when nothing has been saved for this artist yet - never `404`. `origin`/`born_or_formed`/`genre`/`is_group`/`banner_bg_color` only ever come from Apple Music. `genre` is one localized name (e.g. `Hard rock` / `Alternativo` in `pt-BR`, `Alternative` in `en`) and follows the `lang` of the last fetch; the others aren't translated, so they stay the same across a re-fetch in a different `lang`. `bio` is plain text - blank lines between paragraphs, single line breaks kept, no HTML and no bullet characters (each item of Apple Music's `•` list becomes its own paragraph, Deezer's HTML is flattened). Never seeds a profile that doesn't exist yet - see `POST .../ensure` below for that.

---

### `POST /api/artists/profile/ensure`

Seeds a brand-new artist's profile automatically the first time it's needed (e.g. opening their Library page) - a no-op past the very first call for a given artist, so it's safe to call on every visit. Saves a photo and/or banner from Spotify (resolved from one of `track_files` already downloaded from there, else by an exact-name search on Spotify), falling back to an exact YouTube Music name match when Spotify has nothing - but only the ones enabled by the `download_cover_art_artist` (photo) and `download_cover_art_artist_banner` (banner) [settings](#post-apisettingsupdate); with both off (the default) no image is saved. Then fetches bio/origin/social/platform-ids the same way `POST .../bio` does - the profile JSON is always written, whatever those settings say, once Apple Music and Deezer have _answered_. If either of them fails (unreachable, over its limit), nothing is written - no JSON, no image - and the blank profile is returned, so the next call tries again; a service saying it doesn't know the artist is an answer. The same seeding also runs in the background when a download finishes (see [Artist photo, banner & bio](features/artist-images.md#when-a-download-finishes)).

**Request body:**

```json
{
  "name": "Avril Lavigne",
  "lang": "pt-BR",
  "track_files": ["Avril Lavigne/Let Go/Complicated.mp3"]
}
```

`track_files` is optional (an empty/omitted list just skips the Spotify/YouTube Music image seeding, everything else still runs).

**Response:** the same shape as `GET /api/artists/profile`. Never raises for an artist nothing could be found for - it still saves a (mostly empty) profile file so later calls take the fast, no-op path instead of repeating the lookup on every visit.

---

### `POST /api/artists/profile/bio/preview`

One service's biography text, **without saving anything** - what the artist edit modal's _Fetch from Apple Music_ / _Fetch from Deezer_ links use to fill the text box, so the user decides whether to keep it (with `PUT /api/artists/profile/bio`). Unlike `POST /api/artists/profile/bio`, it doesn't touch the profile at all: no bio, no other field, and an artist id it had to look up isn't cached.

**Request body:**

```json
{ "name": "Avril Lavigne", "lang": "pt-BR", "source": "deezer" }
```

`source` is required: `"applemusic"` or `"deezer"`, with no fallback to the other one. `lang` works as in `POST /api/artists/profile/bio`.

**Response:** `{ "bio": "…" }` - the same plain text a saved bio has (blank lines between paragraphs, no HTML, no bullets). `400` with a `detail` when that service has no biography for the artist, the name is blank, or `source` is anything else.

---

### `POST /api/artists/profile/bio`

Fetch an artist's bio and save it. Apple Music is the primary source (also brings origin, formation year, group flag and the banner hero colour) by exact, case-insensitive name match against the public iTunes Search API - its resolved artist id is cached in the profile and reused on later calls. Deezer is the secondary source, used to fill the bio in only when Apple's is empty for that artist/language, and is the only source for social links and related-artist names, which it always contributes when it has a match.

**Request body:**

```json
{ "name": "Avril Lavigne", "lang": "pt-BR", "source": "deezer" }
```

`source` is optional and chooses whose biography _text_ is saved: `"applemusic"` or `"deezer"` use only that service's bio (no fallback to the other one; a `400` `detail` says which service has none, and the saved bio is left as it was), while `"auto"` - the default, and what `POST .../ensure` does - saves Apple Music's bio and falls back to Deezer's only when Apple Music has none. Every other field is fetched the same way whatever `source` is; an unknown value is a `400`.

`lang` affects the bio text itself, not just formatting - but for Apple Music it's not a simple header: each supported language is tied to a specific Apple Music storefront (e.g. `pt-BR` uses the Brazil storefront, `el` uses Greece's), and a language with no working storefront (`bg`) falls back to whatever that artist's default-language bio is.

**Response:** the same shape as `GET /api/artists/profile`, with `bio` updated - plus `origin`/`born_or_formed`/`genre`/`is_group`/`banner_bg_color`/`platforms_id.applemusic` when Apple Music had a match, and `social` (only fields that are still empty - a link already saved, typed by hand or fetched earlier, is never replaced)/`related_artists`/`platforms_id.deezer` when Deezer had one. `400` only when neither source matched this artist at all.

---

### `DELETE /api/artists/profile/bio`

Clear only the saved bio text. Everything else - `origin`, `born_or_formed`, `is_group`, `banner_bg_color`, `social`, `related_artists` and `platforms_id` (including the cached ids) - is left as-is, so fetching again later doesn't need to search by name.

| Parameter | Type   | Required | Description                                  |
| --------- | ------ | -------- | -------------------------------------------- |
| `name`    | string | yes      | Artist name, exactly as shown in the Library |

**Response:** the same shape as `GET /api/artists/profile`, with `bio` cleared.

---

### `PUT /api/artists/profile/bio`

Manually set the bio text directly - the user's own writing, never fetched from Apple Music/Deezer. `social`, `related_artists` and `platforms_id` are left untouched.

**Request body:**

```json
{ "name": "Avril Lavigne", "bio": "…" }
```

`bio` is plain text: blank lines between paragraphs, single line breaks kept. HTML tags are stripped and each `•` bullet becomes its own paragraph before saving, so what's saved is the same shape `GET /api/artists/profile`'s `bio` always returns.

**Response:** the same shape as `GET /api/artists/profile`, with `bio` set to the given text, formatted.

---

### `PUT /api/artists/profile/social`

Manually set all four social links directly, replacing the whole object - never fetched. A field left out of `social` is saved as an empty string, not left at its previous value.

**Request body:**

```json
{
  "name": "Avril Lavigne",
  "social": {
    "twitter": "https://twitter.com/AvrilLavigne",
    "facebook": "",
    "website": "https://avrillavigne.com",
    "instagram": ""
  }
}
```

**Response:** the same shape as `GET /api/artists/profile`, with `social` replaced.

---

## Downloads

**Settings → Downloads → Longest track taken** caps the track length for downloads _and_ streams alike (default 10 minutes, `0` takes everything).

Whoever asks for a download owns the tracks: a second user asking for the same songs shares the files on disk (nothing is downloaded twice) and gains their own ownership rows. The library is shared — users browse every downloaded song except what an admin [hid from users](#get-apilibraryvisibility); who asked for a download only decides who may delete it. See [Users & Sign-in](features/users.md#your-library).

### `POST /api/download/url`

Download a single track. Blocks until complete. Meanwhile its job reads `queued` in `GET /api/queue` until a download slot is free, then `downloading`. A job that fails is kept across restarts and comes back as `error` with its message (it is never retried on its own); retrying, removing it or clearing the queue forgets it.

| Parameter   | Type   | Required | Description                                                               |
| ----------- | ------ | -------- | ------------------------------------------------------------------------- |
| `url`       | string | yes      | Spotify track URL, YouTube URL, Deezer track URL, or SoundCloud track URL |
| `client_id` | string | no       | WebSocket client ID for progress events                                   |

**Request body (optional):** the song object as returned by search/resolve. Its `track_number`/`album_track_total` survive the re-fetch by URL, and so do its `album_name` and `album_artist` when the URL itself names none (a YouTube video names no album), `youtube_id` (a video id) or `soundcloud_url` (a SoundCloud track URL) forces the audio source — one replaces the other, and either is used at its source's place in `audio_providers` — and `downtify_playlist_url` (a Spotify playlist URL) registers the track as part of that playlist's download. A body with `"source": "deezer"` (a Deezer chart or resolved-link row) is taken as-is instead of re-fetching by `url` - Deezer isn't a URL this endpoint otherwise resolves on its own.

**Response:** Filename string of the downloaded file — a `slskd/…` path for a slskd download left in place. `404` when no audio source has a match for the track. `507` when the account is out of [storage quota](features/storage-quotas.md) — the `detail` gives the space used and left; `POST /api/download/batch`, `/album` and `/csv` answer the same, and a queued job that starts once its account is out of space ends with that message.

With `"skip_if_in_library": true` in the body, a song the library already has is not downloaded: the response is `{ "status": "already_in_library", "filename", "match" }` instead, `match` being `catalog_id` or `song_key`. A song counts as owned with the same Spotify track, the same YouTube video or SoundCloud track a library file was downloaded from (recorded since 3.12), or the same ISRC; otherwise the same lead artist and title, with feat./with credits and remaster tags folded (so a remaster or another release counts, a live version or a remix doesn't). Only songs the caller can see count. Without the flag nothing changes, whatever **Download again if the file exists** says.

---

### `POST /api/download/batch`

Download multiple tracks concurrently, gated by the [`max_parallel_downloads` setting](#post-apisettingsupdate) (default 3, configurable 1–30) and, if set, the `download_delay_seconds` delay between them. Returns immediately; progress is broadcast over WebSocket.

**Request body:**

```json
{
  "songs": [/* array of song objects */],
  "playlist_url": "https://open.spotify.com/playlist/…",
  "generate_m3u": true
}
```

| Field                | Type    | Description                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| -------------------- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `songs`              | array   | Song objects to download                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `playlist_url`       | string  | Optional. A Spotify, YouTube Music or Deezer playlist URL, used to determine the playlist subfolder and M3U name. A Spotify playlist is also tracked as a [playlist download](#playlist-downloads) - Deezer and YouTube Music playlists get the same folder/M3U/cover treatment but aren't tracked that way.                                                                                                                                         |
| `playlist_name`      | string  | Optional. Names the playlist subfolder and M3U when there is no `playlist_url`, e.g. an artist's [top songs](features/top-songs.md). Ignored when `playlist_url` resolves.                                                                                                                                                                                                                                                                           |
| `cover_url`          | string  | Optional. Image saved as the playlist's [cover art](features/playlist-cover-art.md) when there is no `playlist_url`. Only used when `generate_m3u` is true, a `playlist_name` is set and the cover art setting is on.                                                                                                                                                                                                                                |
| `generate_m3u`       | boolean | Whether to write an M3U after the batch finishes. Default: `true`.                                                                                                                                                                                                                                                                                                                                                                                   |
| `as_album`           | boolean | Optional. Save the playlist as one album: album = the playlist's name, album artist "Various Artists" with the compilation flag, tracks numbered in `downtify_track_order`, `cover_url` (when given) as every track's cover, filed in one folder. A song the library has elsewhere is downloaded again into the album. See [Downloading a playlist as an album](features/file-organization.md#downloading-a-playlist-as-an-album). Default: `false`. |
| `skip_if_in_library` | boolean | Optional. Leave out the songs the library already has (same rule as [`POST /api/download/url`](#post-apidownloadurl)); the response then lists them under `already_in_library` as `{ "input_index", "song_id", "filename", "match" }`. A batch of only such songs queues nothing (`count: 0`). Default: `false`.                                                                                                                                     |

**Response:**

```json
{
  "job_ids": ["track_id_1", "track_id_2"],
  "count": 2
}
```

---

### `POST /api/download/album`

Download every track of a YouTube Music album/browse URL, resolving the full tracklist once so every track shares consistent metadata (this avoids the album/compilation drift that downloading each track independently via `/api/download/url` can cause).

| Parameter            | Type    | Required | Description                                                                                                         |
| -------------------- | ------- | -------- | ------------------------------------------------------------------------------------------------------------------- |
| `url`                | string  | yes      | YouTube Music album/browse URL                                                                                      |
| `wait`               | boolean | no       | `false` queues one job per track and answers at once (see below). Default `true`: answers once every track finished |
| `skip_if_in_library` | boolean | no       | Leave out the tracks the library already has (same rule as [`POST /api/download/url`](#post-apidownloadurl))        |

**Response:** Object mapping `song_id -> downloaded filename` for every track that downloaded successfully (failed tracks are omitted, not raised); with `skip_if_in_library`, tracks already in the library map to their existing file.

With `wait=false`: `{ "album", "album_artist", "track_count", "job_ids" }` right away (plus `already_in_library`, as in [`POST /api/download/batch`](#post-apidownloadbatch), with `skip_if_in_library`). `track_count` is the album's, before any track is left out. Follow the jobs in [`GET /api/queue`](#get-apiqueue).

---

### `POST /api/download/csv`

Import a [library-export CSV](../features/library-import.md) (Soundiiz, TuneMyMusic, Exportify). Title and artist columns are required; album is used when present. The file is read client-side and sent as plain text, not a multipart upload. Reuses the same batch pipeline as `/api/download/batch` — same parallel-downloads limit, same delay-between-downloads, and an M3U is written under `playlist_name` if `generate_m3u` is true.

**Request body:**

```json
{
  "csv": "Title,Artist\nHeld Together,Slowdive\n",
  "playlist_name": "My Old Library",
  "generate_m3u": true
}
```

| Field           | Type    | Description                                                                                   |
| --------------- | ------- | --------------------------------------------------------------------------------------------- |
| `csv`           | string  | Required. The raw CSV file content.                                                           |
| `playlist_name` | string  | Optional. Defaults to `"Imported Library"`. Used for the M3U filename and download subfolder. |
| `generate_m3u`  | boolean | Whether to write an M3U after the import finishes. Default: `true`.                           |

**Response:**

```json
{
  "job_ids": ["csv:a1b2c3d4e5f6:0", "csv:a1b2c3d4e5f6:1"],
  "count": 2,
  "playlist_name": "My Old Library"
}
```

`job_ids` are `csv:{token}:{index}`. `token` is unique to that request and `index` restarts at 0 within the file, so a second import does not replace the first import's queue rows.

Returns `400` if the CSV has no recognizable title/artist columns, is empty, or exceeds 2,000 rows.

---

## Queue

### `GET /api/queue`

List download jobs (queued, in progress, done, error): one's own for a user, everyone's for an admin. Download progress events on the WebSocket follow the same rule.

**Response:** Array of job objects (`song`, `status`, `progress`, `message`, `filename`, `user_ids` — the sorted accounts waiting on the job — `position`, and `provider` — the audio source that served it: `youtube-music`, `youtube` or `slskd`).

`position` is the 1-based place among the still-waiting jobs (`queued` + `downloading`) in the order shown, `null` once finished. An admin's positions span the whole queue; a user's count their own slice. When two accounts ask for the same track at once they share one job row (and one download): the second waiter joins `user_ids` and gets the finished file with an ownership row of their own, and both see the same `position`.

---

### `GET /api/queue/missing`

The songs that failed and haven't been downloaded since: the failing songs of the watches and the saved failed queue jobs, merged (one row per song), latest failure first. One's own for a user, everyone's for an admin. A song some watch holds a file for by now is left out. This is the Queue's **Still missing** tab.

**Response:** `{ "songs": [...], "total": 2 }`. Each song: `song_id`, `name`, `artists`, `error` (the latest), `attempts`, `first_failed_at`, `last_failed_at`, `watches` (`[{ "id", "name", "kind" }]`, the watches failing on it), `song` (the saved song of a failed queue job, to retry it with; `null` when only watches fail on it) and `retrying` (the queue job is queued or downloading again). A watch's songs are tried again with [`POST /api/monitor/playlists/{playlist_id}/check`](#post-apimonitorplaylistsplaylist_idcheck).

---

### `DELETE /api/queue/completed`

Remove finished (`done`) jobs, keeping queued, in-progress and failed ones. A user clears their own only.

**Response:** `{ "removed": 3 }`

---

### `DELETE /api/queue`

Clear the download queue/history — one's own for a user, the entire one for an admin. A job that hasn't started yet never starts; one already downloading finishes.

**Response:** `{ "cleared": true }`

---

### `DELETE /api/queue/item`

Remove a single job from the queue (one's own, unless admin). If it hasn't started yet, it never does.

| Parameter | Type   | Required | Description |
| --------- | ------ | -------- | ----------- |
| `song_id` | string | yes      | Job ID      |

**Response:** `{ "removed": true }` or `{ "removed": false }`

---

### `GET /api/queue/state`

Whether the download queue is paused. Anyone signed in can read it. See [Download Queue](features/download-queue.md).

**Response:**

```json
{ "paused": true, "focus": false, "state": "pausing", "active": 2 }
```

| Field                    | Type    | Description                                                                                                                  |
| ------------------------ | ------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `paused`                 | boolean | Whether normal downloads wait, because the queue is paused or Focus mode holds them                                          |
| `focus`                  | boolean | Whether Focus mode holds them: maintenance downloads go on. Absent on older servers                                          |
| `state`                  | string  | `running`, `pausing` (paused, with `active` downloads still finishing) or `paused` (nothing running)                         |
| `active`                 | integer | Downloads running right now, everyone's (Playlist Monitor sweeps included)                                                   |
| `memory`                 | string  | The memory guard: `normal`, `careful` (fewer downloads at once) or `hold` (none start). Not a pause; absent on older servers |
| `global_pause_supported` | boolean | Whether pause also gates watch checks and podcasts; absent on older servers                                                  |
| `monitors_paused`        | boolean | Whether new automatic checks wait at the global gate                                                                         |
| `can_control`            | boolean | Whether this request can use the web administrator control; false for paired devices                                         |

While only Focus mode holds the queue, `active` counts the normal downloads still finishing and leaves the maintenance ones (a Low-bitrate Replace, Replace audio) out, so `state` turns `paused` while those go on. Once the queue is really paused, `active` counts both.

A native library improvement finishing its current track also counts as active while paused. Pausing requests its native pause; global resume leaves it paused until explicitly resumed in its own screen. Starting or recovering an improvement run respects the global pause.

While `memory` is `careful`, at most half the parallel downloads run and watch checks go one at a time; on `hold` no new download, watch check or file check starts. Both lift by themselves as memory drops; `paused` and `state` don't change. See [the memory levels](features/maintenance.md#the-memory-budget).

Every change is also broadcast as a `queue_state` [WebSocket](#websocket) frame.

---

### `POST /api/queue/pause`

Admin. Pause the queue: no download starts until it is resumed, and the ones already running finish normally. Waiting jobs keep their place (`status: "queued"`, including a `POST /api/download/url` that hasn't started — that request waits until the queue is resumed), and Playlist Monitor sweeps wait before each track. The switch is saved, so the queue is still paused after a restart.

While [Focus mode](#post-apimaintenancefocus) is on, it stays on. The maintenance downloads now wait too, and downloads stay paused when Focus ends.

**Response:** the `paused`, `focus`, `state` and `active` fields of [`GET /api/queue/state`](#get-apiqueuestate). Read GET for request-specific control capability.

---

### `POST /api/queue/resume`

Admin. Carry on with the waiting jobs, with the current settings and audio provider order. While [Focus mode](#post-apimaintenancefocus) is on, this also turns it off, because Focus holds the normal downloads too.

**Response:** the `paused`, `focus`, `state` and `active` fields of [`GET /api/queue/state`](#get-apiqueuestate). Read GET for request-specific control capability.

Unfinished jobs (waiting, or interrupted mid-download) are saved in `/data` and queued again when Downtify starts, paused or not; finished and failed ones are not.

---

## Download policy

Recordings excluded from automatic downloads. A recording is excluded by hand, or once its attempts together have taken longer than `download_retry_budget_minutes` ([settings](#post-apisettingsupdate); 0–1440, default `0` = no limit). Excluding a recording never removes a file.

These endpoints need a browser session or a paired device of an account that is still an administrator; anything else gets `403` (`admin_required`).

### `GET /api/v1/download-policy/exclusions`

List the excluded recordings, most recently changed first.

**Response:**

```json
{
  "items": [
    {
      "id": "3f9c…",
      "title": "Song",
      "artist": "Artist",
      "album": "Album",
      "duration": 215,
      "elapsed": 1800.5,
      "reason": "timeout",
      "updated": 1761600000.0
    }
  ]
}
```

| Field      | Type    | Description                                  |
| ---------- | ------- | -------------------------------------------- |
| `id`       | string  | Exclusion ID                                 |
| `duration` | integer | Length in seconds, `0` when unknown          |
| `elapsed`  | number  | Seconds spent on attempts so far             |
| `reason`   | string  | `manual` or `timeout` (retry budget used up) |
| `updated`  | number  | Unix time of the last change                 |

---

### `POST /api/v1/download-policy/exclusions`

Exclude a recording from automatic downloads.

**Body:** `{ "name": "Song", "song_id": "…", "artist": "Artist", "artists": ["Artist"], "album_name": "Album", "duration": 215 }` — only `name` is required; `duration` is in seconds.

**Response:** `{ "id": "3f9c…", "reason": "manual" }`. `422` (`identity_uncertain`) when the recording can't be told apart: no `song_id`, and not all of artist, album and duration.

---

### `DELETE /api/v1/download-policy/exclusions/{id}`

Allow automatic downloads of the recording again and reset its elapsed time.

**Response:** `{ "ok": true }`. `404` for an unknown ID; `409` (`attempt_still_stopping`) while an attempt at it is still stopping.

---

## Settings

### `GET /api/settings`

Return the current settings.

The `format` setting accepts `mp3`, `flac`, `m4a`, `ogg`, `opus` or `original`. `original` keeps the best available audio stream without re-encoding it; the saved extension depends on the source.

**Response:**

```json
{
  "audio_providers": ["youtube-music"],
  "lyrics_providers": ["lrclib", "netease"],
  "download_lyrics": true,
  "lyrics_lrc_beside": true,
  "lyrics_lrc_dir": "/data/lyrics",
  "format": "mp3",
  "bitrate": "320",
  "verify_downloaded_audio": true,
  "output": "{artists} - {title}.{output-ext}",
  "generate_m3u": true,
  "download_cover_art_playlists": true,
  "download_cover_art_artist": true,
  "download_cover_art_artist_banner": false,
  "max_parallel_downloads": 3,
  "maintenance_download_slots": 0,
  "download_delay_seconds": 0,
  "external_sync_delay_seconds": 0,
  "cover_resolution": 600,
  "download_cover_art": true,
  "overwrite_existing_files": true,
  "overwrite_keep_better": false,
  "write_isrc": true,
  "write_replaygain": false,
  "organize_by_artist": true,
  "organize_by_album": true,
  "match_folder_case": true,
  "search_albums": true,
  "mini_player_enabled": true,
  "ui_language": "pt-BR",
  "cache_cover_art": false,
  "library_upgrade": {
    "artwork_min_px": 600,
    "artwork_source": "highest",
    "recheck_days": 30
  },
  "external_library": {
    "folders": []
  },
  "sync_navidrome": true,
  "slskd": {
    "enabled": false,
    "base_url": "",
    "api_key": "",
    "source_dir": "/slskd",
    "leave_in_place": true,
    "download_timeout_seconds": 600,
    "queued_timeout_seconds": 180,
    "…": "…"
  },
  "navidrome": {
    "enabled": false,
    "url": "",
    "username": "",
    "password": "",
    "admin_username": "",
    "admin_password": "",
    "public_playlist": false,
    "…": "…"
  }
}
```

| Field                              | Type    | Description                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| ---------------------------------- | ------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `max_parallel_downloads`           | integer | Concurrent download **and extra-folder Sync** limit. Clamped to `1–30`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `maintenance_download_slots`       | integer | Download slots kept for maintenance downloads (Low-bitrate report Replace, Upgrade YouTube downloads). `0` (default): they share `max_parallel_downloads`. `1–8`: that many slots of their own, which normal downloads never use. Clamped to `0–8`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `download_delay_seconds`           | number  | Seconds to wait after each download in a batch before starting the next. Clamped to `0–300`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `external_sync_delay_seconds`      | number  | Seconds to wait after each extra-folder **batch** (batch size = `max_parallel_downloads`) before looking up lyrics, covers and genre. Clamped to `0–300`. `0` keeps those lookups concurrent, still capped by `max_parallel_downloads`. See [Existing music folders](features/external-library.md).                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `mini_player_enabled`              | boolean | Legacy UI preference, kept so older clients keep working. The web UI no longer reads it — the player bar always appears while a track is loaded. The backend never reads it either.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `ui_language`                      | string  | The language the web UI is shown in, as a code like `en` or `pt-BR`. You don't set it by hand: the page sends it every time it loads and whenever you change the language, so the server knows your language for work that runs without a browser. `""` until a page has said. Anything that isn't a language code of that shape is ignored, and the settings page's own save never touches it. See [Internationalization](features/internationalization.md).                                                                                                                                                                                                                                                               |
| `download_cover_art`               | boolean | Whether to fetch and embed cover art at all. See [Download cover art](features/download-settings.md#download-cover-art).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `cover_resolution`                 | integer | Target pixel size (width & height) for YouTube Music-sourced cover art. Clamped to `300–1200`. Only used when `download_cover_art` is true. See [Cover art resolution](features/download-settings.md#cover-art-resolution).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `overwrite_existing_files`         | boolean | When `false`, a song already in the library (matched by output filename, or by Spotify track ID through the [library track index](features/library-catalog.md)) isn't downloaded again; the download returns the existing file's path instead. See [Overwrite existing files](features/download-settings.md#overwrite-existing-files).                                                                                                                                                                                                                                                                                                                                                                                      |
| `overwrite_keep_better`            | boolean | Only matters while `overwrite_existing_files` is `true`. When `true`, a download that would replace a library file of the same name (any audio extension) is saved under a temporary name and compared with it first: it replaces (or, with another extension, joins) that file only when its audio is at least as good - lossless beats lossy, then the bitrate decides, within 10 %. Otherwise it is deleted and the download returns the existing file's path, reported as skipped. A file that can't be read is always replaced. Default: `false`. See [Overwrite existing files](features/download-settings.md#overwrite-existing-files).                                                                              |
| `verify_downloaded_audio`          | boolean | Decode each new YouTube or SoundCloud download once, as downloaded and before it is converted to `format` (so it works with every format); when it decodes clearly shorter than its header or than yt-dlp's length of the video says (by more than 3 s or 10 %, whichever is more) or with 50 or more decoding errors, it is deleted and the next best format is downloaded instead, up to three more. When the check can't run, the file is kept. Default: `true`. See [Check downloaded audio](features/download-settings.md#check-downloaded-audio).                                                                                                                                                                     |
| `write_isrc`                       | boolean | Write the recording's ISRC into each new download, looked up on Deezer and written only when certain. Songs are matched by it first. See [Embedded metadata](features/download-settings.md#embedded-metadata).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `match_folder_case`                | boolean | Reuse an existing folder or file whose name differs only in case (`Linkin Park/` for an album by `LINKIN PARK`, `Song (Feat. X).mp3` for `Song (feat. X)`) instead of creating a second one on a case-sensitive disk. Applies to the artist and album folders, to folders from `output` (not to per-playlist folders) and to the audio file's name, so the skip-existing check, the hand-replaced check and M3U lookups find the file, and **Download again** replaces it under its existing name. Tags are unchanged. Default: `true`. `false` gives a folder and a file per spelling. See [Folder and file names that differ only in case](features/file-organization.md#folder-and-file-names-that-differ-only-in-case). |
| `write_replaygain`                 | boolean | Measure each new download (EBU R128 through FFmpeg, the same measurement as [volume normalization](features/playback-normalization.md)) and write its ReplayGain 2.0 track gain and peak: `REPLAYGAIN_TRACK_GAIN` / `REPLAYGAIN_TRACK_PEAK` (ID3 `TXXX` in MP3, Vorbis comments in FLAC and Ogg, iTunes freeform atoms in M4A), `R128_TRACK_GAIN` only in Opus. A song that can't be measured, or is silent, is downloaded without them; replacing a song's audio drops the old gain and, with this on, measures the new audio. Only `true` turns it on. Default: `false`. See [Embedded metadata](features/download-settings.md#embedded-metadata).                                                                        |
| `download_cover_art_playlists`     | boolean | Save the playlist's own cover art alongside its M3U file, as `<playlist-name>.jpg`. Only applies while `generate_m3u` is true. Default: `true`. See [Playlist cover art](features/playlist-cover-art.md).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `download_cover_art_artist`        | boolean | Let Downtify save an artist's photo on its own - when an artist's page is opened for the first time and when one of their tracks finishes downloading (see [`POST /api/artists/profile/ensure`](#post-apiartistsprofileensure)). The manual picker on an artist's Library page is always available regardless of this setting. Default: `true`. See [Artist photo, banner & bio](features/artist-images.md).                                                                                                                                                                                                                                                                                                                |
| `download_cover_art_artist_banner` | boolean | Same as above, for the artist's banner image - independent of the photo setting. Default: `false`. See [Artist photo, banner & bio](features/artist-images.md).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `lyrics_providers`                 | array   | Ordered fallback list of lyrics providers: `lrclib`, `netease`. Each track tries them in order until one has lyrics. Unknown names are dropped; a list left with only the legacy `genius`/`musixmatch`/`azlyrics` names falls back to the defaults. An empty list means no lyrics, as does `download_lyrics: false`. See [Lyrics](features/lyrics.md).                                                                                                                                                                                                                                                                                                                                                                      |
| `download_lyrics`                  | boolean | Whether to look lyrics up at all.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `lyrics_lrc_beside`                | boolean | When `true` (default), time-synced `.lrc` files are written next to the audio. When `false`, they go under `lyrics_lrc_dir`. See [Lyrics](features/lyrics.md#sidecar-lrc-file).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `lyrics_lrc_dir`                   | string  | Absolute folder for `.lrc` files when `lyrics_lrc_beside` is false. Default `/data/lyrics`. Paths inside downloads, slskd, or extra music folders are rejected.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `audio_providers`                  | array   | Ordered fallback list of audio sources: `youtube-music`, `youtube`, `soundcloud`, `slskd`, `deemix`. `slskd` is dropped while `slskd.enabled` is false, `deemix` while `deemix.enabled` is. See [slskd & Navidrome](features/slskd-navidrome.md#audio-sources-and-fallback-order) and [SoundCloud](features/soundcloud.md).                                                                                                                                                                                                                                                                                                                                                                                                 |
| `slskd`                            | object  | slskd connection and matching options. Saving with `enabled: true` but no `base_url` or `api_key` returns `400`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `navidrome`                        | object  | Navidrome connection. Saving with `enabled: true` but no `url`, `username` or `password` returns `400`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `sync_navidrome`                   | boolean | Create/update a Navidrome playlist after playlist downloads, Playlist Monitor sweeps and library changes.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `navidrome_ratings`                | object  | [Ratings from Deezer](features/navidrome-ratings.md) options: `repeat` (`off`, `daily`, `weekly`, `monthly`; default `off`), `skip_rated` (default `true`), `skip_starred` (default `false`) and `grading` (`absolute`, `artist`, `album`; default `absolute`). The run itself is started through [`POST /api/navidrome/ratings/run`](#post-apinavidromeratingsrun).                                                                                                                                                                                                                                                                                                                                                        |
| `allow_playlist_sharing`           | boolean | Whether users may [share their playlists](features/users.md#sharing-playlists) (default `true`). While `false` every share is hidden from the people it was shared with and nobody can share or follow; the shares come back when it is turned on again.                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `cache_cover_art`                  | boolean | Keep extracted cover images under `/data/cover_cache` to speed up `/cover`. Covers fetched for [read-only extra folders](features/external-library.md) are always stored there, even when this is `false`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `library_upgrade`                  | object  | Defaults a library upgrade scan starts from: `artwork_min_px` (clamped to `100–3000`), `artwork_source` (`highest`, `spotify`, `itunes`, `youtube-music`) and `recheck_days` (`0–3650`, `0` meaning always re-check). A scan request may override them. See [Upgrade library](features/library-upgrade.md#options).                                                                                                                                                                                                                                                                                                                                                                                                         |
| `external_library`                 | object  | Extra folders of already-tagged audio. `folders` is a list of absolute paths (as seen inside the container, max 20). Relative paths are dropped. See [Existing music folders](features/external-library.md).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |

---

### `POST /api/settings/update`

Update one or more settings. Takes effect immediately and is persisted to disk.

**Request body:** Partial settings object with any subset of the fields above.

**Response:** Full settings object after the update.

---

### `GET /api/fs/dirs`

Admin. Directory names that complete a path as typed in Settings (extra music folders and the lyrics folder). Query `path` is the text in the field so far.

**Response:** `{ "dirs": ["/music", "/music/collection"] }` — only directories, never files. `/proc`, `/sys` and `/dev` are skipped.

---

### `POST /api/slskd/test`

Try a slskd connection without saving anything. See [Testing the connection](features/slskd-navidrome.md#testing-the-connection).

**Request body:** the `slskd` settings object as it stands in the form — at least `base_url` and `api_key`; `source_dir` is the folder Downtify checks it can read. The body wins over the saved settings, so a field that was cleared stays cleared. An empty body tests the saved settings instead.

**Response:** always `200`, whether or not the test passed:

```json
{
  "ok": true,
  "server": "slskd 0.21.4",
  "checks": [
    { "id": "connection", "status": "ok", "code": "", "detail": "" },
    { "id": "auth", "status": "ok", "code": "", "detail": "" },
    { "id": "soulseek", "status": "ok", "code": "ok", "detail": "me" },
    { "id": "folder", "status": "warn", "code": "missing", "detail": "/slskd" }
  ]
}
```

`ok` is `false` when any check has `status: "fail"`; a `warn` (slskd signed out of Soulseek, an unreadable folder) doesn't fail the test. `server` is set only when the address and key were both accepted. Each check is `{id, status, code, detail}`, where `detail` is only ever a short fact — a path, a state, an HTTP status — never text copied from an error.

| `id`         | `code` values                                                         |
| ------------ | --------------------------------------------------------------------- |
| `config`     | `missing` — the address or key is empty; nothing was tried            |
| `connection` | `unreachable`, `timeout`, `bad_url`, `tls`, `not_slskd`, `http_error` |
| `auth`       | `bad_key`                                                             |
| `soulseek`   | `ok`, `offline`                                                       |
| `folder`     | `ok`, `missing`                                                       |

Each request gives up after 8 seconds.

---

### `POST /api/navidrome/test`

Try a Navidrome connection without saving anything. Same behaviour and answer shape as `POST /api/slskd/test`, with the `navidrome` settings object as the body (`url`, `username`, `password`, and optionally `admin_username` and `admin_password`).

| `id`         | `code` values                                                             |
| ------------ | ------------------------------------------------------------------------- |
| `config`     | `missing`                                                                 |
| `connection` | `unreachable`, `timeout`, `bad_url`, `tls`, `not_navidrome`, `http_error` |
| `auth`       | `bad_credentials`, `api_error` (`detail` holds the server's own message)  |
| `scan`       | `ok`, `not_admin`, `not_admin_separate`, `bad_admin`                      |

The `scan` check reads whether the account used for library scans (the admin login when set, else the normal one) is an admin — Navidrome only lets admins start a scan — and never starts one. It is left out when the account can't be looked up, and when scanning after a download is turned off.

---

### `GET /api/navidrome/ratings`

Admins only. The state of [Ratings from Deezer](features/navidrome-ratings.md): the running or most recent job, the last saved result, and when the next scheduled run is due.

```json
{
  "job": { "id": "k3Jx9aQ", "state": "running", "…": "…" },
  "last": { "id": "Wm2dTq0", "state": "done", "…": "…" },
  "next_run_at": "2026-11-16T09:30:00+00:00"
}
```

`job` is the job of this server session (`null` before the first run); `last` is the job that finished last, kept across restarts (`null` if none). `next_run_at` is `null` while `navidrome_ratings.repeat` is `off`, Navidrome isn't set up or [library-only mode](features/library-only.md) is on; a time in the past means a run is due at the next hourly check.

A job has these fields:

| Field                       | Description                                                                                                                                                                                                                                                                                                                                 |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `id`                        | Job id.                                                                                                                                                                                                                                                                                                                                     |
| `state`                     | `running`, `done`, `stopped` or `failed`.                                                                                                                                                                                                                                                                                                   |
| `trigger`                   | `manual` or `schedule`.                                                                                                                                                                                                                                                                                                                     |
| `preview`                   | `true` for a preview, which changes nothing in Navidrome.                                                                                                                                                                                                                                                                                   |
| `started_at`, `finished_at` | ISO 8601 times; `finished_at` is `null` while running.                                                                                                                                                                                                                                                                                      |
| `progress`                  | `{ "done", "total", "step" }`, where `step` is `library` (reading Navidrome) or `rating`.                                                                                                                                                                                                                                                   |
| `result`                    | `null` until the run ends, then `{ "state", "preview", "total", "rated", "skipped", "not_found", "changes", "unmatched" }`. `changes` lists `{ "artist", "album", "title", "rank", "stars", "was" }` for the songs rated (or, in a preview, that would be); `unmatched` lists the songs Deezer didn't have. Each list keeps up to 500 rows. |
| `error`                     | `null`, or `{ "code", "message" }` when `state` is `failed`: `deezer_unreachable`, `navidrome_failed` (the message is short and never holds the Navidrome address or login: the server's own error text, `HTTP <status>`, or a note that Navidrome could not be reached or sent an answer Downtify could not read) or `ratings_failed`.     |

---

### `POST /api/navidrome/ratings/run`

Admins only. Start a ratings run or a preview. The options saved in `navidrome_ratings` apply; any value in the body overrides them for this run.

```json
{
  "preview": true,
  "skip_rated": true,
  "skip_starred": false,
  "grading": "artist"
}
```

| Field          | Type    | Description                                                                                                   |
| -------------- | ------- | ------------------------------------------------------------------------------------------------------------- |
| `preview`      | boolean | `true` looks everything up without changing any stars. Default `false`.                                       |
| `skip_rated`   | boolean | Optional. Leave songs that already have stars alone.                                                          |
| `skip_starred` | boolean | Optional. Leave favourite songs alone.                                                                        |
| `grading`      | string  | Optional. `absolute` (worldwide popularity), `artist` or `album` (against that artist's or album's top song). |

Returns the job (see above) with `state: "running"`. Only one job runs at a time.

| Status | `detail.code`              | When                                                 |
| ------ | -------------------------- | ---------------------------------------------------- |
| `400`  | `navidrome_not_configured` | Navidrome is off or its login isn't saved.           |
| `409`  | `ratings_busy`             | A ratings run is already going.                      |
| `409`  |                            | [Library-only mode](features/library-only.md) is on. |

---

### `POST /api/navidrome/ratings/cancel`

Admins only. Ask the running job to stop. Stars already given are kept. Returns the job, which turns `stopped` shortly after; with no job it returns `{}`.

---

## YouTube cookies

Backs the **Settings → YouTube cookies** screen. The uploaded file lives in the data directory (`/data/cookies.txt`) so it survives container updates. See [YouTube Cookies](features/youtube-cookies.md).

The cookie file's contents are never returned by the API — only whether one is configured, how large it is and when it changed.

### `GET /api/cookies`

Current cookie configuration.

**Response:**

```json
{
  "configured": true,
  "source": "upload",
  "locked": false,
  "path": "/data/cookies.txt",
  "size": 2048,
  "updated_at": "2026-09-12T02:22:02.282849+00:00",
  "health": {
    "state": "valid",
    "checked_at": "2026-09-12T02:30:00.000000+00:00",
    "message": null,
    "refreshed_at": "2026-09-12T02:30:00.000000+00:00",
    "bot_check_at": null
  }
}
```

| Field                                       | Type            | Description                                                                                                                                                                                                                                                                                     |
| ------------------------------------------- | --------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `configured`                                | boolean         | Whether a usable cookie file is in place.                                                                                                                                                                                                                                                       |
| `source`                                    | string \| null  | `"upload"`, `"env"` (`DOWNTIFY_COOKIES_FILE`), or `null` when unconfigured.                                                                                                                                                                                                                     |
| `locked`                                    | boolean         | `true` when `DOWNTIFY_COOKIES_FILE` is set — uploads and deletions are then refused.                                                                                                                                                                                                            |
| `size` / `updated_at`                       | integer \| null | Only reported for an uploaded file. `updated_at` also moves when the keep-alive saves rotated cookies.                                                                                                                                                                                          |
| `health.state`                              | string          | Last keep-alive result: `"valid"` (YouTube sees a signed-in account), `"signed_out"` (the session was refused — upload new cookies), `"no_account"` (no Google session in the file), `"error"` (YouTube couldn't be checked, see `message`) or `"unknown"` (not checked since start or upload). |
| `health.checked_at` / `health.refreshed_at` | string \| null  | When the session was last checked, and when changed cookies were last saved.                                                                                                                                                                                                                    |
| `health.bot_check_at`                       | string \| null  | When a download last hit YouTube's "confirm you're not a bot" wall.                                                                                                                                                                                                                             |
| `health.message`                            | string \| null  | Why the last check failed or signed out.                                                                                                                                                                                                                                                        |

---

### `POST /api/cookies`

Upload a Netscape `cookies.txt`, replacing any previous one. The body is the **raw file**, not multipart form-data.

**Response:** the `GET /api/cookies` object plus a `warnings` array (e.g. when the file has no `youtube.com` cookies).

| Status | Meaning                                                                |
| ------ | ---------------------------------------------------------------------- |
| `400`  | Not a valid Netscape cookie jar (empty, binary, or no cookie lines).   |
| `409`  | `DOWNTIFY_COOKIES_FILE` is set, so the file is managed outside the UI. |
| `413`  | Larger than 2 MB, so it isn't a cookies.txt.                           |

---

### `POST /api/cookies/check`

Run the cookie keep-alive now: ask Google to rotate the session cookies, load `youtube.com` with them, save what changed into the cookie file and report whether the session is still signed in. It also runs on its own every `DOWNTIFY_COOKIES_REFRESH_MINUTES` and a few seconds after an upload.

**Response:** the `GET /api/cookies` object with the new `health`. Never fails because YouTube is unreachable — that is `health.state: "error"`.

---

### `DELETE /api/cookies`

Remove the uploaded cookie file.

**Response:** the `GET /api/cookies` object plus `"deleted"` (`false` when there was nothing to delete). Returns `409` while `DOWNTIFY_COOKIES_FILE` is set.

---

## File management

### `GET /list`

List audio files in the downloads directory (recursive), plus slskd downloads left in place (`slskd/...`) — one's own files for a user, everything for an admin (see [Users & Sign-in](features/users.md#your-library)).

| Parameter | Type    | Required | Description                                        |
| --------- | ------- | -------- | -------------------------------------------------- |
| `refresh` | boolean | no       | Rescan instead of using the briefly cached listing |

**Response:** Sorted array of relative paths (e.g. `["My Playlist/Song.mp3", "Artist - Track.mp3", "slskd/user/Album/Track.flac"]`).

---

### `GET /playlists`

List downloaded playlists, derived from the `.m3u` files already on disk (see [M3U Export](features/m3u-export.md)). Used by the [Library page](features/library-catalog.md#library-page) to list playlists, and to play or queue just one of them. A user sees their own playlists (with their own liked songs as the liked one) and the ones [shared with them](features/users.md#sharing-playlists); an admin sees everything. Rows also carry the sharing fields described under [`GET /api/v1/playlists`](#get-apiv1playlists) (`owner`, `visibility`, `mine`, `can_edit_tracks`, `editors`, …).

**Response:**

```json
[
  {
    "name": "My Playlist",
    "files": ["My Playlist/Artist - Song.mp3"],
    "count": 1,
    "added": 1789600669,
    "cover": "My Playlist/My Playlist.jpg",
    "liked": false,
    "manual": false
  }
]
```

Sorted by name, except that the [liked songs](features/liked-songs.md) playlist (`"liked": true`, named `Downtify Liked Songs`) comes first. `"manual": true` is a playlist created in the Library (editable); imported Spotify/YouTube playlists are `"manual": false`. A single track or an album downloaded without an M3U doesn't appear here. `added` is the M3U file's modification time (Unix seconds). `files` is in playlist order, and a manual playlist may [repeat a song](features/playlist-order.md): it is listed once per copy, and `count` counts every copy.

`cover` is the library path of the playlist's own artwork when one was saved beside its M3U (see [Playlist cover art](features/playlist-cover-art.md)), and `""` otherwise. Fetch it from [`GET /playlist-cover`](#get-playlist-cover).

On the caller's own imported playlists that [hide songs](features/hidden-playlist-songs.md), `hidden_count` says how many (absent otherwise); list them with [`GET /api/library/playlists/hidden`](#get-apilibraryplaylistshidden).

---

### `GET /tracks`

List library tracks with artist/album read from each file's embedded tags — downloads, slskd files left in place, and [extra folders](features/external-library.md). Everyone sees every track except what an admin [hid from users](#get-apilibraryvisibility); an admin sees everything, and each row an admin has hidden carries `hidden_by`. A `?playlist=` that isn't the caller's — or doesn't exist — reads as empty, and a playlist's tracks leave out what is hidden from a user. The Library **Tracks** tab uses the unfiltered list; album and artist pages use `?artist=`; playlists use `?playlist=`. The [Built-in Player](features/player.md#how-it-works) plays the rows those pages already loaded.

**Response:**

```json
[
  {
    "file": "Artist - Song.mp3",
    "title": "Song",
    "artist": "Artist; Guest",
    "artists": ["Artist", "Guest"],
    "album": "Some Album",
    "album_artist": "Artist",
    "compilation": false,
    "track_number": 3,
    "year": "2024",
    "duration": 213.08,
    "codec": "mp3",
    "bitrate": 320000,
    "sample_rate": 44100,
    "channels": 2,
    "explicit": true,
    "has_cover": true,
    "added": 1789600669,
    "size": 8567376,
    "playlists": ["My Playlist"]
  }
]
```

`hidden_by` appears only for an admin, and only on rows hidden from users: `"track"` (hidden on its own), `"album"` or `"artist"` (the widest rule that hides it).

`artists` is every credited artist, one per entry: the file's `ARTISTS` tag when it has one, else its artist text split on `;`, `/` or `, ` (not when it equals `album_artist`, or when the names it splits into make up `album_artist` - `Henrique; Juliano` on an album by `Henrique, Juliano`: then it's one name, `album_artist`). `compilation` is whether the file carries the compilation flag (`TCMP` / `COMPILATION` / `cpil`): only with it is an `album_artist` of `Various Artists` a compilation's album — older versions tagged any song with several artists that way without the flag, and the Library then groups the track by its first artist. `album_artist`, `track_number` (`0` when untagged), `year` and `duration` (seconds) come from the file's tags and stream info, and `codec` (`mp3`, `flac`, `aac`, `alac`, `opus`, `vorbis`, or `""`), `bitrate` (bits/s), `sample_rate` (Hz) and `channels` (`0` when unknown) from the audio stream; `added` is the file's modification time (Unix seconds) and `size` its size in bytes. `explicit` is whether the file is marked explicit (see [Explicit Marker](features/explicit-marker.md)). `playlists` lists the downloaded Spotify playlists the track belongs to, and is omitted when there are none. Tags are cached in `/data` per file and re-read only when the file's modification time or size changes. The assembled listing is kept in memory and snapshotted in `/data`. `GET /tracks`, [`GET /api/library/summary`](#get-apilibrarysummary), albums and artists serve that snapshot without walking the disk; a download keeps the track snapshot and refreshes it in the background so the UI stays usable while the queue is running. A library delete removes those files from the snapshot immediately. `GET /list?refresh=true` (and the mobile library `refresh` flag) drop the snapshot and rescan. Writing a playlist (including Liked songs) does not rebuild the catalog. The Home page uses [`GET /api/library/summary`](#get-apilibrarysummary) instead of this endpoint.

Query filters so the browser does not download every track to show a short list:

| Query           | What it returns                                                                                                                                  |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `playlist=Name` | That playlist's files, in playlist order                                                                                                         |
| `artist=Name`   | Every track that artist is credited on (a guest too), or that belongs to an album by them — `Various Artists` included, for a compilation's page |
| `album=Title`   | Tracks on that album (combine with `artist=` when two albums share a title)                                                                      |
| `q=words`       | Title / artist / album / path must contain every word                                                                                            |
| `limit=N`       | Cap the list (`1`–`200`). Used by the "add songs" picker                                                                                         |

`GET /tracks`, `GET /playlists`, `GET /api/library/albums`, `GET /api/library/artists` and `GET /api/library/summary` carry an `ETag` and `Cache-Control: private, no-cache`: send the tag back as `If-None-Match` and an unchanged listing answers `304 Not Modified` with no body. Browsers do this on their own.

Unfiltered `GET /tracks` is still the Library **Tracks** tab. Album and artist pages use `?artist=`. Search and pasted links use [`POST /api/library/lookup`](#post-apilibrarylookup).

Sorted by `file`, same order as `/list` (except `?playlist=`, which keeps playlist order). `artist`/`album` come back as `""` when the file has no readable tag for that field — the frontend then simply doesn't offer it as a filter for that track.

---

### `DELETE /delete`

Delete a downloaded file, plus its leftovers — best-effort, so a missing or unremovable one doesn't fail the request:

- its `.lrc` lyrics sidecar, if any (same basename, see [Lyrics](features/lyrics.md));
- the folder's shared `cover.jpg` under [_Organize by album_](features/download-settings.md#download-cover-art), but only once no other track in that same folder still needs it;
- the file's folder, and any of its ancestors, that end up empty as a result — climbing up but never past the downloads directory root.

| Parameter | Type   | Required | Description                                        |
| --------- | ------ | -------- | -------------------------------------------------- |
| `file`    | string | yes      | Relative path to the file (as returned by `/list`) |

**Response:** `{ "deleted": true, "playlists_affected": [], "playlists_refresh_scheduled": false }` or `{ "deleted": false, "error": "…", … }`

`playlists_affected` lists the downloaded playlists that contained the file; their M3U files and Navidrome playlists are rewritten in the background (`playlists_refresh_scheduled`).

With the [music trash](#music-trash) on, this answers `409` (`trash_confirmation_required`): songs leave through the trash instead.

Deleting follows who downloaded the file. An admin deletes anything. A user who is the only one to have downloaded it deletes it. When others downloaded it too, the user only gives up their own claim (`{ "released": true }`) and the file stays on disk and in the shared library. A file the user didn't download answers `Only an admin or whoever downloaded it can delete this song`.

---

### `DELETE /delete/batch`

Delete several files in one request — same cleanup as `DELETE /delete` (sidecars, orphaned cover, empty-folder pruning) applied to each one independently, so one bad path or an already-deleted file doesn't stop the rest. Powers the Library page's multi-select.

**Request body:**

```json
{ "files": ["My Playlist/Song.mp3", "Some Album/Track 2.mp3"] }
```

Duplicate paths are deduplicated before processing. Capped at 2000 files per request (`413` if exceeded). With the [music trash](#music-trash) on, it answers `409` (`trash_confirmation_required`).

**Response:**

```json
{
  "deleted_count": 2,
  "failed_count": 0,
  "results": {
    "My Playlist/Song.mp3": { "deleted": true },
    "Some Album/Track 2.mp3": { "deleted": true }
  }
}
```

`results` maps each requested path to the same shape `DELETE /delete` returns for it. The response also carries `playlists_affected` and `playlists_refresh_scheduled`, as for `DELETE /delete` — plus `released_count` for files where the caller only gave up their own claim and the file stayed (see above).

---

### `GET /media/{path}`

Serve a library file by its library path. Unlike the `/downloads` static mount, this also serves slskd downloads left in place (`slskd/…`) and extra-folder tracks (`ext/<id>/…`).

**Response:** The audio file. `404` if the path isn't in the library.

---

### `GET /cover`

Return cover art for a library file: `/data/cover_cache` first (including covers Sync stored for a [read-only extra folder](features/external-library.md)), then embedded tags, then `cover.jpg` / `folder.jpg` next to the audio.

| Parameter | Type    | Required | Description                                                                                                                                                                                                                                                                                                                                                    |
| --------- | ------- | -------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `file`    | string  | yes      | Relative path to the file                                                                                                                                                                                                                                                                                                                                      |
| `size`    | integer | no       | `150`, `300` or `600` (longest side, px; other values round up to the next one, anything above `600` is full size). Serves a scaled JPEG made once with ffmpeg and kept under `/data/cover_thumbs`, with an `ETag`. The web UI asks for `300` in grids and `150` in lists. A cover only found in `/data/cover_cache` (or without ffmpeg) comes back full size. |

**Response:** Image bytes (`image/jpeg` or `image/png`). Returns `404` if none of those sources have a cover.

Thumbnail cache entries and their `ETag`s are keyed by the resolved audio-file path, size and nanosecond modification time. Files in different library folders do not share a thumbnail even when their names, sizes and timestamps match; alternate paths resolving to the same file reuse its cached cover. Older basename-only thumbnail entries are ignored and regenerated on demand. Moving a file to another path may regenerate its thumbnails.

---

### `GET /playlist-cover`

Return a playlist's own cover art — the sidecar image saved next to its M3U, not a cover read out of a track's tags. See [Playlist cover art](features/playlist-cover-art.md).

| Parameter | Type   | Required | Description                                              |
| --------- | ------ | -------- | -------------------------------------------------------- |
| `file`    | string | yes      | The `cover` path from [`GET /playlists`](#get-playlists) |

**Response:** Image bytes. Returns `404` when the path isn't an image inside the library, which also refuses an audio file or a path pointing outside it.

---

### `GET /lyrics`

Return the lyrics saved for a library file — used by the player's lyrics panel.

| Parameter | Type   | Required | Description                                        |
| --------- | ------ | -------- | -------------------------------------------------- |
| `file`    | string | yes      | Relative path to the file (as returned by `/list`) |

**Response:**

```json
{
  "synced": "[00:00.00] First line\n[00:05.00] Second line",
  "plain": "First line\nSecond line"
}
```

`synced` is the content of the `.lrc` sidecar next to the file, `plain` the lyrics embedded in its tags (ID3 `USLT`, MP4 `©lyr`, Vorbis `LYRICS`); either is `""` when missing. `404` if the file isn't in the library. See [Lyrics](features/lyrics.md).

---

### `POST /api/library/lyrics/offset`

Move a song's time-synced lyrics later or sooner, for lyrics that are a little out of step with the audio. Used by the _Adjust lyrics timing_ control of the player's lyrics panel. Any user signed in to the web app may (not a paired app), as with editing tags.

**Body:**

```json
{ "file": "Artist/Album/Song.mp3", "offset_ms": 300 }
```

| Field       | Type    | Description                                                                                                      |
| ----------- | ------- | ---------------------------------------------------------------------------------------------------------------- |
| `file`      | string  | Relative path to the file (as returned by `/list`)                                                               |
| `offset_ms` | integer | Milliseconds to move every line: positive shows them later, negative sooner. Not `0`, at most `60000` either way |

The timestamps themselves are rewritten, so other players see the fix too: the `.lrc` sidecar the player reads and, when the file's tags hold time-synced lyrics (LRC text in `USLT` / `©lyr` / `LYRICS`, or an ID3 `SYLT` frame), those as well, unless the file is read-only. A line moved before the start stops at `00:00.00`. An `[offset:N]` header in the `.lrc` is folded into the times and dropped, since many players ignore it. The change is recorded in the activity log as `lyrics_offset`.

**Response:**

```json
{
  "file": "Artist/Album/Song.mp3",
  "offset_ms": 300,
  "changed": ["sidecar", "tags"],
  "synced": "[00:12.30]First line\n[00:15.80]Second line"
}
```

`changed` says what was rewritten; `synced` is the new LRC text, as [`GET /lyrics`](#get-lyrics) would now return it. `400` for a bad `offset_ms`, `401` when not signed in, `404` when the file isn't in the library (or is hidden from you) or has no time-synced lyrics, `409` when the `.lrc` can't be written. See [Adjusting the timing](features/lyrics.md#adjusting-the-timing).

---

## Library

### `POST /api/library/archive`

Prepare a ZIP of several library tracks for download. Powers the Library page's **Download selected**, so a multi-track selection reaches the user's machine in one file instead of one click per track.

**Request body:**

```json
{ "files": ["My Playlist/Song.mp3", "slskd/user/Album/Track.flac"] }
```

Duplicate paths are deduplicated and paths that aren't in the library are dropped. Capped at 2000 files (`413` if exceeded); `400` for an empty list and `404` when none of the paths exist.

**Response:** `{ "token": "…", "count": 2, "filename": "downtify-library-20260915-215442.zip" }`

The browser then navigates to the URL below — a `fetch` would hold the whole archive in memory.

---

### `GET /api/library/archive/{token}`

Stream a prepared selection as one ZIP. Entries keep their library paths, so per-playlist and artist/album folders survive extraction, and they're stored rather than deflated (audio doesn't compress). The archive is built while it's sent, so there's no `Content-Length` and no temp file on the server.

Tickets are single-use and expire after 5 minutes: `404` for an unknown, expired or already-downloaded token. A file deleted between preparing and downloading is skipped instead of failing the archive.

**Response:** `application/zip` (chunked), as an attachment.

---

### `DELETE /api/library/playlist`

Delete a downloaded playlist: every track registered to it (including tracks other playlists also contain), its playlist-folder leftovers, its M3U file(s) and its catalog entry. A playlist created in the Library (`manual`) only removes the M3U — the audio stays. So does every playlist while the [music trash](#music-trash) is on.

| Parameter       | Type   | Required | Description   |
| --------------- | ------ | -------- | ------------- |
| `playlist_name` | string | yes      | Playlist name |

::: warning The liked songs playlist is never deleted this way
`Downtify Liked Songs` isn't a downloaded playlist, so no song is removed. Asking to delete it clears the likes instead (like [`POST /api/likes/clear`](#post-apilikesclear)) and answers with `deleted_count: 0`.
:::

**Response:**

```json
{
  "ok": true,
  "playlist": "My Playlist",
  "files": ["My Playlist/Artist - Song.mp3"],
  "deleted_count": 1,
  "failed_count": 0,
  "failed": [],
  "playlists_affected": ["My Playlist"],
  "playlists_refresh_scheduled": true
}
```

---

### `GET /api/library/summary`

Home page payload: how many tracks / albums / artists are in the library, the total size, the saved music videos, and up to 12 recently added albums (each with their `GET /tracks` rows). The Home page uses this instead of downloading every track.

**Response:**

```json
{
  "track_count": 8234,
  "album_count": 412,
  "artist_count": 201,
  "size": 12884901888,
  "music_video_count": 120,
  "music_video_songs": 150,
  "music_video_bytes": 9876543210,
  "recent_albums": [
    {
      "title": "Some Album",
      "artist": "Artist",
      "year": "2024",
      "added": 1789600669,
      "tracks": [{ "file": "Artist - Song.mp3", "title": "Song" }]
    }
  ]
}
```

`music_video_count` is how many [music video](features/music-videos.md) files the songs counted here have, `music_video_songs` how many of those songs have one, and `music_video_bytes` the room the files take; a file several songs share as hard links counts once in the count and the bytes. Like the other counts, they only cover the songs the account sees, and they are `0` without music videos.

---

### `GET /api/library/albums`

Album tiles for **Library → Albums**: title, artist, year, added, duration, size, `track_count`, and `cover_file` (a library path for `/cover`). Tracks themselves are not included — opening an album loads `GET /tracks?artist=&album=`. Users get no tile for an album that is entirely hidden; an admin gets every album, with `hidden_by` (`"album"` or `"artist"`) on the ones [hidden from users](#get-apilibraryvisibility).

### `GET /api/library/albums/complete`

**Complete album**: the songs a library album is missing. `?artist=&album=` name the album the way the Library groups it (its album artist and title, ignoring case). Downtify looks it up on Deezer — on YouTube Music when Deezer lists nothing or can't be reached — and answers with its editions, best pick first:

```json
{
  "album": {
    "artist": "Massive Attack",
    "title": "Mezzanine",
    "year": "1998",
    "track_count": 3
  },
  "candidates": [
    {
      "source": "deezer",
      "id": "302127",
      "url": "https://www.deezer.com/album/302127",
      "title": "Mezzanine",
      "artist": "Massive Attack",
      "year": "1998",
      "cover_url": "https://…",
      "release_type": "Album",
      "track_count": 11,
      "owned_count": 3,
      "tracks": [
        {
          "song_id": "deezer-3135553",
          "name": "Angel",
          "artists": ["Massive Attack"],
          "album_name": "Mezzanine",
          "album_artist": "Massive Attack",
          "compilation": false,
          "year": "1998",
          "track_number": 1,
          "album_track_total": 11,
          "duration": 379,
          "owned": true,
          "library_file": "Massive Attack/Mezzanine/Massive Attack - Angel.mp3"
        }
      ]
    }
  ],
  "partial": false
}
```

An edition is a listing with the same artist and title once edition suffixes like `(Deluxe Edition)` are dropped (at most 5; two listings with the same title and track list are one). `owned_count` is how many of the album's own files the edition holds, and a track is `owned`, with the `library_file` holding it, only when the library has it **on this album**: the same ISRC, or the same lead artist and title and a length within 10 seconds (the song key alone when a length is unknown) — the copy on another album, a live version or a remix doesn't count. Only files the caller can see count. The first candidate holds the most; on a tie, the one whose track count is closest to the album's. Tracks are song rows ready for [`POST /api/download/batch`](#post-apidownloadbatch), already carrying the library album's `album_name`, `album_artist`, `compilation` and year (with the edition's track numbers), so a download joins the album instead of starting another one; drop `owned` and `library_file` before sending them.

`candidates` is `[]` when no catalogue lists the album. `partial` is `true` when some editions couldn't be read (Deezer unreachable while YouTube Music answered, an edition's tracks failing); a complete answer is kept for 30 days (7 days when no catalogue lists the album; shared with the Doctor's **Incomplete albums** check, see `downtify/library/album_editions.py`), so asking again doesn't ask Deezer again. `400` without `artist` or `album`, `404` when the album isn't in the caller's library, `502` when Deezer can't be reached and YouTube Music has nothing either, `409` in [library-only mode](features/library-only.md).

### `GET /api/library/artists`

Artist tiles for **Library → Artists** and Discover: `name`, `track_count`, `album_count`, `liked_count`, `cover_file`, added and duration. An artist has a tile when some track belongs to them (its album artist, or its first artist on a compilation or a file with no album artist); their tile then also counts the tracks they are a guest on. A guest credit alone makes no tile, and `Various Artists` never has one. Opening an artist loads `GET /tracks?artist=`. Counts leave out what is hidden from a user; an admin's tiles carry `hidden_by: "artist"` on artists [hidden from users](#get-apilibraryvisibility).

### `GET /api/library/visibility`

Admin. What admins hid from users, newest first:

```json
{
  "artists": [
    {
      "name": "Ana",
      "label": "Ana",
      "key": "ana",
      "hidden_at": "2026-10-20T12:00:00+00:00"
    }
  ],
  "albums": [
    { "title": "Sun", "artist": "Ana", "key": "ana\u001fsun", "hidden_at": "…" }
  ],
  "tracks": [
    {
      "file": "Bo/Sea/Bo - Four.mp3",
      "label": "Bo - Four",
      "detail": "Sea",
      "key": "7add…",
      "hidden_at": "…"
    }
  ]
}
```

Nothing is hidden on a new server. See [Hiding from users](features/users.md#hiding-from-users).

### `POST /api/library/visibility`

Admin. Hide items from users, or show them again. Admins keep seeing everything either way.

```json
{
  "action": "hide",
  "items": [
    { "kind": "track", "file": "Bo/Sea/Bo - Four.mp3" },
    { "kind": "album", "artist": "Ana", "title": "Sun" },
    { "kind": "artist", "name": "Ana" }
  ]
}
```

`action` is `hide` or `show`; `items` takes up to 2000. A track is a library path (as in [`GET /tracks`](#get-tracks)); an album and an artist are matched by name, ignoring case, the way the Library groups them — an album by its album artist and title, an artist by the artist its songs are filed under. A track rule survives the file being moved, upgraded or replaced.

**Response:** `{ "changed": 2, "artists": […], "albums": […], "tracks": […] }` — how many items actually changed (hiding something already hidden changes nothing), then the same lists as `GET /api/library/visibility`. `400` for a bad `action`, an unknown `kind`, or an album without a title or an artist without a name; `404` when a track to hide isn't in the library; `413` for more than 2000 items.

Paired apps pick the change up on their next sync: tracks that became hidden arrive in `deleted`, and tracks shown again arrive as ordinary rows. The change is recorded in the [activity log](features/users.md#activity) as `library_hidden` / `library_shown`.

### `POST /api/library/lookup`

Search / link / top-songs pages send the songs on screen (`{ "songs": [{ "artist", "name" }] }`, up to 200). The response is the matching `GET /tracks` rows already in the library (not the ones hidden from the caller), so "in library" and Play work without downloading the whole catalog.

With `"detailed": true` the answer is per requested song instead: `{ "matches": [{ "input_index", "id", "match", "row" }] }`, one for each song the library has, where `input_index` is its position in `songs`, `id` echoes the song's own `id` when it sent one, `match` is `catalog_id` or `song_key` and `row` is the `GET /tracks` row. Songs may then carry `song_id`, `url`, `youtube_id`, `soundcloud_url` and `isrc` besides artist and title: a song counts as owned with the same Spotify track, the same YouTube video or SoundCloud track a library file was downloaded from (recorded since 3.12), or the same ISRC; otherwise the same lead artist and title, with feat./with credits and remaster tags folded (so a remaster or another release counts, a live version or a remix doesn't). Only songs the caller can see count.

---

### `POST /api/library/playlists`

Create an empty playlist the user can edit in **Library → Playlists**. Writes `Playlists/<name>.m3u` with `#EXTDOWNTIFY:manual`. `409` if the name is taken or reserved (`Downtify Liked Songs`).

**Request body:** `{ "name": "Late night" }`

**Response:** `{ "name": "Late night", "manual": true, "files": [], "count": 0 }`

---

### `PUT /api/library/playlists/cover`

Upload a custom cover for a **manual** playlist. Only its owner or an admin may change it; imported playlists return `403`, and playlists the caller cannot open return `404`. The raw request body must be an `image/jpeg`, `image/png` or `image/webp` image no larger than 10 MiB. Downtify validates and converts it to the `.jpg` sidecar beside the M3U, then sends `playlists_changed` so connected clients refresh the cover.

**Query parameter:** `name` — playlist name.

**Response:** `{ "ok": true }`; `400` for an invalid image, `413` when the body exceeds 10 MiB, or `503` if image conversion is unavailable.

---

### `DELETE /api/library/playlists/cover`

Remove the custom cover from a **manual** playlist. Only its owner or an admin may change it; the generated track mosaic is restored beside the M3U. Uses the same `name` query parameter and returns `{ "ok": true }`.

---

### `POST /api/library/playlists/tracks`

Add or remove library files (downloads or [extra folders](features/external-library.md)) on a **manual** playlist: your own (an admin may change any), or one shared with you as an [editor](features/collaborative-playlists.md) (`can_edit_tracks`). Imported playlists return `403`: hide their songs with [`POST /api/library/playlists/hidden`](#post-apilibraryplaylistshidden) instead. `403` for someone who can open the playlist without being its owner or an editor, and for an editor sending `source_playlist_url` (the source artwork stays the owner's). A song the caller can't see — missing, or [hidden from users](features/users.md#hiding-from-users) — is refused with `400`. Missing files are dropped from the M3U. When the playlist is shared, `playlists_changed` goes out on the WebSocket so the owner and the other editors list it again.

**Request body:**

```json
{
  "name": "Late night",
  "add": ["Artist - Song.mp3", "ext/ab12cd34ef56/Other.mp3"],
  "remove": ["old.mp3"],
  "remove_entries": [{ "file": "Artist - Loop.mp3", "occurrence": 1 }],
  "allow_duplicates": false
}
```

New songs go at the end. A playlist can hold a song more than once (see [Playlist order & repeated songs](features/playlist-order.md)):

- `remove` takes every copy of a song; `remove_entries` takes one copy each — `occurrence` counts the song's copies from `0`, in playlist order. An occurrence the playlist doesn't have takes nothing.
- A song in `add` that the playlist already has is skipped and listed in `already`, unless `allow_duplicates` is `true`: then it is added again.

**Response:** `{ "name": "Late night", "manual": true, "files": ["Artist - Song.mp3"], "count": 1, "added": 1, "removed": 1, "already": [] }` — `removed` counts the copies taken out.

---

### `PUT /api/library/playlists/order`

Put a **manual** playlist's songs in a new order. The same people as [`POST /api/library/playlists/tracks`](#post-apilibraryplayliststracks) may: its owner (an admin may change any) and its [editors](features/collaborative-playlists.md); `403` for anyone else who can open it, and for an imported playlist. `files` is every song the caller sees in the playlist, each copy of a repeated song included, in its new place. When that isn't the playlist's songs — someone added or removed one in the meantime — it answers `409` and changes nothing: reload the playlist and try again. Songs [hidden from](features/users.md#hiding-from-users) the caller keep their places. `400` without `files`. When the playlist is shared, `playlists_changed` goes out on the WebSocket.

**Request body:** `{ "name": "Late night", "files": ["b.mp3", "a.mp3", "a.mp3"] }`

**Response:** `{ "name": "Late night", "manual": true, "files": ["b.mp3", "a.mp3", "a.mp3"], "count": 3 }`

---

### `POST /api/library/playlists/rename`

Rename a **manual** playlist. Imported playlists return `403`. The M3U and sidecar JPEG are renamed; audio files stay put. `409` if the new name is taken or reserved.

**Request body:** `{ "name": "Late night", "new_name": "Late night mix" }`

**Response:** `{ "name": "Late night mix", "previous": "Late night", "manual": true, "files": ["Artist - Song.mp3"], "count": 1 }`

---

### `PUT /api/library/playlists/visibility`

Share a playlist you own (an admin may change any). Liked songs are never shareable (`400`). `403` for anyone who can open the playlist without owning it — its editors included — and `403` while the admin's `allow_playlist_sharing` setting is off (making a playlist `private` is always allowed). `404` for a playlist the caller can't open.

**Request body:** `{ "name": "Late night", "visibility": "shared", "shared_with": ["bob", "cyd"], "editors": ["bob"] }`

`visibility` is `private` (the default: the owner and admins only), `shared` (the usernames in `shared_with`, which must exist and not be empty) or `public` (everyone on the server). Anyone not listed — or everyone, once it is `private` again — loses it at once: it leaves their lists, and a follow ends. Saved copies stay with whoever made them.

`editors` (optional) are the people among `shared_with` who may also add and remove the songs of a **manual** playlist — see [Collaborative playlists](features/collaborative-playlists.md). It replaces the current editors; `[]` removes them all, and leaving it out keeps the ones still in `shared_with`. Viewers only play. `400` for an editor who isn't in `shared_with`, and for editors on an imported playlist or with a `visibility` other than `shared`. A person leaving `shared_with`, or the playlist leaving `shared`, ends their editing.

**Response:** `{ "name": "Late night", "visibility": "shared", "shared_with": ["bob", "cyd"], "editors": ["bob"] }`

---

### `POST /api/library/playlists/copy`

Save a copy of a playlist the caller can open (their own, one shared with them, or a public one) as a new **manual** playlist of theirs: private, editable, and independent of the original. The songs keep their order, a song the original repeats included. Songs an admin hid from users are left out. `404` for a playlist the caller can't open, `409` if `new_name` is taken.

**Request body:** `{ "name": "Late night", "new_name": "Late night (mine)" }` — without `new_name` the copy is called `<name> (copy)`, then `<name> (copy) 2`, and so on.

**Response:** `{ "name": "Late night (mine)", "manual": true, "files": [...], "count": 12 }`

---

### `POST /api/library/playlists/detach`

Turn an **imported** (Spotify or YouTube Music) playlist you own into a manual one, so it can be edited with [`/api/library/playlists/tracks`](#post-apilibraryplayliststracks). Its songs and owner stay; the link to its source goes — the playlist catalog row, the Playlist Monitor watch (if there is one) and its cached tracklist and download batches — and it is no longer rewritten by sweeps. Its artwork stays until the first edit. `409` if the playlist can already be edited, `403` for someone who can open it without owning it.

**Request body:** `{ "name": "Road trip" }`

**Response:** `{ "name": "Road trip", "manual": true, "files": [...], "count": 42 }`

Detaching forgets the playlist's [hidden songs](features/hidden-playlist-songs.md): with no source to bring them back, they just aren't in it.

---

### `GET /api/library/playlists/details`

What the playlist page [filters its songs by](features/library-catalog.md#search-a-playlist), for a playlist the caller can open (`404` otherwise).

**Query:** `?name=Road trip`

**Response:**

```json
{
  "name": "Road trip",
  "providers": {
    "Road trip/Artist - Song.mp3": "youtube-music",
    "slskd/Artist/Album/02 - Other.flac": "slskd"
  },
  "navidrome": {
    "enabled": true,
    "unmatched": ["Road trip/Artist - Third.mp3"]
  }
}
```

`providers` maps the playlist's files (as `GET /tracks` lists them) to the audio provider that fetched them: `youtube-music`, `youtube`, `soundcloud`, `slskd` or `deemix`, or `folder` for a file from an [extra music folder](features/external-library.md). Downtify records it when a download finishes, so files downloaded before that are left out — except slskd files left in place, recognised by their `slskd/` path. `navidrome.enabled` is whether Navidrome sync is on; while it is, `unmatched` lists the playlist's files that have no Navidrome song id in Downtify's index yet (not matched by a playlist sync or after a download). Songs an admin hid from users are left out for them.

---

### `GET /api/library/playlists/diagnostics`

Compare a Spotify playlist's cached tracklist with its downloaded playlist catalog, physical files, TrackIndex, the caller's Monitor history and Navidrome. The request uses the same playlist visibility rules as [`GET /api/library/playlists/details`](#get-apilibraryplaylistsdetails).

**Query:** `?name=Road trip`

**Response:**

```json
{
  "available": true,
  "items": [
    { "key": "spotify_tracks", "count": 280, "issues": [] },
    {
      "key": "downloaded",
      "count": 278,
      "issues": [{ "track_id": "…", "label": "Artist - Song" }]
    },
    { "key": "physical_files", "count": 278, "issues": [] },
    { "key": "track_index", "count": 280, "issues": [] },
    { "key": "monitor_history", "count": null, "issues": [] },
    { "key": "navidrome_matched", "count": 278, "issues": [] },
    { "key": "navidrome_rows", "count": 278, "issues": [] },
    {
      "key": "missing_files",
      "count": 2,
      "issues": [{ "track_id": "…", "label": "Artist - Song" }]
    },
    { "key": "orphan_files", "count": 0, "issues": [] }
  ]
}
```

`issues` lists the affected tracks or files for that metric. `downloaded` counts source tracks in the playlist catalog; `physical_files` counts those whose files are present; `track_index`, `monitor_history` and `navidrome_matched` count source track IDs in the corresponding store. `navidrome_rows` is the current number of rows in the synchronized Navidrome playlist; its issues include expected tracks missing there and extra Navidrome rows. `missing_files` counts Spotify tracks without a physical file, and `orphan_files` counts catalog rows not in the cached source tracklist. A `null` count means the relevant watch, index or Navidrome data is not available, not that its count is zero. If the Spotify tracklist is not cached, the response is `{ "available": false, "reason": "spotify_tracks_unavailable" }`. Hidden tracks are omitted for non-admin callers.

---

### `GET /api/library/playlists/hidden`

The songs hidden from an **imported** playlist the caller may change (their own; any for an admin), most recently hidden first. See [Hidden playlist songs](features/hidden-playlist-songs.md). `403` for someone who can open the playlist without owning it, `404` for one they can't open, `409` for a manual playlist or liked songs.

**Query:** `?name=Road trip`

**Response:**

```json
{
  "name": "Road trip",
  "songs": [
    {
      "key": "4uLU6hMCjMI75M1A2tKUQC",
      "label": "Artist - Song",
      "file": "Road trip/Artist - Song.mp3",
      "present": true,
      "hidden_at": "2026-10-24T12:00:00+00:00"
    }
  ]
}
```

`key` is what `show` takes below: the song's source track id (Spotify id or YouTube video id) when Downtify knows it, else an id of its file. `present` is `false` once the file is no longer in the library. `label` comes from the M3U's `#EXTINF` line (the file name when it had none).

---

### `POST /api/library/playlists/hidden`

Hide songs from an **imported** playlist, or show hidden ones again. A hidden song leaves the playlist's M3U (and Navidrome playlist, when Navidrome sync is on) at once and stays out: [Playlist Monitor](features/playlist-monitor.md) sweeps neither list it nor download it again, even after its file is deleted; it is never counted as missing; and downloading the playlist again from its link keeps it out of the M3U. The audio file stays in the library, and the source playlist on Spotify / YouTube Music is not changed. Same errors as `GET` above, plus `400` when there is nothing to do, when a path isn't in the playlist, and when hiding would leave the playlist empty (delete it instead).

**Request body:**

```json
{
  "name": "Road trip",
  "hide": ["Road trip/Artist - Song.mp3"],
  "show": ["7ouMYWpwJ422jRcDASZB7P"]
}
```

`hide` takes library paths (as `GET /tracks` returns them), `show` takes the `key` of hidden songs; either may be left out, at most 500 of each. Showing a song puts it back where it was in the playlist when its file is still in the library; otherwise it only stops being hidden, and the next sweep or **Download missing** brings it back like any missing song.

**Response:**

```json
{
  "name": "Road trip",
  "hidden": 1,
  "keys": ["4uLU6hMCjMI75M1A2tKUQC"],
  "shown": 1,
  "restored": 1,
  "files": ["…"],
  "count": 41
}
```

`keys` are the keys of the songs just hidden (pass them as `show` to undo); `restored` is how many of the `shown` songs went back into the M3U; `files` / `count` are the playlist's tracks afterwards. Connected clients get `playlists_changed`.

---

### `GET /api/library/saved-links`

The signed-in account's [saved links](features/saved-links.md), the most recently saved first: Spotify, Deezer and YouTube Music playlists and albums kept to stream from the link page. Each account only ever sees its own. Signed-in browsers only: `401` without a session, `403` for a paired app.

**Query:** `?url=…` (optional) — only the saved link that is that playlist or album, pasted in any form (`links` is empty when it isn't saved). `400` for a link that can't be saved (see `PUT` below).

**Response:**

```json
{
  "links": [
    {
      "url": "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
      "source": "spotify",
      "kind": "playlist",
      "name": "Today's Top Hits",
      "cover": "https://i.scdn.co/image/ab67706f00000002…",
      "saved_at": "2026-11-27T21:30:00+00:00"
    }
  ],
  "limit": 500
}
```

`url` is the link's canonical form — what the web app opens (`/link?url=…`) and what `DELETE` takes. `source` is `spotify`, `deezer` or `youtube` (YouTube Music); `kind` is `playlist` or `album`. `limit` is how many links an account may keep.

---

### `PUT /api/library/saved-links`

Save a link for the signed-in account. Nothing is downloaded: no M3U, Navidrome playlist or playlist catalog row is made. Only Spotify, Deezer and YouTube Music **playlist** and **album** links are accepted (`400` for anything else, a song or an artist link included). The link is stored under its canonical URL, rebuilt from the service and id the link page reads, so tracking parameters (`?si=`), locale segments and other hosts don't save the same playlist twice. Saving a link again only refreshes its `name` and `cover` and keeps its place in the list. `409` once the account keeps 500 links.

**Request body:** `{ "url": "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=abc", "name": "Today's Top Hits", "cover": "https://i.scdn.co/image/…" }`

`name` is cut to 200 characters. `cover` is kept only when it is an `https` URL (anything else is stored as `""`). Both must be strings (`400` otherwise) and both may be left out.

**Response:** the saved link, as in `GET` above.

---

### `DELETE /api/library/saved-links`

Forget one of the signed-in account's saved links. Removing a link that isn't saved is not an error.

**Query:** `?url=…` — the link in any form (`400` for a link that can't be saved).

**Response:** `{ "url": "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M", "removed": true }`

---

### `POST /api/library/reconcile`

Fix library paths after files were moved or deleted outside Downtify, then rewrite the affected M3U files / Navidrome playlists when those are enabled. See [Fix library paths](features/library-catalog.md#fix-library-paths).

**Response:**

```json
{
  "paths_updated": 0,
  "pruned_stale": 0,
  "content_keys_backfilled": 0,
  "playlists_affected": [],
  "refresh_m3u": false,
  "refresh_navidrome": false,
  "likes_updated": 0
}
```

`likes_updated` is how many [liked songs](features/liked-songs.md#keeping-likes-in-step-with-the-files) were pointed at a file's new location.

---

### `POST /api/library/external/sync`

Admin. Start a **background** scan of [extra music folders](features/external-library.md). The request returns as soon as the job is queued. Progress is `GET /api/library/external/sync` and `external_sync` WebSocket frames. A second start while one is running is `409`.

**Body** (optional): `{ "folders": ["/music/collection"] }` — saved first (absolute paths only). Omit to scan whatever is already saved.

**Response:** job status (`state: "running"`), same shape as GET below.

---

### `GET /api/library/external/sync`

Admin. The running extra-folder sync, or the last finished one.

```json
{
  "state": "done",
  "started_at": "2026-10-01T12:00:00+00:00",
  "finished_at": "2026-10-01T12:04:12+00:00",
  "progress": { "done": 80, "total": 80, "current": "" },
  "error": "",
  "result": {
    "folders": ["/music/collection"],
    "added": 80,
    "skipped_duplicates": 40,
    "lyrics_embedded": 75,
    "covers_fetched": 2,
    "errors": 0,
    "log": [
      {
        "status": "imported",
        "title": "Harbor Lights",
        "artist": "Kenji Aoki",
        "file": "ext/abc123def456/Song.mp3",
        "lyrics": true,
        "cover": false,
        "genre": true,
        "lyrics_missing": false,
        "error": ""
      }
    ]
  }
}
```

`state` is `idle`, `running`, `done` or `error`. While `running`, Settings shows progress and hides the last log. `result` is the last finished job (same counters as before: `added`, `skipped_duplicates`, `log` with `imported` / `duplicate` / `error` / …).

---

### `POST /api/library/external/unmap`

Admin. Stop mapping one extra folder. Audio stays on disk; tracks leave the Library/player; `.lrc` sidecars and cached covers for those tracks are deleted.

**Body:** `{ "folder": "/music/collection" }`

**Response:** `{ "folder", "folder_id", "unmapped", "folder_ids", "folders" }` — `folders` is the list left in settings.

---

### `GET /api/library/replace/candidates`

Admin. Versions of a library track to [replace its audio](features/replace-audio.md) with.

| Parameter | Type   | Required | Description                                                                                                                                                                                                  |
| --------- | ------ | -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `file`    | string | yes      | The track's library path                                                                                                                                                                                     |
| `query`   | string | no       | What to search; default "Artist - Title" from its tags. A YouTube or YouTube Music link to one video returns just that video; a SoundCloud track link returns that track, its `video_id` being the track URL |

```json
{
  "track": {
    "file": "Portishead/Dummy/Portishead - Roads.mp3",
    "title": "Roads",
    "artist": "Portishead",
    "album": "Dummy",
    "duration": 304.1
  },
  "query": "Portishead - Roads",
  "candidates": [
    {
      "video_id": "7nxWP9BhI7w",
      "title": "Roads",
      "artist": "Portishead",
      "album": "Dummy",
      "duration": 304,
      "duration_diff": 0,
      "thumbnail": "https://lh3.googleusercontent.com/…",
      "source": "youtube-music",
      "url": "https://music.youtube.com/watch?v=7nxWP9BhI7w"
    }
  ]
}
```

`source` is `youtube-music`, `youtube` or `link`. `duration_diff` is the candidate's length minus the file's, in seconds (`null` when either is unknown). `404` for an unknown file, `400` for a file that isn't `.mp3`, `.flac`, `.m4a`, `.ogg` or `.opus`, a link to something other than one video, or a SoundCloud link that can't be read.

---

### `POST /api/library/replace`

Admin. Replace a library track's audio with a YouTube video: `{ "file": "…", "video_id": "7nxWP9BhI7w" }`. `video_id` may also be a SoundCloud track URL (as a SoundCloud candidate carries it). **Response:** `{ "job_id": "replace:<file>", "file": "…" }`.

It runs as a queue job, with the usual [WebSocket](#websocket) progress messages (`song.song_id` is `job_id`, and `song.replace` is `{file, video_id}`), ending in `done` or `error`. The file keeps its path, format, tags and modification date; a failure leaves it untouched. `400` for an invalid video id or file type, `404` for an unknown file, `409` while the same file is already being replaced. Once replaced, the file is [kept from downloads](#get-apilibraryreplaceprotected).

---

### `POST /api/library/replace/upload`

Admin. Replace a library track's audio with an audio file from the admin's device, sent as the raw request body (not multipart). Query: `file` (the track's library path) and `name` (the uploaded file's name, which gives its format: `.mp3`, `.flac`, `.m4a`, `.ogg`, `.opus`, `.wav`, `.aiff`, `.aif`, `.aac` or `.webm`). At most 400 MB.

**Response:** `{ "file", "duration_before", "duration_after", "converted", "hand_replaced": { "file", "source": "file", "replaced_at" } }`.

A file in the track's own format is used as it is; another is converted to it (`converted: true`) at the chosen bitrate. The track keeps its path, tags and modification date, and is then kept from downloads. Works in library-only mode. `400` for a file that isn't readable audio, an empty body or an unsupported type, `404` for an unknown track, `409` while it is already being replaced, `413` above the size limit.

---

### `GET /api/library/replace/protected`

Admin. Whether downloads leave a track alone because its audio was replaced by hand (either way above): `?file=` → `{ "file", "hand_replaced": { "file", "source", "replaced_at" } | null }`. `source` is `youtube`, `soundcloud`, `file`, or `disk` (the file was swapped outside Downtify: its audio no longer matches what Downtify downloaded); `replaced_at` is a Unix time. Replacing a track's audio also rejects the YouTube video or SoundCloud track the old audio came from for that song: automatic matches never pick it again (picking it again here takes that back).

With **Download again if the file exists** on, a download that would write over such a file counts it as already downloaded instead, and Library upgrade's audio replacement skips it. **`DELETE`** with the same `?file=` lifts that: `{ "file", "forgotten": true | false }`.

---

### `POST /api/library/compilation`

Admin. Mark (`"compilation": true`) or unmark an album as a Various Artists compilation: `{ "files": ["…", "…"], "compilation": true }`, where `files` are every track of the album. See [Marking an album as Various Artists](features/file-organization.md#marking-an-album-as-various-artists).

**Response:**

```json
{
  "album": "Lady Marmalade",
  "album_artist": "Various Artists",
  "compilation": true,
  "changed": ["Christina Aguilera/Lady Marmalade/…mp3"],
  "failed": []
}
```

Only the album-artist tag and the compilation flag of each file change; files keep their path and modification date, and one that fails to rewrite is left untouched and listed in `failed` (`{file, error}`). `album_artist` is the album's new album artist — "Various Artists", or when unmarking the one it had before. The album is remembered, so tracks of it downloaded later get the same tags. `400` when the files aren't all from one album or the album is already in that state, `404` for an unknown file.

---

### `GET /api/library/usage`

Admin. The library's size, growth and download outcomes over the last `days` (query, 1–365, default `30`), what could be cleaned up, and the disk's free space — the [Storage & Usage](features/storage-usage.md) page. Opening it also notes today's size (as the hourly reading does).

**Response:**

```json
{
  "days": 30,
  "generated_at": "2026-10-27T12:00:00+00:00",
  "library": {
    "files": 5120,
    "bytes": 41234567890,
    "by_provider": [{ "id": "slskd", "files": 900, "bytes": 21000000000 }],
    "by_location": [{ "id": "downloads", "files": 4200, "bytes": 30000000000 }],
    "by_format": [{ "id": "flac", "files": 900, "bytes": 21000000000 }]
  },
  "music_videos": { "files": 120, "songs": 150, "bytes": 9876543210 },
  "period": {
    "files": 320,
    "bytes": 2600000000,
    "by_provider": [
      { "id": "youtube-music", "files": 250, "bytes": 1500000000 }
    ],
    "bucket_days": 7,
    "series": [{ "files": 60, "bytes": 480000000 }]
  },
  "growth": {
    "step_days": 1,
    "points": [
      {
        "day": "2026-09-27",
        "files": 4800,
        "bytes": 38600000000,
        "estimated": true
      }
    ],
    "change": { "files": 320, "bytes": 2600000000 },
    "per_day_bytes": 86666667,
    "since": "2026-10-20"
  },
  "downloads": {
    "completed": 300,
    "skipped": 40,
    "failed": 12,
    "bytes": 2500000000,
    "by_provider": [
      { "id": "youtube-music", "files": 240, "bytes": 1400000000 }
    ],
    "bucket_days": 7,
    "series": [{ "completed": 60, "skipped": 8, "failed": 2 }],
    "since": "2026-10-01T09:12:00+00:00"
  },
  "duplicates": {
    "groups": 14,
    "files": 15,
    "bytes": 160000000,
    "exact": { "groups": 9, "files": 9, "bytes": 70000000 },
    "likely": { "groups": 5, "files": 6, "bytes": 90000000 },
    "examples": [
      {
        "kind": "likely",
        "title": "Roads",
        "artist": "Portishead",
        "bytes": 9000000,
        "files": [
          {
            "file": "slskd/user/Dummy/05 Roads.flac",
            "bytes": 34000000,
            "provider": "slskd",
            "codec": "flac",
            "bitrate": 900000
          },
          {
            "file": "Portishead - Roads.mp3",
            "bytes": 9000000,
            "provider": "youtube-music",
            "codec": "mp3",
            "bitrate": 320000
          }
        ]
      }
    ]
  },
  "working": {
    "files": 120,
    "bytes": 3900000000,
    "slskd_in_place": false,
    "examples": [
      { "file": "slskd/user/Dummy/05 Roads.flac", "bytes": 34000000 }
    ]
  },
  "disk": {
    "total": 2000000000000,
    "used": 1500000000000,
    "free": 500000000000,
    "days_left": 5769
  },
  "forecast": {
    "window_days": 84,
    "history_days": 84,
    "estimated_days": 20,
    "rough": false,
    "usual_per_day_bytes": 1150000000,
    "recent_per_day_bytes": 2100000000,
    "recent_days": 14,
    "one_off": {
      "bytes": 42000000000,
      "watches": [
        {
          "id": 12,
          "name": "Dummy Artist",
          "bytes": 42000000000,
          "songs": 3800
        }
      ]
    },
    "spikes": [
      { "from": "2026-11-01", "to": "2026-11-07", "bytes": 21000000000 }
    ],
    "drivers": {
      "watches": [
        {
          "id": 3,
          "name": "Dummy Mix",
          "bytes": 9000000000,
          "songs": 900,
          "per_week_bytes": 750000000
        }
      ],
      "more_watches": 0,
      "more_watches_bytes": 0,
      "other_bytes": 4000000000,
      "other_per_week_bytes": 330000000
    },
    "still_to_come": {
      "songs": 1200,
      "bytes": 10200000000,
      "queued": 200,
      "watch_songs": 1000,
      "average_bytes": 8500000,
      "watches": [
        {
          "id": 7,
          "name": "Dummy Playlist",
          "songs": 1000,
          "bytes": 8500000000
        }
      ]
    },
    "room_bytes": 489800000000,
    "status": "ok",
    "full": { "days": 425, "date": "2028-01-27", "beyond": false },
    "soonest": { "days": 233, "date": "2027-07-19", "beyond": false },
    "latest": { "days": 425, "date": "2028-01-27", "beyond": false }
  }
}
```

- `music_videos` is the saved [music videos](features/music-videos.md): how many files, for how many songs, and the room they take; a file several songs share as hard links counts once. All `0` without any.
- `library` leaves out the slskd **working copies** (`working`): transfers copied into the library while slskd files aren't left in place, and — in that mode — any other `slskd/…` file Downtify doesn't know as a library song.
- `by_provider` ids are `youtube-music`, `youtube`, `soundcloud`, `slskd`, `deemix`, `folder` (an extra music folder) or `unknown`; `by_location` ids are `downloads`, `slskd` and `folders`.
- `period` counts the songs still in the library that came in during the period (download time when recorded, else the file's modification time), per bucket of `bucket_days`, oldest first.
- `growth.points` run from `days` ago to today (one a day up to 90 days, one a week beyond); a day before the first daily snapshot is `estimated` from the same file dates. `since` is the oldest snapshot used, `null` when none.
- `downloads` counts every attempt that ended in the period, from the queue and Playlist Monitor alike; `since` is the oldest one still kept (400 days at most), `null` when none.
- `duplicates.bytes` is what keeping only the largest file of each group would free; `examples` are the 50 groups that would free most. `kind` is `exact` (one name and size) or `likely` (same artist and title, lengths within 3 s).
- `disk` is the volume of the downloads folder (`null` when unreadable); `days_left` is `forecast.full.days`, `null` while there is no date (or it is over ten years).
- `forecast` always reads the last `window_days` (84), whatever `days` is. The library's daily growth, minus what watches downloaded on their first check (`one_off`), gives the `usual_per_day_bytes` (the median week) and `recent_per_day_bytes` (the last `recent_days`). `spikes` are weeks over three times the usual one and over 1 GB. `still_to_come` (queued songs, and songs watched playlists list but neither hold nor keep failing on, at `average_bytes` each) is taken off `free` into `room_bytes`. `full` is `room_bytes` at the usual pace, `soonest`/`latest` at the faster/slower of the two paces; each is `null` without a date, and `beyond` past ten years. `status` is `ok`, `not_growing`, `backlog_too_big` or `no_disk`. `drivers` splits the growth by watch (after its first check) and `other` (downloads by hand, minus deletions); `rough` is fewer than 14 days of history.

---

### `GET /api/library/usage/scan`

Admin. What the downloads, slskd and lyrics folders hold, by kind, and what could go: leftover temporary files and orphaned sidecars. Walking the folders takes a while, so the result is kept for 10 minutes; `?refresh=true` walks them again. Nothing is deleted.

**Response:**

```json
{
  "folders": [
    {
      "id": "downloads",
      "path": "/downloads",
      "files": 5300,
      "bytes": 30100000000,
      "kinds": {
        "audio": { "files": 4200, "bytes": 30000000000 },
        "lyrics": { "files": 900, "bytes": 2000000 },
        "temporary": { "files": 3, "bytes": 21000000 }
      }
    }
  ],
  "leftovers": {
    "files": 2,
    "bytes": 20000000,
    "by_kind": { "temporary": 2 },
    "examples": [
      {
        "folder": "downloads",
        "file": "Song.webm.part",
        "bytes": 12000000,
        "kind": "temporary",
        "modified": 1793000000
      }
    ]
  },
  "orphans": {
    "files": 4,
    "bytes": 9000,
    "by_kind": { "cover": 1, "lyrics": 3 },
    "examples": [
      {
        "folder": "downloads",
        "file": "Old Album/cover.jpg",
        "bytes": 6000,
        "kind": "cover",
        "modified": 1790000000
      }
    ]
  },
  "seconds": 1.42,
  "scanned_at": "2026-10-27T12:00:00+00:00"
}
```

- Folder `id`s are `downloads`, `slskd` and `lyrics` (only when lyrics are kept in a folder of their own); kinds are `audio`, `music_videos` (`.mp4`, `.mkv` and `.webm` files), `podcasts`, `lyrics`, `images`, `playlists`, `metadata` (saved artist photos and profiles), `temporary` and `other`. A file with several names in a folder (hard links, such as a music video several songs share) counts once, in `files` and `bytes` alike.
- A leftover is a temporary file — `.part`, `.part-FragN`, `.ytdl`, `.tmp`, `name.temp.ext`, an Upgrade library working copy — older than an hour.
- An orphan is an `.lrc` with no song of the same name beside it (in the lyrics folder: no library song at its path) or an album `cover.jpg` in a folder with no song and no playlist.

---

### `GET /api/library/upgrade`

The state of the library upgrade: the current (or last) run, its queue counts and what the scan found. See [Upgrade library](features/library-upgrade.md).

**Response:**

```json
{
  "state": "ready",
  "run": {
    "id": 3,
    "state": "ready",
    "categories": ["artwork", "lyrics", "metadata"],
    "options": {
      "artwork_min_px": 600,
      "artwork_source": "highest",
      "recheck_days": 30
    },
    "total_tracks": 18742,
    "total_bytes": 122406000000,
    "created_at": "…",
    "finished_at": ""
  },
  "counts": {
    "total": 16921,
    "queued": 16921,
    "running": 0,
    "completed": 0,
    "skipped": 0,
    "failed": 0,
    "finished": 0,
    "processed_bytes": 0
  },
  "summary": {
    "categories": { "artwork": 16921, "lyrics": 2104, "metadata": 5382 },
    "category_bytes": {
      "artwork": 110300000000,
      "lyrics": 13700000000,
      "metadata": 35100000000
    },
    "tracks": 16921,
    "recently_checked": 1204,
    "library_tracks": 18742,
    "library_bytes": 122406000000
  },
  "scan": { "scanned": 18742, "total": 18742 },
  "categories": ["artwork", "lyrics", "metadata"],
  "artwork_sources": ["highest", "spotify", "itunes", "youtube-music"]
}
```

`state` is one of `idle`, `scanning`, `ready`, `running`, `paused`, `done` or `cancelled`.

A run that paused itself adds `pause_reason`, a sentence saying why (a music video run does when free space is below [the download queue's limit](features/download-queue.md#when-the-disk-is-almost-full), when YouTube refuses the downloads, or after three failures in a row). `music_videos_found` is how many videos a `music_video_lookup` run found that are waiting to be saved or discarded, whatever the latest run was (see [`GET /api/library/upgrade/music-videos`](#get-apilibraryupgrademusic-videos)). `music_video_artists` is how many artists that lookup is limited to (the `music_video_artists` setting; `0` = every artist). `music_videos_flagged` is how many saved videos a `music_video_check` run listed to look at (see [`GET /api/library/upgrade/music-videos/flagged`](#get-apilibraryupgrademusic-videosflagged)). `music_video_media_files` is `true` while the `music_video_media_files` setting is on, which a `music_video_files` run waits for. `music_video_more_live` is `true` while the `music_video_more_live` setting is on, which a `music_video_live` run needs.

`summary.tracks` is what the scan queued; `summary.recently_checked` is how many tracks it skipped without reading them, because every category had been looked at inside the `recheck_days` window.

---

### `GET /api/library/upgrade/jobs`

The tracks in the current run, most recently touched first. In a music video run (`music_video_lookup`, `music_video`, `music_video_check`, `music_video_files`) a row also has `video_url`, where the video found or saved for that song plays on YouTube; a song that has neither any more has none.

**Query parameters:**

| Parameter | Type   | Description                                             |
| --------- | ------ | ------------------------------------------------------- |
| `status`  | string | Only `queued`, `running`, `done`, `skipped` or `failed` |
| `limit`   | int    | 1–1000, default 100                                     |

**Response:**

```json
[
  {
    "file": "Queen - Bohemian Rhapsody.mp3",
    "status": "done",
    "stage": "",
    "categories": ["artwork"],
    "size": 84664,
    "title": "Bohemian Rhapsody",
    "artist": "Queen",
    "detail": "artwork 1200px (itunes)",
    "changed": ["artwork"],
    "updated_at": "…"
  }
]
```

While a track is running, `stage` is `matching`, `artwork`, `lyrics`, `measuring` (a ReplayGain run), `video_lookup` or `video_download` (a music video run) or `writing`.

---

### `POST /api/library/upgrade/scan`

Look at every library track and queue the ones that are behind. Writes nothing to the files — the queue is confirmed with `/start`.

**Body** (all optional; defaults come from the `library_upgrade` settings):

```json
{
  "artwork_min_px": 600,
  "artwork_source": "highest",
  "recheck_days": 30
}
```

`categories` narrows what the scan looks for; without it, artwork, lyrics and tags. The opt-in kinds are scans of their own, whatever else the list holds: `["isrc"]` (with `"isrc_lookup"` it only looks the codes up), `["acoustid"]` (with `"acoustid_lookup"`), and `["replaygain"]`. A ReplayGain scan only reads tags: it queues the MP3, FLAC, Ogg, Opus and M4A files that have no track gain yet (`summary.categories.replaygain`), and its run measures each one with FFmpeg and writes the same tags as [`write_replaygain`](#get-apisettings), reusing the player's loudness measurement when the file hasn't changed since. `"start_after_scan": true` starts the run as soon as the scan ends. See [Upgrade library](features/library-upgrade.md).

Music videos for songs that have none are two more scans of their own (see [Music Videos](features/music-videos.md#for-songs-already-in-the-library)). `["music_video_lookup"]` queues every song without a video that isn't on the list of found videos yet and wasn't asked about inside `recheck_days` — with the `music_video_add_official` setting on (`false` by default), also every studio song whose saved video a check found to be live, which is looked up for its official video only (`No official music video found` when there is none; that answer is remembered apart from the lookup that found the live video, so the switch takes effect at once); its run looks each one up on YouTube Music and puts what it finds on that list (the job's `detail` reads `Found, not downloaded: "…" by … (3:25, official)`, with `live video` or `lyric video` added for one), downloading nothing. A hit that is only a still image, or by its own YouTube title an "official audio" upload, a playthrough or the like, a live video or a lyric video, is passed over at first: a live video is taken when the song has no music video, a lyric video only after that and with the `music_video_lyric_videos` setting on, and a live song takes only a live video. With names in the `music_video_artists` setting only songs by those artists are queued, and both scans drop the found videos of the songs by other artists from the list (see [Music Videos](features/music-videos.md)). `["music_video_check"]` queues every song with a saved video that wasn't checked inside `recheck_days`; its run reads each video's title on YouTube (oEmbed, one a second) and notes what it is, downloading and changing nothing: the job's `detail` reads `A music video: "…"`, `A live video: "…"`, `A lyric video: "…"`, or, for the ones it lists to look at, `About the song, not its music video: "…"; listed to look at` or `Only the audio with a picture: "…"; listed to look at`. A title YouTube doesn't give is skipped and asked about again next time. `["music_video_files"]` queues every song with a saved video whose [files for media servers](features/music-videos.md#media-servers-plex-jellyfin-kodi) weren't written inside `recheck_days` (`0` = all of them again), or whose video has no `.nfo` beside it; its run writes each one's `.nfo`, poster and MP4 tags, after renaming a live or lyric video `-live` or `-lyrics` when the `music_video_name` setting is the default. The job's `detail` reads `Media server files written` or `Not an MP4: written without tags`, with `; renamed to "…" for Plex` added after a rename; a job whose MP4 tags couldn't be written fails (`The .nfo and poster are written, but not the MP4 tags (see the log)`) and is tried again next time. With the `music_video_media_files` setting off every job is skipped (`Turn on Files for media servers first (Settings > Downloads & files)`) and asked about again next time; YouTube is only asked what a video is (oEmbed, one a second) when no check has said so yet. `["music_video"]` queues the songs on that list, and its run downloads each one's video next to the song (an official video found for a song with a live one is saved as the song's video, the live one renamed `-live` beside it: `Music video saved next to the live one (…)`): a video another song already has is given to it as the same file (a hard link, or a copy), not downloaded again (the job's `detail` reads `Music video saved (the file … has, not downloaded again)`) — unless the `music_video_shared` setting is `download` (the default is `link`), which downloads it for each song — and one the matching rules in force reject (another version of the song, or a length that doesn't fit) is taken off the list without asking YouTube (`The video is another version of the song; taken off the list`). `["music_video_live"]` (see [More live videos on their own](features/music-videos.md#more-live-videos-on-their-own)) queues, only with the `music_video_more_live` setting on (`false` by default) and names in `music_video_artists`, the songs by those artists that have a saved video, aren't live recordings, have fewer than 3 live videos and weren't looked at inside `recheck_days` — at most 100 a scan; the server queues one every night at 04:00 (local time) with `start_after_scan`. Its run searches YouTube Music once a song (`<artist> <title> live`, a second apart) and saves the live videos the matching rules take that the song doesn't have beside its videos, as another video each, linked from another song that has one when `music_video_shared` is `link`: the job's `detail` reads `1 live video saved: Kanonenfest 2026` (the concerts, by the videos' YouTube titles), or `No other live video found`. A full disk or YouTube's bot check pauses it, like a `music_video` run. `"files": ["Artist/Album/01 - Song.mp3", …]` (library paths, at most 1000) narrows either scan to those songs.

Returns the same shape as `GET /api/library/upgrade`. `409` when a scan or run is already going. When another big job holds the turn (see [Maintenance](features/maintenance.md)), the answer is `202` with `{ "waiting": true, "position": 1, "run_id": "…" }` instead, and the scan starts by itself when its turn comes.

---

### `POST /api/library/upgrade/start`

Start upgrading the scanned tracks.

**Body:**

```json
{ "categories": ["artwork", "lyrics"] }
```

Unknown names are dropped; an empty or missing list means every category. `409` when nothing has been scanned, or a run is already going. When another big job holds the turn, the answer is `202` with `{ "waiting": true, "position": 1, "run_id": "…" }` instead, as for `/scan`.

---

### `POST /api/library/upgrade/pause`

Stop after the track being worked on. The queue is kept, and `POST /api/library/upgrade/resume` continues it with the same categories.

---

### `POST /api/library/upgrade/resume`

Continue a paused run with its own categories. Paused by hand, the run still holds the maintenance turn and continues at once. Paused because its last step (the Deemix imports) failed, it takes its turn again: `202 { "waiting": true, "position", "run_id", "ahead_title" }` while another big job runs. `409` when there is nothing to resume or a run is going.

---

### `POST /api/library/upgrade/cancel`

Drop the rest of the queue. Tracks already upgraded stay upgraded.

---

### `GET /api/library/upgrade/music-videos`

The music videos a `music_video_lookup` run found for songs without one, ordered by song path. None of them has been downloaded: a `music_video` scan saves them, all or the songs named in its `files`. Admins only.

**Response:**

```json
{
  "total": 1,
  "shared": "link",
  "found": [
    {
      "file": "Nora Vale/Harbor Nights/03 - Night Drive.mp3",
      "song_title": "Night Drive",
      "song_artist": "Nora Vale",
      "album": "Harbor Nights",
      "video_id": "abcdefghijk",
      "video_title": "Night Drive (Official Video)",
      "video_artist": "Nora Vale",
      "seconds": 205,
      "official": true,
      "kind": "video",
      "found_at": "…",
      "beside": ""
    }
  ]
}
```

`kind` is `video` for a music video, `live` for a live video and `lyric` for a lyric video. `beside` is the kind of the video the song has already: `live` for a studio song whose official video this is, found with the `music_video_add_official` setting on and saved next to its live video (see [The official video next to a live one](features/music-videos.md#the-official-video-next-to-a-live-one)); `""` for a song without a video. With names in the `music_video_artists` setting, only the songs by those artists are listed (`total` counts what is listed). `shared` is the `music_video_shared` setting: with `link` (the default) a video found for several songs is downloaded once and the other songs get it as hard links, with `download` it is downloaded for each of them. `album` is the song's album, by its tags (`""` when its file is gone): what tells apart the songs one video was found for, which share its `video_id`. A song leaves the list when its video is saved (by this run or from the search results), when it is deleted, and when YouTube no longer gives the video.

---

### `POST /api/library/upgrade/music-videos/discard`

Take found videos off that list without saving them. Their songs count as looked at, so the next lookup skips them until `recheck_days` has passed. Admins only.

**Body:** the songs' library paths, or everything on the list:

```json
{ "files": ["Nora Vale/Harbor Nights/03 - Night Drive.mp3"] }
```

```json
{ "all": true }
```

**Response:** `{ "removed": 1, "total": 0 }` — how many were taken off, and how many are left. Paths that aren't on the list are ignored. `400` without `files` or `all`.

---

### `GET /api/library/upgrade/music-videos/flagged`

The saved music videos a `music_video_check` run found are not their song's music video, and that nobody kept, ordered by song path. Admins only.

**Response:**

```json
{
  "total": 1,
  "flagged": [
    {
      "file": "Nora Vale/Harbor Nights/03 - Night Drive.mp3",
      "video": "Nora Vale/Harbor Nights/03 - Night Drive-video.mp4",
      "video_id": "abcdefghijk",
      "video_title": "Nora Vale - Night Drive (Drum Playthrough)",
      "kind": "other",
      "song_title": "Night Drive",
      "song_artist": "Nora Vale",
      "album": "Harbor Nights"
    }
  ]
}
```

`kind` is `other` for a video about the song rather than its music video (a playthrough, a making-of, an interview) and `audio` for the song's audio with a picture ("official audio", a visualizer). `video_title` is the title the video has on YouTube; the song's fields are its tags.

---

### `POST /api/library/upgrade/music-videos/remove`

Remove the listed videos of these songs: the video files and their rows. The songs stay, without a video (a song whose official video was saved next to its live one gets the live one back); the next `music_video_lookup` asks about them again (to look for another at once, start one with their paths in `files`), and the next `music_video_check` reads the title of the video they get. Admins only.

**Body:** `{ "files": ["Nora Vale/Harbor Nights/03 - Night Drive.mp3"] }`

**Response:** `{ "removed": 1, "flagged": 0 }` — how many videos were removed, and how many are still listed. A song that isn't on the list keeps its video. `400` without `files`.

---

### `POST /api/library/upgrade/music-videos/keep`

Keep the listed videos of these songs as they are, and take them off the list until another video takes their place. Admins only.

**Body:** `{ "files": ["Nora Vale/Harbor Nights/03 - Night Drive.mp3"] }`

**Response:** `{ "kept": 1, "flagged": 0 }`. `400` without `files`.

---

## Playback normalization

Measured loudness for the [playback volume normalization](features/playback-normalization.md). Audio files are only read, never changed.

### `GET /api/library/loudness`

A library track's playback loudness profile. Any signed-in account, for the tracks it can see (`404` otherwise).

| Parameter | Type   | Required | Description                                      |
| --------- | ------ | -------- | ------------------------------------------------ |
| `file`    | string | yes      | Library path, as in [`GET /tracks`](#get-tracks) |

**Response:**

```json
{
  "state": "ready",
  "gain_db": -4.2,
  "integrated_lufs": -13.8,
  "true_peak_dbtp": 0.4,
  "algorithm_version": 1,
  "fingerprint": "9f2c…",
  "source_etag": "\"5d41402abc4b2a76b9719d911017c592\"",
  "source_size": 8312004
}
```

| Field                               | Meaning                                                                                                                                                                                            |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `state`                             | `ready` (measured), `silent` (nothing to measure), `unanalysed` (no measurement for the file as it is now: never analyzed, or replaced or changed since) or `unavailable` (the server is starting) |
| `gain_db`                           | The constant gain to play the track at: towards -18 LUFS, at most +12 dB, and low enough to keep the peak at -1 dBTP. `0` unless `ready`                                                           |
| `integrated_lufs`, `true_peak_dbtp` | The measurement (`ready` only). The peak is the sample peak at 192 kHz                                                                                                                             |
| `algorithm_version`                 | `1`. A client that doesn't know the version should ignore the profile                                                                                                                              |
| `fingerprint`                       | Identifies the measured file (size, modification time, inode, algorithm)                                                                                                                           |
| `source_etag`, `source_size`        | The `ETag` and size [`GET /api/v1/tracks/{id}/stream`](#get-apiv1tracksidstream) sends for the original file, to tie an offline copy to its measurement                                            |

---

### `GET /api/library/loudness/status`

Admin. The analysis queue: `{ "active", "pause_requested", "paused", "total", "done", "failed", "pending", "running", "workers" }`. `paused` means work is left and nothing runs — after a pause or a restart; analysis never resumes on its own.

---

### `POST /api/library/loudness/start`

Admin. Queue every library track and start analyzing with up to two low-priority FFmpeg workers (fewer with a smaller CPU quota). Files whose measurement is still valid are skipped, so a new run measures only new, moved, replaced or changed files and those that failed before. Answers the status. `409` while a run is going. When another big job holds the turn, the answer is `202` with `{ "waiting": true, "position": 1, "run_id": "…" }` instead, and the run starts by itself when its turn comes.

---

### `POST /api/library/loudness/pause`

Admin. Finish the files being measured, then stop; the rest of the queue is kept.

---

### `POST /api/library/loudness/resume`

Admin. Continue a paused (or interrupted) queue where it stopped. Pausing ended the scan's turn, so this takes a new one: `202 { "waiting": true, "position", "run_id", "ahead_title" }` while another big job runs, and the scan continues by itself at its turn. `409` while a run is going. A start or resume asked for while a loudness run waits changes that run: the newest choice is used.

---

## Upgrade YouTube downloads

Admin only. Swaps songs downloaded from YouTube for real slskd copies. See [Upgrade YouTube downloads](features/youtube-upgrade.md). The routes below cover remembering, and rechecking, the songs for which no acceptable slskd copy was found.

### `GET /api/library/youtube-upgrade`

Where things stand: `counts` per state, the `reasons` failed songs failed for, whether a run goes (`running`, `current`, `working`, `waiting_for_downloads`, `downloads_paused`, `analysing`, `analysis_off`, `last_stop`), `nightly`, `slskd` and `trash`. It also has:

```json
{
  "no_copy": { "total": 120, "different": 30, "unknown": 75 },
  "settings": {
    "formats": ["mp3", "m4a", "ogg", "opus"],
    "length_percent": 15,
    "length_seconds": 10,
    "min_kbps": 256,
    "min_match": 8,
    "mix_percent": 50
  },
  "recheck": false
}
```

`no_copy` counts the failed songs with no acceptable slskd copy (reasons `no_results`, `no_match`, `weak_match`, `low_confidence`, `quality_filtered`, `not_better`, `copy_is_transcode`, `tag_mismatch`, `length_mismatch` and `unreadable`): `different` were judged by rules other than today's, and `unknown` were tried before the rules were remembered. `settings` are today's rules for accepting a copy (the example shows the defaults): the formats allowed, the job's fixed 256 kbps floor, its match score and the three length tolerances. `settings` is `null`, and so is `no_copy.different`, when the settings can't be read. `recheck` is true while the run going is a Recheck.

### `GET /api/library/youtube-upgrade/files`

| Param    | Type    | Required | Description                                                    |
| -------- | ------- | -------- | -------------------------------------------------------------- |
| `status` | string  | no       | `waiting` (default), `upgraded`, `failed`, `fine` or `missing` |
| `reason` | string  | no       | Only the songs that failed for this reason                     |
| `limit`  | integer | no       | `1–1000`, default `200`                                        |

**Response:** `{ "status", "files": [...] }`. Each file has `file`, `content_key`, `source`, `status`, `reason`, `detail`, `real_kbps`, `tried_at`, `new_file`, `settings` (the rules it was judged by, shaped as above, or `null` when not remembered) and `differs` (whether those rules differ from today's; `null` when not remembered or today's can't be read). `400 bad_status` for another status.

### `GET /api/library/youtube-upgrade/recheck`

| Param    | Type   | Required     | Description                                                                 |
| -------- | ------ | ------------ | --------------------------------------------------------------------------- |
| `which`  | string | no           | `all` (default), `before` or `different`                                    |
| `before` | string | for `before` | An ISO date and time with its offset (the start of a day where the user is) |

**Response:** `{ "count" }`: how many songs a Recheck would try now. `all`: every song with no acceptable slskd copy; `before`: those last tried before `before`; `different`: those judged by rules different from today's (songs with no remembered rules are left out). `400 bad_date` when `which` is `before` and the date is missing or unreadable, `400 bad_which` for another `which`.

### `POST /api/library/youtube-upgrade/recheck`

**Request body:** `{ "which": "all" | "before" | "different", "before"?: "2026-12-10T00:00:00+01:00" }`

Starts a Recheck of the songs `which` picks, the way `POST /api/library/youtube-upgrade/start` starts a run: `{ "started": true, ... }` with the status above, or `202 { "waiting": true, "position", "run_id", "ahead_title", "started": false }` while another big job runs (see [Maintenance](#maintenance)). Its kind on the maintenance line is `youtube_recheck`. Only one Recheck waits at a time: a new request replaces the waiting one's choice.

The list is fixed when it is asked for: only songs last tried before that moment (or before `before`, when that is earlier). Each song tried gets a new date and leaves the list, so a stopped Recheck, or one cut off by a restart, carries on with the songs left when it runs again. It never takes waiting songs, never looks for new ones, and leaves the songs it has not tried as they were. Nothing else rechecks them: not a settings change, not the nightly run.

`400 bad_which` and `400 bad_date` as above, `409 nothing_to_recheck` when no song matches, `409 recheck_running` while another recheck runs (an ordinary run does not refuse it: the recheck waits its turn), and the refusals of `/start`: `409 slskd_off`, `trash_off` or `library_only`.

---

## Maintenance

Admin only. The big library jobs (the Library upgrade, the Doctor's health check, finding broken songs and formats, converting to MP3, the loudness scan and the low-bitrate search) take turns under a memory budget. See [Maintenance](features/maintenance.md). Only one runs at a time. A start route that has to wait answers `202 { "waiting": true, "position", "run_id", "ahead_title" }`, where `position` is the place in line (1 is next), `run_id` is what `DELETE /api/maintenance/runs/{run_id}` removes and [`POST /api/maintenance/runs/{run_id}/move`](#post-apimaintenancerunsrun_idmove) moves, and `ahead_title` is the title of the job just ahead (the running one when it is next), or `null`.

### `GET /api/maintenance`

The whole picture in one reading, as the tick last saw it (the request never waits on a slow job).

**Response:**

```json
{
  "checked_at": "2026-12-05T10:15:00+00:00",
  "memory": {
    "used": 912261120,
    "limit": 3221225472,
    "machine": 17179869184,
    "source": "cgroup2",
    "budget": 2737368883,
    "level": "normal",
    "setting_gb": 0
  },
  "recommendation": {
    "gb": 3,
    "parts": [{ "key": "base", "mib": 340 }],
    "measured_gb": 4,
    "highest": 2147483648
  },
  "usage": [
    {
      "key": "idle",
      "title": null,
      "runs": 12,
      "average": 524288000,
      "peak": 576716800,
      "highest": 629145600,
      "running": false,
      "now": null
    }
  ],
  "paused": false,
  "held": false,
  "focus": {
    "on": true,
    "since": "2026-12-05T10:02:00+00:00",
    "done": 2,
    "failed": 0,
    "waiting_for_job": false,
    "downloads_stay_paused": false
  },
  "running": [
    {
      "key": "upgrade:7",
      "kind": "upgrade_run",
      "title": "Library upgrade",
      "done": 120,
      "total": 900,
      "step": "",
      "step_key": "",
      "eta_seconds": 1800,
      "heavy": true,
      "screen": "Upgrade",
      "section": "library-upgrade",
      "hand_fix": false
    }
  ],
  "waiting": [
    {
      "run_id": "a1b2c3d4e5f6",
      "kind": "loudness",
      "title": "Loudness scan",
      "position": 1,
      "screen": "Maintenance",
      "section": "loudness"
    }
  ],
  "interrupted": [
    {
      "run_id": "0f9e8d7c6b5a",
      "kind": "doctor_health",
      "title": "Doctor health check",
      "screen": "Maintenance",
      "section": "doctor",
      "can_start": true
    }
  ],
  "history": [
    {
      "run_id": "112233445566",
      "kind": "doctor_broken",
      "title": "Find broken songs",
      "state": "done",
      "started_at": "…",
      "finished_at": "…",
      "error": null,
      "error_code": null,
      "cause_kind": null,
      "cause_title": null,
      "cause_state": null
    }
  ],
  "startable": [
    {
      "kind": "loudness",
      "title": "Loudness scan",
      "screen": "Maintenance",
      "section": "loudness",
      "can_start": true
    }
  ],
  "sections": {
    "library-upgrade": { "count": 12 },
    "youtube-upgrade": { "count": null },
    "low-bitrate": { "count": 3 },
    "doctor": { "count": 2 },
    "ai-helper": {
      "running": false,
      "waiting": 0,
      "doctor_busy": false,
      "stale": []
    }
  }
}
```

`memory.level` is `normal`, `careful` or `hold`; `memory.used`, `limit`, `machine` and `budget` are bytes, or `null` when unknown. `memory.setting_gb` is the saved budget (`0` is automatic; set it with [`POST /api/settings/update`](#post-apisettingsupdate), key `memory_budget_gb`, `0` to `1024`). `running` lists every running task, heavy or not (`heavy` says which), with the board title of its job. A queue job that started but whose task is not seen yet is listed too, with `key` `"run:<run_id>"` and no progress. `step_key` is the Doctor's own step key (the page says it in the reader's language), else empty. `waiting` is the queue in order. `paused` is true while the queue is paused by hand (see [`POST /api/maintenance/pause`](#post-apimaintenancepause)); `held` is true while memory is too full for the next job to start and jobs are waiting. `history` keeps the last 30 finished runs with their `state`: `done`, `stopped`, `failed`, `skipped` (a job it needed failed or was stopped first; `error` says which, as `"<title> failed"` or `"<title> stopped"`, and `cause_kind`, `cause_title` and `cause_state` (`failed` or `stopped`) give the same in parts, or `null` on other rows and on rows saved before them) or `interrupted` (stopped by a restart and could not start again). When a waiting run's start was refused, `error` is the refusal in plain words and `error_code` its code (for example `formats_none`), else `null`. `503` while Downtify is starting.

`recommendation.measured_gb` is a container limit worked out from `recommendation.highest`, the highest memory use seen (bytes), or both `null` before anything was measured. `usage` is the memory per kind of work: `key` is `idle`, `downloads`, `downloads_full` (every download slot busy), `watch_checks` or `job:<kind>` (a heavy job, with its board `title`; `null` on the others). Over the last 20 runs of each: `average` (of the runs' averages), `peak` (their usual highest), `highest`, all bytes, and `runs`; `average` and `peak` are `null` before a run has ended. `running` says whether a run is going on, with its peak so far in `now`.

`focus` is Focus mode (see [`POST /api/maintenance/focus`](#post-apimaintenancefocus)). `since` is when it was turned on, or `null` while it is off. `done` and `failed` count the jobs that ended that way since then. `waiting_for_job` is true while it is on and no job has run yet. `downloads_stay_paused` is true when normal downloads stay paused after Focus, because the user or Downtify paused them.

`section` is the id of the section of the Maintenance page a job belongs to (`library-upgrade`, `youtube-upgrade`, `low-bitrate`, `doctor`, `loudness`, `ratings` or `artist-pictures`), or empty for a job without one; `screen` is `"Maintenance"` for those. `hand_fix` is true on running rows of a fix asked for by hand, one song or group at a time (a Doctor merge, Replace audio): the page doesn't open their section by itself. `sections` holds what the sections' headers say. `count` is the number the header shows: songs that can be improved, YouTube downloads with no slskd copy (a failed search or download is not counted), songs in the last low-bitrate report, or problems the Doctor's last health check found (its own badges added up). It is `null` when nothing was scanned yet or it is not known. The counts are kept a few seconds. `ai-helper` is read fresh every time: `running` says whether the Doctor's AI helper is on, `waiting` how many of its suggestions wait for **Apply**, `doctor_busy` whether a Doctor job runs, and `stale` which Doctor sections are out of date after a repair (their repairs wait for a new health check).

---

### `POST /api/maintenance/start/{kind}`

Start a job that needs no choices, or put it in line. `kind` is one of `doctor_health`, `doctor_broken`, `doctor_formats`, `loudness`, `ratings` or `artist_art_sharpen`; any other name is `404` (the other jobs are started from their own screens). Answers what the job's own start route answers, or `202 { "waiting": true, "position", "run_id", "ahead_title" }` when it has to wait. `409` when the same job is already running (`{ "detail": { "code": "doctor_busy" } }` for a Doctor job).

---

### `DELETE /api/maintenance/runs/{run_id}`

Take a waiting or interrupted run off the lists. Answers `{ "removed": "<run_id>" }`; `404` when there is no such run. A run that is already running is stopped from its own screen instead.

---

### `POST /api/maintenance/runs/{run_id}/move`

Move a waiting run to another place in the queue.

**Body:**

```json
{ "position": 1 }
```

`position` counts from 1 (next); a number past the end puts the run last. Answers `{ "moved": "<run_id>" }`. The new order is saved and kept after a restart. `404` when the run is not waiting (it is unknown, was removed, or has already started); the queue is then left as it was.

---

### `POST /api/maintenance/pause`

Pause or resume the queue. While it is paused, the running job finishes and no waiting job starts. Downloads are not paused. Scheduled runs still join the end of the queue. Pausing the queue also turns [Focus mode](#post-apimaintenancefocus) off, so downloads don't wait for a queue that stands still.

**Body:**

```json
{ "paused": true }
```

Answers `{ "paused": true }` (or `false`). The choice is saved and kept after a restart.

---

### `POST /api/maintenance/focus`

Turn Focus mode on or off. While it is on, normal downloads and watch checks wait, and the running job gets every download slot. It starts no job by itself.

**Body:**

```json
{ "on": true }
```

Answers the `focus` object of [`GET /api/maintenance`](#get-apimaintenance). Asking for what it already is changes nothing.

Turning it on resumes a paused maintenance queue. If the user had paused downloads, that pause is lifted while Focus is on, so the jobs can download, and it comes back afterwards. A pause Downtify made itself (low disk space, slskd offline, the Doctor's slskd scan) is left alone, and the jobs that download wait for it as usual.

Focus ends by itself 15 seconds after the last job, once at least one job has run. It also ends when the maintenance queue is paused, when downloads are resumed with [`POST /api/queue/resume`](#post-apiqueueresume), and when the running job has been paused for 10 minutes. It is kept after a restart. `500` when it can't be saved (it then stays off); `503` while Downtify is starting.

---

## Diagnostics

Admin only. See [Export Diagnostics](features/diagnostics.md).

### `GET /api/diagnostics/export`

One plain-text file (`text/plain`, sent as the attachment `downtify-diagnostics-<date>-<time>.txt`) with the system summary, which features are on, the settings and notification settings, the environment variables Downtify reads and about the last 1 MB of the log. Passwords, API keys, tokens, webhook links, cookies and email addresses are replaced by `<removed>`.

---

## Likes

The heart on a library track — see [Liked songs](features/liked-songs.md). Files are library paths, the same ones [`GET /tracks`](#get-tracks) uses. Hearts belong to whoever tapped them: a user sees their own, an admin sees everyone's.

### `GET /api/likes`

The liked files, most recently liked first.

**Response:**

```json
{
  "files": ["Artist - Song.mp3", "My Playlist/Other - Song.flac"],
  "count": 2,
  "playlist": "Downtify Liked Songs"
}
```

`playlist` is the name of the playlist the likes are written to, under `Playlists/` (see [`GET /playlists`](#get-playlists)).

---

### `PUT /api/likes`

Like or unlike one library file. Idempotent: sending the state you want twice changes nothing, so a tap that may not have arrived can be retried.

**Request body:**

```json
{ "file": "Artist - Song.mp3", "liked": true }
```

| Field   | Type    | Required | Description                                                 |
| ------- | ------- | -------- | ----------------------------------------------------------- |
| `file`  | string  | yes      | Library path of the song                                    |
| `liked` | boolean | no       | `true` (the default) to like, `false` to take the like back |

Liking needs a file that is in the library (`404` otherwise); unliking accepts any path, so the like of a file that has since vanished can still be cleared. `400` when `file` is missing.

**Response:** `{ "file": "Artist - Song.mp3", "liked": true, "count": 2 }`

The playlist file is written with the first like and removed with the last.

---

### `POST /api/likes/clear`

Unlike everything of one's own (everything for an admin), which also removes the playlist. No song is deleted.

**Response:** `{ "cleared": 2, "count": 0 }`

---

## Discover

Suggested artists, counted listens and hidden artists — see [Discover](features/discover.md).

### `POST /api/discover`

Artists the library doesn't have yet, ranked from the ones it does. The client sends the library's artists (as the Library page groups them); the server adds listen counts, looks the heaviest ones up on Deezer (answers cached for 7 days) and leaves out the library and hidden artists.

**Request body:**

```json
{
  "library": [
    { "name": "Portishead", "tracks": 12, "liked": 3 },
    { "name": "Massive Attack", "tracks": 8, "liked": 0 }
  ]
}
```

| Field     | Type  | Required | Description                                                                                           |
| --------- | ----- | -------- | ----------------------------------------------------------------------------------------------------- |
| `library` | array | yes      | Every library artist: `name`, `tracks` (songs in the library), `liked` (of those, how many are liked) |

**Response:**

```json
{
  "artists": [
    {
      "name": "Hooverphonic",
      "deezer_id": "1146",
      "picture_url": "https://cdn-images.dzcdn.net/…/500x500-000000-80-0-0.jpg",
      "fans": 402551,
      "score": 4.428,
      "because": ["Portishead", "Massive Attack"]
    }
  ],
  "seeds": ["Portishead", "Massive Attack"],
  "partial": false
}
```

`artists` is best first (at most 48); `because` names up to three library artists that suggested it, the biggest contributor first. `picture_url` is `""` when Deezer has no photo. `seeds` are the library artists that were looked up. `partial` is `true` when Deezer couldn't be asked for some of them — the list is then built from the rest (plus any expired cached answer), not an error. `400` when `library` isn't a list.

---

### `POST /api/discover/collections`

Albums and playlists built on the suggested artists — see [Albums and playlists](features/discover.md#albums-and-playlists). Reuses the (cached) answer of [`POST /api/discover`](#post-apidiscover) and adds one Spotify search per artist, cached for 7 days.

**Request body:** the same `library` as `POST /api/discover`, plus:

| Field          | Type  | Required | Description                                                                                                      |
| -------------- | ----- | -------- | ---------------------------------------------------------------------------------------------------------------- |
| `albums`       | array | no       | `{artist, title}` per library album — left out of the answer (titles match ignoring `(…)`/`[…]`/` - …` suffixes) |
| `playlist_ids` | array | no       | Spotify ids of playlists already downloaded — left out of the answer                                             |

**Response:**

```json
{
  "albums": [
    {
      "name": "Grace",
      "artist": "Jeff Buckley",
      "year": "1994",
      "cover_url": "https://i.scdn.co/image/…",
      "spotify_id": "7yQtjAjhtNi76KRu05XWFS",
      "url": "https://open.spotify.com/album/7yQtjAjhtNi76KRu05XWFS",
      "reason": "similar",
      "because": ["Radiohead"]
    }
  ],
  "more_albums": [/* same shape, "reason": "more_from" */],
  "playlists": [
    {
      "name": "Portishead Radio",
      "owner": "Spotify",
      "cover_url": "https://…",
      "spotify_id": "37i9dQZF1E4BveUiW5aK5l",
      "url": "https://open.spotify.com/playlist/37i9dQZF1E4BveUiW5aK5l",
      "reason": "radio",
      "artist": "Portishead"
    }
  ],
  "artist_urls": {
    "Jeff Buckley": "https://open.spotify.com/artist/3nnQpaTvKb5jCQabZefACI"
  },
  "partial": false
}
```

`albums`: the top album of each of the best 12 suggested artists. `more_albums`: up to two albums per heaviest library artist that aren't in `albums`. `playlists`: Spotify's `<artist> Radio` for the heaviest library artists (`reason: "radio"`), then its `This Is <artist>` for suggested artists (`reason: "this_is"`). `artist_urls`: the Spotify page of each suggested artist the search found by exact name. `partial` as in `POST /api/discover`, also counting failed Spotify searches. `400` when `library` isn't a list.

The web page doesn't use this endpoint any more: it asks the two below, Deezer's answer first. It's kept as it is for other clients.

---

### `POST /api/discover/collections/deezer`

The same shelves from Deezer alone — the web page's first, quick answer (see [Albums and playlists](features/discover.md#albums-and-playlists)). Reuses the (cached) answer of [`POST /api/discover`](#post-apidiscover) and reads each artist's Deezer discography and editorial playlist, cached for 7 days.

**Request body:** what `POST /api/discover/collections` takes, plus:

| Field            | Type  | Required | Description                                                                                          |
| ---------------- | ----- | -------- | ---------------------------------------------------------------------------------------------------- |
| `playlist_names` | array | no       | The library's playlist names — a Deezer playlist already downloaded (known by its title) is left out |

**Response:**

```json
{
  "albums": [
    {
      "name": "Discovery",
      "artist": "Daft Punk",
      "year": "2001",
      "cover_url": "https://cdn-images.dzcdn.net/images/cover/…",
      "source": "deezer",
      "deezer_album_id": "302127",
      "deezer_artist_id": "27",
      "url": "https://www.deezer.com/album/302127",
      "key": "daft punk|discovery",
      "reason": "similar",
      "because": ["Justice"]
    }
  ],
  "more_albums": [/* same shape, "reason": "more_from" */],
  "playlists": [
    {
      "name": "100% Radiohead",
      "owner": "Deezer Artist Editor",
      "cover_url": "https://cdn-images.dzcdn.net/images/playlist/…",
      "source": "deezer",
      "deezer_playlist_id": "3184748882",
      "url": "https://www.deezer.com/playlist/3184748882",
      "reason": "essentials",
      "artist": "Radiohead"
    }
  ],
  "partial": false
}
```

An album is the artist's full album with the most fans (a single or EP only when there's no album). `key` identifies an album across services (artist and title, edition suffixes dropped). `playlists`: Deezer's editorial `100% <artist>` for the suggested artists, when its editors have one. `partial` as in `POST /api/discover`, also counting failed Deezer lookups. `400` when `library` isn't a list.

---

### `POST /api/discover/collections/spotify`

What Spotify adds to the Deezer answer — the web page's second answer, loaded after it. Spotify's own picks (as in [`POST /api/discover/collections`](#post-apidiscovercollections), from the same cached searches), each album looked up on Deezer by artist and title.

**Request body:** what `POST /api/discover/collections` takes, plus:

| Field   | Type  | Required | Description                                                                               |
| ------- | ----- | -------- | ----------------------------------------------------------------------------------------- |
| `shown` | array | no       | The `key` of every album already on the page — left out without being looked up on Deezer |

**Response:** `{albums, more_albums, playlists, partial}`. An album Deezer has comes in the Deezer shape above (`source: "deezer"`, opens in the Finder); one it doesn't keeps the Spotify shape of `POST /api/discover/collections` plus `source: "spotify"` and `key`. `playlists` are only Spotify's `This Is <artist>` (`reason: "this_is"`, `source: "spotify"`) — its `Radio` mixes aren't offered. A match is kept for 30 days (a missing one for 7); a failed lookup is never kept and makes `partial` true. `400` when `library` isn't a list.

---

### `POST /api/discover/listens`

Count one listen to an artist. Sent by the player once a library song has played half its length (or four minutes).

Each counted listen also goes into the account's play history, behind its [Stats](features/stats.md) page (see [`GET /api/stats`](#get-apistats)), with the song's title, album, genre and length: read from the library for a `track_id` or a library `file`, else taken from the body. A `play_id` already reported adds nothing there either. The answer is the same as before: Discover's count for the artist.

**Request body:** `{ "artist": "Portishead" }`

| Field       | Type   | Required     | Description                                                                                                                                   |
| ----------- | ------ | ------------ | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `artist`    | string | one of these | The artist the play counts for                                                                                                                |
| `track_id`  | string | one of these | A [track id](#mobile-api-v1) instead: its album artist is used                                                                                |
| `played_at` | string | no           | ISO 8601 time of the play, for plays reported after being offline (a future time counts as now; a late report never moves `last_played` back) |
| `play_id`   | string | no           | Identifies this play: reporting it again doesn't count it twice                                                                               |
| `file`      | string | no           | The library path of the song (the web player): the play history reads the song from the library                                               |
| `title`     | string | no           | The song's title, when the library can't tell                                                                                                 |
| `album`     | string | no           | Its album, likewise                                                                                                                           |
| `genre`     | string | no           | Its genre, likewise                                                                                                                           |
| `duration`  | number | no           | Its length in seconds, likewise                                                                                                               |

The song's fields are optional and only feed the play history: one of the wrong type is ignored, never refused.

**Response:** `{ "name": "Portishead", "plays": 7, "last_played": "2026-09-26T17:31:40+00:00" }`

`400` when there's no artist to count it for.

---

### `DELETE /api/discover/listens`

Forget every counted listen. The library and likes are untouched.

**Response:** `{ "cleared": 12 }`

---

### `GET /api/discover/blocked`

Hidden artists, most recently hidden first.

**Response:** `[{ "name": "Archive", "blocked_at": "2026-09-26T17:31:03+00:00" }]`

---

### `POST /api/discover/blocked`

Never suggest an artist again. Hiding one twice is a no-op. Names are matched ignoring case and the characters a file name can't hold (`AC/DC` = `ACDC`).

**Request body:** `{ "name": "Archive" }`

**Response:** `{ "name": "Archive", "blocked_at": "2026-09-26T17:31:03+00:00" }` — `400` when `name` is blank.

---

### `DELETE /api/discover/blocked`

Show a hidden artist again.

| Parameter | Type   | Required | Description                   |
| --------- | ------ | -------- | ----------------------------- |
| `name`    | string | yes      | Artist name (query parameter) |

**Response:** `{ "name": "Archive", "removed": true }` — `removed` is `false` when it wasn't hidden.

---

## Stats

Each account's own [Stats](features/stats.md) page: its listening, from the play history every counted listen adds to, and what it downloaded. Signed-in browsers only (`401` without a session, `403` for a paired app); every route reads or changes the caller's own stats, admins included. See `downtify/web/routes/stats.py`.

### `GET /api/stats`

The signed-in account's stats over a period.

| Parameter | Type    | Required | Description                                                                                                |
| --------- | ------- | -------- | ---------------------------------------------------------------------------------------------------------- |
| `days`    | integer | no       | `7`, `30` (default), `90`, `365`, or `0` for all time; anything else is `400`                              |
| `tz`      | integer | no       | The viewer's UTC offset in minutes east of UTC (`60` for UTC+1, default `0`): days start at their midnight |

**Response:**

```json
{
  "days": 30,
  "from": "2026-11-03",
  "to": "2026-12-02",
  "unit": "day",
  "tracked_since": "2026-11-20T18:02:11+00:00",
  "years": [2026],
  "listening": {
    "plays": 212,
    "seconds": 50340,
    "tracks": 131,
    "artists": 48,
    "albums": 37,
    "top_artists": [{ "name": "Portishead", "plays": 31, "seconds": 8120 }],
    "top_albums": [
      { "name": "Dummy", "artist": "Portishead", "plays": 19, "seconds": 4940 }
    ],
    "top_tracks": [
      {
        "title": "Roads",
        "artist": "Portishead",
        "album": "Dummy",
        "plays": 6,
        "seconds": 1830
      }
    ],
    "genres": [{ "name": "Trip Hop", "plays": 80, "seconds": 20110 }],
    "other_genres": { "count": 4, "plays": 9, "seconds": 2001 },
    "no_genre": { "plays": 17, "seconds": 3900 }
  },
  "downloads": {
    "songs": 42,
    "bytes": 412316860,
    "top_artists": [{ "name": "Air", "songs": 12, "bytes": 118000000 }]
  },
  "series": [
    {
      "start": "2026-11-03",
      "end": "2026-11-03",
      "plays": 4,
      "seconds": 950,
      "songs": 0,
      "bytes": 0
    }
  ]
}
```

- `years`: the years the account has plays in, in the viewer's days, oldest first — the page's [Your year in music](features/stats.md#your-year-in-music) cards (see [`GET /api/stats/year`](#get-apistatsyear)).
- `from` / `to`: the first and last day covered, in the viewer's days (`from` is the first play or download for all time). `unit` is what one entry of `series` covers: `day` (7 and 30 days), `week` (90 days: seven days ending `to`, the first one cut at `from`), `month` (365 days: calendar months) — for all time, `day` up to a month of history, `week` up to 26 weeks, `month` beyond.
- `tracked_since`: the account's first recorded play (any period), `null` when it has none — the page's "start now" note.
- `listening`: plays in the period. `seconds` adds up the songs' lengths; `tracks`, `artists` and `albums` count different ones. The top lists hold 10 entries, most plays first, then the longest listened, then by name; a song is grouped by artist and title (`(Remastered)` and `feat.` dropped), an album by artist and title (edition suffixes dropped). `genres`: the 12 biggest by plays (spellings differing only in case merged), `other_genres` the rest added up, `no_genre` the plays of songs without one.
- `downloads`: the songs the account came to own in the period (see [What counts as a download](features/stats.md#what-counts-as-a-download)) and are still in the library, their size now, and the 10 artists with the most of them.
- `series`: plays, seconds, songs downloaded and their bytes per `unit`, oldest first.

---

### `GET /api/stats/year`

The signed-in account's [Your year in music](features/stats.md#your-year-in-music): its plays in one calendar year, counted and grouped as for [`GET /api/stats`](#get-apistats).

| Parameter | Type    | Required | Description                                                                                                                  |
| --------- | ------- | -------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `year`    | integer | no       | From `2000` to next year (default: the viewer's current year); anything else is `400`                                        |
| `tz`      | integer | no       | The viewer's UTC offset in minutes east of UTC, as for `GET /api/stats`: the year runs from its 1 January to its 31 December |

**Response:**

```json
{
  "year": 2026,
  "from": "2026-01-01",
  "to": "2026-12-04",
  "years": [2025, 2026],
  "since": null,
  "totals": {
    "plays": 1643,
    "seconds": 411641,
    "songs": 51,
    "artists": 16,
    "albums": 20
  },
  "top_artists": [
    {
      "name": "Massive Attack",
      "plays": 228,
      "seconds": 63410,
      "cover_file": "Massive Attack/Mezzanine/01 - Angel.mp3"
    }
  ],
  "top_songs": [
    {
      "title": "Kiara",
      "artist": "Bonobo",
      "album": "Black Sands",
      "plays": 57,
      "seconds": 13110,
      "cover_file": "Bonobo/Black Sands/01 - Kiara.mp3"
    }
  ],
  "top_albums": [
    {
      "name": "Mezzanine",
      "artist": "Massive Attack",
      "plays": 228,
      "seconds": 63410,
      "cover_file": "Massive Attack/Mezzanine/01 - Angel.mp3"
    }
  ],
  "genres": [{ "name": "Electronic", "plays": 489, "seconds": 120020 }],
  "other_genres": { "count": 0, "plays": 0, "seconds": 0 },
  "no_genre": { "plays": 0, "seconds": 0 },
  "months": [{ "month": 1, "plays": 174, "seconds": 43200 }],
  "busiest_day": { "date": "2026-08-15", "plays": 46, "seconds": 12128 },
  "first_song": {
    "title": "Teardrop",
    "artist": "Massive Attack",
    "album": "Mezzanine",
    "played_at": "2025-12-31T23:21:00+00:00",
    "date": "2026-01-01",
    "cover_file": "Massive Attack/Mezzanine/03 - Teardrop.mp3"
  },
  "new_artists": {
    "count": 9,
    "top": [
      {
        "name": "Daft Punk",
        "plays": 185,
        "seconds": 47300,
        "cover_file": "Daft Punk/Discovery/01 - One More Time.mp3"
      }
    ]
  },
  "streak": { "days": 52, "first": "2026-06-01", "last": "2026-07-22" }
}
```

- `from` / `to`: the year's first and last day, in the viewer's days; `to` is today while the year runs. `years`: the years the account has plays in (as in `GET /api/stats`). `since`: the day of the account's first play ever when it falls inside the year after 1 January (the page says "Since"), else `null`.
- `totals`: plays, the songs' lengths added up (`seconds`), and how many different songs, artists and albums. The top lists hold 5 entries each, ranked and grouped as in `GET /api/stats`; `cover_file` is a library file whose embedded cover shows the song, album or artist ([`GET /cover`](#get-cover)), `null` when the library has none (or only songs hidden from the caller). `genres`, `other_genres` and `no_genre` as in `GET /api/stats`.
- `months`: 12 entries, January first. `busiest_day`: the day with the most plays (then the most listened, then the earliest). `first_song`: the year's first play, with the viewer's `date`. `streak`: the longest run of consecutive days with a play (the earliest of equally long ones). Each is `null` in a year without plays.
- `new_artists`: the artists whose first play ever, in the account's whole history, is in the year: how many, and the 5 played most that year.

The share image is drawn by the page itself; nothing about it reaches the server.

---

### `POST /api/stats/listens`

Add a streamed song — one that isn't in the library — to the account's play history, once it has played as long as a library song must for [`POST /api/discover/listens`](#post-apidiscoverlistens). Discover isn't told: it keeps learning from library songs.

**Request body:** `{ "artist": "Massive Attack", "title": "Teardrop", "album": "Mezzanine", "duration": 330 }`

| Field       | Type   | Required | Description                                                           |
| ----------- | ------ | -------- | --------------------------------------------------------------------- |
| `artist`    | string | yes      | The artist the play counts for                                        |
| `title`     | string | yes      | The song's title                                                      |
| `album`     | string | no       | Its album                                                             |
| `genre`     | string | no       | Its genre                                                             |
| `duration`  | number | no       | Its length in seconds (counted up to 6 hours)                         |
| `played_at` | string | no       | ISO 8601 time of the play, as for `POST /api/discover/listens`        |
| `play_id`   | string | no       | Identifies this play: reporting it again doesn't add it a second time |

Text is cut to 300 characters. `400` for a missing artist or title, a field of the wrong type, or a negative length.

**Response:** `{ "recorded": true }` — `false` for a `play_id` already reported.

---

### `DELETE /api/stats/listens`

**Clear statistics**: forget the account's play history. Its downloads, and Discover's listen counts ([`DELETE /api/discover/listens`](#delete-apidiscoverlistens)), stay as they are.

**Response:** `{ "cleared": 212 }`

---

## Previews

### `GET /api/preview`

A song's 30-second preview clip from Deezer, for a song without a `preview_url` of its own (a YouTube Music result, or a Spotify playlist track past what the embed lists). Kept for third-party clients: the web UI streams songs in full through [`GET /api/stream`](#get-apistream) instead.

| Parameter  | Type   | Required | Description                                                 |
| ---------- | ------ | -------- | ----------------------------------------------------------- |
| `artist`   | string | yes      | The song's (first) artist                                   |
| `title`    | string | yes      | The song's title                                            |
| `duration` | number | no       | Its length in seconds — among matches, the closest one wins |

**Response:** `{ "preview_url": "https://cdnt-preview.dzcdn.net/…" }`

Only a Deezer song by that artist with that title counts (both compared ignoring case and `(Live)`/`[Remastered]`/` - Radio Edit` style suffixes); `preview_url` is `""` when there's none. `503` when Deezer can't be reached or refuses (rate limit). The link is Deezer's own, short-lived — ask again rather than storing it.

---

## Buy links

### `GET /api/buy`

Where to buy a song, an album or an artist's music, to support them — the **Support the artist** dialog (see [Support the Artist](features/support-artists.md)). Paired apps may call it too.

| Parameter | Type   | Required | Description                                                                               |
| --------- | ------ | -------- | ----------------------------------------------------------------------------------------- |
| `artist`  | string | yes      | The (first) artist                                                                        |
| `title`   | string | no       | A song's title: the links are for that song                                               |
| `album`   | string | no       | Without `title`, the links are for this album; with neither, for everything by the artist |
| `country` | string | no       | Two-letter store country (`BR`); the US store when missing or invalid                     |

**Response:**

```json
{
  "kind": "track",
  "query": "Portishead Roads",
  "links": [
    {
      "store": "itunes",
      "label": "iTunes Store",
      "url": "https://music.apple.com/br/album/roads/1440653096?i=1440653203&uo=4",
      "match": true,
      "price": 2.9,
      "currency": "BRL"
    },
    {
      "store": "bandcamp",
      "label": "Bandcamp",
      "url": "https://bandcamp.com/search?q=Portishead+Roads&item_type=t",
      "match": false,
      "price": null,
      "currency": ""
    },
    {
      "store": "qobuz",
      "label": "Qobuz",
      "url": "https://www.qobuz.com/us-en/search/tracks/Portishead%20Roads",
      "match": false,
      "price": null,
      "currency": ""
    },
    {
      "store": "website",
      "label": "Official website",
      "url": "https://portishead.co.uk",
      "match": true,
      "price": null,
      "currency": ""
    }
  ]
}
```

`kind` is `track`, `album` or `artist`. The links come in this order, `website` only when the artist's saved profile has one. `match: true` means the link opens the item itself; `false` means it is a search for `query`. The `itunes` link is the iTunes Store item, looked up with Apple's public iTunes Search API, when one has the same artist and title (album, for an album) — else an Apple Music search. `price`/`currency` are set only on an iTunes Store song or album sold on its own (`null` for an artist, and for a song sold only with its album). Answers from Apple are kept in memory while the server runs. `400` without `artist`.

---

## Streaming

### `GET /api/music-video`

Client. The music video saved for a library song (see [Music Videos](features/music-videos.md)): `?file=` the song's library path. **Response:** `{ "video": "Artist/Album/03 - Song-video.mp4", "url": "/api/music-video/file?file=…", "crop": { "width": 464, "height": 360, "x": 88, "y": 0, "video_width": 640, "video_height": 360 }, "video_id": "dQw4w9WgXcQ", "kind": "video", "others": [] }` — `video_id` is the YouTube video it came from (`""` for a video file found already in place), `crop` is the picture's box when black bars are burnt into the video (measured with ffmpeg the first time it is asked for, if not when it was saved), `null` when there are none; `kind` is what a check found the video is (as in [`GET /api/music-videos`](#get-apimusic-videos)), `""` before one; `others` lists the song's other videos — the live one its official video was [saved next to](features/music-videos.md#the-official-video-next-to-a-live-one), and any [added by hand](features/music-videos.md#several-videos-for-one-song), several of one kind too — as `{ "video": "Artist/Album/03 - Song-live.mp4", "kind": "live", "label": "Harbor Hall", "video_title": "Song (Live at Harbor Hall)", "url": "/api/music-video/file?file=…&video=…", "crop": null, "video_id": "…" }`, `[]` for a song with one video; `label` is what tells two of a kind apart, the concert its YouTube title names (`""` when it names none). `404` when the song has none (or isn't in the library, or is hidden from you).

---

### `GET /api/music-video/file`

Client. That video itself (`?file=` the song's library path, not the video's), with `Range` support for seeking; `?video=` (the library path of one of the song's other videos: the `url` in `others` above) gives that video instead, `?kind=live` the song's first other video of that kind. `404` as above, or when the song has no such other video.

---

### `GET /api/music-videos`

Client. Every music video saved in the library that you can see (the Library's **Videos** tab, see [Music Videos](features/music-videos.md#the-videos-tab)), the most recently saved first. A song hidden from you, or whose video file is gone, is left out. **Response:**

```json
{
  "videos": [
    {
      "file": "a-ha/Hunting High and Low/Take On Me.mp3",
      "video": "a-ha/Hunting High and Low/Take On Me-video.mp4",
      "video_id": "djV11Xbc914",
      "added_at": "2026-12-06 14:03:11",
      "crop": null,
      "kind": "",
      "url": "/api/music-video/file?file=…",
      "poster": "/api/music-video/poster?file=…&v=djV11Xbc914",
      "duration": 244.0,
      "width": 1440,
      "height": 1080,
      "others": [],
      "song": {
        "file": "a-ha/Hunting High and Low/Take On Me.mp3",
        "title": "Take On Me",
        "artist": "a-ha",
        "album": "Hunting High and Low",
        "…": "…"
      }
    }
  ]
}
```

`song` is the song's row, as in [`GET /tracks`](#get-tracks). `crop` is as in [`GET /api/music-video`](#get-apimusic-video). `others` is the song's other videos, as there, each with a `poster` link too; one row per song, with the video it plays first. `kind` is what a [check of the saved videos](features/music-videos.md#checking-the-videos-already-saved) found the video is by its YouTube title (`video`, `live`, `lyric`, `audio` or `other`), and `""` before one. `duration`, `width` and `height` are `null` until the video's picture has been made: the first answer starts making the missing ones in the background (ffmpeg), and the next lists them.

---

### `GET /api/music-video/poster`

Client. A frame of the song's music video as a JPEG (at most 960 px wide, black bars cropped away), made by ffmpeg the first time it is asked for and kept in `<data>/video_posters`: `?file=` the song's library path, `?v=` the value in the `poster` link of [`GET /api/music-videos`](#get-apimusic-videos), which changes with the video so the browser may keep the picture for a week. `?video=` or `?kind=live` gives a frame of that other video of the song's, as for the video itself (the `poster` link in `others`). `404` when the song has no such video, the picture can't be made, or the song is hidden from you.

---

### `GET /api/music-video/search`

Client. YouTube Music's music videos for a search (the search page's **Music videos**, see [Music Videos](features/music-videos.md#from-the-search-results)): `?query=` and `?limit=` (1–30, default 12). **Response:** a list, in YouTube Music's order:

```json
[
  {
    "video_id": "djV11Xbc914",
    "title": "Take On Me (Official Video)",
    "song_title": "Take On Me",
    "artists": ["a-ha"],
    "song_artists": ["a-ha"],
    "duration": "4:04",
    "duration_seconds": 244,
    "thumbnail_url": "https://i.ytimg.com/vi/djV11Xbc914/hqdefault.jpg",
    "official": true,
    "views": "2.5B",
    "url": "https://www.youtube.com/watch?v=djV11Xbc914",
    "library": {
      "file": "a-ha/Take On Me.mp3",
      "title": "Take On Me",
      "artist": "a-ha",
      "has_video": true,
      "saved": true
    }
  }
]
```

`song_title` is the title without decorations like "(Official Video)"; `artists` uploaded the video and `song_artists` sing the song — the same, except for a fan's upload titled "Artist - Title", which names the song's artist itself. `official` marks the artist's own music video. `library` is the library song the video belongs to (the song downloaded from this very video, else the same title and artist, among the songs you can see), with `has_video` when it has a music video saved and `saved` when this one is it; `null` when the library doesn't have the song. Answers `[]` for an empty query; refused in [library-only mode](features/library-only.md).

---

### `GET /api/music-video/choices`

Client. The videos to choose a library song's music video from (**Choose music video…**, see [Music Videos](features/music-videos.md#choosing-a-video-yourself)): `?file=` the song's library path, `?query=` what to search for (at most 500 characters). An empty `query` searches YouTube Music for the song's artist and title, as a download does; a YouTube or YouTube Music link to one video (`watch?v=`, `youtu.be/`, `/shorts/`, `/live/`) or a bare video id gives that one video. **Response:**

```json
{
  "song": {
    "file": "a-ha/Take On Me.mp3",
    "title": "Take On Me",
    "artist": "a-ha",
    "album": "Hunting High and Low",
    "duration": 225,
    "video_id": ""
  },
  "choices": [
    {
      "video_id": "djV11Xbc914",
      "title": "a-ha - Take On Me (Official Video)",
      "song_title": "Take On Me",
      "artists": ["a-ha"],
      "song_artists": ["a-ha"],
      "duration": "4:04",
      "duration_seconds": 244,
      "thumbnail_url": "https://i.ytimg.com/vi/djV11Xbc914/hqdefault.jpg",
      "official": true,
      "views": "2.5B",
      "url": "https://www.youtube.com/watch?v=djV11Xbc914",
      "kind": "video",
      "reason": "",
      "note": "",
      "saved": false
    }
  ],
  "videos": []
}
```

Each choice is a card as in [`GET /api/music-video/search`](#get-apimusic-videosearch) without `library` (a pasted link's card comes from YouTube's oEmbed: its title and channel, `duration` `""` and `duration_seconds` `null`, `official` `false`), plus what Downtify makes of it for this song: `kind` by its title (`video`, `live`, `lyric`, `audio` or `other`; `""` for a video without a title), and when the matching rules say it may not be the song's video a `reason` (`about`: a playthrough or the like, `audio`: only the audio with a picture, `version`: another version, `length`: too far from the song's length) with a `note` in English (`The video is 5:20 long, the song 3:20`), both `""` otherwise. `saved` marks a video the song has now (the one it plays first or [another of its videos](features/music-videos.md#several-videos-for-one-song)); `song.video_id` is the id of the one it plays first (`""` without one). `videos` lists the song's videos, the one it plays first, as `{ "video", "video_id", "kind", "label", "video_title", "playing" }` (`label` as in `others` of [`GET /api/music-video`](#get-apimusic-video)): what a choice can take the place of, `[]` for a song without a video. Nothing is downloaded: save one with [`POST /api/music-video/download`](#post-apimusic-videodownload). `400` for a link that isn't to one YouTube video (`That link is not a YouTube video`), `404` when the song isn't in the library or is hidden from you; refused in [library-only mode](features/library-only.md).

---

### `GET /api/music-video/preview`

Client. A small copy of a YouTube video, to watch before saving it: `?video_id=` and, when known, `?duration=` (seconds, to refuse a long video before fetching anything). The first request fetches it into `<data>/video_preview_cache` — YouTube's 360p MP4 when there is one, else a picture of at most 480p merged with the sound — and later ones are served from disk, with `Range` support for seeking. The cache is pruned least-recently-used past `DOWNTIFY_VIDEO_PREVIEW_CACHE_MB` (default 512), one fetch at a time. `400` for a malformed id or a video longer than the length limit for streaming, `503` when YouTube can't provide it.

---

### `GET /api/music-video/song`

Client. The song a music video belongs to, found on YouTube Music: `?title=` (the card's `song_title`), `?artist=` (repeatable: `song_artists`), `?duration=` (seconds; the closest length wins) and `?video_id=`. **Response:** a song row like [`GET /api/songs/search`](#get-apisongssearch)'s, with `download_by_metadata: true` and, when `video_id` is a video id, `music_video_id`. Sent to [`POST /api/download/url`](#post-apidownloadurl) as its body, it downloads the song and then saves that video next to it (whether **Download music videos** is on or not). `404` when YouTube Music has no song with that title and artist.

---

### `POST /api/music-video/download`

Client. Save a video as the music video of a song already in the library. **Body:** `{ "video_id": "djV11Xbc914", "file": "a-ha/Take On Me.mp3", "target": "" }` (`file` as `GET /tracks` lists it). It is named and formatted like the videos saved with downloads, replaces the one the song had (deleted once the new one is in; a failed download leaves it as it was), and answers once it is saved: `{ "file": "a-ha/Take On Me.mp3", "video": "a-ha/Take On Me-video.mp4", "video_id": "djV11Xbc914", "target": "" }`. `target` (optional) says where it goes: `""` in place of the video the song plays first, `"add"` beside the song's videos as [another one](features/music-videos.md#several-videos-for-one-song) (named for its kind; an official video added to a song that plays a live one plays first instead), or the library path of one of its other videos (`videos` of [`GET /api/music-video/choices`](#get-apimusic-videochoices)) to replace that one. A video the song has already isn't saved twice. Asking again while it downloads waits for the same download. `400` for a malformed video id or a `target` that is none of the song's videos, `403` when the song already has another video, or you add to or replace one of a song's videos, and you aren't an admin, `404` when the song isn't in the library or is hidden from you, `502` when YouTube gave no video, `507` when your [storage quota](features/storage-quotas.md) is full. Logged in the activity log as a download. A video saved this way was picked by hand, so it is kept as it is: a [check of the saved videos](features/music-videos.md#checking-the-videos-already-saved) never lists it, and its YouTube title is read once to note whether it is a live or lyric video.

---

### `GET /api/stream/file`

A track's full audio, downloaded once into `/data/stream_cache` and served from this server with seeking support — what plays in the built-in player when the song behind a row isn't downloaded yet. This is what keeps playback working where the browser itself can't reach YouTube (or only slowly): the only YouTube traffic is server-side, and the second play of a track never touches YouTube at all.

| Parameter  | Type   | Required | Description                                                                                                |
| ---------- | ------ | -------- | ---------------------------------------------------------------------------------------------------------- |
| `video_id` | string | yes      | The song's YouTube video id (11 characters)                                                                |
| `duration` | number | no       | The track's length in seconds, when the caller knows it — refused before any download when over 10 minutes |

The first request for a video downloads it (concurrent requests share one download); the cache is pruned least-recently-used past `DOWNTIFY_STREAM_CACHE_MB` (default 1024) with at most `DOWNTIFY_STREAM_CONCURRENCY` downloads at once (default 2). `400` for a malformed id and for tracks over 10 minutes (the served file's probed length is enforced either way, so long uploads never accumulate), `503` when YouTube can't provide the audio — including age-gated tracks without usable cookies (see [YouTube Cookies](features/youtube-cookies.md)). A stream never lands in the library, the activity log or the saved player session.

Cancelling a cache request does not cancel another caller waiting for the same video. When the last caller cancels before the download starts, the queued download is removed. A download already running in yt-dlp finishes into the cache and still counts toward the concurrency limit until it finishes; a new playback or prefetch request for that video shares the running download instead of starting another one. An unsuccessful download can be retried.

A cached file keeps its `ETag` across requests while the audio is unchanged. Clients can send that validator in `If-Range` to get `206 Partial Content` for a satisfiable range.

The web UI plays the queue through undownloaded rows without stopping and warms one track ahead: at each track's start, and again the moment it has fully loaded, the next track's download starts in the background (see [`POST /api/stream/prefetch`](#post-apistreamprefetch)), so skipping starts instantly. A run of unresolvable tracks is skipped (an error after three in a row).

### `POST /api/stream/prefetch`

Start caching a video's audio without waiting for it. Body `{ "video_id" }`; answers `{ "queued": true }` at once while the download continues detached — how the player warms the next track up the moment the current one has loaded, so skipping starts instantly. `400` for a malformed id, `503` when streaming isn't ready.

### `GET /api/stream`

The same audio as a fresh direct URL (`{ "url": "https://r1---sn.googlevideo.com/…" }`, usually AAC) — for third-party clients. Short-lived and bound to the server's network: fetch it on demand, never cache or persist it. Same `400`/`503` contract as above.

---

## Similar tracks

### `GET /api/similar/tracks`

Tracks similar to one track, from YouTube Music's own radio mix for it, backing the [Similar](features/similar.md) page. Needs no key.

| Parameter | Type   | Required                | Description                                                    |
| --------- | ------ | ----------------------- | -------------------------------------------------------------- |
| `artist`  | string | either this or `track`  | The seed track's artist (a bare artist seeds from its top hit) |
| `track`   | string | either this or `artist` | The seed track's title                                         |
| `limit`   | number | no                      | How many similar tracks to return (default `20`, max `50`)     |

**Response:** `{ "artist": "Cher", "track": "Believe", "source": "youtube", "tracks": [{ "song_id": "…", "name": "Strong Enough", "artists": ["Cher"], "cover_url": "https://…", "duration": 224, "url": "https://music.youtube.com/watch?v=…", "match": 0.9 }] }` — full song objects plus `match`, which decays with the row's position since YouTube gives no score.

`502` when YouTube Music can't be used (unknown track, network). Rows stream through [`GET /api/stream/file`](#get-apistreamfile) for playback and download straight away.

---

## Playlist downloads

Spotify playlists downloaded through `POST /api/download/batch`, checked against Spotify for missing tracks. See [Playlist downloads](features/slskd-navidrome.md#playlist-downloads).

A playlist report looks like:

```json
{
  "batch_id": 4,
  "spotify_playlist_id": "37i9dQZF1DXcBWIGoYBM5M",
  "playlist_name": "Today's Top Hits",
  "playlist_url": "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
  "expected_count": 50,
  "downloaded_count": 48,
  "missing_count": 2,
  "missing_tracks": [/* song objects, when requested */],
  "active_in_queue": 0,
  "status": "incomplete",
  "source": "spotify",
  "started_at": "…",
  "finished_at": "…"
}
```

### `GET /api/playlists/batches`

Every tracked playlist download, as summary reports: one's own for a user, everyone's for an admin.

**Response:** `{ "playlists": [ /* reports */ ], "count": 1 }`

---

### `GET /api/playlists/batches/{spotify_playlist_id}`

One playlist's report, checked against its cached Spotify track list.

| Parameter | Type    | Required | Description                                              |
| --------- | ------- | -------- | -------------------------------------------------------- |
| `tracks`  | boolean | no       | Include `missing_tracks`. Default: `true`                |
| `refresh` | boolean | no       | Refetch the track list from Spotify instead of the cache |

**Response:** A playlist report. `404` if the playlist isn't tracked (or isn't theirs, for a user).

---

### `DELETE /api/playlists/batches/{spotify_playlist_id}`

Delete the playlist like `DELETE /api/library/playlist`, and also stop tracking it (playlist download records, cached Spotify track list, and its Playlist Monitor entry, if any).

**Response:** Same as `DELETE /api/library/playlist`, plus `spotify_playlist_id`.

---

### `POST /api/playlists/batches/{spotify_playlist_id}/link-existing`

Add the playlist's songs the library already holds to it, without downloading anything: a song counts as held when a library file has the same ISRC, or the same lead artist and title (`feat.`/`with` credits and remaster tags folded away) and a length within 3 seconds. That covers older downloads saved under another name and files in [existing music folders](features/external-library.md). Each song found joins the playlist's catalog (and its M3U and Navidrome playlist, when those are on) and is indexed under its Spotify id. Used by **Add … from library** on a playlist's **Missing** filter.

**Response:** `{ "linked": 4, "missing_count": 2, "playlist_name": "Road Trip" }` — `linked` is how many songs joined the playlist, `missing_count` what it still misses. `404` if the playlist isn't tracked (or isn't theirs, for a user).

---

### `GET /api/playlists/incomplete`

Tracked playlist downloads that are still missing tracks (one's own for a user).

**Response:** `{ "playlists": [ /* reports */ ], "count": 1 }`

---

### `POST /api/playlists/incomplete/download-missing`

Queue only the tracks of a Spotify playlist that aren't in the library yet. For a user, tracks on disk that someone else downloaded count as missing: queuing them claims the shared files instead of downloading twice. Songs [hidden from the playlist](features/hidden-playlist-songs.md) are never missing, here or in the batch reports' counts.

**Request body:** `{ "spotify_playlist_id": "…" }` or `{ "playlist_url": "https://open.spotify.com/playlist/…" }`, optionally with `"generate_m3u": true`.

With **Download again if the file exists** off, songs the library already holds (see [`link-existing`](#post-apiplaylistsbatchesspotify_playlist_idlink-existing)) are added to the playlist first and aren't queued; `linked_from_library` says how many.

**Response:** Same as `POST /api/download/batch`, plus `missing_count`, `playlist_name` and `linked_from_library`. When nothing is missing: `{ "count": 0, "message": "Playlist already complete", "catalog_linked": 12, "linked_from_library": 0, "playlist_refresh": true }`.

---

## Playlist M3U

### `POST /api/playlist/m3u`

Write an M3U file for a playlist after per-track downloads are complete. `playlist_url` can be a Spotify, Deezer or YouTube Music playlist.

**Request body:**

```json
{
  "playlist_url": "https://open.spotify.com/playlist/…",
  "tracks": [
    {
      "filename": "My Playlist/Artist - Title.mp3",
      "title": "Title",
      "artist": "Artist",
      "duration": 210
    }
  ]
}
```

**Response:** `{ "path": "/downloads/…/playlist.m3u", "count": 12 }`

---

## Playlist Monitor

Watches belong to whoever created them (admins see every watch); sweeps attribute their downloads to the watch owner.

### `GET /api/monitor/playlists`

List all watches (playlists and artists).

**Response:** Array of watch objects. Each has a `kind` of `"playlist"`, `"artist"` or `"podcast"`, and a `source` of `"spotify"`, `"deezer"` or `"youtube_music"` (the service the watch was added from, read from its `url`; meaningless for a podcast watch). `spotify_id` is the watch's unique key: the Spotify or YouTube Music playlist id, `deezer:playlist:<id>` for a Deezer playlist, an artist's YouTube Music channel id, or a podcast's RSS feed URL. For an artist watch, `last_track_count` is the number of releases, `release_types` the kinds of release it downloads (a subset of `["album", "single", "ep"]`, in that order) and `new_only` whether it skips what the artist had released when the watch started — see [Choosing what to download](features/playlist-monitor.md#choosing-what-to-download). Playlist watches carry the same two fields at their defaults (all kinds, `false`); they don't mean anything there.

A podcast watch only ever appears here — it's created, updated and deleted through [`POST /api/podcasts/subscribe`](#podcasts) and friends, not through this endpoint's `POST`/`PATCH`/`DELETE`, since a podcast needs a retention policy the generic watch shape has no room for.

---

### `POST /api/monitor/playlists`

Add a watch. Triggers an immediate initial download.

**Request body:**

```json
{
  "url": "https://open.spotify.com/playlist/…",
  "interval_minutes": 60
}
```

| `url`                                                                                                                            | Creates                                                                                                                         |
| -------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| Spotify playlist URL                                                                                                             | A playlist watch                                                                                                                |
| Public Deezer playlist URL (`deezer.com/playlist/…`)                                                                             | A playlist watch                                                                                                                |
| YouTube Music playlist URL (`…/playlist?list=…`)                                                                                 | A playlist watch                                                                                                                |
| ListenBrainz weekly playlist (`listenbrainz.org/user/<name>/recommendations/#weekly-exploration`, `#weekly-jams`, `#daily-jams`) | A playlist watch that moves to each new one ([Weekly playlists](features/listenbrainz.md#weekly-playlists))                     |
| ListenBrainz playlist URL (`listenbrainz.org/playlist/<id>`)                                                                     | A playlist watch                                                                                                                |
| Spotify artist URL                                                                                                               | An artist watch (resolved to the matching YouTube Music artist — see [Artist Watch](features/playlist-monitor.md#artist-watch)) |
| YouTube Music artist URL (`…/channel/UC…` or `…/@handle`)                                                                        | An artist watch                                                                                                                 |

An artist watch also takes:

| Field           | Type    | Description                                                                                                                                              |
| --------------- | ------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `release_types` | array   | Kinds of release to download: any of `album`, `single`, `ep` (default: all). Unknown values are ignored; `400` when none is left                         |
| `new_only`      | boolean | Skip everything already released; only later releases download (default `false`). The first check then records the discography instead of downloading it |

Both are ignored for a playlist link.

**Response:** Watch object. `400` if the URL is none of the above, `409` if it is already watched (an artist added by handle and by channel URL is the same watch), `404` if no matching YouTube Music artist exists. A Spotify artist URL is also `409` when no YouTube Music artist has exactly that name — the YouTube Music artist URL is needed then (see [Artist Watch](features/playlist-monitor.md#artist-watch)).

---

### `PATCH /api/monitor/playlists/{playlist_id}`

Update a watch.

**Request body:** Partial object with any of:

| Field               | Type            | Description                                                                                                                                                                                                                                       |
| ------------------- | --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `interval_minutes`  | integer         | Check interval                                                                                                                                                                                                                                    |
| `enabled`           | boolean         | Pause (`false`) or resume (`true`)                                                                                                                                                                                                                |
| `url`               | string          | A new link for the watch — same kinds as in `POST`                                                                                                                                                                                                |
| `release_types`     | array           | Artist watches only — as in `POST`                                                                                                                                                                                                                |
| `new_only`          | boolean         | Artist watches only. `true` records whatever is out at the next check as skipped; `false` forgets the skipped releases so the next check downloads them                                                                                           |
| `musicbrainz_kinds` | array or `null` | Artist watches only. The MusicBrainz secondary types this watch downloads: any of `mixtape`, `soundtrack`, `live`, `compilation`, `remix`, `dj-mix`, `demo`; `null` follows the `artist_watch_musicbrainz_kinds` setting. `400` for anything else |

Changing `release_types`, `new_only` or `musicbrainz_kinds` starts a check in the background if the watch is enabled, and is a `400` on a playlist watch. A `url` that points at the **same** playlist or artist only replaces the stored `url`. One that points at a **different** playlist or artist of the same kind retargets the watch: `spotify_id`, `name` and `url` change, `last_checked` becomes `null`, `last_track_count` becomes `0`, and its downloaded-track and seen-release history is cleared. If the watch is enabled, a first check starts in the background, as after `POST`. An unchanged `url` is ignored.

**Response:** Updated watch object. `404` if there is no such watch; for a new `url`: `400` if it isn't a supported link or is the other kind (an artist link for a playlist watch, or the reverse), `409` if another watch already follows it, `404`/`502` if it can't be resolved. On an error nothing is changed.

---

### `PATCH /api/monitor/playlists`

Give several watches the same interval and/or active state at once (the Monitor page's **Select**).

**Request body:**

| Field              | Type    | Description                           |
| ------------------ | ------- | ------------------------------------- |
| `ids`              | array   | The watches to change (at most 5 000) |
| `interval_minutes` | integer | Check interval, at least 1            |
| `enabled`          | boolean | Pause (`false`) or resume (`true`)    |

At least one of `interval_minutes` and `enabled` is required. Nothing else about the watches changes, and no check starts.

**Response:** `{ "updated": [watch…], "missing": [id…] }` — the updated watch objects, and the ids that don't exist or belong to another account (unless you're an admin), which are left alone. `400` for an empty or invalid `ids`, a bad `interval_minutes`, or nothing to change.

---

### `DELETE /api/monitor/playlists/{playlist_id}`

Stop monitoring a playlist.

**Response:** `{ "deleted": true }` or `{ "deleted": false }`

---

### `POST /api/monitor/playlists/{playlist_id}/check`

Trigger an immediate check for a specific playlist outside the normal schedule.

**Response:** `{ "downloaded": 3 }`

---

### `GET /api/monitor/progress`

How far each watch has got: its songs in the library (`done`), failing (`failed`, tried again later) and not tried yet (`to_go`) — see [Download progress](features/playlist-monitor.md#download-progress). For an artist watch the songs are the tracks of the releases it downloads that are out; `unread` counts its releases whose track list isn't read yet (not in `total`). For a playlist they are its tracks at the last check. `repeats` counts songs the watch downloaded more than once. A user gets their own watches; an admin every watch. Podcast watches are left out.

**Response:**

```json
{
  "watches": [
    {
      "id": 1,
      "kind": "artist",
      "done": 140,
      "failed": 12,
      "to_go": 48,
      "total": 200,
      "unread": 3,
      "repeats": 0
    }
  ],
  "totals": {
    "artist": {
      "done": 140,
      "failed": 12,
      "to_go": 48,
      "total": 200,
      "unread": 3,
      "repeats": 0
    },
    "playlist": {
      "done": 0,
      "failed": 0,
      "to_go": 0,
      "total": 0,
      "unread": 0,
      "repeats": 0
    }
  }
}
```

### `GET /api/monitor/stats`

Each watch's storage, download status and activity — see [Activity and storage per watch](features/playlist-monitor.md#activity-and-storage-per-watch). A user gets their own watches; an admin every watch. Podcast watches are left out.

| Query  | Description                                   |
| ------ | --------------------------------------------- |
| `days` | The activity period, `1`–`365` (default `30`) |

**Response:**

```json
{
  "days": 30,
  "bucket_days": 7,
  "generated_at": "2026-10-27T08:46:36+00:00",
  "totals": {
    "watches": 2,
    "files": 512,
    "bytes": 4294967296,
    "shared_files": 40
  },
  "watches": [
    {
      "id": 1,
      "storage": {
        "files": 300,
        "missing": 2,
        "unique_files": 280,
        "shared_files": 20,
        "bytes": 2600000000,
        "unique_bytes": 2400000000,
        "shared_bytes": 200000000,
        "share_bytes": 2500000000
      },
      "status": {
        "downloaded": 250,
        "linked": 30,
        "unknown": 20,
        "failing": 3
      },
      "providers": { "youtube-music": 290, "slskd": 10 },
      "period": {
        "added": 60,
        "downloaded": 58,
        "linked": 4,
        "unknown": 2,
        "initial": 0,
        "bytes": 520000000
      },
      "rate": { "per_day": 2.0, "per_week": 14.0, "per_month": 60.0 },
      "series": [12, 15, 16, 17],
      "trend": { "direction": "up", "slope": 1.6 },
      "last_added_at": "2026-10-26T03:00:12+00:00"
    }
  ]
}
```

- `totals` counts a file once however many watches hold it; `shared_files` are the files more than one watch holds.
- `storage` covers the watch's songs on disk (`missing`: recorded but gone). `unique_*` are the files no other watch holds — other accounts' watches included — `shared_*` the rest, and `share_bytes` splits each shared file evenly between its watches.
- `status` says how the songs on disk got into the watch: `downloaded` (the watch fetched them), `linked` (already in the library), `unknown` (recorded before this was kept); `failing` is how many tracks keep failing to download.
- `period` counts the watch's additions in the last `days`. `added` (`downloaded` + `unknown`) grew the library; `linked` didn't; `initial` came with the watch's first check and is left out of the others. `bytes` is the space of the added songs still on disk.
- `rate` is `added` over the period, or over the watch's own age when it's younger. `series` is added songs per bucket of `bucket_days` (1 for periods up to 14 days, else 7), oldest first, whole buckets only. `trend.direction` is `up`, `down`, `steady`, `idle` (nothing added) or `new` (fewer than three buckets); `slope` is the fitted change in songs per bucket, per bucket.
- A watch retargeted at another playlist only counts what it did since.

---

### `GET /api/monitor/provenance`

Where one library file came from — see [Where a song came from](features/playlist-monitor.md#where-a-song-came-from).

| Query  | Description                           |
| ------ | ------------------------------------- |
| `file` | The library path, as in `GET /tracks` |

**Response:**

```json
{
  "file": "Weekly Mix/Artist - Song.mp3",
  "origin": {
    "watch_id": 1,
    "name": "Weekly Mix",
    "at": "2026-10-20T03:00:05+00:00",
    "provider": "youtube-music",
    "initial": false,
    "estimated": false,
    "watch": {
      "id": 1,
      "name": "Weekly Mix",
      "url": "https://open.spotify.com/playlist/…",
      "kind": "playlist",
      "source": "spotify",
      "enabled": true,
      "created_at": "…",
      "owner": "bob"
    }
  },
  "watches": [
    {
      "id": 1,
      "name": "Weekly Mix",
      "url": "…",
      "kind": "playlist",
      "source": "spotify",
      "enabled": true,
      "created_at": "…",
      "owner": "bob",
      "added_at": "2026-10-20T03:00:05+00:00",
      "outcome": "downloaded",
      "initial": false
    },
    {
      "id": 4,
      "name": "Daily Mix",
      "url": "…",
      "kind": "playlist",
      "source": "spotify",
      "enabled": true,
      "created_at": "…",
      "owner": "bob",
      "added_at": "2026-10-22T03:00:41+00:00",
      "outcome": "linked",
      "initial": false
    }
  ],
  "others": 0
}
```

- `origin` is the first watch that downloaded the file (`null` when none did). `estimated` is `true` when only a track recorded before outcomes were kept says so. `watch` is `null` when that watch was stopped or now follows another link — `watch_id` and `name` are then what it was.
- `watches` are the watches holding the file now, oldest first: `outcome` is `downloaded`, `linked` or `unknown`, `added_at` when it got the song. `owner` is the owner's username for an admin, `""` otherwise.
- A user only sees their own watches: `others` counts the rest, and an origin that is another account's watch is only `{ "hidden": true, "at", "initial", "estimated" }`.

`400` without a `file`.

---

### `GET /api/monitor/playlists/{playlist_id}/tracks`

The songs a watch holds, newest first, as [`GET /tracks`](#get-tracks) rows — including songs that have since left the playlist — each with how it got there, plus the tracks it keeps failing on.

**Response:**

```json
{
  "watch": { "id": 1, "name": "Weekly Mix", "kind": "playlist", "…": "…" },
  "tracks": [
    {
      "file": "Weekly Mix/Artist - Song.mp3",
      "title": "Song",
      "…": "…",
      "watch": {
        "track_id": "4uLU6hMCjMI75M1A2tKUQC",
        "added_at": "2026-10-20T03:00:05+00:00",
        "outcome": "downloaded",
        "initial": false,
        "provider": "youtube-music",
        "shared_with": 1
      }
    }
  ],
  "missing": 2,
  "failures": [
    {
      "track_id": "…",
      "name": "Song",
      "artists": "Artist",
      "error": "Could not find a YouTube match",
      "attempts": 3,
      "first_failed_at": "…",
      "last_failed_at": "…"
    }
  ]
}
```

`watch` is the watch object of [`GET /api/monitor/playlists`](#get-apimonitorplaylists). `shared_with` is how many other watches hold the same file, `missing` how many recorded songs are no longer on disk. Songs an admin hid from users are left out for a user. `404` for a watch that doesn't exist or belongs to another account (unless you're an admin).

---

### `GET /api/monitor/playlists/{playlist_id}/releases`

An artist watch's whole catalogue as of its last check: every release YouTube Music, Deezer and MusicBrainz list, one row per release (the same name and type from two catalogues is merged), with what the library has of it. See [An artist's releases](features/playlist-monitor.md#an-artists-releases). `400` for a playlist or podcast watch.

**Response:**

```json
{
  "watch": {
    "id": 1,
    "name": "Drake",
    "kind": "artist",
    "musicbrainz_kinds": null,
    "…": "…"
  },
  "kinds": ["mixtape", "soundtrack"],
  "kinds_default": true,
  "available_kinds": [
    "mixtape",
    "soundtrack",
    "live",
    "compilation",
    "remix",
    "dj-mix",
    "demo"
  ],
  "musicbrainz": true,
  "releases": [
    {
      "id": "deezer:13082992",
      "album_ids": ["deezer:13082992"],
      "name": "Views",
      "release_type": "album",
      "kinds": [],
      "section": "album",
      "year": "2016",
      "sources": ["deezer"],
      "cover_url": "https://…",
      "url": "https://www.deezer.com/album/13082992",
      "state": "complete",
      "have": 20,
      "total": 20,
      "choice": "",
      "wanted": true
    }
  ],
  "counts": {
    "complete": 1,
    "partly": 0,
    "missing": 0,
    "skipped": 0,
    "not_watched": 0,
    "off": 0,
    "not_own": 0
  },
  "inventory": {
    "running": false,
    "done": 73,
    "total": 73,
    "checked": 72,
    "failed": 1,
    "started_at": "…",
    "finished_at": "…"
  },
  "missing": { "tracks": 0, "releases": 0, "unread": 0 },
  "checking": false
}
```

`state` is `complete` (every track in the library), `partly`, `missing` (wanted, not there yet), `skipped` (out before a "new releases only" watch started), `not_watched` (a type or kind the watch doesn't download), `off` (switched off) or `not_own` (a guest spot or a bootleg, never downloaded). `have` counts the tracks of the release's tracklist the library holds (the same artist and title, the same length, whoever downloaded them, or the file the watch downloaded for that track while the library lists it), `total` its tracks; both are what the watch recorded until a tracklist was read, by a check that downloads the release or by [`POST .../releases/inventory`](#post-apimonitorplaylistsplaylist_idreleasesinventory). `wanted` is whether the watch downloads the release (its switch); an album owned before the watch started can be `complete` and not `wanted`. `inventory` is the last "Check what I have" (`null` before one ran). `section` is `album`, `mixtape`, `ep`, `single` or `other`. `choice` is the user's switch: `on`, `off` or `""` (the watch's rules).

---

### `GET /api/monitor/playlists/{playlist_id}/releases/tracks`

One release's tracks and which the library has: `?album_id=…` repeated with the release's `album_ids`; the first with a kept tracklist is used.

**Response:** `{ "album_id": "deezer:13082992", "tracks": [{ "position": 1, "name": "Keep the Family Close", "artists": ["Drake"], "duration": 328, "file": "Drake/Drake - Keep the Family Close.mp3" }] }` — `file` is `null` for a track the library doesn't have; `tracks` is empty until the tracklist was read.

---

### `POST /api/monitor/playlists/{playlist_id}/releases/inventory`

"Check what I have": reads, in the background, the tracklist of every release of the watch's catalogue that has none kept (a release two catalogues list once, from Deezer, then YouTube Music, then MusicBrainz), so `GET .../releases` counts what the library has of each. Downloads nothing. A release that turns out to be a guest spot or bootleg is marked `not_own`; one a catalogue fails on is left for the next check.

**Response:** `{ "inventory": { "running": true, "done": 0, "total": 0, … } }`. While one runs, calling again returns it; follow it in `GET .../releases`.

---

### `POST /api/monitor/playlists/{playlist_id}/releases/download-missing`

"Download missing": starts a check of the watch, in the background, that goes through every release it downloads (`wanted`) again, known or not, and downloads the songs missing from them, linking those the library has under another name. Releases the watch doesn't download are left alone. Progress shows in the queue, as for any check.

**Response:** `{ "started": true, "missing": { "tracks": 17, "releases": 2, "unread": 1 } }` — what it is expected to fetch (`unread`: releases whose tracklist isn't read yet). `GET .../releases` carries the same `missing` and `checking` (a check of the watch is running). `409` while the watch is being checked.

---

### `PATCH /api/monitor/playlists/{playlist_id}/releases`

Switch releases of an artist watch: `{ "album_ids": ["deezer:13082992"], "choice": "on" }`, with `album_ids` from a release's `album_ids`. `on` downloads them even when their type isn't watched or they came out before a "new releases only" watch started, and starts a check if the watch is enabled. `off` never downloads them (songs already there stay). `""` follows the watch again. **Response:** as `GET`. `400` for a bad body, `404` when the watch lists none of `album_ids`.

---

### `GET /api/monitor/wanted`

What the artist watches still miss, for the Monitor page's Wanted tab: every release an enabled artist watch downloads (`wanted`) that the library only partly has or lacks, grouped by artist and sorted by name. A user gets their own watches, an admin everyone's. Paused watches are left out, and so is an artist with nothing wanted and nothing unread. A release whose track list was never read counts as not checked: its size is unknown even when the catalogue lists a track count, so it adds nothing to the missing songs. See [Wanted](features/playlist-monitor.md#wanted).

**Response:**

```json
{
  "artists": [
    {
      "watch": { "id": 1, "name": "Drake", "kind": "artist", "…": "…" },
      "releases": [
        {
          "id": "deezer:13082992",
          "name": "Views",
          "state": "partly",
          "have": 17,
          "total": 20,
          "wanted": true,
          "checked": true,
          "…": "…"
        }
      ],
      "missing": { "tracks": 3, "releases": 1, "unread": 0 },
      "unchecked": 0,
      "checking": false
    }
  ],
  "totals": {
    "tracks": 3,
    "releases": 1,
    "artists": 1,
    "unchecked": 0,
    "unchecked_releases": 0
  },
  "job": null
}
```

`releases` are the rows of [`GET .../releases`](#get-apimonitorplaylistsplaylist_idreleases) whose `state` is `partly` or `missing`, each with `checked`: whether one of its `album_ids` has a kept track list. `unchecked` counts the artist's releases that are not checked. `missing` counts the tracks and releases of the checked ones only; `unread` is as [`GET .../releases`](#get-apimonitorplaylistsplaylist_idreleases) reports it. `totals.tracks` and `totals.releases` add up the checked releases, `totals.unchecked` is the number of artists with `unchecked` above zero and `totals.unchecked_releases` the number of releases not checked. `job` is the running or last Check all / Download all started by this account (an admin sees any), `null` otherwise.

---

### `GET /api/monitor/wanted/job`

Just the job, light enough to poll while it runs (the Wanted tab does, every 2 seconds, and reads the whole list again only when an artist is done and when the job ends). Visible to whoever started the job and to admins.

**Response:** `{ "job": { "id": "…", "kind": "check", "running": true, "stopping": false, "done": 3, "total": 12, "current": "Drake", "…": "…" } }`, `{ "job": null }` when there is none or it is someone else's.

---

### `POST /api/monitor/wanted/check-all`

Starts "Check all artists" in the background: the tracklists of every listed artist with `unchecked` above zero are read, one artist at a time, as [`POST .../releases/inventory`](#post-apimonitorplaylistsplaylist_idreleasesinventory) does for one.

**Response:** the job: `{ "id": "…", "kind": "check", "running": true, "stopping": false, "done": 0, "total": 12, "current": "", "failed": 0, "skipped": 0, "stopped": false, "started_at": "…", "finished_at": "" }`. `current` is the artist being worked on; `stopping` is `true` once a stop was asked for and the job is still winding down; `skipped` counts artists that were paused meanwhile or already being checked; `failed` those that raised an error. `409` with `{ "code": "wanted_busy" }` while a job of either kind is running, whoever started it. Refused in library-only mode.

---

### `POST /api/monitor/wanted/download-all`

Starts "Download all missing" in the background: each listed artist with songs missing (or releases not checked) goes through [`POST .../releases/download-missing`](#post-apimonitorplaylistsplaylist_idreleasesdownload-missing)'s check, one artist at a time. Downloads show in the queue.

**Response:** the job, as above with `"kind": "download"`. `409` with `{ "code": "wanted_busy" }` while a job is running, `500` when the downloader isn't ready. Refused in library-only mode.

---

### `POST /api/monitor/wanted/stop`

Stops the job: a download-all finishes the artist in progress, then stops; a check-all ends at the next release it would read, and what was read is kept. **Response:** the job (`null` when there was never one), with `stopping` `true` while it winds down; `stopped` turns `true` once it ended early. `404` with `{ "code": "no_job" }` when the job is someone else's and you aren't an admin.

---

### `GET /api/monitor/artist-suggestions`

Artists to follow, for the Monitor page's Artists tab: two lists, ranked from what the server already keeps — nothing is searched for. See [Suggested artists](features/playlist-monitor.md#suggested-artists).

**Query parameters:**

| Parameter          | Type    | Default | Description                       |
| ------------------ | ------- | ------- | --------------------------------- |
| `listening_offset` | integer | `0`     | Where the `listening` page starts |
| `library_offset`   | integer | `0`     | Where the `library` page starts   |
| `limit`            | integer | `20`    | Artists per page, 1–100           |

**Response:**

```json
{
  "listening": {
    "items": [
      {
        "name": "Artist",
        "track_count": 12,
        "album_count": 2,
        "plays": 40,
        "score": 31.7,
        "last_played": "2026-10-20T21:14:03+00:00"
      }
    ],
    "total": 48,
    "next_offset": 20
  },
  "library": {
    "items": [{ "name": "Other Artist", "track_count": 85, "album_count": 7 }],
    "total": 230,
    "next_offset": 20
  },
  "half_life_days": 45
}
```

- **`listening`** — the artists of your own listens (the ones [`POST /api/discover/listens`](#post-apidiscoverlistens) counts), by `score`: every listen, halved every `half_life_days` since the artist was last played. `plays` counts every listen. `track_count` / `album_count` are `0` for an artist not in the library.
- **`library`** — the library's artists (as the Library groups them, by album artist), by tracks, then albums, then name.

Each list is paged on its own; `next_offset` is `null` on the last page. Listens and watches are always the caller's own, an admin's too. Artists you already watch (paused watches too) and compilation placeholders such as `Various Artists` are left out; an artist an admin hid from users is left out of a user's lists. Browser sign-in only (`user` scope); `401` without a user.

---

### `GET /api/monitor/artist-suggestions/resolve`

The YouTube Music artist to follow for a suggested name — the identity an artist watch follows. It searches YouTube Music, and adds nothing: following is then a [`POST /api/monitor/playlists`](#post-apimonitorplaylists) with the chosen `url`.

**Query parameters:** `name` (required, 1–200 characters).

**Response:**

```json
{
  "candidates": [
    {
      "name": "Artist",
      "artist_id": "UC…",
      "url": "https://music.youtube.com/channel/UC…",
      "image_url": "https://lh3.googleusercontent.com/…"
    }
  ],
  "url": "https://music.youtube.com/channel/UC…"
}
```

`url` is set only when exactly one result is named `name` (ignoring case and the characters a file name can't hold); otherwise it is `null` and the caller picks from `candidates` — the ones named `name` first, then the other results, 10 at most. `candidates` is empty when nothing was found. `image_url` is only ever a YouTube Music image over HTTPS, else `""`. `400` for a blank name.

---

## Podcasts

Subscriptions belong to whoever subscribes (an admin sees every show); episodes, resume positions and dismissals follow the subscription. Subscribing to a show, its episodes, and per-episode playback position — see [Podcasts](features/podcasts.md). Scheduling (the interval, enabled flag and last-checked time) lives on the same watch object [`GET /api/monitor/playlists`](#get-apimonitorplaylists) returns for playlists and artists (`kind: "podcast"`); everything below is what that generic shape has no room for.

### `POST /api/podcasts/resolve`

Preview a podcast from a pasted link, before subscribing. Accepts a direct RSS feed URL or a Spotify show/episode link.

**Request body:** `{ "url": "https://feeds.example.com/show.xml" }`

**Response:**

```json
{
  "show": {
    "name": "Radiolab",
    "author": "WNYC Studios",
    "description": "…",
    "artwork_url": "https://…",
    "feed_url": "https://feeds.simplecast.com/EmVW7VGp",
    "source_url": "https://feeds.simplecast.com/EmVW7VGp"
  },
  "episodes": [
    {
      "guid": "…",
      "title": "The Sweetest Thing",
      "description": "…",
      "published_at": "2026-09-18T14:00:00+00:00",
      "duration_seconds": 1862,
      "season_number": null,
      "episode_number": 712,
      "enclosure_url": "https://…",
      "enclosure_type": "audio/mpeg"
    }
  ],
  "matched_episode_guid": null,
  "already_subscribed": false
}
```

`matched_episode_guid` is set only when a Spotify **episode** link's title could be matched into the feed. `400` for a link that isn't a podcast feed and isn't a Spotify show/episode link; `404` when Spotify resolves a show name but it has no public RSS feed (a Spotify-exclusive show) — the response `detail` names the show.

---

### `GET /api/podcasts/search`

Free-text podcast search, via the iTunes podcast directory.

| Parameter | Type   | Required | Description |
| --------- | ------ | -------- | ----------- |
| `q`       | string | yes      | Show name   |

**Response:** `{ "results": [ { "name": "…", "author": "…", "feed_url": "…", "artwork_url": "…" } ] }`. A result with an empty `feed_url` has no public feed and can't be subscribed to.

---

### `POST /api/podcasts/subscribe`

Subscribe to a show resolved with `POST /api/podcasts/resolve`. Triggers an immediate initial sync in the background — see [How many episodes are downloaded](features/podcasts.md#how-many-episodes-are-downloaded).

**Request body:**

```json
{
  "feed_url": "https://feeds.simplecast.com/EmVW7VGp",
  "name": "Radiolab",
  "author": "WNYC Studios",
  "description": "…",
  "artwork_url": "https://…",
  "source_url": "https://feeds.simplecast.com/EmVW7VGp",
  "retention": 0,
  "interval_minutes": 720
}
```

Only `feed_url` and `name` are required. `retention` is `0` for "every new episode" or a positive integer for "keep the latest N"; default `0`. `409` if already subscribed to this feed.

**Response:** The show object (see `GET /api/podcasts/shows/{id}`).

---

### `GET /api/podcasts/shows`

List subscribed shows.

**Response:** Array of show objects:

```json
{
  "id": 1,
  "feed_url": "https://feeds.simplecast.com/EmVW7VGp",
  "name": "Radiolab",
  "author": "WNYC Studios",
  "description": "…",
  "artwork_url": "https://…",
  "source_url": "https://feeds.simplecast.com/EmVW7VGp",
  "folder_name": "Radiolab",
  "retention": 3,
  "created_at": "…",
  "watch_id": 1,
  "interval_minutes": 720,
  "enabled": true,
  "last_checked": "…",
  "episode_count": 671,
  "downloaded_count": 3
}
```

`folder_name` is the sanitized, on-disk folder name under `Podcasts/`, fixed at subscribe time. `watch_id`/`interval_minutes`/`enabled`/`last_checked` are `null` if the scheduling watch is somehow missing.

---

### `GET /api/podcasts/shows/{show_id}`

One show. `404` if not subscribed.

---

### `GET /api/podcasts/shows/{show_id}/episodes`

A show's episodes, newest first.

| Parameter           | Type    | Required | Description                                                              |
| ------------------- | ------- | -------- | ------------------------------------------------------------------------ |
| `include_dismissed` | boolean | no       | Include episodes whose download was removed on purpose (default `false`) |

**Response:** `{ "show": { /* show object */ }, "episodes": [ /* episode objects */ ] }`

```json
{
  "id": 1,
  "show_id": 1,
  "guid": "…",
  "title": "The Sweetest Thing",
  "description": "…",
  "published_at": "2026-09-18T14:00:00+00:00",
  "duration_seconds": 1862,
  "season_number": null,
  "episode_number": 712,
  "enclosure_url": "https://…",
  "enclosure_type": "audio/mpeg",
  "filename": "Podcasts/Radiolab/2026-09-18 - The Sweetest Thing.mp3",
  "downloaded_at": "…",
  "dismissed": false,
  "position_seconds": 13.9,
  "played": false
}
```

`filename` is the library path — `null` until downloaded. `position_seconds`/`played` come from `PUT .../playback`.

---

### `PATCH /api/podcasts/shows/{show_id}`

Update a show's retention, and/or its watch's interval or enabled state.

**Request body:** Any of `{ "retention": 5, "interval_minutes": 360, "enabled": false }`.

**Response:** The show object.

---

### `DELETE /api/podcasts/shows/{show_id}`

Unsubscribe.

| Parameter    | Type    | Required | Description                                                                                    |
| ------------ | ------- | -------- | ---------------------------------------------------------------------------------------------- |
| `keep_files` | boolean | no       | Keep downloaded episode files on disk (default `false`, which deletes the show's whole folder) |

**Response:** `{ "ok": true, "show": { /* the deleted show */ }, "files_deleted": true }`

---

### `POST /api/podcasts/episodes/{episode_id}/download`

Download one episode on demand, regardless of the show's retention policy.

**Response:** The episode object, with `filename` and `downloaded_at` set. `502` if the download fails.

---

### `DELETE /api/podcasts/episodes/{episode_id}`

Remove a downloaded episode's file. Sets `dismissed: true` — see [Removing episodes](features/podcasts.md#removing-episodes) for why it is never re-downloaded automatically after this.

**Response:** `{ "ok": true }`

---

### `PUT /api/podcasts/episodes/{episode_id}/playback`

Save an episode's resume position and/or played state. Called periodically while an episode plays.

**Request body:** `{ "position_seconds": 42.5, "played": false }` — either field alone is fine.

**Response:** The episode object.

---

## Server and sign-in

Who this server is, signing in, and pairing apps — see [Users & Sign-in](features/users.md) and [Mobile Apps](features/mobile-apps.md). Accounts, preferences and the activity log are in [Accounts and activity](#accounts-and-activity). The routes an app uses are in [Mobile API (v1)](#mobile-api-v1), and the whole flow is in the [mobile client contract](mobile-client-contract.md).

**Who may call what.** Every request needs a signed-in user, except the public routes below — unless `DOWNTIFY_DISABLE_AUTH` is `true`: then a request without credentials is the first admin's, `POST /api/auth/login`, `/api/users…` and changing your username or password answer `409`, and device tokens and the same-site check work as usual. A request that sends a revoked device token gets `401` even on a public route, so an app learns it was unpaired.

| Scope  | Credentials                                                                                                        | Covers                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| ------ | ------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Public | none                                                                                                               | The web app's own files, `GET /api/health`, `GET /api/version`, `GET /api/server/info`, `GET /api/auth/status`, `GET /api/auth/oidc` and `/api/auth/oidc/callback` (when configured), `POST /api/auth/login`, `POST /api/auth/logout`, `POST /api/auth/pair`, `POST /api/auth/token`                                                                                                                                                                                                    |
| Client | a device token (`Authorization: Bearer dtfy_…`), a signed URL (reads only), a WebSocket ticket, or any web session | Library and media reads (`/tracks`, `/list`, `/playlists`, `/lyrics`, `/cover`, `/playlist-cover`, `/downloads/…`, `/media/…`), `/api/v1/…`, search and link resolving, previews, `POST /api/download/url\|batch\|album`, likes, Discover and listens, podcast reads, episode downloads and playback, the queue and monitor lists (read), `GET /api/me`, `POST /api/activity/playback`, `GET /api/playback/sessions`, `POST /api/playback/transfer`, `POST /api/playback/command`, `GET | POST | DELETE /api/playback/sync`, `POST /api/playback/sync/leave\|lead\|output`, `POST /api/auth/ws-ticket`, `WS /api/ws` |
| User   | a web session of any user (the `downtify_session` cookie)                                                          | Client, plus your own account (`/api/me…`), your paired devices and pairing (`/api/auth/devices…`, `/api/auth/pairing…`)                                                                                                                                                                                                                                                                                                                                                                |
| Admin  | a web session of an **admin**                                                                                      | Everything else: settings, cookies, deleting files and playlists, library upgrade/reconcile/archive, hiding songs from users, queue changes, monitor and podcast subscription changes, artist photo/bio edits, CSV import, renaming the server, users, the activity log, signing everyone out                                                                                                                                                                                           |

Without credentials: `401` (`WWW-Authenticate: Bearer`). A normal user's browser calling an admin route: `403` `{"detail": "This needs an admin"}`; a device calling a route that needs a browser: `403` `{"detail": "This needs a signed-in browser"}`. A cookie-authenticated change (`POST`/`PUT`/`PATCH`/`DELETE`, or the WebSocket) whose `Origin`/`Referer` is another site: `403`. CORS allows any origin **without** credentials, so a web session only works from Downtify's own page.

### `GET /api/server/info`

Public. What an app checks before it has credentials.

```json
{
  "server_id": "cf12b3c4f530731551690cc62b1365a1",
  "name": "nas",
  "product": "Downtify",
  "version": "3.2.0",
  "api_version": 1,
  "require_sign_in": true,
  "capabilities": {
    "transcoding": {
      "available": true,
      "formats": ["aac", "mp3", "opus"],
      "bitrates": [96, 128, 160, 192, 256, 320]
    },
    "signed_urls": true,
    "pairing": true,
    "password_sign_in": true,
    "podcasts": true,
    "discover": true,
    "lyrics": true,
    "library_sync": true,
    "playlist_editing": true,
    "playlist_delete": true
  }
}
```

`server_id` is made once and kept in `/data/server.json`. `api_version` is the version of [`/api/v1`](#mobile-api-v1): it changes only for a change that would break an existing app. `require_sign_in` is `true` unless accounts are turned off (`DOWNTIFY_DISABLE_AUTH`). `password_sign_in` says an app may sign in with a username and password ([`POST /api/auth/token`](#post-apiauthtoken)); it is `false` when accounts or local password login are off, and missing on servers older than this endpoint — pair with a code then. `transcoding.available` is `false` (and the lists empty) without ffmpeg.

---

### `PATCH /api/server`

Admin. Rename the server — the name apps and [LAN discovery](features/mobile-apps.md#finding-the-server-on-your-network) show.

**Request body:** `{ "name": "Living room" }` — trimmed, one line, 64 characters at most. `400` when empty.

**Response:** the new `GET /api/server/info`.

---

### `GET /api/server/port`

Admin. The port the server listens on and the one it starts on next:

```json
{
  "port": 8000,
  "saved": 9000,
  "next": 9000,
  "locked_by": "",
  "in_docker": true,
  "can_restart": true,
  "min": 1024,
  "max": 65535
}
```

`saved` is the port chosen in Settings → Server (`null` when none). `locked_by` is `DOWNTIFY_PORT`, `PORT` or `--port` when one of those sets the port instead of Settings, `""` otherwise.

---

### `PUT /api/server/port`

Admin. Choose the port: `{ "port": 9000, "restart": false }` — saved in `/data/server.json` for the next start; `restart: true` also restarts the server on it right away (after answering). `400` for a port outside 1024–65535, `409` when the environment or the command line sets the port, or the port is already in use. **Response:** the `GET` shape plus `restarting`.

---

### `GET /api/auth/status`

Public. How this request is signed in.

```json
{
  "require_sign_in": true,
  "auth_disabled": false,
  "local_login_enabled": true,
  "oidc_enabled": false,
  "min_password_length": 8,
  "signed_in": true,
  "via": "device",
  "user": {
    "id": 2,
    "username": "maria",
    "role": "user",
    "default_password": false,
    "created_at": "…",
    "last_login_at": "…",
    "last_login_ip": "192.168.1.31"
  },
  "device": { "id": "8uz4d35zjpn2", "name": "Pixel 8" },
  "notice": null
}
```

`via` is `session` (a browser), `device` (an app's token) or `null`; `user` is who that is (`null` when signed out); `device` is `null` unless `via` is `device`. The web app shows its sign-in page when `signed_in` is `false`.

`auth_disabled` is `true` when accounts are turned off (`DOWNTIFY_DISABLE_AUTH`): then `signed_in` is `true`, `via` is `open` and `user` is the first admin.

`local_login_enabled` reflects `DOWNTIFY_DISABLE_LOCAL_LOGIN`; `oidc_enabled` is `true` when an OIDC provider is configured. Both are `false` while `DOWNTIFY_DISABLE_AUTH` is on.

`notice` is only set while signed out, on a server upgraded from a version without accounts, until an admin signs in: `{ "username": "admin", "password": "downtify" }` — `password` is `null` when the sign-in password of the older version was kept.

---

### `GET /api/auth/oidc` and `GET /api/auth/oidc/callback`

Public, only when OIDC is configured. The first endpoint starts the Authorization Code flow with PKCE and redirects to the provider. The provider returns to `/api/auth/oidc/callback`; Downtify checks state, nonce, issuer, audience, expiry and the ID-token signature before provisioning or finding the `(issuer, sub)` account and issuing a normal `downtify_session` cookie. Provider rejection returns to the sign-in page with a generic error. See [OpenID Connect setup](features/users.md#openid-connect).

---

### `POST /api/auth/login`

Public, rate-limited per address (10 failures per 5 minutes, then `429` with `Retry-After`). Signs a browser in; answers `409` when `DOWNTIFY_DISABLE_LOCAL_LOGIN` is enabled.

**Request body:** `{ "username": "admin", "password": "…" }` — the username in any case.

**Response:** `{ "signed_in": true, "user": { … } }` (the `user` shape above) and a `downtify_session` cookie (`HttpOnly`, `SameSite=Lax`, `Secure` over HTTPS, 30 days since last use). `401` `{"detail": "Wrong username or password"}` otherwise — the same for an unknown user.

---

### `POST /api/auth/logout`

Public. Ends this browser's session, if it has one. **Response:** `{ "signed_in": false }`.

---

### `GET /api/auth/devices`

User. Your paired apps, newest first — everyone's for an admin.

```json
[
  {
    "id": "8uz4d35zjpn2",
    "name": "Pixel 8",
    "platform": "android",
    "created_at": "2026-09-27T03:15:17+00:00",
    "last_seen_at": "2026-09-27T09:02:41+00:00",
    "last_ip": "192.168.1.31",
    "user_id": 2,
    "username": "maria"
  }
]
```

`last_seen_at`/`last_ip` are updated at most once a minute.

---

### `PATCH /api/auth/devices/{id}`

User. Rename one of your devices (an admin: anyone's): `{ "name": "…" }`. **Response:** the device. `404` when unknown, unpaired or someone else's.

---

### `DELETE /api/auth/devices/{id}`

User. Unpair one of your devices (an admin: anyone's): its token and signed URLs stop working and its WebSocket is closed (code `4401`). **Response:** `{ "id": "8uz4d35zjpn2", "revoked": true }`. `404` when unknown or someone else's.

---

### `POST /api/auth/revoke-all`

Admin. Unpairs every device of every user, ends every web session (this one too) and voids every signed URL (a new signing key). **Response:** `{ "revoked": true }`. To sign out only yourself everywhere, see [`POST /api/me/sign-out-everywhere`](#post-apimesign-out-everywhere).

---

### `POST /api/auth/pairing`

User. Start pairing an app to **your** account. **Response:** `{ "pairing_id": "rfLmICXqGfRBXyXl", "code": "34A3-MAMC", "expires_in": 300 }`.

The web page shows `code` and a QR code for `downtify://pair?url=<this page's origin>&sid=<server_id>&code=<code>`, then follows the pairing with the next endpoint or the `device_paired` [WebSocket](#websocket) message (sent only to that user's pages).

---

### `GET /api/auth/pairing/{pairing_id}`

User (the one who started it, or an admin). `{ "status": "pending", "expires_in": 241 }`, `{ "status": "paired", "device": { … } }` or `{ "status": "expired" }`.

Pending pairings expire at the five-minute deadline. A completed pairing's result stays available until one minute after that original deadline; its later `expired` status does not revoke the device token.

---

### `DELETE /api/auth/pairing/{pairing_id}`

User (the one who started it, or an admin). Cancel a pending pairing. **Response:** `{ "cancelled": true }`.

---

### `POST /api/auth/pair`

Public, rate-limited per address (10 failures per 5 minutes). An app trades a pairing code for its device token.

**Request body:** `{ "code": "34A3-MAMC", "device_name": "Pixel 8", "platform": "android" }` — the code in any case, with or without the dash.

**Response:**

```json
{
  "token": "dtfy_8uz4d35zjpn2_Zk3…",
  "device": { "id": "8uz4d35zjpn2", "name": "Pixel 8" },
  "server": { "server_id": "cf12b3c4…", "name": "nas" },
  "user": { "username": "maria", "role": "user" }
}
```

The device belongs to the user who showed the code. A code works once and only before its five-minute deadline; at or after the deadline, `401`. The expiry check uses the time the server claims the code, including any wait for the pairing lock. The token is shown only here — the server keeps a hash.

---

### `POST /api/auth/token`

Public, rate-limited per address together with [`POST /api/auth/login`](#post-apiauthlogin) (10 failures per 5 minutes across both, then `429` with `Retry-After`). An app signs in with a username and password and gets its device token, without the web page.

**Request body:** `{ "username": "maria", "password": "…", "device_name": "Pixel 8", "platform": "android" }` — the username in any case.

**Response:** the same as [`POST /api/auth/pair`](#post-apiauthpair): `{ "token", "device", "server", "user" }`. The device belongs to that user and is listed with their paired apps; no session cookie is set. `401` `{"detail": "Wrong username or password"}` otherwise — the same for an unknown user. `409` while accounts are turned off (`DOWNTIFY_DISABLE_AUTH`): pair with a code instead. The activity log records a `login` (or `login_failed`) and a `device_paired`, both from the app's name.

---

### `POST /api/auth/ws-ticket`

Client. A single-use ticket, valid for 60 seconds, for opening the [WebSocket](#websocket) as `/api/ws?client_id=…&ticket=…` without an `Authorization` header. **Response:** `{ "ticket": "…" }`.

At or after the 60-second deadline the ticket is expired; an unauthenticated handshake with it closes with code `4401`. Request a new ticket before retrying. Pairing codes and WebSocket tickets receive their full lifetime when stored, without counting time spent waiting for their store's lock.

---

## Accounts and activity

Your own account, every account (admins), and what everyone does — see [Users & Sign-in](features/users.md).

### `GET /api/me`

Client. Who is signed in, and their preferences: `{ "user": { … }, "preferences": { "theme": "dark", "locale": "pt-BR", "show_lyrics": true, "play_videos": true, "search_albums": false, "show_public_playlists": true }, "playlist_sharing": true }` — a preference not set yet is missing. `playlist_sharing` is whether the admin lets users [share playlists](features/users.md#sharing-playlists).

---

### `PATCH /api/me`

User. Change your username: `{ "username": "…" }` — 3 to 32 letters, digits, `.`, `-` or `_`, unique regardless of case (`400` otherwise). **Response:** `{ "user": { … } }`.

---

### `PUT /api/me/password`

User. Change your password: `{ "current_password": "…", "new_password": "…" }`. `403` when the current one is wrong (rate-limited like sign-in), `400` for a new one under 8 characters. Your other browsers and apps stay signed in. **Response:** `{ "user": { … } }`.

---

### `GET /api/me/preferences` · `PUT /api/me/preferences`

User. Your preferences (Settings → General): `theme` (`dark`/`grey`/`light`/`system`), `locale`, `show_lyrics`, `play_videos` (show a song's [music video](features/music-videos.md) in Now playing), `search_albums`, `show_public_playlists` (other people's public playlists in your lists; on unless set to `false`, and the playlists you follow show either way). `PUT` merges what it's sent into them and answers the result; other keys are ignored. `search_albums: false` makes `GET /api/albums/search` answer `[]` for you, whatever the server's setting.

---

### `POST /api/me/sign-out-everywhere`

User. Unpairs every app of yours and ends every web session of yours, this one included. **Response:** `{ "revoked": true }`.

---

### `GET /api/users`

Admin. Every account, by username: the `user` shape plus `devices` (how many apps it has paired) and, once the account has one, `folder` — the folder its downloads go into inside the music folder when **Separate folder for each user** is on (see [A Folder for Each User](features/user-folders.md)).

---

### `POST /api/users`

Admin. Add an account: `{ "username": "maria", "password": "…", "role": "user" }` (`role` is `admin` or `user`, default `user`). `400` for a taken or invalid username or a short password. **Response:** the user.

---

### `PATCH /api/users/{id}`

Admin. Change an account — any of `{ "username", "role", "password" }`. A new password ends that user's web sessions (but the admin's own, when it's their account); their apps stay paired. `400` when it would leave the server without an admin. **Response:** the user.

---

### `DELETE /api/users/{id}`

Admin. Delete an account: its apps are unpaired and its sessions ended. `400` for your own account or the last admin, `404` when unknown. **Response:** `{ "id": 2, "deleted": true }`.

---

### `GET /api/me/storage`

Client. Your [storage quota](features/storage-quotas.md): `{ "used", "limit", "remaining", "unlimited", "exceeded", "source", "own" }` — sizes in bytes; `limit` and `remaining` are `null` when unlimited; `source` is `admin` (admins are never limited), `user` (a quota of your own) or `default`; `own` is your own setting (`null` = the default, `-1` = unlimited).

---

### `GET /api/users/storage`

Admin. Every account's storage: `{ "default", "users": [{ "id", "username", "role", "used", "limit", "remaining", "unlimited", "exceeded", "source", "own" }] }` — `default` is the default quota in bytes, `null` when there is none.

---

### `PUT /api/users/storage/default`

Admin. `{ "quota_bytes": 2147483648 }` sets the default quota; `null` (or `-1`) removes it. `400` for `0`, a negative number other than `-1`, or anything that isn't a number. **Response:** as `GET /api/users/storage`.

---

### `PUT /api/users/{id}/storage`

Admin. `{ "quota_bytes": … }`: a quota of the account's own in bytes, `-1` for unlimited, `null` to follow the default. `404` for an unknown account. **Response:** that account's status, as `GET /api/me/storage`.

---

### `POST /api/users/{id}/storage/reset`

Admin. Forgets which files the account downloaded, so its usage starts from zero. No file is deleted; the account just stops counting as their downloader (it can no longer delete them as such, and with a library for each user they leave its library). **Response:** that account's status.

---

### `GET /api/users/stats`

Admin. Per-account usage for Settings → Users: tracks and bytes owned,
likes, playlists, downloads ordered and traffic both ways (fetched from
upstream vs. served to clients), plus the totals across everyone.

**Response:** `{ "users": [{ "id", "username", "role", "tracks", "bytes",
"likes", "playlists", "downloads", "traffic_in", "traffic_out" }],
"totals": { "users", "tracks", "bytes", "likes", "playlists", "downloads",
"traffic_in", "traffic_out" } }`

---

### `GET /api/activity`

Admin. The activity log, newest first.

| Parameter | Type    | Required | Description                          |
| --------- | ------- | -------- | ------------------------------------ |
| `limit`   | integer | no       | 1–200, default 100                   |
| `before`  | integer | no       | The `next` of the previous page      |
| `user_id` | integer | no       | Only this user                       |
| `kind`    | string  | no       | One kind, or several comma-separated |

```json
{
  "entries": [
    {
      "id": 57,
      "at": "2026-09-27T19:10:03+00:00",
      "user_id": 2,
      "username": "maria",
      "kind": "playback",
      "summary": "Portishead - Roads",
      "detail": {
        "track": {
          "title": "Roads",
          "artist": "Portishead",
          "file": "Portishead - Roads.flac",
          "duration": 305.0
        }
      },
      "client": "Pixel 8",
      "ip": "192.168.1.31"
    }
  ],
  "next": 0
}
```

`kind` is one of `login`, `login_failed`, `logout`, `playback` (a song started), `download`, `like`, `unlike`, `delete`, `lyrics_offset` (a song's lyrics timing moved, see [`POST /api/library/lyrics/offset`](#post-apilibrarylyricsoffset)), `device_paired`, `device_unpaired`, `user_created`, `user_updated`, `user_deleted`, `password_changed`, `settings_changed` (`summary` lists the setting names, never their values). `client` is the app's name or `Web (Firefox on Linux)`. Entries are kept for 90 days.

---

### `GET /api/activity/now`

Admin. What each browser tab and app is playing — the players that reported in the last 90 seconds, playing ones first:

```json
[
  {
    "user_id": 2,
    "username": "maria",
    "client": "Pixel 8",
    "ip": "192.168.1.31",
    "track": {
      "title": "Roads",
      "artist": "Portishead",
      "track_id": "t7b255c87668ba03b",
      "duration": 305.0
    },
    "paused": false,
    "position": 42.0,
    "started_at": "2026-09-27T19:10:03+00:00",
    "seconds_ago": 12
  }
]
```

---

### `POST /api/activity/playback`

Client. A player says what it plays: `{ "player": "<id stable for this player>", "state": "playing" | "paused" | "stopped", "track": { "title", "artist", "album", "file" or "track_id", "duration" }, "position": 42 }`. Send it when a song starts, on pause/resume and stop, and about every 30 seconds while playing. A new song adds a `playback` entry to the log; the rest only update `GET /api/activity/now`. `400` for an unknown `state`, or no `file`/`track_id` (except for `stopped`). **Response:** `{ "ok": true }`.

A web player may add `"device_name"` (optional text, one line, 40 characters at most): the name its user gave the device (_Name of this device_ in the Devices panel). It becomes the player's `client` in [`GET /api/playback/sessions`](#get-apiplaybacksessions) and the `from` / `to` of orders, in place of the host name the network gives the client's address or `Firefox on Linux`; a paired app keeps its own name. `POST /api/playback/command` and `POST /api/playback/transfer` take the same field.

A player may add `"volume"` (optional, a number from `0` to `1`, kept to two decimals): its own volume, the level the user set on that device. It shows as `volume` in [`GET /api/playback/sessions`](#get-apiplaybacksessions) and in the `playback_state` frames, so the account's other devices can show it and set it with [`POST /api/playback/command`](#post-apiplaybackcommand). A report without it keeps the last one sent; a value that isn't a number is ignored and one outside the range is clamped. Players that don't send it work as before.

A player may add its queue, for [Continue here](#get-apiplaybacksessions) on the account's other devices: `"queue": { "items": [track, …], "index": 3 }`, its songs (same shape as `track`; songs without `file` or `track_id` are dropped) and which one plays. The server keeps at most 500 songs, cut around the playing one. A report without `queue` keeps the last one sent, so send it when the queue or the song changes, not with every heartbeat; `"items": []` clears it. Players that don't send it work as before.

---

### `GET /api/playback/sessions`

Client. The signed-in user's own players (browser tabs, apps) that reported in the last 90 seconds, latest first — what the web player's **Continue here** offers. Never another account's players, admins included. `player` (query, optional) is the caller's own player id, as it sends it in reports: that entry comes back with `current: true`.

```json
[
  {
    "id": "8uz4d35zjpn2:3f6c…",
    "player": "3f6c…",
    "client": "Pixel 8",
    "track": {
      "title": "Roads",
      "artist": "Portishead",
      "track_id": "t7b255c87668ba03b",
      "file": "Portishead/Dummy/Roads.mp3",
      "duration": 305.0
    },
    "paused": false,
    "position": 54.2,
    "queue": {
      "items": [{ "title": "Mysterons", "file": "…", "track_id": "…" }],
      "index": 0
    },
    "started_at": "2026-09-27T19:10:03+00:00",
    "seconds_ago": 12,
    "current": false
  }
]
```

`position` is where the song should be now: the reported position plus the time since, while playing (never past `duration`). `queue` is `null` when the player sent none. `volume` (`0` to `1`) is the player's own volume as it last reported it; the field is missing for a player that never said (an older client). Songs carry both `file` and `track_id` when the library knows them, whichever the player reported, so the web player can load what an app plays and the other way round.

---

### `POST /api/playback/transfer`

Client. Body `{ "id": "<a session id>" }`: this device took over that player's song (after loading it from [`GET /api/playback/sessions`](#get-apiplaybacksessions)). The user's sockets get a [`playback_transferred`](#ws-apiws) frame; the player it names pauses. `404` for an id that isn't one of the user's current players. **Response:** `{ "ok": true }`.

---

### `POST /api/playback/command`

Client. Drives one of the user's own players from another device (remote control). Body `{ "id": "<a session id>", "action": "pause" }`, where `id` is an `id` of [`GET /api/playback/sessions`](#get-apiplaybacksessions) and `action` is one of:

| `action`           | Needs                                                                                       | Effect                                                                                                                                                                                                            |
| ------------------ | ------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `play`, `pause`    |                                                                                             | Resume or pause the song                                                                                                                                                                                          |
| `next`, `previous` |                                                                                             | Skip within the player's queue                                                                                                                                                                                    |
| `seek`             | `position` (seconds, a number `>= 0`)                                                       | Jump to that position                                                                                                                                                                                             |
| `load`             | `queue` (`{ "items": [track, …], "index": 0 }`), optional `position` (seconds, default `0`) | Replace the player's queue and play the song at `index` from `position`                                                                                                                                           |
| `volume`           | `level` (a number from `0` to `1`)                                                          | Set the player's own volume, the same way its volume slider does (and keep it like that setting), then report it back. Nothing else moves: a synchronized group neither passes it on nor takes it from the leader |

The queue is cleaned like the one in a playback report, and each song gets both `file` and `track_id` when the library knows them. The user's sockets get a [`playback_command`](#ws-apiws) frame; the player whose id it is carries it out. `400` for an unknown action, a `seek` without `position`, a negative or non-numeric `position`, a `load` without a usable `queue`, or a `volume` without a `level` between `0` and `1`; `404` for an id that isn't one of the user's current players. A `volume` order also takes the `id` of a connected device that plays nothing (a `presence` entry's `id`, a silent group member for example), which has no session. **Response:** `{ "ok": true }`.

### `GET /api/playback/sync`

Client. The account's [synchronized playback](#post-apiplaybacksync) group, or `null`. A group whose leader is gone is handed over (or ended) first. **Response:** `{ "id": "k3Xq9w", "leader": { "id": "…", "player": "…" }, "members": [{ "id": "…", "player": "…", "output": true }, …] }`: `members` includes the leader, first, then the other devices in the order they were asked for.

### `POST /api/playback/sync`

Client. Body `{ "leader": "<a session id>", "members": ["<a session id>", …] }` (ids of [`GET /api/playback/sessions`](#get-apiplaybacksessions)): the account's players play the same song at the same time, the **leader** giving the tempo and the others (the **followers**) catching up. One group per account; a new one replaces the old. `404` for an id that isn't one of the user's current players, `400` for fewer than two distinct devices (leader included). The account's sockets get a [`playback_sync`](#ws-apiws) frame. **Response:** the group, as above.

Players do the rest over the [WebSocket](#ws-apiws): the leader sends `sync_state`, everyone measures the server clock with `clock_ping`. The group lives in memory and ends when fewer than two devices are left.

### `POST /api/playback/sync/leave`

Client. Body `{ "id": "<a session id>" }`: that device leaves the group. When the leader leaves, the first member after it takes over (the music goes on) and the frame carries a `handover` with `reason: "leave"`; the group ends when fewer than two devices are left. The account's sockets get a `playback_sync` frame. **Response:** the group as it stands, or `null` when it ended.

### `POST /api/playback/sync/lead`

Client. Body `{ "id": "<a session id>", "take"?: true }`: a member asks to become the leader, for a leader that went silent without saying goodbye (a crash, a lost network). Granted (`200`, the group with that member leading and a `playback_sync` frame with `handover`) only when the leader relayed no `sync_state` for 4 seconds although its last one said it was playing, or when it is no longer one of the account's players. `409` while the leader is still there, `404` for an id that isn't in the account's group. With `"take": true` the lead is granted at once, whatever the leader does (the device the user touches leads, for example a follower that starts another song): no silence is needed, the frame carries a `handover` with `reason: "take"` (the queue as last read from the old leader, so the new one can carry on with it), and the old leader stays a member, right after the new one, and becomes a follower. Asking for the lead of a group you already lead changes nothing. With `"claim": true` (a device the user pressed play on, or started a song on, while the leader is a _forgotten_ device) the lead is granted (the frame carries a `handover` with `reason: "claim"`), and the sound goes to that member alone, only when the leader has been paused for over 10 minutes or is no longer one of the account's players; `409` otherwise (the order then goes to the leader as a `POST /api/playback/command`). **Response:** the group.

### `POST /api/playback/sync/output`

Client. Body `{ "ids": ["<a member id>", …] }` or `{ "ids": "all" }`: only those members of the account's group **sound**; the others keep following (they show the shared playback, can drive it and stay aligned) but don't play: they download nothing and only show the shared playback. Every member of a group carries `output` (`true` when it sounds). The leader always sounds: when it isn't listed, the first listed member takes over the lead and the frame carries a `handover` with `reason: "output"`: the queue is read again from the old leader just before, so the music goes on with the whole queue on the new leader. `404` for an id outside the group (or when there is no group), `400` for an empty list. The account's sockets get a `playback_sync` frame. **Response:** the group.

### `DELETE /api/playback/sync`

Client. Ends the group. The account's sockets get `{ "type": "playback_sync", "group": null }`. **Response:** `{ "ok": true }`.

When a leader leaves or drops off the list of players, the server hands the group over without waiting for a request: the first member after it becomes the leader, the old leader leaves `members`, and every socket gets the new group with a `handover`. A leader that reports `stopped` is given 5 seconds to report `playing` or `paused` again (a song change or the end of a song looks like that) before this happens. A follower's `stopped` never removes it from the group: it leaves with [`/leave`](#post-apiplaybacksyncleave), or once it has been gone from the list of players for 90 seconds. Below two members the group ends.

---

## Music trash

The [music trash](features/music-trash.md), when the server has it on (`DOWNTIFY_TRASH` or `DOWNTIFY_TRASH_CONFIG`): songs an admin removes are moved aside and kept for 30 days, restorable until then. The web app and the Android app use the same endpoints.

Everything except `GET /api/v1/library/trash/capabilities` needs a browser session or a paired device of an account that is still an administrator (or sign-in turned off); anything else gets `403` (`admin_required`). With the trash off they answer `503` (`trash_not_configured`). Errors carry a stable code in `detail.code` and never a path on the server.

The files are moved by the trash worker, inside the server or in a [separate process](features/music-trash.md#a-separate-worker): a confirmed request answers before anything has moved, and `state` says how far it got. Songs leave the library (`/tracks`, `/list`, [`GET /api/v1/library`](#get-apiv1library), streaming by path) as soon as they are confirmed, and the journal's changes reach connected clients as `library_changed` and `playlists_changed` frames.

While the trash is on, [`DELETE /delete`](#delete-delete) and [`DELETE /delete/batch`](#delete-deletebatch) answer `409` (`trash_confirmation_required`), and deleting a playlist ([`DELETE /api/library/playlist`](#delete-apilibraryplaylist), [`DELETE /api/playlists/batches/{spotify_playlist_id}`](#delete-apiplaylistsbatchesspotify_playlist_id)) removes the playlist but keeps its songs.

An operation (one song) looks like this:

```json
{
  "id": "6f0c2a…",
  "file": "Artist/Album/01 - Song.flac",
  "track_id": "q0Zr3k…",
  "metadata": {
    "title": "Song",
    "artist": "Artist",
    "album": "Album",
    "codec": "flac",
    "…": "…"
  },
  "state": "trashed",
  "size": 31457280,
  "expires_at": 1764288000.0,
  "error": ""
}
```

| Field        | Type           | Description                                                                                                                                                                       |
| ------------ | -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `id`         | string         | Operation ID, for restore, retry and allow-download                                                                                                                               |
| `file`       | string         | Library path it had (and gets back)                                                                                                                                               |
| `track_id`   | string         | Its [library id](#get-apiv1library), `""` when it had none; restoring keeps it                                                                                                    |
| `metadata`   | object         | Its library row when it was confirmed                                                                                                                                             |
| `state`      | string         | `pending` (confirmed, not moved yet), `moving`, `trashed`, `restore_pending`, `restoring`, `restored`, `purging`, `purged` (expired and deleted) or `error` (stopped; files kept) |
| `size`       | integer        | Bytes of the audio and the sidecars that move with it                                                                                                                             |
| `expires_at` | number \| null | Unix time it is deleted for good; set once it has moved                                                                                                                           |
| `error`      | string         | The stop's code when `state` is `error`                                                                                                                                           |

---

### `GET /api/v1/library/trash/capabilities`

Whether the trash is on and whether this caller may use it. Any signed-in caller; an older server answers `404`, which a client takes as "off".

**Response:** `{ "enabled": true, "can_manage": true, "retention_days": 30 }`. `can_manage` is `true` only for an administrator while the trash is on.

---

### `POST /api/v1/library/trash/preview`

Check exactly what would move, in the background.

**Body:** `{ "files": ["Artist/Album/01 - Song.flac"] }` or `{ "track_ids": ["q0Zr3k…"] }` (both may be given; up to 200 in all).

**Response** (`202`): `{ "request_id": "Yx3…", "state": "preparing" }`. `409` (`invalid_selection`) when nothing was given; `409` (`preview_busy`) while this admin has a check running, `429` (`preview_busy`) while four are.

---

### `GET /api/v1/library/trash/preview/{request_id}`

The check's result, for the admin who started it. Poll until it is ready.

**Response:** `{ "state": "preparing" }`, then

```json
{
  "state": "ready",
  "preview": {
    "confirmation": "Lr0…",
    "expires_at": 1761600600.0,
    "items": [
      {
        "id": "6f0c2a…",
        "file": "Artist/Album/01 - Song.flac",
        "state": "preview",
        "…": "…"
      }
    ]
  }
}
```

`items` are the operations, one per song, with the files that will move counted in `size`. When the check failed it answers `409` with the reason — `item_not_found`, `invalid_selection`, `track_is_playing`, `library_task_active`, `unsupported_collection`, `unsupported_lyrics_location`, `identity_uncertain` (tags too thin to keep the song out of automatic downloads), `unsafe_symlink`, `root_unavailable`, `nas_marker_missing`, `nas_marker_changed`, `admin_access_revoked`, `filesystem_unavailable`. `404` (`preview_unavailable`) for an unknown request, another admin's, or one finished more than an hour ago.

---

### `POST /api/v1/library/trash/confirm`

Move what a check listed. The confirmation is good for 10 minutes, once, for the admin who asked for it.

**Body:** `{ "confirmation": "Lr0…" }`

**Response** (`202`): `{ "ids": ["6f0c2a…"], "state": "pending" }` — the files have not moved yet. Confirming again answers the same. `409` with `confirmation_invalid`, `confirmation_expired`, `file_changed` (a file differs from what was checked), `operation_already_pending`, `track_is_playing` or `library_task_active`; nothing moves then.

---

### `GET /api/v1/library/trash`

What is in the trash or on its way, newest first: every operation not restored or expired.

| Parameter | Type    | Required | Description                                         |
| --------- | ------- | -------- | --------------------------------------------------- |
| `offset`  | integer | no       | Default `0`                                         |
| `limit`   | integer | no       | 1–100, default `50`                                 |
| `search`  | string  | no       | Matches the path and the metadata, case-insensitive |

**Response:** `{ "items": [{ "id": "6f0c2a…", "…": "…" }], "total": 1, "size": 31457280 }` — `total` and `size` (bytes) cover every match, not only this page.

---

### `POST /api/v1/library/trash/restore`

Put songs back where they were. Works for `trashed`, `error` and still-`pending` operations (the last two only bring the song back into the library when nothing had moved).

**Body:** `{ "ids": ["6f0c2a…"] }` (1–200)

**Response** (`202`): `{ "state": "restore_pending" }`. `409` with `item_not_found`, `operation_in_progress` (still moving) or `retention_expired`. A file found at the old place meanwhile is never overwritten: that operation stops with `restore_collision`.

---

### `POST /api/v1/library/trash/retry`

Resume operations that stopped (`state` `error`) once the cause is fixed.

**Body:** `{ "ids": ["6f0c2a…"] }` (1–200)

**Response** (`202`): `{ "state": "pending" }`. `409` (`operation_not_complete`) for one that isn't stopped.

---

### `GET /api/v1/library/trash/exclusions`

Songs whose time in the trash ran out and that automatic downloads still skip.

**Response:** `{ "items": [{ "id": "6f0c2a…", "state": "purged", "…": "…" }] }`

---

### `POST /api/v1/library/trash/allow-download`

Let automatic downloads fetch songs again. Nothing is downloaded by this.

**Body:** `{ "ids": ["6f0c2a…"] }` (1–200)

**Response:** `{ "ok": true }`. `409` (`operation_not_complete`) for an operation that hasn't moved or been restored yet.

---

## Mobile API (v1)

What the apps use: everything by **track id**, which survives the file being moved or renamed. Versioned apart from the web app's routes (`api_version` in [`GET /api/server/info`](#get-apiserverinfo)). The flow is in the [mobile client contract](mobile-client-contract.md). All routes are in the client scope.

### `GET /api/v1/library`

The library as a change feed — every track for a paired account except what an admin [hid from users](features/users.md#hiding-from-users), everything for an admin (see [Users & Sign-in](features/users.md#your-library)). A track hidden from the account reads as removed.

| Parameter | Type    | Required | Description                                                               |
| --------- | ------- | -------- | ------------------------------------------------------------------------- |
| `since`   | integer | no       | The `cursor` from the last response; `0` (default) for everything         |
| `refresh` | boolean | no       | Rescan the folder now instead of using the scan cached for about a minute |

**Response:**

```json
{
  "cursor": 1742,
  "full": false,
  "tracks": [
    {
      "id": "t7b255c87668ba03b",
      "file": "Portishead - Roads.flac",
      "title": "Roads",
      "artist": "Portishead",
      "artists": ["Portishead"],
      "album": "Dummy",
      "album_artist": "Portishead",
      "album_id": "6aa1df0c3e5f2b11",
      "artist_id": "0a92c1e0bb3d8f44",
      "track_number": 3,
      "year": "1994",
      "duration": 305.12,
      "codec": "flac",
      "bitrate": 912000,
      "sample_rate": 44100,
      "channels": 2,
      "size": 34812211,
      "added": 1789600669,
      "has_cover": true,
      "explicit": true,
      "playlists": ["Trip-hop"]
    }
  ],
  "deleted": ["t0c4d5e6f7a8b9c0d"]
}
```

`tracks` are the tracks added or changed after `since`, `deleted` the ids removed after it. `full: true` (for `since=0`, or a `since` older than the 90 days removed ids are kept, or newer than `cursor`) means `tracks` is the whole library: replace what you have. `artists` splits `artist` the way the web app does; `album_artist` is the tag, else the first artist; `album_id` (album artist + album, case-insensitive; `""` without an album) and `artist_id` (the album artist) are the keys the web app groups albums and artists by. `codec` is `mp3`, `flac`, `aac`, `alac`, `opus` or `vorbis` (`""` when unknown); `bitrate` in bits per second. `explicit` is `true` on a track marked explicit and **absent** on every other track (read absent as `false`).

`ETag` is set; a matching `If-None-Match` gets `304`. A sync that finds changes on disk also sends `library_changed` to other connected clients.

**Track ids:** a file keeps its id when it's re-tagged in place, moved (same name and size) or renamed (same title, artist, album and length). A file moved _and_ re-tagged in the same sweep gets a new id; the old one is reported in `deleted`.

---

### `GET /api/v1/tracks/{id}`

One track row (the shape above). `404` for an unknown or removed id.

---

### `GET /api/v1/tracks/{id}/stream`

The track's audio. Also `HEAD`.

| Parameter  | Type    | Required | Description                                                                             |
| ---------- | ------- | -------- | --------------------------------------------------------------------------------------- |
| `format`   | string  | no       | `original` (default), `opus`, `aac` or `mp3`                                            |
| `bitrate`  | integer | no       | kbps for a transcoded format: 96, 128, 160 (default), 192, 256 or 320 (others round up) |
| `download` | boolean | no       | Add `Content-Disposition: attachment` (saving an offline copy)                          |

**Response:** the audio with HTTP Range support (`206 Partial Content`, `Content-Range`, `Accept-Ranges: bytes`), exact `Content-Length`, and `Content-Type` `audio/flac`, `audio/mpeg`, `audio/mp4` or `audio/ogg`. `Cache-Control: private, max-age=604800`.

A transcoded copy is made with ffmpeg on the first request (the request waits), cached in `/data/transcode_cache` and served like a file from then on; `X-Downtify-Transcoded: opus/160`. When the original is lossy and already at or below the requested bitrate it's served instead: `X-Downtify-Transcoded: no`. `400` for an unknown format, `501` without ffmpeg, `500` when ffmpeg fails. A client that disconnects while its copy is being made stops the run (unless another request is waiting for the same copy).

---

### `GET /api/v1/tracks/{id}/cover`

The track's cover. Also `HEAD`.

| Parameter | Type    | Required | Description                                                                               |
| --------- | ------- | -------- | ----------------------------------------------------------------------------------------- |
| `size`    | integer | no       | `150`, `300` or `600` (longest side, px; others round up). Omit for the full-size picture |

**Response:** the image (thumbnails are JPEG), `ETag`, `Cache-Control: private, max-age=604800`; `304` for a matching `If-None-Match`. `404` when the file has no cover. Every size is made once and kept in `/data/cover_thumbs`.

The cache and validators are specific to the resolved audio file, as for [`GET /cover`](#get-cover), so a cover cached for a file in another folder never validates this response.

---

### `GET /api/v1/tracks/{id}/lyrics`

`{ "synced": "<LRC text>", "plain": "<text>" }` — the same as [`GET /lyrics`](#get-lyrics); either may be empty.

---

### `GET /api/v1/tracks/{id}/loudness`

The same profile as [`GET /api/library/loudness`](#get-apilibraryloudness), by track id. `404` for a track the caller can't see.

---

### `GET /api/v1/playlists`

```json
[
  {
    "name": "Downtify Liked Songs",
    "liked": true,
    "manual": false,
    "count": 12,
    "cover": "",
    "track_ids": ["t7b2…", "…"],
    "owner": "",
    "visibility": "private",
    "mine": true,
    "followed": false,
    "can_edit_tracks": false,
    "shared_with_me": false,
    "new": false
  },
  {
    "name": "Late night",
    "liked": false,
    "manual": true,
    "count": 8,
    "cover": "",
    "track_ids": ["…"],
    "owner": "ana",
    "visibility": "public",
    "mine": false,
    "followed": true,
    "can_edit_tracks": false,
    "shared_with_me": false,
    "new": false
  }
]
```

The playlists [`GET /playlists`](#get-playlists) lists, with track ids in playlist order. A `manual` playlist may [repeat a song](features/playlist-order.md): its id is listed once per copy, so key list rows by position as well as id. A user gets their own (with their own liked songs as the liked one), the ones [shared with them](features/users.md#sharing-playlists) by name, the public ones they follow and — unless they turned _Show public playlists_ off — every other public one. An admin gets everything. `cover` is a path for `GET /playlist-cover?file=`, or `""`.

| Field             | Meaning                                                                                                                                                                                                                             |
| ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `owner`           | The owner's username (`""` for liked songs)                                                                                                                                                                                         |
| `visibility`      | `private`, `shared` or `public`                                                                                                                                                                                                     |
| `mine`            | `true` when it is the caller's to change (their own, or any for an admin); `false` means someone else's — don't offer rename, share or delete                                                                                       |
| `can_edit_tracks` | The caller may add and remove its songs with [`POST /api/library/playlists/tracks`](#post-apilibraryplayliststracks): a manual playlist that is `mine`, or one shared with them as an [editor](features/collaborative-playlists.md) |
| `shared_with_me`  | Shared with the caller by name                                                                                                                                                                                                      |
| `new`             | Shared with the caller and not opened yet; clear it with [`POST /api/v1/playlists/seen`](#post-apiv1playlistsseen)                                                                                                                  |
| `followed`        | A public playlist the caller follows                                                                                                                                                                                                |
| `shared_with`     | On the caller's own shared playlists: the usernames it is shared with                                                                                                                                                               |
| `editors`         | On the caller's own shared playlists: those of `shared_with` who may edit its songs (absent when none)                                                                                                                              |
| `hidden_count`    | Songs the owner [hid](features/hidden-playlist-songs.md) from an imported playlist of theirs (`0` otherwise); list them with [`GET /api/v1/playlists/hidden`](#get-apiv1playlistshidden)                                            |

Keep the other people's playlists apart from the caller's own (a "Shared with me" and a "Public playlists" section, each entry labelled with its `owner`).

### Mobile playlist writes

`GET /api/server/info` advertises `capabilities.playlist_editing: true` when these routes are available. These routes use stable mobile **track IDs**, and write only **manual** (Library-created) playlists. An inaccessible playlist or track returns `404`; imported playlists and callers without the required write permission return `403`; malformed bodies or fields return `400`; a stale reorder returns `409` without changing the playlist. The library sync index must be ready; otherwise a write returns `503` (`Starting up`). [`DELETE /api/v1/playlists`](#delete-apiv1playlists) deletes a manual playlist; servers that have it also advertise `capabilities.playlist_delete: true`.

Create, rename and delete require the playlist owner or an admin. Add, remove, and reorder require the owner, an admin, or an editor of a shared playlist. Successful changes notify connected WebSocket clients with `playlists_changed` according to playlist visibility.

All successful writes return the canonical shape `{ "name", "manual", "count", "track_ids" }`, where `track_ids` is in playlist order and includes every repeated occurrence. Rename also returns `previous`; track edits may also return `added`, `removed`, and `already`.

#### `POST /api/v1/playlists`

Create an empty manual playlist.

**Body:** `{ "name": "Late night" }`

**Response:** `{ "name": "Late night", "manual": true, "count": 0, "track_ids": [] }`

#### `DELETE /api/v1/playlists`

Delete a manual playlist. Only the list is deleted: its songs stay in the library.

**Query:** `?name=Late night` (or the body `{ "name": "Late night" }`)

**Response:** `{ "name": "Late night", "deleted": true }`

An imported playlist returns `403`, since deleting one deletes its songs from disk (the web [Library](features/library-catalog.md) asks first), and so does the liked-songs playlist. Editors of a shared playlist get `403` too: they may change its songs, not delete it.

#### `POST /api/v1/playlists/rename`

Rename a manual playlist.

**Body:** `{ "name": "Late night", "new_name": "Night drive" }`

**Response:** `{ "name": "Night drive", "previous": "Late night", "manual": true, "count": 0, "track_ids": [] }`

#### `POST /api/v1/playlists/tracks`

Add or remove tracks from a manual playlist. The body accepts `name` and any combination of these optional fields:

```json
{
  "name": "Late night",
  "add": ["track-id"],
  "remove": ["track-id"],
  "remove_entries": [{ "track_id": "track-id", "occurrence": 0 }],
  "allow_duplicates": false
}
```

`add` and `remove` are arrays of track IDs. `remove` removes every copy of each ID; `remove_entries` removes only the specified zero-based occurrence of an ID in playlist order. A missing occurrence removes nothing. By default, adding an ID already in the playlist skips it and lists it in `already`; set `allow_duplicates` to `true` to add another copy. The response may include `added` and `removed` counts and `already` track IDs, alongside the canonical result shape.

The combined number of IDs in `add`, `remove`, and `remove_entries` may not exceed 10,000. The reorder endpoint also accepts at most 10,000 IDs. Larger requests return `400` before any IDs are resolved or the playlist is changed. Unknown and caller-hidden IDs both return `404`.

#### `PUT /api/v1/playlists/order`

Replace the order of a manual playlist's tracks. `track_ids` must describe the caller-visible playlist contents, including each repeated occurrence.

**Body:** `{ "name": "Late night", "track_ids": ["track-id", "track-id-2"] }`

If the playlist changed since the client loaded it, the request returns `409`; reload and retry with the current IDs. Success returns the canonical result shape.

---

### `GET /api/v1/usernames`

`{ "enabled": true, "usernames": ["bob", "cyd"] }` — everyone but the caller, for a share picker; users can't list accounts otherwise. `enabled` is the admin's _Allow users to share playlists_ (the list is empty while it is off).

---

### `POST /api/v1/playlists/follow` · `DELETE /api/v1/playlists/follow`

Follow a public playlist of someone else's (`{ "name": "Late night" }`), so it stays in the caller's lists — even with _Show public playlists_ off — and follows its owner's changes; or stop following it (`DELETE`, with `?name=` or the same body; idempotent). `POST` answers `400` for a playlist that isn't public or is the caller's own, `404` for one they can't open. A follow ends by itself when the owner makes the playlist private or shares it by name. **Response:** `{ "name": "Late night", "followed": true }`.

---

### `POST /api/v1/playlists/seen`

Clear the `new` marker of a playlist shared with the caller (`{ "name": "Late night" }`). **Response:** `{ "name": "Late night", "new": false }`.

---

### `GET /api/v1/playlists/hidden`

The songs the caller [hid](features/hidden-playlist-songs.md) from an imported playlist of theirs (`?name=`), most recently hidden first — [`GET /api/library/playlists/hidden`](#get-apilibraryplaylistshidden) by track id:

```json
{
  "name": "Road trip",
  "songs": [
    {
      "key": "4uLU6hMCjMI75M1A2tKUQC",
      "label": "Artist - Song",
      "track_id": "t7b2…",
      "hidden_at": "2026-10-24T12:00:00+00:00"
    }
  ]
}
```

`track_id` is `""` once the song's file is no longer in the library. Same errors as the web route.

---

### `POST /api/v1/playlists/hidden`

Hide tracks from an imported playlist of the caller's, or show hidden songs again: `{ "name": "Road trip", "hide": ["t7b2…"], "show": ["<key>"] }` (`hide` takes track ids, `show` the `key` from the listing). Same rules as [`POST /api/library/playlists/hidden`](#post-apilibraryplaylistshidden); `404` for an unknown track id.

**Response:** `{ "name": "Road trip", "hidden": 1, "keys": ["4uLU…"], "shown": 0, "restored": 0, "count": 41, "track_ids": ["…"] }` — `keys` undo the hide (send them as `show`), `track_ids` are the playlist's tracks afterwards, in order.

---

### `GET /api/v1/likes`

`{ "track_ids": ["t7b2…"] }`, most recently liked first.

---

### `PUT /api/v1/likes`

Like or unlike a track: `{ "track_id": "t7b2…", "liked": true }`. Idempotent. **Response:** `{ "track_id": "t7b2…", "liked": true }`. `400` without `track_id`, `404` for an unknown one. The same per-user likes as [`/api/likes`](#likes).

---

### `POST /api/v1/sign`

Signed URLs for a player that can't send the device token (a Cast receiver). Only for a paired device (`400` otherwise).

**Request body:**

```json
{
  "items": [
    {
      "path": "/api/v1/tracks/t7b2…/stream",
      "params": { "format": "aac", "bitrate": "256" }
    },
    { "path": "/api/v1/tracks/t7b2…/cover", "params": { "size": "600" } }
  ],
  "ttl": 3600
}
```

**Response:**

```json
{
  "urls": [
    "/api/v1/tracks/t7b2…/stream?format=aac&bitrate=256&exp=1790479684&kid=8uz4d35zjpn2&sig=…",
    "…"
  ],
  "expires_at": 1790479684
}
```

Paths must start with `/api/v1/tracks/`, `/downloads/`, `/media/`, `/cover` or `/playlist-cover` (`400` otherwise); at most 500 items. `ttl` is seconds, 60 to 86400 (default 3600). A URL is valid for `GET`/`HEAD` of exactly that path and those parameters until `exp`, while the device stays paired; changing any parameter breaks the signature (`401`).

---

## ListenBrainz

Each account's own plays sent to its own ListenBrainz profile ([ListenBrainz](features/listenbrainz.md)). Every route is the signed-in account's own, admins included; the token is never sent back.

### `GET /api/me/listenbrainz`

User. The account's settings and how sending goes:

```json
{
  "enabled": true,
  "navidrome_sends": false,
  "token_set": true,
  "token_hint": "4444",
  "server": "",
  "default_server": "https://api.listenbrainz.org",
  "user_name": "me",
  "refused": false,
  "sending": true,
  "sent": 120,
  "last_sent": "2026-12-07T12:00:00+00:00",
  "last_error": "",
  "pending": 0
}
```

`sending` is `enabled` with a token, `navidrome_sends` off and the token not `refused`. `pending` counts the plays waiting to be sent.

### `PUT /api/me/listenbrainz/token`

User. Body `{"token": "...", "server": ""}`. The token is checked with ListenBrainz (`/1/validate-token`) and saved only if it works; saving one turns sending on. `server` is empty for listenbrainz.org, or the address of a server speaking the ListenBrainz API. An empty `token` removes it and the waiting plays. Answers the status above; `400` when ListenBrainz refuses the token or the address isn't `http(s)://`, `502` when ListenBrainz can't be reached.

### `PATCH /api/me/listenbrainz`

User. Body `{"enabled": bool, "navidrome_sends": bool}` (either). With `navidrome_sends` on, nothing is sent; plays waiting when sending stops are dropped. Answers the status above.

### `GET /api/me/listenbrainz/discovery`

User. The weekly playlists ListenBrainz makes for the account ([Weekly playlists](features/listenbrainz.md#weekly-playlists)), and which of them the account watches:

```json
{
  "user_name": "me",
  "playlists": [
    {
      "kind": "weekly-exploration",
      "name": "Weekly Exploration",
      "url": "https://listenbrainz.org/user/me/recommendations/#weekly-exploration",
      "watch": {
        "id": 12,
        "name": "Weekly Exploration (me)",
        "enabled": true,
        "mode": "unless_played",
        "weeks": 4,
        "out": 3,
        "kept": 10,
        "trashed": 7
      }
    }
  ],
  "interval_minutes": 720,
  "trash_on": true,
  "admin": true,
  "navidrome_on": true,
  "last_run": "2026-12-07T12:00:00+00:00"
}
```

`kind` is `weekly-exploration`, `weekly-jams` or `daily-jams`; `watch` is `null` until it's watched (add it with `POST /api/monitor/playlists` and the `url`). `url` is empty until the token is saved. `out` counts songs that left the playlist and wait, `kept` and `trashed` what became of the others. `trash_on` says whether the music trash is on, `navidrome_on` whether Navidrome plays can be read.

### `PATCH /api/me/listenbrainz/discovery/{watch_id}`

User, the watch's owner. Body `{"mode": "keep" | "unless_kept" | "unless_played", "weeks": 1-52}` (either): what happens to songs that leave the playlist, and after how many weeks. Songs already past the new limit are looked at right away. Answers the status above; `400` for another mode or number of weeks, `404` when it isn't the account's own weekly-playlist watch.

---

## Subsonic API

Subsonic and OpenSubsonic apps play the library through `/rest/<method>` (and `/rest/<method>.view`), by GET or form POST, in XML, JSON (`f=json`) or JSONP. They sign in with an app password from the endpoint below, never the account password. What each method answers, the ids and the settings are in [Subsonic apps](features/subsonic.md#for-developers).

### `GET /api/auth/subsonic`

User. What a Subsonic app needs besides a password:

```json
{
  "enabled": true,
  "online_search": true,
  "username": "maria",
  "path": "/rest"
}
```

`enabled` is the admin's **Subsonic API** switch; `online_search` their **Search YouTube Music too**.

---

### `POST /api/auth/subsonic`

User. A new app password for your own account: `{ "name": "Symfonium" }` (the app it is for; optional).

**Response:**

```json
{
  "device": {
    "id": "q7m2x9k4h3ta",
    "name": "Symfonium",
    "platform": "Subsonic",
    "created_at": "2026-12-06T21:40:00+00:00",
    "last_seen_at": "2026-12-06T21:40:00+00:00",
    "last_ip": "192.168.1.31",
    "user_id": 2,
    "username": "maria"
  },
  "username": "maria",
  "password": "Xk3pQ…"
}
```

The password is shown once. The app is listed with the paired devices (`GET /api/auth/devices`, platform `Subsonic`) and unpaired with `DELETE /api/auth/devices/{id}`. `403` while the Subsonic API is turned off.

---

## WebSocket

### `WS /api/ws`

Real-time download progress events.

| Query parameter | Required | Description                                                                                |
| --------------- | -------- | ------------------------------------------------------------------------------------------ |
| `client_id`     | yes      | Unique client identifier (UUID recommended)                                                |
| `ticket`        | no       | A [WebSocket ticket](#post-apiauthws-ticket), for a client that can't send `Authorization` |

The handshake needs a device token (`Authorization: Bearer …`), a web session cookie (from Downtify's own page) or a ticket; otherwise it's refused. A socket is closed with code `4401` when its device is unpaired or its user is signed out everywhere or deleted.

**Events received from the server:**

```json
{
  "song": {/* song metadata object */},
  "progress": 42.5,
  "message": "Downloading…",
  "status": "downloading",
  "filename": null,
  "provider": "youtube-music"
}
```

`status` on a per-track event is `downloading`, `done`, or `error` (or `queued` for a job a paused queue holds back, see below). `filename` is set (non-null) on the final `done` event. A row that is still waiting has `status: "queued"` on [`GET /api/queue`](#get-apiqueue), not as its own socket event.

Queuing a playlist batch or a CSV import registers every job, then broadcasts one reload so open pages fetch that list once:

```json
{ "type": "queue_reload" }
```

Pausing or resuming the queue, a change of its `memory` level, and the moment a paused queue's last running download ends, broadcast its state (the [`GET /api/queue/state`](#get-apiqueuestate) object):

```json
{
  "type": "queue_state",
  "paused": true,
  "focus": false,
  "state": "paused",
  "active": 0
}
```

A job held by a paused queue after it was announced as `downloading` (a single download) is sent again with `status: "queued"`.

A [library upgrade](features/library-upgrade.md) broadcasts its progress on the same socket, tagged so download clients can ignore it:

```json
{
  "type": "library_upgrade",
  "upgrade": {/* same shape as GET /api/library/upgrade */}
}
```

These are sent at most once a second while a scan or run is working, and once more when it finishes.

A change to the [liked songs](features/liked-songs.md) is broadcast as well, so other open pages can catch up:

```json
{ "type": "likes", "count": 3 }
```

A [podcast](features/podcasts.md) episode download reports its progress the same way as a music download, tagged so it can be told apart:

```json
{
  "type": "podcast_progress",
  "show": "Radiolab",
  "episode": "The Sweetest Thing",
  "progress": 42.5
}
```

Once a podcast sync downloads at least one episode, a plain `{ "type": "podcasts" }` follows, telling open pages to refetch the shows/episodes they're showing.

When tracks are added, removed or moved (a finished download, a delete, a reconcile, or a [library sync](#get-apiv1library) that found changes on disk), connected clients are told once, a couple of seconds later, however many files changed — the apps sync on it:

```json
{ "type": "library_changed" }
```

When a playlist is shared, unshared, followed, copied, detached, renamed or deleted, or songs are hidden from it or shown again, connected clients are told, so they list the playlists again (`GET /playlists` or [`GET /api/v1/playlists`](#get-apiv1playlists)):

```json
{ "type": "playlists_changed" }
```

When one device takes over what another one of the same account plays ([`POST /api/playback/transfer`](#post-apiplaybacktransfer)), that account's sockets get the player that should pause (`player`: the id it reports itself as) and the device that took over (`to`):

```json
{
  "type": "playback_transferred",
  "id": "8uz4d35zjpn2:3f6c…",
  "player": "3f6c…",
  "to": "Firefox on Linux"
}
```

When a device sends a [remote-control command](#post-apiplaybackcommand), that account's sockets get it; the player named by `player` carries it out (`from` is the device that sent it). `position` comes with `seek` and `load`, `queue` with `load`, `level` (`0` to `1`) with `volume`:

```json
{
  "type": "playback_command",
  "id": "8uz4d35zjpn2:3f6c…",
  "player": "3f6c…",
  "action": "load",
  "from": "Firefox on Linux",
  "position": 42.0,
  "queue": {
    "items": [{ "title": "Roads", "file": "…", "track_id": "…" }],
    "index": 0
  }
}
```

Every accepted [playback report](#post-apiactivityplayback) is passed on to the same account's sockets, so a device can show what its other players do without polling. `session` has the shape of an item of [`GET /api/playback/sessions`](#get-apiplaybacksessions) without `queue` and `current`; a player that stopped sends `stopped` instead:

```json
{
  "type": "playback_state",
  "session": {
    "id": "8uz4d35zjpn2:3f6c…",
    "player": "3f6c…",
    "client": "Pixel 8",
    "track": { "title": "Roads", "file": "…" },
    "paused": false,
    "position": 54.2,
    "started_at": "2026-09-27T19:10:03+00:00",
    "seconds_ago": 0
  }
}
```

```json
{ "type": "playback_state", "id": "8uz4d35zjpn2:3f6c…", "stopped": true }
```

Synchronized playback ([`POST /api/playback/sync`](#post-apiplaybacksync)) uses the socket in both directions. Client frames are JSON text; one that is malformed, over 8 KB or of an unknown type is ignored and never closes the socket.

`clock_ping` - to estimate the offset to the server clock. Answered on the same socket with `clock_pong`, which carries the four stamps of an NTP exchange: `t0` (yours, echoed), `t1` (the server clock when the ping arrived) and `t2` (the server clock just before it answered), all in milliseconds since the epoch; `server` (equal to `t1`) stays for the clients that read a single stamp. The server clock is monotonic (anchored once on the epoch), so it doesn't jump when the machine's clock is stepped. Take `t3`, your clock when the answer arrives, then `delay = (t3 - t0) - (t2 - t1)` and `offset = ((t1 - t0) + (t2 - t3)) / 2` (the server clock minus yours). Recommended use: a burst of 8 pings 100 ms apart when you enter a group and after each reconnection, then one ping every 2 seconds while you are a member; keep a sliding window of the last 30 samples, drop those whose `delay` is over 3 times the smallest, take the median offset of the quarter with the smallest `delay`, and estimate the drift (parts per million) by a linear regression of the offset over time to carry the offset between two samples. Read your own clock with a monotonic source (`performance.timeOrigin + performance.now()` in a browser):

```json
{ "type": "clock_ping", "t0": 1767225600123.4 }
```

```json
{
  "type": "clock_pong",
  "t0": 1767225600123.4,
  "t1": 1767225600190.2,
  "t2": 1767225600190.5,
  "server": 1767225600190.2
}
```

`sync_state` - sent by the group's **leader** (only: a `sync_state` is relayed only when it comes from the leader's own socket, the one opened with `client_id` equal to the leader's player id (the `player` of its reports); one from another socket, for another group id, or when the account has no group, is ignored). The server cleans it (known fields, finite numbers, `track` as in a playback report) and passes it on to every socket of the account, the leader's too. `position` (seconds) is where the leader's song was at the server instant `at` (milliseconds), `latency` the leader's audio output latency in seconds, `index` its place in its queue. When `out` is `true`, `at` is the instant (server clock) at which `position` leaves the leader's **speaker**, not the instant it was decoded: the leader sets it from the Web Audio output timestamp (`AudioContext.getOutputTimestamp()`), and followers then must not subtract `latency` again (`expected = position + (serverNow - at) / 1000 + latencySelf + userOffset`). Without `out` (absent, as before) `at` is the decode instant and the original formula, with the latency gap, applies. `file` or `track_id` is filled in when the library knows the other one:

```json
{
  "type": "sync_state",
  "group": "k3Xq9w",
  "track": {
    "title": "Roads",
    "artist": "Portishead",
    "album": "Dummy",
    "duration": 305,
    "file": "…",
    "track_id": "…"
  },
  "index": 0,
  "position": 54.2,
  "at": 1767225600190.2,
  "playing": true,
  "latency": 0.04
}
```

`presence` - sent by every socket that wants to take part in the **automatic group**: on opening, whenever its switch changes and every 30 seconds. The server keeps, per account, the sockets that announced themselves in the last 90 seconds (a closed socket is dropped at once), with their `auto_sync` and paired device. `auto_sync` (default `true`) is the device's _Sync automatically_ switch; `browser` (optional) is an id the tabs of one browser share, for a browser that has no paired device. `volume` (optional, `0` to `1`) is the device's own volume: send it with every announcement and again as soon as it changes, so the devices that play nothing, or sound nowhere, show their level too. A present device is a group member under the id `<device id>:<client_id>` (the same form as a session id) and may play nothing. Of the sockets of one device only one is a candidate: the one that plays, else the one that connected last:

```json
{
  "type": "presence",
  "auto_sync": true,
  "browser": "k3x9a1b2c3",
  "name": "Living room PC",
  "volume": 0.85
}
```

When a device plays (a `playing` [report](#post-apiactivityplayback)) while another device of the account is present with `auto_sync` on, the server makes a group with the playing device as leader and every present `auto_sync` device as a member, and only the one that played sounds (`output`). With a group already there, the playing device that isn't a member joins it and leads, and devices that become present (or have switched `auto_sync` on) are added silently. A device that announces `auto_sync: false` leaves the group and isn't added again. The account's sockets are told who is present with `{ "type": "presence", "devices": [{ "id": "…", "player": "…", "auto_sync": true, "label": "Living room PC", "volume": 0.85 }] }` whenever that set (or a device's volume) changes. `volume` is missing for a device that never said. `label` is the name the account's playback sessions give that device: the paired device's name; for a browser the `name` it sent (optional text, one line, 40 characters at most: the _Name of this device_ field of the Devices panel, which a new `presence` can change or empty); else the host name the network gives the client's address (reverse DNS, first label only, e.g. `GROSPC`; looked up once an hour per address and never while a frame is handled); else `Firefox on Linux` from the User-Agent (`Web` for an unknown client). It may be empty.

`playback_sync` - the account's group changed (`group` is `null` when there is none). Whenever the leader changes (the leader stopped, left or dropped off, a member was granted [`/lead`](#post-apiplaybacksynclead), or the output moved to another device) it carries `handover`: `from` the previous leader's session id, `reason` why (`gone` the leader stopped or dropped off, `leave` it left, `take`, `claim` or `output` the user chose it: no "took over" notice is due for these three), `queue` the leader's queue as last known (`{ items, index }` or `null`) and `state` its last `sync_state` (or `null`), so the new leader can carry on from there:

```json
{
  "type": "playback_sync",
  "group": {
    "id": "k3Xq9w",
    "leader": { "id": "…", "player": "…", "output": true },
    "members": [{ "id": "…", "player": "…", "output": true }]
  },
  "handover": {
    "from": "…",
    "reason": "gone",
    "queue": { "items": [], "index": 0 },
    "state": null
  }
}
```

When an app is paired, the web page showing the code learns it at once:

```json
{
  "type": "device_paired",
  "pairing_id": "rfLmICXqGfRBXyXl",
  "device": {
    "id": "8uz4d35zjpn2",
    "name": "Pixel 8",
    "platform": "android",
    "…": "…"
  }
}
```
