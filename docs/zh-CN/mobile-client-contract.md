---
icon: lucide/file-code
---

# 移动客户端协议

全局服务器暂停功能使用 `GET /api/queue/state`，以及仅限 Web 管理员调用的 `POST /api/queue/pause` / `POST /api/queue/resume`。GET 响应会在现有 `paused`、`state`、`active` 字段基础上增加 `global_pause_supported`、`monitors_paused` 和针对当前请求的 `can_control`。配对设备令牌始终仅限客户端使用，即使所属账户是管理员，也不得向该客户端提供服务器管理操作。手机上的离线副本有独立控制。参见[队列 API](api-reference.md#get-apiqueuestate)。

本协议说明应用（官方 Android 客户端或其他客户端）如何与 Downtify 服务器通信：**发现 → 检查 → 登录（或配对）→ 同步 → 串流 → 上报**。以下内容中的 `api_version` 均为 **1**；各端点完整的请求/响应结构见 [API 参考](api-reference.md#server-and-sign-in)。面向用户的行为（登录、配对、账户、转码限制）见[移动应用](features/mobile-apps.md)和[用户与登录](features/users.md)。

## 1. 发现服务器

使用 mDNS/DNS-SD 浏览 **`_downtify._tcp`** 服务（Android 使用 `NsdManager`）。每个服务包含以下 TXT 记录：

| 键 | 示例 | 含义 |
|-----|---------|---------|
| `id` | `cf12b3c4…` | 服务器 ID（稳定不变；与下文 `server_id` 相同） |
| `name` | `nas` | 服务器名称，可在 Settings → Apps 中编辑 |
| `version` | `3.2.0` | Downtify 版本 |
| `api` | `1` | API 版本 |
| `port` | `8000` | 端口 |
| `scheme` | `http` | `http`（前置反向代理可能提供 `https`，由用户输入该地址） |
| `path` | `/` | 基础路径 |

使用解析得到的主机名和 `port` 构建地址。服务发现仅为便利功能：始终应提供手动输入地址的方式（Docker bridge 网络不会广播服务；详见用户文档）。

## 2. 检查服务器地址

`GET {base}/api/server/info` 是无需凭据的公开接口。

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

- 如果 `product` 不是 `Downtify`，或 `api_version` 高于客户端支持版本，则拒绝继续。
- 保存 `server_id`：即使地址发生变化，它仍可用于识别服务器。若之后该地址返回了不同 ID，则说明连接的是另一台服务器。
- 根据 `capabilities` 启用相应功能（例如，若 `transcoding.available` 为 `false`，则隐藏移动网络音质选项）。
- `capabilities.password_sign_in` 决定下一步如何向用户索取凭据：值为 `true` 时询问用户名和密码，否则请求配对码（账户功能已关闭、本地密码登录被禁用，或服务器早于 `POST /api/auth/token`）。

## 3. 登录或配对

无论采用哪种方式，最终都会获得绑定到某个用户的相同设备令牌。通常使用登录；如果手机不应接触密码，或网页已经打开，则可使用配对快捷完成。

### 登录

用户输入其网页登录使用的用户名和密码：

```http
POST /api/auth/token
Content-Type: application/json

{ "username": "maria", "password": "…", "device_name": "Pixel 8", "platform": "android" }
```

响应结构与下文配对响应相同（包含 `token`、`device`、`server`、`user`）。错误码：`401` 用户名或密码错误；`429` 尝试次数过多（等待 `Retry-After` 秒；与网页登录共享限制）；`409` 账户功能已关闭，此时应提供配对选项。不要保存密码；从此以后使用令牌作为凭据。

### 配对

用户在网页打开 **Settings → Apps → Pair a phone**，页面会显示二维码和 8 位配对码。

- **二维码内容：** `downtify://pair?url=<base URL>&sid=<server_id>&code=<code>`。使用 `url` 作为基础地址（这是用户浏览器实际使用的地址；如果同时有发现到的地址，应优先使用它），并将 `sid` 与 `/api/server/info` 的结果比对。
- **手动输入配对码：** `XXXX-XXXX`；按用户输入原样发送（服务器会规范化大小写、空格和连字符）。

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

- `401` 配对码错误、过期或已使用；`429` 尝试次数过多（需等待 `Retry-After` 秒）。

### 保管令牌

- 将令牌保存在由 Android Keystore 保护的存储中（EncryptedSharedPreferences / Jetpack DataStore + Tink）；令牌只显示一次，之后无法再次获取。
- **每个**请求都通过 `Authorization: Bearer <token>` 发送令牌。只有关闭账户功能（`DOWNTIFY_DISABLE_AUTH`）或较旧的服务器才会令 `require_sign_in` 为 `false`；仍应发送令牌，以便服务器告知客户端设备是否已取消配对。
- 设备归登录或出示配对码的用户所有（响应中的 `user`：`{ "username", "role" }`）；`GET /api/me` 可返回该用户身份。应在应用中显示该信息（例如“登录身份：maria”）。
- 使用令牌调用 `GET /api/auth/status` 会返回 `{ "signed_in": true, "via": "device", "user": { "username", "role", … }, "device": { "id", "name" }, … }`，可低成本检查设备是否仍处于配对状态。

**取消配对/撤销：** 任意请求会返回 `401` 和 `{"detail": "Invalid or revoked token"}`，WebSocket 会以代码 `4401` 关闭。应丢弃令牌并引导用户重新登录。

**设备可以执行的操作：** 下文列出的所有操作，以及 Web API 的读取接口、搜索和预览（`/api/songs/search`、`/api/url/resolve`、`/api/preview`）、购买歌曲以支持艺人（`/api/buy`，参见[支持艺人](features/support-artists.md)）、请求服务器下载（`POST /api/download/url|batch|album`）、喜欢歌曲、记录收听和播放/下载播客剧集。设备调用 Settings、凭据管理、删除文件和设备管理接口时会收到 `403`。搜索、预览、串流和请求服务器下载属于共享功能：任何人下载的曲目都可播放，之后也可通过下载将它纳入自己的条目。媒体库消息流、播放列表、喜欢记录和队列包含配对账户自己的条目（管理员设备可查看全部）。账户被删除或账户所有者选择 **Sign out everywhere** 后，设备会取消配对（返回 `401`）。

## 4. 同步媒体库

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

- 首次启动：传入 `since=0`，返回 `full: true`，`tracks` 为整个媒体库。
- 后续请求：传入 `since=<last cursor>`，只返回此游标之后新增或更改的曲目，以及已删除曲目的 ID。只有应用完响应后才保存 `cursor`。
- 任何时候若返回 **`full: true`**（游标过期；服务器只保留 90 天内已删除曲目的记录，或服务器不识别该游标），都应使用 `tracks` 替换本地媒体库。
- **`id`** 在文件移动和重命名后保持稳定（具体规则见 `downtify/library/sync.py`）；如果文件在同一次扫描中既移动又更改标签，它会以新 ID 返回，同时旧 ID 会列入已删除项。所有本地数据（离线文件、喜欢记录、队列、历史）都应以 `id` 为键，不能使用 `file`。
- **`explicit`**：显式内容曲目的字段值为 `true`，其他曲目不包含该字段；缺失时按 `false` 处理。应像 Web 应用一样在标题旁显示小小的“E”（参见[显式内容标记](features/explicit-marker.md)）。
- **分组：** 专辑按 `album_id` 分组（艺人名 + 专辑名，不区分大小写；`""` 表示无专辑），艺人按 `artist_id` 分组（专辑艺人）。这与 Web 应用的分组方式完全一致。
- 支持 `ETag`/`If-None-Match`（对于同一 `since` 没有变化时返回 `304`）。
- `refresh=true` 会立即重新扫描文件夹（用于下拉刷新）；否则列表背后的扫描结果会缓存约一分钟。
- 服务器通过 WebSocket `library_changed`（见下文）通知媒体库发生更改时，应再次同步。
- **用户可见的媒体库：** 媒体库为共享内容，因此消息流包含所有曲目，但管理员[对用户隐藏](features/users.md#hiding-from-users)的曲目除外（管理员设备可获取全部曲目）。曲目被隐藏时会作为已删除 ID 返回；重新显示时会作为普通行返回。其他字段结构不会因此改变。播客节目、剧集进度、收听记录和屏蔽列表同样按账户隔离；订阅节目需从网页操作。

以下读取接口都按曲目 ID 查询：

| 端点 | 返回内容 |
|----------|---------|
| `GET /api/v1/tracks/{id}` | 单条曲目记录 |
| `GET /api/v1/tracks/{id}/lyrics` | `{ "synced": "<LRC>", "plain": "…" }`（任一字段可能为空） |
| `GET /api/v1/tracks/{id}/loudness` | 曲目的[播放响度配置](features/playback-normalization.md)：`{ "state", "gain_db", "integrated_lufs", "true_peak_dbtp", "algorithm_version", "fingerprint", "source_etag", "source_size" }`。仅当 `state` 为 `ready` 且 `algorithm_version` 为 `1` 时应用 `gain_db`；上限为 +12 dB，且不得超过 `-1 - true_peak_dbtp`。其他情况（`unanalysed`、`silent`、旧服务器返回 `404`）均使用原始音量。`source_etag` 和 `source_size` 是原文件串流的 `ETag` 和大小；只有它们与下载文件匹配时，才将配置绑定到离线副本。 |
| `GET /api/v1/tracks/{id}/cover?size=150\|300\|600` | JPEG 缩略图；省略 `size` 可获取完整图片。带有 `ETag` 和 `Cache-Control: private, max-age=604800`。 |
| `GET /api/v1/playlists` | `[{ "name", "liked", "manual", "count", "cover", "track_ids": [...], "owner", "visibility", "mine", "followed", "can_edit_tracks", "shared_with_me", "new", "hidden_count" }]`（`cover` 是供 `GET /playlist-cover?file=` 使用的路径，或为空字符串）。`track_ids` 按播放列表顺序排列，同一 id 可能出现多次：`manual` 播放列表可以[重复同一首歌曲](features/playlist-order.md)，因此列表行应同时以位置和 id 作为键。其中也包含他人共享或你关注的播放列表（`mine: false`）：应与用户自己的列表分开呈现，并标明 `owner`。除非 `can_edit_tracks` 表明用户是该列表的[编辑者](features/collaborative-playlists.md)，否则为只读；编辑者只能修改歌曲，不能重命名、共享或删除列表。用户自己的列表还包含 `shared_with` 和 `editors`。 |
| `GET /api/v1/usernames` | `{ "enabled", "usernames": [...] }`，表示可与其共享播放列表的用户。 |
| `POST` / `DELETE` `/api/v1/playlists/follow` | 请求体（或 `?name=`）为 `{ "name" }`；关注或取消关注公开播放列表。 |
| `POST /api/v1/playlists/seen` | 请求体 `{ "name" }`；清除共享给用户的播放列表上的 `new` 标记。 |
| `GET /api/v1/playlists/hidden?name=` | `{ "name", "songs": [{ "key", "label", "track_id", "hidden_at" }] }`，即用户从自己导入的播放列表中隐藏的歌曲（文件消失后 `track_id` 为空字符串）。 |
| `POST /api/v1/playlists/hidden` | 请求体 `{ "name", "hide": [track_ids], "show": [keys] }`；从用户导入的播放列表中隐藏曲目（监控或重新导入链接时仍保持隐藏，但曲目仍在媒体库中），或重新显示隐藏曲目。返回 `{ "name", "hidden", "keys", "shown", "restored", "count", "track_ids" }`；将 `keys` 作为 `show` 发送即可撤销隐藏。应在 `mine` 为真的、且 `manual` 和 `liked` 均为假的播放列表中提供此功能（否则返回 `409`）。参见[隐藏播放列表歌曲](features/hidden-playlist-songs.md)。 |
| `POST /api/v1/playlists` | 请求体 `{ "name" }`；创建空的自建播放列表。 |
| `DELETE /api/v1/playlists` | `?name=`（或请求体 `{ "name" }`）；删除自建播放列表，其中的歌曲仍保留在媒体库中。导入的播放列表、喜欢的歌曲列表以及编辑者请求返回 `403`。返回 `{ "name", "deleted": true }`。 |
| `POST /api/v1/playlists/rename` | 请求体 `{ "name", "new_name" }`；重命名自建播放列表。 |
| `POST /api/v1/playlists/tracks` | 请求体 `{ "name", "add"?: [track_id], "remove"?: [track_id], "remove_entries"?: [{ "track_id", "occurrence" }], "allow_duplicates"?: bool }`；按曲目 ID 编辑自建播放列表；三个数组合计最多 10,000 项（超出时返回 `400`）。 |
| `PUT /api/v1/playlists/order` | 请求体 `{ "name", "track_ids": [...] }`；调整自建播放列表的曲目顺序，包括重复项；最多 10,000 个 ID（超出时返回 `400`）。 |
| `GET /api/v1/likes` | `{ "track_ids": [...] }`，按最新时间在前排序。 |
| `PUT /api/v1/likes` | 请求体 `{ "track_id", "liked" }`；操作具有幂等性。 |

### 编辑播放列表

`/api/server/info` 中的 `capabilities.playlist_editing` 为 `true` 时，服务器支持这些写入操作。使用媒体库同步返回的稳定曲目 ID，不要使用文件路径。这些接口仅适用于自建播放列表。`DELETE /api/v1/playlists` 删除一个自建播放列表（歌曲仍保留在媒体库中）；支持它的服务器会设置 `capabilities.playlist_delete`，缺少该标志时应隐藏此操作。所有者或管理员可以创建、重命名和删除；所有者、管理员或共享列表的编辑者可以添加、移除和排序曲目。

成功的写入返回 `{ "name", "manual", "count", "track_ids" }`，`track_ids` 按播放列表顺序排列，重复项各占一项。重命名还返回 `previous`；曲目编辑可能返回 `added`、`removed` 和 `already`。

在 `POST /api/v1/playlists/tracks` 中，`add` 将曲目追加到末尾；已有曲目会被跳过并列入 `already`，除非 `allow_duplicates` 为 `true`。`remove` 移除指定曲目的所有副本；`remove_entries` 仅移除从零开始计数的指定 `occurrence`，不存在的副本不会被移除。调用 `PUT /api/v1/playlists/order` 时，按目标顺序发送当前可见的所有曲目 ID，包括重复项。列表已过期时返回 `409`；重新加载后再试。

无法访问的播放列表或曲目返回 `404`；导入的播放列表或没有写入权限的调用者返回 `403`；请求体或字段无效返回 `400`；媒体库同步索引尚未就绪返回 `503`。成功修改播放列表后，服务器根据可见性向 WebSocket 客户端发送 `playlists_changed`。

## 5. 串流和下载

```http
GET /api/v1/tracks/{id}/stream                          # 原始文件
GET /api/v1/tracks/{id}/stream?format=opus&bitrate=160  # 转码文件（opus | aac | mp3；96–320）
```

- 完整支持 **HTTP Range**（`206`、`Content-Range`、`Accept-Ranges: bytes`），并返回准确的 `Content-Length`、`Content-Type`（`audio/flac`、`audio/mpeg`、`audio/mp4`、`audio/ogg`）。也支持 `HEAD`。
- 转码副本返回 `X-Downtify-Transcoded: opus/160`；如果原文件已满足要求（有损格式且比特率未超过请求值），则返回 `no`。
- 首次请求时会创建转码副本（请求会等待；一首歌可能需要数秒），并缓存结果；之后会像普通文件一样提供。转码请求应设置较长的读取超时（≥ 60 秒）。
- **离线副本：** 使用相同 URL，并添加 `download=true` 获取 `Content-Disposition` 文件名。使用 `Range` 恢复中断的下载。规划存储空间时，可使用 `Content-Length` 中的大小（原始文件也可使用曲目的 `size`）。
- Media3：在 `DataSource.Factory` 中设置 `Authorization` 标头（`DefaultHttpDataSource.Factory().setDefaultRequestProperties(...)`）；使用 `CacheDataSource` 进行缓存。

## 6. 签名 URL（用于 Cast 和不支持请求标头的播放器）

Cast 接收端会自行获取媒体，无法发送令牌。可向服务器申请签名 URL：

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

- 在 URL 前加上基础地址。设备保持配对期间，在 `exp` 到期前，仅对完全匹配的路径和参数允许执行 `GET`/`HEAD`。`ttl` 范围为 60 秒至 24 小时。
- 可签名路径：`/api/v1/tracks/…`、`/downloads/…`、`/media/…`、`/cover`、`/playlist-cover`。
- CORS：响应允许任意来源，并公开 `Accept-Ranges`、`Content-Length`、`Content-Range`、`ETag`、`X-Downtify-Transcoded`。
- 接收端必须能够访问服务器地址（处于同一网络，或使用公开 HTTPS 地址）。

## 7. 实时更新（WebSocket）

使用 `WS {base}/api/ws?client_id=<uuid>`，并在握手时设置 `Authorization` 标头（OkHttp 支持）。无法发送该标头的客户端，可通过 `POST /api/auth/ws-ticket` 获取一次性、有效期 60 秒的票据，然后使用 `&ticket=<ticket>` 连接。

客户端可以依赖以下消息：

| 消息 | 触发时机 |
|---------|------|
| `{ "type": "library_changed" }` | 曲目新增、移除或移动（约延迟 2 秒合并通知）；应重新同步。 |
| `{ "type": "playlists_changed" }` | 播放列表共享、取消共享、关注、复制、分离、重命名或删除，或其中的歌曲被隐藏/重新显示；重新获取 `GET /api/v1/playlists`。 |
| `{ "type": "likes", "count": 3 }` | 任一位置的喜欢记录更改；重新获取 `GET /api/v1/likes`。 |
| `{ "type": "queue_reload" }` | 一次性加入大量下载任务；重新获取 `GET /api/queue`。 |
| `{ "song": {…}, "progress": 42.5, "status": "downloading"\|"done"\|"error", "message", "filename", "provider" }` | 服务器下载进度（没有 `type`）；仅推送当前用户自己的任务（管理员设备可查看所有任务）。 |
| `{ "type": "podcasts" }` / `{ "type": "podcast_progress", … }` | 播客剧集下载或进度更新。 |
| `{ "type": "device_paired", … }` | 新设备已配对（此消息供网页使用；客户端可忽略）。 |
| `{ "type": "playback_transferred", "id", "player", "to" }` | 同一账户的另一台设备接管了一首歌曲（[在此继续](#continue-on-another-device)）；如果 `player` 是本安装实例的播放器 ID，则暂停，并显示 `to`（设备名称）。 |
| `{ "type": "playback_command", "id", "player", "action", "from", "position"?, "queue"?, "level"? }` | 同一账户的另一台设备在控制某个播放器（[远程控制](#remote-control)）；如果 `player` 是本安装实例的播放器 ID，则执行该命令。 |
| `{ "type": "playback_state", "session" }` / `{ "type": "playback_state", "id", "stopped": true }` | 账户的某个播放器上报了状态（或已停止）；据此更新设备列表（[远程控制](#remote-control)）。 |

“服务器正在下载 N 首歌曲”：调用 `GET /api/queue`，统计 `status` 为 `queued` 或 `downloading` 的行数，并根据进度消息更新。等待中的行包含 `position`（队列中的 1 起始位置；完成后为 `null`）和 `user_ids`（所有等待该任务的账户；多个账户同时请求同一曲目时，共享一个任务行）。关闭代码 `4401` 表示已取消配对。

## 8. 上报播放

```http
POST /api/discover/listens

{ "track_id": "t7b2…", "play_id": "<uuid per play>", "played_at": "2026-09-27T10:00:00Z" }
```

- 每次播放上报一次，在曲目播放过半（或已播放 4 分钟）后上报，与 Web 播放器的规则一致。
- `play_id` 使重试安全（同一次播放只计一次）；`played_at` 允许应用之后上报离线时的播放记录（未来时间会按当前时间处理）。离线时先将记录加入队列，恢复联网后发送。

**当前正在播放的内容**（管理员 Activity 页面中显示，类似 Jellyfin 控制面板）与收听次数统计相互独立：

```http
POST /api/activity/playback

{ "player": "<install id>", "state": "playing", "track": { "track_id": "t7b2…", "title": "Roads", "artist": "Portishead", "album": "Dummy", "duration": 305 }, "position": 42 }
```

- 在歌曲开始、暂停/恢复（`state: "paused"`/`"playing"`）、停止时（`"stopped"`，`track` 可为 `{}`）发送；播放期间约每 30 秒发送一次。仅在线时发送，不要将这些消息排队。
- `player` 可为此安装实例中任意稳定 ID。应用在服务器中会以设备名称显示。

### 在其他设备上继续

Web 播放器的 **在此继续** 会接续同一账户另一台设备正在播放的内容，应用也可以这样做。它建立在上述上报之上；不参与此功能的应用不受任何影响。

1. **上报播放队列。** 在队列或歌曲变化时，向 `POST /api/activity/playback` 添加 `"queue": { "items": [track, …], "index": 3 }`（歌曲与 `track` 形状相同，以及正在播放的是哪一首）；心跳可以省略它，服务器会保留上一次发送的队列。最多保留 500 首，以正在播放的歌曲为中心截取。
2. **列出账户的播放器。** `GET /api/playback/sessions?player=<本安装实例的播放器 ID>` 返回最近 90 秒内上报过的播放器，最新的在前，包含 `client`（设备名称或 `Web (Firefox on Linux)`）、`track`、`paused`、`position`（歌曲现在应处的位置）和 `queue`（`{ items, index }` 或 `null`）。应用自己的条目带有 `current: true`：将其排除。资料库已知的歌曲同时带有 `track_id` 和 `file`，因此在浏览器中开始的队列可以映射到资料库 ID。
3. **在此继续。** 按 `track_id` 加载队列，跳转到 `position` 并播放，然后以 `{ "id": <该会话的 id> }` 调用 `POST /api/playback/transfer`。
4. **交接。** 当 `playback_transferred` 消息指明的 `player` 是本安装实例时，暂停播放并提示歌曲已转到 `to`。

只会列出或触及账户自己的播放器。参见 [`GET /api/playback/sessions`](api-reference.md#get-apiplaybacksessions) 和 [`POST /api/playback/transfer`](api-reference.md#post-apiplaybacktransfer)。

### 远程控制

同一账户的另一台设备（Web 播放器或应用）可以控制本安装实例的播放器，类似 Spotify Connect。它建立在上述上报和会话列表之上。

1. **执行命令。** 当 `playback_command` 消息指明的 `player` 是本安装实例时，执行其 `action`：`play`、`pause`、`next`、`previous`、`seek`（跳转到 `position` 秒）`load`（用 `queue` 替换队列，从其 `index` 处按 `position` 开始播放）或 `volume`（把播放器音量设为 `level`，0 到 1，见[音量](#volume)）。忽略指向其他播放器的消息。`from` 是发送命令的设备名称。
2. **随后立即上报。** 命令执行完毕后立刻发送 `POST /api/activity/playback`，让发送方看到新的状态。
3. **暂停时继续上报。** 停止上报的播放器会在 90 秒后从列表中消失，消失的播放器无法被控制。暂停期间每 30 秒上报一次，暂停后最多持续 30 分钟。
4. **跟踪其他播放器。** 账户的每次上报都会以 `playback_state` 消息推送给其 WebSocket：`session` 的形状与 [`GET /api/playback/sessions`](api-reference.md#get-apiplaybacksessions) 条目相同，但不含 `queue` 和 `current`；已停止的播放器发送 `{ "id", "stopped": true }`。据此更新设备列表，无需轮询。
5. **控制其他播放器。** 以 `{ "id": <该会话的 id>, "action", "position"?, "queue"?, "level"? }` 调用 `POST /api/playback/command`。

只能控制账户自己的播放器。参见 [`POST /api/playback/command`](api-reference.md#post-apiplaybackcommand)。

#### 音量

每台设备都有自己的音量；网页播放器的“设备”面板为每台设备显示一个滑块，并可从任何一台设备设置它。

1. **执行命令。** 收到 `action: "volume"` 且 `level` 为 0 到 1 的 `playback_command` 时，把本安装实例的播放器音量设为 `level`（与应用自身音量控件的设置相同，并同样保存），不影响播放。忽略超出范围的 `level`。
2. **报告自己的音量。** 在每次 `POST /api/activity/playback` 报告中加入 `"volume": <0 到 1>`，并在 `presence` 消息中也加入（[在线状态与自动分组](#synchronized-playback)）：每次宣告时，以及音量一变化（用户操作或命令导致）就立即发送。不播放任何内容的设备或静音的分组成员没有会话，其他设备正是通过 `presence` 得知它的音量。没有 `volume` 时，其他设备不会为本实例显示滑块，但仍可向它下发音量命令。
3. **音量属于自己。** 分组从不传递音量：领队的音量不会发给跟随者，跟随者也不会把自己的音量转发给领队。静音成员（`output: false`）会为将来获得声音时保留自己的音量。跟随领队（速度、跳转）绝不改变音量。关闭设备在分组中的声音（`output`）不等于音量 0。

播客剧集使用 `PUT /api/podcasts/episodes/{id}/playback` 并发送 `{ "position_seconds", "played" }`（参见 API 参考），播放期间约每 10 秒发送一次，暂停时也发送。

### 同步播放

同一账户的多台设备可以同时播放同一首歌（同一房间内稳定后目标偏差小于 30 毫秒，或分布在多个房间）。一台设备为**领队**（leader），决定节拍；其余为**跟随者**（follower），负责追赶。它建立在上述会话列表之上；不参与的应用不受影响。

1. **创建分组。** `POST /api/playback/sync`，请求体 `{ "leader": <会话 id>, "members": [<会话 id>, …] }`。`GET /api/playback/sync` 返回当前分组或 `null`；`POST /api/playback/sync/leave`（`{ "id" }`）让设备退出，`DELETE /api/playback/sync` 结束分组。每次变化都会以 `playback_sync` 帧发给该账户的 WebSocket。
2. **测量服务器时钟。** 进入分组和重连后通过 WebSocket 发送 8 个间隔 100 毫秒的 `clock_ping`，之后作为成员期间每 2 秒发送一次；本地时钟请使用单调时钟。每个 `clock_pong` 带有四个时间戳（`t0` 为原样返回，`t1` 为服务器收到时间，`t2` 为服务器应答时间；`server` 等于 `t1`，仅为旧客户端保留）；设 `t3` 为收到应答时的本地时间，则 `delay = (t3 - t0) - (t2 - t1)`，`offset = ((t1 - t0) + (t2 - t3)) / 2`。滤波：保留最近 30 个样本，丢弃 `delay` 超过最小值 3 倍的样本，取 `delay` 最小的四分之一样本的偏移中位数，并用偏移随时间的线性回归估计漂移（ppm），在两次采样之间外推。在 Wi-Fi 上共享时钟可达 1 至 3 毫秒。
3. **领队。** 每次播放、暂停、跳转、换歌时发送 `sync_state`，播放期间每秒一次（`position` 为秒，`at` 为服务器时间毫秒；可选 `out: true` 表示 `at` 是 `position` 的声音从扬声器发出的时刻，而不是解码时刻，此时跟随者不要再减去 `latency`；跟随者在比较前先对最近 4 次误差取中位数）。领队不做自我校正。只有领队自己的套接字发送的 `sync_state` 才会被转发，因此参与同步的应用必须用 `client_id` = 自己的播放器 id（其上报中的 `player`）打开套接字。
4. **跟随者。** 收到 `sync_state` 后，若歌曲不同则先加载，再按 `expected = position + (serverNow - at) / 1000 + (latencySelf - latencyLeader) + userOffset` 对齐：误差超过 0.25 秒则跳转到 `expected + 0.15`；0.015 到 0.25 秒之间调整播放速度 `1 - clamp(err / 2, -0.05, 0.05)`（保持音高）；否则正常速度。
5. **接任。** 领队停止、退出或消失时，其后的第一个成员成为领队，`playback_sync` 帧带有 `handover`（`from`、`queue`、`state`、`reason`）；新领队加载其中完整的队列，从 `state` 推算的位置继续播放（若已在播放该歌曲则不打断声音，只替换队列），并开始发送 `sync_state`，因此歌曲结束后会接着播放队列中的下一首。`reason` 为 `gone`（领队停止或消失）、`leave`，或用户的选择：`output`（“在此播放”/“在那里播放”转移了声音）、`claim`、`take`；仅 `gone` 时显示“已接任”提示；若本设备自己开始了歌曲来请求领队（`take`、`claim`），保留这首歌而不是 handover 的队列。若 4 秒内没有 `sync_state`，该成员调用 `POST /api/playback/sync/lead`（领队仍在时返回 `409`）。
6. **被触碰的设备当领队。** 在跟随者上，用户的播放、暂停、跳转、上一首、下一首不在本地执行，而是用 `POST /api/playback/command`（`play`、`pause`、`seek` 附 `position`、`next`、`previous`）发给领队，效果通过 `sync_state` 回到所有设备；跟随者收到的 `playback_command` 同样转发给领队。用户在跟随者上开始另一首歌或另一个队列时，先在本地播放，再调用 `POST /api/playback/sync/lead`，请求体 `{ "id": <自己的会话 id>, "take": true }`：立即授予领队（`200`，无需等待静默，`playback_sync` 帧的 `handover` 带有 `reason: "take"`：歌曲是本设备自己开始的，忽略其队列），原领队仍是成员并变为跟随者，本设备开始发送 `sync_state`。
7. **组内的上报。** 组内设备在歌曲结束、播放器清空或换歌时不得发送 `stopped` 上报，只有应用或页面真正关闭时才发送。服务器在跟随者 `stopped` 后仍保留其成员身份（用 `/leave` 退出，或 90 秒无任何上报后移除）；领队上报 `stopped` 后有 5 秒宽限期，期间再次上报 `playing` 或 `paused` 就不会交接。领队的队列播完时，组仍然保留，所有设备暂停；任一成员开始播放新歌即重新同步（第 6 步）。

8. **在线状态与自动分组。** 要让设备无需任何按钮就与账户的其他设备相连，请在套接字（以 `client_id` = 自己的播放器 id 打开；之后的 `presence` 帧会为每台设备给出 `label`，即账户会话中显示的设备名称，取自握手时的 User-Agent 或已配对设备的名称，可用来代替笼统的“已连接设备”）上声明在线状态：套接字打开时、用户更改“自动同步”开关时，以及每 30 秒发送 `{ "type": "presence", "auto_sync": true }`。声明过的设备才会参与**自动分组**：账户的某台设备开始播放而另一台设备在线时，服务器会建组并发送 `playback_sync` 帧（见 [`presence`](api-reference.md#ws-apiws)）。不声明在线状态的应用不会被加入自动分组。被加入但未在播放的设备会在下一个 `sync_state` 到来时加载领队的歌曲并播放；如果系统拒绝在没有用户操作时启动音频，应显示“加入同步”提示，由用户点按启动。用户关闭开关时，发送 `auto_sync: false` 的 `presence` 并调用 `/leave`。`presence` 中也要带上 `volume`（见[音量](#volume)）。网页播放器还可在 `presence` 中发送 `name`(用户为设备起的名称,最多 40 个字符),并在播放上报和指令中发送 `device_name`;已配对的应用保留其设备名称。
9. **谁出声。** 每个成员都有 `output`。`output: false` 的成员照常跟随（对齐、显示、可被控制），但不播放：**不加载任何音频，不下载任何内容**。它以遥控方式显示共同播放（歌曲、封面、根据最近一次 `sync_state` 和服务器时钟推算的位置、播放或暂停），用户的按钮照常发给领队。添加设备时服务器会再次发送领队最近一次的 `sync_state`，因此加入已暂停分组的设备也有内容可显示。`POST /api/playback/sync/output`（`{ "ids": [<成员 id>, …] }` 或 `{ "ids": "all" }`）决定谁出声：“在此播放”是自己的 id，“在那里播放”是另一台设备的 id，“在所有设备上播放”是 `"all"`。获得声音的静音成员加载领队的歌曲，跳到预期位置并播放（需一到两秒）；若系统拒绝启动音频，则请求一次点按（“点按即可在此收听”）。在成员上开始另一首歌或另一个队列不再是接管：静音设备不加载它，而是作为 `load` 命令（`POST /api/playback/command`，带 `queue` 和 `position`）发给领队，让音乐在出声的设备上继续。如果领队已暂停超过 10 分钟（或已消失），先调用 `POST /api/playback/sync/lead`，请求体 `{ "id": <自己的 id>, "claim": true }`：本设备成为领队且是唯一出声的设备（`409`：照常把命令发给领队）。

详见 [`POST /api/playback/sync`](api-reference.md#post-apiplaybacksync) 以及 [`WS /api/ws`](api-reference.md#ws-apiws) 的消息帧。

## 错误处理摘要

| 状态码 | 含义 |
|--------|---------|
| `401` | 凭据缺失、无效或已撤销；重新配对（或登录）。 |
| `403` | 已登录，但该操作需要在网页上由管理员执行。 |
| `404` | 未知曲目 ID 或文件缺失；重新同步。 |
| `429` | 请求受限（配对）；等待 `Retry-After` 秒。 |
| `499` | 客户端断开连接后服务器停止转码（通常不会遇到）。 |
| `501` | 请求转码但服务器没有 ffmpeg；使用 `format=original`。 |

## 仅媒体库策略

`GET /api/server/info` 可选包含布尔值 `library_only`（默认 `false`）。当前客户端应按配对服务器记住该值，并在收到 `music_policy_changed` 后刷新服务器信息。值为 `true` 时，使用媒体库搜索和本地文件标识，隐藏外部搜索结果、预览、预取和串流，并移除仅串流队列项。服务器会对外部音乐端点返回 HTTP `409`。参见[仅媒体库模式](features/library-only.md)。

## 音乐回收站（管理员）

启用[音乐回收站](features/music-trash.md)后，管理员设备可以将歌曲移入回收站、恢复歌曲，并重新下载已过期的歌曲；所用端点与 Web 应用相同，均位于 `/api/v1/library/trash` 下（参见 [API 参考中的音乐回收站](api-reference.md#music-trash)）：

- 每次配对时调用 `GET /api/v1/library/trash/capabilities`；账户可能发生变化时也应重新查询。只有 `can_manage` 为 `true` 时才显示回收站；返回 `404`（旧版服务器）或任何错误均视为功能关闭。服务器会重新校验每个请求：若返回 `403`（`admin_required`），说明账户不再是管理员，应隐藏回收站。
- 移动操作分三步：使用 `{ "track_ids": [...] }`（媒体库 ID，最多 200 个）调用 `POST …/preview`；之后每秒左右轮询 `GET …/preview/{request_id}`，直到 `state` 为 `ready`；向用户展示 `items`（标题、格式、路径）并请求确认，随后使用其中的 `confirmation` 调用 `POST …/confirm`（有效期 10 分钟）。确认响应先于实际移动操作返回，因此歌曲应显示为等待处理，而不是已删除。
- 确认移入回收站的歌曲会以已删除 ID 的形式从媒体库消息流移除（出现在 `GET /api/v1/library` 的 `deleted` 中）；恢复的歌曲会以**相同的 `id`** 返回，因此以 ID 为键的喜欢记录、播放列表、队列条目和离线文件仍能关联到该歌曲。在本次会话首次成功同步之前，不要删除用户队列或离线文件；只有同步明确确认 ID 消失时才视为已移除。
- 对 `409` 响应中的 `detail.code` 显示相应提示（代码列表见 API 参考）；未知代码按“操作未完成，未删除任何内容”处理。

## 编辑媒体库元数据

已登录用户和已配对设备可以编辑共享媒体库中可见曲目的标签。单曲编辑使用 `PATCH /api/v1/tracks/{track_id}/metadata`，请求体例如 `{"changes": {"title": "新标题"}, "revision": "..."}`；批量编辑使用 `PATCH /api/v1/tracks/metadata/batch`，请求体例如 `{"track_ids": ["id1", "id2"], "changes": {"album": "新专辑名"}}`。

曲目数据中的 `revision` 可用于检测过期编辑：单曲请求直接提供该值，批量请求通过以曲目 ID 为键的 `revisions` 对象提供；不匹配时返回 409。版本字段可省略。批量请求最多接受 500 个不同的 ID，返回 `results` 数组，逐项包含 `id`、`ok`，失败时还包含 `status` 和 `error`。批量操作尽力执行，部分失败不会回滚成功的编辑。单曲编辑返回结果或 HTTP 错误；未知或不可访问的曲目返回 404，无效请求返回 422。

可编辑字段为 `title`、`artist`、`album`、`album_artist`、`track_number`（1–9999 的整数）、`release_date`、`genre`、`explicit` 和 `compilation`（后两项为布尔值）。省略字段保持不变，`null` 清除标签。不支持的格式或文件系统错误会逐曲目报告。成功编辑后服务器会更新媒体库变更流；客户端应重新同步并根据返回的曲目重新分组专辑。编辑标签不会重命名文件，并保留内嵌封面及其他无关标签。

### 可选的直播电台

管理员会话及其已配对设备可以调用 `GET /api/v1/radio`。未启用电台的服务器返回 404。响应包含 `online`、`title`、`artist`、`cover_id`、`track_id`、`track_started_at`（Unix 秒）和 `transition_wait_ms`（距离该曲目到达不间断收听者的剩余时间）。请使用本地播放时钟，以免播放卡顿时元数据跑在音频之前。缺少计时字段时可立即显示。

`POST /api/v1/radio/wake`（请求头 `X-Downtify-Radio: 1`）会在播放前准备好已启用的电台。`GET /api/v1/radio/stream` 提供 MP3 直播流，`GET /api/v1/radio/cover/{cover_id}` 在有封面时返回需要认证的封面图片。
