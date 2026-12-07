---
icon: lucide/file-text
---

# Export Diagnostics

**Settings → About → Export diagnostics** downloads one text file that helps someone else find what went wrong: the maintainer and other users in a GitHub issue, or an AI chat (ChatGPT, Claude, Gemini, …) you ask for help. Only admins see it.

## What's in the file

- **System**: the Downtify, yt-dlp, Python and ffmpeg versions, the operating system, whether it runs in Docker, memory use and limit, free disk space, how long Downtify has been running and how many songs the library has.
- **Features**: which integrations are on (slskd, Navidrome, Deemix, AcoustID, notifications, …).
- **Settings**: everything on the Settings page and the notification settings.
- **Environment**: the environment variables Downtify reads (`DOWNTIFY_*`, `POSTGRES_*`, `DATABASE_DIR`, `DOWNLOAD_DIR`, …).
- **Recent log lines**: about the last 1 MB of the log, newest at the bottom.

The file is called `downtify-diagnostics-<date>-<time>.txt`. The database, listening history, accounts, `cookies.txt`, backups and music are never in it.

## What is removed

Passwords, API keys, tokens, Discord and other webhook links, bot tokens, cookies, signed-link signatures and email addresses become `<removed>`, in the settings and in the log lines alike. A secret that was never set stays empty, so the reader can still tell whether it was filled in. Downtify checks three ways: by the name of each setting, by what secrets look like (`api_key=…`, `user:password@` in a link, an email address), and by the actual secret values you saved, wherever they appear.

Server addresses, user names, folder paths and song, artist and playlist names are kept on purpose: they are often what explains the problem. The file is plain text, so you can edit anything out before posting it. Please read it before posting it anywhere public.

## The log file

Downtify also writes its log to `logs/downtify.log` in the data folder (`/data/logs` in Docker), up to two 5 MB files, the oldest removed first, so the lines from before a restart or crash are still there. It follows `DOWNTIFY_LOG_LEVEL`. If the folder cannot be written, Downtify keeps logging to the terminal only, and the file says there is no log yet.

## Using it

- **GitHub issue**: drag the file into the issue text box and say what you did and what happened.
- **AI chat**: attach the file (or paste its text), describe the problem and ask what is causing it.

See also [Troubleshooting](../troubleshooting.md).
