---
icon: lucide/youtube
---

# Upgrade YouTube downloads

YouTube and YouTube Music give about **128–160 kbps** audio. Downtify saves it in your chosen format, such as MP3 320, but the label can't add back what the source didn't have: the file says 320 kbps, the sound is still about 128. Real 320 kbps copies come from Soulseek (slskd).

**Upgrade YouTube downloads** finds those songs and replaces each one with a real copy from Soulseek, **automatically**: there is nothing to review. Every replaced file goes to the [music trash](music-trash.md), so you can undo it. When Soulseek has no copy good or sure enough, the song is simply left as the YouTube copy, and the page says why.

Only admins can use it (see [Users & Sign-in](users.md#admins-and-users)). It needs [slskd](slskd-navidrome.md) and the [music trash](music-trash.md).

## Opening it

Open it from **Maintenance → Upgrade YouTube downloads**.

Opening the section reads and writes nothing. Nothing is replaced until you press **Start** (or turn on **Keep going each night**).

## What it finds

- **Songs Downtify downloaded from YouTube or YouTube Music.** Downtify remembers where each download came from.
- **Older lossy songs with no known source** (downloaded before Downtify kept track). Each is checked **once**, by listening to where its high frequencies stop and to how it was made: a YouTube conversion, or a cutoff around 16 kHz, gives away a low-quality origin whatever the label says. This needs FFmpeg on the server; without it, only songs with a known YouTube source are upgraded.

Songs from Soulseek, Deemix or a music folder are left alone, and so are lossless files (FLAC). A song whose sound is already good shows under **Already good** and isn't checked again.

## How a song is upgraded

For each song, Downtify searches Soulseek the same way the [Low-bitrate report](low-bitrate-report.md) does, and only takes a copy that is **better than the song's real quality** (about 128 kbps for YouTube songs): an MP3 at 320 kbps first, then 256 kbps and up, then other lossy formats at 256 kbps and up. Lossless copies are not used, and a format in **Formats to avoid** ([Download settings](download-settings.md)) never is.

When the match is clear, Downtify downloads the copy and checks it: readable audio, the right song, about the same length, really better than your song, and **its own sound must not give it away as low quality too**. A copy that passes replaces the song exactly as **Replace** does in the Low-bitrate report: same tags, cover and lyrics, every playlist, like and rating moved onto it, and the old file in the music trash of the admin who pressed **Start**.

A copy whose sound can't be judged either way is taken too: it already passed every other check. When the only matches are loose (for example a file name with no artist, which could be another version), nothing is downloaded and the song is left as the YouTube copy, under **Only weak matches**.

Downtify goes easy on slskd: one song at a time, half a minute between two songs, and no upgrading while your own downloads are running or waiting in the [download queue](download-queue.md). A paused download queue holds it too, even when it's empty: the page then says **Waiting: your download queue is paused**, with a button to the queue. With [Slots for maintenance](download-settings.md#slots-for-maintenance) on, it works on that many songs at once in slots of its own, and stops waiting for your downloads (a paused queue still holds it).

In [Focus mode](maintenance.md#focus-mode) your own downloads wait, and the upgrade gets every download slot. It finishes the song it is on first. It never works on more songs at once than slskd accepts: 8 for each kind of slot ([Parallel downloads](download-settings.md#parallel-downloads) and [Slots for maintenance](download-settings.md#slots-for-maintenance)), so 16 at most.

## Running it

- **Start** begins a run in the background. You can leave the page; the run carries on, and it picks up again by itself after a restart.
- **Stop** stops right away: a song still downloading is cancelled and waits for the next run (a copy already downloaded is still put in place).
- **Keep going each night** works through up to 200 of the songs that are left, every night at 3:00 (server time). It is off by default.

While a run goes, the page shows the song being worked on (or **Waiting for your downloads to finish**) and, the first time, how many songs with no known source have been checked. The counts show how many songs were **Found**, and how many are **Waiting**, **Upgraded** and **Left as the YouTube copy**.

The **Queue** page shows the run too: **Upgrading YouTube downloads**, how many songs are left, the song being worked on, and a link to this page. When it isn't running but **Keep going each night** is on, a quiet line says it runs each night at 3:00.

If slskd stops answering, or drops off the Soulseek network, the run stops and says so; the song it was on is tried again next time. Nothing runs in [library-only mode](library-only.md).

## Songs left as the YouTube copy

**Left as the YouTube copy** groups, by reason, the songs Soulseek had no good or sure copy for. They stay exactly as they were. Each reason says what may help, and **Show songs** lists them (the first 1,000 of a reason). For the reasons that mean no copy was found or accepted, each song's line says when it was tried and with which settings, and **Other settings than now** marks the songs tried with settings that have changed since. These songs are never tried again by themselves, not on the next run, not at night and not when settings change: press **Try again** on a group, or **Try again all**, or start a [recheck](#rechecking), when you want another look.

| Reason                           | What may help                                                                                                                                                |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Nobody shared it**             | Try again later; a longer **Normal search** time limit gives searches more time                                                                                         |
| **No copy matched the song**     | Check the song's tags; no setting changes this; other versions (mix, edit, live, remix…) are skipped on purpose, so a wrong version never replaces your song |
| **Only weak matches**            | Try again later: a better-named copy may turn up                                                                                                             |
| **Match not close enough**       | Try again later; no setting changes this                                                                                                                     |
| **No copy good enough**          | Fewer **Formats to avoid**                                                                                                                                   |
| **No copy better than yours**    | Nothing: **Try again all** skips it                                                                                                                          |
| **The search didn't work**       | Try again; a longer **Normal search** time limit                                                                                                                      |
| **No title or artist**           | Add them to the file; **Try again all** skips it                                                                                                             |
| **The download didn't finish**   | Try again later; a longer **Normal search** time limit or **Queued timeout**                                                                                            |
| **The copy was low quality too** | Try again: another copy may be real                                                                                                                          |

**Normal search** (the time limit) and **Queued timeout** are in **Settings → Downloads & files → slskd quality**; **Formats to avoid** is in **Settings → Downloads & files**. The other reasons (a wrong song or length in the copy, the music trash refusing the song, a file that couldn't be written) say on the page what to do.

## Rechecking

When Soulseek had no good enough copy, Downtify remembers **when** it looked and **which settings** it judged by: the formats allowed (MP3, M4A, OGG and Opus, minus **Formats to avoid**), the length tolerances, and this job's fixed minimum of 256 kbps. **Show songs** says it on each song's line. Songs tried before Downtify saved settings show only the date.

**Recheck songs with no slskd copy** looks on Soulseek again for these songs, with your settings as they are now. It covers the reasons that mean no copy was found or accepted: **Nobody shared it**, **No copy matched the song**, **Only weak matches**, **Match not close enough**, **No copy good enough**, **No copy better than yours**, **The copy was low quality too**, **Wrong song in the copy**, **Different length** and **Not readable audio**. Failed searches and downloads, missing tags and write errors stay with **Try again**.

- Choose **All**, **Tried before a date** (the start of that day, where you are) or **Tried with other settings than now**. The button says how many songs that is, for example **Recheck 12 songs**. Songs tried before Downtify saved settings aren't in the third choice; the page says how many there are.
- Nothing is rechecked until you press the button: not after a settings change, not at night and not after an update.
- A recheck is a job on the [Maintenance](maintenance.md) queue: it waits its turn like the others, and only one recheck waits at a time (a new choice replaces the waiting one). It needs slskd and the music trash, like **Start**. **Stop** works as for a run.
- It tries only the songs your choice picked when you pressed the button. It never takes waiting songs and never looks for new ones. After a restart it carries on with the songs left; after **Stop**, the rest stay as they were until you recheck again.
- A better copy replaces the song as in a normal run: the old file goes to the [music trash](music-trash.md). What counts here: **Formats to avoid** and the length tolerances. This job always needs at least 256 kbps, whatever your slskd minimum bitrate says.

## Undoing an upgrade

**Recently upgraded** lists the last songs replaced. Open the **Trash** (**Open the trash**) and restore the old file; it comes back next to the new copy. Delete the new copy from the Library if you don't want it.

## API

| Method | Path                                   | Description                                                                |
| ------ | -------------------------------------- | -------------------------------------------------------------------------- |
| `GET`  | `/api/library/youtube-upgrade`         | Counts, reasons, whether a run goes, the nightly switch                    |
| `GET`  | `/api/library/youtube-upgrade/files`   | The songs in one state (`?status=failed`, `upgraded`, … and `&reason=`)    |
| `POST` | `/api/library/youtube-upgrade/start`   | Start a run (`409` when slskd or the music trash is off)                   |
| `POST` | `/api/library/youtube-upgrade/stop`    | Stop now (a song still downloading waits)                                  |
| `POST` | `/api/library/youtube-upgrade/retry`   | Try failed songs again (`{"reasons": [...]}` for some reasons)             |
| `GET`  | `/api/library/youtube-upgrade/recheck` | How many songs a Recheck would try (`?which=all`, `before` or `different`) |
| `POST` | `/api/library/youtube-upgrade/recheck` | Start a Recheck (`{"which": "all"}`; `409` when no song matches)           |
| `PUT`  | `/api/library/youtube-upgrade/nightly` | Turn **Keep going each night** on or off (`{"on": true}`)                  |
