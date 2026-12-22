---
icon: lucide/bell
---

# Notifications

**Settings → Notifications** (`/settings/notifications`) sends messages about Downtify's long tasks and downloads to Discord, [ntfy](https://ntfy.sh), [Gotify](https://gotify.net) or any webhook. On Discord a bot can also answer commands such as `/status` and `/queue`, so you can check on a long scan from your phone. Only admins see it.

It is **off** until you turn it on: with the main switch off, Downtify makes no connection and sends nothing. The messages are in English, whatever language the app is in.

## What it tells you

| Task                                      | What it covers                                                                                                                                                                                                                                                                                                      |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Doctor                                    | Every [Doctor](doctor.md) job: the health check, the slskd check and cleanup, duplicate merges, playlist and Navidrome repairs.                                                                                                                                                                                     |
| Library upgrade (cover art, lyrics, tags) | The [Library upgrade](library-upgrade.md) scan, then the run that repairs cover art, lyrics, tags or ISRC codes. The finish message says how many songs were updated and, for lyrics, how many got some.                                                                                                            |
| Star ratings                              | Each [Ratings from Deezer](navidrome-ratings.md) run and preview, scheduled or started by hand.                                                                                                                                                                                                                     |
| Wanted catch-up                           | **Check all now** and **Download all** on the Wanted list of the [artist watches](playlist-monitor.md).                                                                                                                                                                                                             |
| Backups                                   | A [backup](backups.md) that failed, automatic or **Back up now**. A backup that works sends nothing, so a daily backup stays quiet.                                                                                                                                                                                 |
| Loudness scan                             | The [loudness scan](playback-normalization.md#analyzing-the-library) started from Settings or the [Maintenance](maintenance.md) page. The finish message says how many songs were measured and how many failed; a paused scan is **Stopped**, with how many are left.                                               |
| Low-bitrate search                        | The [Low-bitrate report](low-bitrate-report.md)'s search for better copies on Soulseek. Songs searched while one runs join it, so a batch is one task. The finish message counts better copies found, nothing better and failed searches; it is **Failed** when every search failed.                                |
| Upgrade YouTube downloads                 | Each run of [Upgrade YouTube downloads](youtube-upgrade.md), by hand or nightly. The finish message counts the songs upgraded and those with nothing better; it is **Failed** when slskd went away in the middle, with why.                                                                                         |
| Playlist and album covers                 | **Check covers** and **Upgrade covers** for [playlist and album pictures](playlist-cover-art.md#upgrading-older-pictures), from Settings, the Doctor or the Maintenance page. The finish message counts the covers upgraded (or that could be bigger, for a check), already the best, without a picture and failed. |

For each task you pick the moments you want to hear about: **Started**, **Progress**, **Finished** and **Failed**. Tasks added in a later version (the loudness scan, the low-bitrate search, Upgrade YouTube downloads and the playlist and album covers) are on for channels saved before they existed; untick them once and they stay off.

A Library upgrade scan that crashed is **Failed** with the reason, not **Stopped**, and so is a run whose last step (the Deemix imports) failed.

| Other event        | When                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Download failed    | A song in the queue could not be downloaded, with the reason.                                                                                                                                                                                                                                                                                                                                                                                                                               |
| Songs downloaded   | A song finished downloading (off by default: a big playlist sends a lot).                                                                                                                                                                                                                                                                                                                                                                                                                   |
| New releases found | An artist watch found releases it did not have, with their names.                                                                                                                                                                                                                                                                                                                                                                                                                           |
| Watch downloads    | A watch's automatic check downloaded new songs.                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Weekly summary | One message a week, see [Weekly summary](#weekly-summary). Off by default. |
| slskd off Soulseek | The queue was [paused because slskd could not search](slskd-navidrome.md#when-slskd-is-off-the-soulseek-network), and again when slskd is back and the queue resumed. On by default, also for channels saved before it existed.                                                                                                                                                                                                                                                             |
| yt-dlp             | [YouTube downloads keep failing](updates.md#when-youtube-downloads-keep-failing) or work again; [yt-dlp was updated](updates.md#yt-dlp-updates), failed its test or would not load; with updating off, a newer yt-dlp is out while downloads fail. On by default, also for channels saved before it existed.                                                                                                                                                                                |
| Watch              | A watch's playlist or artist [could not be read three checks in a row](playlist-monitor.md#watches-that-cant-be-read), with the likely reason, and again when it works again. On by default, also for channels saved before it existed.                                                                                                                                                                                                                                                     |
| Disk space         | Downloads were [paused because the disk is almost full](download-queue.md#when-the-disk-is-almost-full), and again when there is room and they resumed. On by default, also for channels saved before it existed.                                                                                                                                                                                                                                                                           |
| Spotify            | Spotify changed its web player and stopped accepting a query Downtify reads playlists, artists or search with: either Downtify [found the new one by itself](../troubleshooting.md#spotify-playlists-stop-loading), or it could not (then Spotify reading fails until an update). On by default, also for channels saved before it existed.                                                                                                                                                 |
| YouTube cookies    | YouTube signed the [cookies](youtube-cookies.md) out, or signed them in again, or YouTube downloads keep hitting its bot check. On by default, also for channels saved before it existed.                                                                                                                                                                                                                                                                                                   |
| Memory             | Heavy library jobs are being held because [memory is high](maintenance.md#the-memory-budget): one message when the hold starts with jobs waiting, not repeated while it lasts. On by default, also for channels saved before it existed.                                                                                                                                                                                                                                                    |
| Maintenance        | Something in the [Maintenance](maintenance.md) line of heavy jobs: a job waits its turn (with its place in line), a waiting job could not start (with why), [Focus mode](maintenance.md#focus-mode) was turned on, finished, or turned itself off because a job stayed paused, or a restart stopped jobs that were running or waiting (one message a minute after startup, leaving out a Library upgrade that went on by itself). On by default, also for channels saved before it existed. |

A burst of the same event is grouped: Downtify waits 30 seconds and sends one message such as "12 downloads failed" with the first ten songs listed, not twelve messages.

### Weekly summary

One message a week with what the last seven days brought:

- **New songs**: how many were downloaded, from which source, and their size.
- **From watches**: the five watches that brought the most songs, and how many came from the others.
- **Still missing**: how many songs are on the [Still missing](download-queue.md) list.
- **Needs you**: downloads that are paused, YouTube cookies that are signed out, and watches that can't be read. **Nothing** when all is well.

It is off until you tick **Weekly summary** under **What to send** of a channel. Pick the day and hour above the channels (Monday at 9:00 unless you change it, in the server's local time; set `TZ` on the container if the hour is off). **Send one now** sends one right away to the channels that have it saved. If the server was off at that hour, the summary goes out when it is back, up to a day late.

### Progress without the spam

On Discord each running task gets **one message that is edited in place**: the progress bar moves and the step changes. When the task ends, that message is replaced by the result, sent as a new message because Discord does not notify anyone about an edit, so each task leaves one message in the channel. With **Finished** or **Failed** turned off, the running message is edited to show the result instead. **Progress updates** sets how often the running message may change (30 seconds to 15 minutes, default 1 minute).

ntfy, Gotify and webhooks cannot edit what they sent, so they get a progress line only at each quarter (25%, 50%, 75%) instead.

## Channels

Each channel has its own switch, its own **What to send** choices and a **Send test** button that sends one message right away with what is filled in, saved or not. When a channel's last message failed, the reason (for example `Discord answered HTTP 404`) is shown under it.

Webhook URLs, the bot token and access tokens are kept in `notifications.json` beside `settings.json` in the data folder, readable by Downtify only. They are not part of `GET /api/settings` or of the [backups](backups.md), and the page never shows them again: a saved one reads **Saved (type to replace)**, and **Remove** deletes it.

### Discord

Pick how Downtify connects:

- **Webhook (send only)**: in Discord, open the channel's settings → **Integrations** → **Webhooks** → **New Webhook** → **Copy Webhook URL**, and paste it in **Webhook URL**. That is all it needs, but a webhook cannot read anything, so there are no commands.
- **Bot (send + commands)**: Downtify posts as a bot and answers commands.
  1. Open the [Discord Developer Portal](https://discord.com/developers/applications), **New Application**, give it a name.
  2. On **Bot**, press **Reset Token** and copy the token into **Bot token**. The bot needs no privileged intents.
  3. In Discord, turn on **Developer Mode** (User Settings → Advanced), right-click the channel → **Copy Channel ID**, and paste it in **Channel ID**.
  4. Save. Once the bot shows **Connected**, use **Invite the bot to your server** and pick your server: the link asks only to view the channel, send messages and embed links.

The bot connects to Discord's gateway from your server (an outgoing connection, so nothing has to be opened in your firewall) and registers its commands. New commands can take a minute to appear in Discord.

### ntfy

Fill in the **Topic** (and the **Server**, if you run your own; the default is `https://ntfy.sh`) and subscribe to the same topic in the ntfy app. On ntfy.sh anyone who knows a topic can read it, so pick a name that is hard to guess, or set an **Access token** for a protected topic.

### Gotify

Fill in your Gotify **Server** address and an **App token** (Gotify → **Apps** → **Create application**). Failures are sent with a higher priority.

### Webhook

Downtify sends a JSON `POST` to the URL for every message:

```json
{
  "source": "downtify",
  "event": "download_failed",
  "level": "error",
  "type": "failure",
  "title": "Download failed: Artist - Song",
  "body": "No match on any source",
  "text": "No match on any source",
  "fields": {},
  "progress": null
}
```

`title`, `body` and `type` are what an [Apprise API](https://github.com/caronc/apprise-api) server's `/notify/<key>` takes, so pointing the webhook at one reaches every service Apprise supports. `progress` is `[done, total]` while a task runs.

## Discord commands

With **Answer commands** on, the bot answers these in its channel:

| Command          | Answer                                                                                                                                                                       |
| ---------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/help`          | The list of commands.                                                                                                                                                        |
| `/status`        | Every long task running now with its progress, and the download queue's counts.                                                                                              |
| `/progress task` | One task: Doctor, Library upgrade, Star ratings, Wanted catch-up, Loudness scan, Low bitrate search, Upgrade YouTube downloads, Playlist and album covers or Download queue. |
| `/queue`         | The download queue: downloading, waiting, done, failed, and what is downloading.                                                                                             |
| `/doctor`        | The Doctor's running or last job.                                                                                                                                            |
| `/upgrade`       | The Library upgrade's running or last run.                                                                                                                                   |
| `/lyrics`        | What the lyrics part of the last Library upgrade found: added, none found, failed, still to go.                                                                              |
| `/ratings`       | The running or last star ratings run, and when the next scheduled one is due.                                                                                                |
| `/wanted`        | The Wanted catch-up job.                                                                                                                                                     |

The commands only **read**: nobody in Discord can start, stop or change anything in Downtify. The bot answers only in the channel set in **Channel ID** (elsewhere it replies, visible only to the asker, that it is not listening there). To limit it to some people, list their Discord user IDs in **Allowed users** (right-click a user → **Copy User ID** with Developer Mode on).

::: tip
If the bot shows **Stopped** with "Discord rejected the bot token", the token was reset or mistyped: paste a new one and save.
:::

## API

All admin only:

| Request                                  | What it does                                                                                                                |
| ---------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| `GET /api/notifications`                 | The settings (each secret only as `<name>_set`), the last error of each channel and the bot's state.                        |
| `PUT /api/notifications`                 | Save `{settings, clear}`. A blank secret keeps the saved one; `clear` lists secrets to remove, such as `discord.bot_token`. |
| `POST /api/notifications/summary` | Send the weekly summary now, to the channels that have it ticked. `400` with `nobody_listens` when none has. |
| `POST /api/notifications/test/{channel}` | Send a test message on `discord`, `ntfy`, `gotify` or `webhook`, with `{channel: {...}}` as unsaved values.                 |
