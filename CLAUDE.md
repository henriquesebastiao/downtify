# CLAUDE.md

Guidance for Claude Code when working in this repository. Read before editing.

## What Downtify is

Self-hosted Spotify downloader. Resolves track/album/playlist metadata from the public `open.spotify.com/embed` endpoints (no Spotify Premium / Web API key needed), then pulls audio from YouTube via `yt-dlp`, transcodes with `ffmpeg`, and embeds cover art + ID3/Vorbis/MP4 metadata via `mutagen`. Ships a FastAPI backend + Vue 3 SPA, distributed as a Docker image.

Entry point: `main.py` → `downtify/cli.py` (CLI flag `web` boots the FastAPI app from `downtify/web/app.py` on `DOWNTIFY_PORT`, default `8000`).

## Stack

- **Backend**: Python 3.10–3.15 (Docker image pins 3.15), FastAPI, Uvicorn, `loguru`, `yt-dlp`, `mutagen`, `requests`, `ytmusicapi`.
- **Frontend**: Vue 3 + Vue Router, Tailwind CSS v4 (design tokens in `frontend/src/styles/tokens.css`, shared with the docs site; motion in `styles/motion.css`), VueUse, Vite, Vitest.
- **Packaging**: `uv` (lockfile is `uv.lock`; `requirements.txt` is exported for Docker only — do **not** hand-edit).
- **Container**: Alpine + `ffmpeg` + `tini` + `su-exec` (UID/GID/UMASK env-controlled).
- **CI**: GitHub Actions (`build.yml`, `test.yml`, `docs.yml`, `codeflash.yaml`).
- **Docs**: VitePress with a custom Tailwind theme, its own npm package in `docs/` (`make doc`, `make doc-build`).

## Layout

```
main.py                # Thin launcher: `from downtify.cli import run`
downtify/
  cli.py               # Command line (web | auth-reset | db-migrate), uvicorn server, restart loop
  core/                # Infrastructure: db/ (SQLite + PostgreSQL, migrations), paths (env dirs), log, proxy, telemetry, backups, port/identity
  auth/                # Sign-in, sessions, pairing, users, OIDC, activity log, traffic, storage quotas
  metadata/            # Spotify (embed + anonymous token), Deezer, iTunes, Apple Music, MusicBrainz, ISRC, AcoustID
  sources/             # Audio sources: providers (YouTube/yt-music/SoundCloud search + scoring), slskd, Deemix, ytdlp/ (boot, cookies, health, self-update)
  downloads/           # Downloader (yt-dlp wrapper), queue, policy, naming, disk guard, provenance, download log
  tagging/             # Tags, cover art, lyrics (+ cache), ReplayGain, loudness, explicit mark
  library/             # Catalog/listings, paths + caches, visibility, owners, sync feed, trash, usage, delete, external folders
  playlists/           # M3U, manual playlists, batches, catalog, shares, hidden songs, likes, saved links
  monitor/             # Playlist Monitor (core.py: watcher + PlaylistMonitorDB), artist watches, watch stats/history
  discovery/           # Discover, artist profiles/photos, buy links
  player/              # Streaming, transcoding, podcasts, play history + Stats page numbers
  upgrade/             # Library upgrade (runner.py), audio replacement, low bitrate, format conversion, Deemix upgrade
  doctor/              # The Doctor (core.py) and its AI helper
  integrations/        # Navidrome, Aurral, Discord, notifications, Spotify companion (+ browser extension)
  subsonic/            # Subsonic/OpenSubsonic API: protocol (XML/JSON), app passwords, library index + views, stars/queue store
  services/            # Application services: runtime state (state.py), settings, access/ownership, downloads, batches, usage...
  web/                 # HTTP layer only: app.py (build_app), routers.py, routes/ (one router per area), deps, static, etag
frontend/              # Vue SPA (built into frontend/dist, served by FastAPI)
docs/                  # Documentation: Markdown pages + VitePress site (docs/.vitepress)
tests/                 # pytest suite (Python) + Vitest under frontend/ and docs/.vitepress/tests
docker/                # Compose volumes (downloads/, data/, slskd/)
```

Dependencies point one way: `web` → `services` → domain packages → `core` (which imports nothing else from `downtify`). A route only parses the request, calls a service or domain function and shapes the answer; rules live below `web/`. Domain packages may use each other but never `services` or `web` — known exceptions are the Doctor's AI helper (`doctor/ai*.py`, calls Doctor routes as tools), `integrations/aurral.py` (reads `services.settings`) and services that act for a request (read the principal through `web.deps`). Read the env dirs as `paths.DOWNLOAD_DIR` (module attribute, so tests can monkeypatch them). The full guide is in `CONTRIBUTING.md` → *Code organization*; keep the two in sync.

## Development workflow

```bash
make run        # uv run python main.py web   (dev backend on :8000)
make test       # frontend + docs Vitest, then pytest -x -s -v
make format     # ruff format + ruff --fix + prettier (frontend/src, docs/.vitepress)
make lint       # ruff check + prettier --check
make export     # regenerate requirements.txt from uv.lock (Docker build input)
make up / down  # docker compose
make doc        # docs dev server (VitePress, hot reload)
make doc-build  # production docs build into docs/.vitepress/dist
```

Frontend dev: `npm --prefix frontend run dev` (Vite). The backend serves `frontend/dist` in production; during dev the SPA proxies API calls.

Version bump: `make version 2.7.1` — runs `version.sh`, rebuilds the frontend, formats. Keep `pyproject.toml`, `downtify/__init__.py`, `frontend/package.json`, `Makefile`, and `Dockerfile` labels in sync (the script handles this).

## Coding standards

- Ruff is the single source of truth. `line-length = 79`, single quotes, `preview = true`, rules `I, F, E, W, PL, PT`. Per-file ignores already exist for `downloader.py`, `downtify/*.py` (which matches every module under `downtify/`), and `tests/*.py` — **don't widen them**, fix the code instead.
- Type hints required on public functions and any new code. Use `from __future__ import annotations` (existing convention).
- Logging: use `loguru` (`from loguru import logger`). Stdlib `logging` is intercepted in `downtify/core/log.py:InterceptHandler` — do not reconfigure it.
- Keep the existing API surface stable. The Vue frontend depends on the exact endpoint shapes documented in the `downtify/web/routes/__init__.py` package docstring. Add new endpoints rather than renaming.
- No new top-level dependencies without a clear need — `yt-dlp`, `mutagen`, `ytmusicapi`, `fastapi`, `loguru` cover the vast majority of cases.

## Motion, skeletons and lazy loading (web UI)

Every screen of the SPA follows one motion system: `frontend/src/styles/motion.css` (transitions, skeletons, loaders), with its tokens in `styles/tokens.css`. It was designed with the `design-motion-principles` skill, weighted **Jakub Krehel first** (subtle production polish) and **Emil Kowalski second** (restraint for what happens all day); Jhey Tompkins only for delighters (Now playing, empty states). Every new or changed screen keeps to it — load that skill when designing new motion, and extend `motion.css` rather than writing one-off animations.

- **Tokens, never literals.** Durations `--dur-instant|fast|base|slow|sheet` (100/150/200/300/420 ms; smaller and more frequent = faster); easings `ease-out-soft` (arriving), `ease-in-soft` (leaving), `ease-in-out-soft` (changing on screen), `ease-drawer` (sheets). In templates: `duration-(--dur-base) ease-out-soft`. Never bare `ease` / `ease-in-out`, `transition-all`, or a hand-typed duration.
- **Only `opacity`, `transform` / `translate` / `scale`, `filter` and `clip-path` move.** Never `width`, `height`, `top`, `left` or margins: a bar is full width and slid with `translateX` (`UiProgress`), a sliding pill is a `clip-path` (`UiSegmented`), a tab underline is translate + scaleX (`UiTabs`), a knob is `translate-x` (`UiSwitch`). Known exceptions: the sidebar collapse (`SideNav`) and the Finder's columns.
- **Enter vs exit.** Enter = opacity + a small lift, plus a 2–4 px blur that sharpens on small floating surfaces (dialogs, toasts, icon swaps). Exit is one duration step faster, smaller, `ease-in-soft`. Never start from `scale(0)` (0.95 at least). No blur on whole pages, big grids, or frosted-glass bars (a filter on an ancestor switches their `backdrop-blur` off).
- **Frequency gate.** Route changes, menus, tabs, rows and play/pause are fast or instant; what opens from the keyboard doesn't animate at all (`ShortcutsDialog`); hover lifts only under `@media (hover: hover)`. No looping attention-seekers (pulsing dots, breathing buttons, `animate-pulse`): the only loops are loading indicators (skeleton sheen, spinner, indeterminate bar).
- **Reduced motion is not optional.** The global rule in `tokens.css` ends every animation and transition at once; a loop gets a still version in `motion.css`'s reduced-motion block; a `<Transition>` whose children animate while its root doesn't takes `:duration="useMotionDuration(enter, leave)"` (`lib/motion.js`), which is 0 under reduced motion.
- **Ready-made transitions** (`<Transition name="…">`): `page` (routes), `modal` with `.modal-backdrop` + `.modal-panel` (`.modal-sheet` = bottom sheet on phones, `.modal-edge` = always a sheet) — build overlays on `UiModal` / `UiDialog`, not new ones; `menu` (popovers, `transform-origin` from `popoverOrigin`), `toast`, `float-bar` (mini player, selection bar), `now-playing`, `list` (short `<TransitionGroup>`s), `swap` (icon/state swaps, `mode="out-in"`), `text-swap` (a title replaced by another), `collapse`, `reveal` (skeleton → content). Utilities: `press transition-press` on every button (scale 0.97 while pressed — `UiButton` / `UiIconButton` have it), `animate-rise` (a section arriving with its page), `animate-reveal` (content that just loaded, where a `reveal` Transition doesn't fit), `animate-materialize`.
- **Every loading state is a skeleton shaped like what is coming** — never a blank area, a bare "Loading…" line, or the empty state ("No songs yet", "0 people", "never scanned") shown before the answer is known. Use `UiSkeleton` (one block; `glass` on Now playing), `UiSkeletonRows` (list rows: cover, one or two lines, an action; `label` for screen readers), `UiPanelSkeleton` (settings groups, cards), `PageSkeleton` (a whole page), `DetailState` (album/artist/playlist/show pages). Skeletons hold themselves back 120 ms, so a quick answer never flashes one. Keep a "loaded" flag apart from "empty" (`queueSynced` in `model/download.js`, `loaded` in the settings sections). Put the skeleton branch and the content branch in one `<Transition name="reveal">` (single-root branches): the content rises in only when it replaces a skeleton, not when it was already there.
- **Progress.** `UiProgress` for bars (determinate or `indeterminate`), `UiButton :loading` for actions (its icon turns into the spinner), `RouteProgress` (automatic) while a page's code loads.
- **Lazy loading.** Routes stay `() => import()` in `router/index.js`; the most used are fetched ahead when idle (`PREFETCHED_ROUTES` in `AppShell.vue`, `lib/prefetch.js`, off on Save-Data / 2G). Heavy parts only some visits need are `lazyComponent(() => import(...))` (`components/ui/lazy.js`, a skeleton meanwhile): the larger settings sections; Now playing is mounted on first open. Only English ships in the main bundle — every other language is its own chunk fetched by `i18n/index.js` (`setLocale` returns a promise, `await` it in tests; `main.js` mounts after `localeReady`). Add a language to `AVAILABLE_LOCALES` only; never import a locale file statically. Images go through `CoverArt` (native lazy loading, held back while scrolling past, fades in once decoded).

## Domain gotchas (do not rediscover these)

- **Spotify embed schema**: playlist tracks expose `subtitle` (joined artist string), **not** an `artists` list, and have **no per-track cover** — fall back to the playlist cover. See `downtify/metadata/spotify.py`.
- **Playlist size cap**: the embed endpoint caps at ~50–100 tracks. Full playlists require the anonymous token + `api.spotify.com` pagination path already implemented in `spotify.py`. Don't replace it with the embed-only path.
- **yt-dlp anti-bot**: defaults use `player_client=tv,mweb` plus cookies / IPv4 env knobs. If YouTube returns "Sign in to confirm" errors, tune these in `downloader.py` rather than switching extractors.
- **Lyrics**: `lrclib` and `netease` are wired end-to-end and tried in the user's order (`lyrics_providers`), with per-song misses cached in `downtify/tagging/lyrics_cache.py`. `genius` / `musixmatch` / `azlyrics` are accepted in saved settings but never fetch anything (AZLyrics forbids third-party use, Musixmatch needs credentials, Genius' robots.txt disallows its search endpoint) — do not claim they work in docs.
- **Shared library / hiding**: every account sees every downloaded song; `track_owners` (who downloaded it) now only decides who may delete — never what is listed. Admins hide songs/albums/artists from non-admins with rules in `downtify/library/visibility.py` (a blacklist: nothing hidden = no work per request). `services.access.allowed_entry_keys` returns `None` for admins and while nothing is hidden, otherwise the content keys *not* hidden; every consumer (`/tracks`, `/list`, album/artist indexes, summary, mobile sync, archive) goes through it, so new listing endpoints must too. Rules match like the Library groups (artist = `album_artist_of`, album = artist + title, casefolded; track = content key *and* path) and follow a rewritten or deleted file via `services.ownership.rekey_file_owners` / `drop_file_owners` — call them from any new flow that rewrites or removes a file. Hiding/showing must `library.sync.touch` the rows whose visibility flipped (the apps learn from the feed). It is a listing control, not access control: `/downloads` and streaming by path are not gated. With **Each user has their own library** on (`per_user_library`), `allowed_entry_keys` and `entries_for_request` also narrow a non-admin to `own_entry_test`: files they own in `track_owners` plus the files of playlists they may open (so a shared playlist keeps its songs).
- **Library upgrade**: `downtify/upgrade/runner.py` scans the library and repairs artwork / lyrics / tags in place. It rewrites a verified working copy (`<name>.downtify-upgrade.<ext>`, skipped by the library scan via `library.catalog.UPGRADE_STAGING_MARKER`) and keeps the original mtime. Audio is deliberately never replaced by an upgrade — replacing it is `downtify/upgrade/audio_replace.py` (the admin picks the version by hand; same path, same format, tags copied over). Don't add automatic replacement without the match-confidence and playlist-rename work the issue describes. Cover sizes come from `downtify/tagging/image_size.py` (header parsing, no Pillow) and are cached per file in `library_metadata_cache` (`cover_px`; bump `META_VERSION` when tag-derived columns change, and add the column to **both** the `CREATE TABLE` and `_ADDED_COLUMNS`).
- **Explicit mark**: songs carry `explicit` (Spotify, YouTube Music and Deezer rows all set it); `embed_metadata` writes it as `ITUNESADVISORY=1` (ID3 TXXX / Vorbis) or the MP4 `rtng` atom (`downtify/tagging/content_advisory.py`) and `library.metadata.read_explicit` reads it back into the cached `explicit` column. It is only ever **added** — a song that doesn't say never clears an existing mark, which is what keeps the library upgrade and retagging from erasing it — and it describes the audio actually downloaded, so only trust a YouTube Music hit's `isExplicit` when it is the downloaded video. Sync rows carry `explicit` only when true.
- **Tag embedding**: cover art and lyrics must round-trip across MP3 (ID3 APIC/USLT), FLAC (Picture/Vorbis), M4A (`covr`/`©lyr`), Opus/Vorbis. The cover-extraction code in `downtify/tagging/cover_art.py:extract_cover_art` is the canonical reader — mirror its container handling when adding new formats.

## Testing

- Python: `uv run pytest -x -s -v`. Tests live in `tests/` and avoid network where possible — keep new tests offline (fixtures / monkeypatched HTTP).
- Frontend: `npm --prefix frontend test` (Vitest).
- For changes touching `metadata/spotify.py`, `sources/providers.py`, `downloads/downloader.py`, or `playlists/m3u.py`, add or extend the matching `tests/test_*.py`. The `test_spotify_embed.py` / `test_spotify_url.py` suites already cover the embed schema quirks — extend them rather than mocking around them.
- `codeflash` (CI) optimizes hot paths. Don't write code that depends on micro-optimizations Codeflash might rewrite; keep functions pure and small so its rewrites stay safe.

## Documentation

There are two documentation surfaces, with different jobs — don't blur them:

- **`README.md`** — a short overview for someone landing on the GitHub repo for the first time: what Downtify is, quick start, a features table, and brief pointers. Keep sections to a few lines each. When a feature needs more than that (full option tables, edge cases, env var reference, API shapes), the README gets a one-paragraph summary plus a link into `docs/` — the detail itself belongs in `docs/`, not duplicated in both places.
- **`docs/`** (built by VitePress, served by GitHub Pages from the custom domain `downtify.henriquesebastiao.com`, at its root — the `henriquesebastiao.github.io/downtify/` URL only redirects there. See `SITE_URL` and `BASE` in `docs/.vitepress/config.mjs`; keep `BASE` at `/`, since a `/downtify/` prefix points every asset at a 404 and the site renders unstyled) — the complete reference. This is where full option tables, every environment variable, the full API reference (`docs/api-reference.md`), and per-feature deep-dives (`docs/features/*.md`) live. New user-facing features get a page here (add it to `NAV` in `docs/.vitepress/nav.mjs` too, and give it an `icon: lucide/<name>` front matter), not just a README blurb.

Docs site gotchas:

- Page URLs are directory-style (`features/player.md` → `/features/player/`) and heading ids follow Python-Markdown's rules (`GET /api/url/resolve` → `#get-apiurlresolve`, repeats get `_1`) — both kept from the old zensical site because README and issues link to them. Don't change `docs/.vitepress/lib/routes.mjs` or `slug.mjs` without checking existing links.
- Write Markdown links relative to the source file (`[Lyrics](../features/lyrics.md#x)`); the build rewrites them. Callouts use `::: info|tip|warning Title` … `:::`.
- The build fails on dead links **and** broken `#anchors`; run `make doc-build` after editing docs.
- **The docs are translated** (the same languages as the app, plus any added later). English pages in `docs/` are the source; each language mirrors them in `docs/<code>/` with the same file names, and its site text and sidebar titles live in `docs/.vitepress/locales/<code>.mjs` (`en.mjs` is the template). A page without a translation is a stub (`<EnglishOnly />` plus an `@include` of the English page), so every language has every page: a **new page needs `npm run i18n -- stubs`** (in `docs/`) and a title in each locale file's `nav.pages`, and `npm test` fails until it has. Translated pages must keep the English page's headings, code blocks, tables, callouts and link targets (`.vitepress/lib/page-structure.mjs` checks it); their heading ids are copied from the English headings by position, so anchors written against the English ids work everywhere — never hand-write ids. Changing an English page doesn't require touching its translations in the same change (`npm run i18n -- status <code>` lists the stale ones), but don't rename or reorder its headings without saying so, and keep new UI labels in the text identical to the app's `en.js` so translators can look them up. The API reference, mobile client contract and changelog stay English-only (stubs).
- The docs open in the browser's language through a script in every page's `<head>` (`lib/locale-redirect.mjs`), and the language button in the top bar remembers the pick in `localStorage` (`downtify-docs-locale`). Don't turn it into a server redirect: the site is static.
- Pages are Vue templates: a literal `{{` or an unknown `<Tag>` outside code breaks the build.
- Search engines (`docs/.vitepress/lib/seo.mjs`, `transformHead` and `sitemap` in `config.mjs`): a page outside `NAV` gets `noindex` and stays out of the sitemap; an "English only" stub's canonical is the English page and it gets no `hreflang`; every listed page gets JSON-LD (the home pages: the app, the demo video and the FAQ read from their `::: details` callouts). `/llms.txt` is written by the build from `NAV`. The social images `docs/public/assets/og/<code>.png` show each home page's `headline` and `titleTemplate`: render them again when those change.

Cross-check both against the code, not against each other — a stale doc citing another stale doc just launders the error.

## Quality bar before declaring a task done

1. `make lint` clean (no new ruff or prettier diff).
2. `make test` green (both pytest and Vitest).
3. New code paths covered by a test, or a clear note in the PR why not.
4. No new permissive `extend-ignore` / per-file ignore entries.
5. If the change affects download behavior: manually run `make run`, pull one Spotify track + one playlist, confirm metadata, cover art, and (when enabled) lyrics embed correctly. State the manual verification explicitly — type checks do not validate this.
6. If the change affects the SPA: `npm --prefix frontend run build` succeeds and the resulting `frontend/dist` is served correctly by the backend. Every loading state it adds or touches has a skeleton, its motion follows [Motion, skeletons and lazy loading](#motion-skeletons-and-lazy-loading-web-ui), and it still works with the system's *reduce motion* setting on.
7. Docker: if Python deps changed, run `make export` so `requirements.txt` matches `uv.lock` before merging — the Docker build uses `requirements.txt`, not `uv.lock`.
8. **Before calling any task finished**, check whether it changed user-facing behavior (new/changed setting, env var, endpoint, UI control, supported input type, language, limit). If it did, update `README.md` (brief overview + link) and the matching `docs/` page(s) in the same change — see [Documentation](#documentation). If nothing user-facing changed (internal refactor, test-only change, CI config), say so explicitly instead of silently skipping this.
9. Every change is described in `commit-message.md` — this repo's, and `~/git/downtify-android`'s if the task touched the app. See [Server and Android client together](#server-and-android-client-together).
10. The final reply says how to test the change and where it shows in the interface — see [Final reply](#final-reply).

## Final reply

Every task ends with a reply that lets the maintainer check the change by hand, in this order:

- **How to test it.** Concrete steps, not "run the tests": the commands (`make test`, a single `uv run pytest tests/test_x.py -k name`, `make run`, `make doc`, `npm --prefix frontend run dev`), any setup they need (an env var, a setting to turn on, an admin account, a scratch `DOWNLOAD_DIR`), the input to use (a Spotify track/playlist link, an endpoint with an example `curl`), and what they should see when it works. Say which of these you already ran and which are left to them.
- **Where it shows in the interface.** When the web SPA changed, name the page and its route, then the section or control: e.g. "Library → Trash (`/library/trash`), the *Restore* button on each row" or "Settings → Tags & lyrics (`/settings/tags`), the *Providers* list under lyrics". Say who sees it (admins only, only with `DOWNTIFY_TRASH=true`, only while a song plays). For the docs site, give the page path (e.g. `/features/music-trash/`). When the Android app changed too, say where in the app (tab or side menu entry, screen, menu or sheet). If nothing visible changed, say so in one line.
- Then name every repo changed and its `commit-message.md`.

## Server and Android client together

The server lives in `~/git/downtify` (this repo), the Android client in `~/git/downtify-android`. They evolve as one product: when a task here needs a change on the other side — the app has to use a new or changed `/api/v1` endpoint or field, a WebSocket frame, the pairing flow, or it breaks on something this change does — make that change in `~/git/downtify-android` in the same task, without stopping to ask. A session opened in the Android repo may change this one the same way.

- Before editing the other repo, read its `CLAUDE.md` and follow it there (architecture, translations, tests, its own checks: `./gradlew build detekt spotlessCheck` for the app).
- The app reads the contract in `docs/mobile-client-contract.md` and the "Server and sign-in", "Mobile API (v1)" and "WebSocket" parts of `docs/api-reference.md`: change them with the code. Installed apps keep calling the old shape, so add fields and endpoints rather than renaming or removing.
- **Don't commit, stage or push, in either repo.** The maintainer commits by hand.
- **No change goes undescribed.** Every edit to tracked files (code, tests, docs, config) is described in `commit-message.md` at the root of the repo it touched (git-ignored in both). A task that touched both repos leaves a message in each, and each mentions the other side ("Needs the server's …" / "Used by the Android app's …").
- Write it before the final reply, as Conventional Commits: imperative subject ≤ 72 characters, a body saying why, then what changed per file or area.
- The file may hold an older message. If `git log` already has its subject, it was committed: replace it. If it describes changes still uncommitted, keep them: extend the message to cover everything pending, or add a separate message for unrelated work, separated by a `---` line and each naming the files it covers.
- End the reply by naming every repo changed and its `commit-message.md`.

## Things to never do

- Reintroduce `spotdl` / `spotipy` / Spotify Web API credentials. The project deliberately removed that dependency.
- Commit `frontend/dist`, `downloads/`, `data/`, or any `.mp3` / `.m4a` artefacts (`.gitignore` covers these — keep it that way).
- Bypass `ruff` / `prettier` with inline disables to silence a warning. Fix the cause.
- Change the public API endpoint paths or response shapes without simultaneously updating the Vue frontend (and the Android client, when it uses them).
- Commit or push, here or in `~/git/downtify-android` — describe the change in `commit-message.md` instead.
- Add network calls to tests without a recorded fixture.
- Hand-edit `requirements.txt` — regenerate via `make export`.
- Skip hooks (`--no-verify`) on commits.
- Show a blank area, a bare "Loading…" text or an empty state while the SPA waits for data — use a skeleton. Animate layout properties, use bare `ease` / `transition-all`, or ship motion without its reduced-motion path.

## Useful entry points when investigating

- Download lifecycle: `downtify/web/routes/downloads.py` (`POST /api/download/url`) → `downtify/services/downloads.py` → `downtify/downloads/downloader.py:Downloader` → `downtify/sources/providers.py` (search) → `mutagen` tag write → `downtify/tagging/lyrics.py`.
- Playlist sync: `downtify/monitor/core.py:monitor_loop` + `PlaylistMonitorDB` (sqlite under `/data`).
- WebSocket progress: `downtify/services/state.py:ConnectionManager` (`WS /api/ws`).
- App boot + static SPA + cover serving: `downtify/web/app.py:build_app`, `downtify/web/static.py:SPAStaticFiles`, `downtify/web/routes/files.py` (`/cover`, `/media`, `/delete`), `downtify/tagging/cover_art.py:extract_cover_art`.
- Command line / restart: `downtify/cli.py`.
