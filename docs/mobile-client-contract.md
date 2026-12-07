---
icon: lucide/file-code
---

# Mobile Client Contract

Global server pause uses `GET /api/queue/state` and web-administrator-only `POST /api/queue/pause` / `POST /api/queue/resume`. GET adds `global_pause_supported`, `monitors_paused` and request-specific `can_control` to the existing `paused`, `state`, `active` fields. A paired device token remains client-scoped even when its account is an administrator, so it must not be offered this server administration action. Phone offline copies have their own controls. See the [queue API](api-reference.md#get-apiqueuestate).

How an app (the official Android client, or any other) talks to a Downtify server: **discover → check → sign in (or pair) → sync → stream → report**. Everything here is `api_version` **1**; the full request/response shapes of each endpoint are in the [API reference](api-reference.md#server-and-sign-in). User-facing behaviour (signing in, pairing, accounts, transcoding limits) is described in [Mobile Apps](features/mobile-apps.md) and [Users & Sign-in](features/users.md).

## 1. Discover

Browse mDNS/DNS-SD for **`_downtify._tcp`** (Android: `NsdManager`). Each service carries a TXT record:

| Key | Example | Meaning |
|-----|---------|---------|
| `id` | `cf12b3c4…` | Server id (stable; same as `server_id` below) |
| `name` | `nas` | Server name, editable in Settings → Apps |
| `version` | `3.2.0` | Downtify version |
| `api` | `1` | API version |
| `port` | `8000` | Port |
| `scheme` | `http` | `http` (a reverse proxy in front may offer `https` — the user types that address) |
| `path` | `/` | Base path |

Build the address from the resolved host + `port`. Discovery is a convenience: always offer manual entry (Docker bridge networks don't announce — see the user docs).

## 2. Check the address

`GET {base}/api/server/info` — public, no credentials.

```json
{
  "server_id": "cf12b3c4f530731551690cc62b1365a1",
  "name": "nas",
  "product": "Downtify",
  "version": "3.2.0",
  "api_version": 1,
  "require_sign_in": true,
  "capabilities": {
    "transcoding": { "available": true, "formats": ["aac", "mp3", "opus"], "bitrates": [96, 128, 160, 192, 256, 320] },
    "signed_urls": true, "pairing": true, "password_sign_in": true, "podcasts": true, "discover": true, "lyrics": true, "library_sync": true, "playlist_editing": true, "playlist_delete": true
  }
}
```

- Refuse to continue when `product` isn't `Downtify` or `api_version` is higher than the app knows.
- Remember `server_id`: it identifies the server across address changes. When the address later answers with a different id, it's a different server.
- Use `capabilities` to enable features (e.g. hide mobile-data quality when `transcoding.available` is false).
- `capabilities.password_sign_in` decides how the app asks for credentials next: a username and password when it is `true`, a pairing code otherwise (accounts turned off, local password login disabled, or a server older than `POST /api/auth/token`).

## 3. Sign in or pair

Either way the app ends up with the same device token, tied to one user. Sign-in is the usual way; pairing is the shortcut for a phone that shouldn't see the password, or when the web page is already open.

### Sign in

The user types their username and password (the ones they use on the web page):

```http
POST /api/auth/token
Content-Type: application/json

{ "username": "maria", "password": "…", "device_name": "Pixel 8", "platform": "android" }
```

The answer is the same as pairing's below (`token`, `device`, `server`, `user`). `401` wrong username or password, `429` too many attempts (`Retry-After` seconds; shared with the web page's sign-in), `409` accounts are turned off — offer pairing. Don't keep the password: the token is the credential from here on.

### Pair

The user opens **Settings → Apps → Pair a phone** on the web page, which shows a QR code and an 8-character code.

- **QR payload:** `downtify://pair?url=<base URL>&sid=<server_id>&code=<code>`. Use `url` as the base address (it's the address the user's browser used — prefer it over the discovered one when both exist) and check `sid` against `/api/server/info`.
- **Typed code:** `XXXX-XXXX`; send it as typed (case, spaces and dashes are normalised by the server).

```http
POST /api/auth/pair
Content-Type: application/json

{ "code": "K7QM-2XPD", "device_name": "Pixel 8", "platform": "android" }
```

```json
{
  "token": "dtfy_8uz4d35zjpn2_<secret>",
  "device": { "id": "8uz4d35zjpn2", "name": "Pixel 8" },
  "server": { "server_id": "cf12b3c4…", "name": "nas" },
  "user": { "username": "maria", "role": "user" }
}
```

- `401` wrong/expired/used code, `429` too many attempts (`Retry-After` seconds).

### Keep the token

- Store the token in the Android Keystore-backed storage (EncryptedSharedPreferences / Jetpack DataStore + Tink); it's shown once and can't be retrieved again.
- Send it on **every** request as `Authorization: Bearer <token>`. `require_sign_in` is `false` only on a server with accounts turned off (`DOWNTIFY_DISABLE_AUTH`) or an older one — send the token anyway: it lets the server tell the app when it was unpaired.
- The device belongs to the user who signed in or showed the code (`user` in the response: `{ "username", "role" }`); `GET /api/me` answers who that is. Show it in the app ("Signed in as maria").
- `GET /api/auth/status` with the token answers `{ "signed_in": true, "via": "device", "user": { "username", "role", … }, "device": { "id", "name" }, … }` — a cheap "am I still paired?" check.

**Unpaired / revoked:** any request answers `401` with `{"detail": "Invalid or revoked token"}` and the WebSocket closes with code `4401`. Drop the token and send the user back to sign in.

**What a device may do:** everything below, plus the web API's read endpoints, searching and previews (`/api/songs/search`, `/api/url/resolve`, `/api/preview`), where to buy a song to support the artist (`/api/buy`, see [Support the Artist](features/support-artists.md)), asking the server to download (`POST /api/download/url|batch|album`), likes, listens and podcast episode playback/downloads. Settings, credentials, deleting files and managing devices answer `403` for a device. Searching, previews, streaming and asking the server to download are shared: a track anyone downloaded can be played and then claimed by downloading it. The library feed, playlists, likes and the queue hold the paired account’s own entries (everything, on an admin’s device). An account being deleted, or its owner choosing **Sign out everywhere**, unpairs the device (`401`).

## 4. Sync the library

```http
GET /api/v1/library?since=<cursor>
```

```json
{
  "cursor": 1742,
  "full": false,
  "tracks": [
    {
      "id": "t7b255c87668ba03b",
      "file": "Portishead - Roads.flac",
      "title": "Roads", "artist": "Portishead", "artists": ["Portishead"],
      "album": "Dummy", "album_artist": "Portishead",
      "album_id": "6aa1df0c3e5f2b11", "artist_id": "0a92c1e0bb3d8f44",
      "track_number": 3, "year": "1994", "duration": 305.12,
      "codec": "flac", "bitrate": 912000, "sample_rate": 44100, "channels": 2,
      "size": 34812211, "added": 1789600669, "has_cover": true, "explicit": true, "playlists": ["Trip-hop"]
    }
  ],
  "deleted": ["t0c4…"]
}
```

- First launch: `since=0` → `full: true`, `tracks` is the whole library.
- Later: `since=<last cursor>` → only tracks added or changed since, and ids of removed ones. Save `cursor` only after applying the response.
- **`full: true` at any time** (a cursor too old — removed tracks are remembered for 90 days — or one the server doesn't recognise) means: replace the local library with `tracks`.
- **`id`** is stable across moves and renames of the file (see `downtify/library/sync.py` for the exact rules); a file moved *and* re-tagged in the same sweep comes back as a new id plus a deleted old one. Key everything local (offline files, likes, queue, history) by `id`, never by `file`.
- **`explicit`** is `true` on a track whose file is marked explicit and **absent** on every other track: read absent as `false`. Show it like the web app does, a small "E" next to the title (see [Explicit Marker](features/explicit-marker.md)).
- **Grouping:** albums group by `album_id` (album artist + album title, case-insensitive; `""` = no album), artists by `artist_id` (the album artist). This is exactly the web app's grouping.
- `ETag`/`If-None-Match` are supported (`304` when nothing changed for that `since`).
- `refresh=true` rescans the folder now (pull to refresh) — otherwise the scan behind the list is cached for about a minute.
- When the server says the library changed (WebSocket `library_changed`, below), sync again.
- **Whose library:** the library is shared, so the feed holds every track except what an admin [hid from users](features/users.md#hiding-from-users) (an admin’s device gets everything). A track that becomes hidden arrives as a removed id, and one shown again arrives as an ordinary row. Nothing below changes shape because of this. Podcast shows, episode progress, listens and the block list are per-account the same way; subscribing to a show works from the web page.

Other reads, all by track id:

| Endpoint | Returns |
|----------|---------|
| `GET /api/v1/tracks/{id}` | One track row |
| `GET /api/v1/tracks/{id}/lyrics` | `{ "synced": "<LRC>", "plain": "…" }` (either may be empty) |
| `GET /api/v1/tracks/{id}/loudness` | The track's [playback loudness profile](features/playback-normalization.md): `{ "state", "gain_db", "integrated_lufs", "true_peak_dbtp", "algorithm_version", "fingerprint", "source_etag", "source_size" }`. Apply `gain_db` only when `state` is `ready` and `algorithm_version` is `1`, capped at +12 dB and at `-1 - true_peak_dbtp`; anything else (`unanalysed`, `silent`, a `404` from an older server) means the original level. `source_etag` and `source_size` are the `ETag` and size of the original file's stream: bind the profile to an offline copy only when they match the download |
| `GET /api/v1/tracks/{id}/cover?size=150\|300\|600` | JPEG thumbnail; omit `size` for the full picture. `ETag` + `Cache-Control: private, max-age=604800` |
| `GET /api/v1/playlists` | `[{ "name", "liked", "manual", "count", "cover", "track_ids": [...], "owner", "visibility", "mine", "followed", "can_edit_tracks", "shared_with_me", "new", "hidden_count" }]` (`cover` is a path for `GET /playlist-cover?file=`, or `""`). `track_ids` is in playlist order and may list an id more than once: a `manual` playlist can [repeat a song](features/playlist-order.md), so key rows by position as well as id. Other people's shared or followed playlists are in here (`mine: false`): list them apart from the user's own, labelled with `owner`. They are view-only unless `can_edit_tracks` says the user is one of its [editors](features/collaborative-playlists.md) (songs only — never rename, share or delete); the user's own also list `shared_with` and `editors` |
| `GET /api/v1/usernames` | `{ "enabled", "usernames": [...] }` — who a playlist can be shared with |
| `POST` / `DELETE /api/v1/playlists/follow` | Body (or `?name=`) `{ "name" }` — follow a public playlist, or stop |
| `POST /api/v1/playlists/seen` | Body `{ "name" }` — clear the `new` marker of a playlist shared with the user |
| `GET /api/v1/playlists/hidden?name=` | `{ "name", "songs": [{ "key", "label", "track_id", "hidden_at" }] }` — the songs the user hid from an imported playlist of theirs (`track_id` is `""` once the file is gone) |
| `POST /api/v1/playlists/hidden` | Body `{ "name", "hide": [track_ids], "show": [keys] }` — hide tracks from an imported playlist of the user's (they stay out when its watch or link brings them back; the tracks stay in the library), or show hidden ones again. Answers `{ "name", "hidden", "keys", "shown", "restored", "count", "track_ids" }`; send `keys` as `show` to undo. Offer it on `mine` playlists that aren't `manual` or `liked` (`409` otherwise). See [Hidden playlist songs](features/hidden-playlist-songs.md) |
| `POST /api/v1/playlists` | Body `{ "name" }` — create an empty manual playlist |
| `DELETE /api/v1/playlists` | `?name=` (or body `{ "name" }`) — delete a manual playlist; its songs stay in the library. `403` for an imported or liked playlist and for editors. Answers `{ "name", "deleted": true }` |
| `POST /api/v1/playlists/rename` | Body `{ "name", "new_name" }` — rename a manual playlist |
| `POST /api/v1/playlists/tracks` | Body `{ "name", "add"?: [track_id], "remove"?: [track_id], "remove_entries"?: [{ "track_id", "occurrence" }], "allow_duplicates"?: bool }` — edit a manual playlist by track ID; at most 10,000 total references across all three arrays (`400` above the limit) |
| `PUT /api/v1/playlists/order` | Body `{ "name", "track_ids": [...] }` — reorder a manual playlist, including repeated occurrences; at most 10,000 IDs (`400` above the limit) |
| `GET /api/v1/likes` | `{ "track_ids": [...] }`, newest first |
| `PUT /api/v1/likes` | Body `{ "track_id", "liked" }` — idempotent |

### Editing playlists

The `capabilities.playlist_editing` flag in `/api/server/info` is `true` when the server supports these writes. Use the stable track IDs from library sync, never file paths. These routes operate on manual playlists only. `DELETE /api/v1/playlists` deletes one (its songs stay in the library); servers that have it set `capabilities.playlist_delete`, so hide the action when it is missing. Create, rename and delete require the owner or an admin. Adding, removing, or reordering requires the owner, an admin, or an editor of a shared playlist.

Successful writes return `{ "name", "manual", "count", "track_ids" }`, with `track_ids` in playlist order and repeated once per occurrence. Rename also returns `previous`; track edits may return `added`, `removed`, and `already`.

For `POST /api/v1/playlists/tracks`, `add` appends IDs; existing IDs are skipped and listed in `already` unless `allow_duplicates` is `true`. `remove` removes every copy of each ID. `remove_entries` removes only a specified zero-based `occurrence` of that ID in playlist order; a nonexistent occurrence removes nothing. For `PUT /api/v1/playlists/order`, send the current caller-visible IDs in the desired order, retaining repeated IDs. A stale list returns `409`; reload the playlist and retry.

Inaccessible playlists or tracks return `404`. Imported playlists and callers without the required write permission return `403`. Invalid bodies or fields return `400`; if the library sync index is not ready, the write returns `503`. Successful playlist changes send `playlists_changed` to connected WebSocket clients according to playlist visibility.

## 5. Stream and download

```http
GET /api/v1/tracks/{id}/stream                          # original file
GET /api/v1/tracks/{id}/stream?format=opus&bitrate=160  # transcoded (opus | aac | mp3; 96–320)
```

- Full **HTTP Range** support (`206`, `Content-Range`, `Accept-Ranges: bytes`), exact `Content-Length`, `Content-Type` (`audio/flac`, `audio/mpeg`, `audio/mp4`, `audio/ogg`). `HEAD` works too.
- `X-Downtify-Transcoded: opus/160` for a transcoded copy; `no` when the original was served because it already fits (lossy and not above the requested bitrate).
- A transcoded copy is made on the first request (the request waits — a few seconds for a song) and cached; after that it behaves like a file. Set a generous read timeout (≥ 60 s) for transcoded requests.
- **Offline copies:** the same URL, with `download=true` for a `Content-Disposition` filename. Resume interrupted downloads with `Range`. Use the size from `Content-Length` (or the track's `size` for originals) for storage planning.
- Media3: set the `Authorization` header on the `DataSource.Factory` (`DefaultHttpDataSource.Factory().setDefaultRequestProperties(...)`); cache with `CacheDataSource`.

## 6. Signed URLs (Cast and headerless players)

A Cast receiver fetches media itself and can't send the token. Ask the server for signed URLs:

```http
POST /api/v1/sign
Authorization: Bearer <token>

{ "items": [ { "path": "/api/v1/tracks/t7b2…/stream", "params": { "format": "aac", "bitrate": "256" } },
             { "path": "/api/v1/tracks/t7b2…/cover", "params": { "size": "600" } } ],
  "ttl": 3600 }
```

```json
{ "urls": ["/api/v1/tracks/t7b2…/stream?format=aac&bitrate=256&exp=1790479684&kid=8uz4d35zjpn2&sig=…", "…"],
  "expires_at": 1790479684 }
```

- Prepend the base address. Valid for `GET`/`HEAD` of exactly that path and those parameters, until `exp`, while the device stays paired. `ttl` 60 s – 24 h.
- Signable paths: `/api/v1/tracks/…`, `/downloads/…`, `/media/…`, `/cover`, `/playlist-cover`.
- CORS: responses allow any origin and expose `Accept-Ranges`, `Content-Length`, `Content-Range`, `ETag`, `X-Downtify-Transcoded`.
- The receiver must be able to reach the server's address (same network, or a public HTTPS address).

## 7. Live updates (WebSocket)

`WS {base}/api/ws?client_id=<uuid>` with the `Authorization` header on the handshake (OkHttp supports it). A client that can't send it gets a single-use, 60-second ticket from `POST /api/auth/ws-ticket` and connects with `&ticket=<ticket>`.

Messages the app can rely on:

| Message | When |
|---------|------|
| `{ "type": "library_changed" }` | Tracks were added, removed or moved (debounced ~2 s) — sync |
| `{ "type": "playlists_changed" }` | A playlist was shared, unshared, followed, copied, detached, renamed or deleted, its tracks changed, or songs were hidden from it or shown again — refetch `GET /api/v1/playlists`; playlist write notifications follow playlist visibility |
| `{ "type": "likes", "count": 3 }` | Likes changed somewhere — refetch `GET /api/v1/likes` |
| `{ "type": "queue_reload" }` | Many downloads were queued at once — refetch `GET /api/queue` |
| `{ "song": {…}, "progress": 42.5, "status": "downloading"\|"done"\|"error", "message", "filename", "provider" }` | A server download's progress (no `type`) — one’s own jobs only (every job on an admin’s device) |
| `{ "type": "podcasts" }` / `{ "type": "podcast_progress", … }` | Podcast episodes downloaded / progress |
| `{ "type": "device_paired", … }` | A device was paired (for the web page; ignore) |
| `{ "type": "playback_transferred", "id", "player", "to" }` | Another device of the account took over a song ([Continue here](#continue-on-another-device)) — pause if `player` is this install's player id, show `to` (the device's name) |
| `{ "type": "playback_command", "id", "player", "action", "from", "position"?, "queue"? }` | Another device of the account drives a player ([Remote control](#remote-control)) — carry it out if `player` is this install's player id |
| `{ "type": "playback_state", "session" }` / `{ "type": "playback_state", "id", "stopped": true }` | A player of the account reported (or stopped) — update the device list ([Remote control](#remote-control)) |

"The server is downloading N songs": `GET /api/queue` (count rows with `status` `queued` or `downloading`), kept fresh by the progress messages. A waiting row carries `position` (1-based place in the queue, `null` once finished) and `user_ids` (every account waiting on that job — one shared row when two accounts ask for the same track at once). Close code `4401` = unpaired.

## 8. Report plays

```http
POST /api/discover/listens

{ "track_id": "t7b2…", "play_id": "<uuid per play>", "played_at": "2026-09-27T10:00:00Z" }
```

- Report once per play, after half the track (or 4 minutes) has played — the web player's rule.
- `play_id` makes retries safe (the same play counts once); `played_at` lets an app report plays made offline later (a future time counts as now). Queue reports while offline and send them when back.

**What's playing now** (the admins' Activity page, like Jellyfin's dashboard) — separate from counting listens:

```http
POST /api/activity/playback

{ "player": "<install id>", "state": "playing", "track": { "track_id": "t7b2…", "title": "Roads", "artist": "Portishead", "album": "Dummy", "duration": 305 }, "position": 42 }
```

- Send it when a song starts, on pause/resume (`state: "paused"`/`"playing"`), on stop (`"stopped"`, `track` may be `{}`), and about every 30 s while playing. Only while online; don't queue these.
- `player` is any id stable for this install. The app shows up by its device name.

### Continue on another device

The web player's **Continue here** picks up what another device of the same account plays, and an app can do the same. It is built on the reports above; nothing changes for an app that doesn't take part.

1. **Report the queue.** Add `"queue": { "items": [track, …], "index": 3 }` to `POST /api/activity/playback` (the songs, same shape as `track`, and which one plays) when the queue or the song changes; heartbeats can leave it out, the server keeps the last one. Up to 500 songs are kept, cut around the playing one.
2. **List the account's players.** `GET /api/playback/sessions?player=<this install's player id>` returns the players heard from in the last 90 s, latest first, with `client` (a device name or `Web (Firefox on Linux)`), `track`, `paused`, `position` (where the song should be now) and `queue` (`{ items, index }` or `null`). The app's own entry has `current: true`: leave it out. Songs carry both `track_id` and `file` when the library knows them, so a queue started in the browser maps onto library ids.
3. **Continue here.** Load the queue (by `track_id`), seek to `position`, play, then `POST /api/playback/transfer` with `{ "id": <the session's id> }`.
4. **Hand over.** When a `playback_transferred` frame names this install's `player`, pause and say the song moved to `to`.

Only the account's own players are ever listed or reachable. See [`GET /api/playback/sessions`](api-reference.md#get-apiplaybacksessions) and [`POST /api/playback/transfer`](api-reference.md#post-apiplaybacktransfer).

### Remote control

Another device of the account (the web player, or an app) can drive this install's player, like Spotify Connect. It builds on the reports and the session list above.

1. **Carry out commands.** When a `playback_command` frame names this install's `player`, do its `action`: `play`, `pause`, `next`, `previous`, `seek` (to `position` seconds) or `load` (replace the queue with `queue`, start at its `index` from `position`). Ignore frames for other players. `from` is the name of the device that sent it.
2. **Report right after.** Send a `POST /api/activity/playback` as soon as the command is done, so the sender sees the new state.
3. **Keep reporting while paused.** A player that stops reporting drops off the list after 90 s, and a dropped player can't be commanded. While paused, report every 30 s, for at most 30 minutes after the pause.
4. **Follow the other players.** Every report of the account reaches its sockets as a `playback_state` frame: `session` has the shape of a [`GET /api/playback/sessions`](api-reference.md#get-apiplaybacksessions) item without `queue` and `current`, and a player that stopped sends `{ "id", "stopped": true }`. Update the device list from them instead of polling.
5. **Command another player.** `POST /api/playback/command` with `{ "id": <the session's id>, "action", "position"?, "queue"? }`.

Only the account's own players can be commanded. See [`POST /api/playback/command`](api-reference.md#post-apiplaybackcommand).

Podcast episodes: `PUT /api/podcasts/episodes/{id}/playback` with `{ "position_seconds", "played" }` (see the API reference), roughly every 10 s while playing and on pause.

## Error handling summary

| Status | Meaning |
|--------|---------|
| `401` | No/invalid/revoked credentials — re-pair (or sign in) |
| `403` | Signed in, but this needs the web page (admin) |
| `404` | Unknown track id or missing file — resync |
| `429` | Rate-limited (pairing) — wait `Retry-After` seconds |
| `499` | The server stopped a transcode because the client disconnected (you won't normally see it) |
| `501` | Transcoding requested but the server has no ffmpeg — use `format=original` |

## Library-only policy

`GET /api/server/info` includes the optional boolean `library_only` (default false). Current clients retain it per paired server and react to `music_policy_changed` by refreshing server info. When true, use library search and local file identities, suppress external results, previews, prefetches and streams, and remove stream-only queue entries. The server refuses external music endpoints with HTTP 409. See [Library-only mode](features/library-only.md).

## Music trash (admins)

When the server has the [music trash](features/music-trash.md) on, an admin's device can move songs to it, restore them and let expired ones be downloaded again — the same endpoints as the web app, under `/api/v1/library/trash` (see [Music trash](api-reference.md#music-trash)):

- Ask `GET /api/v1/library/trash/capabilities` for each pairing, and again when the account may have changed. Offer the trash only while `can_manage` is `true`; a `404` (older server) or any error means it's off. Every request is authorised again on the server: a `403` (`admin_required`) means the account is no longer an admin — hide the trash.
- Moving takes three steps: `POST …/preview` with `{ "track_ids": [...] }` (library ids, up to 200), poll `GET …/preview/{request_id}` about once a second until `state` is `ready`, show its `items` (title, format, path) for the user to confirm, then `POST …/confirm` with its `confirmation` (good for 10 minutes). The confirmation answers before anything has moved: show the song as waiting, not as gone.
- Confirmed songs leave the library feed as removed ids (`deleted` in `GET /api/v1/library`); a restored song comes back with **the same `id`**, so likes, playlists, queue entries and offline files keyed by id find it again. Don't drop the user's queue or offline files before the first successful sync of a session: an id is gone only when a sync says so.
- Show `detail.code` from a `409` as a message (the codes are listed in the API reference) and treat an unknown code as "not done, nothing deleted".

## Editing library metadata

Authenticated users and paired devices can edit visible tracks in the shared
library. Send `PATCH /api/v1/tracks/{track_id}/metadata` with `{"changes": {"title": "New title"}, "revision": "..."}`, or `PATCH /api/v1/tracks/metadata/batch` with
`{"track_ids": ["id1", "id2"], "changes": {"album": "New title"}}`.
A track row includes a `revision`; send it in the single request or in a `revisions` object keyed by track ID in a batch to reject stale edits with 409. Revisions are optional for compatibility. Batch requests accept up to 500 distinct IDs and return `results`, one per
track, each with `id`, `ok`, and, on failure, `status` and `error`. They are
best effort; successful edits are not rolled back if another fails. A single
edit returns its result, or an HTTP error. Unknown or inaccessible tracks
return 404. Invalid requests return 422.

Editable fields are `title`, `artist`, `album`, `album_artist`, `track_number`
(an integer 1–9999), `release_date`, `genre`, `explicit`, and `compilation`
(the last two booleans). Omitted fields are unchanged; `null` clears a tag.
Unsupported formats or filesystem failures are reported per track. The server
updates the library change feed after successful edits; clients should sync
again and regroup albums from the returned rows. Editing tags does not rename
files. Embedded artwork and other unrelated tags are retained.
