---
icon: lucide/youtube
---

# Upgrade YouTube downloads

YouTube and YouTube Music give about **128–160 kbps** audio. Downtify saves it in your chosen format, such as MP3 320, but the label can't add back what the source didn't have: the file says 320 kbps, the sound is still about 128. Real 320 kbps copies come from Soulseek (slskd).

**Upgrade YouTube downloads** finds those songs and replaces each one with a real copy from Soulseek, **automatically**. Every replaced file goes to the [music trash](music-trash.md), so you can undo it. When a song can't be upgraded, the page says why and what may help.

Only admins can use it (see [Users & Sign-in](users.md#admins-and-users)). It needs [slskd](slskd-navidrome.md) and the [music trash](music-trash.md).

## Opening it

In the **Library**, open **Upgrade library** and press **Open** under **Upgrade YouTube downloads**.

Opening the page reads and writes nothing. Nothing is replaced until you press **Start** (or turn on **Keep going each night**).

## What it finds

- **Songs Downtify downloaded from YouTube or YouTube Music.** Downtify remembers where each download came from.
- **Older lossy songs with no known source** (downloaded before Downtify kept track). Each is checked **once**, by listening to where its high frequencies stop and to how it was made: a YouTube conversion, or a cutoff around 16 kHz, gives away a low-quality origin whatever the label says. This needs FFmpeg on the server; without it, only songs with a known YouTube source are upgraded.

Songs from Soulseek, Deemix or a music folder are left alone, and so are lossless files (FLAC). A song whose sound is already good shows under **Already good** and isn't checked again.

## How a song is upgraded

For each song, Downtify searches Soulseek the same way the [Low-bitrate report](low-bitrate-report.md) does, and only takes a copy that is **better than the song's real quality** (about 128 kbps for YouTube songs): an MP3 at 320 kbps first, then 256 kbps and up, then other lossy formats at 256 kbps and up. Lossless copies are not used, and a format in **Formats to avoid** ([Download settings](download-settings.md)) never is.

When the match is clear, Downtify downloads the copy and checks it: readable audio, the right song, about the same length, really better than your song, and **its own sound must not give it away as low quality too**. A copy that passes replaces the song exactly as **Replace** does in the Low-bitrate report: same tags, cover and lyrics, every playlist, like and rating moved onto it, and the old file in the music trash of the admin who pressed **Start**.

When Downtify isn't sure (a match that may be another version, or a copy whose sound can't be checked for sure), the song waits under **For review** instead.

Songs are done one at a time, with a short pause between them, so downloads keep their slots.

## Running it

- **Start** begins a run in the background. You can leave the page; the run carries on, and it picks up again by itself after a restart.
- **Stop** stops after the song it's working on.
- **Keep going each night** works through up to 200 of the songs that are left, every night at 3:00 (server time). It is off by default.

While a run goes, the page shows the song being worked on and, the first time, how many songs with no known source have been checked. The counts show how many songs were **Found**, and how many are **Waiting**, **Upgraded**, **Couldn't upgrade** and **For review**.

If slskd stops answering, or drops off the Soulseek network, the run stops and says so; the song it was on is tried again next time. Nothing runs in [library-only mode](library-only.md).

## When a song can't be upgraded

**Couldn't upgrade** groups the songs by reason. Each reason says what may help, often an slskd setting, and **Show songs** lists them. A song that failed isn't tried again on every run: press **Try again** on a group, or **Try again all**. Saving the slskd settings also lets these songs be tried again on the next run; nothing starts by itself.

| Reason                           | What may help                                                        |
| -------------------------------- | -------------------------------------------------------------------- |
| **Nobody shared it**             | Try again later; a longer **Total timeout** gives searches more time |
| **No copy matched the song**     | Check the song's tags; no setting changes this                       |
| **Match not close enough**       | Try again later; no setting changes this                             |
| **No copy good enough**          | Fewer **Formats to avoid**                                           |
| **No copy better than yours**    | Nothing: **Try again all** skips it                                  |
| **The search didn't work**       | Try again; a longer **Total timeout**                                |
| **No title or artist**           | Add them to the file; **Try again all** skips it                     |
| **The download didn't finish**   | Try again later; a longer **Total timeout** or **Queued timeout**    |
| **The copy was low quality too** | Try again: another copy may be real                                  |
| **You rejected the copy**        | **Try again** on the group; **Try again all** skips it               |

**Total timeout** and **Queued timeout** are in **Settings → Audio sources → Fine-tune quality and matching**; **Formats to avoid** is in **Settings → Downloads & files**. The other reasons (a wrong song or length in the copy, the music trash refusing the song, a file that couldn't be written) say on the page what to do.

## For review

Each song under **For review** shows why Downtify wasn't sure and the copy it found: quality, size, the user sharing it and how well it matched. **Accept** downloads the copy if needed, checks it, and replaces the song (a copy whose sound shows it is low quality is still refused). **Reject** keeps your file as it is, and the song moves to **Couldn't upgrade** as **You rejected the copy**.

## Undoing an upgrade

**Recently upgraded** lists the last songs replaced. Open the **Trash** (**Open the trash**) and restore the old file; it comes back next to the new copy. Delete the new copy from the Library if you don't want it.

## API

| Method | Path                                         | Description                                                    |
| ------ | -------------------------------------------- | -------------------------------------------------------------- |
| `GET`  | `/api/library/youtube-upgrade`               | Counts, reasons, whether a run goes, the nightly switch        |
| `GET`  | `/api/library/youtube-upgrade/files`         | The songs in one state (`?status=failed`, `review`, …)         |
| `POST` | `/api/library/youtube-upgrade/start`         | Start a run (`409` when slskd or the music trash is off)       |
| `POST` | `/api/library/youtube-upgrade/stop`          | Stop after the current song                                    |
| `POST` | `/api/library/youtube-upgrade/retry`         | Try failed songs again (`{"reasons": [...]}` for some reasons) |
| `POST` | `/api/library/youtube-upgrade/review/accept` | Accept a song's copy (`{"file": ...}`)                         |
| `POST` | `/api/library/youtube-upgrade/review/reject` | Reject a song's copy (`{"file": ...}`)                         |
| `PUT`  | `/api/library/youtube-upgrade/nightly`       | Turn **Keep going each night** on or off (`{"on": true}`)      |
