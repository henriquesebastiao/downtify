---
icon: lucide/radio-tower
---

# Subsonic apps

Downtify speaks the **Subsonic API**, and the **OpenSubsonic** additions to it, so the many apps made for Subsonic and Navidrome servers play your Downtify library: [Symfonium](https://symfonium.app/), [Feishin](https://github.com/jeffvli/feishin), DSub, [Substreamer](https://substreamerapp.com/), [Tempo](https://github.com/CappielloAntonio/tempo), [Amperfy](https://github.com/BLeeEZ/amperfy), play:Sub and others, on phones, desktops, cars and watches.

Besides the library, a search in a Subsonic app also finds songs on **YouTube Music** that aren't downloaded yet. They play right away, streamed through Downtify like in its own player, and **starring one downloads it**.

It is on by default, but no app gets in until someone makes an **app password** for it.

## Connecting an app

1. In Downtify, open **Settings → Apps → Subsonic apps**.
2. Type a name for the app (like "Symfonium on my phone") and press **Make an app password**. Copy the password: it is shown once.
3. In the app, add a **Subsonic** server (some apps call it OpenSubsonic, or let you pick Navidrome too) with:
   - **Server address**: the address you open Downtify at, like `http://192.168.1.10:8000`, shown in the same section. Apps add `/rest` themselves.
   - **Username**: your Downtify username.
   - **Password**: the app password.

Every account makes app passwords for itself, admins and users alike. Each app password is listed under **Settings → Apps → Paired apps** with the app's name, when it was last used and from where. **Unpair** stops that app at once; **Sign out everywhere** stops all of them.

::: warning Your Downtify password doesn't work here
Subsonic apps send the password in every request, or a value made from it, and some show it in their logs. That is why they get a password of their own, which you can revoke without changing your account's. It also means apps work for accounts that sign in with single sign-on (OIDC) only.
:::

Apps may sign in any of the ways the API allows: the password itself, its hex form (`enc:`), the token and salt (`t` and `s`), or the password alone as an OpenSubsonic **API key**.

## What works

| In the app                              | In Downtify                                                                                                                                                                                                                                                                                                                             |
| --------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Artists, albums, songs, genres, folders | The library as the account sees it in the web app: what an admin hid is left out, and with **Each user has their own library** on, only the account's own songs. Albums and artists are grouped like on the Library page (album artist and album title); a guest artist on one song can be opened but gets no place in the artist list. |
| Playing                                 | The file as it is, with seeking. When the app asks for a lower bitrate or another format (MP3, Opus or AAC), Downtify transcodes like it does for its own apps.                                                                                                                                                                         |
| Covers                                  | Each song's embedded cover, an album's from its songs, a playlist's own cover.                                                                                                                                                                                                                                                          |
| Lyrics                                  | Synced and plain lyrics saved with the song (the `.lrc` file or the tags), with the timing offset you set in Now playing.                                                                                                                                                                                                               |
| Star a song                             | Likes it: it shows in **Liked songs**, and a song liked in Downtify shows starred in the app.                                                                                                                                                                                                                                           |
| Star an album or artist, ratings        | Kept for the account, for the app's favorites and lists.                                                                                                                                                                                                                                                                                |
| Plays (scrobbles)                       | Each play the app reports goes into the account's [Stats](stats.md) and Discover, like plays in Downtify's own player. Play counts and "most played" lists come from there.                                                                                                                                                             |
| Now playing                             | What every account's Subsonic apps are playing.                                                                                                                                                                                                                                                                                         |
| Playlists                               | The playlists the account sees in the Library, in their order. Playlists made in the app are Library playlists of the account; the app can add, remove and rename songs in the account's own Library playlists, and in those shared with it as an editor. Imported playlists (from Spotify and others) are read-only.                   |
| Play queue                              | An app can save its queue and position and pick it up on another device.                                                                                                                                                                                                                                                                |
| Downloading a song                      | Saves the file as it is (for apps that keep songs offline).                                                                                                                                                                                                                                                                             |

Not available through Subsonic: podcasts, internet radio, shares, bookmarks, chat, jukebox, videos, and managing accounts or passwords. Those stay in the web app.

## Songs from YouTube Music

While **Search YouTube Music too** is on, a search (not an app's library sync) lists, after the library's matches, up to 10 YouTube Music songs the library doesn't have. They:

- play straight away, downloaded once into the stream cache and played from Downtify, exactly like a song that isn't downloaded yet in Downtify's own player;
- count in the account's Stats when the app reports the play;
- **download into the library when starred**, with your usual audio sources, formats, covers, lyrics and tags. The download is the account's, counts toward its [storage quota](storage-quotas.md), and the song is liked once it's in.

**Library-only mode** turns all of this off.

## Settings

Admins find two switches in **Settings → Apps → Subsonic apps**, saved with the save bar:

| Setting                      | Default | What it does                                                                                                            |
| ---------------------------- | ------- | ----------------------------------------------------------------------------------------------------------------------- |
| **Subsonic API**             | On      | Off: every Subsonic app is refused, and no new app password can be made. App passwords are kept for when it's on again. |
| **Search YouTube Music too** | On      | Off: searches list the library only, and songs found earlier no longer play.                                            |

## For developers

The API answers at `/rest/<method>` and `/rest/<method>.view`, by GET or by a form POST, in XML (default), JSON (`f=json`) or JSONP (`f=jsonp&callback=`). It reports `version="1.16.1"`, `type="downtify"`, the server's version and `openSubsonic="true"`. Errors are Subsonic errors, HTTP 200 with `status="failed"`.

- OpenSubsonic extensions: `apiKeyAuthentication`, `formPost`, `songLyrics` (`getLyricsBySongId`). `getOpenSubsonicExtensions` answers without signing in.
- Ids: a song is its library track id (the one the Downtify apps use, `t…`), an album `al-…`, an artist `ar-…`, a playlist `pl-…`, a YouTube Music song `yt-` and its video id. There is one music folder, `1`.
- Every method a Subsonic app needs to browse, search, play, star, rate, scrobble, keep playlists and a play queue is answered; the ones Downtify has nothing for answer empty lists (podcasts, radio, shares, bookmarks, chat, videos) or error `50` (managing users, jukebox).
- A search with an empty query (`""`) lists everything, page by page, for apps that sync the whole library that way.
- `GET /api/auth/subsonic` gives the web app `{enabled, online_search, username, path}`; `POST /api/auth/subsonic` with `{name}` makes an app password, `{device, username, password}`. See the [API reference](../api-reference.md).
