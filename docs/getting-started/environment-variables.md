---
icon: lucide/settings
---

# Environment Variables

All environment variables are optional. Downtify works out of the box without any of them.

## Core

| Variable | Default | Description |
|----------|---------|-------------|
| `DOWNTIFY_PORT` | _(unset)_ | Port the server listens on (inside the container). Unset: the port chosen in **Settings → Server → Port**, else `8000`. Set, it wins and the Settings field is locked. Change the left side of the port mapping to expose a different host port. See [Changing the port](../features/server.md#changing-the-port). |
| `DOWNLOAD_DIR` | `/downloads` | Directory where audio files are saved. Override if you mount your library at a custom path. |
| `HOST` | `0.0.0.0` | Bind address for the web server. |
| `DOWNTIFY_LOG_LEVEL` | `info` | Application log level (`debug`, `info`, `warning`, …). |
| `TZ` | `UTC` | Local timezone (IANA name, e.g. `America/Sao_Paulo`), used to interpret `DOWNTIFY_MONITOR_SYNC_TIME` below. |

## Database

By default Downtify keeps its data in SQLite files under `DATABASE_DIR`. Set `DATABASE_URL` to use PostgreSQL instead, or give the connection in parts (`POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`), each of which, like `DATABASE_URL`, can also be read from a file with its `_FILE` variant for Docker or Podman secrets; the [Database](../database.md) page covers setup, these variables, migrations and what is stored where.

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | _(unset)_ | PostgreSQL connection URL, `postgresql://user:password@host:5432/dbname` (`postgres://` works too). Unset: SQLite. Set: the stores that would otherwise be SQLite files (library, monitor, accounts, activity, doctor) use PostgreSQL. A value with any other scheme is rejected. The URL is never echoed in error messages. |
| `DB_POOL_MIN` | `2` | Connections the PostgreSQL pool keeps open. Must be `0` or more. |
| `DB_POOL_MAX` | `20` | Most connections the PostgreSQL pool opens. Must be at least `1` and at least `DB_POOL_MIN`. |
| `DB_POOL_TIMEOUT` | `10` | Seconds a request waits for a free connection before it fails. |
| `DB_SEARCH_PATH` | _(unset)_ | PostgreSQL schema to use, for a database shared with other applications. A plain identifier only: letters, digits and underscores, not starting with a digit. Unset: the server's default (`public`). |
| `DATABASE_DIR` | `/data` | Directory for settings, caches and the SQLite files. It is still used with PostgreSQL, for everything that isn't a database table. |
| `YTDLP_DIR` | `DATABASE_DIR/ytdlp` | Where yt-dlp downloads, converts and tags songs from YouTube and SoundCloud, outside the music folder. `in-progress/` holds unfinished downloads (removed when one fails, and at start-up); a finished song moves through `completed/` into the library. Navidrome never sees a half-done file. Keep it on the same disk as `DOWNLOAD_DIR` and the move is instant; on another disk the song is copied, then renamed into place. |
| `POSTGRES_PASSWORD` | `downtify` | In the repository's `docker-compose.yml`: the password of the `downtify` user in the bundled `postgres` service, which `DATABASE_URL` uses too. Put it in a `.env` file next to the Compose file before the first start. PostgreSQL applies it only when it creates its data volume, so changing it later doesn't change an existing database's password. The server itself only reads it when `POSTGRES_HOST` is set too. |

```yaml
environment:
  - DATABASE_URL=postgresql://downtify:change-me@postgres:5432/downtify
```

## Playlist Monitor

| Variable | Default | Description |
|----------|---------|-------------|
| `DOWNTIFY_MONITOR_SYNC_TIME` | _(unset)_ | Time of day (24h `HH:MM`, local to `TZ` above) at which [Playlist Monitor](../features/playlist-monitor.md#choosing-a-daily-sync-time) syncs with a daily-or-longer interval (every day, week, 2 weeks, month) should run. Leave unset to sync exactly one interval after the previous check, whatever time that lands on. |

```yaml
environment:
  - TZ=America/Sao_Paulo
  - DOWNTIFY_MONITOR_SYNC_TIME=03:00
```

## Mobile apps and sign-in

See [Mobile Apps](../features/mobile-apps.md) and [Users & Sign-in](../features/users.md). Signing in is required unless `DOWNTIFY_DISABLE_AUTH` is `true`; `DOWNTIFY_REQUIRE_SIGN_IN` from earlier versions is no longer used (a warning is logged while it's set).

| Variable | Default | Description |
|----------|---------|-------------|
| `DOWNTIFY_DISABLE_AUTH` | `false` | `true` turns accounts off: nobody signs in, and whoever reaches the server uses it as the admin. The sign-in page, the sign-out buttons, **Settings → Users** and the account part of **Settings → General** disappear. Paired apps keep working. Set it back to `false` (or remove it) and sign-in is required again, with the accounts as they were. See [Users & Sign-in](../features/users.md#turning-accounts-off). |
| `DOWNTIFY_DISABLE_LOCAL_LOGIN` | `false` | `true` disables username/password login in the web UI and `POST /api/auth/token`. OIDC and app pairing remain available; current sessions and device tokens are not revoked. Requires all three OIDC credentials below. |
| `DOWNTIFY_OIDC_ISSUER` | _(unset)_ | The exact OIDC issuer URL. Enables OIDC when used with client ID and secret. |
| `DOWNTIFY_OIDC_CLIENT_ID` | _(unset)_ | OIDC confidential client ID. |
| `DOWNTIFY_OIDC_CLIENT_SECRET` | _(unset)_ | OIDC confidential client secret. |
| `DOWNTIFY_OIDC_REDIRECT_URI` | _(derived)_ | Public callback URL registered with the identity provider, normally `https://music.example.com/api/auth/oidc/callback`. Set explicitly behind a reverse proxy if needed. |
| `DOWNTIFY_OIDC_SCOPES` | `openid profile email` | Space-separated OIDC scopes. |
| `DOWNTIFY_OIDC_USERNAME_CLAIM` | `preferred_username` | Claim used for new account names, falling back to `email` and then `sub`. |
| `DOWNTIFY_OIDC_GROUPS_CLAIM` | `groups` | Claim containing group names; dotted paths are supported. |
| `DOWNTIFY_OIDC_ALLOWED_GROUPS` | _(empty)_ | Comma-separated group allowlist; unset means any authenticated provider identity may sign in. |
| `DOWNTIFY_OIDC_ADMIN_GROUPS` | _(empty)_ | Comma-separated groups mapped to Downtify admins. Other OIDC users are normal users. |
| `DOWNTIFY_TRUSTED_PROXIES` | _(unset)_ | Comma-separated addresses or networks of your reverse proxy (e.g. `172.18.0.0/16,10.0.0.5`). Only requests from these have their `X-Forwarded-For`, `X-Forwarded-Proto` and `X-Forwarded-Host` headers believed — for the client address that sign-in and pairing attempts are rate-limited by, the secure flag on the sign-in cookie, and the same-site check. Unset: those headers are ignored. |
| `DOWNTIFY_DISCOVERY` | `true` | `false` stops announcing the server on the local network (mDNS, `_downtify._tcp`), which the apps use to list it under *Found on this network*. In Docker's bridge network the announcement doesn't reach the LAN anyway — see [Docker Compose](docker-compose.md#finding-the-server-from-the-apps). |
| `DOWNTIFY_TRANSCODE_CACHE_MB` | `2048` | Largest size, in MB, the cache of transcoded copies (`/data/transcode_cache`) is kept under; least recently played copies go first. |
| `DOWNTIFY_TRANSCODE_CONCURRENCY` | `2` | How many songs are transcoded at once for the apps' smaller streaming qualities. |
| `DOWNTIFY_STREAM_CACHE_MB` | `1024` | Largest size, in MB, the cache of streamed audio (`/data/stream_cache`) is kept under; least recently played copies go first. Streaming through the server is what plays undownloaded tracks where the browser itself can't reach YouTube. |
| `DOWNTIFY_STREAM_CONCURRENCY` | `2` | How many stream downloads may run at once, including already-running downloads whose callers were cancelled. These finish into the cache before releasing their slot; a queued download with no remaining callers is cancelled. |

OIDC is optional. Configure the issuer, client ID and secret together; partial configuration prevents startup. The provider must allow the callback URL `https://<your-public-host>/api/auth/oidc/callback`. See [OpenID Connect](../features/users.md#openid-connect) for account linking, group mapping and a full explanation of local login options.

## Music trash

See [Music Trash](../features/music-trash.md). Off unless one of these is set.

| Variable | Default | Description |
|----------|---------|-------------|
| `DOWNTIFY_TRASH` | `false` | `true` turns the music trash on for the downloads folder: removing songs moves them to a trash kept for 30 days, and Downtify itself moves the files. While it's on, only admins remove songs. |
| `DOWNTIFY_TRASH_CONFIG` | _(unset)_ | Path, inside the container, of a JSON file listing the folders the trash covers and where its worker runs (`embedded` or `external`). Wins over `DOWNTIFY_TRASH`. A file that can't be read stops the server at start. See [The configuration file](../features/music-trash.md#the-configuration-file). |

## Metrics

See [Metrics](../features/metrics.md). Off unless `DOWNTIFY_METRICS` is set.

| Variable | Default | Description |
|----------|---------|-------------|
| `DOWNTIFY_METRICS` | `false` | `true` serves numbers about downloads, the queue, the library and the web server at `/metrics`, in the Prometheus text format, for Prometheus and Grafana. |
| `DOWNTIFY_METRICS_TOKEN` | _(unset)_ | When set, `/metrics` answers only requests that send it as `Authorization: Bearer <token>`. Without it, anyone who reaches Downtify's port can read the page. |

## Health check

The image has a built-in [Docker `HEALTHCHECK`](https://docs.docker.com/reference/dockerfile/#healthcheck) — no custom `--health-cmd` needed. It polls `GET /api/health` on the container's own port every 30 seconds (5 second timeout, 20 second start-up grace period, 3 retries before the container is marked unhealthy). `docker ps` and `docker inspect` show the result, and tools like Compose's `condition: service_healthy` or Watchtower can act on it. With PostgreSQL, the check also fails while the database can't be reached (`503`, see [`GET /api/health`](../api-reference.md#get-apihealth)).

| Variable | Default | Description |
|----------|---------|-------------|
| `DOWNTIFY_HEALTHCHECK` | `1` | Set to `0` to disable the built-in check — it then always reports healthy without contacting the server. Use this if an external/orchestrator-level check (e.g. a Kubernetes liveness probe) should be the only one deciding container health. |

```yaml
environment:
  - DOWNTIFY_HEALTHCHECK=0
```

## Anti-bot / YouTube

YouTube periodically challenges automated downloaders. These variables give you escape hatches when the defaults stop working.

| Variable | Default | Description |
|----------|---------|-------------|
| `DOWNTIFY_FORCE_IPV4` | _(unset)_ | Set to `1` to force yt-dlp to use IPv4 only. Useful when your host has a broken or rate-limited IPv6 address. |
| `DOWNTIFY_YT_PLAYER_CLIENTS` | `tv_samsung,visionos,ios,android,web_embedded,mweb,web,tv` | Comma-separated list of yt-dlp player clients to try, in order. Downtify's default list already favours clients that work without a JavaScript runtime. Override this only if you know a specific client is being blocked. |
| `DOWNTIFY_YT_PO_TOKEN` | _(unset)_ | Comma-separated Proof-of-Origin tokens for yt-dlp, each in the form `<client>.<context>+<token>` (e.g. `mweb.gvs+ABC123`). Required only if YouTube starts demanding PO Tokens for the clients you're using. |
| `DOWNTIFY_COOKIES_FILE` | _(unset)_ | Path to a Netscape-format `cookies.txt` **inside the container**. Lets yt-dlp authenticate as a real browser session — needed for explicit/age-restricted tracks and whenever YouTube enforces a login wall. Takes precedence over a file uploaded in the web UI, and makes that UI section read-only. See [YouTube Cookies](../features/youtube-cookies.md). |
| `DOWNTIFY_COOKIES_REFRESH_MINUTES` | `15` | How often the cookie keep-alive rotates and saves the YouTube session cookies, in minutes (`5`–`1440`). `0` turns it off. It refreshes the uploaded file or the `DOWNTIFY_COOKIES_FILE` one (when that file is writable). See [Keeping them working](../features/youtube-cookies.md#keeping-them-working). |
| `DOWNTIFY_COOKIES_FROM_BROWSER` | _(unset)_ | Browser name to extract cookies from (e.g. `chrome`, `firefox`). Requires the browser's cookie store to be accessible inside the container, so it's rarely usable in Docker. |

::: tip You probably don't need these
You can upload a `cookies.txt` straight from **Settings → YouTube cookies** in the web UI. It's stored in `/data` (so it survives container updates), needs no bind mount or container path, and works the same on Windows, macOS and Linux. The variables above stay supported for deployments that prefer to manage the file themselves.
:::

## Example: Docker Compose with anti-bot settings

```yaml
services:
  downtify:
    image: ghcr.io/henriquesebastiao/downtify:latest
    ports:
      - '8000:8000'
    volumes:
      - ./downloads:/downloads
      - downtify_data:/data
      - ./cookies.txt:/cookies.txt
    environment:
      - DOWNTIFY_FORCE_IPV4=1
      - DOWNTIFY_COOKIES_FILE=/cookies.txt
    restart: unless-stopped
```

## Getting a cookies.txt

Use a browser extension such as [Get cookies.txt LOCALLY](https://chrome.google.com/webstore/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc) (Chrome) or [cookies.txt](https://addons.mozilla.org/en-US/firefox/addon/cookies-txt/) (Firefox). Export from `youtube.com` in a private window logged into a real Google account (then close the window, so the browser doesn't rotate the cookies away), then either upload it in **Settings → YouTube cookies** or mount it into the container as shown above.

See [YouTube Cookies](../features/youtube-cookies.md) for the full walkthrough, and [Troubleshooting](../troubleshooting.md) when downloads still fail.

::: warning
Keep your `cookies.txt` private — it contains session tokens that grant access to your Google account.
:::
