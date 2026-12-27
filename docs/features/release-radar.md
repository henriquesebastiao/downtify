---
icon: lucide/radar
---

# Release Radar

A playlist with the newest songs of the artists you [watch](playlist-monitor.md#artist-watch). It fills itself: when an artist watch downloads a new release, its songs appear on the radar, and after four weeks they leave it again. The songs stay in your library.

## Switching it on

Open **Settings → General → Playlists** and turn on **Release Radar**. It is off by default, and each account switches it on for itself.

You need at least one [artist watch](playlist-monitor.md#artist-watch). When none of your artists had a release in the last four weeks, there is no playlist yet; it appears with the first new one.

## What is on it

| Release | Songs on the radar |
|---------|--------------------|
| Single | The song it is named after |
| EP | One song |
| Album | Two songs |

- **The most played songs are taken**, by the play counts YouTube Music shows on the album's page. Downtify reads them once a day, one request per album or EP. Until YouTube Music has numbers, the first songs of the release are taken.
- **Nothing is on it twice.** When an album contains a single that came out in the four weeks before, the album brings its next song instead.
- **Newest releases are at the top.**
- **Live albums, remixes, greatest hits and compilations are left out**, and so are releases that aren't out yet.
- **Only songs you have are listed.** The radar downloads nothing itself. What an artist watch skips, because of its **Download** options or your [exclusions](download-exclusions.md), isn't on it either.

A song you delete makes room for the next one of that release.

### When a release counts as new

The release date decides, when [Deezer or MusicBrainz](playlist-monitor.md#artist-watch) knows it. YouTube Music only tells the year. Then it is the day your watch first saw the release, and only if the year fits, so an old album that YouTube Music adds late isn't taken for a new one.

What an artist watch finds at its very first check was out already and doesn't count as new, unless its release date says so.

## In Navidrome, Jellyfin and other apps

The admins' radar is a plain [M3U file](m3u-export.md), which is why media servers show it too:

```
<downloads>/Playlists/Downtify Release Radar.m3u
```

It holds the artists of every admin who switched it on. Other users find theirs in Downtify, in the [mobile apps](mobile-apps.md) and in [Subsonic apps](subsonic.md); it isn't written into the shared music folder.

The file is only rewritten when a song changes. The name is reserved, so no other playlist can write into it.

## Switching it off

Turn the switch off again, or open the playlist and choose **⋯ → Turn off Release Radar**.

::: info Your songs stay
Switching the radar off, or deleting it through the [API](../api-reference.md#delete-apilibraryplaylist), only removes the playlist. No song is deleted.
:::

You can't rename, share or edit the radar, since Downtify writes it itself. To keep a song for good, like it or add it to a playlist of your own.

## API

`release_radar` in [`PUT /api/me/preferences`](../api-reference.md#get-apimepreferences-put-apimepreferences) switches it, and [`GET /playlists`](../api-reference.md#get-playlists) marks it with `"radar": true`.
