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
- **No Navidrome plays.** Plays made in a Navidrome client aren't counted here.

## API

The web app uses [`GET /api/stats`](../api-reference.md#get-apistats), [`POST /api/stats/listens`](../api-reference.md#post-apistatslistens) and [`DELETE /api/stats/listens`](../api-reference.md#delete-apistatslistens); plays of library songs come in through [`POST /api/discover/listens`](../api-reference.md#post-apidiscoverlistens). They need a signed-in browser and only ever read or change the caller's own stats.
