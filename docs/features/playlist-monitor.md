---
icon: lucide/eye
---

# Playlist Monitor

The Playlist Monitor watches your favourite Spotify, public Deezer and YouTube Music playlists — and the artists you follow — and automatically downloads new tracks and new releases as they appear, hands-free.

There are two kinds of watch, each on its own tab of the Monitor page (**Playlists** and **Artists**, at `/monitor/playlists` and `/monitor/artists`):

| Watch        | Paste                                                   | Downloads                                               |
| ------------ | ------------------------------------------------------- | ------------------------------------------------------- |
| **Playlist** | A Spotify, public Deezer or YouTube Music playlist URL  | Every track in the playlist, then any track added later |
| **Artist**   | A Spotify **artist** URL, or a YouTube Music artist URL | The artist's whole discography, then every new release  |

Every watch shows the link it follows under its name, and a **Spotify**, **Deezer** or **YouTube Music** badge naming the service it was added from.

See [Artist Watch](#artist-watch) for how artist watches work.

Watches belong to whoever created them: each account follows its own playlists and artists (the same URL watched twice sweeps twice), and a sweep attributes its downloads to the watch owner. An admin sees every watch.

## How it works

Downtify keeps a background task running every 60 seconds. On each sweep it checks every enabled watch to see if it is due for inspection (based on its configured interval). When a _playlist_ is due, Downtify:

1. Fetches the full track list from Spotify, Deezer or YouTube Music
2. Compares it against the set of tracks already downloaded
3. Downloads any new tracks using the same pipeline as a manual download
4. Updates the M3U file for the playlist (if M3U generation is enabled)

The first check, which starts as soon as you add the watch, downloads everything already in the playlist; later checks download only what was added since. "Already downloaded" is tracked in a small SQLite database (`downtify_monitor.db` under `/data`; with PostgreSQL, in the PostgreSQL database), not by checking the downloads folder — so moving a downloaded file elsewhere on disk (into your own library layout, another drive, wherever) does **not** make Downtify think it's missing and re-download it on the next check.

With **Download again if the file exists** off (Settings → Downloads), a track that is new to the watch but already in your library is linked into the playlist instead of downloaded again. Downtify looks for it by its Spotify id first, then as the same song: the same ISRC, or the same lead artist and title (`feat.`/`with` credits and remaster tags folded away) with a length within 3 seconds. That second lookup matters for big, old playlists: Spotify sometimes swaps an entry for the same song under a new id (a re-release, a remaster, another market's copy), and without it the song would be downloaded a second time under its new name. A live version, a remix or an extended mix keeps its own title or length, so it still downloads.

A separate sweep runs every hour and checks whether each downloaded track's file is still available in the registered library folders: the downloads folder, the slskd source folder and **Existing music folders**, including read-only mounts. Tracks still present in a configured external folder keep their download records. Files no longer found in any of those locations are forgotten, so the track becomes eligible for download again on the next watch check after that hourly sweep, not instantly.

The external folder list is read again on every hourly sweep, so saving or reordering it takes effect without restarting Downtify. Removing a folder from Settings leaves its audio untouched, but watch records pointing only into that now-unmapped folder are no longer considered available.

A temporarily unavailable mount looks the same as deleted files, so a sweep that would forget at least 50 songs and at least a tenth of all of them forgets none: it looks like a folder that is away (a network share that didn't mount, a drive that's asleep), and forgetting them would make every watch download its songs again. The Monitor page then says how many are missing, with the first 50 of them; nothing downloads again until you decide. Once the folder is back, the next sweep finds them and the notice goes away by itself. If they really are gone, an admin clicks **Forget them** and their watches download them again.

Songs a sweep did forget are listed on the Monitor page too, for admins, under **Songs forgotten because their file is gone**: the file, the watch it belonged to and when (the newest 500, kept across restarts). **Clear list** empties it; that changes nothing else.

A watch is never checked twice at the same time. Adding a watch starts its first check immediately; if that check is still downloading when the next scheduled sweep comes around, the sweep skips the watch instead of starting a second, overlapping download of the same tracks.

## Adding a playlist

1. Open **Monitor** from the sidebar (on phones: **More → Monitor**) and stay on the **Playlists** tab
2. Paste a playlist URL:
   - Spotify: `https://open.spotify.com/playlist/…`
   - Public Deezer playlist: `https://www.deezer.com/playlist/…` (locale-prefixed links also work)
   - YouTube Music: `https://music.youtube.com/playlist?list=…` (a `www.youtube.com/playlist?list=…` link works too)
3. Choose a check interval (from 15 minutes to once a month)
4. Click **Watch playlist**

Each tab has its own box. Pasting an artist link into the Playlists tab (or a playlist link into Artists) doesn't add anything: the page says what kind of link it is and offers to move it to the right tab.

You can also start watching from a playlist's page: paste its link in the search bar and use **Watch for new tracks** (or **Watch for new releases** on a YouTube Music artist). Downloaded playlists in the Library offer the same action in their **⋯** menu. Watches added this way use a 6-hour interval — change it on the Monitor page. A playlist or artist you already watch shows **Watching** there instead; click it to open the watch's **Activity and songs** page or to **Stop watching** (downloaded songs stay in the library).

## Deezer playlists

Public Deezer playlists are watched like any other: paste the link on the **Playlists** tab, use **Watch for new tracks** on the playlist's page, or pick **Watch for new tracks** in the **⋯** menu of a playlist card in [Charts](charts.md). No Deezer account is needed, and every track is fetched, however long the playlist is. The songs download through your [audio sources](download-settings.md) like any other Deezer link, and the playlist gets its M3U file, cover art and Library entry as a Spotify one does — even with M3U files turned off, the Library keeps track of which songs belong to it. Only public playlists can be watched, and a Deezer **artist** link can be downloaded but not watched.

## Spotify mixes made for you

Daily Mixes, Discover Weekly, Release Radar, the mood, genre, decade and artist mixes, the radios and On Repeat are built by Spotify for one listener. Their link opens that listener's version only while they are signed in to Spotify. Downtify reads Spotify without an account (it never asks for your Spotify login), so for these links it gets the version Spotify shows someone who isn't signed in — often a completely different set of songs. Watching one downloads those songs, not yours.

Downtify recognises these playlists by their id and:

- asks before watching one (**Watch anyway** goes ahead with the signed-out version);
- shows a note on the link's page, above its songs;
- marks a watch of one with a **Personal mix** badge next to **Spotify** on the Monitor page and on the watch's page.

To keep your own version, copy its songs into a playlist you own on Spotify (select all, **Add to playlist**) and watch that playlist instead: a playlist you made is the same for everyone. Editorial playlists such as Today's Top Hits or "This Is …" are the same for everyone too and aren't flagged.

Or let the [Spotify companion](spotify-companion.md) read your own version: an optional browser extension that runs where you're signed in to Spotify, so your Spotify sign-in never reaches Downtify.

### Private Spotify playlists

Spotify shows a private playlist only to people signed in who may see it; signed out, its link looks like a deleted playlist's. Downtify says so when you paste one or watch one. Make the playlist public in Spotify (**…** → **Make public**), or turn on the [Spotify companion](spotify-companion.md#private-playlists), which reads it from a browser where you're signed in.

If a mix was watched before, its **Activity and songs** page (see [below](#activity-and-storage-per-watch)) lists the songs it brought in, so you can find and delete the ones that don't belong.

## YouTube Music playlists

Use a YouTube Music playlist for songs that aren't on Spotify: remixes, live sets, covers, uploads by promo channels. Each track is downloaded from **the exact video in the playlist**. Downtify doesn't search for it again, so what you get is what you added to the playlist.

- **All tracks are fetched**, however long the playlist is. Deleted or private videos are skipped.
- **Songs YouTube Music greys out are still downloaded.** Playlists made by converters and importers (Soundiiz, TuneMyMusic and the like) often list songs as plain YouTube uploads that YouTube Music shows as unavailable and gives no song id. Downtify finds the video from the entry's thumbnail and downloads it like any other, so such a playlist doesn't come out empty. A video that has really been deleted or made private can't be downloaded: when YouTube Music flags it as such it is skipped, and when it gives nothing but a thumbnail the track shows as failed in the queue.
- **Artist and title come from the video title.** Many playlist entries are uploads credited to the channel that posted them (e.g. `MrSuicideSheep`), and the real credit is in the title, like `Bronze Whale - Patterns`. For anything that isn't a catalogue release, Downtify splits `Artist - Title` into the file name and tags. It also drops suffixes like `(Official Video)` or `[Lyrics]`. A part after the dash that names a version (`Yellow - Live at Glastonbury`) stays in the title. Catalogue tracks (official audio, or anything filed under an album) keep YouTube Music's own artist and title.
- **Not every `list=` link is a playlist.** An album's `OLAK5uy_…` link is still downloaded as an album. A `watch?v=…&list=…` link is the one song that was playing. A radio mix (`list=RD…`) has no fixed track list and can't be watched.

## Artist Watch

Instead of building a playlist per artist, paste an artist link and Downtify follows their whole catalogue. Add one from the **Artists** tab of the Monitor page — paste the URL, pick an interval, click **Watch artist**. Artist watches show a release count instead of a track count.

No link at hand? **Type the artist's name** in the same box instead. The YouTube Music artists with that name show up under it as you type, each with its photo and a link to its profile, so a namesake is easy to spot; **Follow this artist** watches the one you pick. A **Spotify user link** (`open.spotify.com/user/…`) is a listener's account, not an artist: pasting one opens a warning that explains the difference and offers to search the name instead, and the server refuses it with the same explanation.

Accepted URLs:

- A Spotify artist URL (`https://open.spotify.com/artist/…`)
- A YouTube Music artist URL, by channel (`https://music.youtube.com/channel/UC…`) or by handle (`https://music.youtube.com/@HenriqueeJuliano`)

A handle is resolved to the artist's channel when you add the watch, so the same artist pasted by handle and by channel URL is recognized as one watch. A handle that doesn't belong to a YouTube Music artist is rejected.

On each sweep Downtify lists the artist's discography, compares it against the releases it has already processed, and downloads every track of anything new. A steady-state sweep costs one request per catalogue — tracklists are only fetched for releases it hasn't seen before.

The discography is read from **Deezer** as well as YouTube Music, because YouTube Music's artist page doesn't always list everything: Drake's leaves out _Views_, for example. The Deezer artist is found by name on the watch's first check (the most followed one with exactly that name) and kept from then on. A release both catalogues list is downloaded once: its songs are linked to the files the other one brought in. Deezer also lists the singles an artist is only a guest on, like another artist's `Song (feat. Drake)`; those are skipped, while a release the artist shares top billing on (a joint album or single) is downloaded. If one catalogue doesn't answer, the sweep goes ahead with the other. When an existing **New releases only** watch reads Deezer for the first time, everything Deezer lists at that point is skipped too, like the back catalogue was. To read only what YouTube Music lists, turn off **Artist Watch also reads Deezer** in Settings → Downloads (setting `artist_watch_deezer`, on by default). Turned on again later, Deezer's releases are new to every watch, so the next check goes through all of them: the songs the library already has are linked, the others downloaded.

**MusicBrainz** (musicbrainz.org, the open music encyclopedia Lidarr is built on) fills in what both of them miss: mixtapes, older and rarer releases. Each of its _release groups_ is one album, EP or single with all of its editions; Downtify downloads one official edition of each: explicit rather than clean, the one with the most tracks (a deluxe edition holds the standard one). A group with no official edition (a bootleg: a big rapper has dozens of fan-made "street" compilations of songs he already released) is skipped. A group YouTube Music or Deezer already lists under the same name and type is left to them. The MusicBrainz artist is found on the watch's first check through the artist's Deezer page or YouTube Music channel (MusicBrainz links to both), else by name, but only when exactly one artist has exactly that name, and kept from then on. As with Deezer, the groups an artist is only a guest on (`Song (feat. Drake)`) are skipped. Mixtapes and soundtracks are downloaded; live albums, compilations, remixes, DJ mixes and demos, which mostly repeat the artist's songs, are not. MusicBrainz asks for at most one request a second, so a big artist's first check takes a few minutes; later checks cost a request or two. Turn it off with **Artist Watch also reads MusicBrainz** in Settings → Downloads (setting `artist_watch_musicbrainz`, on by default); turned on later, the next check goes through every release group it adds. Under that switch, **MusicBrainz release kinds** picks the kinds every watch downloads unless it picks its own on its page (setting `artist_watch_musicbrainz_kinds`: `["mixtape", "soundtrack"]`; also `live`, `compilation`, `remix`, `dj-mix`, `demo`).

::: info Why the discography comes from YouTube Music
Spotify's public embed exposes an artist's name and a top-tracks preview, but **not** their discography — reading that would need Spotify API credentials, which Downtify deliberately doesn't use. So a Spotify artist link is resolved to its name and matched to the same artist on YouTube Music, which is also where the audio is fetched from. The upside: every release Downtify can see is one it can actually download. The trade-off: the link follows the YouTube Music artist with exactly that name (case and punctuation aside), YouTube Music's best match when several share it. For a common name, check that the watch is the artist you meant, and paste the YouTube Music artist URL directly if it isn't. A Spotify artist whose exact name no YouTube Music artist has is followed through MusicBrainz instead when MusicBrainz links that Spotify page to one artist; otherwise paste the YouTube Music artist URL or, for an artist YouTube Music doesn't have at all, their MusicBrainz artist page (`https://musicbrainz.org/artist/…`). Downtify doesn't guess. A watch added from a MusicBrainz link shows a **MusicBrainz** badge and reads its releases from MusicBrainz (and Deezer, when that setting is on) even with **Artist Watch also reads MusicBrainz** off; YouTube Music isn't asked, and each song is searched for like any other MusicBrainz release.
:::

::: warning The first sweep downloads the whole back catalogue
Adding an artist queues **every** release they have, which for a prolific artist can be hundreds of albums and singles. Set **[Delay between downloads](download-settings.md#delay-between-downloads)** before adding a batch of artists, or you're very likely to get rate-limited — or turn on **New releases only** (below) to skip the back catalogue entirely.
:::

### Choosing what to download

Below the link box on the **Artists** tab (and in a watch's **Edit** dialog) two options decide what an artist watch downloads:

| Option                               | What it does                                                                                                                                                                                                        |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Download: Albums / Singles / EPs** | Only releases of the ticked kinds are downloaded. All three are on by default; at least one has to stay on. The kind is YouTube Music's own label for each release — a release it doesn't label counts as an album. |
| **New releases only**                | Everything the artist has already released when the watch starts is skipped; only what comes out after that is downloaded. Off by default.                                                                          |

How they behave when you change them later:

- **Turning a kind on** downloads that kind's releases the next time the watch is checked — its back catalogue too, unless **New releases only** is on (then only the ones released since the watch started, or since the option was turned on). Releases of a kind that is off are never recorded, so nothing is lost by switching a kind off for a while.
- **Turning New releases only on** for an existing watch records everything out at that point as skipped; releases already downloaded stay as they are.
- **Turning it off** downloads the releases it skipped (of the ticked kinds) on the next check.
- Saving either option in the **Edit** dialog checks the watch right away, instead of waiting for its next scheduled check.

"Skipping" the existing releases needs one successful look at the artist's discography: if YouTube Music returns an empty list (which is more often a hiccup than an artist with nothing out), nothing is recorded and the next check tries again, so a bad answer can never make the back catalogue download later. Pointing a **New releases only** watch at a different artist skips that artist's back catalogue the same way.

The Monitor list shows a watch's filters under its link when they're not the defaults (e.g. **Albums** · **New only**).

A release is only recorded as processed once every one of its tracks is accounted for, so a track that fails on a transient error is retried on the next sweep rather than being skipped forever. Tracks that already downloaded are never fetched twice.

A song the library already has is linked instead of downloaded again, even under another name. That covers a song downloaded from a playlist (named from Spotify, where YouTube Music writes `(feat. …)` for Spotify's `(with …)`), a single that is also on the album, and an album's deluxe edition. Two songs count as the same when their first artist and their title match, with `(feat. …)`, `(with …)`, remaster tags and Deezer's `(Album Version)` / `(Explicit Version)` ignored, and their lengths are within 3 seconds, so a live version or a remix is still downloaded. When a _different_ song already has the file name a track would get (two albums' `Intro`, with files organized by artist but not by album), the track is saved with the album's name added, as `Intro (Album)`. A downloaded track counts once its title, album, artist and track number match the release and its length is within the allowance the download itself used (10 seconds or 15 % by default), since a catalogue often lists a length a few seconds off the audio.

To give every release its own copy instead — so a greatest hits or a deluxe edition is complete on its own, in its own folder — turn on **Keep every album complete** in Settings → Downloads. A song the library has from another release is then downloaded again for each release it's on (saved as `Song (Album)` when its file name is taken), which uses more disk space. It is about different releases: an album that YouTube Music and Deezer both list is still one release, downloaded once.

Artist watches don't generate M3U files — the tracks are laid out by your [file organization](file-organization.md) settings rather than as a playlist.

### Suggested artists

Under the list of artist watches, the **Artists** tab suggests artists to follow, in two lists:

| List                        | Who is in it                                                                                                                                                                                                                             |
| --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Based on your listening** | The artists you play the most: your own listens, the ones [Discover](discover.md) counts. Recent plays count more: a play's weight halves every 45 days, so an artist you played a lot last year ranks below one you play every day now. |
| **Based on your library**   | The artists with the most tracks, then albums, in the library you can see.                                                                                                                                                               |

Artists you already watch (paused watches too) and compilation names such as **Various Artists** are left out. Each list shows 20 artists at a time; **Show more** loads the next ones. The lists are your own, an admin's too: another account's listens never show up. An artist an admin hid from users stays out of a user's lists, as it does out of their Library.

Loading the lists searches nothing. **Follow** looks the name up on YouTube Music, where an artist watch follows the artist:

- when exactly one artist there has that name, the watch is added right away, with the interval and the **Download** / **New releases only** options set in the box above;
- otherwise (namesakes, or no artist with exactly that name) a dialog shows the YouTube Music artists found, each with its photo and a link to its profile. Pick one with **Follow this artist**, or choose **Paste a link** to paste the artist's link in the box above yourself.

Suggestions only pick which artist to watch: the songs still download from your [audio sources](download-settings.md) as usual.

### From an artist's Library page

An artist's page in the Library (`/library/artist`) has a **Watch artist** button, so you can follow an artist you already have without looking up their link. It looks the name up on YouTube Music the same way **Follow** does above:

- when exactly one artist there has that name, the watch is added right away. It is checked daily and has **New releases only** on, since the library already holds their earlier music;
- otherwise (namesakes, no artist with exactly that name, or the lookup failed) a dialog shows the YouTube Music artists found, each with its photo and a link to its profile, plus a box for a Spotify or YouTube Music artist link. The **Download** and **New releases only** options at the top apply to whichever you follow.

When you already watch an artist of that name, the button reads **Watching** as soon as the page opens, and so does it once the server has added the watch. Click it for the watch's **Activity and songs** page, the **Monitor** page (to change the interval and options) or **Stop watching**, which asks first and keeps the songs already downloaded. Only your own watches count: an admin sees everyone's on the Monitor page, but another user's watch of the same artist doesn't turn the button. A refusal (the server can't find the artist, say) shows in the dialog instead. It isn't shown in [library-only mode](library-only.md) or on the **Various Artists** page.

## Check intervals

| Label          | Minutes      | Best for                            |
| -------------- | ------------ | ----------------------------------- |
| Every 15 min   | 15           | Frequently updated playlists        |
| Every 30 min   | 30           |                                     |
| Every hour     | 60 (default) | Most playlists                      |
| Every 3 hours  | 180          |                                     |
| Every 6 hours  | 360          |                                     |
| Every 12 hours | 720          |                                     |
| Every day      | 1 440        | Slowly changing playlists           |
| Every 3 days   | 4 320        |                                     |
| Every week     | 10 080       | Playlists updated weekly            |
| Every 2 weeks  | 20 160       |                                     |
| Every month    | 43 200       | Archive or rarely updated playlists |

You can change the interval of an existing playlist at any time from the monitor card without removing and re-adding it, or for many watches at once (see [Changing many watches at once](#changing-many-watches-at-once)).

## Managing monitored playlists

Each tab lists only its own kind of watch. A playlist shows its picture: the cover saved beside its M3U when there is one, else the one Spotify, Deezer or YouTube Music shows for it (looked up once and remembered for a day); an artist shows their photo. Above the list:

- **Filter** — type part of a name or of the link (e.g. a playlist id) to narrow the list
- **All / Paused** — show only paused watches
- **Check all now** — check every active watch in the current tab
- A strip with how many songs came in over the chosen period (**7 days**, **30 days** or **90 days**) and, across every watch, how many songs they hold, the space those take **On disk** and how many are **In more than one watch** — see [Activity and storage per watch](#activity-and-storage-per-watch)

On each row:

- **Active** switch — pause or resume the watch without removing it
- **Checks** — how often it's checked
- **Check now** (↻) — check it immediately, outside the schedule
- **Activity** — new songs over the chosen period, the average per week and whether that pace is rising or falling; click it to open the watch's own page
- **Storage** — the space taken by the songs only this watch holds, plus how many it shares with other watches
- **Edit** (✎) — see and change the watch's link, interval and active state (see [Editing a watch](#editing-a-watch))
- **⋯** — **Activity and songs** (the watch's own page), pause/resume, copy the link, open the original, or **Stop watching** (the record is deleted; downloaded files are kept)

**Activity** and **Storage** are columns like the others: hide or resize them from **Columns**.

### Changing many watches at once

Click **Select** above the list to put a box on every row. Tick the watches to change — hold **Shift** while clicking to tick every watch between two clicks — or use **Select all shown**, which takes the search and the **All / Paused** filter into account. A bar above the list then applies one change to every ticked watch:

- **Change checks to…** — the same check interval for all of them
- **Pause** / **Resume**
- **Check now** — check the active ones straight away
- **Stop watching** — after a confirmation; downloaded files are kept

It works the same on the **Playlists** and **Artists** tabs. Ticked watches stay ticked while you change the search, so you can gather them from several searches. **Done** (or **Esc**) leaves the selection; switching tabs clears it.

### Editing a watch

Click a watch's **Edit** button (✎). Clicking its name, or anywhere else on its row that isn't a button, opens the watch's own page instead. The dialog shows the full link being followed, with **Copy link** and **Open original**, plus when the watch was added, when it was last checked and how many tracks or releases it has. You can change:

- **Link** — must be the same kind of link (a playlist for a playlist watch, an artist for an artist watch):
  - Another link to the **same** playlist or artist (for example with a different `?si=` share code, or the YouTube Music link instead of the `www.youtube.com` one) only updates the stored address. Nothing else changes.
  - A link to a **different** playlist or artist points the watch at it. The watch keeps its interval and active state, but takes the new name and starts over: its download or release history is cleared and, if it's active, it's checked straight away. Tracks already in your library aren't downloaded again, and files from the previous target stay where they are.
  - A link to something that's already watched is refused.
- **Check every** and **Active**.

This is handy for "live" playlists that get replaced: open the watch to check which playlist it really follows, and paste the new one if it changed.

## Watches that can't be read

Each check starts by reading the playlist's songs (or the artist's releases). When that fails — the playlist was deleted or made private, the service changed, or it didn't answer — the watch gets no new songs, and that used to show only in the log.

Now, after three failed checks in a row:

- the watch shows a red **Can't read** badge on the Monitor page (hover it for the reason, since when, and the error), and its page says why;
- the **Can't read** filter next to **All** lists just those watches;
- the **Watch** [notification](notifications.md) says so, once.

The reason is a best guess from the error: _not found — deleted or made private?_, _the service did not answer_, or _Spotify changed its player_. The first check that reads it again clears the badge, with a "works again" message if the alert went out. The counts are kept in `<data>/watch_reads.json`, so they survive a restart; deleting a watch forgets its count.

## Sorting

The **Sort by** control above the list orders the current tab by:

| Field                       | Notes                                                   |
| --------------------------- | ------------------------------------------------------- |
| Date added                  | Default — newest first                                  |
| Name                        | Alphabetical                                            |
| Last checked                | Most recently checked first; never-checked watches last |
| Check frequency             | Least frequent (longest interval) first                 |
| Number of tracks / releases | Most first                                              |
| Recent activity             | New songs over the chosen period                        |
| Average rate                | New songs per day over the period                       |
| Storage growth              | Space taken by the new songs of the period              |
| Storage only in it          | Space taken by the songs no other watch holds           |
| Songs downloaded            | Songs on disk that the watch itself downloaded          |
| Progress                    | Share of its songs downloaded                           |
| Failed songs                | Most failed songs first                                 |

The button next to it flips between ascending and descending order. The choice is remembered in the browser, and it only changes the list — not check order or scheduling.

## Choosing a daily sync time

By default, a playlist checked every day (or week / 2 weeks / month) syncs at whatever time it was originally added or last checked — there's no guaranteed time of day. To pin day-or-longer syncs to a specific hour (e.g. run overnight at 3 AM instead of whenever), set the `DOWNTIFY_MONITOR_SYNC_TIME` environment variable together with `TZ`. See [Environment Variables](../getting-started/environment-variables.md#playlist-monitor) for the full reference.

- Only affects intervals of a full day or more — shorter intervals (15 min – 12 h) are unaffected, since anchoring them to a single daily time would break their cadence.
- The very first check after adding a playlist always runs immediately, regardless of this setting.

## Per-track metadata enrichment

Spotify playlist embed entries are missing the release year and use the playlist cover art instead of the per-track album cover. Downtify re-fetches each new track individually to get the correct cover and year before downloading — falling back to the playlist-level data if the per-track fetch fails. YouTube Music playlist entries skip this step: each one already carries its own video's metadata.

## M3U integration

The playlist's M3U is rewritten **after every track finishes**, so it grows as the sweep downloads rather than appearing only once everything is done. The playlist is playable from the first track onwards, and a slow or hung download further down the list never holds up the tracks that already landed. A final rewrite at the end of the sweep re-resolves everything against the filesystem.

Manual playlist/album downloads and CSV imports behave the same way. See [M3U Export](m3u-export.md#when-it-is-written) for details.

With [Save playlist cover art](playlist-cover-art.md) on, the cover is fetched once per sweep that has tracks to download — before the first of them, so the folder looks like the playlist while it fills up. A sweep that finds nothing new doesn't re-fetch it.

## When a playlist is renamed on its service

Rename a watched playlist on Spotify, YouTube Music or Deezer and the next check renames it in Downtify too. The name comes with the songs, so this costs no extra request.

- The watch, the Library playlist and its M3U take the new name. The cover moves with the M3U, and hidden songs, sharing and favourites carry over.
- **Audio files stay where they are.** Songs already downloaded keep their place in the old name's folder, and the new M3U points at them there, so nothing is downloaded again. New songs go to the new name's folder.
- **Navidrome follows.** Downtify's own Navidrome playlist keeps its id and gets the new name, so players that pinned it still have it. With M3U import on, Navidrome's import of the old M3U is removed and the renamed M3U is imported on the scan that follows.

The old name stays in two cases, and the log says why:

- You gave the playlist a name of your own with **Rename** in the Library. That name is yours, and the source's new name doesn't overwrite it.
- Another playlist already has the new name. The two are never merged.

## What happens to songs that leave a playlist

Live playlists (Spotify's _Top 50_, _Discover Weekly_, editorial charts) change every week. Downtify treats a watch as a **source of new music**, never as something that governs what you keep:

- **Downloaded audio files are never deleted by a watch**, unless you turn on clearing out (below). Not when a track leaves the playlist, not when it leaves every playlist you watch, not when the playlist itself shrinks, and not when you press **Stop watching**.
- **Only the playlist follows the playlist.** On each sweep the [M3U file](m3u-export.md) is rewritten from the playlist's current tracks, in its current order, so a track that dropped out disappears from the M3U. Its file stays in the folder, and stays in your library, searchable and playable — including through Navidrome, Jellyfin or anything else pointed at the same folder.
- **A track that is in no playlist at all is still a track.** Nothing sweeps for "orphaned" files.

That makes a chart playlist usable as a discovery feed: new songs arrive automatically, and what they leave behind accumulates as your library.

```
Top 50 - USA        →  new song appears   →  Downtify downloads it
                    →  song drops out     →  M3U updated, file kept
```

The only things that delete audio are ones you ask for explicitly: **Delete** on a track or a selection in the Library, deleting a playlist from the Library (which does delete its tracks — it asks first), or removing files yourself from the filesystem.

To take a song you don't want out of the playlist, and keep it out on every sweep, hide it: see [Hidden playlist songs](hidden-playlist-songs.md). Its file stays in your library.

::: info Deleting a watch vs. deleting a playlist
**Stop watching** (in the watch's ⋯ menu) only forgets the watch: nothing on disk changes. **Delete** on a playlist in the **Library** page is the destructive one — it removes that playlist's tracks, its M3U and its catalog entry.
:::

If a file does disappear — you moved it out of the downloads folder, or deleted it by hand — an hourly sweep notices and forgets Downtify's record of it, so the next check of a watch that still lists the track downloads it again. A file merely _moved_ inside the downloads folder is still found and is not re-downloaded.

### Clearing out songs that left

Keeping everything is the default. If a watch follows a chart or a mix that changes all the time, you can have it clear out behind itself. Open the watch's page; **Songs that leave the playlist** has three choices:

- **Keep them**: nothing is ever removed. This is the default.
- **Clear out unless I kept it**: a number of weeks (4 by default) after a song leaves the playlist, its file moves to the [music trash](music-trash.md), unless you liked, starred or rated it, or played it at least 3 times.
- **Clear out unless I played it**: the same, but one play is enough to keep it.

A song always stays when this watch didn't download it, or when another playlist, watch or account has it. **Preview** shows what would happen to each song that already left, without changing anything.

- It needs the [music trash](music-trash.md) turned on and the watch must be an admin's. Trashed songs can be restored for 30 days; after that they are deleted. A trashed song isn't downloaded again until you allow it.
- Songs in your [existing music folders](external-library.md) are never touched.
- Nothing is removed while the watch is paused, its last read failed or got only part of the playlist, or it wasn't checked for two weeks.
- Plays, stars and ratings from Navidrome count when [Navidrome](slskd-navidrome.md) is set up. Playlists you made only in Navidrome aren't seen: star a song there to keep it.
- It works in small steps, at most 50 songs per watch each hour.

## Storage

Monitor state is stored in a SQLite database at `/data/downtify_monitor.db`, the default backend. With PostgreSQL ([Database](../database.md)), the same records are kept in the PostgreSQL database. The database records:

- Each watch (kind, Spotify or YouTube Music playlist ID or YouTube Music channel ID, name, URL, interval, enabled state, last check time). Whether a watch is Spotify or YouTube Music is read from its stored URL, so no extra column is needed.
- Every track successfully downloaded per watch, including the filename on disk
- For artist watches, the releases already processed, so a sweep only fetches tracklists for genuinely new ones — including the ones **New releases only** skipped, marked as such so turning it off can bring them back — plus the watch's release kinds and whether it's new-releases-only
- Each track a watch added (`watch_events`): when, the file, which audio provider fetched it, whether the watch downloaded it or found it already in the library, and whether it came with the watch's first check. These rows keep the watch's id, name and owner as they were, and outlive the watch: stopping or retargeting a watch keeps them, so its songs still say where they came from
- The tracks each watch keeps failing to download (`watch_failures`), until one succeeds, leaves the playlist or the watch is retargeted

Databases created before Artist Watch are migrated automatically on startup; existing rows keep working as playlist watches. Tracks recorded before Downtify kept the history above are added to it once, on the first start, with an unknown outcome (**Before tracking**) — the ones from a watch's first day counted as its first check.

## Download progress

Each tab of the Monitor page opens with a ring showing how far its watches have got, all together, and every watch has a smaller one in its **Progress** column:

- **Green — Downloaded**: songs the watch wants that are in your library
- **Yellow — Still to go**: songs not tried yet, waiting their turn
- **Red — Failed**: songs no source had when they were tried (YouTube not working, not on Soulseek…). The watch tries them again later on its own; the red number opens the Queue's **Still missing** list, where they can be tried again now

The percent is rounded down, so **100%** means nothing is left. For an artist watch, the songs counted are the tracks of the releases it downloads (its types and kinds, and the releases switched on) that are out: an announced release counts from its release day, and songs you had before the watch count as downloaded. A release whose track list hasn't been read yet can't be counted, so the ring says how many of those there are and the total can still grow — **Check all artists** on the Wanted tab reads them without downloading anything. For a playlist, the songs counted are the playlist's tracks at its last check.

**Songs downloaded more than once** (a yellow ↻ next to a watch) counts the songs a watch fetched again instead of finding them in the library. A few is normal — a file deleted and fetched again — but many on one watch suggests it keeps downloading the same songs.

The **Songs failing** filter lists only the watches with failed songs, and **Sort by** can order the list by **Progress** or **Failed songs**. The rings refresh every two minutes while the page is open.

## Activity and storage per watch

The Monitor page and each watch's own page (**Activity and songs** in a watch's **⋯** menu, or a click on its **Activity**) tell which watches make your library grow — handy with many watches, or to find out why a generated mix brought in songs you didn't expect.

**What counts as activity.** Only songs a watch actually added count: the ones it downloaded. Songs it found already in your library (another watch, or a download of your own, had them) are counted apart as **Already in library**, and so is the backfill of its first check, when it downloads whatever the playlist already had. So a static playlist reads as idle even though its first check downloaded 300 songs, and a mix that adds 15 songs a week reads as 15 a week. Tracks recorded before Downtify kept this history count as added, and the page says how many of them there are.

Over the chosen period (7, 30 or 90 days, remembered in the browser) a watch shows:

| Number                   | What it is                                                                                                                                                                                                                                  |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| New songs                | Songs it added in the period                                                                                                                                                                                                                |
| A day / A week / A month | The average pace over the period — or since the watch started, if that's more recent                                                                                                                                                        |
| Trend                    | Whether the pace is rising (**Adding more lately**), falling (**Adding less lately**) or steady, from the new songs per day (7 days) or per week (30 and 90 days); **Too new to tell** while there are fewer than three of those to compare |
| Storage growth           | Space taken by the period's new songs that are still on disk                                                                                                                                                                                |

**Storage.** One file is stored once, however many watches hold it, and the numbers say so: **Only in this watch** is the space of the songs no other watch holds (what stopping the watch and deleting its songs would free), **Shared** the songs other watches hold too, and the strip on the Monitor page counts every file once. Other accounts' watches count when telling whether a file is shared, but aren't named.

A watch's page also shows:

- **Songs on disk**, **Downloaded by it**, **Already in library** and **Failing** — how its songs got there, and how many keep failing to download (listed further down, with the number of tries and the last error; **Clear** starts that list over after a settings change, and songs that still fail come back on the next check)
- **Where the audio came from** — YouTube Music, YouTube, Soulseek (slskd) or Deemix, per song on disk
- **Songs from this watch** — every song it holds, newest first, including ones that have since left the playlist, with filters (**Last 30 days** — or whichever period is chosen — **Downloaded by it**, **Already in library**, **Before tracking**). Select songs to play them, queue them, add them to a playlist, save them as a ZIP or delete them — for example to clean up what a mix brought in over the last week
- **Open in Library** (the playlist's page, or the artist's for an artist watch), **Open original** and **Check now**

The watch's id (`#12`) is shown next to its name, so two watches of the same link — two accounts following one playlist, say — can be told apart.

### An artist's releases

An artist watch's page also lists the artist's whole catalogue as of its last check: every release YouTube Music, Deezer and MusicBrainz list (the same album from two of them is shown once), under albums, mixtapes, EPs, singles, and live, compilation and remix releases. Each shows what the library has of it: **Complete** with its track count, **Partly**, **To download**, **Out before the watch** (a **New releases only** watch skipped it), **Not watched** (a type or kind the watch doesn't download) or **Off**. Guest spots and bootlegs have their own filter and never download.

An announced release that isn't out yet shows **Coming** with its date ("Coming 5 Dec"), under its own **Coming** filter. Deezer and MusicBrainz give release dates; when one of them lists an album as coming, the same album from YouTube Music waits too. Nothing is downloaded before the day, and a **New releases only** watch never counts it as out before the watch. On its release day the watch checks the artist, even when its interval is longer, and downloads the release like any new one. Turn its switch off to skip it.

**Check what I have** reads the track list of every release and compares it with the whole library, the way Artist Watch matches songs (the same artist and title, the same length), whoever downloaded them. A track the watch downloaded itself counts as in your library while its file is there, even when the file's tags or length differ a little from the track list's: **Download missing** leaves such a track alone, so it would otherwise stay listed as missing. So an album you had before the watch started shows as **Complete**, and the arrow next to a release lists its tracks, each marked as in your library or missing. Nothing is downloaded. It runs in the background and is slow for a big artist, since MusicBrainz allows one request a second. Track lists are kept, so a later check only reads the releases it hasn't read yet; a regular check also keeps the track lists of the releases it downloads.

**Download missing** then fetches the songs you don't have from every release the watch downloads (switched on, or of a type and kind it watches), even releases it already went through, as a check you follow in the **Queue**. It asks first, with how many songs that is. Songs already in your library are linked, not downloaded again, and releases the watch doesn't download are left alone: switch one on first to include it.

The switch next to a release overrides the watch, like Lidarr's per-album monitoring. On downloads it even when its type isn't watched or it came out before the watch started, and a check starts right away. Off stops downloading it. Songs already in the library stay either way. **From MusicBrainz, also download** chooses, for this artist only, which kinds of release only MusicBrainz tells apart are downloaded: mixtapes and soundtracks by default; live albums, compilations, remixes, DJ mixes and demos when turned on.

### Wanted

The **Wanted** tab of the Monitor page, next to **Playlists** and **Artists**, is one list of everything your artist watches should download and the library doesn't fully have yet. For each of your artist watches (an admin sees everyone's) it lists every release the watch downloads (switched on, or of a type and kind it watches) that is **Partly** or **To download**, with how many songs the library has of it ("have of total"), followed by the ones announced but not out yet (**Coming 5 Dec**, soonest first), which download on their release day. Paused watches are left out, and so is a release whose switch you turn off. Releases are grouped by artist, each group with a link to the watch's page and that artist's **Download missing**. At the top, a summary counts the songs missing and the releases they belong to, how many releases are announced, and how many are not checked yet. A search box and a type filter narrow the list.

A release with the **Not checked yet** badge is one whose track list hasn't been read yet (by **Check what I have**, see [An artist's releases](#an-artists-releases)), so its size isn't known: even when the catalogue lists a track count, it may well be in your library. It shows the badge instead of a count, is left out of the songs missing, and its artist is named in a **Not checked yet** line above the list (the first few names, then "and 85 more"). An artist's own **Download missing** is available whenever it has songs known missing or releases not checked yet.

**Check all artists** runs **Check what I have** on each of those artists, one artist at a time, in the background. It is slow for big artists, since MusicBrainz allows one request a second. **Stop** ends the reading of the current artist at its next release: what was read is kept, and a later **Check all artists** picks it up from there.

**Download all missing** asks first, with the number of songs (and, when some releases aren't checked yet, that whatever they miss comes on top: **Check all artists** first gives an exact count), then runs each artist's **Download missing** one artist at a time. The songs download in the **Queue**. **Stop** lets the artist in progress finish, then stops.

Only one of the two runs at a time, and another account's run blocks yours too. You see the progress of your own run (an admin sees any), and both are blocked in library-only mode. The progress line counts the artist in progress ("Checking 1 of 87: Ace") and reads "Stopping…" after **Stop** until the run has ended.

## Where a song came from

**Where it came from** in a song's menu (anywhere in the Library) tells which watch first downloaded it, when, and with which provider — **First check** when it came with the watch's backfill — and lists every watch that holds it now, each with its id, owner (for an admin), when it got the song and how: **Downloaded it**, **Already in library** or **Before tracking**. It's one file: watches that share a song all point at the same copy.

From there, **Activity and songs** opens the watch's page and **Open in Library** its playlist. A watch that was stopped, or now follows another link, is still named as the origin of the songs it downloaded. For a song recorded before this history existed, the first watch that recorded it is shown, marked **Probably**. A song no watch downloaded (one you downloaded yourself) says so.

A user sees their own watches by name; a song another account's watch downloaded says only that, and when.
