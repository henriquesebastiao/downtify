# Contributing to Downtify

Thanks for your interest in improving Downtify! This document describes how to set up the project locally, the coding and formatting standards every contribution must follow, and the workflow for submitting changes.

By submitting a pull request you agree that your contribution is licensed under the project's [AGPL-3.0](./LICENSE) license.

---

## Table of contents

1. [Code of conduct](#code-of-conduct)
2. [Ways to contribute](#ways-to-contribute)
3. [Project overview](#project-overview)
4. [Code organization](#code-organization)
5. [Prerequisites](#prerequisites)
6. [Local setup](#local-setup)
7. [Running the app](#running-the-app)
8. [Coding standards](#coding-standards)
9. [Formatting and linting](#formatting-and-linting)
10. [Testing](#testing)
11. [Commits](#commits)
12. [Pull requests](#pull-requests)
13. [Branching and releases](#branching-and-releases)
14. [Reporting bugs and requesting features](#reporting-bugs-and-requesting-features)
15. [Translations](#translations)
16. [Security issues](#security-issues)

---

## Code of conduct

Be respectful, constructive, and patient. Reviews focus on code, not on the contributor. Harassment, personal attacks, or discriminatory language are not tolerated in issues, PRs, discussions, or commit messages.

---

## Ways to contribute

- Fixing a bug from the [issues page](https://github.com/henriquesebastiao/downtify/issues).
- Adding a feature that has been discussed and accepted in an issue or discussion.
- Improving documentation (`README.md`, in-repo docs, or the VitePress site under `docs/`).
- Adding or improving tests, especially around the Spotify embed scraping, yt-dlp pipeline, and tag embedding.
- Translating the app, the documentation, or both (see [Translations](#translations)).
- Reviewing open pull requests.

For non-trivial changes, **open an issue first** to align on scope before writing code. This avoids wasted work if the change conflicts with the project's direction.

---

## Project overview

Downtify is a self-hosted Spotify downloader. It resolves track/album/playlist metadata from the public `open.spotify.com/embed` endpoints (no Spotify Premium / Web API key required), pulls audio from YouTube via `yt-dlp`, transcodes with `ffmpeg`, and embeds cover art plus ID3 / Vorbis / MP4 metadata via `mutagen`. The backend is FastAPI, the frontend is a Vue 3 SPA, and everything ships as a Docker image.

Repository layout:

```
main.py                # Thin launcher: python main.py [web|auth-reset|db-migrate]
downtify/              # The backend, one package per area (see Code organization)
frontend/              # Vue 3 + Vite SPA (built into frontend/dist)
docs/                  # Documentation site (VitePress)
tests/                 # pytest suite (Python) + Vitest under frontend/ and docs/
docker/                # Compose volumes
benchmarks/            # Scale benchmarks (catalog, database, migration)
```

See [`CLAUDE.md`](./CLAUDE.md) for the known domain gotchas (Spotify embed schema quirks, yt-dlp anti-bot knobs, tag round-tripping across container formats, etc.).

---

## Code organization

The backend is organized **by domain, with the HTTP layer kept apart**: each package under `downtify/` owns one area of the product (the library, playlists, downloads, ...) and holds only its rules and storage; everything that knows about FastAPI requests lives in `downtify/web/`. The domain code can be tested and reused (background loops, the CLI, the trash worker) without an HTTP request.

```
downtify/
  cli.py          # command line: web | auth-reset | db-migrate; runs uvicorn
  web/            # HTTP layer
    app.py        #   build_app(): start-up/shutdown (lifespan), middleware, mounts
    routers.py    #   every router, in the order the app includes them
    routes/       #   one APIRouter per area (library.py, monitor.py, mobile.py, ...)
    deps.py       #   request dependencies: who is asking, library-only guard
    admin_access.py, static.py, etag.py
  services/       # application services: runtime state + workflows shared by routes and loops
  core/           # infrastructure: db/, paths, log, proxy, telemetry, backups, port, identity
  auth/           # accounts, sessions, pairing, OIDC, activity, traffic, quotas
  metadata/       # Spotify, Deezer, iTunes, Apple Music, MusicBrainz, ISRC, AcoustID
  sources/        # where audio comes from: providers, slskd, Deemix, ytdlp/
  downloads/      # downloader, queue, policy, naming, disk guard, logs
  tagging/        # tags, covers, lyrics, ReplayGain, loudness, explicit mark
  library/        # catalog, listings, paths, caches, visibility, owners, sync, trash, delete
  playlists/      # M3U, manual playlists, batches, shares, hidden songs, likes, saved links
  monitor/        # Playlist Monitor, artist watches, watch stats and history
  discovery/      # Discover, artist profiles and photos, buy links
  player/         # streaming, transcoding, podcasts, play history and stats
  upgrade/        # library upgrade, audio replacement, low bitrate, format conversion
  doctor/         # the Doctor and its AI helper
  integrations/   # Navidrome, Aurral, Discord, notifications, Spotify companion
  subsonic/       # the Subsonic API: protocol, app passwords, library index, stars and play queues
```

Each package's `__init__.py` docstring says what belongs in it; `downtify/web/routes/__init__.py` lists the endpoints the web app relies on.

### Layers

```
web  ──►  services  ──►  domain packages  ──►  core
(routes,   (state,         (library, playlists,   (database, paths,
 deps,      settings,       downloads, sources,     logging, proxy)
 app)       workflows)      metadata, tagging...)
```

- **Dependencies point one way**: down the arrows. `core` imports nothing else from `downtify`. Domain packages may use each other and `core`, never `services` or `web`.
- **`web/` holds no business rules.** A route parses the request, checks who is asking (`web.deps`, `web.admin_access`), calls a service or a domain function and shapes the answer.
- **`services/` wires things together**: `services/state.py` holds the running server's state (the stores opened at start-up, the download jobs, the WebSocket connections), `services/settings.py` the saved settings, and the other modules the workflows several routes or background loops share (queueing downloads, per-request access and ownership, usage, batches). A service may read the request's principal through `web.deps`.
- Known exceptions, kept on purpose: the Doctor's AI helper (`doctor/ai.py`, `doctor/ai_sections.py`) calls Doctor and trash routes as its tools, and `integrations/aurral.py` reads `services.settings`. Don't add new ones.

### Where new code goes

1. **A new rule, store or parser** goes in the domain package it is about (`library/`, `playlists/`, ...), in an existing module if it fits, otherwise a new module named after what it does, without repeating the package name (`library/trash.py`, not `library/library_trash.py`). A package's main module is `core.py` when nothing more specific fits (`monitor/core.py`, `doctor/core.py`).
2. **A workflow that several routes or loops share**, or that needs the running server's state, goes in `services/`.
3. **A new endpoint** goes in the router of its area in `web/routes/`; a new area gets a new module with `router = APIRouter(...)`, added to `web/routers.py`. Order there only matters when two paths could match the same request. List it in `web/routes/__init__.py`'s docstring and in `docs/api-reference.md`.
4. **Something every package may need** (database, paths, logging, HTTP plumbing) goes in `core/`.

Conventions:

- Absolute imports only (`from downtify.library import catalog`). There are no compatibility re-exports: when a module moves, its importers (and the tests) change with it.
- The folders come from the environment once, in `core/paths.py`. Read them as `paths.DOWNLOAD_DIR` (the module attribute), never `from downtify.core.paths import DOWNLOAD_DIR`, so tests can point them elsewhere.
- In tests, `monkeypatch` the module where the name is **looked up**, not where it is defined: a route module that does `from downtify.library.catalog import listing_for_request` keeps its own reference.
- Tests stay in a flat `tests/` folder, named after the behavior they cover (`tests/test_<area>_<topic>.py`); `tests/db/`, `tests/pg/` and `tests/benchmarks/` hold the database-layer, PostgreSQL and benchmark suites.
- The trash worker runs as `python -m downtify.library.trash_worker`; the old `python -m downtify.trash_worker` still works and prints that the command moved.

---

## Prerequisites

You need the following installed locally:

| Tool                | Minimum version | Purpose                                       |
| ------------------- | --------------- | --------------------------------------------- |
| Python              | 3.10 (3.15 rec) | Backend runtime (Docker pins 3.15)            |
| [`uv`][uv]          | recent          | Python project + dependency manager           |
| Node.js             | 20.x +          | Frontend build (Vue 3 + Vite)                 |
| npm                 | 10.x +          | Frontend package manager                      |
| `ffmpeg`            | recent          | Audio transcoding (required at runtime)       |
| `git`               | recent          | Version control                               |
| Docker + Compose    | optional        | Only needed if you work on the container side |

[uv]: https://docs.astral.sh/uv/

The Python version is pinned in `.python-version`. `uv` will pick it up automatically.

---

## Local setup

```bash
# 1. Fork the repo on GitHub, then clone your fork
git clone https://github.com/<your-username>/downtify.git
cd downtify

# 2. Add the upstream remote so you can keep your fork up to date
git remote add upstream https://github.com/henriquesebastiao/downtify.git

# 3. Install Python dependencies (creates .venv via uv)
uv sync

# 4. Install frontend dependencies
npm --prefix frontend install

# 5. Copy the example environment file
cp .env.example .env
```

Edit `.env` to point `DOWNLOAD_DIR` at a directory you actually have on disk if you don't want downloads to land in `/downloads`.

---

## Running the app

### Backend (development)

```bash
make run
# equivalent to: uv run python main.py web
```

This starts FastAPI + Uvicorn on `DOWNTIFY_PORT` (default `8000`). In production the backend serves `frontend/dist`. During development you typically want the Vite dev server side-by-side:

### Frontend (development)

```bash
npm --prefix frontend run dev
```

Vite hot-reloads the SPA and proxies API calls to the backend.

### Docker

```bash
make up      # docker compose up --build -d
make down    # docker compose down
```

The Docker image is Alpine-based with `ffmpeg`, `tini`, and `su-exec`. UID / GID / UMASK are env-controlled — check `Dockerfile` and `entrypoint.sh`.

### Docs site

```bash
make doc        # docs dev server (VitePress)
make doc-build  # production build; fails on dead links and broken anchors
```

Pages are Markdown in `docs/`; the sidebar lives in `docs/.vitepress/nav.mjs`. The English pages are the source; each other language has a folder of the same name (`docs/pt-BR/…`). See [Contributing](https://henriquesebastiao.github.io/downtify/contributing/#work-on-the-documentation) in the docs for link and callout syntax.

---

## Coding standards

**All contributions must follow the project's coding and formatting standards. PRs that do not pass lint or format checks will not be merged.**

### Python

- **Ruff is the single source of truth** for style and lint. Configuration lives in `pyproject.toml` under `[tool.ruff]` and `[tool.ruff.lint]`.
  - `line-length = 79`
  - `quote-style = 'single'`
  - `preview = true`
  - Lint rule sets: `I, F, E, W, PL, PT`
- **Type hints are required** on all public functions and on any new code. Use `from __future__ import annotations` (existing convention across the repo).
- **Logging** uses `loguru` (`from loguru import logger`). Stdlib `logging` is intercepted in `downtify/core/log.py:InterceptHandler` — do not reconfigure it.
- **Do not widen per-file `extend-ignore` rules** in `pyproject.toml` to silence lint warnings. Fix the code instead.
- **Do not bypass formatting** with inline `# ruff: noqa` / `# noqa` directives unless there is a documented, justified reason in a comment on the same line.
- Keep functions small, pure where possible, and free of premature abstraction. Three similar lines are better than a speculative helper.

### API stability

The Vue frontend depends on the exact endpoint paths and response shapes documented in the `downtify/web/routes/__init__.py` package docstring. **Do not rename or change existing endpoints in a breaking way.** Add new endpoints instead, and update the frontend in the same PR.

### Frontend (Vue / JS)

- Formatting handled by **Prettier**. Config is in `.prettierrc.js`. Run `make format` before committing.
- Tailwind + daisyUI are already wired. Prefer composing existing utility classes over adding new global CSS.
- Keep components small and colocate their state. New routes go through `vue-router`.
- All user-facing strings must live in the i18n locale files (`frontend/src/i18n/locales/`). Never hard-code English strings into components.

### Dependencies

- **Do not add a new top-level dependency without justification.** The existing dependencies (`fastapi`, `yt-dlp`, `mutagen`, `ytmusicapi`, `loguru`, `requests`) cover almost every use case. Open an issue if you believe a new dependency is genuinely needed.
- Python dependencies are managed via `uv`. Edit `pyproject.toml`, then run:

  ```bash
  uv lock
  make export      # regenerates requirements.txt from uv.lock
  ```

  `requirements.txt` is **generated**, not hand-edited — the Docker build consumes it.

- Frontend dependencies are managed via `npm`. Always commit the updated `package-lock.json`.

### Things to never do

- Reintroduce `spotdl` / `spotipy` / Spotify Web API credentials. They were intentionally removed.
- Commit `frontend/dist`, `downloads/`, `data/`, or any `.mp3` / `.m4a` artefacts. `.gitignore` covers these — keep it that way.
- Hand-edit `requirements.txt`. Regenerate it via `make export`.
- Skip git hooks with `--no-verify`.
- Add network calls to tests without recorded fixtures.

---

## Formatting and linting

Run these before pushing. CI runs the same checks and will fail the PR if they don't pass.

```bash
make format    # ruff format + ruff --fix + prettier --write
make lint      # ruff check + prettier --check
```

Behind the scenes:

```bash
uv run ruff format .
uv run ruff check . --fix
prettier --write frontend/src/.
```

If `make lint` fails, run `make format` and re-run `make lint`. Commit the formatting changes in the same commit as the code change, never as a separate "format" commit.

---

## Testing

Both test suites must pass before submitting a PR.

```bash
make test
```

This runs:

```bash
npm run test --prefix frontend     # Vitest (frontend)
uv run pytest -x -s -v             # pytest (backend)
```

Guidelines:

- **Add or extend tests** for any change to `spotify.py`, `providers.py`, `downloader.py`, `m3u.py`, `lyrics.py`, or `monitor.py`. The existing `tests/test_spotify_embed.py` and `tests/test_spotify_url.py` files cover the embed schema quirks — extend them rather than mocking around them.
- **Tests must run offline.** Use fixtures or `monkeypatch` to stub HTTP. Do not hit `open.spotify.com`, `api.spotify.com`, YouTube, or `lrclib` from a test.
- Keep tests focused: one behavior per test, descriptive names, no shared mutable state.
- If you cannot test a code path because it depends on a real download, say so explicitly in the PR description and describe the manual verification you performed.

---

## Commits

- One logical change per commit. Rebase / squash noisy "fix lint", "wip", "typo" commits before opening the PR.
- Write commit messages in the imperative mood: "Add playlist pagination", not "Added" or "Adds".
- Subject line ≤ 72 characters. Add a body when the *why* is non-obvious.
- Reference issues with `Fixes #123` / `Closes #123` in the body when applicable.
- **Do not** use `--no-verify` to skip hooks. If a hook fails, investigate and fix the underlying issue.
- **Do not** force-push to `main` under any circumstances. Force-pushing your own PR branch is fine when rebasing on `upstream/main`.

---

## Pull requests

Before opening a PR:

1. Rebase your branch on the latest `upstream/main`.
2. `make format` clean — no diff after running.
3. `make lint` passes.
4. `make test` passes (both pytest and Vitest).
5. New behavior is covered by a test, or the PR description explains why not.
6. If the change touches download behavior, manually run `make run`, pull one Spotify track and one playlist, and confirm metadata + cover art + lyrics embed correctly. State this verification explicitly in the PR description.
7. If the change affects the SPA, run `npm --prefix frontend run build` and confirm the resulting `frontend/dist` is served correctly by the backend.
8. If Python dependencies changed, `make export` was run and the updated `requirements.txt` is committed.
9. If the change is user-facing, the README / docs are updated in the same PR.

PR description should include:

- **What** changed and **why**.
- Link to the issue it fixes / closes, if any.
- Screenshots or short clips for UI changes.
- A test plan: what you ran, what you verified manually.
- Any follow-up work intentionally left out of this PR.

Reviews are an exchange. Expect to iterate. Keep responses to review comments focused on the code, and resolve threads only after the reviewer has agreed the change is good.

---

## Branching and releases

- All work targets the `main` branch via PR. There is no long-lived develop branch.
- Release versioning follows [Semantic Versioning](https://semver.org/). Versions live in `pyproject.toml`, `downtify/__init__.py`, `frontend/package.json`, `Makefile`, and the `Dockerfile` labels — keep them in sync.
- Maintainers bump the version with `make version X.Y.Z`, which runs `version.sh`, rebuilds the frontend, and re-formats the tree. Contributors should **not** bump the version in their PRs.
- The changelog is generated with `make changelog` (uses `github_changelog_generator`).

---

## Reporting bugs and requesting features

- Use the [issues page](https://github.com/henriquesebastiao/downtify/issues) and pick the appropriate template.
- For bugs, include: Downtify version, deployment method (Docker vs. local), OS, exact reproduction steps, expected vs. actual behavior, and relevant log output. If a specific Spotify URL triggers the bug, include it — the project deliberately uses only public endpoints, so the URL is not sensitive.
- For feature requests, describe the problem first, then the proposed solution. Features that require Spotify Premium credentials or the Spotify Web API will not be accepted.

---

## Translations

Downtify has two things to translate — the **app** and the **documentation** — and you can contribute either one or both, in a single pull request or in separate ones. They are independent: a language can exist in one and not yet in the other, and partial work is welcome (missing app strings fall back to English; untranslated pages stay in English).

### The app

A small, three-step change (full walkthrough in [Internationalization](https://henriquesebastiao.github.io/downtify/features/internationalization/#translating-the-app)):

1. Copy `frontend/src/i18n/locales/en.js` to a new file named after the [IETF language tag](https://en.wikipedia.org/wiki/IETF_language_tag) (`it.js`, `ja.js`, `pt-PT.js`, …).
2. Translate the values; leave keys and placeholder tokens (`{count}`, `{file}`, …) unchanged.
3. Register the locale in `frontend/src/i18n/index.js`.

### The documentation

The English Markdown in `docs/` is the source; each language has a folder named after its code with the same file names (`docs/pt-BR/features/users.md`), plus one file with the site's own text (`docs/.vitepress/locales/pt-BR.mjs`). Work from `docs/`:

```bash
npm install
npm run i18n -- status pt-BR                    # coverage of a language
npm run i18n -- start pt-BR features/users.md   # copy an English page to translate
npm test                                        # a translated page must keep the English structure
```

To start a new language, copy `docs/.vitepress/locales/en.mjs`, register it in `docs/.vitepress/locales/index.mjs` and run `npm run i18n -- stubs <code>`. Keep code, URLs, API names and heading order as they are, and use the app's own translation for names of buttons and settings. The details, with the rules for links and callouts, are in [Internationalization](https://henriquesebastiao.github.io/downtify/features/internationalization/#translating-the-documentation).

Pull requests that touch only translations get the `translation` label. The reference pages for developers (the API reference, the mobile client contract) and the changelog stay in English.

---

## Security issues

**Do not open a public GitHub issue for security vulnerabilities.** Email the maintainer privately at **contato@henriquesebastiao.com** with a description of the issue and a reproduction. You will receive an acknowledgement within a reasonable time, and a fix coordinated before public disclosure.

---

Thanks for contributing! ⭐ Stars and good PRs both keep the project alive.
