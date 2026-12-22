---
icon: lucide/chart-column
---

# Stats

**Stats** shows what you listen to and what you download: your most played artists, albums and songs, your genres, how much you listened, and the songs you downloaded with the disk space they take. Open it from **Stats** in the sidebar (on a phone, under **More**). Every account has its own page, and nobody else sees it — admins included.

The period buttons at the top (**7 days**, **30 days**, **90 days**, **365 days** or **All time**) set what the whole page covers, and the page remembers the last one picked. A period ends today and counts in your own days: a song played at 23:30 counts on that day, wherever the server is.

## What the page shows

| Section | What it tells you |
|---------|-------------------|
| **Plays** | How many songs you played in the period |
| **Listening time** | The length of those songs added up |
| **Songs** / **Artists** | How many different songs and artists you played |
| **Downloaded** | How many songs you downloaded in the period that are still in the library |
| **Disk space** | How much room those songs take now |
| **Over time** | Your plays and the songs you downloaded per day (7 and 30 days), per week (90 days) or per month (365 days); for **All time**, whichever fits how long your history is. Hover a bar for its dates and numbers |
| **Top artists**, **Top songs**, **Top albums** | The ten you played most, with how often and for how long |
| **Genres** | Your plays by each song's genre, the twelve biggest by name and the rest added up |
| **Your downloads** | The artists you downloaded the most songs of in the period |

## Your year in music

At the top of **Stats**, a card opens **Your year in music** for the current year (**Your 2026 in music**) once you have played something in it, or for last year while this one has no plays yet. In January there is a card for the year that just ended too. The page (`/stats/year/2026`) has a year picker with every year you have plays in.

A year runs from 1 January to 31 December in your own days, like the periods above: a song played at 23:30 on New Year's Eve counts in the old year. The current year runs up to today.

| Section | What it tells you |
|---------|-------------------|
| **Minutes listened** | The length of every song that counted, added up (as for **Listening time**), with your plays and how many different songs, artists and albums you played |
| **Top artists**, **Top songs**, **Top albums** | The five you played most, with their covers from your library |
| **Top genres** | Your five biggest genres and their share of your plays |
| **Month by month** | Your plays per month; the **Biggest month** is the one with the most plays |
| **Busiest day** | The day you played the most songs |
| **Longest streak** | The most days in a row with at least one play |
| **First song of the year** | The first song that counted that year |
| **New to you** | The artists you played for the very first time that year: an artist you had played before, however long ago, isn't new |

The same rules as the rest of the page apply: what counts as a play, and the same song or album counted as one whatever its spelling.

::: info Your history starts with 3.15.0
Downtify keeps the songs you play since version 3.15.0. A year your history starts in says **Since** the day of your first play rather than pretending to be complete, and earlier years have no plays.
:::

### Play your year

**Play my year** plays the year as a full-screen story: your minutes, your months, your top artist, the top five artists, songs and albums, when you listen, a playful *listening personality*, and your image to save or share at the end. The button is there once a year has 10 plays.

The colours follow your covers. Tap or click the right side for the next slide and the left side for the one before; hold to pause. On a keyboard, use the arrow keys, `Space` to pause and `Esc` to close. With reduced motion turned on in your system, the backgrounds and effects stay still.

The slides come from [Rewind](https://github.com/giomustcode/navidrome-rewind), an open source project under the MIT licence, with your numbers and in Downtify's languages. Nothing is loaded from Rewind while you use Downtify; a weekly check in the Downtify repository proposes its updates for a coming version.

### Share your year

**Share** makes an image of your year: your top artist's picture, your top five artists and songs, your minutes listened and your top genre, in the app's accent colour, as a phone **Story** (1080 × 1920) or a **Square** (1080 × 1080). **Save image** downloads it as `downtify-2026.png`; on a phone that can share files, **Share** opens the share sheet.

The image is drawn in your browser: nothing is sent to the server, or anywhere else, unless you share it yourself. The picture is the artist's saved photo, else the cover of one of their songs in your library; the artist photos Downtify only shows on screen never go into the image.

## What counts as a play

A song counts once per play, after **half of it** (or **four minutes**, for long songs) has actually played — the same rule as [Discover](discover.md#what-counts-as-a-listen), and at the same moment. Skipping ahead to the middle doesn't count, songs shorter than 30 seconds never do, and podcast episodes don't count.

- **Library songs** count with the title, album, genre and length the library has for them when they play.
- **Streamed songs** — a song from a search or a pasted link that isn't in your library yet — count too, with what the player knows about them (most have no genre). They count only here: Discover keeps learning from your library.
- **The same song counts as one**, whether it played from its file or streamed before you downloaded it, and with or without `(Remastered)` or `feat.` in its title. Albums are grouped the same way, so `Dummy (Deluxe Edition)` and `Dummy` are one album.
- **The mobile apps** report the library songs they play the same way, including plays made offline and sent later; a play sent twice counts once.

**Listening time** adds up the full length of every song that counted, not the seconds you actually heard.

::: info Listening stats start with this version
Downtify only kept a count per artist for Discover before, not which songs you played, so plays count from the day you update. Until your first counted play the page says so, and the listening sections stay empty. Downloads go back further (see below).
:::

## Plays from Navidrome

If you also listen in Navidrome, or in an app connected to it, Downtify can count those plays too. An admin turns on **Count my Navidrome plays** on the **Stats** page; it shows once Navidrome is set up under **Settings → Navidrome**.

- **It needs Navidrome 0.64 or newer.** The connection check in **Settings → Navidrome** shows your version; with an older one, the switch says so and nothing is added.
- **Older plays can't be added.** Navidrome has kept the date of each play since version 0.59, so older plays can't be placed in a year and aren't added.
- **It reads the plays of one Navidrome user**, the one whose login is in Settings, and adds them to the stats of the admin who turned it on. Other accounts are not touched.
- **Every 30 minutes**, or at once with **Check now**. The first time, it adds everything Navidrome has kept.
- **No play counts twice.** A song you played in Downtify that also reached Navidrome within two minutes counts once.
- **They count in Stats and Your year in music only.** Discover doesn't learn from them, and they aren't sent on to ListenBrainz.
- **Navidrome decides what is a play**, by its own rule rather than the one above.

Turning it off keeps the plays already added. **Clear statistics** removes them, and they don't come back: only plays made after that are added.

## What counts as a download

Every song you brought into the library counts on the day it became yours: a download from the web app or an app, and the songs your own [watched playlists and artists](playlist-monitor.md) brought in. Asking for a song the library already had counts too — it is in your library from then on.

- **Only songs still in the library count.** A song deleted since doesn't, and **Disk space** is what the files take now.
- **A song several people downloaded** counts fully for each of them.
- **Songs from before accounts existed** were all given to the first admin on the day accounts came in, so that admin's **All time** shows them all on that day.
- **Reset usage** — an admin forgetting which songs you downloaded, under [Storage Quotas](storage-quotas.md) — empties this part of the page too.

For the whole library — its size, growth and every source — admins have [Storage & Usage](storage-usage.md).

## Clear statistics

**Clear statistics** (at the top of the page, once you have played something) deletes the list of songs you played, after asking you to confirm. Your listening stats then start again from zero. It doesn't touch your downloads, your library, your likes or Discover's own listening history — clear that one in Discover (**Hidden artists → Clear listening history**).

Your plays are kept until you clear them, so the yearly and all-time numbers stay complete; a play is a small row in the database. Deleting your account deletes them.

## Good to know

- **Private.** Each account sees only its own stats. An admin has their own page like everyone else and can't open anyone else's.
- **Web app only for now.** The mobile apps count plays, but don't show this page yet.

## API

The web app uses [`GET /api/stats`](../api-reference.md#get-apistats), [`GET /api/stats/year`](../api-reference.md#get-apistatsyear), [`POST /api/stats/listens`](../api-reference.md#post-apistatslistens) and [`DELETE /api/stats/listens`](../api-reference.md#delete-apistatslistens); plays of library songs come in through [`POST /api/discover/listens`](../api-reference.md#post-apidiscoverlistens). They need a signed-in browser and only ever read or change the caller's own stats. Admins turn on the plays from Navidrome with [`PATCH /api/stats/navidrome`](../api-reference.md#patch-apistatsnavidrome).
