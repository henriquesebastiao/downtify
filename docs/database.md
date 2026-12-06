---
icon: lucide/database
---

# Database

Downtify keeps its library, playlist monitor, accounts, activity log and audio-check caches in a database. There are two backends: SQLite files on disk (the default) and PostgreSQL. Only one is active at a time: PostgreSQL when a connection is set, through `DATABASE_URL` or the [separate `POSTGRES_*` variables](#connecting-without-a-url-docker-secrets), SQLite otherwise.

## Choosing a backend

| | SQLite (default) | PostgreSQL (`DATABASE_URL` or `POSTGRES_HOST` set) |
|---|---|---|
| Setup | Nothing to configure | A PostgreSQL server and its connection details |
| Storage | Six `.db` files under `DATABASE_DIR` | One database for everything |
| Best for | A single user or a small library | Several parallel downloads, the playlist monitor and many clients writing at the same time |
| Schema | Created by each store on startup | Created on startup by versioned migrations |

## SQLite (default)

With no PostgreSQL connection set, each store uses its own file under `DATABASE_DIR` (default `/data`, the `./docker/data` folder in Docker Compose):

| File | Holds |
|------|-------|
| `downtify_library.db` | Library tracks, playlists, downloads and the download queue |
| `downtify_monitor.db` | Playlist monitor state |
| `downtify_auth.db` | Users, paired devices and sign-in sessions |
| `downtify_activity.db` | Activity log and traffic counters |
| `doctor/audio_hashes.db` | Audio hashes cached by Doctor |
| `doctor/duplicates.db` | Duplicate pairs you kept apart in Doctor |

The files run in WAL mode, so each one can also have `-wal` and `-shm` companion files while the server runs.

## PostgreSQL

Set `DATABASE_URL` to a `postgres://` or `postgresql://` URL. Downtify then stores everything in that one database. On startup it applies any pending migrations (recorded in a `schema_migrations` table), so you do not create tables yourself. The migrations run under a lock, so several processes starting at once wait for each other.

```bash
DATABASE_URL=postgresql://downtify:secret@localhost:5432/downtify
```

Use a database that is empty, or one previously used by Downtify. Downtify does not create the database itself: create it first.

### Connecting without a URL (Docker secrets)

A URL puts the password in the container's environment, where `docker inspect` and anything that can read the environment see it. Instead, give the connection in parts, and read any of them from a file with the `_FILE` variant of the variable, the way [Docker](https://docs.docker.com/compose/how-tos/use-secrets/) and [Podman](https://docs.podman.io/en/latest/markdown/podman-secret-create.1.html) secrets are mounted:

| Variable | Default | Description |
|----------|---------|-------------|
| `POSTGRES_HOST` | unset | Server host name or IP address, or the directory of a Unix socket (a path starting with `/`). **Setting it is what turns PostgreSQL on**; without it the other `POSTGRES_*` variables are ignored. |
| `POSTGRES_PORT` | `5432` | Server port. |
| `POSTGRES_USER` | `postgres` | User name. |
| `POSTGRES_PASSWORD` | unset | Password. Leave it unset for servers that don't ask for one. |
| `POSTGRES_DB` | the user name | Database name. |
| `DATABASE_URL_FILE` | unset | A file holding the whole URL, for when you need URL options such as `?sslmode=require`. |

Each of `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` also has a `_FILE` variant (`POSTGRES_PASSWORD_FILE`, …) that names a file to read the value from. A line break at the end of the file is ignored. Setting both a variable and its `_FILE` variant is an error, and so is a file that can't be read: startup stops and names the variable, never its value.

The names and defaults are those of the official `postgres` image, so the same secrets, or the same env file, can serve both containers:

```yaml
services:
  downtify:
    environment:
      POSTGRES_HOST: postgres
      POSTGRES_USER: downtify
      POSTGRES_DB: downtify
      POSTGRES_PASSWORD_FILE: /run/secrets/postgres_password
    secrets:
      - postgres_password
  postgres:
    image: 'postgres:17-alpine'
    environment:
      POSTGRES_USER: downtify
      POSTGRES_DB: downtify
      POSTGRES_PASSWORD_FILE: /run/secrets/postgres_password
    secrets:
      - postgres_password

secrets:
  postgres_password:
    file: ./postgres_password.txt
```

When more than one way is set, the first one wins, in this order: `DATABASE_URL`, `DATABASE_URL_FILE`, then the `POSTGRES_*` variables. An install that only sets `DATABASE_URL`, or nothing at all, works as before.

::: tip Sharing an env file with the postgres container
`POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` alone don't switch Downtify to PostgreSQL, so an env file written for the `postgres` service can be shared with Downtify without changing anything. Only `POSTGRES_HOST` (or `POSTGRES_HOST_FILE`) does.
:::

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | unset (SQLite) | PostgreSQL URL. Must start with `postgres://` or `postgresql://`, otherwise startup fails. |
| `DATABASE_URL_FILE` | unset | A file holding the URL instead (Docker/Podman secrets). Not together with `DATABASE_URL`. |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | unset | The connection in parts, each also as `*_FILE`; used only when `POSTGRES_HOST` is set and no URL is. See [Connecting without a URL](#connecting-without-a-url-docker-secrets). |
| `DATABASE_DIR` | `/data` | Data directory. Used for the SQLite files and for settings, cookies, caches and the server identity, with or without PostgreSQL. |
| `DB_POOL_MIN` | `2` | Connections kept open in the pool. Must be `0` or more. |
| `DB_POOL_MAX` | `20` | Maximum connections in the pool. Must be at least `1` and at least `DB_POOL_MIN`. |
| `DB_POOL_TIMEOUT` | `10` | Seconds to wait for a free connection before giving up. |
| `DB_SEARCH_PATH` | unset (`public`) | PostgreSQL schema to use. A plain identifier: letters, digits and underscores, not starting with a digit. |
| `POSTGRES_PASSWORD` (Compose) | `downtify` | In the shipped `docker-compose.yml`: the password of the bundled `postgres` service, used to build its `DATABASE_URL`. |

## Docker Compose with PostgreSQL

The shipped `docker-compose.yml` includes a PostgreSQL 17 service, but it is off by default: Downtify keeps using SQLite until you turn it on.

- The `postgres` service uses the `postgres:17-alpine` image, stores its data in the named volume `pgdata` and only starts under the `postgres` Compose profile.
- To enable it, uncomment the `depends_on` block and the `DATABASE_URL` line of the `downtify` service, then start everything with `docker compose --profile postgres up -d`.
- The password comes from `POSTGRES_PASSWORD` (set it in `.env`; the default is `downtify`).
- An existing install should run `make db-migrate` first (see [Migrating an existing SQLite install](#migrating-an-existing-sqlite-install)), or it starts on an empty database.

::: warning The password is set only once
PostgreSQL reads `POSTGRES_PASSWORD` when it first creates the `pgdata` volume. Changing it later in `.env` does not change the password of an existing database. Either change it inside PostgreSQL too, or recreate the volume (this deletes the data).
:::

To go back to SQLite, comment out the `DATABASE_URL` line (and `depends_on`) again and restart it:

```bash
docker compose up -d
```

Your SQLite files under `./docker/data` are used again. Data written to PostgreSQL while it was active is not copied back; see [Rolling back](#rolling-back). Keep the `pgdata` volume until you are sure you no longer need it: `docker compose down -v` deletes it.

## Migrating an existing SQLite install

Migrating copies the data of an existing SQLite install into PostgreSQL. Do it once:

1. Stop Downtify so nothing writes to the SQLite files during the copy.
2. Run the migration against an empty PostgreSQL database:

   ```bash
   python main.py db-migrate --from-sqlite /path/to/data --to postgresql://downtify:secret@localhost:5432/downtify
   ```

   `--from-sqlite` defaults to `DATABASE_DIR` and `--to` defaults to the connection the server would use (`DATABASE_URL`, `DATABASE_URL_FILE` or the `POSTGRES_*` variables), so both can be left out when they are set. In Docker, the image's entrypoint always starts the server, so run the command with `docker compose run --rm --entrypoint python downtify main.py db-migrate` instead.

3. Read the report. Every table is listed with its source rows, skipped rows, target rows and checksum result. The command exits with `0` when all tables pass and `1` otherwise.
4. Set `DATABASE_URL` (or the [`POSTGRES_*` variables](#connecting-without-a-url-docker-secrets)) and start Downtify.

What the migration does:

- **Read-only source.** The SQLite files are opened read-only and are never modified.
- **One transaction.** All tables are copied in one transaction. If anything fails, it is rolled back and PostgreSQL is left as it was.
- **Verification.** For each table it compares row counts and a checksum over the primary key (or over every column when a table has no primary key).
- **Orphans are skipped.** Old SQLite files did not enforce foreign keys. A `playlist_tracks` row whose playlist is missing is skipped and counted in the *skipped* column. Rows without a playlist name are kept.
- **Marker file.** On success it writes `MIGRATED_TO_POSTGRES` into the SQLite data directory, with the time of the migration.

::: warning Running it twice
The command refuses to run when `MIGRATED_TO_POSTGRES` already exists, or when the target already has rows. Adding `--force` repeats the copy: it **empties the PostgreSQL tables first**, so only use it when you want the SQLite data to replace what is in PostgreSQL.
:::

If you start the server in SQLite mode after migrating, while the marker exists and no PostgreSQL connection is set, it logs a warning. The SQLite files are then stale, so set `DATABASE_URL` again to use the migrated data.

## Backups

**PostgreSQL.** Dump the database with `pg_dump`. In Docker Compose:

```bash
docker compose exec -T postgres pg_dump -U downtify downtify > downtify-backup.sql
```

To restore, load the dump into an empty database with `psql`.

**SQLite.** Stop the server first, then copy the `.db` files together with their `-wal` and `-shm` files, if present, from `DATABASE_DIR`. Copying while the server runs can produce an inconsistent backup.

## Rolling back

To return to SQLite, unset `DATABASE_URL` and `POSTGRES_HOST` (comment out the lines in Docker Compose) and restart. Downtify then reads the SQLite files again. Those files hold the data as it was before the migration: changes made while PostgreSQL was active are not in them. If you need those changes, the PostgreSQL dump is the source for them.

## Trash worker

The trash worker (`python -m downtify.library.trash_worker`) reads the same stores as the server:

- **SQLite:** `--database` and `--auth-database` are required and point at the SQLite files.
- **PostgreSQL:** with a PostgreSQL connection set (`DATABASE_URL`, `DATABASE_URL_FILE` or `POSTGRES_HOST`), `--database` and `--auth-database` are optional and ignored. The stores come from the database, and `--data-dir` (default `DATABASE_DIR`, then `/data`) only sets where the database groups are located.

## Health check

`GET /api/health` also checks PostgreSQL. When the server cannot be reached, it returns:

```json
{"status": "database_unavailable"}
```

with HTTP status `503`. Otherwise it returns `200` with `"status": "ok"`. On SQLite the check never fails because of the database.
