---
icon: lucide/audio-lines
---

# ListenBrainz

Downtify can send the songs you play to your [ListenBrainz](https://listenbrainz.org/) profile, so your listening history, stats and ListenBrainz's recommendations include what you play in Downtify. It sends the plays made in:

- Downtify's own player, in the browser;
- the Downtify apps;
- [Subsonic apps](subsonic.md) connected to Downtify, like Symfonium or Feishin.

Every account sets this up for itself, with its own ListenBrainz token: your plays only ever go to your profile, and nobody else, admins included, sees your token.

## Turning it on

1. Sign in to [listenbrainz.org](https://listenbrainz.org/) and copy your **user token** from [your settings page](https://listenbrainz.org/settings/).
2. In Downtify, open **Settings → Apps → ListenBrainz**, paste it into **User token** and press **Check and save**. Downtify asks ListenBrainz whether the token works first, then shows **Connected as** your ListenBrainz name.
3. **Send my plays to ListenBrainz** turns on by itself. Switch it off at any time to stop sending without removing the token.

The token is kept on the server for your account only and is never shown again, only its last four characters. **Remove** forgets it.

## If Navidrome sends your plays already

Navidrome can send plays to ListenBrainz too (its own ListenBrainz scrobbling). If you turned that on, switch on **Is Navidrome already sending your plays to ListenBrainz?**: Downtify then sends nothing and leaves it to Navidrome.

::: warning Plays made in Downtify don't go through Navidrome
Navidrome only sends what you play in apps connected to **Navidrome**. Songs played in Downtify, the Downtify apps or Subsonic apps connected to **Downtify** never go through Navidrome, so with this switch on they don't reach ListenBrainz at all. Leave it off to have Downtify send those: the two never send the same play, so nothing is counted twice.
:::

## What gets sent

A song counts once **half of it** (or **four minutes**, for long songs) has played, exactly like on your [Stats](stats.md#what-counts-as-a-play) page. Each play is sent with:

| Field            | What Downtify sends                                                                       |
| ---------------- | ----------------------------------------------------------------------------------------- |
| Artist and title | As the library has them, or as the player knows them for a song that isn't downloaded yet |
| Album            | When it's known                                                                           |
| Length           | When it's known                                                                           |
| When             | When it was played; plays an app sends later (made offline) keep their own time           |
| Player           | `Downtify` and its version                                                                |

A play an app reports twice (a retry) is sent once. Songs without a title, and podcast episodes, aren't sent.

## When ListenBrainz can't be reached

Plays are sent in the background, a moment after they count. When ListenBrainz (or the internet) is away, they wait and go later, oldest first; the card says how many are waiting. Up to 5,000 plays are kept waiting per account, the oldest dropped first past that.

If ListenBrainz refuses your token (you made a new one, say), Downtify stops sending and says so in the card until you save your current token again. Plays waiting when you switch sending off, or switch on the Navidrome question, are not sent later.

## A self-hosted server

**Server address** is empty for listenbrainz.org. Fill it in only for a server of your own that speaks the ListenBrainz API, like a self-hosted ListenBrainz or a scrobble server that accepts ListenBrainz submissions. Downtify adds `/1/submit-listens` and `/1/validate-token` itself.

## Weekly playlists

ListenBrainz makes playlists for you from what you play, a bit like Spotify's Discover Weekly. Downtify can watch three of them:

| Playlist               | What's in it                                            | New one      |
| ---------------------- | ------------------------------------------------------- | ------------ |
| **Weekly Exploration** | Songs you haven't played yet, picked from what you like | Every Monday |
| **Weekly Jams**        | Songs you already know and like                         | Every Monday |
| **Daily Jams**         | A mix of songs you know                                 | Every day    |

Once your token is saved, **Settings → Apps → ListenBrainz** lists them under **Weekly playlists**, each with a **Watch** button. Watching one adds an ordinary [playlist watch](playlist-monitor.md) with a **ListenBrainz** badge, checked every 12 hours: Downtify downloads the songs, and when ListenBrainz makes the next one, the watch moves to it by itself. The playlist in your library (and in [Navidrome](slskd-navidrome.md), its M3U file and Subsonic apps) always shows the current songs. You can also paste a link such as `https://listenbrainz.org/user/<you>/recommendations/#weekly-exploration` into the Monitor page, or the link of one fixed ListenBrainz playlist (`https://listenbrainz.org/playlist/<id>`), which never moves on.

ListenBrainz only makes these playlists once it knows what you like, so [send it your plays](#turning-it-on) (or let Navidrome do it) for a few weeks first.

### Songs that leave the playlist

Each watched weekly playlist has **Songs that leave the playlist**, with three choices:

- **Keep them** (the default): every song stays in your library after it leaves the playlist. Nothing is ever removed.
- **Clear out unless I kept it**: a set number of weeks (4 unless you change it, from 1 to 52) after a song leaves the playlist, it moves to the [music trash](music-trash.md), unless you liked it, starred or rated it, played it at least **3 times**, or something else has it.
- **Clear out unless I played it**: the same, but **one play** is enough to keep a song.

"Something else has it" means another playlist, another watch or another account's library uses the same file. Songs this watch didn't download itself (you had them before, and the watch only linked them) are never cleared. A song that comes back into the playlist before its time is up starts over.

Cleared songs go to the music trash, so you can restore them for 30 days; nothing is deleted outright. This needs:

- the music trash turned on for the server (the admin does that, see [Music trash](music-trash.md)); with it off, nothing is cleared;
- the watch to belong to an admin, as only admins can move songs to the music trash.

The card shows how many songs left the playlist, how many were kept and how many went to the trash.

### How Downtify knows you played a song

Downtify counts the plays it sees itself (its player, its apps and Subsonic apps connected to Downtify) and, when [Navidrome](slskd-navidrome.md) is set up in **Settings → Navidrome**, asks Navidrome for each song's play count, star and rating before clearing it. If you listen through Navidrome, for example in Symfonium, set up **Settings → Navidrome** with the **same Navidrome account** you use in Symfonium: those plays, stars and ratings then keep songs too. The higher of the two play counts is used.

When Navidrome is set up but can't be reached, or doesn't have the song yet, Downtify waits and asks again later instead of clearing it. Without Navidrome set up at all, only plays in Downtify count: the card warns about that.

## For developers

`GET /api/me/listenbrainz`, `PATCH /api/me/listenbrainz` and `PUT /api/me/listenbrainz/token`, each the signed-in account's own; `GET /api/me/listenbrainz/discovery` and `PATCH /api/me/listenbrainz/discovery/{watch_id}` for the weekly playlists. See the [API reference](../api-reference.md#listenbrainz).
