"""FastAPI router exposed by Downtify.

The endpoints intentionally mirror the surface that the previous
``spotdl``-powered backend exposed so the existing Vue frontend keeps
working without changes.

The library is shared: every account browses every downloaded track,
album and artist - minus what an admin hid from users (see
:mod:`downtify.library_visibility`, ``GET|POST /api/library/visibility``
and ``docs/features/users.md``). Likes, playlists, batches and queue
jobs stay per-user (a ``user`` sees their own; an ``admin`` sees
everything), and who downloaded a file (:mod:`downtify.track_owners`)
decides who may delete it. Playing, streaming, searching and asking for
downloads are shared, and files are never stored twice.

* ``GET  /api/version``
* ``GET  /api/health`` (liveness probe for the Docker ``HEALTHCHECK`` -
  see ``healthcheck.sh``; always ``200`` once the server can answer
  requests, regardless of downloader/monitor readiness)
* ``GET  /api/songs/search``
* ``GET  /api/artists/search``
* ``GET  /api/discover/chart`` (Deezer's own global "what's trending"
  chart - no auth, no genre filter - as ``{tracks, albums, artists,
  playlists}``; tracks are shaped like ``/api/songs/search``
  (``source: 'deezer'``, plus ``preview_url`` when Deezer offers a 30s
  clip) and downloadable the same way; albums/artists/playlists are
  read-only summaries - Downtify has no Deezer discography resolver,
  so their ``url`` only opens on Deezer, unlike a YouTube Music/Spotify
  result)
* ``GET  /api/finder/search`` (the Finder page's Deezer-only free-text
  search: ``{songs, albums, artists}``; songs shaped like the chart's
  tracks plus ``deezer_artist_id``/``deezer_album_id``, albums/artists
  as summaries with Deezer ids, fans and track/album counts)
* ``GET  /api/finder/artist`` (``artist_id``, ``lang``: a Deezer
  artist's photo, fans, album count, plain-text ``bio``, ``social``
  links, ``related`` artists and ``top_songs``)
* ``GET  /api/finder/artist/songs`` (``artist_id``, ``name``: the
  artist's songs as a Finder search's ``{songs, albums, artists}`` - a
  name search kept to rows by that Deezer id; albums/artists empty)
* ``GET  /api/finder/artist/albums`` (``artist_id``: their whole
  discography, most recent first; ``track_count`` is ``null`` until
  known)
* ``GET  /api/finder/albums/track_counts`` (``ids``, comma-separated, 50
  at most: ``{album_id: track_count}`` for the ones Deezer answered -
  throttled under Deezer's request quota)
* ``GET  /api/finder/album`` (``album_id``: label, genres, UPC, length,
  fans, contributors and ``tracks``, downloadable song rows)
* ``GET  /api/artists/top_songs`` (an artist's "Top songs" shelf preview,
  same shape as ``/api/songs/search`` - no further pagination offered)
* ``GET  /api/artists/top_albums`` (an artist's 5 most popular albums,
  sorted by YouTube Music's own "Popularity" order; same shape as
  ``/api/albums/search``; for every album/single, use ``/api/url`` on
  the artist's channel URL instead)
* ``GET  /api/artists/info`` (an artist's own profile: name, thumbnail,
  bio - not their releases)
* ``GET  /api/artists/similar`` (an artist's "Fans might also like"
  shelf, same shape as ``/api/artists/search``)
* ``GET  /api/artists/art`` (``{photo_url, banner_url, photo_version,
  banner_version}`` - the version, the file's modified time in ms, goes in
  the URL as ``?v=`` so a replaced image isn't served from a browser
  cache - whichever of an
  artist's saved photo/banner sidecar files exist under
  ``/downloads/.metadata/...``)
* ``GET  /api/artists/photo-proxy`` (DISPLAY-ONLY photo of an artist
  that has no saved one - a related artist, or a Library artist (in the
  grid and on its own page) nobody picked a photo for - relayed from
  Deezer and never stored - see
  ``downtify.artist_photo_proxy``; browser-cached for three hours - a
  photo, or Deezer having none (404) - but a photo already saved locally
  is served uncached instead, and a failure is a 503 that is never cached;
  ``?url=``, optional, is the artist's Deezer picture when the page
  already has it - Discover, the Finder - base64url-encoded, relayed
  without a search by name)
* ``POST /api/artists/art/bulk`` (the same, for many artists at once -
  body ``{names}``, response ``{<name>: {photo_url, banner_url,
  photo_version, banner_version}}`` - used
  by the Library page's artist grid)
* ``GET  /api/artists/art/search`` (free-text artist photo candidates from
  YouTube Music + Deezer, each ``{source, name, image_url}``)
* ``GET  /api/artists/art/spotify_candidate`` (a Spotify photo or banner
  candidate - ``kind`` query param - resolved from one already-downloaded
  track's Spotify id when ``file`` gives one (see
  ``downtify.track_index``), else from an exact-name search on the
  optional ``name`` param)
* ``POST /api/artists/art/from_url`` (fetch and save a chosen candidate or
  a pasted image link as an artist's photo or banner)
* ``POST /api/artists/art/upload`` (save an uploaded photo/banner - the
  raw image bytes as the request body, like ``POST /api/cookies``)
* ``DELETE /api/artists/art`` (remove a saved photo or banner)
* ``GET  /api/artists/profile`` (an artist's saved profile JSON: bio,
  origin, formation year, group flag, banner colour, social links,
  related artists, platform ids, which source their current photo/
  banner came from - a blank skeleton if nothing was saved yet; never
  seeds one, see ``POST .../ensure`` below for that)
* ``GET  /api/artists/top_songs/spotify`` (the artist's first five Spotify
  top songs, same shape as ``/api/artists/top_songs/url`` plus
  ``fetched_at``/``stale`` - read from ``.metadata/ArtistTopSongs/`` while
  fresh (7 days), fetched and saved when missing, refreshed in the
  background when stale; needs ``platforms_id.spotify`` in the profile)
* ``POST /api/artists/profile/ensure`` (seed a brand-new artist's
  profile the first time it's needed - Spotify/YouTube Music photo and
  banner (each only when its ``download_cover_art_artist``/``..._banner``
  setting is on), then everything ``.../bio`` below would fetch - a no-op
  once a profile file exists at all, even an empty one; body
  ``{name, lang, track_files}``)
* ``POST /api/artists/profile/bio`` (fetch bio and save it - Apple Music
  primary (also brings origin/formation year/genre/group flag/banner
  colour), Deezer secondary (bio fallback + social links + related artists) -
  body ``{name, lang, source?}`` (``source`` = ``applemusic`` or ``deezer``
  to save only that service's bio, no fallback; default: both, in that
  order); resolves and caches the artist's Apple Music/Deezer ids on first
  use)
* ``POST /api/artists/profile/bio/preview`` (one service's bio text only -
  body ``{name, lang, source}``, ``source`` = ``applemusic`` or ``deezer``;
  response ``{bio}``; saves nothing, the edit modal loads it into its text
  box and the user keeps it with ``PUT .../bio``)
* ``DELETE /api/artists/profile/bio`` (clear only the saved bio text -
  everything else is kept)
* ``PUT  /api/artists/profile/bio`` (manually set the bio text directly -
  body ``{name, bio}``; the user's own text, never fetched)
* ``PUT  /api/artists/profile/social`` (manually set all five social
  links directly - body ``{name, social: {twitter, facebook, website,
  instagram, youtube}}``; replaces the whole object, never fetched)
* ``GET  /api/song/url`` and ``GET /api/url`` (alias; ``/api/url`` also
  resolves an artist channel/``@handle`` (YouTube Music) or artist link
  (Deezer) URL into every one of their albums/singles as lightweight
  summaries, same shape as ``/api/albums/search`` - no tracklists;
  resolve a chosen release's tracks separately). A YouTube Music or
  Deezer playlist URL resolves to its tracks, like a Spotify playlist.
  Accepts a Spotify, YouTube Music or Deezer track/album/playlist URL,
  or a SoundCloud track URL (plus a YouTube Music/Deezer artist URL, as
  above).
* ``GET  /api/url/resolve`` (the same links, always as
  ``{kind, name, subtitle, cover_url, year, tracks, albums}`` - adds the
  playlist/album name and cover the plain track list lacks; a Deezer
  track's own ``preview_url`` survives into its song row, same as
  ``/api/discover/chart``)
* ``GET  /api/artists/top_songs/url`` (a Spotify, YouTube Music or Deezer
  artist URL - ``open.spotify.com/artist/...``, ``/channel/UC...``,
  ``/@handle`` or ``deezer.com/artist/...`` - resolved to ``{source,
  artist_id, name, cover_url, songs}``: the artist's own "Popular" /
  "Top songs" / "top" shelf, in the order the source ranks it)
* ``POST /api/download/url`` (optional JSON body: resolved Spotify row so
  ``track_number`` / ``album_track_total`` survive re-fetch by URL; a
  ``"source": "deezer"`` body is taken as-is instead, see
  ``_song_from_download_request``)
* ``POST /api/download/batch`` (JSON body ``{songs, playlist_url,
  generate_m3u}``; instead of ``playlist_url`` a caller may pass an
  explicit ``playlist_name`` and ``cover_url`` - e.g. an artist's top
  songs selection, which isn't backed by a real playlist id; a Deezer
  ``playlist_url`` gets the same per-playlist folder, M3U and cover as a
  Spotify/YouTube Music one, but isn't tracked as a resumable batch;
  ``as_album: true`` saves the playlist as one album - see
  ``album_artist.as_playlist_album``)
  * ``skip_if_in_library: true`` (``/url`` body, ``/batch`` body, ``/album``
  query) leaves out songs the library already has and reports them as
  ``already_in_library`` - see ``downtify/library_match.py``
* ``POST /api/download/album`` (YouTube Music album/browse URL only;
  downloads every track from one shared, already-resolved tracklist so
  metadata stays consistent across the whole release; ``wait=false``
  queues the tracks and answers at once with their job ids)
* ``POST /api/download/csv`` (import a library-export CSV from Soundiiz,
  TuneMyMusic, Exportify, etc.; JSON body ``{csv, playlist_name,
  generate_m3u}`` - the raw CSV text, read client-side, not a multipart
  upload)
* ``POST /api/playlist/m3u``
* ``GET  /api/queue``, ``DELETE /api/queue``, ``DELETE /api/queue/item``
  and ``DELETE /api/queue/completed`` (drop finished jobs only)
* ``GET  /api/queue/state``, ``POST /api/queue/pause`` and ``POST
  /api/queue/resume`` (``{paused, state, active}``: a paused queue starts
  nothing new and lets running downloads finish - ``state`` is
  ``running``, ``pausing`` while some still run, then ``paused``; the
  switch and the unfinished jobs survive a restart, see
  :mod:`downtify.download_queue`)
* ``DELETE /api/library/playlist`` (delete a downloaded playlist's
  tracks, M3U and catalog entry; a manual playlist only loses the M3U)
* ``GET  /api/library/summary`` (Home page: counts + recent albums)
* ``GET  /api/library/albums`` (Library albums tab: albums without tracks)
* ``GET  /api/library/artists`` (Library artists tab / Discover)
* ``POST /api/library/lookup`` (search/link songs already in the library;
  ``detailed: true`` answers per requested song, by catalog id or song key)
* ``POST /api/library/playlists`` (create an empty editable playlist)
* ``POST /api/library/playlists/tracks`` (add or remove tracks on a
  manual playlist - its owner's, or one shared with you as an editor;
  ``allow_duplicates`` adds a song it already has again,
  ``remove_entries`` takes out one copy of a repeated song)
* ``PUT  /api/library/playlists/order`` (put a manual playlist's songs in
  a new order: ``{name, files}``, every song in its new place)
* ``POST /api/library/playlists/rename`` (rename a manual playlist)
* ``PUT  /api/library/playlists/visibility`` (share a playlist you own:
  private, with named users - some of them editors of a Library
  playlist - or public),
  ``POST /api/library/playlists/copy`` (save a copy of a playlist you can
  open) and ``POST /api/library/playlists/detach`` (turn an imported
  playlist into an editable one)
* ``GET  /api/library/playlists/details`` (what the playlist page
  filters by: ``{name, providers: {file: provider}, navidrome: {enabled,
  unmatched}}`` - see ``downtify/file_providers.py``)
* ``GET|POST /api/library/playlists/hidden`` (songs hidden from an
  imported playlist - ``POST`` body ``{name, hide, show}``: library
  paths to hide, hidden song keys to show again; a hidden song stays
  out of the playlist when its watch or link brings it back - see
  ``downtify/playlist_hidden.py``)
* ``GET|PUT|DELETE /api/library/saved-links`` (the signed-in account's
  saved Spotify, Deezer and YouTube Music playlist and album links,
  newest first, ``?url=`` for just that link; ``PUT`` body ``{url,
  name, cover}`` saves one under its canonical URL, ``DELETE ?url=``
  forgets it. Bookmarks only: nothing is downloaded - see
  ``downtify/saved_links.py``)
* ``POST /api/library/reconcile`` (fix stored library paths after files
  moved on disk, then refresh M3U/Navidrome playlists)
* ``POST /api/library/external/sync`` (start a background scan of
  extra folders) and ``GET /api/library/external/sync`` (running or
  last-finished status)
* ``POST /api/library/external/unmap`` (drop one extra folder from
  the library without deleting the audio files)
* ``GET  /api/library/replace/candidates`` (versions of a library track
  to pick from: YouTube Music and YouTube results, or a pasted link) and
  ``POST /api/library/replace`` (body ``{file, video_id}``: replace the
  track's audio with that video in place, as a queue job - see
  ``downtify/audio_replace.py``); ``POST /api/library/replace/upload``
  (``?file=&name=``, the raw audio file as the body: replace with an
  uploaded file), ``GET|DELETE /api/library/replace/protected``
  (``?file=``: whether downloads leave a hand-replaced file alone, and
  lifting that - ``downtify/hand_replaced.py``)
* ``POST /api/library/compilation`` (body ``{files, compilation}``: mark
  or unmark an album as a various-artists compilation - rewrites its
  album-artist tag and compilation flag in place and remembers it for
  later downloads; see ``downtify/compilation.py``)
* ``POST /api/library/lyrics/offset`` (body ``{file, offset_ms}``: move a
  song's time-synced lyrics ``offset_ms`` later, or earlier when
  negative, at most 60 s either way - rewrites the ``.lrc`` sidecar and
  synced lyrics in the tags -> ``{file, offset_ms, changed, synced}``,
  ``synced`` being the new LRC text; 404 without synced lyrics)
* ``GET  /api/library/upgrade`` and ``GET /api/library/upgrade/jobs``
  (an upgrade run's state, queue counts and per-track rows)
* ``POST /api/library/upgrade/scan`` (look for tracks with low-resolution
  artwork, no lyrics or incomplete tags; writes nothing),
  ``POST /api/library/upgrade/start`` (body ``{categories}``) and
  ``POST /api/library/upgrade/{pause,resume,cancel}``
* ``GET  /api/library/loudness`` (``?file=``: a visible track's playback
  loudness profile ``{state, gain_db, ...}``; ``unanalysed`` with a
  zero gain when it has no valid measurement - see
  ``downtify/loudness.py``), ``GET /api/library/loudness/status`` and
  ``POST /api/library/loudness/{start,pause,resume}`` (admin: the
  analysis queue's counts; ``start`` queues the whole library again,
  reusing the measurements of unchanged files)
* ``GET  /api/library/usage`` (admin; ``?days=``, 1-365, default 30:
  ``{library, period, growth, downloads, duplicates, working, disk}`` -
  the library's size by provider, location and format, what came in
  during the period, its size per day or week (daily snapshots,
  estimated from file dates before the first one), how downloads ended,
  songs stored more than once and slskd's working copies, apart from
  the library - see ``downtify/library_usage.py``) and ``GET
  /api/library/usage/scan`` (``?refresh=``: what the downloads, slskd
  and lyrics folders hold by kind, leftover temporary files and orphaned
  sidecars - a walk of the folders, kept for a few minutes; see
  ``downtify/storage_scan.py``)
* ``GET  /api/playlists/batches`` and
  ``GET|DELETE /api/playlists/batches/{spotify_playlist_id}`` (Spotify
  playlist downloads and their completeness against Spotify);
  ``POST /api/playlists/batches/{spotify_playlist_id}/link-existing``
  (add the playlist's songs the library already holds, ``{linked,
  missing_count, playlist_name}``)
* ``GET  /api/playlists/incomplete`` and
  ``POST /api/playlists/incomplete/download-missing`` (queue only the
  tracks a downloaded playlist is still missing)
* ``GET  /api/settings``
* ``POST /api/settings/update``
* ``GET  /api/fs/dirs`` (admin: directory-name suggestions for path
  fields, ``?path=``)
* ``POST /api/slskd/test`` and ``POST /api/navidrome/test`` (try the
  connection with the settings as they are in the form, saved or not)
* ``GET  /api/navidrome/ratings`` (admin: the running or last ratings job,
  the saved last result and when the next scheduled run is due),
  ``POST /api/navidrome/ratings/run`` (``preview``, and optional
  ``skip_rated`` / ``skip_starred`` / ``grading`` over the saved options)
  and ``POST /api/navidrome/ratings/cancel`` (Deezer-popularity star
  ratings for the Navidrome library, see downtify/navidrome_ratings.py)
* ``POST /api/proxy/test`` (admin: test outbound proxy reachability)
* ``GET  /api/cookies`` (current YouTube cookie configuration)
* ``POST /api/cookies`` (upload a Netscape cookies.txt as the raw request
  body - no multipart, so no ``python-multipart`` dependency)
* ``POST /api/cookies/check`` (keep-alive now: rotate and save the session
  cookies, then report ``health``)
* ``DELETE /api/cookies`` (remove the uploaded cookies.txt)
* ``GET|POST /api/monitor/playlists`` and
  ``PATCH|DELETE /api/monitor/playlists/{playlist_id}`` (playlist and
  artist watches; ``PATCH`` takes ``interval_minutes``, ``enabled`` and
  ``url`` - a link to a different playlist/artist of the same kind
  retargets the watch; artist watches also take ``release_types``
  (``album``/``single``/``ep``) and ``new_only``, on ``POST`` too),
  ``POST /api/monitor/playlists/{id}/check``
* ``GET  /api/monitor/stats`` (``?days=``, 1-365, default 30: per watch
  ``{id, storage, status, providers, period, rate, series, trend,
  last_added_at}`` plus ``totals`` - a file several watches hold is
  counted once; activity leaves out what a watch found already in the
  library and its first check's backfill), ``GET
  /api/monitor/provenance`` (``?file=``: ``{origin, watches, others}`` -
  the watch that first downloaded the file, every watch holding it; a
  user only sees their own watches by name) and ``GET
  /api/monitor/playlists/{id}/tracks`` (``{watch, tracks, missing,
  failures}``: the watch's songs as ``GET /tracks`` rows, newest first,
  each with ``watch: {added_at, outcome, initial, provider,
  shared_with}``) - see ``downtify/watch_stats.py`` and
  ``downtify/watch_history.py``
* ``GET  /api/monitor/artist-suggestions`` (``?listening_offset=``,
  ``?library_offset=``, ``?limit=`` 1-100, default 20: ``{listening,
  library, half_life_days}``, each list ``{items, total, next_offset}`` -
  artists to follow from the user's own listens and the library they
  can see, minus the ones they watch; no search) and ``GET
  /api/monitor/artist-suggestions/resolve`` (``?name=``: ``{candidates,
  url}`` - the YouTube Music artist to follow, ``url`` only when exactly
  one is named so) - see ``downtify/artist_suggestions.py``
* ``GET  /api/monitor/wanted`` (the Wanted list: per enabled artist
  watch - all for an admin, their own for a user - the releases it
  downloads that the library has partly or not at all, ``{artists:
  [{watch, releases, missing, checking}], totals: {tracks, releases,
  artists, unchecked}, job}``; reads what the sweeps kept, fetches
  nothing) and ``POST /api/monitor/wanted/(check-all|download-all|stop)``
  (read every artist's unchecked tracklists, or download every artist's
  gaps, one artist at a time as one job - ``409 wanted_busy`` while one
  runs; stop ends download-all after the artist it is on, check-all at
  the next release it reads) - see
  ``downtify/wanted_routes.py``
* ``GET|PUT /api/likes`` and ``POST /api/likes/clear`` (the heart on a
  library track; while any song is liked they are also written out as a
  playlist)
* ``POST /api/podcasts/resolve`` (preview a podcast from a pasted RSS
  or Spotify show/episode link) and ``GET /api/podcasts/search``
  (free-text, via the iTunes podcast directory)
* ``POST /api/podcasts/subscribe``, ``GET /api/podcasts/shows``,
  ``GET|PATCH|DELETE /api/podcasts/shows/{id}`` and
  ``GET /api/podcasts/shows/{id}/episodes`` (subscriptions are a watch
  kind in ``monitor.py``, checked on the same schedule as playlists and
  artists — see ``downtify.podcasts``)
* ``POST /api/podcasts/episodes/{id}/download``,
  ``DELETE /api/podcasts/episodes/{id}`` and
  ``PUT /api/podcasts/episodes/{id}/playback`` (per-episode download,
  removal and resume position)
* ``POST /api/discover`` (suggested artists the library doesn't have
  yet - body ``{library: [{name, tracks, liked}]}``, the Library page's
  own artist grouping; response ``{artists: [{name, deezer_id,
  picture_url, fans, score, because}], seeds, partial}`` - see
  ``downtify.discover``), ``POST /api/discover/collections`` (albums and
  playlists built on those artists - same body plus ``albums: [{artist,
  title}]`` and ``playlist_ids``; response ``{albums, more_albums,
  playlists, artist_urls, partial}``; Spotify only), ``POST
  /api/discover/collections/deezer`` (the same shelves from Deezer
  alone, the web page's first answer - body adds ``playlist_names``;
  every item carries ``source: 'deezer'`` and Deezer ids, albums also
  ``key``, playlists are Deezer's "100% <artist>"), ``POST
  /api/discover/collections/spotify`` (what Spotify adds, the second
  answer - body adds ``shown``, the album ``key``\\ s already on the page;
  albums matched to Deezer by name come with ``source: 'deezer'``, the
  rest ``'spotify'``; playlists are only Spotify's "This Is <artist>"),
  ``POST|DELETE
  /api/discover/listens`` (count
  one listen to an artist - body ``{artist}`` - or forget them all; the
  body may also name the song - ``title``, ``album``, ``duration``,
  ``genre``, its library ``file`` - and an app sends ``track_id``,
  ``played_at`` and ``play_id``: every counted listen also goes into the
  account's play history, see ``GET /api/stats``) and
  ``GET|POST|DELETE /api/discover/blocked`` (artists never to suggest -
  ``POST`` body ``{name}``, ``DELETE`` takes ``?name=``)
* ``GET  /api/stats`` (the signed-in account's own listening and
  download stats - ``?days=`` 7, 30, 90, 365 or 0 for all time,
  ``?tz=`` its UTC offset in minutes: ``{days, from, to, unit,
  tracked_since, listening, downloads, series}`` - top artists, albums,
  songs and genres from its play history, what it downloaded, and both
  per day, week or month), ``POST /api/stats/listens`` (a streamed song
  that isn't in the library played long enough - body ``{artist, title,
  album, duration, genre, played_at, play_id}``; play history only,
  Discover isn't told) and ``DELETE /api/stats/listens`` (clear the
  account's play history; Discover's listens stay) - see
  ``downtify/stats_routes.py``
 * ``GET  /api/preview`` (a song's 30 s preview clip from Deezer, for a
   song with no ``preview_url`` of its own - ``?artist=&title=&duration=``,
   response ``{preview_url}``, ``""`` when Deezer has no matching song)
 * ``GET  /api/buy`` (where to buy a song, album or artist's music to
   support them - ``?artist=&title=&album=&country=``, response ``{kind,
   query, links}``: the iTunes Store item with its price when found,
   Bandcamp and Qobuz searches, the artist's website from their saved
   profile - see ``downtify.buy_links``)
 * ``GET  /api/similar/tracks`` (tracks similar to ``?artist=&track=``
   via YouTube Music's own radio mix for the track - downloadable song
   rows plus ``match`` - see
   ``downtify.providers.youtube_similar_tracks``)
 * ``GET  /api/stream`` (a track's full audio as a fresh,
   short-lived direct URL - ``?video_id=`` - for third-party clients;
   the web player behind a song that isn't downloaded yet uses
   ``/api/stream/file`` below instead - see ``downtify.stream``)
 * ``GET  /api/music-video`` (``?file=`` a library song: ``{video,
   url}`` for its saved music video, ``404`` when it has none) and ``GET
   /api/music-video/file`` (``?file=``: that video, seekable) - see
   ``downtify/music_video.py``
 * ``GET  /api/stream/file`` (that same audio downloaded once into
   ``/data/stream_cache`` and served from this server with seeking
   support - ``?video_id=``; what the web player streams, so playback
   never depends on the browser reaching YouTube itself)
 * ``POST /api/stream/prefetch`` (body ``{video_id}``: start caching
   that audio in the background and answer ``{queued: true}`` at once -
   how the player warms the next track up)
* ``GET  /api/server/info`` (public: server id, name, version,
  ``api_version``, ``require_sign_in`` (always true), capabilities) and
  ``PATCH /api/server`` (``{name}``) - see ``downtify/auth_routes.py``
* ``GET  /api/auth/status``, ``POST /api/auth/login`` (``{username,
  password}``), ``POST /api/auth/logout`` (signing in), ``GET|PATCH|DELETE
  /api/auth/devices[/{id}]`` (your paired apps; everyone's for an admin),
  ``POST /api/auth/revoke-all`` (everyone signed out), ``POST
  /api/auth/pairing``, ``GET|DELETE /api/auth/pairing/{id}``, ``POST
  /api/auth/pair`` (pairing an app), ``POST /api/auth/token`` (an app
  signs in: ``{username, password, device_name, platform}``) and ``POST
  /api/auth/ws-ticket`` - see ``downtify/auth.py`` for who may call what
* ``GET|PATCH /api/me``, ``PUT /api/me/password``, ``GET|PUT
  /api/me/preferences``, ``POST /api/me/sign-out-everywhere`` (your
  account), ``GET|POST /api/users``, ``PATCH|DELETE /api/users/{id}``
  (admins), ``GET /api/activity``, ``GET /api/activity/now`` (admins) and
  ``POST /api/activity/playback`` (players report what they play) - see
  ``downtify/account_routes.py``
* ``GET  /api/me/storage`` (your storage quota: ``{used, limit,
  remaining, unlimited, exceeded, source, own}``), ``GET
  /api/users/storage``, ``PUT /api/users/storage/default``, ``PUT
  /api/users/{id}/storage`` (``{quota_bytes}``: bytes, ``-1`` unlimited,
  ``null`` the default) and ``POST /api/users/{id}/storage/reset``
  (admins) - see ``downtify/storage_quota_routes.py``. A download asked
  for, or starting, while its account is out of space is refused with
  ``507`` and a message giving the space used and left
* ``/api/v1/...``: the apps' API, by track id - ``GET /api/v1/library``
  (``?since=`` change feed), ``GET /api/v1/tracks/{id}`` (and
  ``/stream``, ``/cover``, ``/lyrics``), ``GET|POST|DELETE
  /api/v1/playlists`` (``/rename``, ``/tracks``, ``/order``),
  ``POST|DELETE /api/v1/playlists/follow``, ``POST /api/v1/playlists/seen``,
  ``GET|POST /api/v1/playlists/hidden``,
  ``GET /api/v1/usernames``, ``GET|PUT /api/v1/likes`` and
  ``POST /api/v1/sign`` - see
  ``downtify/mobile_routes.py`` and ``docs/mobile-client-contract.md``
* ``WS   /api/ws`` (also ``library_changed``, ``playlists_changed``,
  ``device_paired`` messages; a device token, session cookie or ``?ticket=`` is needed)
* ``GET  /api/check_update``
"""

from __future__ import annotations

import asyncio
import base64
import concurrent.futures.thread as cf_thread
import contextlib
import hashlib
import json
import mimetypes
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import (
    Any,
    AsyncIterator,
    Callable,
    Collection,
    Iterable,
    Optional,
)
from urllib.parse import quote, urlencode

from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from loguru import logger
from starlette.requests import HTTPConnection

from . import (
    artist_catalogue,
    artist_photo_proxy,
    artist_profile,
    audio_replace,
    backup,
    catalog_worker,
    compilation,
    cookie_refresh,
    cover_sources,
    deezer,
    disk_guard,
    download_sources,
    integration_check,
    library_import,
    library_only,
    library_upgrade,
    library_visibility,
    lyrics,
    m3u,
    music_video,
    musicbrainz,
    navidrome_ratings,
    notifications,
    providers,
    retry_backoff,
    slskd_outage,
    spotify,
    spotify_companion,
    stream,
    watch_reads,
)
from .activity import ActivityLog, NowPlaying, describe_user_agent
from .album_artist import PLAYLIST_ALBUM, as_playlist_album
from .artist_suggestions import artist_candidates, artist_suggestions
from .audio_formats import normalize_formats
from .auth import (
    AuthStore,
    PairingStore,
    Principal,
    RateLimiter,
    TicketStore,
    client_ip,
    trusted_proxies_from_env,
)
from .buy_links import buy_links
from .cookies import MAX_COOKIES_BYTES, CookiesStore, InvalidCookiesFile
from .cover_cache import CoverArtCache
from .cover_thumbs import CoverThumbs
from .db import runtime as db_runtime
from .deemix_provider import (
    DEFAULT_SETTINGS as DEEMIX_DEFAULTS,
)
from .deemix_provider import (
    DeemixError,
    check_deemix,
)
from .deemix_provider import (
    normalize_settings as normalize_deemix_settings,
)
from .deemix_provider import (
    validate_settings as validate_deemix_settings,
)
from .discover import (
    DiscoverStore,
    artist_key,
    collections,
    deezer_collections,
    recommendations,
    spotify_collections,
)
from .download_log import OUTCOME_COMPLETED, OUTCOME_SKIPPED, DownloadLog
from .download_queue import PendingDownload, PendingDownloads, queue_pause
from .downloader import (
    AUDIO_PROVIDERS,
    DOWNLOAD_EXECUTOR,
    MAX_PARALLEL_DOWNLOADS,
    MAX_TRACK_DURATION_SECONDS,
    Downloader,
    NoAudioMatchError,
    TrackTooLongError,
    save_playlist_cover,
    source_attempts,
)
from .external_library import (
    effective_external_library,
    extra_dirs_from_settings,
)
from .external_playlists import (
    ExternalPlaylistImports,
    discover_external_playlists,
)
from .external_sync import (
    ExternalSyncJob,
    folders_removed,
    run_external_sync,
    unmap_extra_folder,
)
from .file_providers import FileProviders, providers_for
from .fs_suggest import suggest_directories
from .library_cache_keys import file_content_key_from_name_and_size
from .library_catalog import (
    LOOKUP_SONG_MAX,
    LibraryContext,
    drop_library_listing_files,
    entry_content_key,
    library_album_index,
    library_artist_index,
    library_context_from_state,
    library_home_summary,
    list_entries_for_stored_paths,
    list_library_paths,
    listing_for_request,
    lookup_library_songs,
    merge_library_listing_file,
    refresh_library_listing_files,
    resolve_library_file,
    resolve_library_video,
)
from .library_delete import (
    delete_library_files,
    delete_playlist_from_library,
    remove_playlist_shell,
)
from .library_match import (
    LibraryMatcher,
    build_matcher,
    request_sources,
)
from .library_metadata import read_audio_metadata
from .library_metadata_cache import LibraryMetadataCache
from .library_paths import (
    library_stored_path,
    locate_library_file,
    slskd_dir_from_downloader,
)
from .library_paths_cache import (
    add_invalidation_listener,
    invalidate_library_paths_cache,
    peek_cached_path_pairs,
)
from .library_reconcile import (
    playlist_refresh_enabled,
    reconcile_and_refresh,
    refresh_playlists_after_moves,
)
from .library_songs import LibrarySongs
from .library_sync import LibrarySync
from .library_usage import (
    UsageSnapshots,
    library_snapshot,
    snapshot_of,
    usage_report,
)
from .library_visibility import HiddenRules, LibraryVisibility
from .likes import (
    LIKED_PLAYLIST_NAME,
    LikedTracks,
    content_key_for,
    is_liked_playlist,
    remap_moved,
    sync_liked_playlist,
)
from .loudness import LoudnessAnalyzer
from .lyrics_cache import LyricsLookupCache
from .manual_playlists import (
    ManualPlaylistError,
    copy_playlist,
    create_manual_playlist,
    detach_imported_playlist,
    edit_manual_playlist,
    existing_playlist_names,
    remove_manual_playlist_cover,
    rename_manual_playlist,
    reorder_manual_playlist,
    save_manual_playlist_cover,
)
from .monitor import (
    ALL_RELEASE_TYPES,
    KIND_ARTIST,
    KIND_PLAYLIST,
    KIND_PODCAST,
    SOURCE_SPOTIFY,
    LibraryStores,
    MonitoredPlaylist,
    PlaylistMonitorDB,
    check_running,
    check_watch,
    companion_reads,
    download_playlist_cover,
    fetch_playlist,
    musicbrainz_artist_key,
    normalize_release_types,
    parse_playlist_url,
    playlist_watch_key,
    take_inventory,
)
from .monitor import saved_watch_cover as monitor_saved_watch_cover
from .monitor import watch_cover_url as monitor_watch_cover_url
from .navidrome import (
    NavidromeClient,
    _effective_navidrome_settings,
    cache_navidrome_song_id,
    enrich_song_from_library_file,
    sync_playlist_to_navidrome,
)
from .navidrome_index import NavidromeIndex
from .navidrome_listens import (
    StoreWithNavidrome,
    navidrome_taste,
    with_starred,
)
from .play_history import PlayHistory, clean_play_id, play_row
from .playlist_batches import (
    LibrarySnapshot,
    PlaylistBatchStore,
    active_queue_count_for_playlist,
    split_tracks_by_library,
)
from .playlist_catalog import ManualPlaylistOwners, PlaylistCatalog
from .playlist_diagnostics import (
    PlaylistDiagnosticsContext,
    build_playlist_diagnostics,
)
from .playlist_hidden import (
    HiddenSongs,
    HiddenSongsError,
    PlaylistHiddenSongs,
    catalog_names_for,
    hidden_key,
    hide_playlist_songs,
    show_playlist_songs,
    source_track_ids,
)
from .playlist_listing import list_library_playlists
from .playlist_mosaic import MAX_PLAYLIST_COVER_BYTES, keep_explicit_cover
from .playlist_shares import (
    PRIVATE,
    SHARED,
    VISIBILITIES,
    PlaylistShares,
    ShareView,
    share_key,
)
from .playlist_spotify_cache import (
    PlaylistSpotifyCache,
    fetch_playlist_tracks,
)
from .podcasts import (
    PODCASTS_DIRNAME,
    EpisodeInfo,
    PodcastFeedNotFoundError,
    PodcastStore,
    best_cover_bytes,
    download_episode,
    fetch_feed,
    resolve_spotify_podcast,
    search_shows,
)
from .saved_links import (
    MAX_SAVED_LINKS,
    LinkTarget,
    SavedLinks,
    SavedLinksFull,
    saved_link_target,
)
from .server_identity import ServerIdentity
from .slskd_misses import SlskdMisses
from .slskd_provider import (
    SlskdClient,
    normalize_slskd_quality,
    reset_slskd_parallelism,
)
from .still_missing import still_missing
from .storage_forecast import held_counts
from .storage_forecast import window_start as forecast_window_start
from .storage_quota import (
    QUOTA_STATUS_CODE,
    QuotaExceededError,
    StorageQuotas,
    effective_quota,
    exceeded_message,
    quota_status,
    used_bytes,
)
from .storage_scan import plan_folders, scan_folders
from .stream import StreamCache
from .track_index import (
    TrackIndex,
    normalize_spotify_track_id,
    resolve_existing_download,
)
from .track_owners import TrackOwners
from .traffic import DIRECTION_IN, TrafficCounters
from .transcode import Transcoder
from .update_check import UpdateChecker
from .watch_history import OUTCOME_UNKNOWN
from .watch_stats import (
    DEFAULT_DAYS,
    clamp_days,
    first_events,
    holders_by_file,
    norm_path,
    provenance,
    providers_from_events,
    watch_stats,
)

MIN_PARALLEL_DOWNLOADS = 1

MIN_DOWNLOAD_DELAY_SECONDS = 0
MAX_DOWNLOAD_DELAY_SECONDS = 300

#: Longest track taken (seconds); ``0`` takes everything. The default
#: is :data:`downtify.downloader.MAX_TRACK_DURATION_SECONDS`.
MIN_TRACK_DURATION_SETTING_SECONDS = 0
MAX_TRACK_DURATION_SETTING_SECONDS = 6 * 3600

MIN_COVER_RESOLUTION = 300
MAX_COVER_RESOLUTION = 3000
#: iTunes serves up to 3000px; nothing larger is ever offered.
MAX_COVER_MIN_RESOLUTION = 3000


def _clamp_retry_budget(value: Any) -> int:
    try:
        return max(0, min(1440, int(value)))
    except (TypeError, ValueError, OverflowError):
        return 0


DEFAULT_SETTINGS: dict[str, Any] = {
    'library_only': False,
    'audio_providers': ['youtube-music'],
    'deemix': dict(DEEMIX_DEFAULTS),
    'lyrics_providers': list(lyrics.PROVIDER_ORDER),
    'download_lyrics': True,
    # Keep only time-synced lyrics; plain ones count as none found.
    'lyrics_synced_only': False,
    'lyrics_lrc_beside': True,
    'lyrics_lrc_dir': lyrics.DEFAULT_LYRICS_LRC_DIR,
    'format': 'mp3',
    'bitrate': '320',
    # Formats a download never brings into the library, whatever the
    # source (see downtify/audio_formats.py).
    'avoid_formats': [],
    # Decode each new YouTube/SoundCloud download once, before it is
    # converted; a damaged one (too short, decoding errors) is replaced by
    # the next best format (downloader._damaged_source).
    'verify_downloaded_audio': True,
    'output': '{artists} - {title}.{output-ext}',
    'generate_m3u': True,
    # Save each downloaded song's music video next to it (issue #680,
    # downtify/music_video.py), named by ``music_video_name``.
    'download_music_videos': False,
    'music_video_name': music_video.DEFAULT_NAME,
    'music_video_format': music_video.DEFAULT_FORMAT,
    'download_cover_art_playlists': True,
    # Whether Downtify may save an artist's photo/banner on its own: when
    # their Library page is first opened and when one of their tracks
    # finishes downloading (``enrich_artist_after_download``). The manual
    # picker on an artist's Library page never checks these.
    'download_cover_art_artist': True,
    'download_cover_art_artist_banner': False,
    # Artist Watch also reads Deezer's discography of a watched artist:
    # YouTube Music's artist page doesn't list every release of every
    # artist (see ``monitor._artist_discography``).
    'artist_watch_deezer': True,
    # ...and MusicBrainz's release groups that neither lists (mixtapes,
    # older releases), with the secondary types let in by
    # ``artist_watch_musicbrainz_kinds`` (``musicbrainz.KINDS`` names).
    'artist_watch_musicbrainz': True,
    'artist_watch_musicbrainz_kinds': ['mixtape', 'soundtrack'],
    # Artist Watch gives every release its own copy of a song it shares
    # with another (a greatest hits, a deluxe edition) instead of linking
    # the copy the library already has (issue #546).
    'artist_watch_complete_albums': False,
    'max_parallel_downloads': 3,
    # Pause downloads while a folder Downtify writes to has less free
    # space than this, in GB (downtify/disk_guard.py); 0 = never.
    'min_free_space_gb': 5,
    'download_delay_seconds': 0,
    'download_retry_budget_minutes': 0,
    'max_track_duration_seconds': MAX_TRACK_DURATION_SECONDS,
    'external_sync_delay_seconds': 0,
    'cover_resolution': providers.DEFAULT_COVER_RESOLUTION,
    # Smallest acceptable cover (px, short side); 0 = off. Below it a
    # larger one is looked for (downloader._download_cover_meeting).
    'cover_min_resolution': 0,
    # Hours between automatic backups (0: off; downtify/backup.py).
    'backup_interval_hours': 0,
    # Ask Spotify, iTunes and YouTube Music for every download's cover and
    # embed the largest (downloader._download_cover_meeting).
    'cover_largest': False,
    # Write each download's ISRC, the recording's own code (downtify.isrc).
    'write_isrc': True,
    # Measure each download and write its ReplayGain track gain, for
    # players that level songs from tags (downtify/replaygain.py).
    'write_replaygain': False,
    # Identify songs by their sound with AcoustID (downtify/acoustid.py).
    # Off until an admin turns it on and saves their own API key, which
    # is kept apart from these settings.
    'acoustid_enabled': False,
    # Let Aurral use Downtify as a download source (downtify/aurral.py,
    # Settings > Apps > Aurral). Off: nothing changes.
    'aurral_enabled': False,
    'download_cover_art': True,
    'overwrite_existing_files': True,
    # With overwrite_existing_files on, a song downloaded again only
    # replaces the file of the same name with audio at least as good
    # (downtify/audio_quality.py, Downloader._keep_if_worse).
    'overwrite_keep_better': False,
    'organize_by_artist': True,
    'organize_by_album': True,
    # A new download goes into an existing folder whose name differs only
    # in case (``Linkin Park/`` for ``LINKIN PARK``) instead of creating a
    # second one on a case-sensitive disk (Downloader._case_matched).
    'match_folder_case': True,
    'search_albums': True,
    'mini_player_enabled': True,
    # The language the web UI is shown in (``en``, ``pt-BR``...). The choice
    # lives in the browser, so the page tells the server (see
    # ``model/settings.js``): work that runs without a browser, like an
    # artist's bio fetched after a download, needs it. ``''`` until a page
    # has said - then there is no language to fetch in.
    'ui_language': '',
    # Soulseek via slskd, used when 'slskd' is in audio_providers.
    'slskd': {
        'enabled': False,
        'base_url': '',
        'api_key': '',
        'download_dir': '/downloads',
        'source_dir': '/slskd',
        'leave_in_place': True,
        # Keep the cover an slskd file came with when it is larger than
        # the one Downtify fetches (downloader._keep_larger_file_cover).
        'keep_file_cover': False,
        'timeout_seconds': 20,
        'search_retries': 5,
        'search_poll_seconds': 15,
        'download_attempts': 5,
        # Pause the queue after this many songs in a row slskd couldn't
        # search for (downtify/slskd_outage.py); 0 = never.
        'outage_pause_after': 25,
        'poll_interval_seconds': 5,
        'poll_max_attempts': 60,
        'download_timeout_seconds': 600,
        'queued_timeout_seconds': 180,
        'duration_tolerance_seconds': 10,
        'duration_tolerance_percent': 15,
        'mix_duration_tolerance_percent': 50,
        'extensions': ['mp3', 'flac'],
        'strict_format_priority': False,
        'extensions_whitelist': False,
        'min_bitrate': 256,
        # Fine-tune quality (see slskd_provider.normalize_slskd_quality).
        'advanced': False,
        'unknown_bitrate': 'auto',
        'format_min_bitrate': {},
        'max_bitrate': 0,
        'prefer_bitrate': False,
    },
    # Navidrome (Subsonic API) playlist sync after playlist downloads.
    'sync_navidrome': True,
    # Whether users may share their playlists with other users (each user
    # also chooses whether to see public ones: ``show_public_playlists``).
    'allow_playlist_sharing': True,
    # Each user sees only their own songs (issue #620): the ones they
    # downloaded and those of the playlists they may open. Admins still
    # see everything. See ``allowed_entry_keys``.
    'per_user_library': False,
    # The Navidrome account's plays and stars count in admins' Discover
    # (issue #423, ``downtify/navidrome_listens.py``).
    'discover_navidrome_plays': False,
    'navidrome': {
        'enabled': False,
        'url': '',
        'username': '',
        'password': '',
        'admin_username': '',
        'admin_password': '',
        'public_playlist': False,
        # Let Navidrome build playlists from the M3U files (see
        # navidrome.sync_playlist_to_navidrome) instead of creating them.
        'm3u_import': False,
        'scan_after_download': True,
        'scan_full': False,
        # Hold Downtify's scans while a Navidrome client is playing.
        'scan_when_idle': False,
        'scan_wait_seconds': 120,
        'scan_poll_seconds': 5,
        'scan_retry_seconds': 15,
        'client_name': 'Downtify',
        'api_version': '1.16.1',
    },
    # Deezer-popularity star ratings for the Navidrome library (see
    # downtify.navidrome_ratings).
    'navidrome_ratings': dict(navidrome_ratings.DEFAULTS),
    # Folders of already-tagged audio to include in the library (in
    # place). Synced from Settings → Library; see
    # ``downtify.external_library``.
    'external_library': {
        'folders': [],
    },
    # Keep extracted cover art under /data/cover_cache for faster Library
    # and Player loads.
    'cache_cover_art': False,
    # Defaults the Library upgrade scan starts from (see
    # downtify.library_upgrade); a scan request may override them.
    'library_upgrade': {
        'artwork_min_px': library_upgrade.DEFAULT_ARTWORK_MIN_PX,
        'artwork_source': cover_sources.PREFERENCE_HIGHEST,
        'recheck_days': library_upgrade.DEFAULT_RECHECK_DAYS,
    },
}

# Settings stored as nested objects: saved values are merged over the
# defaults key by key, so a settings.json from an older version still gets
# every newer option.
_NESTED_SETTINGS = (
    'deemix',
    'slskd',
    'navidrome',
    'navidrome_ratings',
    'library_upgrade',
    'external_library',
)


def _clamp_parallel_downloads(value: Any) -> int:
    """Coerce and clamp a requested parallel-download count.

    Keeps the setting inside ``[MIN_PARALLEL_DOWNLOADS,
    MAX_PARALLEL_DOWNLOADS]`` regardless of what the client sends, so a
    malformed or malicious payload can't spin up an unbounded number of
    concurrent yt-dlp/ffmpeg processes.
    """
    try:
        count = int(value)
    except (TypeError, ValueError):
        count = DEFAULT_SETTINGS['max_parallel_downloads']
    return min(MAX_PARALLEL_DOWNLOADS, max(MIN_PARALLEL_DOWNLOADS, count))


def _clamp_download_delay(value: Any) -> float:
    """Coerce and clamp the requested inter-download delay, in seconds.

    Keeps the setting inside ``[MIN_DOWNLOAD_DELAY_SECONDS,
    MAX_DOWNLOAD_DELAY_SECONDS]`` regardless of what the client sends,
    so a malformed or malicious payload can't freeze batch/monitor
    downloads for an unbounded amount of time.
    """
    try:
        delay = float(value)
    except (TypeError, ValueError):
        delay = DEFAULT_SETTINGS['download_delay_seconds']
    return min(
        MAX_DOWNLOAD_DELAY_SECONDS, max(MIN_DOWNLOAD_DELAY_SECONDS, delay)
    )


def _clamp_track_duration(value: Any) -> int:
    """Coerce and clamp the longest track taken, in seconds.

    ``0`` takes everything (mixes included); anything else lands inside
    ``[60, MAX_TRACK_DURATION_SETTING_SECONDS]``. Applies to downloads
    and streams alike (see :mod:`downtify.stream`).
    """

    try:
        seconds = int(value)
    except (TypeError, ValueError):
        return int(DEFAULT_SETTINGS['max_track_duration_seconds'])
    if seconds <= 0:
        return MIN_TRACK_DURATION_SETTING_SECONDS
    return min(MAX_TRACK_DURATION_SETTING_SECONDS, max(60, seconds))


def _max_track_duration_seconds() -> int:
    """The live duration bound (downloads and streams share it)."""

    return _clamp_track_duration(
        state.settings.get(
            'max_track_duration_seconds',
            DEFAULT_SETTINGS['max_track_duration_seconds'],
        )
    )


_UI_LANGUAGE_RE = re.compile(r'[a-z]{2}(-[A-Z]{2})?')


def _clean_ui_language(value: Any) -> str:
    """*value* when it is a language code of the shape the web UI uses
    (``en``, ``pt-BR``), else ``''``. It ends up in ``settings.json`` and in
    other services' requests, so nothing else is kept."""

    code = value.strip() if isinstance(value, str) else ''
    return code if _UI_LANGUAGE_RE.fullmatch(code) else ''


def _clamp_cover_resolution(value: Any) -> int:
    """Coerce and clamp the requested cover art target size, in pixels.

    Keeps the setting inside ``[MIN_COVER_RESOLUTION,
    MAX_COVER_RESOLUTION]``. It is the size every download's cover aims
    for (``downloader.cover_goal``): YouTube Music and iTunes covers are
    asked for at it (see ``providers.set_cover_resolution``), Deezer's
    nearest fixed size is picked (``deezer._cover_from_images``), and a
    track whose own cover is smaller - every Spotify track, whose
    largest is 640px - gets the largest those sources have.
    ``MAX_COVER_RESOLUTION`` is the largest master either has been seen
    to keep.
    """
    try:
        px = int(value)
    except (TypeError, ValueError):
        px = DEFAULT_SETTINGS['cover_resolution']
    return min(MAX_COVER_RESOLUTION, max(MIN_COVER_RESOLUTION, px))


def _clamp_cover_min_resolution(value: Any) -> int:
    """The minimum cover size in pixels: ``0`` (off) up to
    :data:`MAX_COVER_MIN_RESOLUTION`."""

    try:
        px = int(value)
    except (TypeError, ValueError):
        return 0
    return min(MAX_COVER_MIN_RESOLUTION, max(0, px))


def _setting_int(
    data: dict[str, Any],
    key: str,
    default: int,
    *,
    minimum: int,
    maximum: int,
) -> int:
    try:
        value = int(data.get(key) or default)
    except (TypeError, ValueError):
        value = default
    return min(maximum, max(minimum, value))


def _slskd_extensions(raw: dict[str, Any]) -> list[str]:
    value = raw.get('extensions')
    if isinstance(value, str):
        value = value.split(',')
    if not isinstance(value, list):
        value = []
    extensions = [
        str(e).strip().lower().lstrip('.') for e in value if str(e).strip()
    ]
    return extensions or ['mp3', 'flac']


def _effective_slskd_settings(settings: dict[str, Any]) -> dict[str, Any]:
    """Normalized slskd settings (URLs trimmed, numbers clamped).

    ``source_dir`` defaults to ``/slskd`` when files are left in place and
    to the download folder otherwise. The parallel-download limit is taken
    from the global setting, capped at 8 for slskd.
    """

    raw = settings.get('slskd')
    if not isinstance(raw, dict):
        raw = {}
    download_dir = str(raw.get('download_dir') or '/downloads').strip()
    leave_in_place = raw.get('leave_in_place')
    leave_in_place = True if leave_in_place is None else bool(leave_in_place)
    source_dir = str(raw.get('source_dir') or '').strip() or (
        '/slskd' if leave_in_place else download_dir
    )

    def bounded(key: str, default: int, low: int, high: int) -> int:
        return _setting_int(raw, key, default, minimum=low, maximum=high)

    try:
        min_bitrate = int(raw.get('min_bitrate'))
    except (TypeError, ValueError):
        min_bitrate = 256
    min_bitrate = min(10000, max(0, min_bitrate))

    return {
        'enabled': bool(raw.get('enabled', False)),
        'base_url': str(raw.get('base_url') or '').strip().rstrip('/'),
        'api_key': str(raw.get('api_key') or '').strip(),
        'download_dir': download_dir,
        'source_dir': source_dir,
        'leave_in_place': leave_in_place,
        'keep_file_cover': bool(raw.get('keep_file_cover', False)),
        'extensions': _slskd_extensions(raw),
        'timeout_seconds': bounded('timeout_seconds', 20, 5, 120),
        'search_retries': bounded('search_retries', 5, 1, 20),
        'search_poll_seconds': bounded('search_poll_seconds', 15, 3, 60),
        'download_attempts': bounded('download_attempts', 5, 1, 10),
        # 0 is a real value here (never pause), so not ``bounded``.
        'outage_pause_after': slskd_outage.pause_after(raw),
        'poll_interval_seconds': bounded('poll_interval_seconds', 5, 1, 30),
        'poll_max_attempts': bounded('poll_max_attempts', 60, 1, 300),
        'download_timeout_seconds': bounded(
            'download_timeout_seconds', 600, 30, 3600
        ),
        'queued_timeout_seconds': bounded(
            'queued_timeout_seconds', 180, 15, 3600
        ),
        'duration_tolerance_seconds': bounded(
            'duration_tolerance_seconds', 10, 1, 120
        ),
        'duration_tolerance_percent': bounded(
            'duration_tolerance_percent', 15, 1, 100
        ),
        'mix_duration_tolerance_percent': bounded(
            'mix_duration_tolerance_percent', 50, 1, 200
        ),
        'strict_format_priority': bool(
            raw.get('strict_format_priority', False)
        ),
        'extensions_whitelist': bool(raw.get('extensions_whitelist', False)),
        'min_bitrate': min_bitrate,
        **normalize_slskd_quality(raw),
        'max_parallel_downloads': _setting_int(
            settings, 'max_parallel_downloads', 3, minimum=1, maximum=8
        ),
        'avoid_formats': normalize_formats(
            settings.get('avoid_formats'),
            exclude=[settings.get('format') or 'mp3'],
        ),
    }


def _effective_deemix_settings(settings: dict[str, Any]) -> dict[str, Any]:
    return normalize_deemix_settings(settings.get('deemix'))


def _effective_audio_providers(settings: dict[str, Any]) -> list[str]:
    """Enabled audio providers in the configured order.

    slskd (and Deemix) is dropped while it's disabled; with nothing left,
    YouTube Music is used. Otherwise the list is exactly what was chosen:
    slskd on its own stays on its own (issue #471), so a track slskd
    can't find fails rather than coming from YouTube behind the user's
    back.
    """

    slskd_enabled = bool(_effective_slskd_settings(settings).get('enabled'))
    out: list[str] = []
    for raw in settings.get('audio_providers') or []:
        name = str(raw or '').strip()
        if name == 'slskd' and not slskd_enabled:
            continue
        if (
            name == 'deemix'
            and not _effective_deemix_settings(settings)['enabled']
        ):
            continue
        if name in AUDIO_PROVIDERS and name not in out:
            out.append(name)
    return out or ['youtube-music']


def _validate_integration_settings(
    slskd: dict[str, Any], navidrome: dict[str, Any]
) -> None:
    """Reject enabling slskd/Navidrome without the fields they need."""

    if slskd.get('enabled'):
        if not slskd.get('base_url'):
            raise HTTPException(
                status_code=400,
                detail='slskd base URL is required when enabled',
            )
        if not slskd.get('api_key'):
            raise HTTPException(
                status_code=400,
                detail='slskd API key is required when enabled',
            )
    if navidrome.get('enabled'):
        for key, label in (
            ('url', 'URL'),
            ('username', 'username'),
            ('password', 'password'),
        ):
            if not navidrome.get(key):
                raise HTTPException(
                    status_code=400,
                    detail=f'Navidrome {label} is required when enabled',
                )


def _organize_enabled() -> bool:
    """True when tracks are routed into per-artist/per-album folders.

    In that case per-playlist folders are bypassed, so the M3U must be
    written to the legacy ``Playlists/`` directory where its relative
    track paths still resolve.
    """

    d = state.downloader
    return bool(d and (d.organize_by_artist or d.organize_by_album))


def _effective_lyrics_providers(settings: dict[str, Any]) -> list[str]:
    """The lyrics providers to try, in order."""

    return lyrics.providers_from_settings(settings)


class ConnectionManager:
    """Tracks the active WebSocket clients keyed by ``client_id``."""

    def __init__(self) -> None:
        self._clients: dict[str, WebSocket] = {}
        # client_id -> the paired device it belongs to, if any, so a
        # revoked device's socket can be closed at once.
        self._devices: dict[str, str] = {}
        # client_id -> the signed-in user, so a user signed out
        # everywhere (or deleted) is disconnected too.
        self._users: dict[str, int] = {}
        # Sockets that see every download job event (admins).
        self._admins: set[str] = set()

    async def connect(
        self,
        client_id: str,
        ws: WebSocket,
        device_id: str = '',
        user_id: int = 0,
        is_admin: bool = False,
    ) -> None:
        await ws.accept()
        self._clients[client_id] = ws
        if device_id:
            self._devices[client_id] = device_id
        else:
            self._devices.pop(client_id, None)
        if user_id:
            self._users[client_id] = user_id
        else:
            self._users.pop(client_id, None)
        if is_admin:
            self._admins.add(client_id)
        else:
            self._admins.discard(client_id)

    def disconnect(self, client_id: str) -> None:
        self._clients.pop(client_id, None)
        self._devices.pop(client_id, None)
        self._users.pop(client_id, None)
        self._admins.discard(client_id)

    async def send_user(self, user_id: int, message: dict[str, Any]) -> None:
        """Send *message* to every socket of *user_id*."""

        for cid in [c for c, uid in self._users.items() if uid == user_id]:
            await self.send(cid, message)

    async def close_user(self, user_id: int) -> None:
        """Close every socket of *user_id*, browsers and apps (``4401``)."""

        doomed = [cid for cid, uid in self._users.items() if uid == user_id]
        sockets = [self._clients.pop(cid, None) for cid in doomed]
        for cid in doomed:
            self._users.pop(cid, None)
            self._devices.pop(cid, None)
        await asyncio.gather(
            *(ws.close(code=4401) for ws in sockets if ws is not None),
            return_exceptions=True,
        )

    async def close_device(self, device_id: str = '') -> None:
        """Close the sockets of *device_id* - every paired device's when
        it's empty (``4401``: signed out)."""

        doomed = [
            cid
            for cid, dev in self._devices.items()
            if dev and (not device_id or dev == device_id)
        ]
        sockets = [self._clients.pop(cid, None) for cid in doomed]
        for cid in doomed:
            self._devices.pop(cid, None)
        await asyncio.gather(
            *(ws.close(code=4401) for ws in sockets if ws is not None),
            return_exceptions=True,
        )

    async def send(self, client_id: str, message: dict[str, Any]) -> None:
        ws = self._clients.get(client_id)
        if ws is None:
            return
        try:
            await ws.send_text(json.dumps(message))
        except Exception:
            self._clients.pop(client_id, None)

    async def broadcast_job(
        self, user_ids: Collection[int], message: dict[str, Any]
    ) -> None:
        """A download job event: its waiters and the admins, nobody else.

        The titles in job events would otherwise tell every connected
        client what someone else is downloading (``GET /api/queue`` is
        filtered the same way). Ownerless jobs keep the old broadcast.
        """

        targets_set = {int(uid) for uid in user_ids if uid}
        if not targets_set:
            await self.broadcast(message)
            return
        targets = [
            cid for cid, uid in self._users.items() if uid in targets_set
        ]
        targets += [cid for cid in self._admins if cid not in targets]
        for client_id in targets:
            await self.send(client_id, message)

    async def broadcast(self, message: dict[str, Any]) -> None:
        # Serialized once, sent to every client concurrently: one slow
        # client (a phone on a weak connection) no longer delays the rest.
        clients = list(self._clients.items())
        if not clients:
            return
        text = json.dumps(message)
        results = await asyncio.gather(
            *(ws.send_text(text) for _, ws in clients),
            return_exceptions=True,
        )
        for (client_id, ws), result in zip(clients, results):
            # Only drop that exact socket: the client may have reconnected
            # under the same id while the sends were in flight.
            if isinstance(result, Exception) and (
                self._clients.get(client_id) is ws
            ):
                self._clients.pop(client_id, None)

    async def close_all(self, code: int = 1012) -> None:
        """Close every tracked socket (``1012`` = service restart).

        Cleared before awaiting so a concurrent reconnect cannot land in
        the map we are tearing down. Safe if uvicorn already closed the
        transport.
        """
        clients = list(self._clients.items())
        self._clients.clear()
        self._devices.clear()
        self._admins.clear()
        if not clients:
            return
        await asyncio.gather(
            *(ws.close(code=code) for _, ws in clients),
            return_exceptions=True,
        )


class AppState:
    version: str = '0.0.0'
    downloader: Optional[Downloader] = None
    connections: ConnectionManager = ConnectionManager()
    settings: dict[str, Any] = dict(DEFAULT_SETTINGS)
    settings_path: Optional[Path] = None
    cookies_store: Optional[CookiesStore] = None
    update_checker: Optional[UpdateChecker] = None
    loop: Optional[asyncio.AbstractEventLoop] = None
    monitor_db: Optional[PlaylistMonitorDB] = None
    download_jobs: dict[str, dict[str, Any]] = {}
    download_semaphore: Optional[asyncio.Semaphore] = None
    # The unfinished jobs and the pause switch, for the next start
    # (downtify/download_queue.py).
    pending_downloads: Optional[PendingDownloads] = None
    # A new version started: the saved failed jobs run again once.
    retry_failed_after_update: bool = False
    # Fire-and-forget work owned by the process (import batches, monitor
    # loops, playlist refresh). Cancelled in :func:`shutdown_resources`.
    background_tasks: set[asyncio.Task[Any]] = set()
    # Library stores in /data/downtify_library.db (opened at startup).
    track_index: Optional[TrackIndex] = None
    navidrome_index: Optional[NavidromeIndex] = None
    metadata_cache: Optional[LibraryMetadataCache] = None
    cover_cache: Optional[CoverArtCache] = None
    playlist_catalog: Optional[PlaylistCatalog] = None
    playlist_batch_store: Optional[PlaylistBatchStore] = None
    playlist_spotify_cache: Optional[PlaylistSpotifyCache] = None
    lyrics_cache: Optional[LyricsLookupCache] = None
    upgrade_runner: Optional[library_upgrade.LibraryUpgradeRunner] = None
    audio_replacements: Any = None
    # Files whose audio an admin replaced by hand (downtify/hand_replaced.py).
    hand_replaced: Any = None
    # Each file's upload and the uploads rejected per song
    # (downtify/download_sources.py).
    download_sources: Any = None
    external_sync: Optional[ExternalSyncJob] = None
    likes: Optional[LikedTracks] = None
    track_owners: Optional[TrackOwners] = None
    music_videos: Optional[music_video.MusicVideos] = None
    storage_quotas: Optional[StorageQuotas] = None
    library_visibility: Optional[LibraryVisibility] = None
    manual_playlist_owners: Optional[ManualPlaylistOwners] = None
    playlist_shares: Optional[PlaylistShares] = None
    # Each account's saved playlist / album links (downtify/saved_links.py).
    saved_links: Optional[SavedLinks] = None
    playlist_hidden: Optional[PlaylistHiddenSongs] = None
    # Which audio provider fetched each file (downtify/file_providers.py).
    file_providers: Optional[FileProviders] = None
    # How each download ended and the library's size day by day, for the
    # library usage page (downtify/download_log.py, library_usage.py).
    download_log: Optional[DownloadLog] = None
    # Why slskd wasn't used (downtify/slskd_misses.py).
    slskd_misses: Optional[SlskdMisses] = None
    usage_snapshots: Optional[UsageSnapshots] = None
    external_playlist_imports: Optional[ExternalPlaylistImports] = None
    loudness_analyzer: Optional[LoudnessAnalyzer] = None
    traffic: Optional[TrafficCounters] = None
    compilation_marks: Optional[compilation.CompilationMarks] = None
    podcasts: Optional[PodcastStore] = None
    discover: Optional[DiscoverStore] = None
    # Each account's plays, for its Stats page (downtify/play_history.py).
    play_history: Optional[PlayHistory] = None
    # Sign-in and paired apps (see downtify/auth.py and auth_routes.py).
    auth: Optional[AuthStore] = None
    pairing: PairingStore = PairingStore()
    ws_tickets: TicketStore = TicketStore()
    login_limiter: RateLimiter = RateLimiter()
    pair_limiter: RateLimiter = RateLimiter()
    identity: Optional[ServerIdentity] = None
    # {host, port, source}: where the server listens and what chose the
    # port (downtify/server_port.py).
    listen: dict[str, Any] = {}
    # What users do (downtify/activity.py), for admins.
    activity: Optional[ActivityLog] = None
    now_playing: NowPlaying = NowPlaying()
    # The mobile API (downtify/mobile_routes.py).
    library_sync: Optional[LibrarySync] = None
    library_trash: Any = None
    transcoder: Optional[Transcoder] = None
    stream_cache: Optional[StreamCache] = None
    cover_thumbs: Optional[CoverThumbs] = None
    discovery: Any = None


state = AppState()


async def library_only_guard(
    connection: HTTPConnection,
) -> AsyncIterator[None]:
    """Apply the same policy to browsers and paired devices."""
    if connection.scope.get('type') != 'http':
        yield
        return
    path = connection.url.path
    if not library_only.remote_route(
        path, connection.scope.get('method', 'GET')
    ):
        yield
    elif (
        library_only.enabled(state.settings)
        and path in library_only.LOCAL_ROUTES
    ):
        yield
    else:
        with library_only.policy.external(state.settings):
            yield


router = APIRouter(dependencies=[Depends(library_only_guard)])
_shutdown_done = False


def spawn_task(coro: Any, *, name: Optional[str] = None) -> asyncio.Task[Any]:
    """Create a task and track it for :func:`shutdown_resources`."""
    if name and name.startswith((
        'playlist-batch',
        'csv-batch',
        'stream-prefetch-',
        'replace-',
        'monitor-initial-check',
        'monitor-manual-check',
        'monitor-wanted',
        'queue-restore',
        'navidrome-ratings',
    )):
        lease = contextlib.ExitStack()
        try:
            lease.enter_context(library_only.policy.external(state.settings))
        except HTTPException:
            coro.close()
            raise

        async def guarded() -> Any:
            try:
                return await coro
            finally:
                lease.close()

        task = asyncio.create_task(guarded(), name=name)

        def release(finished: asyncio.Task[Any]) -> None:
            lease.close()
            if finished.cancelled():
                coro.close()

        task.add_done_callback(release)
    else:
        task = asyncio.create_task(coro, name=name)
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)
    return task


# ---------------------------------------------------------------------------
# Who is asking (see downtify/auth.py) and the activity log
# ---------------------------------------------------------------------------

_TRUSTED_PROXIES = trusted_proxies_from_env()


def principal_of(request: Request) -> Optional[Principal]:
    """Who made *request* (set by the auth middleware), if anyone."""

    return (request.scope.get('state') or {}).get('principal')


def request_user_id(request: Optional[Request]) -> int:
    """The signed-in user behind *request* (``0`` when there is none)."""

    if request is None:
        return 0
    principal = principal_of(request)
    return int(getattr(principal, 'user_id', 0) or 0)


def request_is_admin(request: Optional[Request]) -> bool:
    """Whether *request* was made by an admin (sees every track)."""

    if request is None:
        return False
    principal = principal_of(request)
    return bool(principal is not None and principal.is_admin)


def library_live_sizes() -> dict[str, int]:
    """Content key -> size in bytes of every file the Library lists
    (the cached snapshot; empty when it can't be read)."""

    try:
        entries = listing_for_request(library_context())
    except Exception:
        logger.opt(exception=True).debug('Could not read the library')
        return {}
    sizes: dict[str, int] = {}
    for entry in entries:
        try:
            sizes[entry_content_key(entry)] = int(entry.get('size') or 0)
        except (TypeError, ValueError):
            continue
    sizes.pop('', None)
    return sizes


def _account_is_admin(user_id: int) -> bool:
    auth = state.auth
    if auth is None or getattr(auth, 'auth_disabled', False):
        return True
    try:
        user = auth.users.get(user_id)
    except Exception:
        logger.opt(exception=True).debug('Could not read user {}', user_id)
        return False
    return bool(user and user.get('role') == 'admin')


def storage_status(
    user_id: int,
    *,
    is_admin: Optional[bool] = None,
    sizes: Optional[dict[str, int]] = None,
) -> dict[str, Any]:
    """*user_id*'s storage: what they downloaded, their quota and the
    space left (see :func:`downtify.storage_quota.quota_status`)."""

    admin = _account_is_admin(user_id) if is_admin is None else is_admin
    quotas = state.storage_quotas
    own = quotas.get(user_id) if quotas is not None else None
    default = quotas.default() if quotas is not None else None
    limit, source = effective_quota(admin, own, default)
    owned: set[str] = set()
    if state.track_owners is not None and user_id:
        owned = state.track_owners.owned_keys(user_id)
    live = library_live_sizes() if sizes is None else sizes
    return quota_status(used_bytes(owned, live), limit, source, own)


def storage_quota_refusal(user_ids: Collection[int]) -> Optional[str]:
    """Why a download for *user_ids* is refused - every one of them is
    out of space - or ``None`` when it may go ahead (no quotas set, no
    account behind it, or someone still has room)."""

    users = {int(uid) for uid in user_ids if uid}
    quotas = state.storage_quotas
    if not users or quotas is None:
        return None
    try:
        if not quotas.any_set():
            return None
        sizes: Optional[dict[str, int]] = None
        message = None
        for uid in sorted(users):
            if _account_is_admin(uid):
                return None
            if quotas.get(uid) is None and quotas.default() is None:
                return None
            if sizes is None:
                sizes = library_live_sizes()
            status = storage_status(uid, is_admin=False, sizes=sizes)
            if not status['exceeded']:
                return None
            message = message or exceeded_message(status)
        return message
    except Exception:
        # A quota hiccup never blocks downloads.
        logger.opt(exception=True).warning('Could not check storage quota')
        return None


async def ensure_storage_quota(request: Optional[Request]) -> None:
    """507 with the space used and left when the account behind
    *request* has no space left for another download."""

    quotas = state.storage_quotas
    if request is None or quotas is None:
        return
    # Nothing to enforce: no request-side work at all.
    if not await asyncio.to_thread(quotas.any_set):
        return
    if request_is_admin(request):
        return
    message = await asyncio.to_thread(
        storage_quota_refusal, [request_user_id(request)]
    )
    if message:
        raise HTTPException(status_code=QUOTA_STATUS_CODE, detail=message)


def hidden_rules() -> HiddenRules:
    """What admins hid from users (nothing, until they hide something)."""

    if state.library_visibility is None:
        return HiddenRules()
    try:
        return state.library_visibility.rules()
    except Exception:
        logger.opt(exception=True).warning('Could not read hidden items')
        return HiddenRules()


def admin_hidden_rules(request: Optional[Request]) -> Optional[HiddenRules]:
    """The rules to mark rows with for an admin's view, else ``None``
    (users get the rows themselves cut instead)."""

    if not request_is_admin(request):
        return None
    rules = hidden_rules()
    return rules if rules else None


def allowed_entry_keys(request: Optional[Request]) -> Optional[set[str]]:
    """Content keys *request* may browse (``None``: everything).

    The library is shared: an admin sees all of it, and so does everyone
    else - except what an admin hid from users, which is cut here (one
    pass over the listing, and only while something is hidden).
    """

    if request_is_admin(request):
        return None
    if not request_user_id(request):
        return set()
    rules = hidden_rules()
    own = own_entry_test(request)
    if not rules and own is None:
        return None
    return {
        entry_content_key(entry)
        for entry in listing_for_request(library_context())
        if not (rules and rules.hides(entry)) and (own is None or own(entry))
    }


def per_user_library() -> bool:
    """Whether each user has a library of their own (Settings)."""

    return state.settings.get('per_user_library') is True


def own_entry_test(
    request: Optional[Request],
) -> Optional[Callable[[dict[str, Any]], bool]]:
    """With per-user libraries on, which library rows are a non-admin's
    own: the files they downloaded (``track_owners``, monitor sweeps of
    their watches included) and those of the playlists they may open -
    theirs, shared with them or followed, so a playlist someone shares
    still has its songs. ``None`` when everything counts (shared library,
    or an admin).

    It narrows listings like the hide rules do, nothing more: streaming
    a file by its path is not gated.
    """

    if not per_user_library() or request_is_admin(request):
        return None
    user_id = request_user_id(request)
    owned: set[str] = set()
    if user_id and state.track_owners is not None:
        try:
            owned = set(state.track_owners.owned_keys(user_id))
        except Exception:
            logger.opt(exception=True).debug('Could not read track owners')
    files = {
        str(file or '').replace('\\', '/')
        for playlist in playlists_for_request(request)
        for file in playlist.get('files') or []
    }
    return lambda entry: (
        entry_content_key(entry) in owned
        or str(entry.get('file') or '') in files
    )


def _playlist_owner_maps() -> tuple[dict[str, int], dict[str, int]]:
    """``({casefolded catalog name: user_id}, {manual name: user_id})``."""

    catalog_names: dict[str, int] = {}
    manual: dict[str, int] = {}
    try:
        catalog = state.playlist_catalog
        if catalog is not None:
            catalog_names = {
                str(name or '').strip().casefold(): int(uid or 0)
                for name, uid in catalog.playlist_owner_map().items()
            }
        owned = state.manual_playlist_owners
        if owned is not None:
            manual = dict(owned.owner_map())
    except Exception:
        logger.opt(exception=True).debug('Could not read playlist owners')
    return catalog_names, manual


def sharing_enabled() -> bool:
    """Whether the admin lets users share playlists (Settings)."""

    return bool(state.settings.get('allow_playlist_sharing', True))


def _share_view(user_id: int) -> ShareView:
    """What *user_id* is shown of other people's playlists (nothing while
    sharing is off)."""

    shares = state.playlist_shares
    if shares is None or not user_id or not sharing_enabled():
        return ShareView()
    try:
        return shares.view_for(user_id)
    except Exception:
        logger.opt(exception=True).debug('Could not read playlist shares')
        return ShareView()


def _usernames() -> dict[int, str]:
    """``{user id: username}`` for labelling whose playlist it is."""

    if state.auth is None:
        return {}
    try:
        return {
            int(user['id']): str(user['username'])
            for user in state.auth.users.list()
        }
    except Exception:
        logger.opt(exception=True).debug('Could not list usernames')
        return {}


def _playlist_visible(
    name: str, *, liked: bool, manual: bool, user_id: int
) -> bool:
    """Whether *user_id* may open a playlist (admins bypass this): their
    own, one shared with them, or a public one."""

    if liked or not user_id:
        return False
    catalog_names, manual_owners = _playlist_owner_maps()
    key = share_key(name)
    owner = (manual_owners if manual else catalog_names).get(key, 0)
    if owner == user_id:
        return True
    if not owner:
        return False
    view = _share_view(user_id)
    return key in view.public or key in view.to_me


@dataclass
class _PlaylistLens:
    """Who is looking, and what every playlist's owner and sharing are -
    read once per listing."""

    admin: bool
    user_id: int
    owners: tuple[dict[str, int], dict[str, int]]
    visibility: dict[str, str]
    shared_users: dict[str, list[int]]
    editors: dict[str, list[int]]
    view: ShareView
    show_public: bool
    names: dict[int, str]

    def row(self, playlist: dict[str, Any]) -> Optional[dict[str, Any]]:
        """*playlist* as the viewer sees it, or ``None`` when hidden."""

        key = share_key(str(playlist.get('name') or ''))
        owner_id = self.owners[1 if playlist.get('manual') else 0].get(key, 0)
        mine = self.admin or bool(self.user_id and owner_id == self.user_id)
        followed = key in self.view.followed
        invited = key in self.view.to_me
        if not mine and not (
            owner_id
            and (
                invited
                or (key in self.view.public and (followed or self.show_public))
            )
        ):
            return None
        editors = self.editors.get(key, [])
        row = {
            **playlist,
            'owner_id': owner_id,
            'owner': self.names.get(owner_id, ''),
            'visibility': self.visibility.get(key, PRIVATE),
            'mine': mine,
            'followed': followed,
            'shared_with_me': invited,
            'new': invited and not self.view.to_me[key],
            # Songs of a Library playlist: the owner's (or an admin's) to
            # change, and its editors' while it is shared with them.
            'can_edit_tracks': bool(
                playlist.get('manual')
                and (mine or (invited and self.user_id in editors))
            ),
        }
        if mine:
            row['shared_with'] = [
                self.names[uid]
                for uid in self.shared_users.get(key, [])
                if uid in self.names
            ]
            row['editors'] = [
                self.names[uid] for uid in editors if uid in self.names
            ]
        return row


def _playlist_lens(request: Optional[Request]) -> _PlaylistLens:
    admin = request_is_admin(request)
    user_id = request_user_id(request)
    visibility: dict[str, str] = {}
    shared_users: dict[str, list[int]] = {}
    editors: dict[str, list[int]] = {}
    shares = state.playlist_shares
    if shares is not None and sharing_enabled():
        try:
            visibility = shares.visibility_map()
            shared_users = shares.shared_users()
            editors = shares.editors()
        except Exception:
            logger.opt(exception=True).debug('Could not read playlist shares')
    return _PlaylistLens(
        admin=admin,
        user_id=user_id,
        owners=_playlist_owner_maps(),
        visibility=visibility,
        shared_users=shared_users,
        editors=editors,
        view=ShareView() if admin else _share_view(user_id),
        show_public=admin
        or bool(user_preferences(request).get('show_public_playlists', True)),
        names=_usernames(),
    )


def _filter_playlists_for(
    playlists: list[dict[str, Any]], request: Optional[Request]
) -> list[dict[str, Any]]:
    """Playlists *request* may open, each labelled with its owner.

    Admins see everything. Anyone else sees playlists they own
    (downloaded or Library-created), those shared with them by name,
    the public ones they follow and - unless they switched
    *Show public playlists* off - the rest of the public ones. The
    shared liked-songs file is swapped for their own hearts (which live
    in the database only).

    Rows are copies carrying ``owner_id``, ``owner``, ``visibility``,
    ``mine`` (theirs to change: their own, or anything for an admin),
    ``followed``, ``shared_with_me``, ``new`` (shared with them, not
    opened yet) and ``can_edit_tracks`` (they may add and remove songs:
    a Library playlist that is theirs, or shared with them as an
    editor); the owner's also list ``shared_with`` and ``editors``
    (usernames) and, on an imported playlist they hid songs from,
    ``hidden_count``.
    """

    lens = _playlist_lens(request)
    kept: list[dict[str, Any]] = []
    for playlist in playlists:
        if playlist.get('liked'):
            if lens.admin:
                kept.append(playlist)
            continue
        row = lens.row(playlist)
        if row is not None:
            kept.append(row)
    if lens.user_id and not lens.admin and state.likes is not None:
        try:
            liked_files = state.likes.paths(lens.user_id)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not read likes for playlist listing'
            )
            liked_files = []
        if liked_files:
            kept.append({
                'name': LIKED_PLAYLIST_NAME,
                'files': liked_files,
                'count': len(liked_files),
                'added': 0,
                'cover': '',
                'liked': True,
                'manual': False,
                'mine': True,
                'visibility': PRIVATE,
            })
    labels = (
        state.playlist_shares.display_names()
        if state.playlist_shares is not None
        else {}
    )
    favorites = (
        state.playlist_shares.favorites(lens.user_id)
        if state.playlist_shares is not None and lens.user_id
        else frozenset()
    )
    kept = [
        {
            **row,
            'display_name': labels.get(
                playlist_display_identity(row), row['name']
            ),
            'favorite': playlist_favorite_identity(row) in favorites,
        }
        for row in kept
    ]
    hidden_counts = _hidden_song_counts()
    for row in kept:
        # The owner's imported playlists say how many songs they hide.
        count = hidden_counts.get(hidden_key(row['name']), 0)
        if count and row.get('mine') and not row.get('manual'):
            row['hidden_count'] = count
    kept.sort(
        key=lambda item: (
            not item.get('favorite'),
            not item.get('liked'),
            str(item.get('display_name') or item.get('name') or '').casefold(),
        )
    )
    return kept


def _hidden_song_counts() -> dict[str, int]:
    """``{playlist key: hidden songs}`` (empty when nothing is hidden)."""

    if state.playlist_hidden is None:
        return {}
    try:
        return state.playlist_hidden.counts()
    except Exception:
        logger.opt(exception=True).debug('Could not count hidden songs')
        return {}


def playlist_display_identity(entry: dict[str, Any]) -> str:
    """Keep a source-backed playlist's label through source-name updates."""
    name = str(entry['name'])
    catalog = state.playlist_catalog
    source = (
        catalog.spotify_id_for_playlist(name) if catalog is not None else None
    )
    return f'source:{source}' if source else f'name:{share_key(name)}'


def playlist_favorite_identity(entry: dict[str, Any]) -> str:
    name = str(entry['name'])
    catalog = state.playlist_catalog
    source = catalog.spotify_id_for_playlist(name) if catalog else None
    if source:
        return '@source:' + hashlib.sha256(source.encode()).hexdigest()
    return share_key(name)


def _filter_entries_for(
    entries: list[dict[str, Any]], request: Optional[Request]
) -> list[dict[str, Any]]:
    """Library rows *request* may browse.

    An admin gets every row; those hidden from users carry ``hidden_by``
    (``track``, ``album`` or ``artist``). Anyone else gets every row an
    admin hasn't hidden, with foreign playlists cut: a track can sit in
    playlists nobody else may open (someone else's download shares the
    file), and those names are scrubbed from its row so it never reveals
    them. Rows are copied, never mutated - the snapshot they come from
    is shared.
    """

    if request_is_admin(request):
        rules = admin_hidden_rules(request)
        if rules is None:
            return entries
        marked = []
        for entry in entries:
            reason = rules.reason(entry)
            marked.append({**entry, 'hidden_by': reason} if reason else entry)
        return marked

    user_id = request_user_id(request)
    if not user_id:
        return []
    rules = hidden_rules()
    catalog_names, manual_owners = _playlist_owner_maps()
    owned = {name for name, uid in catalog_names.items() if uid == user_id} | {
        key for key, uid in manual_owners.items() if uid == user_id
    }

    def _scrubbed(row: dict[str, Any], names: Any) -> dict[str, Any]:
        kept = [
            str(raw)
            for raw in names
            if is_liked_playlist(raw)
            or str(raw or '').strip().casefold() in owned
        ]
        return {**row, 'playlists': kept}

    filtered = []
    for entry in entries:
        if rules and rules.hides(entry):
            continue
        names = entry.get('playlists')
        filtered.append(_scrubbed(entry, names) if names else entry)
    return filtered


def visible_entries(
    entries: list[dict[str, Any]], request: Optional[Request]
) -> list[dict[str, Any]]:
    """*entries* as *request* may see them (hidden songs cut for a user,
    marked for an admin) - for a listing built from a subset, such as one
    playlist's tracks."""

    return _filter_entries_for(entries, request)


def entries_for_request(request: Optional[Request]) -> list[dict[str, Any]]:
    """``GET /tracks`` rows *request* may browse."""

    entries = listing_for_request(library_context())
    own = own_entry_test(request)
    if own is not None:
        entries = [entry for entry in entries if own(entry)]
    return _filter_entries_for(entries, request)


def filter_paths_for_request(
    paths: list[str], request: Optional[Request]
) -> list[str]:
    """Library paths *request* may browse (``GET /list``), order kept."""

    allowed = allowed_entry_keys(request)
    if allowed is None:
        return list(paths)
    by_file = {}
    for entry in listing_for_request(library_context()):
        by_file[str(entry.get('file') or '').replace('\\', '/')] = (
            entry_content_key(entry)
        )
    return [
        path
        for path in paths
        if by_file.get(str(path or '').replace('\\', '/')) in allowed
    ]


def playlists_for_request(request: Optional[Request]) -> list[dict[str, Any]]:
    """Playlist listing entries *request* may open.

    Served from memory while recently checked (see
    ``library_paths_cache.PLAYLIST_RECHECK_SECONDS``): walking the
    downloads folder for M3U files on every page took ~300 ms on a NAS.
    """

    ctx = library_context()
    found = list_library_playlists(
        ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs, stale_ok=True
    )
    if state.settings.get('generate_m3u', True) is False:
        found = _with_catalog_playlists(found, ctx)
    return _filter_playlists_for(found, request)


def _with_catalog_playlists(
    found: list[dict[str, Any]], ctx: LibraryContext
) -> list[dict[str, Any]]:
    """The listing with downloaded playlists read from the playlist
    catalog, for *Write M3U playlists* off (issue #412).

    The Library lists playlists from their M3U files. With none written,
    a playlist downloaded since never showed up and one written before
    kept its old songs, though Search and Navidrome had them all. The
    catalog records every downloaded playlist's songs either way, so
    here it is the source: it replaces an old M3U's songs (keeping its
    cover and date) and adds the playlists that have no M3U. Library
    playlists and liked songs keep their M3U (always written).
    """

    catalog = state.playlist_catalog
    if catalog is None:
        return found
    try:
        rows = catalog.all_track_rows()
    except Exception:
        logger.opt(exception=True).debug('Could not read the playlist catalog')
        return found
    saved: dict[str, list[tuple[int, str]]] = {}
    for row in rows:
        saved.setdefault(row['playlist_name'], []).append((
            row['track_order'],
            row['filename'],
        ))
    pairs = peek_cached_path_pairs(ctx)
    known = None if pairs is None else {stored for stored, _ in pairs}
    by_name = {
        str(p.get('name') or '').casefold(): index
        for index, p in enumerate(found)
    }
    out = list(found)
    for name, tracks in saved.items():
        files = [
            file
            for _order, file in sorted(tracks)
            if known is None or file in known
        ]
        if not files:
            continue
        index = by_name.get(name.casefold())
        if index is None:
            index = by_name.get(m3u.sanitize_playlist_name(name).casefold())
        if index is not None:
            listed = out[index]
            if listed.get('manual') or listed.get('liked'):
                continue
            out[index] = {**listed, 'files': files, 'count': len(files)}
            continue
        out.append({
            'name': name,
            'files': files,
            'count': len(files),
            # No file to date it by (see playlist_entry_for_request).
            'added': 0,
            'cover': '',
            'liked': False,
            'manual': False,
            'explicit_cover': False,
        })
    out.sort(key=lambda p: (not p.get('liked'), str(p['name']).casefold()))
    return out


def playlist_entry_for_request(
    name: str, request: Optional[Request]
) -> Optional[dict[str, Any]]:
    """The listing entry for *name* when *request* may open it.

    Falls back to the playlist catalog when the M3U is gone (a delete
    still has tracks to take): admins see every catalog entry, anyone
    else only entries they own.
    """

    wanted = str(name or '').strip()
    if not wanted:
        return None
    for playlist in playlists_for_request(request):
        if str(playlist.get('name') or '') == wanted:
            return playlist
    catalog = state.playlist_catalog
    if catalog is None:
        return None
    try:
        rows = catalog.list_tracks(wanted)
    except Exception:
        return None
    if not rows:
        return None
    if not request_is_admin(request):
        user_id = request_user_id(request)
        try:
            owner = catalog.playlist_owner_map().get(wanted)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not read owner for playlist {!r}', wanted
            )
            owner = None
        if not user_id or int(owner or 0) != user_id:
            return None
    return {
        'name': wanted,
        'files': [str(row.get('filename') or '') for row in rows],
        'count': len(rows),
        'added': 0,
        'cover': '',
        'liked': False,
        'manual': False,
    }


def require_playlist_visible(
    name: str, request: Optional[Request], *, manage: bool = False
) -> dict[str, Any]:
    """The playlist's entry; 404 unless *request* may open it (as if
    unknown). With *manage*, 403 unless it is also theirs to change - a
    playlist shared with them is view-only."""

    entry = playlist_entry_for_request(name, request)
    if entry is None:
        raise HTTPException(status_code=404, detail='Playlist not found')
    if manage and not entry.get('mine', True):
        raise HTTPException(
            status_code=403,
            detail='Only the owner can change this playlist',
        )
    return entry


def request_ip(request: Request) -> str:
    return client_ip(request.scope, _TRUSTED_PROXIES)


def client_label(request: Request, principal: Optional[Principal]) -> str:
    """What a request came from, for the activity log: a paired app's
    name, or ``Web (Firefox on Linux)``."""

    if principal is not None and principal.device_id and state.auth:
        device = state.auth.get_device(principal.device_id) or {}
        return str(device.get('name') or 'App')
    browser = describe_user_agent(request.headers.get('user-agent', ''))
    return f'Web ({browser})' if browser else 'Web'


def user_preferences(request: Request) -> dict[str, Any]:
    """The signed-in user's own preferences (Settings > General)."""

    if state.auth is None:
        return {}
    principal = principal_of(request)
    if principal is None or not principal.user_id:
        return {}
    return state.auth.users.preferences(principal.user_id)


async def log_activity(
    request: Request,
    kind: str,
    summary: str = '',
    detail: Optional[dict[str, Any]] = None,
) -> None:
    """Add what *request*'s user did to the activity log. Never fails the
    request it's called from."""

    log = state.activity
    if log is None:
        return
    principal = principal_of(request)
    try:
        label = await asyncio.to_thread(client_label, request, principal)
        await asyncio.to_thread(
            log.record,
            kind,
            user_id=principal.user_id if principal else 0,
            username=principal.username if principal else '',
            summary=summary,
            detail=detail,
            client=label,
            ip=request_ip(request),
        )
    except Exception:
        logger.exception('Activity log: could not record {}', kind)


def song_label(song: dict[str, Any]) -> str:
    """``Artist - Title`` for a song as the download endpoints get it."""

    artists = song.get('artists') or []
    artist = (
        ', '.join(str(a) for a in artists)
        if isinstance(artists, list)
        else str(artists)
    )
    title = str(song.get('name') or song.get('title') or '')
    return ' - '.join(part for part in (artist, title) if part)


_SHUTDOWN_TASK_TIMEOUT_SECONDS = 1.0


def _skip_threadpool_join() -> None:
    """Stop CPython from joining every ThreadPoolExecutor on exit.

    Python 3.9+ registers ``concurrent.futures.thread._python_exit`` with
    ``threading._register_atexit``, not ``atexit``. That hook ``join()``s
    every worker still in ``_threads_queues`` — download, metadata, and
    ``asyncio.to_thread`` pools. Setting ``daemon=True`` does not skip it.
    A second Ctrl+C during shutdown was interrupting that join.
    """
    try:
        threading._threading_atexits.clear()
    except Exception:
        pass
    try:
        for thread in list(getattr(cf_thread, '_threads_queues', {})):
            try:
                thread.daemon = True
            except Exception:
                pass
    except Exception:
        pass
    for thread in threading.enumerate():
        if thread is threading.main_thread():
            continue
        try:
            thread.daemon = True
        except Exception:
            pass


def release_thread_pools() -> None:
    """Stop accepting pool work and do not join in-flight workers."""
    DOWNLOAD_EXECUTOR.shutdown(wait=False, cancel_futures=True)
    _skip_threadpool_join()


async def shutdown_resources() -> None:
    """Close WebSockets, cancel background work, release the download pool.

    Idempotent: lifespan and ``main``'s ``finally`` may both call this.
    """
    global _shutdown_done
    if _shutdown_done:
        return
    _shutdown_done = True

    logger.info('Downtify shutdown: closing WebSockets and background tasks')
    if state.loudness_analyzer is not None:
        await asyncio.to_thread(state.loudness_analyzer.close)
    await state.connections.close_all()

    tasks = list(state.background_tasks)
    for task in tasks:
        task.cancel()
    if tasks:
        try:
            await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=_SHUTDOWN_TASK_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            still = sum(1 for task in tasks if not task.done())
            logger.warning(
                'Shutdown: {} background task(s) still running, continuing',
                still,
            )

    if state.upgrade_runner is not None:
        try:
            state.upgrade_runner.pause()
        except Exception:
            logger.exception('Library upgrade: could not pause on shutdown')

    await asyncio.to_thread(catalog_worker.stop_catalog_worker)

    if state.traffic is not None:
        try:
            await asyncio.to_thread(state.traffic.flush)
        except Exception:
            logger.exception('Traffic counters: could not save on shutdown')

    try:
        loop = asyncio.get_running_loop()
        await asyncio.wait_for(
            loop.shutdown_default_executor(),
            timeout=_SHUTDOWN_TASK_TIMEOUT_SECONDS,
        )
    except Exception:
        pass

    release_thread_pools()
    logger.info('Downtify shutdown: complete')


def library_context() -> LibraryContext:
    """Where library files live (downloads + slskd folder) and the
    stores that describe them."""

    download_dir = (
        Path(state.downloader.download_dir)
        if state.downloader is not None
        else Path('/downloads')
    )
    # Songs in the music trash (or waiting to go there) are no longer
    # part of the library, for anyone.
    hidden_files, hidden_resolved = (
        state.library_trash.hidden()
        if state.library_trash is not None
        else (frozenset(), frozenset())
    )
    return library_context_from_state(
        download_dir,
        state.settings,
        state.track_index,
        metadata_cache=state.metadata_cache,
        playlist_catalog=state.playlist_catalog,
        hidden_files=hidden_files,
        hidden_resolved=hidden_resolved,
    )


def library_stores() -> LibraryStores:
    """The library stores Playlist Monitor sweeps keep up to date."""

    return LibraryStores(
        track_index=state.track_index,
        playlist_catalog=state.playlist_catalog,
        navidrome_index=state.navidrome_index,
        metadata_cache=state.metadata_cache,
        cover_cache=state.cover_cache,
        playlist_spotify_cache=state.playlist_spotify_cache,
        track_owners=state.track_owners,
        playlist_hidden=state.playlist_hidden,
        listing=lambda: listing_for_request(library_context()),
        playlist_shares=state.playlist_shares,
        external_playlist_imports=state.external_playlist_imports,
        manual_playlist_owners=state.manual_playlist_owners,
        named_by_user=_named_by_user,
    )


def _named_by_user(name: str) -> bool:
    """Whether someone gave playlist *name* a name of their own (the
    Library's Rename): a rename on its source then leaves it alone."""

    if state.playlist_shares is None:
        return False
    identity = playlist_display_identity({'name': name})
    return bool(state.playlist_shares.display_names().get(identity))


def stored_content_key(stored_path: str) -> str:
    """The ownership key of a library path (``''`` when not on disk)."""

    try:
        full = resolve_library_file(stored_path, library_context())
    except Exception:
        return ''
    if full is None:
        return ''
    try:
        return content_key_for(full) or ''
    except Exception:
        return ''


#: What a delete answers for a file that isn't the caller's to delete.
NOT_YOURS_ERROR = 'Only an admin or whoever downloaded it can delete this song'


def ownership_action(
    stored_path: str, request: Optional[Request]
) -> tuple[str, str]:
    """How a delete treats one file: ``(action, content_key)``.

    ``delete`` takes it off disk (an admin, or the last owner -
    today's behavior when nobody else has it). ``release`` drops
    one's own ownership row while the file stays for the rest.
    ``missing`` isn't on disk; ``foreign`` isn't theirs.
    """

    key = stored_content_key(stored_path)
    if not key:
        return 'missing', ''
    if state.track_owners is None:
        return 'delete', key
    if request_is_admin(request):
        return 'delete', key
    user_id = request_user_id(request)
    try:
        owners = state.track_owners.owners(key)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not read owners for {}', stored_path
        )
        owners = []
    if user_id and user_id in owners:
        return ('delete' if len(owners) == 1 else 'release'), key
    return 'foreign', key


def release_file_ownership(
    stored_path: str, content_key: str, user_id: int
) -> dict[str, Any]:
    """Drop one owner's row after their delete; the file stays put."""

    if state.track_owners is not None and content_key and user_id:
        try:
            state.track_owners.remove(content_key, user_id)
        except Exception:
            logger.opt(exception=True).warning(
                'Could not release {} for user {}', stored_path, user_id
            )
    if state.library_sync is not None:
        try:
            name = str(stored_path or '').strip().replace('\\', '/')
            state.library_sync.touch(name)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not poke the sync feed for {}', stored_path
            )
    announce_library_changed()
    return {'released': True}


def _record_download_traffic(filename: str, user_id: int) -> None:
    """Count a finished download's bytes as the downloader's upstream."""

    if not user_id or state.traffic is None or state.downloader is None:
        return
    try:
        full = locate_library_file(
            filename,
            Path(state.downloader.download_dir),
            slskd_dir_from_downloader(state.downloader),
        )
        if full is None:
            return
        state.traffic.add(user_id, DIRECTION_IN, full.stat().st_size)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record download traffic for {}', filename
        )


def record_stream_fetch_traffic(video_path: Path, user_id: int) -> None:
    """Count a stream-cache fetch's bytes as upstream (it served no one
    yet - the serve itself is counted on the way out)."""

    if not user_id or state.traffic is None:
        return
    try:
        state.traffic.add(user_id, DIRECTION_IN, video_path.stat().st_size)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record stream traffic for {}', video_path
        )


def rekey_file_owners(
    old_key: str, new_key: str, stored_path: str = ''
) -> None:
    """Point ownership rows (and a hidden song's rule) at a rewritten
    file (best effort)."""

    if state.track_owners is not None:
        try:
            state.track_owners.rekey(old_key, new_key, stored_path)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not rekey owners for {}', stored_path
            )
    # A hidden song stays hidden after its file is rewritten.
    if state.library_visibility is not None:
        try:
            state.library_visibility.rekey_track(old_key, new_key, stored_path)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not rekey hidden item for {}', stored_path
            )
    # So does a song hidden from a playlist.
    if state.playlist_hidden is not None:
        try:
            state.playlist_hidden.rekey(old_key, new_key, stored_path)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not rekey hidden playlist song {}', stored_path
            )
    # And what fetched it.
    if state.file_providers is not None:
        try:
            state.file_providers.rekey(old_key, new_key, stored_path)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not rekey the provider of {}', stored_path
            )


def drop_file_owners(content_key: str) -> None:
    """Forget every owner and any hidden-song rule (the file was just
    deleted from disk)."""

    if not content_key:
        return
    if state.track_owners is not None:
        try:
            state.track_owners.drop_file(content_key)
        except Exception:
            logger.opt(exception=True).warning(
                'Could not drop owners for a deleted file'
            )
    if state.library_visibility is not None:
        try:
            state.library_visibility.drop_track(content_key)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not drop a hidden item for a deleted file'
            )
    if state.file_providers is not None:
        try:
            state.file_providers.drop(content_key)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not drop the provider of a deleted file'
            )


#: Who pre-feature files belong to on the first start with ownership.
MIGRATION_USERNAME = 'brillik'


def resolve_migration_user_id() -> int:
    """Who files without owners belong to: ``brillik`` when that account
    exists, else the oldest admin, else ``0`` (nobody - try again next
    start)."""

    users = state.auth.users if state.auth is not None else None
    if users is None:
        return 0
    try:
        found = users.by_username(MIGRATION_USERNAME)
        if found is not None:
            return int(found['id'])
        first = users.first_admin()
        return int(first['id']) if first is not None else 0
    except Exception:
        logger.opt(exception=True).debug(
            'Could not resolve the migration user'
        )
        return 0


def migrate_first_run_ownership() -> dict[str, int]:
    """Attribute every ownerless thing, once.

    Runs on start while the ownership table is still empty (a fresh
    install has no files yet, so this is a no-op there): every library
    file becomes the migration user's, and pre-feature likes,
    playlists, batches, podcast shows and progress, monitor watches and
    discover history take the same owner. Later arrivals record their
    real downloader instead. Returns what was attributed.
    """

    done = {
        'files': 0,
        'likes': 0,
        'playlists': 0,
        'batches': 0,
        'podcasts': 0,
        'watches': 0,
        'listens': 0,
    }
    owners = state.track_owners
    if owners is None or not owners.is_empty():
        return done
    user_id = resolve_migration_user_id()
    if not user_id:
        logger.warning(
            'Ownership backfill: no users yet, will retry on next start'
        )
        return done
    try:
        paths = list_library_paths(library_context())
    except Exception:
        logger.opt(exception=True).warning(
            'Ownership backfill: could not list the library'
        )
        return done
    claimed = 0
    for stored in paths:
        try:
            key = stored_content_key(stored)
        except Exception:
            continue
        name = str(stored or '').strip().replace('\\', '/')
        if key and owners.add(key, user_id, name):
            claimed += 1
    done['files'] = claimed

    def _migrate(label: str, store: Any, method: str) -> None:
        if store is None:
            return
        try:
            done[label] = getattr(store, method)(user_id)
        except Exception:
            logger.opt(exception=True).warning(
                'Ownership backfill: could not migrate {}', label
            )

    _migrate('likes', state.likes, 'reassign_legacy')
    _migrate('playlists', state.playlist_catalog, 'reassign_legacy')
    _migrate('batches', state.playlist_batch_store, 'reassign_legacy')
    _migrate('podcasts', state.podcasts, 'reassign_legacy')
    _migrate('watches', state.monitor_db, 'reassign_legacy')
    _migrate('listens', state.discover, 'reassign_legacy')
    if any(done.values()):
        logger.info(
            'Ownership backfill: {} file(s), {} like(s), {} playlist(s), '
            '{} batch(es), {} podcast row(s), {} watch(es), {} listen row(s)'
            ' now belong to user {}',
            done['files'],
            done['likes'],
            done['playlists'],
            done['batches'],
            done['podcasts'],
            done['watches'],
            done['listens'],
            user_id,
        )
        if state.library_sync is not None:
            try:
                state.library_sync.touch_all()
            except Exception:
                logger.opt(exception=True).debug(
                    'Ownership backfill: could not poke the sync feed'
                )
    return done


def forget_library_file(stored_path: str) -> list[str]:
    """Drop a deleted file from the library stores.

    Removes it from the track index, playlist catalog, Navidrome song-id
    index and the metadata/cover caches, all keyed by its library path
    (the file itself is already gone). Returns the playlists it belonged
    to.
    """

    name = str(stored_path or '').strip().replace('\\', '/')
    if not name:
        return []
    affected: list[str] = []
    if state.playlist_catalog is not None:
        affected = state.playlist_catalog.remove_tracks_for_filename(name)
    if state.track_index is not None:
        state.track_index.remove_by_filename(name)
    if state.navidrome_index is not None:
        state.navidrome_index.forget_filename(name)
    if state.metadata_cache is not None:
        state.metadata_cache.forget(name)
    if state.cover_cache is not None:
        state.cover_cache.forget_by_stored_path(name)
    if state.likes is not None:
        state.likes.unlike(name)
    return affected


async def after_library_delete(
    results: dict[str, dict[str, Any]],
    response: dict[str, Any],
    user_id: int = 0,
) -> dict[str, Any]:
    """Update the library stores after ``DELETE /delete`` or
    ``/delete/batch`` and report affected playlists on ``response``.

    Wiped files leave every store (and everybody's likes); released
    ones only drop *user_id*'s like — the file and everyone else's
    hearts stay.
    """

    deleted = [f for f, r in results.items() if r.get('deleted')]
    released = [f for f, r in results.items() if r.get('released')]
    affected: set[str] = set()
    if deleted or (released and user_id):

        def _forget() -> None:
            liked_before = state.likes.count() if state.likes else 0
            for name in deleted:
                affected.update(forget_library_file(name))
            if state.likes is not None and user_id:
                for name in released:
                    state.likes.unlike(name, user_id)
            if deleted:
                # The rows are gone from disk: the RAM snapshot must
                # stop claiming them, or the search "already
                # downloaded" badge keeps a deleted track downloaded.
                drop_library_listing_files(library_context(), deleted)
                invalidate_library_paths_cache()
            if state.likes is not None and state.likes.count() != liked_before:
                # A deleted song can't stay liked, or on the playlist.
                _sync_liked_playlist()
                _announce_likes()

        await asyncio.to_thread(_forget)
    response['playlists_affected'] = sorted(affected)
    # The deleted tracks' playlists get their M3U/Navidrome playlist
    # rewritten in the background (can take minutes).
    response['playlists_refresh_scheduled'] = bool(affected)
    if affected:
        await _schedule_playlist_refresh_after_delete(affected)
    return response


def _fetch_playlist_tracks(
    spotify_playlist_id: str,
    *,
    refresh: bool = False,
) -> tuple[str, list[dict[str, Any]]]:
    return fetch_playlist_tracks(
        spotify_playlist_id,
        cache=state.playlist_spotify_cache,
        refresh=refresh,
    )


def _playlist_context_from_hints(
    hints: Optional[dict[str, Any]],
) -> dict[str, Any]:
    """Resolve optional playlist batch/retry context from client hints."""

    if not isinstance(hints, dict):
        return {}
    name = str(
        hints.get('downtify_playlist_name') or hints.get('playlist_name') or ''
    ).strip()
    playlist_url = str(
        hints.get('downtify_playlist_url') or hints.get('playlist_url') or ''
    ).strip()
    spotify_playlist_id = (
        str(
            hints.get('downtify_spotify_playlist_id')
            or hints.get('spotify_playlist_id')
            or ''
        ).strip()
        or None
    )
    order_raw = hints.get('downtify_track_order', hints.get('track_order', 0))
    try:
        track_order = int(order_raw)
    except (TypeError, ValueError):
        track_order = 0
    track_order = max(track_order, 0)

    if not name and playlist_url:
        parsed = spotify.parse_spotify_url(playlist_url)
        if parsed is not None and parsed[0] == 'playlist':
            spotify_playlist_id = spotify_playlist_id or parsed[1]
            try:
                name, _ = _fetch_playlist_tracks(parsed[1])
            except Exception:
                logger.opt(exception=True).warning(
                    'download: failed to resolve playlist name from url'
                )
                name = ''

    subdir: Optional[str] = None
    if name and state.downloader is not None and not _organize_enabled():
        subdir = m3u.sanitize_playlist_name(name)

    return {
        'playlist_name': name or None,
        'spotify_playlist_id': spotify_playlist_id,
        'track_order': track_order,
        'subdir': subdir,
    }


def _playlists_for_successful_download(
    song: dict[str, Any],
    *,
    primary_playlist: Optional[str] = None,
) -> set[str]:
    """Playlist names that should be refreshed after this track succeeds."""

    names: set[str] = set()
    primary = str(primary_playlist or '').strip()
    if primary:
        names.add(primary)
    tid = normalize_spotify_track_id(song)
    if not tid:
        return names
    if state.playlist_catalog is not None:
        names.update(state.playlist_catalog.playlists_for_track(tid))
    if state.monitor_db is not None:
        names.update(state.monitor_db.playlists_for_track(tid))
    return names


def _upsert_track_in_playlists(
    song: dict[str, Any],
    filename: str,
    playlist_names: set[str],
    *,
    primary_playlist: Optional[str] = None,
    primary_order: int = 0,
    spotify_playlist_id: Optional[str] = None,
    user_id: int = 0,
) -> None:
    """Register the file in the catalog for every affected playlist.

    Only the playlist the user actually downloaded (*primary_playlist*)
    is claimed for them; the other catalog playlists that happen to
    hold the track keep their owners.
    """

    if state.downloader is None or state.playlist_catalog is None:
        return
    if not playlist_names:
        return
    dl_dir = Path(state.downloader.download_dir)
    slskd = slskd_dir_from_downloader(state.downloader)
    full = locate_library_file(filename, dl_dir, slskd)
    if full is None:
        return
    catalog = state.playlist_catalog
    primary = str(primary_playlist or '').strip()
    for pl_name in sorted(playlist_names):
        sid = (
            spotify_playlist_id
            if pl_name == primary and spotify_playlist_id
            else catalog.spotify_id_for_playlist(pl_name)
        )
        catalog.ensure_playlist(
            pl_name,
            spotify_id=sid,
            user_id=user_id if pl_name == primary else None,
        )
        if hidden_from_playlist(pl_name, song, filename):
            continue
        order = primary_order if pl_name == primary else 0
        catalog.upsert_track(pl_name, song, filename, full, track_order=order)


def _register_download_playlists_on_disk(
    song: dict[str, Any],
    filename: str,
    *,
    playlist_name: Optional[str] = None,
    spotify_playlist_id: Optional[str] = None,
    track_order: int = 0,
    user_id: int = 0,
) -> set[str]:
    """Update indexes, catalog, monitor paths; return playlists to refresh."""

    if state.downloader is None or not filename:
        return set()
    tid = normalize_spotify_track_id(song)
    if state.monitor_db is not None and tid:
        state.monitor_db.update_filename_for_spotify(tid, filename)

    affected = _playlists_for_successful_download(
        song, primary_playlist=playlist_name
    )
    _upsert_track_in_playlists(
        song,
        filename,
        affected,
        primary_playlist=playlist_name,
        primary_order=track_order,
        spotify_playlist_id=spotify_playlist_id,
        user_id=user_id,
    )
    if state.track_index is not None:
        dl_dir = Path(state.downloader.download_dir)
        slskd = slskd_dir_from_downloader(state.downloader)
        full = locate_library_file(filename, dl_dir, slskd)
        if full is not None:
            state.track_index.register_song(song, filename, full_path=full)
    invalidate_library_paths_cache()
    return affected


async def _schedule_playlist_refresh_after_download(
    playlist_names: set[str],
) -> None:
    if not playlist_names or state.downloader is None:
        return
    if state.playlist_catalog is None:
        return

    async def _run() -> None:
        try:
            await asyncio.to_thread(
                refresh_playlists_after_moves,
                playlist_names,
                settings=state.settings,
                downloader=state.downloader,
                playlist_catalog=state.playlist_catalog,
                track_index=state.track_index,
                monitor_db=state.monitor_db,
                navidrome_index=state.navidrome_index,
                navidrome_scan=bool(
                    state.settings.get('navidrome', {}).get(
                        'scan_after_download', True
                    )
                ),
                playlist_spotify_cache=state.playlist_spotify_cache,
                cover_cache=state.cover_cache,
                metadata_cache=state.metadata_cache,
            )
        except Exception:
            logger.exception(
                'download: playlist refresh failed for {}',
                ', '.join(sorted(playlist_names)[:5]),
            )

    spawn_task(_run(), name='playlist-refresh-after-download')


# Defaults that changed for new installs. A settings file saved before,
# without the key, keeps the old default: turning organizing on by itself
# would scatter an existing library's new downloads into other folders.
_PREVIOUS_DEFAULTS: dict[str, Any] = {
    'organize_by_artist': False,
    'organize_by_album': False,
    'download_cover_art_playlists': False,
    'download_cover_art_artist': False,
}


def _load_settings(path: Path) -> dict[str, Any]:
    """Load saved settings from *path*, merging with DEFAULT_SETTINGS as base."""
    try:
        saved = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(saved, dict):
            merged = {**DEFAULT_SETTINGS, **_PREVIOUS_DEFAULTS}
            for k, v in saved.items():
                if k not in DEFAULT_SETTINGS:
                    continue
                if k in _NESTED_SETTINGS and isinstance(v, dict):
                    merged[k] = {**DEFAULT_SETTINGS[k], **v}
                else:
                    merged[k] = v
            merged['max_parallel_downloads'] = _clamp_parallel_downloads(
                merged['max_parallel_downloads']
            )
            merged['download_delay_seconds'] = _clamp_download_delay(
                merged['download_delay_seconds']
            )
            merged['max_track_duration_seconds'] = _clamp_track_duration(
                merged.get(
                    'max_track_duration_seconds',
                    DEFAULT_SETTINGS['max_track_duration_seconds'],
                )
            )
            merged['external_sync_delay_seconds'] = _clamp_download_delay(
                merged.get(
                    'external_sync_delay_seconds',
                    DEFAULT_SETTINGS['external_sync_delay_seconds'],
                )
            )
            merged['cover_resolution'] = _clamp_cover_resolution(
                merged['cover_resolution']
            )
            merged['library_only'] = merged.get('library_only') is True
            merged['ui_language'] = _clean_ui_language(merged['ui_language'])
            merged['external_library'] = effective_external_library(merged)
            normalize_lyrics_location(merged)
            return merged
    except Exception:
        pass
    return dict(DEFAULT_SETTINGS)


def _save_settings(path: Path, settings: dict[str, Any]) -> None:
    try:
        path.write_text(json.dumps(settings, indent=2), encoding='utf-8')
    except Exception as exc:
        logger.warning('Could not persist settings: {}', exc)


def _library_dirs() -> tuple[Path, Optional[Path]]:
    download_dir = (
        Path(state.downloader.download_dir)
        if state.downloader is not None
        else Path('/downloads')
    )
    slskd_dir = (
        slskd_dir_from_downloader(state.downloader)
        if state.downloader is not None
        else None
    )
    return download_dir, slskd_dir


def normalize_lyrics_location(settings: dict[str, Any]) -> None:
    """Keep ``lyrics_lrc_*`` keys valid against the current music trees."""

    download_dir, slskd_dir = _library_dirs()
    extra = extra_dirs_from_settings(settings, download_dir, slskd_dir)
    settings['lyrics_lrc_beside'] = lyrics.coerce_bool(
        settings.get('lyrics_lrc_beside'), True
    )
    settings['lyrics_lrc_dir'] = lyrics.sanitize_lyrics_lrc_dir(
        settings.get('lyrics_lrc_dir'),
        download_dir=download_dir,
        slskd_dir=slskd_dir,
        extra_dirs=extra,
    )


def bind_lrc_resolver() -> None:
    """Point sidecar writes at the live settings (folder vs beside)."""

    def _resolve(audio: Path) -> Path:
        ctx = library_context()
        deemix = _effective_deemix_settings(state.settings)
        if deemix['enabled']:
            try:
                audio.resolve().relative_to(
                    Path(deemix['source_dir']).resolve()
                )
                beside = audio.with_suffix('.lrc')
                if beside.is_file():
                    return beside
            except (OSError, ValueError):
                pass
        return lyrics.lrc_sidecar_path(
            audio,
            settings=state.settings,
            download_dir=ctx.download_dir,
            slskd_dir=ctx.slskd_dir,
            extra_dirs=ctx.extra_dirs,
        )

    def _root() -> Optional[Path]:
        return Path(
            str(
                state.settings.get('lyrics_lrc_dir')
                or lyrics.DEFAULT_LYRICS_LRC_DIR
            )
        )

    def _search(audio: Path) -> list[Path]:
        ctx = library_context()
        dedicated = lyrics.lrc_sidecar_path(
            audio,
            settings={**state.settings, 'lyrics_lrc_beside': False},
            download_dir=ctx.download_dir,
            slskd_dir=ctx.slskd_dir,
            extra_dirs=ctx.extra_dirs,
        )
        return [dedicated]

    lyrics.set_lrc_resolver(_resolve, tree_root=_root, search=_search)


@router.get('/api/version')
def get_version() -> str:
    return state.version


@router.get('/api/health')
def get_health() -> Any:
    """Liveness probe: the process is up and FastAPI is serving requests.

    Deliberately doesn't check the downloader/monitor DB — those are
    only set up once ``main.py``'s startup hook finishes, so gating
    health on them would report unhealthy during the brief, normal
    window right after boot. Docker's ``HEALTHCHECK`` already has a
    ``--start-period`` for that.

    The one exception is a PostgreSQL server that cannot be reached:
    then the answer is ``503`` (``database_unavailable``). On SQLite
    ``healthcheck()`` is ``None`` and nothing changes. Runs as a plain
    ``def`` handler, so FastAPI keeps the ``select 1`` off the loop.
    """
    try:
        db_ok = db_runtime.healthcheck()
    except Exception:
        logger.opt(exception=True).debug('Database healthcheck failed')
        db_ok = False
    if db_ok is False:
        return JSONResponse(
            {'status': 'database_unavailable'}, status_code=503
        )
    return {'status': 'ok', 'version': state.version}


@router.get('/api/check_update')
def check_update() -> Optional[dict[str, Any]]:
    """Result of the last hourly GitHub Releases check (see
    ``downtify/update_check.py``), or ``None`` before the first one has
    run — briefly, right after startup.
    """
    if state.update_checker is None:
        return None
    return state.update_checker.status(state.version)


def local_catalog_for_request(
    request: Optional[Request],
    query: str = '',
    limit: int = 25,
    *,
    collections: bool = False,
) -> dict[str, Any]:
    rows = library_only.catalog(entries_for_request(request), query, limit)
    if collections:
        rows['playlists'] = library_only.playlist_rows(
            playlists_for_request(request), limit
        )
        blocked = (
            state.discover.blocked_keys(request_user_id(request))
            if state.discover
            else set()
        )
        blocked = {library_only.text(name) for name in blocked}
        rows['artists'] = [
            row
            for row in rows['artists']
            if library_only.text(row['name']) not in blocked
        ]
        rows['albums'] = [
            row
            for row in rows['albums']
            if library_only.text(row['artist']) not in blocked
        ]
    return rows


def local_discovery_for_request(request: Request) -> dict[str, Any]:
    rows = local_catalog_for_request(request, collections=True)
    return {
        **rows,
        'seeds': [],
        'more_albums': [],
        'artist_urls': {},
        'partial': False,
    }


@router.get('/api/songs/search')
def search_endpoint(
    query: str = Query(''), request: Request = None
) -> list[dict[str, Any]]:
    if library_only.enabled(state.settings):
        return library_only.search(entries_for_request(request), query)
    results = providers.search_songs(query, limit=20)
    if results:
        return [{**song, 'download_by_metadata': True} for song in results]
    q = query.strip()
    if not q or 'slskd' not in _effective_audio_providers(state.settings):
        return []
    # With slskd enabled, a search YouTube Music has nothing for can still
    # be downloaded from Soulseek: offer the query itself as a track
    # ("Artist - Title" is split into artist and title).
    stub = providers.song_stub_from_text_query(q)
    if stub is None:
        return []
    logger.info(
        'Search fallback for slskd: q={!r} title={!r} artists={}',
        q,
        stub.get('name'),
        stub.get('artists'),
    )
    return [stub]


@router.get('/api/albums/search')
def search_albums_endpoint(
    request: Request,
    query: str = Query(''),
    limit: int = Query(25, ge=1, le=50),
) -> list[dict[str, Any]]:
    # A user's own choice (Settings > General) wins over the server's.
    wanted = user_preferences(request).get(
        'search_albums', state.settings.get('search_albums', True)
    )
    if not wanted:
        return []
    if library_only.enabled(state.settings):
        return local_catalog_for_request(request, query, limit)['albums']
    return providers.search_albums(query, limit=limit)


@router.get('/api/artists/search')
def search_artists_endpoint(
    query: str = Query(''), request: Request = None
) -> list[dict[str, Any]]:
    if library_only.enabled(state.settings):
        return local_catalog_for_request(request, query, 10)['artists']
    return providers.search_artists(query, limit=10)


@router.get('/api/discover/chart')
def discover_chart_endpoint(
    limit: int = Query(25, ge=1, le=50),
    request: Request = None,
) -> dict[str, Any]:
    try:
        if library_only.enabled(state.settings):
            return local_catalog_for_request(
                request, limit=limit, collections=True
            )
        return deezer.fetch_chart(limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


_DEEZER_ID = r'^\d+$'


@router.get('/api/finder/search')
def finder_search_endpoint(
    query: str = Query(''),
    limit: int = Query(25, ge=1, le=50),
    request: Request = None,
) -> dict[str, Any]:
    try:
        if library_only.enabled(state.settings):
            rows = local_catalog_for_request(request, query, limit)
            return {
                'songs': rows['tracks'],
                'albums': rows['albums'],
                'artists': rows['artists'],
            }
        return deezer.finder_search(query, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get('/api/finder/artist')
def finder_artist_endpoint(
    artist_id: str = Query(..., pattern=_DEEZER_ID),
    lang: str = Query('en', max_length=16),
) -> dict[str, Any]:
    try:
        artist = deezer.finder_artist(artist_id, lang)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    # Plain text, paragraphs split by a blank line - the same cleanup a
    # saved artist bio gets, so the page never renders Deezer's HTML.
    artist['bio'] = artist_profile._format_bio_text(artist.pop('bio_html'))
    return artist


@router.get('/api/finder/artist/songs')
def finder_artist_songs_endpoint(
    artist_id: str = Query(..., pattern=_DEEZER_ID),
    name: str = Query(..., min_length=1),
) -> dict[str, Any]:
    """A Deezer artist's songs, shaped like a Finder search's
    ``{songs, albums, artists}`` (albums and artists always empty) - see
    ``downtify.deezer.finder_artist_songs``."""

    try:
        songs = deezer.finder_artist_songs(artist_id, name)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {'songs': songs, 'albums': [], 'artists': []}


@router.get('/api/finder/artist/albums')
def finder_artist_albums_endpoint(
    artist_id: str = Query(..., pattern=_DEEZER_ID),
) -> list[dict[str, Any]]:
    try:
        return deezer.finder_artist_albums(artist_id)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get('/api/finder/albums/track_counts')
def finder_album_track_counts_endpoint(
    ids: str = Query(''),
) -> dict[str, int]:
    return deezer.album_track_counts(ids.split(','))


@router.get('/api/finder/album')
def finder_album_endpoint(
    album_id: str = Query(..., pattern=_DEEZER_ID),
) -> dict[str, Any]:
    try:
        return deezer.finder_album(album_id)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get('/api/artists/top_songs')
def artist_top_songs_endpoint(
    channel_id: str = Query(...),
) -> list[dict[str, Any]]:
    return providers.artist_top_songs_from_channel_id(channel_id)


@router.get('/api/artists/top_albums')
def artist_top_albums_endpoint(
    channel_id: str = Query(...),
) -> list[dict[str, Any]]:
    return providers.artist_top_albums_from_channel_id(channel_id)


@router.get('/api/artists/info')
def artist_info_endpoint(channel_id: str = Query(...)) -> dict[str, Any]:
    return providers.artist_info_from_channel_id(channel_id)


@router.get('/api/artists/similar')
def artist_similar_endpoint(
    channel_id: str = Query(...),
) -> list[dict[str, Any]]:
    return providers.artist_similar_from_channel_id(channel_id)


def _artist_profile_download_dir() -> Path:
    return (
        Path(state.downloader.download_dir)
        if state.downloader is not None
        else Path('/downloads')
    )


def _artist_art_entry(download_dir: Path, name: str) -> dict[str, Any]:
    """An artist's saved photo/banner URLs, each with the version
    (``*_version``, see ``artist_profile.image_version_for``) the client
    puts in the URL so a replaced image isn't shown from a browser cache."""

    entry: dict[str, Any] = {}
    for prefix, kind in (
        ('photo', artist_profile.KIND_PHOTO),
        ('banner', artist_profile.KIND_BANNER),
    ):
        entry[f'{prefix}_url'] = artist_profile.image_url_for(
            download_dir, name, kind
        )
        entry[f'{prefix}_version'] = artist_profile.image_version_for(
            download_dir, name, kind
        )
    return entry


@router.get('/api/artists/art')
def artist_art_endpoint(name: str = Query(...)) -> dict[str, Any]:
    return _artist_art_entry(_artist_profile_download_dir(), name)


def _decode_base64url(value: str) -> str:
    """*value* decoded from base64url (padding optional) to text, or
    :class:`ValueError` when it isn't valid base64url text."""

    try:
        padded = value + '=' * (-len(value) % 4)
        return base64.urlsafe_b64decode(padded.encode('ascii')).decode('utf-8')
    except ValueError as exc:
        # binascii.Error and the Unicode errors are all ValueErrors.
        raise ValueError('url is not base64url') from exc


@router.get('/api/artists/photo-proxy')
def artist_photo_proxy_endpoint(
    name: str = Query(...), url: str = ''
) -> Response:
    """DISPLAY-ONLY artist photo for the UI, never persisted.

    A photo already saved for the artist wins and is served uncached;
    otherwise Deezer's is relayed and cached by the browser for
    three hours, and so is Deezer saying the artist has none (404). A
    failure - Deezer unreachable or over its request limit, a broken
    download - is a 503 the browser is told not to keep, so the next visit
    simply asks again. Not a way to obtain a photo to keep - see
    ``downtify.artist_photo_proxy``.

    *url*, optional: the artist's picture, when the page already has it -
    Deezer's (Discover's suggestions, the Finder), YouTube Music's (the
    search page) or any of the three for a pasted artist link -
    base64url-encoded (RFC 4648 section 5, padding
    optional) so the address travels as one plain query value - relayed
    as the photo without searching Deezer for the name. Only those image
    CDNs are accepted; anything else, or a value that isn't base64url, is
    a ``400``.
    """

    cache_control = (
        f'public, max-age={artist_photo_proxy.BROWSER_CACHE_SECONDS}'
    )
    local = artist_profile.image_path_for(
        _artist_profile_download_dir(), name, artist_profile.KIND_PHOTO
    )
    if local.is_file():
        return FileResponse(
            local,
            media_type=mimetypes.guess_type(str(local))[0] or 'image/jpeg',
            # Only remote photos are cached: a saved one may be replaced
            # at any moment, so the browser revalidates it every time.
            headers={'Cache-Control': 'no-cache'},
        )
    try:
        if url:
            photo = artist_photo_proxy.fetch_photo_at(_decode_base64url(url))
        else:
            photo = artist_photo_proxy.fetch_proxied_photo(name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except artist_photo_proxy.PhotoUnavailable:
        # Not "no photo": never cached, so whatever went wrong (a rate
        # limit, say) is gone the next time the page asks.
        return Response(status_code=503, headers={'Cache-Control': 'no-store'})
    if photo is None:
        # Deezer's own answer that the artist has none: cacheable, or the
        # page would re-ask for every tile on every visit.
        return Response(
            status_code=404, headers={'Cache-Control': cache_control}
        )
    data, content_type = photo
    return Response(
        content=data,
        media_type=content_type,
        headers={
            'Cache-Control': cache_control,
            'ETag': f'"{hashlib.sha1(data).hexdigest()}"',
        },
    )


@router.post('/api/artists/art/bulk')
async def artist_art_bulk_endpoint(request: Request) -> dict[str, Any]:
    """Saved photo/banner URLs for many artists in one call - the Library
    page's artist grid needs this for every tile at once, rather than one
    request per artist."""

    payload = await _json_object(request)
    names = payload.get('names')
    if not isinstance(names, list):
        return {}
    download_dir = _artist_profile_download_dir()
    result: dict[str, Any] = {}
    for raw_name in names:
        name = str(raw_name or '').strip()
        if not name or name in result:
            continue
        result[name] = _artist_art_entry(download_dir, name)
    return result


@router.get('/api/artists/art/search')
def artist_art_search_endpoint(
    name: str = Query(...),
) -> list[dict[str, Any]]:
    query = name.strip()
    if not query:
        return []
    results: list[dict[str, Any]] = [
        {
            'source': 'youtube',
            'name': artist.get('name') or '',
            'image_url': artist['cover_url'],
        }
        for artist in providers.search_artists(query, limit=8)
        if artist.get('cover_url')
    ]
    results.extend(deezer.search_artist(query, limit=8))
    return results


@router.get('/api/artists/art/spotify_candidate')
def artist_art_spotify_candidate_endpoint(
    file: str = Query(''),
    kind: str = Query(artist_profile.KIND_PHOTO),
    name: str = Query(''),
) -> dict[str, Any]:
    """A Spotify photo/banner candidate for an artist.

    The artist is resolved from *file* (a library track downloaded from
    Spotify - the most reliable route, no namesake risk) when that gives
    one, else from an exact-name search on *name*.
    """

    artist_id: Optional[str] = None
    try:
        artist_id = _spotify_artist_id_from_library_file(file, name)
        if not artist_id and name.strip():
            found = spotify.search_artist_by_name(name)
            artist_id = found['id'] if found else None
        if not artist_id:
            return {}
        image_url = (
            spotify.artist_banner_url_from_id(artist_id)
            if kind == artist_profile.KIND_BANNER
            else spotify.artist_image_url_from_id(artist_id)
        )
        if not image_url:
            return {}
        artist_name = spotify.artist_name_from_id(artist_id)
    except Exception:
        logger.opt(exception=True).debug(
            'Spotify artist art candidate lookup failed (file={!r}, '
            'name={!r})',
            file,
            name,
        )
        return {}
    return {'source': 'spotify', 'name': artist_name, 'image_url': image_url}


def _spotify_artist_id_from_library_file(
    file: str, name: str = ''
) -> Optional[str]:
    """Spotify id of *name* among the artists of a library file's Spotify
    track - its first artist when *name* is blank - or ``None`` when
    *file* is empty, unknown, wasn't from Spotify, or doesn't credit
    *name* (a guest's track must not give the track's first artist)."""

    if not file.strip() or state.track_index is None:
        return None
    if resolve_library_file(file, library_context()) is None:
        return None
    track_id = state.track_index.spotify_id_for_filename(
        file.strip().replace('\\', '/')
    )
    if not track_id:
        return None
    if isinstance(name, str) and name.strip():
        return spotify.credited_artist_id_from_track_id(track_id, name)
    return spotify.primary_artist_id_from_track_id(track_id)


@router.post('/api/artists/art/from_url')
async def artist_art_from_url_endpoint(request: Request) -> dict[str, Any]:
    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    kind = str(payload.get('kind') or '').strip()
    image_url = str(payload.get('image_url') or '').strip()
    source = str(payload.get('source') or '').strip()
    if not name or kind not in {
        artist_profile.KIND_PHOTO,
        artist_profile.KIND_BANNER,
    }:
        raise HTTPException(status_code=400, detail='Invalid request')
    try:
        url = await asyncio.to_thread(
            artist_profile.fetch_and_save_image,
            _artist_profile_download_dir(),
            name,
            kind,
            image_url,
            source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {'url': url}


@router.post('/api/artists/art/upload')
async def artist_art_upload_endpoint(
    request: Request,
    name: str = Query(...),
    kind: str = Query(...),
    source: str = '',
) -> dict[str, Any]:
    if kind not in {artist_profile.KIND_PHOTO, artist_profile.KIND_BANNER}:
        raise HTTPException(status_code=400, detail='Invalid kind')
    content = await request.body()
    if len(content) > artist_profile.MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail='File is too large')
    try:
        url = await asyncio.to_thread(
            artist_profile.save_image,
            _artist_profile_download_dir(),
            name,
            kind,
            content,
            source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {'url': url}


@router.delete('/api/artists/art')
def artist_art_delete_endpoint(
    name: str = Query(...), kind: str = Query(...)
) -> dict[str, Any]:
    if kind not in {artist_profile.KIND_PHOTO, artist_profile.KIND_BANNER}:
        raise HTTPException(status_code=400, detail='Invalid kind')
    removed = artist_profile.delete_image(
        _artist_profile_download_dir(), name, kind
    )
    return {'removed': removed}


@router.get('/api/artists/profile')
def artist_profile_endpoint(name: str = Query(...)) -> dict[str, Any]:
    return artist_profile.load_profile(_artist_profile_download_dir(), name)


@router.get('/api/artists/top_songs/spotify')
async def artist_top_songs_saved_endpoint(
    name: str = Query(...),
) -> dict[str, Any]:
    """An artist's saved Spotify top songs (see
    ``artist_profile.profile_top_songs_ensure``), for the artist page's Top
    songs tab.

    A fresh file is returned as is. A stale one is returned right away
    while a refresh runs in the background; with no file yet the songs are
    fetched now and saved. The Spotify artist id is the one in the artist's
    profile (``platforms_id.spotify``).
    """

    artist = name.strip()
    if not artist:
        raise HTTPException(status_code=400, detail='Invalid request')
    download_dir = _artist_profile_download_dir()
    profile = artist_profile.load_profile(download_dir, artist)
    spotify_id = str(profile['platforms_id'].get('spotify') or '')
    if not spotify_id:
        raise HTTPException(
            status_code=404, detail='No Spotify artist saved for this artist'
        )
    saved, fresh = artist_profile.profile_top_songs_cached(
        download_dir, artist, spotify_id
    )
    if saved is not None:
        if not fresh:
            artist_profile.profile_top_songs_refresh_in_background(
                download_dir, artist, spotify_id
            )
        return {**saved, 'stale': not fresh}
    try:
        data = await asyncio.to_thread(
            artist_profile.profile_top_songs_ensure,
            download_dir,
            artist,
            spotify_id,
        )
    except Exception as exc:
        logger.exception('Failed to fetch top songs for {}', artist)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {**data, 'stale': False}


@router.post('/api/artists/profile/ensure')
async def artist_profile_ensure_endpoint(request: Request) -> dict[str, Any]:
    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    lang = str(payload.get('lang') or 'en').strip()
    track_files = payload.get('track_files')
    if not name:
        raise HTTPException(status_code=400, detail='Invalid request')
    download_dir = _artist_profile_download_dir()
    profile = await asyncio.to_thread(
        artist_profile.ensure_profile,
        download_dir,
        name,
        track_files if isinstance(track_files, list) else [],
        lang,
        track_index=state.track_index,
        image_kinds=_artist_image_kinds_to_save(state.settings),
    )
    # The artist page's Top songs tab reads this file: get it made (or
    # refreshed once it's a week old) without holding up the profile.
    artist_profile.profile_top_songs_refresh_in_background(
        download_dir, name, str(profile['platforms_id'].get('spotify') or '')
    )
    return profile


def _artist_image_kinds_to_save(settings: dict[str, Any]) -> tuple[str, ...]:
    """Which of an artist's photo/banner Downtify may save on its own,
    per the user's ``download_cover_art_artist``/``..._banner`` settings.
    Only automatic saving is gated by them - the artist-art picker is
    always available and saves whatever the user picks."""

    return tuple(
        kind
        for kind, key in (
            (artist_profile.KIND_PHOTO, 'download_cover_art_artist'),
            (artist_profile.KIND_BANNER, 'download_cover_art_artist_banner'),
        )
        if settings.get(key)
    )


def _ui_language() -> str:
    """The language the web UI is shown in (see ``ui_language`` in
    ``DEFAULT_SETTINGS``), or ``en`` while no page has said."""

    return str(state.settings.get('ui_language') or '') or 'en'


def after_download(song: dict[str, Any], filename: str) -> None:
    """``Downloader.on_downloaded`` (set in ``main.py``): remember which
    provider fetched the new file, then seed its artist's profile. Runs on
    the download's own thread; never raises."""

    record_download_provider(song, filename)
    enrich_artist_after_download(song, filename)


def record_download_provider(song: dict[str, Any], filename: str) -> None:
    """Store ``song['download_provider']`` for *filename*, and the slskd
    transfer it was copied from (``song['download_source']``), see
    :mod:`downtify.file_providers` - best effort."""

    provider = str(song.get('download_provider') or '').strip()
    if not provider or state.file_providers is None:
        return
    try:
        state.file_providers.record(
            stored_content_key(filename),
            filename,
            provider,
            str(song.get('download_source') or ''),
        )
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record the provider of {}', filename
        )


def enrich_artist_after_download(song: dict[str, Any], filename: str) -> None:
    """``Downloader.on_downloaded``: a track just finished, so its artist's
    profile (bio, genre, origin, social links, platform ids) is seeded in the
    background if they have none yet - the same seeding as opening their
    Library page, see ``artist_profile.profile_seed_enqueue``.

    Photo and banner are saved only if the user's settings allow it, read
    now rather than at startup so a change applies to the very next track.
    The artist's top songs are deliberately left alone: they are made when
    their page is opened. Returns at once and never raises - this runs on
    the download's own thread.
    """

    try:
        artist_profile.profile_seed_enqueue(
            _artist_profile_download_dir(),
            song,
            _ui_language(),
            _artist_image_kinds_to_save(state.settings),
        )
    except Exception:
        logger.opt(exception=True).debug(
            'Could not queue the artist profile of {}', filename
        )


def record_download_outcome(
    song: dict[str, Any], outcome: str, filename: str = ''
) -> None:
    """``Downloader.on_outcome`` (set in ``main.py``), and the queue's own
    "already in library" check: log how a download ended, with the new
    file's size and provider (see :mod:`downtify.download_log`). Runs on
    the download's own thread; never raises."""

    _record_slskd_miss(song, outcome)
    _note_slskd_outage(song, outcome)
    log = state.download_log
    if log is None:
        return
    completed = outcome == OUTCOME_COMPLETED
    size = 0
    try:
        if completed and filename:
            full = resolve_library_file(filename, library_context())
            size = full.stat().st_size if full is not None else 0
        log.record(
            outcome,
            provider=str(song.get('download_provider') or '')
            if completed
            else '',
            size=size,
            filename=filename,
        )
    except Exception:
        logger.opt(exception=True).debug(
            'Could not log the download of {}', song.get('name')
        )


def _note_slskd_outage(song: dict[str, Any], outcome: str) -> None:
    """Count the downloads in a row slskd couldn't search for, and pause
    the queue once there are ``slskd.outage_pause_after`` of them (see
    :mod:`downtify.slskd_outage`). Runs on the download's own thread."""

    if outcome not in {OUTCOME_COMPLETED, 'failed'}:
        return
    slskd = state.settings.get('slskd') or {}
    if not slskd.get('enabled'):
        return
    miss = song.get('slskd_miss')
    if not isinstance(miss, dict):
        if str(song.get('download_provider') or '') == 'slskd':
            slskd_outage.watch.reset()
        return
    reason = str(miss.get('reason') or '')
    if not slskd_outage.watch.note(reason, slskd_outage.pause_after(slskd)):
        return
    loop = state.loop
    if loop is None or loop.is_closed():
        return
    try:
        asyncio.run_coroutine_threadsafe(_pause_for_slskd_outage(), loop)
    except Exception:
        logger.opt(exception=True).debug('Could not pause for slskd')


async def _pause_for_slskd_outage() -> None:
    """Pause the queue for an slskd outage, say so, and wait for slskd."""

    if queue_pause.paused:
        return
    watch = slskd_outage.watch
    count = watch.streak
    why = slskd_outage.reason_text(watch.last_reason)
    await _set_queue_paused(True)
    watch.paused_by_outage = True
    logger.warning(
        'slskd: {} downloads in a row could not use slskd ({}); '
        'download queue paused until slskd is back',
        count,
        why,
    )
    notifications.emit(
        'slskd_outage',
        'downloads paused',
        f'{count} songs in a row could not use slskd: {why}. '
        'Downloads resume by themselves once slskd is logged in to '
        'Soulseek again, or press Resume on the queue to carry on now.',
    )
    spawn_task(_watch_slskd_outage(), name='slskd-outage-watch')


def _slskd_is_back(settings: dict[str, Any]) -> bool:
    client = SlskdClient(settings)
    if not client.configured():
        return False
    logged_in = client.logged_in()
    if logged_in is None:
        # An slskd that doesn't report its Soulseek login: its web API
        # answering is all that can be told.
        return client.can_connect()
    return logged_in


async def _watch_slskd_outage() -> None:
    """Resume the queue paused by :func:`_pause_for_slskd_outage` once
    slskd is logged in again; stop if an admin took over."""

    watch = slskd_outage.watch
    while watch.paused_by_outage and queue_pause.paused:
        await asyncio.sleep(slskd_outage.CHECK_SECONDS)
        if not (watch.paused_by_outage and queue_pause.paused):
            return
        slskd = state.settings.get('slskd') or {}
        if not slskd.get('enabled'):
            continue
        try:
            back = await asyncio.to_thread(_slskd_is_back, slskd)
        except Exception:
            back = False
        if not back or not watch.paused_by_outage:
            continue
        watch.paused_by_outage = False
        watch.reset()
        await _set_queue_paused(False)
        logger.info('slskd: back on the Soulseek network; queue resumed')
        notifications.emit(
            'slskd_outage',
            'downloads resumed',
            'slskd is logged in to Soulseek again.',
        )
        return


def _record_slskd_miss(song: dict[str, Any], outcome: str) -> None:
    """Keep why slskd had nothing for a download another source fetched,
    or that failed everywhere (see :mod:`downtify.slskd_misses`)."""

    miss = song.get('slskd_miss')
    store = state.slskd_misses
    if not isinstance(miss, dict) or store is None:
        return
    provider = str(song.get('download_provider') or '')
    if outcome == OUTCOME_COMPLETED and provider == 'slskd':
        return
    if outcome not in {OUTCOME_COMPLETED, 'failed'}:
        return
    try:
        store.record(
            str(miss.get('reason') or 'unknown'),
            detail=str(miss.get('detail') or ''),
            fallback=provider if outcome == OUTCOME_COMPLETED else '',
            title=str(song.get('name') or ''),
            artist=', '.join(str(a) for a in song.get('artists') or []),
        )
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record why slskd missed {}', song.get('name')
        )


@router.get('/api/slskd/misses')
def slskd_misses_summary(request: Request) -> dict[str, Any]:
    """Why downloads didn't come from slskd: counts per reason, what was
    used instead, and the latest songs (admins only)."""

    if not request_is_admin(request):
        raise HTTPException(status_code=403, detail='Admins only')
    store = state.slskd_misses
    if store is None:
        return {
            'total': 0,
            'since': None,
            'reasons': [],
            'fallbacks': {},
            'recent': [],
        }
    return store.summary()


@router.delete('/api/slskd/misses')
def slskd_misses_reset(request: Request) -> dict[str, Any]:
    """Start the count over (after changing a setting, say)."""

    if not request_is_admin(request):
        raise HTTPException(status_code=403, detail='Admins only')
    store = state.slskd_misses
    return {'removed': store.reset() if store is not None else 0}


@router.post('/api/artists/profile/bio')
async def artist_profile_bio_endpoint(request: Request) -> dict[str, Any]:
    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    lang = str(payload.get('lang') or 'en').strip()
    source = str(payload.get('source') or artist_profile.BIO_SOURCE_AUTO)
    if not name:
        raise HTTPException(status_code=400, detail='Invalid request')
    try:
        return await asyncio.to_thread(
            artist_profile.fetch_bio,
            _artist_profile_download_dir(),
            name,
            lang,
            source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post('/api/artists/profile/bio/preview')
async def artist_profile_bio_preview_endpoint(
    request: Request,
) -> dict[str, str]:
    """One service's bio text for the edit modal's text box - saves
    nothing; the user keeps it (or not) with ``PUT .../bio``."""

    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    lang = str(payload.get('lang') or 'en').strip()
    source = str(payload.get('source') or '').strip()
    if not name:
        raise HTTPException(status_code=400, detail='Invalid request')
    try:
        bio = await asyncio.to_thread(
            artist_profile.preview_bio,
            _artist_profile_download_dir(),
            name,
            lang,
            source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {'bio': bio}


@router.delete('/api/artists/profile/bio')
def artist_profile_bio_delete_endpoint(
    name: str = Query(...),
) -> dict[str, Any]:
    return artist_profile.remove_bio(_artist_profile_download_dir(), name)


@router.put('/api/artists/profile/bio')
async def artist_profile_bio_set_endpoint(request: Request) -> dict[str, Any]:
    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    if not name:
        raise HTTPException(status_code=400, detail='Invalid request')
    return artist_profile.save_bio(
        _artist_profile_download_dir(), name, str(payload.get('bio') or '')
    )


@router.put('/api/artists/profile/social')
async def artist_profile_social_set_endpoint(
    request: Request,
) -> dict[str, Any]:
    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    if not name:
        raise HTTPException(status_code=400, detail='Invalid request')
    social = payload.get('social')
    return artist_profile.save_social(
        _artist_profile_download_dir(),
        name,
        social if isinstance(social, dict) else {},
    )


@router.get('/api/song/url')
def song_url_endpoint(url: str = Query(...)):
    return _resolve_url(url)


@router.get('/api/url')
def url_endpoint(url: str = Query(...)):
    return _resolve_url(url)


def _resolve_url(url: str):
    spotify_parsed = spotify.parse_spotify_url(url)
    if spotify_parsed is not None:
        kind, sid = spotify_parsed
        try:
            if kind == 'track':
                return spotify.track_from_id(sid, with_album=True)
            if kind == 'album':
                return spotify.album_tracks_from_id(sid)
            if kind == 'playlist':
                return spotify.playlist_tracks_from_id(sid)
        except Exception as exc:
            logger.exception('Failed to resolve Spotify URL {}', url)
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        raise HTTPException(
            status_code=400, detail=f'Unsupported entity type: {kind}'
        )

    youtube_parsed = providers.parse_youtube_url(url)
    if youtube_parsed is not None:
        kind, yid = youtube_parsed
        try:
            if kind == 'track':
                return providers.song_from_video_id(yid)
            if kind == 'album':
                return providers.album_tracks_from_browse_id(yid)
            if kind == 'playlist':
                return providers.playlist_tracks_from_id(yid)
            if kind == 'artist':
                return providers.artist_albums_from_channel_id(
                    providers.resolve_artist_channel_id(yid)
                )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception('Failed to resolve YouTube URL {}', url)
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        raise HTTPException(
            status_code=400, detail=f'Unsupported entity type: {kind}'
        )

    deezer_parsed = deezer.parse_deezer_url(url)
    if deezer_parsed is not None:
        kind, did = deezer_parsed
        try:
            if kind == 'track':
                return deezer.track_from_id(did)
            if kind == 'album':
                return deezer.album_from_id(did)
            if kind == 'playlist':
                _, tracks = deezer.playlist_info_and_tracks(did)
                return tracks
            if kind == 'artist':
                _, _cover, releases = deezer.artist_page_from_id(did)
                return releases
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception('Failed to resolve Deezer URL {}', url)
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        raise HTTPException(
            status_code=400, detail=f'Unsupported entity type: {kind}'
        )

    soundcloud_parsed = providers.parse_soundcloud_url(url)
    if soundcloud_parsed is not None:
        try:
            return providers.soundcloud_track_from_url(url)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception('Failed to resolve SoundCloud URL {}', url)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    raise HTTPException(status_code=400, detail='Invalid URL')


def _artists_label(song: dict[str, Any]) -> str:
    artists = song.get('artists') or []
    if isinstance(artists, list) and artists:
        return ', '.join(str(a) for a in artists if a)
    return str(song.get('artist') or '')


def _collection_details(
    kind: str, tracks: list[dict[str, Any]], name: str = ''
) -> dict[str, Any]:
    first = tracks[0] if tracks else {}
    is_album = kind == 'album'
    return {
        'kind': kind,
        'name': name or str(first.get('album_name') or ''),
        'subtitle': _artists_label(first) if is_album else '',
        # A playlist has no single cover in the track rows; the client
        # builds a mosaic from the tracks' own covers instead.
        'cover_url': str(first.get('cover_url') or '') if is_album else '',
        'year': str(first.get('year') or '') if is_album else '',
        'tracks': tracks,
        'albums': [],
    }


def _track_details(song: dict[str, Any]) -> dict[str, Any]:
    return {
        'kind': 'track',
        'name': str(song.get('name') or ''),
        'subtitle': _artists_label(song),
        'cover_url': str(song.get('cover_url') or ''),
        'year': str(song.get('year') or ''),
        'tracks': [song],
        'albums': [],
    }


def _spotify_details(kind: str, sid: str) -> dict[str, Any]:
    if kind == 'track':
        return _track_details(spotify.track_from_id(sid, with_album=True))
    if kind == 'album':
        return _collection_details('album', spotify.album_tracks_from_id(sid))
    if kind == 'playlist':
        name, tracks = spotify.playlist_info_and_tracks(sid)
        return _collection_details('playlist', tracks, name)
    if kind == 'artist':
        # The embed has no discography (see spotify.artist_name_from_id);
        # the releases come from the player's artist overview. The client
        # offers the top songs from /api/artists/top_songs/url.
        name, cover_url, releases = spotify.artist_page_from_id(sid)
        return {
            'kind': 'artist',
            'name': name,
            'subtitle': '',
            'cover_url': cover_url,
            'year': '',
            'tracks': [],
            'albums': releases,
        }
    raise HTTPException(
        status_code=400, detail=f'Unsupported entity type: {kind}'
    )


def _youtube_details(kind: str, yid: str) -> dict[str, Any]:
    if kind == 'track':
        return _track_details(providers.song_from_video_id(yid))
    if kind == 'album':
        return _collection_details(
            'album', providers.album_tracks_from_browse_id(yid)
        )
    if kind == 'playlist':
        name, tracks = providers.playlist_info_and_tracks_from_id(yid)
        return _collection_details('playlist', tracks, name)
    if kind == 'artist':
        channel_id = providers.resolve_artist_channel_id(yid)
        info = providers.artist_info_from_channel_id(channel_id)
        return {
            'kind': 'artist',
            'name': str(info.get('name') or ''),
            'subtitle': str(info.get('description') or ''),
            'cover_url': str(info.get('cover_url') or ''),
            'year': '',
            'tracks': [],
            'albums': providers.artist_albums_from_channel_id(channel_id),
        }
    raise HTTPException(
        status_code=400, detail=f'Unsupported entity type: {kind}'
    )


def _deezer_details(kind: str, did: str) -> dict[str, Any]:
    if kind == 'track':
        return _track_details(deezer.track_from_id(did))
    if kind == 'album':
        return _collection_details('album', deezer.album_from_id(did))
    if kind == 'playlist':
        name, cover, tracks = deezer.playlist_page_from_id(did)
        details = _collection_details('playlist', tracks, name)
        details['cover_url'] = cover
        return details
    if kind == 'artist':
        # Deezer has a real discography endpoint (unlike Spotify's embed),
        # so - like YouTube Music - the releases come straight from it,
        # no overview-shelf fallback needed. The client offers top songs
        # from /api/artists/top_songs/url, same as the other two sources.
        name, cover_url, releases = deezer.artist_page_from_id(did)
        return {
            'kind': 'artist',
            'name': name,
            'subtitle': '',
            'cover_url': cover_url,
            'year': '',
            'tracks': [],
            'albums': releases,
        }
    raise HTTPException(
        status_code=400, detail=f'Unsupported entity type: {kind}'
    )


def _soundcloud_details(url: str) -> dict[str, Any]:
    return _track_details(providers.soundcloud_track_from_url(url))


@router.get('/api/url/resolve')
def url_resolve_endpoint(url: str = Query(...)) -> dict[str, Any]:
    """What a pasted link points at, with its tracks (or releases).

    Same inputs as ``/api/song/url``, but always an object:
    ``{kind, name, subtitle, cover_url, year, tracks, albums}`` -
    ``kind`` is ``track``, ``album``, ``playlist`` or ``artist``; an
    artist fills ``albums`` (release summaries) instead of ``tracks``.
    """

    spotify_parsed = spotify.parse_spotify_url(url)
    youtube_parsed = (
        None if spotify_parsed else providers.parse_youtube_url(url)
    )
    deezer_parsed = (
        None
        if spotify_parsed or youtube_parsed
        else deezer.parse_deezer_url(url)
    )
    soundcloud_parsed = (
        None
        if spotify_parsed or youtube_parsed or deezer_parsed
        else providers.parse_soundcloud_url(url)
    )
    if (
        spotify_parsed is None
        and youtube_parsed is None
        and not deezer_parsed
        and not soundcloud_parsed
    ):
        raise HTTPException(status_code=400, detail='Invalid URL')
    try:
        if spotify_parsed is not None:
            return _spotify_details(*spotify_parsed)
        if youtube_parsed is not None:
            return _youtube_details(*youtube_parsed)
        if deezer_parsed is not None:
            return _deezer_details(*deezer_parsed)
        return _soundcloud_details(url)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception('Failed to resolve URL {}', url)
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# The YouTube Music "Top songs" playlist is the artist's whole catalogue
# ranked by popularity (well over a hundred rows, with alternate editions
# of the same song), so only its head is worth listing.
YOUTUBE_TOP_SONGS_LIMIT = 50


def _resolve_artist_top_songs(url: str) -> dict[str, Any]:
    """Artist name, cover and top songs for a pasted artist URL.

    Spotify is read from the artist's own "Popular" shelf (see
    :func:`spotify.artist_top_songs_from_id`). YouTube Music prefers the
    shelf's full auto-generated playlist (see
    :func:`providers.artist_full_top_songs_from_channel_id`), cut to
    ``YOUTUBE_TOP_SONGS_LIMIT``, and falls back to the ~5 item preview on
    the artist page.
    """

    spotify_parsed = spotify.parse_spotify_url(url)
    if spotify_parsed is not None and spotify_parsed[0] == 'artist':
        _, artist_id = spotify_parsed
        try:
            name, cover_url, songs = spotify.artist_top_songs_from_id(
                artist_id
            )
        except Exception as exc:
            logger.exception('Failed to resolve Spotify artist {}', url)
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {
            'source': 'spotify',
            'artist_id': artist_id,
            'name': name,
            'cover_url': cover_url,
            'songs': songs,
        }

    youtube_parsed = providers.parse_youtube_url(url)
    if youtube_parsed is not None and youtube_parsed[0] == 'artist':
        _, channel_or_handle = youtube_parsed
        try:
            channel_id = providers.resolve_artist_channel_id(channel_or_handle)
            info = providers.artist_info_from_channel_id(channel_id)
            songs = providers.artist_full_top_songs_from_channel_id(
                channel_id
            ) or providers.artist_top_songs_from_channel_id(channel_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception('Failed to resolve YouTube artist {}', url)
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {
            'source': 'youtube',
            'artist_id': channel_id,
            'name': info.get('name') or channel_id,
            'cover_url': info.get('cover_url') or '',
            'songs': songs[:YOUTUBE_TOP_SONGS_LIMIT],
        }

    deezer_parsed = deezer.parse_deezer_url(url)
    if deezer_parsed is not None and deezer_parsed[0] == 'artist':
        _, artist_id = deezer_parsed
        try:
            name, cover_url, songs = deezer.artist_top_songs_from_id(artist_id)
        except Exception as exc:
            logger.exception('Failed to resolve Deezer artist {}', url)
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {
            'source': 'deezer',
            'artist_id': artist_id,
            'name': name,
            'cover_url': cover_url,
            'songs': songs,
        }

    raise HTTPException(
        status_code=400,
        detail='A Spotify, YouTube Music or Deezer artist URL is required',
    )


@router.get('/api/artists/top_songs/url')
async def artist_top_songs_from_url_endpoint(
    url: str = Query(...),
) -> dict[str, Any]:
    return await asyncio.to_thread(_resolve_artist_top_songs, url)


def _merge_client_track_hints(
    base: dict[str, Any],
    hints: Optional[dict[str, Any]],
) -> None:
    """Copy tagging fields from the client-resolved Spotify row.

    ``POST /api/download/url`` re-fetches metadata from the URL only, which loses
    ``track_number`` and the album for rows that came from an album/playlist
    browse or an artist watch's release.
    """

    if not isinstance(hints, dict) or not hints:
        return
    tn = hints.get('track_number')
    if tn is not None:
        try:
            iv = int(tn)
        except (TypeError, ValueError):
            pass
        else:
            if iv > 0:
                base['track_number'] = iv
    tt = hints.get('album_track_total')
    if tt is not None:
        try:
            tv = int(tt)
        except (TypeError, ValueError):
            pass
        else:
            if tv > 0:
                base['album_track_total'] = tv
    # The search row says whether *that* upload has explicit lyrics, which
    # the URL alone (a bare video id) can't. It only ever adds the mark.
    if hints.get('explicit') is True:
        base['explicit'] = True
    rd = hints.get('release_date')
    if isinstance(rd, str) and rd.strip():
        base['release_date'] = rd.strip()
    yr = hints.get('year')
    if isinstance(yr, str) and yr.strip():
        base['year'] = yr.strip()
    # The album artist of the album/playlist the row was listed in, so a
    # track downloaded on its own is filed and tagged like its album-mates
    # (see album_artist.py) - unless re-resolving the URL already found one.
    album_artist = hints.get('album_artist')
    if (
        isinstance(album_artist, str)
        and album_artist.strip()
        and not str(base.get('album_artist') or '').strip()
    ):
        base['album_artist'] = album_artist.strip()
        if hints.get('compilation') is True:
            base['compilation'] = True
    # The album the row was listed in (an album browse, an artist watch's
    # release), unless re-resolving the URL found one: a video alone names
    # none, so a failed watch song retried from the queue was filed under
    # "unknown" with no album tag.
    album_name = hints.get('album_name')
    if (
        isinstance(album_name, str)
        and album_name.strip()
        and not str(base.get('album_name') or '').strip()
    ):
        base['album_name'] = album_name.strip()
    # A video id or SoundCloud track the user pasted to retry a failed
    # track: download exactly that audio instead of matching again. One
    # replaces the other, so a stale one can't win the provider order.
    soundcloud = providers.parse_soundcloud_url(
        str(hints.get('soundcloud_url') or '')
    )
    ytid = str(hints.get('youtube_id') or '').strip()
    if soundcloud is not None:
        base['soundcloud_url'] = soundcloud[1]
        base['soundcloud_url_override'] = True
        base.pop('youtube_id', None)
    elif ytid:
        base['youtube_id'] = ytid
        base['youtube_id_override'] = True
        base.pop('soundcloud_url', None)


_CLIENT_RESOLVED_SOURCES = {'text_search', 'deezer'}

#: The status of a song ``skip_if_in_library`` didn't download (#636).
ALREADY_IN_LIBRARY = 'already_in_library'


def _song_from_download_request(
    url: str, client_hints: Optional[dict[str, Any]]
) -> dict[str, Any]:
    """The song to download for ``POST /api/download/url``.

    A slskd search stub (``source == 'text_search'``, see
    :func:`search_endpoint`), a YouTube Music search row marked for
    metadata matching, or a Deezer chart/Finder row (``source == 'deezer'``,
    see :func:`discover_chart_endpoint` and
    :func:`finder_search_endpoint`) has no URL this app
    can resolve on its own - these rows are taken from the request body as-is,
    already-resolved metadata that :func:`downtify.providers.find_match`
    can search YouTube/YouTube Music for directly.
    """

    if (
        isinstance(client_hints, dict)
        and client_hints.get('download_by_metadata') is True
    ):
        song = dict(client_hints)
        song.pop('download_by_metadata', None)
        song['_match_by_metadata'] = True
        return song
    if (
        isinstance(client_hints, dict)
        and client_hints.get('source') in _CLIENT_RESOLVED_SOURCES
    ):
        return dict(client_hints)
    song = _song_for_download(url)
    _merge_client_track_hints(song, client_hints)
    return song


def _song_for_download(url: str) -> dict[str, Any]:
    parsed = spotify.parse_spotify_url(url)
    if parsed is not None:
        kind, sid = parsed
        if kind == 'track':
            return spotify.track_from_id(sid, with_album=True)
        raise HTTPException(
            status_code=400,
            detail='Only Spotify track URLs are supported here',
        )
    youtube_parsed = providers.parse_youtube_url(url)
    if youtube_parsed is not None:
        kind, yid = youtube_parsed
        if kind == 'track':
            return providers.song_from_video_id(yid)
        raise HTTPException(
            status_code=400,
            detail='Only single YouTube video URLs are supported here',
        )
    deezer_parsed = deezer.parse_deezer_url(url)
    if deezer_parsed is not None:
        kind, did = deezer_parsed
        if kind == 'track':
            return deezer.track_from_id(did)
        raise HTTPException(
            status_code=400,
            detail='Only Deezer track URLs are supported here',
        )
    soundcloud_parsed = providers.parse_soundcloud_url(url)
    if soundcloud_parsed is not None:
        try:
            return providers.soundcloud_track_from_url(url)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception(
                'Failed to resolve SoundCloud download URL {}', url
            )
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    raise HTTPException(status_code=400, detail='Unsupported URL')


#: One lock per song id, so two accounts asking for the same track at
#: once share one download instead of writing one file twice.
_download_locks: dict[str, asyncio.Lock] = {}


def _register_job(
    song: dict[str, Any], status: str = 'queued', user_id: int = 0
) -> str:
    """Register a queue job, joining the running one when there is one.

    Two accounts asking for the same track share one job row (keyed by
    the song id as before): the requester joins ``user_ids``, an active
    job is never reset by a newcomer, and a finished one restarts fresh
    - the retry/re-download behavior stays exactly as it was.
    """

    song_id = str(song.get('song_id') or song.get('url') or id(song))
    job = state.download_jobs.get(song_id)
    if job is None:
        job = {
            'song': song,
            'status': status,
            'progress': 0,
            'message': '',
            'provider': '',
            'filename': None,
            'user_ids': set(),
        }
        state.download_jobs[song_id] = job
    elif job.get('status') not in {'queued', 'downloading'}:
        job.update(
            status=status,
            progress=0,
            message='',
            provider='',
            filename=None,
        )
    if user_id:
        users = job.setdefault('user_ids', set())
        if isinstance(users, set):
            users.add(user_id)
        else:
            job['user_ids'] = set(users) | {user_id}
    return song_id


def _job_users(job: dict[str, Any]) -> set[int]:
    """The accounts waiting on a job row (any shape it comes in)."""

    users = job.get('user_ids')
    if isinstance(users, set):
        return {int(uid) for uid in users if uid}
    if job.get('user_id'):
        return {int(job['user_id'])}
    return set()


def _note_download_owner(stored_path: str, user_id: int) -> None:
    """Record *user_id* as an owner of an on-disk download (best effort).

    Called for fresh downloads and for dedup hits alike, so two users
    asking for the same track share the one file with one row each.
    Never fails the download it runs next to.
    """

    if not user_id or state.track_owners is None or state.downloader is None:
        return
    try:
        full = locate_library_file(
            stored_path,
            Path(state.downloader.download_dir),
            slskd_dir_from_downloader(state.downloader),
        )
        if full is None:
            return
        key = content_key_for(full)
        if not key:
            return
        name = str(stored_path or '').strip().replace('\\', '/')
        added = state.track_owners.add(key, user_id, name)
        # New to this user: poke the mobile feed so their next
        # incremental sync picks the track up.
        if added and state.library_sync is not None:
            state.library_sync.touch(name)
    except Exception:
        logger.opt(exception=True).debug(
            'Could not record owner for {}', stored_path
        )


def _note_download_owners(stored_path: str, user_ids: Collection[int]) -> None:
    """Claim one finished file for every account waiting on its job."""

    for waiter in sorted(set(user_ids)):
        if waiter:
            _note_download_owner(stored_path, waiter)


def _pending_download(
    song: dict[str, Any],
    song_id: str,
    *,
    user_id: int = 0,
    subdir: Optional[str] = None,
    delay_seconds: float = 0,
    playlist_name: Optional[str] = None,
    spotify_playlist_id: Optional[str] = None,
    track_order: int = 0,
) -> PendingDownload:
    """The saved copy of a job, with what ``_run_download`` was given."""

    job = state.download_jobs.get(song_id) or {}
    users = _job_users(job) | ({user_id} if user_id else set())
    return PendingDownload(
        song_id=song_id,
        song=song,
        options={
            'subdir': subdir,
            'delay_seconds': delay_seconds,
            'playlist_name': playlist_name,
            'spotify_playlist_id': spotify_playlist_id,
            'track_order': track_order,
        },
        user_ids=sorted(users),
    )


def _drop_pending(song_ids: Optional[Collection[str]] = None) -> None:
    """Forget saved jobs (every one when *song_ids* is ``None``)."""

    store = state.pending_downloads
    if store is None:
        return
    try:
        if song_ids is None:
            store.clear()
        else:
            store.forget(song_ids)
    except Exception:
        logger.exception('Could not update the saved download queue')


def _drop_failed(song_ids: Optional[Collection[str]] = None) -> None:
    """Forget saved failed jobs (every one when *song_ids* is ``None``)."""

    store = state.pending_downloads
    if store is None:
        return
    try:
        if song_ids is None:
            store.clear_failed()
        else:
            store.forget_failed(song_ids)
    except Exception:
        logger.exception('Could not update the saved failed downloads')


#: Marks a job whose failure is saved (:meth:`PendingDownloads.save_failed`)
#: so retrying it forgets the saved copy - and only then.
_SAVED_FAILED = 'saved_failed'


async def _remember_failed(
    job: dict[str, Any], row: PendingDownload, message: str
) -> None:
    """Keep a failed job so the Failed tab survives a restart (#678)."""

    store = state.pending_downloads
    # A job taken off the queue meanwhile isn't brought back.
    if store is None or state.download_jobs.get(row.song_id) is not job:
        return
    try:
        await asyncio.to_thread(store.save_failed, row, message)
        job[_SAVED_FAILED] = True
    except Exception:
        logger.exception('Could not save the failed download')


async def _remember_pending(rows: list[PendingDownload]) -> None:
    """Save unfinished jobs so a restart queues them again (best effort)."""

    store = state.pending_downloads
    if store is None or not rows:
        return
    try:
        await asyncio.to_thread(store.add, rows)
    except Exception:
        logger.exception('Could not save the download queue')


async def _forget_pending(song_ids: Collection[str]) -> None:
    if state.pending_downloads is not None:
        await asyncio.to_thread(_drop_pending, song_ids)


async def _broadcast_queue_state() -> None:
    await state.connections.broadcast({
        'type': 'queue_state',
        **_global_queue_status(),
    })


# Everyone learns the moment a paused queue's last download ends.
queue_pause.on_drained = _broadcast_queue_state


async def _queue_turn(
    song_id: str, job: dict[str, Any], song: dict[str, Any]
) -> bool:
    """Wait while the queue is paused; whether the job should still run.

    The paused job keeps its concurrency slot and shows as waiting again
    (every job waits as ``queued`` until it has a slot). A job taken off
    the queue meanwhile (``DELETE /api/queue...``) is dropped here
    instead of started.
    """

    if queue_pause.paused:
        if job.get('status') != 'queued':
            job['status'] = 'queued'
            await state.connections.broadcast_job(
                _job_users(job),
                {
                    'song': song,
                    'progress': 0,
                    'message': '',
                    'status': 'queued',
                },
            )
        await queue_pause.wait()
    if state.download_jobs.get(song_id) is job:
        return True
    logger.info('Skipping download (removed from the queue): {}', song_id)
    return False


async def _run_download(
    song: dict[str, Any],
    song_id: str,
    subdir: Optional[str] = None,
    delay_seconds: float = 0,
    *,
    playlist_name: Optional[str] = None,
    spotify_playlist_id: Optional[str] = None,
    track_order: int = 0,
    refresh_playlists: bool = True,
    user_id: int = 0,
    pending_saved: bool = False,
) -> Optional[str]:
    """Run a single download to completion, updating jobs state and broadcasting WS events.

    The concurrency slot is acquired before the existing-file check and
    before the ``downloading`` broadcast, so a batch that starts every
    row at once cannot announce or look up all of them together. When
    *delay_seconds* is positive, that same slot stays held for that long
    after a successful download, so the next row can't start until the
    delay has elapsed. This is only meant for multi-song orchestration
    (playlist/album batches); single manual downloads should pass
    ``delay_seconds=0`` so a one-off download never waits around for
    nothing.

    With *Overwrite existing files* off, a song already in the library is
    not downloaded again: by its Spotify id in the track index (wherever it
    was saved, slskd folder included) or by its filename at the
    destination.

    A finished file is registered in the track index, the playlist catalog
    (for ``playlist_name``, at ``track_order``) and the caches. Unless
    ``refresh_playlists`` is off (a batch refreshes once at the end), the
    M3U/Navidrome playlists that contain the track are refreshed in the
    background.

    The job is saved (:class:`PendingDownloads`) until it ends, unless
    the caller already did (*pending_saved*): a shutdown mid-queue keeps
    it for the next start. A paused queue holds it before it starts
    (:func:`_queue_turn`).
    """

    if library_only.enabled(state.settings):
        raise HTTPException(status_code=409, detail=library_only.DETAIL)
    if state.downloader is None:
        raise RuntimeError('Downloader not ready')

    loop = state.loop or asyncio.get_running_loop()
    job = state.download_jobs.get(song_id)
    if job is None:
        song_id = _register_job(song, status='downloading', user_id=user_id)
        job = state.download_jobs[song_id]
    elif user_id:
        users = job.setdefault('user_ids', set())
        if isinstance(users, set):
            users.add(user_id)
        else:
            job['user_ids'] = _job_users(job) | {user_id}

    if job.pop(_SAVED_FAILED, False):
        # Retried: it is no longer a failure to bring back after a restart.
        await asyncio.to_thread(_drop_failed, [song_id])

    if not pending_saved:
        await _remember_pending([
            _pending_download(
                song,
                song_id,
                user_id=user_id,
                subdir=subdir,
                delay_seconds=delay_seconds,
                playlist_name=playlist_name,
                spotify_playlist_id=spotify_playlist_id,
                track_order=track_order,
            )
        ])

    # One download per track no matter how many accounts asked for it:
    # a second caller waits here, then shares the finished file (and
    # its ownership) instead of fetching the same bytes twice.
    lock = _download_locks.setdefault(song_id, asyncio.Lock())
    keep_pending = False
    try:
        async with lock:
            if job.get('status') == 'done' and job.get('filename'):
                sharers = _job_users(job)
                if sharers:
                    await asyncio.to_thread(
                        _note_download_owners,
                        job['filename'],
                        sharers,
                    )
                return job['filename']
            return await _run_download_locked(
                song,
                song_id,
                job,
                loop,
                subdir=subdir,
                delay_seconds=delay_seconds,
                playlist_name=playlist_name,
                spotify_playlist_id=spotify_playlist_id,
                track_order=track_order,
                refresh_playlists=refresh_playlists,
                user_id=user_id,
            )
    except asyncio.CancelledError:
        # Shutting down mid-queue: the saved job stays, so the next
        # start downloads it again.
        keep_pending = True
        raise
    finally:
        if not lock.locked():
            _download_locks.pop(song_id, None)
        if not keep_pending:
            await _forget_pending([song_id])


async def _finish_with_existing(
    song: dict[str, Any], job: dict[str, Any], subdir: Optional[str]
) -> Optional[str]:
    """With *Overwrite existing files* off, end *job* with the song's
    copy already in the library - its stored path, or ``None``."""

    if getattr(state.downloader, 'overwrite_existing_files', True):
        return None
    existing_hit = await asyncio.to_thread(
        resolve_existing_download,
        state.downloader,
        song,
        subdir=subdir,
        # A playlist saved as an album wants its own copy of a song the
        # library has elsewhere: only a file already in the album counts.
        track_index=None if song.get(PLAYLIST_ALBUM) else state.track_index,
    )
    if not existing_hit:
        return None
    existing, skip_message = existing_hit
    logger.info(
        'Skipping download ({}): {}',
        skip_message.lower(),
        existing,
    )
    await asyncio.to_thread(
        record_download_outcome, song, OUTCOME_SKIPPED, existing
    )
    job.update(
        status='done',
        filename=existing,
        progress=100,
        message=skip_message,
    )
    sharers = _job_users(job)
    if sharers:
        # The file is shared, the ownership isn't: everyone waiting on
        # this job asked for it too.
        await asyncio.to_thread(_note_download_owners, existing, sharers)
    await state.connections.broadcast_job(
        _job_users(job),
        {
            'song': song,
            'progress': 100,
            'message': skip_message,
            'status': 'done',
            'filename': existing,
        },
    )
    return existing


async def _run_download_locked(
    song: dict[str, Any],
    song_id: str,
    job: dict[str, Any],
    loop: asyncio.AbstractEventLoop,
    *,
    subdir: Optional[str] = None,
    delay_seconds: float = 0,
    playlist_name: Optional[str] = None,
    spotify_playlist_id: Optional[str] = None,
    track_order: int = 0,
    refresh_playlists: bool = True,
    user_id: int = 0,
) -> Optional[str]:
    """Single execution of a download job, for one owner of the lock.

    Shares the exact semantics the old ``_run_download`` body had: the
    concurrency slot is held across the existing-file check and the
    ``downloading`` broadcast, the post-download delay, and the
    skip-if-present path - except every broadcast and every ownership
    claim now covers all accounts waiting on the shared job, not just
    the caller that won the race to start it.
    """

    sem = state.download_semaphore
    try:
        async with sem if sem is not None else contextlib.nullcontext():
            if not await _queue_turn(song_id, job, song):
                return None
            async with queue_pause.running():
                existing = await _finish_with_existing(song, job, subdir)
                if existing:
                    return existing
                # Checked as it starts, not only when it was asked for:
                # a long queue would otherwise run past the quota.
                refusal = await asyncio.to_thread(
                    storage_quota_refusal, _job_users(job)
                )
                if refusal:
                    raise QuotaExceededError(refusal)

                job['status'] = 'downloading'

                await state.connections.broadcast_job(
                    _job_users(job),
                    {
                        'song': song,
                        'progress': 0,
                        'message': '',
                        'status': 'downloading',
                    },
                )

                def progress(
                    pct: float, message: str, provider: Optional[str] = None
                ) -> None:
                    j = state.download_jobs.get(song_id)
                    if j:
                        j['progress'] = pct
                        j['message'] = message
                        if provider:
                            j['provider'] = provider
                    asyncio.run_coroutine_threadsafe(
                        state.connections.broadcast_job(
                            _job_users(j or {}),
                            {
                                'song': song,
                                'progress': pct,
                                'message': message,
                                'provider': provider
                                or (j or {}).get('provider', ''),
                                'status': 'downloading',
                            },
                        ),
                        loop,
                    )

                filename = await loop.run_in_executor(
                    DOWNLOAD_EXECUTOR,
                    lambda: state.downloader.download(
                        song, progress, subdir=subdir
                    ),
                )
                job['status'] = 'done'
                job['filename'] = filename
                job['progress'] = 100
                if filename:
                    notifications.emit('download_done', song_label(song))
                    await _record_finished_download(
                        song,
                        filename,
                        playlist_name=playlist_name,
                        spotify_playlist_id=spotify_playlist_id,
                        track_order=track_order,
                        refresh_playlists=refresh_playlists,
                        user_id=user_id,
                    )
                    others = _job_users(job) - (
                        {user_id} if user_id else set()
                    )
                    if others:
                        # The leader is recorded inside
                        # _record_finished_download; everyone else waiting
                        # on the shared job claims the same file too.
                        await asyncio.to_thread(
                            _note_download_owners, filename, others
                        )
                invalidate_library_paths_cache()
                await state.connections.broadcast_job(
                    _job_users(job),
                    {
                        'song': song,
                        'progress': 100,
                        'message': 'Done',
                        'status': 'done',
                        'filename': filename,
                    },
                )
            if delay_seconds > 0:
                await asyncio.sleep(delay_seconds)
    except Exception as exc:
        if isinstance(
            exc, (NoAudioMatchError, TrackTooLongError, QuotaExceededError)
        ):
            # An expected outcome, not a crash: no traceback in the log.
            logger.warning('{} ({})', exc, song_id)
            message = str(exc)
        else:
            logger.exception('Download failed for {}', song_id)
            message = f'Error: {exc}'
        # What each audio source did: the Failed tab's per-source view.
        sources = source_attempts(exc)
        job['status'] = 'error'
        job['message'] = message
        job['sources'] = sources
        if sources:
            # The badge names the last source tried, not the last one
            # that reported progress (slskd's "Trying next source").
            job['provider'] = sources[-1]['provider']
        saved = _pending_download(
            song,
            song_id,
            user_id=user_id,
            subdir=subdir,
            delay_seconds=delay_seconds,
            playlist_name=playlist_name,
            spotify_playlist_id=spotify_playlist_id,
            track_order=track_order,
        )
        saved.options['sources'] = sources
        await _remember_failed(job, saved, message)
        notifications.emit('download_failed', song_label(song), message)
        await state.connections.broadcast_job(
            _job_users(job),
            {
                'song': song,
                'progress': 0,
                'message': message,
                'status': 'error',
                'sources': sources,
                **({'provider': sources[-1]['provider']} if sources else {}),
            },
        )
        raise
    return filename


async def _record_finished_download(
    song: dict[str, Any],
    filename: str,
    *,
    playlist_name: Optional[str],
    spotify_playlist_id: Optional[str],
    track_order: int,
    refresh_playlists: bool,
    user_id: int = 0,
) -> None:
    """Register a downloaded file in the library stores (best effort)."""

    downloader = state.downloader
    if downloader is None:
        return

    def _record() -> set[str]:
        # Ownership first, and every step isolated: a hiccup in one
        # store (a locked sqlite under parallel downloads) must never
        # hide a finished download from the account that ordered it,
        # or from the library listing. Claiming is best-effort itself
        # and never raises.
        _note_download_owner(filename, user_id)
        try:
            affected = _register_download_playlists_on_disk(
                song,
                filename,
                playlist_name=playlist_name,
                spotify_playlist_id=spotify_playlist_id,
                track_order=track_order,
                user_id=user_id,
            )
        except Exception:
            logger.exception('Playlist bookkeeping failed for {}', filename)
            affected = set()
        _record_download_traffic(filename, user_id)
        download_dir = Path(downloader.download_dir)
        slskd_dir = slskd_dir_from_downloader(downloader)
        if state.navidrome_index is not None:
            cache_navidrome_song_id(
                state.settings,
                song,
                filename,
                state.navidrome_index,
                download_dir=download_dir,
                slskd_dir=slskd_dir,
            )
        if state.metadata_cache is not None:
            state.metadata_cache.refresh_stored_path(
                filename, download_dir=download_dir, slskd_dir=slskd_dir
            )
        merge_library_listing_file(library_context(), filename)
        if state.settings.get('cache_cover_art') and state.cover_cache:
            state.cover_cache.refresh_stored_path(
                filename, download_dir=download_dir, slskd_dir=slskd_dir
            )
        return affected

    try:
        affected = await asyncio.to_thread(_record)
    except Exception:
        logger.exception('Could not register {} in the library', filename)
        return
    schedule_music_video(song, filename)
    if refresh_playlists and affected:
        await _schedule_playlist_refresh_after_download(affected)


def _fetch_music_video(song: dict[str, Any], stored: str) -> Optional[str]:
    """Blocking body of :func:`schedule_music_video`; never raises."""

    downloader = state.downloader
    store = state.music_videos
    if downloader is None or store is None:
        return None
    try:
        ctx = library_context()
        full = locate_library_file(
            stored, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )
        if full is None:
            return None
        return music_video.fetch_for_track(
            song=song,
            stored=stored,
            full=full,
            downloader=downloader,
            store=store,
            settings=state.settings,
            stored_of=lambda path: library_stored_path(
                path, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
            ),
        )
    except Exception as exc:
        logger.warning('Could not save the music video of {}: {}', stored, exc)
        return None


def schedule_music_video(song: dict[str, Any], stored: str) -> bool:
    """With *Download music videos* on, queue the music video of the
    song just saved at *stored* (one at a time, apart from the download
    queue). Whether one was queued."""

    if not state.settings.get('download_music_videos') or not stored:
        return False
    if state.music_videos is None or 'replace' in song:
        return False
    music_video.executor().submit(_fetch_music_video, dict(song), stored)
    return True


@router.get('/api/music-video')
def get_music_video(
    request: Request, file: str = Query(...)
) -> dict[str, Any]:
    """The music video saved for the library song *file*: ``{video,
    url, crop}`` (``url`` streams it; ``crop`` is the picture's box when
    black bars are burnt into it, else ``null``), ``404`` when it has
    none. A video saved before its bars were measured is measured now."""

    store = state.music_videos
    ctx = library_context()
    if store is None or resolve_library_file(file, ctx) is None:
        raise HTTPException(status_code=404, detail='No music video')
    video = store.get(file)
    full = resolve_library_video(video, ctx) if video else None
    if full is None:
        raise HTTPException(status_code=404, detail='No music video')
    crop = store.crop(file)
    if not crop:
        crop = music_video.format_crop(music_video.detect_crop(full))
        store.set_crop(file, crop)
    return {
        'video': video,
        'url': '/api/music-video/file?' + urlencode({'file': file}),
        'crop': music_video.parse_crop(crop),
    }


@router.get('/api/music-video/file')
def stream_music_video(file: str = Query(...)) -> FileResponse:
    """The music video of the library song *file* (seekable)."""

    store = state.music_videos
    ctx = library_context()
    video = store.get(file) if store is not None else None
    full = resolve_library_video(video, ctx) if video else None
    if full is None or resolve_library_file(file, ctx) is None:
        raise HTTPException(status_code=404, detail='No music video')
    return FileResponse(
        full,
        media_type=mimetypes.guess_type(str(full))[0] or 'video/mp4',
    )


@router.post('/api/download/url')
async def download_endpoint(
    request: Request,
    url: str = Query(...),
    client_id: str = Query(''),
    client_hints: Optional[dict[str, Any]] = Body(None),
):
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    skip_owned = (
        isinstance(client_hints, dict)
        and client_hints.get('skip_if_in_library') is True
    )
    if not skip_owned:
        # Out of space: say so before resolving anything.
        await ensure_storage_quota(request)
    # Spotify/YouTube Music network calls: off the event loop, or every
    # other request and WebSocket stalls until they return.
    song = await asyncio.to_thread(
        _song_from_download_request, url, client_hints
    )
    if skip_owned:
        _wanted, owned = await asyncio.to_thread(_split_owned, request, [song])
        if owned:
            return {
                'status': ALREADY_IN_LIBRARY,
                'filename': owned[0]['filename'],
                'match': owned[0]['match'],
            }
        await ensure_storage_quota(request)
    # A retried track from a playlist carries its playlist in the hints,
    # so it lands in that playlist's folder and catalog.
    pl_ctx = await asyncio.to_thread(
        _playlist_context_from_hints, client_hints
    )
    logger.debug(
        'download/url: url={} body={} track_number={!r} year={!r} '
        'release_date={!r} playlist={!r}',
        url[:140],
        'json' if isinstance(client_hints, dict) else 'none',
        song.get('track_number'),
        song.get('year'),
        song.get('release_date'),
        pl_ctx.get('playlist_name'),
    )
    user_id = request_user_id(request)
    # Waiting until it has a download slot, like a batch's rows: a retry
    # lands in Waiting, not In progress (issue #678).
    song_id = _register_job(song, status='queued', user_id=user_id)
    await log_activity(
        request, 'download', song_label(song) or url[:200], {'url': url[:500]}
    )

    try:
        filename = await _run_download(
            song,
            song_id,
            subdir=pl_ctx.get('subdir'),
            playlist_name=pl_ctx.get('playlist_name'),
            spotify_playlist_id=pl_ctx.get('spotify_playlist_id'),
            track_order=int(pl_ctx.get('track_order') or 0),
            user_id=user_id,
        )
    except NoAudioMatchError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TrackTooLongError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except QuotaExceededError as exc:
        raise HTTPException(
            status_code=QUOTA_STATUS_CODE, detail=str(exc)
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return filename


def hidden_songs_for(name: str) -> HiddenSongs:
    """The songs the owner hid from playlist *name* (see
    :mod:`downtify.playlist_hidden`) - empty when none, or on error."""

    store = state.playlist_hidden
    if store is None or not name:
        return HiddenSongs()
    try:
        return store.songs(name)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not read the hidden songs of {!r}', name
        )
        return HiddenSongs()


def hidden_from_playlist(
    playlist_name: str, song: dict[str, Any], filename: str
) -> bool:
    """Whether the owner hid *song* (downloaded as *filename*) from
    playlist *playlist_name* - then it is never linked to it again."""

    hidden = hidden_songs_for(playlist_name)
    return hidden.hides_song(song) or hidden.hides_file(filename)


def _m3u_entries_for(
    songs: list[dict[str, Any]],
    resolved: dict[int, Optional[str]],
    hidden: HiddenSongs = HiddenSongs(),
) -> list[dict[str, Any]]:
    """Build M3U entries for the songs downloaded so far.

    Iterates ``songs`` in playlist order (not completion order, which
    varies with concurrency) and keeps only those with a filename in
    ``resolved``, so a partially-finished batch still produces a
    correctly-ordered file. Songs *hidden* from the playlist stay out
    of it even when downloaded again from its link.
    """
    entries: list[dict[str, Any]] = []
    for index, song in enumerate(songs):
        filename = resolved.get(index)
        if not filename:
            continue
        if hidden.hides_song(song) or hidden.hides_file(filename):
            continue
        entries.append({
            'filename': filename,
            'title': song.get('name') or '',
            'artist': ', '.join(song.get('artists') or []),
            'duration': song.get('duration') or 0,
        })
    return entries


async def _write_batch_m3u(
    songs: list[dict[str, Any]],
    resolved: dict[int, Optional[str]],
    playlist_name: str,
    playlist_subdir: str,
) -> Optional[Path]:
    entries = _m3u_entries_for(
        songs, resolved, hidden_songs_for(playlist_name)
    )
    if not entries:
        return None
    # When organize-by-artist/album is on, songs land in those folders
    # instead of the playlist subfolder, so the M3U must go to the legacy
    # Playlists/ directory (playlist_subdir=None) where relative paths
    # still resolve.
    organize = _organize_enabled()
    try:
        m3u_path, _kept = await asyncio.to_thread(
            m3u.write_m3u,
            state.downloader.download_dir,
            playlist_name,
            entries,
            playlist_subdir=None if organize else playlist_subdir,
            slskd_dir=slskd_dir_from_downloader(state.downloader),
        )
    except Exception:
        logger.exception('Failed to write M3U for {!r}', playlist_name)
        return None
    return m3u_path


def _download_playlist_cover_for_batch(
    source: str,
    playlist_id: str,
    m3u_path: Path,
    settings: dict[str, Any],
) -> Optional[Path]:
    """Save a downloaded playlist's cover art beside its M3U, when enabled
    (any service :func:`parse_playlist_url` knows, Deezer included). A
    cover that can't be saved is logged: the download itself succeeded."""

    try:
        return download_playlist_cover(source, playlist_id, m3u_path, settings)
    except Exception:
        logger.exception('Failed to save cover art for {}', m3u_path)
        return None


def _save_explicit_playlist_cover(
    cover_url: str, m3u_path: Path, settings: dict[str, Any]
) -> None:
    """Save *cover_url* beside *m3u_path*, when enabled.

    Counterpart to :func:`download_playlist_cover` for a batch that isn't
    backed by a real Spotify/YouTube Music playlist id (e.g. an artist's
    top songs) - the caller already knows the cover to use, so there's no
    playlist to re-fetch it from. Gated by the same
    ``download_cover_art_playlists`` setting.
    """

    if not settings.get('download_cover_art_playlists'):
        return
    try:
        save_playlist_cover(cover_url, m3u_path)
    except Exception:
        logger.exception('Failed to save cover art for {}', m3u_path)


async def _fetch_playlist_cover(
    target: Optional[tuple[str, str]],
    playlist_name: Optional[str],
    playlist_subdir: Optional[str],
    cover_url: Optional[str] = None,
) -> None:
    """Save the playlist's own cover art beside where its M3U will go.

    Resolving the M3U path without writing it (see ``m3u.m3u_path_for``)
    means the cover can land before the first track does. No-ops when
    the setting is off, or when the download didn't come from a
    playlist link (unless the caller passed an explicit ``cover_url``).
    """

    if (
        (target is None and not cover_url)
        or not playlist_name
        or state.downloader is None
    ):
        return
    # With organize-by-artist/album on, tracks are spread across those
    # folders and the M3U goes to the legacy Playlists/ directory — the
    # cover follows it, so both stay together.
    subdir = None if _organize_enabled() else playlist_subdir
    m3u_path = m3u.m3u_path_for(
        Path(state.downloader.download_dir),
        playlist_name,
        playlist_subdir=subdir,
    )
    if target is not None:
        await asyncio.to_thread(
            _download_playlist_cover_for_batch,
            *target,
            m3u_path,
            state.settings,
        )
    else:
        await asyncio.to_thread(
            _save_explicit_playlist_cover,
            cover_url,
            m3u_path,
            state.settings,
        )


async def _process_batch(
    songs: list[dict[str, Any]],
    job_ids: list[str],
    playlist_url: str,
    generate_m3u: bool,
    playlist_name: Optional[str] = None,
    *,
    batch_id: Optional[int] = None,
    cover_url: Optional[str] = None,
    user_id: int = 0,
    as_album: bool = False,
) -> None:
    # Resolve the playlist name up-front so all tracks land in a single,
    # per-playlist sub-folder. Loose batches (e.g. albums or unrelated
    # tracks) keep the legacy flat layout under download_dir. A caller
    # without a Spotify/YouTube Music/Deezer playlist_url (e.g. a CSV
    # library import) can instead pass playlist_name directly.
    playlist_subdir: Optional[str] = None
    spotify_playlist_id: Optional[str] = None
    spotify_track_count = 0
    target = parse_playlist_url(playlist_url) if playlist_url else None
    if target is not None:
        try:
            playlist_name, tracks = await asyncio.to_thread(
                fetch_playlist, *target
            )
            playlist_subdir = m3u.sanitize_playlist_name(playlist_name)
            if target[0] == SOURCE_SPOTIFY:
                spotify_playlist_id = target[1]
                spotify_track_count = len(tracks)
                # Fresh Spotify track list for the playlist batch reports.
                if state.playlist_spotify_cache is not None:
                    await asyncio.to_thread(
                        state.playlist_spotify_cache.store,
                        spotify_playlist_id,
                        playlist_name,
                        tracks,
                    )
        except Exception:
            logger.exception(
                'Failed to resolve playlist name for {}', playlist_url
            )
    elif playlist_name:
        playlist_subdir = m3u.sanitize_playlist_name(playlist_name)

    if batch_id is not None and playlist_name and state.playlist_batch_store:
        await asyncio.to_thread(
            state.playlist_batch_store.update_batch_name,
            batch_id,
            playlist_name,
        )
    if as_album and playlist_name:
        # In place: the queue's jobs hold these very dicts.
        as_playlist_album(songs, playlist_name, cover_url or '')

    # A per-song delay only makes sense when there's a "next" song to
    # wait for; skip it entirely for a lone track so a single download
    # never waits around for nothing.
    delay_seconds = (
        state.settings.get('download_delay_seconds', 0)
        if len(songs) > 1
        else 0
    )

    wants_m3u = bool(generate_m3u and playlist_subdir and playlist_name)
    if wants_m3u:
        # Before the first track, so the folder already looks like the
        # playlist while it fills up (and a media server scanning
        # mid-download finds the artwork).
        await _fetch_playlist_cover(
            target, playlist_name, playlist_subdir, cover_url
        )
    # Filename per song index, filled in as downloads land. The M3U is
    # rewritten from this after every completed download, so the playlist
    # grows as it downloads instead of appearing all at once at the end,
    # and one slow or hung track can't hold up what's already on disk.
    resolved: dict[int, Optional[str]] = {}
    m3u_lock = asyncio.Lock()

    def _order(index: int, song: dict[str, Any]) -> int:
        return int(song.get('downtify_track_order') or index)

    # One write for the whole batch, so a restart picks it back up.
    await _remember_pending([
        _pending_download(
            song,
            song_id,
            user_id=user_id,
            subdir=playlist_subdir,
            delay_seconds=delay_seconds,
            playlist_name=playlist_name,
            spotify_playlist_id=spotify_playlist_id,
            track_order=_order(index, song),
        )
        for index, (song, song_id) in enumerate(zip(songs, job_ids))
    ])

    async def _bounded(index: int, song: dict[str, Any], song_id: str) -> None:
        try:
            filename = await _run_download(
                song,
                song_id,
                subdir=playlist_subdir,
                delay_seconds=delay_seconds,
                playlist_name=playlist_name,
                spotify_playlist_id=spotify_playlist_id,
                track_order=_order(index, song),
                refresh_playlists=False,
                user_id=user_id,
                pending_saved=True,
            )
        except Exception:
            filename = None
        resolved[index] = filename
        if not (filename and wants_m3u):
            return
        # Serialized so concurrent downloads can't interleave writes to
        # the same file.
        async with m3u_lock:
            await _write_batch_m3u(
                songs, resolved, playlist_name, playlist_subdir
            )

    await asyncio.gather(
        *[
            _bounded(i, s, sid)
            for i, (s, sid) in enumerate(zip(songs, job_ids))
        ],
        return_exceptions=False,
    )

    if wants_m3u:
        await _write_batch_m3u(songs, resolved, playlist_name, playlist_subdir)

    await _finish_playlist_batch(
        songs,
        resolved,
        batch_id=batch_id,
        playlist_name=playlist_name,
        spotify_playlist_id=spotify_playlist_id,
        spotify_track_count=spotify_track_count,
        generate_m3u=generate_m3u,
    )


async def _finish_playlist_batch(
    songs: list[dict[str, Any]],
    resolved: dict[int, Optional[str]],
    *,
    batch_id: Optional[int],
    playlist_name: Optional[str],
    spotify_playlist_id: Optional[str],
    spotify_track_count: int,
    generate_m3u: bool,
) -> None:
    """Close a playlist batch: record its outcome, relink the playlist's
    on-disk tracks in the catalog and refresh its M3U/Navidrome playlist.

    A batch can cover only part of a Spotify playlist (e.g. downloading
    just the missing tracks), so the catalog is rebuilt from every track
    of the playlist already in the library before the refresh — otherwise
    the refreshed playlist would only contain this batch's tracks.
    """

    succeeded = sum(1 for filename in resolved.values() if filename)
    failed = len(songs) - succeeded
    if playlist_name:
        logger.info(
            'playlist batch: name={!r} downloaded={}/{} failed={}',
            playlist_name,
            succeeded,
            len(songs),
            failed,
        )
    if batch_id is not None and state.playlist_batch_store is not None:
        await asyncio.to_thread(
            state.playlist_batch_store.finish_batch,
            batch_id,
            succeeded,
            failed,
            status='complete' if failed == 0 else 'incomplete',
        )
    if not playlist_name or state.playlist_catalog is None:
        return
    if spotify_track_count and len(songs) < spotify_track_count:
        logger.info(
            'playlist batch: partial run {}/{} tracks for {!r}; rebuilding '
            'the catalog from the library before the playlist refresh',
            len(songs),
            spotify_track_count,
            playlist_name,
        )

    def _catalog_batch() -> None:
        catalog = state.playlist_catalog
        downloader = state.downloader
        if catalog is None or downloader is None:
            return
        download_dir = Path(downloader.download_dir)
        slskd_dir = slskd_dir_from_downloader(downloader)
        if spotify_playlist_id:
            catalog.ensure_playlist(
                playlist_name, spotify_id=spotify_playlist_id
            )
        for index, song in enumerate(songs):
            filename = resolved.get(index)
            full = (
                locate_library_file(filename, download_dir, slskd_dir)
                if filename
                else None
            )
            if full is None or hidden_from_playlist(
                playlist_name, song, filename
            ):
                continue
            catalog.upsert_track(
                playlist_name,
                song,
                filename,
                full,
                track_order=int(song.get('downtify_track_order') or index),
            )
        if spotify_playlist_id:
            linked = _rebuild_playlist_catalog_from_library(
                playlist_name, spotify_playlist_id
            )
            logger.info(
                'playlist batch: catalog has {} on-disk track(s) for {!r}',
                linked,
                playlist_name,
            )

    await asyncio.to_thread(_catalog_batch)

    do_m3u, do_navidrome = playlist_refresh_enabled(state.settings)
    if not generate_m3u:
        do_m3u = False
    if do_m3u or do_navidrome:
        await asyncio.to_thread(
            refresh_playlists_after_moves,
            {playlist_name},
            settings=state.settings,
            downloader=state.downloader,
            playlist_catalog=state.playlist_catalog,
            track_index=state.track_index,
            monitor_db=state.monitor_db,
            navidrome_index=state.navidrome_index,
            navidrome_scan=bool(
                _effective_navidrome_settings(state.settings).get(
                    'scan_after_download', True
                )
            ),
            playlist_spotify_cache=state.playlist_spotify_cache,
            cover_cache=state.cover_cache,
            metadata_cache=state.metadata_cache,
        )


def _rebuild_playlist_catalog_from_library(
    playlist_name: str,
    spotify_playlist_id: str,
    *,
    same_songs: bool = True,
) -> int:
    """Link every on-disk Spotify playlist track into the catalog (upsert).

    A track is found by its Spotify id (track index), the file name a
    download of it would have, or the playlist's own catalog rows. With
    *same_songs*, a track none of those find is also looked up as the
    same song anywhere in the library - the same ISRC, else the same
    lead artist, title and length (:mod:`downtify.library_songs`) - so a
    song the library already had (an older download under another name,
    a file in an existing music folder) joins the playlist instead of
    staying "missing" (issue #550). Returns the number of tracks linked.
    """

    if (
        state.playlist_catalog is None
        or state.downloader is None
        or state.track_index is None
    ):
        return 0
    sid = str(spotify_playlist_id or '').strip()
    if not sid:
        return 0
    try:
        resolved_name, tracks = _fetch_playlist_tracks(sid)
    except Exception:
        logger.opt(exception=True).warning(
            'playlist batch: catalog rebuild failed for {!r}',
            playlist_name,
        )
        return 0
    pl_name = str(resolved_name or playlist_name or '').strip()
    if not pl_name:
        return 0

    subdir = _playlist_subdir_for_name(pl_name)
    catalog_filenames = _catalog_filenames_for_playlist(pl_name, sid)
    dl_dir = Path(state.downloader.download_dir)
    slskd = slskd_dir_from_downloader(state.downloader)
    state.playlist_catalog.ensure_playlist(pl_name, spotify_id=sid)

    linked = 0
    # The library by song, read once and only when a track needs it.
    songs: list[Any] = []
    for index, track in enumerate(tracks):
        filename: Optional[str] = None
        full: Optional[Path] = None
        hit = resolve_existing_download(
            state.downloader,
            track,
            subdir=subdir,
            track_index=state.track_index,
        )
        if hit:
            filename = hit[0]
            full = locate_library_file(filename, dl_dir, slskd)
        else:
            tid = normalize_spotify_track_id(track)
            if tid and catalog_filenames:
                filename = str(catalog_filenames.get(tid) or '').strip()
                if filename:
                    full = locate_library_file(filename, dl_dir, slskd)
        if full is None and same_songs:
            if not songs:
                songs.append(_library_songs())
            filename, full = _same_song_file(track, songs[0])
        if (
            filename
            and full is not None
            and not hidden_from_playlist(pl_name, track, filename)
        ):
            state.playlist_catalog.upsert_track(
                pl_name, track, filename, full, track_order=index
            )
            linked += 1
    return linked


def _same_song_file(
    track: dict[str, Any], songs: Any
) -> tuple[Optional[str], Optional[Path]]:
    """``(stored path, file)`` of the library file holding *track* as the
    same song (see :func:`_rebuild_playlist_catalog_from_library`), also
    indexed under the track's Spotify id; ``(None, None)`` otherwise."""

    if songs is None:
        return None, None
    found = songs.find(track)
    if not found:
        return None, None
    full = resolve_library_file(found, library_context())
    if full is None:
        return None, None
    if state.track_index is not None and not state.track_index.lookup_song(
        track
    ):
        state.track_index.register_song(track, found, full_path=full)
    return found, full


def _playlist_subdir_for_name(playlist_name: str) -> str:
    return m3u.sanitize_playlist_name(playlist_name)


def _catalog_filenames_for_playlist(
    playlist_name: str,
    spotify_playlist_id: str,
) -> dict[str, str]:
    """Map Spotify track id to on-disk filename from the playlist catalog."""

    if state.playlist_catalog is None:
        return {}
    sid = str(spotify_playlist_id or '').strip()
    names: list[str] = []
    if str(playlist_name or '').strip():
        names.append(str(playlist_name).strip())
    for row in state.playlist_catalog.list_playlists_with_spotify_id():
        if sid and row['spotify_id'] != sid:
            continue
        name = str(row['name'] or '').strip()
        if name and name not in names:
            names.append(name)
    by_tid: dict[str, str] = {}
    for name in names:
        for row in state.playlist_catalog.list_tracks(name):
            tid = str(row.get('track_spotify_id') or '').strip()
            filename = str(row.get('filename') or '').strip()
            if tid and filename:
                by_tid[tid] = filename
    return by_tid


def _song_row_hint(song: dict[str, Any]) -> dict[str, Any]:
    return {
        'song_id': song.get('song_id'),
        'name': song.get('name') or '',
        'artists': list(song.get('artists') or []),
        'album_name': song.get('album_name') or '',
        'cover_url': song.get('cover_url') or '',
        'url': song.get('url') or '',
        'duration': song.get('duration') or 0,
    }


def _batch_scope(request: Optional[Request]) -> Optional[int]:
    """Whose batches *request* sees: ``None`` (everyone's) for an admin."""

    return None if request_is_admin(request) else request_user_id(request)


def _is_spotify_playlist_watch(watch: MonitoredPlaylist) -> bool:
    """Whether *watch* follows a Spotify playlist.

    A watch's ``spotify_id`` column holds whatever it follows: a YouTube
    Music playlist id, an artist's channel id or a podcast's id. Only a
    Spotify playlist's id may be looked up on Spotify (the playlist cache
    does that in the background); anything else only fills the log with
    "Spotify entity not found" errors.
    """

    return (
        watch.kind == KIND_PLAYLIST
        and watch.source == SOURCE_SPOTIFY
        and bool(str(watch.spotify_id or '').strip())
    )


def _known_spotify_playlist_sources(
    user_id: Optional[int] = None,
) -> dict[str, dict[str, Any]]:
    """Merge Spotify playlist ids from batch store, catalog, and monitor.

    With *user_id*: only their batches and playlists (monitor watches
    are the admin's). Without it: everything.
    """

    sources: dict[str, dict[str, Any]] = {}
    if state.playlist_batch_store is not None:
        for batch in state.playlist_batch_store.list_latest_batches(user_id):
            sid = str(batch['spotify_playlist_id'] or '').strip()
            if not sid:
                continue
            sources[sid] = {
                'playlist_name': batch['playlist_name'],
                'playlist_url': batch['playlist_url'],
                'expected_hint': int(batch.get('expected_count') or 0),
                'batch': batch,
            }
    if state.playlist_catalog is not None:
        owners: dict[str, int] = {}
        if user_id is not None and state.playlist_catalog is not None:
            try:
                owners = {
                    str(name or '').strip().casefold(): int(uid or 0)
                    for name, uid in state.playlist_catalog.playlist_owner_map().items()
                }
            except Exception:
                logger.opt(exception=True).debug(
                    'Could not read playlist owners'
                )
        for row in state.playlist_catalog.list_playlists_with_spotify_id():
            sid = str(row['spotify_id'] or '').strip()
            if not sid:
                continue
            if (
                user_id is not None
                and owners.get(str(row['name'] or '').strip().casefold(), 0)
                != user_id
            ):
                continue
            if sid not in sources:
                sources[sid] = {
                    'playlist_name': row['name'],
                    'playlist_url': f'https://open.spotify.com/playlist/{sid}',
                    'expected_hint': int(row.get('track_count') or 0),
                    'batch': None,
                }
            else:
                entry = sources[sid]
                if not entry.get('playlist_name'):
                    entry['playlist_name'] = row['name']
                if int(row.get('track_count') or 0) > int(
                    entry.get('expected_hint') or 0
                ):
                    entry['expected_hint'] = int(row['track_count'])
        monitor_by_name: dict[str, Any] = {}
        if state.monitor_db is not None and user_id is None:
            for pl in state.monitor_db.list_playlists():
                name = str(pl.name or '').strip()
                if name:
                    monitor_by_name[name] = pl
        batch_by_name: dict[str, dict[str, Any]] = {}
        if state.playlist_batch_store is not None:
            for batch in state.playlist_batch_store.list_latest_batches(
                user_id
            ):
                name = str(batch.get('playlist_name') or '').strip()
                if name:
                    batch_by_name[name] = batch
        for name in state.playlist_catalog.list_playlist_names():
            if (
                user_id is not None
                and owners.get(name.strip().casefold(), 0) != user_id
            ):
                continue
            sid = state.playlist_catalog.spotify_id_for_playlist(name) or ''
            if not sid:
                mon = monitor_by_name.get(name)
                if mon and _is_spotify_playlist_watch(mon):
                    sid = str(mon.spotify_id).strip()
                else:
                    batch = batch_by_name.get(name)
                    if batch:
                        sid = str(batch['spotify_playlist_id']).strip()
            if not sid or sid in sources:
                continue
            track_count = len(state.playlist_catalog.list_tracks(name))
            sources[sid] = {
                'playlist_name': name,
                'playlist_url': f'https://open.spotify.com/playlist/{sid}',
                'expected_hint': track_count,
                'batch': batch_by_name.get(name),
            }
    if state.monitor_db is not None and user_id is None:
        for pl in state.monitor_db.list_playlists():
            if not _is_spotify_playlist_watch(pl):
                continue
            sid = str(pl.spotify_id or '').strip()
            if not sid:
                continue
            if sid not in sources:
                sources[sid] = {
                    'playlist_name': pl.name,
                    'playlist_url': pl.url,
                    'expected_hint': int(pl.last_track_count or 0),
                    'batch': None,
                }
            else:
                entry = sources[sid]
                if pl.name and (
                    not entry.get('playlist_name')
                    or entry['playlist_name'] == sid
                ):
                    entry['playlist_name'] = pl.name
                if pl.url:
                    entry['playlist_url'] = pl.url
    return sources


def known_spotify_playlist_ids() -> list[str]:
    """Spotify playlist ids tracked by batches, catalog, and monitor."""

    return list(_known_spotify_playlist_sources().keys())


def _resolve_playlist_batch_status(
    *,
    missing_count: int,
    active_count: int,
    expected_count: int,
    batch: Optional[dict[str, Any]] = None,
) -> str:
    """Derive batch status from live counts (not stale DB status alone)."""

    if active_count > 0:
        return 'in_progress'
    if missing_count == 0 and expected_count > 0:
        if batch is not None and state.playlist_batch_store is not None:
            if batch.get('status') != 'complete':
                state.playlist_batch_store.mark_complete(batch['id'])
        return 'complete'
    if missing_count > 0:
        return 'incomplete'
    if batch is not None and batch.get('status') == 'complete':
        return 'complete'
    if batch is not None:
        return str(batch.get('status') or 'incomplete')
    return 'complete'


def _playlist_batch_summary(
    spotify_id: str,
    playlist_name: str,
    playlist_url: str,
    *,
    batch: Optional[dict[str, Any]] = None,
    expected_hint: int = 0,
    snapshot: Optional[LibrarySnapshot] = None,
) -> dict[str, Any]:
    """Counts from cached Spotify track list + library scan.

    *snapshot* (see :func:`_library_snapshot`) matches the tracks in
    memory instead of on disk.
    """

    active_count = active_queue_count_for_playlist(
        spotify_id, state.download_jobs
    )

    if state.playlist_catalog is not None:
        for row in state.playlist_catalog.list_playlists_with_spotify_id():
            if row['spotify_id'] != spotify_id:
                continue
            if not playlist_name or playlist_name == spotify_id:
                playlist_name = str(row['name'])
            break

    cached_name: Optional[str] = None
    cached_tracks: Optional[list[dict[str, Any]]] = None
    if state.playlist_spotify_cache is not None:
        hit = state.playlist_spotify_cache.get(spotify_id)
        if hit is not None:
            cached_name, cached_tracks = hit

    if cached_tracks is not None:
        if cached_name:
            playlist_name = cached_name
        cached_tracks = _without_hidden_songs(playlist_name, cached_tracks)
        expected_count = len(cached_tracks)
        downloaded_count = 0
        missing_count = expected_count
        if (
            cached_tracks
            and state.downloader is not None
            and state.track_index is not None
        ):
            subdir = _playlist_subdir_for_name(playlist_name)
            catalog_filenames = _catalog_filenames_for_playlist(
                playlist_name,
                spotify_id,
            )
            downloaded_count, missing_tracks = split_tracks_by_library(
                cached_tracks,
                downloader=state.downloader,
                track_index=state.track_index,
                subdir=subdir,
                catalog_filenames=catalog_filenames,
                snapshot=snapshot,
            )
            missing_count = len(missing_tracks)
        status = _resolve_playlist_batch_status(
            missing_count=missing_count,
            active_count=active_count,
            expected_count=expected_count,
            batch=batch,
        )
        if status == 'complete':
            missing_count = 0
        return {
            'batch_id': batch['id'] if batch else None,
            'spotify_playlist_id': spotify_id,
            'playlist_name': playlist_name,
            'playlist_url': playlist_url,
            'expected_count': expected_count,
            'downloaded_count': downloaded_count,
            'missing_count': missing_count,
            'missing_tracks': [],
            'active_in_queue': active_count,
            'status': status,
            'source': 'cache',
            'started_at': batch.get('started_at') if batch else None,
            'finished_at': batch.get('finished_at') if batch else None,
        }

    downloaded_count = 0
    if state.playlist_catalog is not None:
        for row in state.playlist_catalog.list_playlists_with_spotify_id():
            if row['spotify_id'] != spotify_id:
                continue
            downloaded_count = int(row.get('track_count') or 0)
            break
        if not downloaded_count and playlist_name:
            downloaded_count = len(
                state.playlist_catalog.list_tracks(playlist_name)
            )

    expected_count = max(int(expected_hint or 0), 0)
    if batch is not None:
        expected_count = max(
            expected_count, int(batch.get('expected_count') or 0)
        )

    status = 'in_progress' if active_count > 0 else 'pending'
    return {
        'batch_id': batch['id'] if batch else None,
        'spotify_playlist_id': spotify_id,
        'playlist_name': playlist_name,
        'playlist_url': playlist_url,
        'expected_count': expected_count,
        'downloaded_count': downloaded_count,
        'missing_count': 0,
        'missing_tracks': [],
        'active_in_queue': active_count,
        'status': status,
        'source': 'pending',
        'started_at': batch.get('started_at') if batch else None,
        'finished_at': batch.get('finished_at') if batch else None,
    }


def _without_hidden_songs(
    playlist_name: str, tracks: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """*tracks* (a playlist's source rows) minus the songs its owner hid
    from it: they neither count as expected nor as missing."""

    hidden = hidden_songs_for(playlist_name)
    if not hidden:
        return tracks
    return [track for track in tracks if not hidden.hides_song(track)]


def _playlist_completeness_report(
    spotify_id: str,
    playlist_name: str,
    playlist_url: str,
    *,
    batch: Optional[dict[str, Any]] = None,
    expected_hint: int = 0,
    include_missing_tracks: bool = True,
    refresh: bool = False,
    user_id: Optional[int] = None,
) -> dict[str, Any]:
    tracks: list[dict[str, Any]] = []
    try:
        fetched_name, tracks = _fetch_playlist_tracks(
            spotify_id, refresh=refresh
        )
        if fetched_name:
            playlist_name = fetched_name
    except Exception:
        logger.opt(exception=True).debug(
            'playlist batch: Spotify fetch failed for {}',
            spotify_id,
        )
    tracks = _without_hidden_songs(playlist_name, tracks)

    subdir = _playlist_subdir_for_name(playlist_name)
    catalog_filenames = _catalog_filenames_for_playlist(
        playlist_name,
        spotify_id,
    )
    owned: Optional[set[str]] = None
    if user_id is not None and state.track_owners is not None:
        owned = state.track_owners.owned_keys(user_id)
    downloaded_count, missing_tracks = split_tracks_by_library(
        tracks,
        downloader=state.downloader,
        track_index=state.track_index,
        subdir=subdir,
        catalog_filenames=catalog_filenames,
        owned_keys=owned,
    )
    expected_count = len(tracks) or int(expected_hint or 0)
    if batch is not None and not expected_count:
        expected_count = int(batch.get('expected_count') or 0)
    missing_count = len(missing_tracks)
    if not tracks and expected_count > downloaded_count:
        missing_count = expected_count - downloaded_count

    active_count = active_queue_count_for_playlist(
        spotify_id, state.download_jobs, user_id
    )

    status = _resolve_playlist_batch_status(
        missing_count=missing_count,
        active_count=active_count,
        expected_count=expected_count,
        batch=batch,
    )

    track_hints = (
        [_song_row_hint(t) for t in missing_tracks]
        if include_missing_tracks
        else []
    )

    return {
        'batch_id': batch['id'] if batch else None,
        'spotify_playlist_id': spotify_id,
        'playlist_name': playlist_name,
        'playlist_url': playlist_url,
        'expected_count': expected_count,
        'downloaded_count': downloaded_count,
        'missing_count': missing_count,
        'missing_tracks': track_hints,
        'active_in_queue': active_count,
        'status': status,
        'source': 'spotify',
        'started_at': batch.get('started_at') if batch else None,
        'finished_at': batch.get('finished_at') if batch else None,
    }


def _report_for_spotify_playlist(
    spotify_playlist_id: str,
    *,
    mode: str = 'estimate',
    include_missing_tracks: bool = True,
    refresh: bool = False,
    user_id: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    sid = str(spotify_playlist_id or '').strip()
    if not sid:
        return None
    meta = _known_spotify_playlist_sources(user_id).get(sid)
    if meta is None:
        return None
    batch = meta.get('batch')
    name = str(meta.get('playlist_name') or sid)
    url = str(
        meta.get('playlist_url') or f'https://open.spotify.com/playlist/{sid}'
    )
    hint = int(meta.get('expected_hint') or 0)
    if mode == 'spotify':
        return _playlist_completeness_report(
            sid,
            name,
            url,
            batch=batch if isinstance(batch, dict) else None,
            expected_hint=hint,
            include_missing_tracks=include_missing_tracks,
            refresh=refresh,
            user_id=user_id,
        )
    report = _playlist_batch_summary(
        sid,
        name,
        url,
        batch=batch if isinstance(batch, dict) else None,
        expected_hint=hint,
    )
    return report


def _library_snapshot() -> Optional[LibrarySnapshot]:
    """The track index and the listing's paths, read once, so a batch
    summary checks thousands of tracks without touching the disk.
    ``None`` until the listing snapshot exists (the summary then checks
    on disk, as before)."""

    if state.track_index is None:
        return None
    pairs = peek_cached_path_pairs(library_context())
    if pairs is None:
        return None
    try:
        track_files = state.track_index.filenames_by_spotify_id()
    except Exception:
        logger.opt(exception=True).debug('Could not read the track index')
        return None
    return LibrarySnapshot.build(track_files, [s for s, _r in pairs])


def _build_playlist_batch_reports(
    *,
    include_tracks: bool = False,
    user_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    if state.downloader is None or state.track_index is None:
        return []

    builder = (
        _playlist_completeness_report
        if include_tracks
        else _playlist_batch_summary
    )
    kwargs: dict[str, Any] = (
        {'user_id': user_id}
        if builder is _playlist_completeness_report
        else {'snapshot': _library_snapshot()}
    )
    reports: list[dict[str, Any]] = []
    for sid, meta in _known_spotify_playlist_sources(user_id).items():
        batch = meta.get('batch')
        reports.append(
            builder(
                sid,
                str(meta.get('playlist_name') or sid),
                str(
                    meta.get('playlist_url')
                    or f'https://open.spotify.com/playlist/{sid}'
                ),
                batch=batch if isinstance(batch, dict) else None,
                expected_hint=int(meta.get('expected_hint') or 0),
                **kwargs,
            )
        )
    reports.sort(
        key=lambda row: (
            row.get('status') != 'complete',
            row.get('playlist_name') or '',
        )
    )
    return reports


def collect_playlist_batch_sync_rows() -> list[dict[str, Any]]:
    """Playlist rows for startup batch registration."""

    rows: list[dict[str, Any]] = []
    for sid, meta in _known_spotify_playlist_sources().items():
        rows.append({
            'spotify_id': sid,
            'name': str(meta.get('playlist_name') or sid),
            'url': str(
                meta.get('playlist_url')
                or f'https://open.spotify.com/playlist/{sid}'
            ),
            'track_count': int(meta.get('expected_hint') or 0),
        })
    return rows


def _build_incomplete_playlist_reports(
    *,
    include_tracks: bool = False,
    user_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Playlists that still need work (missing tracks or active queue jobs)."""

    return [
        row
        for row in _build_playlist_batch_reports(
            include_tracks=include_tracks, user_id=user_id
        )
        if row['status'] != 'complete'
    ]


def _missing_tracks_for_playlist(
    spotify_playlist_id: str,
    *,
    user_id: Optional[int] = None,
) -> tuple[str, str, list[dict[str, Any]]]:
    if state.downloader is None or state.track_index is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    sid = str(spotify_playlist_id or '').strip()
    if not sid:
        raise HTTPException(
            status_code=400, detail='spotify_playlist_id required'
        )

    try:
        playlist_name, tracks = _fetch_playlist_tracks(sid)
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail='Failed to fetch playlist from Spotify'
        ) from exc
    # A song hidden from the playlist is never "missing" from it.
    tracks = _without_hidden_songs(playlist_name, tracks)

    subdir = _playlist_subdir_for_name(playlist_name)
    catalog_filenames = _catalog_filenames_for_playlist(
        playlist_name,
        sid,
    )
    owned: Optional[set[str]] = None
    if user_id is not None and state.track_owners is not None:
        owned = state.track_owners.owned_keys(user_id)
    _downloaded, missing = split_tracks_by_library(
        tracks,
        downloader=state.downloader,
        track_index=state.track_index,
        subdir=subdir,
        catalog_filenames=catalog_filenames,
        owned_keys=owned,
    )
    playlist_url = f'https://open.spotify.com/playlist/{sid}'
    return playlist_name, playlist_url, missing


async def _submit_playlist_batch(
    songs: list[dict[str, Any]],
    playlist_url: str,
    *,
    generate_m3u: bool,
    batch_id: Optional[int] = None,
    playlist_name: Optional[str] = None,
    cover_url: Optional[str] = None,
    user_id: int = 0,
    as_album: bool = False,
) -> dict[str, Any]:
    valid_songs: list[dict[str, Any]] = []
    job_ids: list[str] = []
    for song in songs:
        if not isinstance(song, dict):
            continue
        song_id = _register_job(song, status='queued', user_id=user_id)
        valid_songs.append(song)
        job_ids.append(song_id)

    if not valid_songs:
        raise HTTPException(status_code=400, detail='No valid songs in batch')

    # One frame for the whole batch. Per-row ``queued`` events made a
    # large playlist or CSV rebuild the queue once per track.
    await state.connections.broadcast({'type': 'queue_reload'})

    task = spawn_task(
        _process_batch(
            valid_songs,
            job_ids,
            playlist_url,
            generate_m3u,
            playlist_name,
            batch_id=batch_id,
            cover_url=cover_url,
            user_id=user_id,
            as_album=as_album,
        ),
        name='playlist-batch',
    )

    def _log_batch_failure(t: asyncio.Task) -> None:
        if t.cancelled():
            return
        exc = t.exception()
        if exc is not None:
            logger.opt(exception=exc).error('Batch processing crashed')

    task.add_done_callback(_log_batch_failure)
    return {'job_ids': job_ids, 'count': len(job_ids)}


@router.post('/api/download/batch')
async def download_batch_endpoint(request: Request) -> dict[str, Any]:
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail='Invalid JSON') from exc

    songs = payload.get('songs') or []
    if not isinstance(songs, list) or not songs:
        raise HTTPException(
            status_code=400, detail='songs must be a non-empty list'
        )
    owned: list[dict[str, Any]] = []
    if payload.get('skip_if_in_library') is True:
        songs, owned = await asyncio.to_thread(_split_owned, request, songs)
        if not songs:
            return {'job_ids': [], 'count': 0, ALREADY_IN_LIBRARY: owned}
    await ensure_storage_quota(request)
    playlist_url = str(payload.get('playlist_url') or '')
    generate_m3u = bool(payload.get('generate_m3u', True))
    # No real Spotify/YouTube Music playlist id backs this batch (e.g. an
    # artist's top songs) - the caller names the playlist and its cover
    # directly instead of us deriving them from playlist_url.
    playlist_name = str(payload.get('playlist_name') or '') or None
    cover_url = str(payload.get('cover_url') or '') or None
    # Save the playlist as one album (see album_artist.as_playlist_album).
    as_album = payload.get('as_album') is True
    first_song = next((s for s in songs if isinstance(s, dict)), {})
    await log_activity(
        request,
        'download',
        playlist_name
        or str(first_song.get('album_name') or '')
        or song_label(first_song),
        {'songs': len(songs), 'url': playlist_url[:500]},
    )

    # A Spotify playlist download is tracked as a playlist batch, so an
    # incomplete one can be finished later (see /api/playlists/incomplete).
    batch_id: Optional[int] = None
    target = parse_playlist_url(playlist_url) if playlist_url else None
    if (
        target is not None
        and target[0] == SOURCE_SPOTIFY
        and state.playlist_batch_store is not None
    ):
        first = next((s for s in songs if isinstance(s, dict)), {})
        batch_user_id = request_user_id(request)
        batch_id = await asyncio.to_thread(
            state.playlist_batch_store.start_batch,
            target[1],
            str(first.get('album_name') or '').strip() or target[1],
            playlist_url,
            len(songs),
            user_id=batch_user_id,
        )

    result = await _submit_playlist_batch(
        songs,
        playlist_url,
        generate_m3u=generate_m3u,
        batch_id=batch_id,
        playlist_name=playlist_name,
        cover_url=cover_url,
        user_id=request_user_id(request),
        as_album=as_album,
    )
    if payload.get('skip_if_in_library') is True:
        result[ALREADY_IN_LIBRARY] = owned
    return result


def _scope_csv_song_ids(songs: list[dict[str, Any]]) -> None:
    """Replace per-file ``csv:N`` ids with ids unique to this import.

    ``parse_library_csv`` numbers from zero on every call. Two imports
    would otherwise share ``csv:0`` and overwrite one ``download_jobs``
    entry. The token is only a queue key; it is not a Spotify track id.
    """
    token = uuid.uuid4().hex[:12]
    for index, song in enumerate(songs):
        song['song_id'] = f'csv:{token}:{index}'


@router.post('/api/download/csv')
async def download_csv_endpoint(request: Request) -> dict[str, Any]:
    """Import a library-export CSV (Soundiiz, TuneMyMusic, Exportify, ...).

    Body: ``{"csv": "<raw file text>", "playlist_name": "...",
    "generate_m3u": true}``. The CSV is read client-side and sent as
    plain text in the JSON body rather than as a multipart upload, to
    match every other endpoint here and avoid an extra dependency.

    Each row is resolved the same way a free-text search would be, via
    :func:`providers.find_match` inside :meth:`Downloader.download` -
    there is no Spotify/YouTube URL per row, only a title, artist, and
    album when the CSV has it.
    """
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    await ensure_storage_quota(request)

    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail='Invalid JSON') from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail='Invalid payload')

    csv_text = payload.get('csv')
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise HTTPException(
            status_code=400, detail='csv must be a non-empty string'
        )

    try:
        songs = await asyncio.to_thread(
            library_import.parse_library_csv, csv_text
        )
    except library_import.LibraryCsvError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    playlist_name = (
        str(payload.get('playlist_name') or '').strip() or 'Imported Library'
    )
    generate_m3u = bool(payload.get('generate_m3u', True))
    # Parser ids restart at csv:0 on every file. The queue is keyed by
    # song_id, so a second import would replace the first import's jobs
    # and the badge /queue tabs would count the longer file only.
    _scope_csv_song_ids(songs)

    user_id = request_user_id(request)
    job_ids: list[str] = []
    for song in songs:
        song_id = _register_job(song, status='queued', user_id=user_id)
        job_ids.append(song_id)

    # Same single reload as _submit_playlist_batch. The rows are already
    # in download_jobs; clients fetch them with GET /api/queue.
    await state.connections.broadcast({'type': 'queue_reload'})

    task = spawn_task(
        _process_batch(
            songs,
            job_ids,
            '',
            generate_m3u,
            playlist_name=playlist_name,
            user_id=user_id,
        ),
        name='csv-batch',
    )

    def _log_batch_failure(t: asyncio.Task) -> None:
        if t.cancelled():
            return
        exc = t.exception()
        if exc is not None:
            logger.opt(exception=exc).error('CSV batch processing crashed')

    task.add_done_callback(_log_batch_failure)
    return {
        'job_ids': job_ids,
        'count': len(job_ids),
        'playlist_name': playlist_name,
    }


def _songs_for_album_download(url: str) -> list[dict[str, Any]]:
    youtube_parsed = providers.parse_youtube_url(url)
    if youtube_parsed is None or youtube_parsed[0] != 'album':
        raise HTTPException(
            status_code=400,
            detail='Only YouTube Music album/browse URLs are supported here',
        )
    _, browse_id = youtube_parsed
    songs = providers.album_tracks_from_browse_id(browse_id)
    if not songs:
        raise HTTPException(
            status_code=404, detail='Album not found or has no tracks'
        )
    return songs


@router.post('/api/download/album')
async def download_album_endpoint(
    request: Request,
    url: str = Query(...),
    wait: bool = Query(True),
    skip_if_in_library: bool = Query(False),
) -> dict[str, Any]:
    """Download every track of a YouTube Music album/browse URL.

    Unlike ``POST /api/download/url`` (which only accepts a single video URL
    and therefore re-resolves catalog metadata independently, per track),
    this resolves the album's full tracklist once via
    :func:`providers.album_tracks_from_browse_id` and downloads each track
    using that shared, already-consistent metadata (track number, album
    name/artist, cover, year). This matters for compilations/"best of"
    albums, whose tracks would otherwise be re-matched one video at a time
    and can drift to their original, differently-tagged source album.

    Returns a mapping of ``song_id -> downloaded filename`` for every track
    that downloaded successfully (failed tracks are omitted, not raised).

    With ``wait=false`` it queues one job per track and answers at once:
    ``{album, album_artist, track_count, job_ids}``, progress then being
    ``GET /api/queue``'s. ``skip_if_in_library`` leaves out the tracks
    the library already has (issue #636): listed under
    ``already_in_library`` with ``wait=false``, mapped to their existing
    file otherwise.
    """
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    await ensure_storage_quota(request)

    songs = await asyncio.to_thread(_songs_for_album_download, url)
    first_song = songs[0] if songs else {}
    await log_activity(
        request,
        'download',
        str(first_song.get('album_name') or '') or url[:200],
        {'songs': len(songs), 'url': url[:500]},
    )
    total = len(songs)
    owned: list[dict[str, Any]] = []
    # ``is``: called directly (tests), the defaults are Query objects.
    skip = skip_if_in_library is True
    if skip:
        songs, owned = await asyncio.to_thread(_split_owned, request, songs)
    if wait is False:
        queued = (
            await _submit_playlist_batch(
                songs, '', generate_m3u=False, user_id=request_user_id(request)
            )
            if songs
            else {'job_ids': []}
        )
        return {
            'album': str(first_song.get('album_name') or ''),
            'album_artist': str(
                first_song.get('album_artist')
                or first_song.get('artist')
                or ''
            ),
            'track_count': total,
            'job_ids': queued['job_ids'],
            **({ALREADY_IN_LIBRARY: owned} if skip else {}),
        }
    # See _process_batch: only meaningful when there's a "next" track to
    # wait for, so a single-track album never waits around for nothing.
    delay_seconds = (
        state.settings.get('download_delay_seconds', 0)
        if len(songs) > 1
        else 0
    )

    user_id = request_user_id(request)

    async def _one(song: dict[str, Any]) -> tuple[str, Optional[str]]:
        song_id = str(song.get('song_id') or '')
        if not song_id:
            return '', None
        job_id = _register_job(song, status='downloading', user_id=user_id)
        try:
            filename = await _run_download(
                song, job_id, delay_seconds=delay_seconds, user_id=user_id
            )
        except Exception:
            logger.exception('Album track download failed for {}', song_id)
            return song_id, None
        return song_id, filename

    results = await asyncio.gather(*(_one(song) for song in songs))
    done = {
        song_id: filename
        for song_id, filename in results
        if song_id and filename
    }
    for item in owned:
        if item['song_id']:
            done[item['song_id']] = item['filename']
    return done


@router.post('/api/library/reconcile')
async def reconcile_library_endpoint() -> dict[str, Any]:
    """Detect moved files and refresh playlist M3U / Navidrome."""

    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    download_dir = Path(state.downloader.download_dir)

    def _run() -> dict[str, Any]:
        result = reconcile_and_refresh(
            download_dir,
            state.settings,
            state.downloader,
            track_index=state.track_index,
            playlist_catalog=state.playlist_catalog,
            monitor_db=state.monitor_db,
            navidrome_index=state.navidrome_index,
            refresh_playlists=True,
            playlist_spotify_cache=state.playlist_spotify_cache,
            cover_cache=state.cover_cache,
            metadata_cache=state.metadata_cache,
        )
        invalidate_library_paths_cache()
        if state.likes is not None:
            moved = remap_moved(state.likes, library_context())
            result['likes_updated'] = moved
            if moved:
                _sync_liked_playlist()
                _announce_likes()
        return result

    return await asyncio.to_thread(_run)


def _require_external_sync() -> ExternalSyncJob:
    if state.external_sync is None:
        raise HTTPException(
            status_code=503, detail='Extra-folder sync is not ready'
        )
    return state.external_sync


def broadcast_external_sync(status: dict[str, Any]) -> None:
    """Push extra-folder sync status from a worker thread."""

    loop = state.loop
    if loop is None:
        return
    asyncio.run_coroutine_threadsafe(
        state.connections.broadcast({
            'type': 'external_sync',
            'sync': status,
        }),
        loop,
    )


def _unmap_extra_roots(
    roots: list[Path], settings_for_dirs: dict[str, Any]
) -> dict[str, Any]:
    download_dir = (
        Path(state.downloader.download_dir)
        if state.downloader is not None
        else Path('/downloads')
    )
    slskd_dir = (
        slskd_dir_from_downloader(state.downloader)
        if state.downloader is not None
        else None
    )
    extra = extra_dirs_from_settings(
        settings_for_dirs, download_dir, slskd_dir
    )
    unmapped = 0
    folder_ids: list[str] = []
    for root in roots:
        info = unmap_extra_folder(
            root,
            download_dir=download_dir,
            slskd_dir=slskd_dir,
            extra_dirs=extra,
            cover_cache=state.cover_cache,
            metadata_cache=state.metadata_cache,
            playlist_catalog=state.playlist_catalog,
            track_index=state.track_index,
            likes=state.likes,
            navidrome_index=state.navidrome_index,
        )
        unmapped += int(info.get('unmapped') or 0)
        folder_ids.append(str(info.get('folder_id') or ''))
    return {'unmapped': unmapped, 'folder_ids': folder_ids}


def _unmap_removed_extra_folders(
    before: dict[str, Any], after: dict[str, Any]
) -> None:
    roots = folders_removed(before, after)
    if roots:
        _unmap_extra_roots(roots, before)


@router.post('/api/library/external/sync')
async def sync_external_library_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Start a background scan of extra library folders.

    Optional JSON body ``{folders: ["/path", ...]}`` is saved into
    settings first (absolute paths only). The request returns the job
    status immediately; poll ``GET /api/library/external/sync`` or listen
    for ``external_sync`` WebSocket frames for the last-finished log.
    """

    payload = await _json_object(request)
    if 'folders' in payload:
        previous = dict(state.settings)
        state.settings['external_library'] = effective_external_library({
            'external_library': {
                **state.settings.get('external_library', {}),
                'folders': payload.get('folders'),
            }
        })
        if state.settings_path is not None:
            _save_settings(state.settings_path, state.settings)
        invalidate_library_paths_cache()
        _unmap_removed_extra_folders(previous, state.settings)

    job = _require_external_sync()
    if not job.try_begin():
        raise HTTPException(
            status_code=409,
            detail='A folder sync is already running',
        )
    download_dir = (
        Path(state.downloader.download_dir)
        if state.downloader is not None
        else Path('/downloads')
    )
    snapshot = job.snapshot()
    broadcast_external_sync(snapshot)

    async def _run() -> None:
        await asyncio.to_thread(
            run_external_sync,
            job,
            ctx=library_context(),
            download_dir=download_dir,
            settings=state.settings,
            lang=_ui_language(),
            image_kinds=_artist_image_kinds_to_save(state.settings),
            lyrics_cache=state.lyrics_cache,
            cover_cache=state.cover_cache,
            on_update=broadcast_external_sync,
        )

    spawn_task(_run(), name='external-library-sync')
    return snapshot


@router.get('/api/library/external/sync')
def get_external_sync_endpoint() -> dict[str, Any]:
    """Running extra-folder sync, or the last finished log."""

    return _require_external_sync().snapshot()


@router.post('/api/library/external/unmap')
async def unmap_external_folder_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Stop mapping a folder: drop it from the library, keep the audio."""

    payload = await _json_object(request)
    raw = str(payload.get('folder') or '').strip()
    if not raw:
        raise HTTPException(status_code=400, detail='folder is required')
    root = Path(raw)
    previous = dict(state.settings)
    folders = [
        item
        for item in effective_external_library(state.settings)['folders']
        if Path(item) != root and str(item) != raw
    ]
    state.settings['external_library'] = effective_external_library({
        'external_library': {
            **state.settings.get('external_library', {}),
            'folders': folders,
        }
    })
    if state.settings_path is not None:
        _save_settings(state.settings_path, state.settings)
    result = _unmap_extra_roots([root], previous)
    normalize_lyrics_location(state.settings)
    bind_lrc_resolver()
    return {
        **result,
        'folders': list(effective_external_library(state.settings)['folders']),
    }


# ---------------------------------------------------------------------------
# Replacing a track's audio with a version picked by hand
# ---------------------------------------------------------------------------

_VIDEO_ID_RE = re.compile(r'^[A-Za-z0-9_-]{11}$')
# Files whose audio is being replaced right now.
_replacing: set[str] = set()


def _replaceable_track(file: str) -> tuple[Path, dict[str, Any]]:
    """A library file and its tags, or 404/400."""

    full = resolve_library_file(file, library_context())
    if full is None:
        raise HTTPException(status_code=404, detail='File not found')
    try:
        audio_replace.replacement_format(full)
    except audio_replace.ReplaceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return full, read_audio_metadata(full)


def _track_summary(file: str, entry: dict[str, Any]) -> dict[str, Any]:
    return {
        'file': file,
        'title': str(entry.get('title') or ''),
        'artist': str(entry.get('artist') or '').replace(';', ', '),
        'album': str(entry.get('album') or ''),
        'duration': round(float(entry.get('duration') or 0), 1),
    }


@router.get('/api/library/replace/candidates')
async def replace_candidates(
    file: str = Query(...), query: str = Query('')
) -> dict[str, Any]:
    """Versions of a library track to replace its audio with:
    ``{track, query, candidates}``. ``query`` defaults to "Artist -
    Title"; a YouTube or YouTube Music link is that one video, a
    SoundCloud track link that track (its ``video_id`` is the track URL).
    Each candidate is ``{video_id, title, artist, album, duration,
    duration_diff, thumbnail, source, url}``."""

    full, entry = await asyncio.to_thread(_replaceable_track, file)
    text = query.strip() or audio_replace.search_query(entry)
    try:
        found = await asyncio.to_thread(audio_replace.candidates, text)
    except audio_replace.ReplaceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    length = float(entry.get('duration') or 0)
    for row in found:
        row['duration_diff'] = (
            round(row['duration'] - length)
            if row['duration'] and length
            else None
        )
    return {
        'track': _track_summary(file, entry),
        'query': text,
        'candidates': found,
    }


def _hand_replaced_info(file: str) -> Optional[dict[str, Any]]:
    store = state.hand_replaced
    return store.get(file) if store is not None else None


def _mark_hand_replaced(file: str, source: str) -> None:
    if state.hand_replaced is None:
        return
    try:
        state.hand_replaced.mark(file, source)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not remember that {} was replaced by hand', file
        )


def _remember_replacement(
    file: str, full: Path, entry: dict[str, Any], new_source: str
) -> None:
    """*file*'s audio was just replaced with *new_source* (a video id, a
    SoundCloud track URL, ``''`` for an uploaded file): the upload it came
    from is rejected for its song, so no later download picks it again,
    and the new one is remembered as the file's source (best effort)."""

    sources = state.download_sources
    if sources is None:
        return
    summary = _track_summary(file, entry)
    song: dict[str, Any] = {
        'name': summary['title'],
        'artists': [
            a.strip() for a in summary['artist'].split(',') if a.strip()
        ],
        'isrc': str(entry.get('isrc') or ''),
    }
    if state.track_index is not None:
        try:
            song['spotify_id'] = (
                state.track_index.spotify_id_for_filename(file) or ''
            )
        except Exception:
            logger.opt(exception=True).debug('No Spotify id for {}', file)
    try:
        keys = set(download_sources.track_keys(song))
        earlier = sources.get(file)
        keys.update((earlier or {}).get('track_keys') or [])
        sources.reject_file_source(file, keys, keep=new_source)
        # Picking a rejected upload again by hand takes the rejection back.
        sources.allow(new_source, keys)
        sources.record(file, full, new_source, keys)
    except Exception:
        logger.opt(exception=True).warning(
            'Could not remember the replaced source of {}', file
        )


@router.get('/api/library/replace/protected')
async def hand_replaced_status(file: str = Query(...)) -> dict[str, Any]:
    """Whether downloads leave *file* alone because its audio was replaced
    by hand: ``{file, hand_replaced: {source, replaced_at} | null}``."""

    file = file.strip().replace('\\', '/')
    return {'file': file, 'hand_replaced': _hand_replaced_info(file)}


@router.delete('/api/library/replace/protected')
async def forget_hand_replaced(file: str = Query(...)) -> dict[str, Any]:
    """Let downloads overwrite a hand-replaced file again (with
    "Download again if the file exists" on): ``{file, forgotten}``."""

    file = file.strip().replace('\\', '/')
    if state.hand_replaced is None:
        raise HTTPException(status_code=500, detail='Library not ready')
    forgotten = await asyncio.to_thread(state.hand_replaced.forget, file)
    return {'file': file, 'forgotten': forgotten}


@router.post('/api/library/replace/upload')
async def replace_track_audio_from_file(
    request: Request, file: str = Query(...), name: str = Query(...)
) -> dict[str, Any]:
    """Replace a library track's audio with an audio file uploaded as the
    raw request body (``name`` is its file name, for its format):
    ``{file, duration_before, duration_after, converted,
    hand_replaced}``. Same format: used as it is; another: converted to
    the file's own. The file keeps its path and tags, and downloads
    leave it alone from then on."""

    file = file.strip().replace('\\', '/')
    try:
        fmt = audio_replace.upload_format(name)
    except audio_replace.ReplaceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    full, entry = await asyncio.to_thread(_replaceable_track, file)
    if file in _replacing:
        raise HTTPException(
            status_code=409, detail='This track is already being replaced'
        )
    _replacing.add(file)
    staged = audio_replace.upload_staging_path(full, fmt)
    try:
        size = 0
        with staged.open('wb') as handle:
            async for chunk in request.stream():
                size += len(chunk)
                if size > audio_replace.MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413, detail='The file is too large'
                    )
                handle.write(chunk)
        if not size:
            raise HTTPException(status_code=400, detail='The file is empty')
        try:
            old_key = content_key_for(full) or ''
        except Exception:
            old_key = ''
        bitrate = str(getattr(state.downloader, 'audio_bitrate', '') or '320')
        # A track gain like a new download's (downtify/replaygain.py).
        replaygain = bool(getattr(state.downloader, 'write_replaygain', False))
        try:
            result = await asyncio.to_thread(
                audio_replace.replace_from_file,
                full,
                staged,
                bitrate=bitrate,
                write_replaygain=replaygain,
            )
        except audio_replace.ReplaceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        staged.unlink(missing_ok=True)
        _replacing.discard(file)
    await asyncio.to_thread(_after_replacement, file, full, old_key)
    await asyncio.to_thread(_mark_hand_replaced, file, 'file')
    await asyncio.to_thread(_remember_replacement, file, full, entry, '')
    summary = _track_summary(file, entry)
    await log_activity(
        request,
        'audio_replaced',
        f'{summary["artist"]} - {summary["title"]}'.strip(' -'),
        {'file': file, 'upload': Path(name).name},
    )
    announce_library_changed()
    return {
        'file': file,
        **result,
        'hand_replaced': _hand_replaced_info(file),
    }


@router.post('/api/library/replace')
async def replace_track_audio(request: Request) -> dict[str, Any]:
    """Replace a library track's audio with a YouTube video:
    ``{file, video_id}`` -> ``{job_id, file}`` (``video_id`` may be a
    SoundCloud track URL instead). Runs as a queue job (the
    usual progress messages, ``song.song_id`` = ``job_id``); the file keeps
    its path, format and tags."""

    payload = await _json_object(request)
    file = str(payload.get('file') or '').strip().replace('\\', '/')
    video_id = str(payload.get('video_id') or '').strip()
    if not file:
        raise HTTPException(status_code=400, detail='file is required')
    soundcloud = providers.parse_soundcloud_url(video_id)
    if soundcloud is not None:
        video_id = soundcloud[1]
    elif not _VIDEO_ID_RE.fullmatch(video_id):
        raise HTTPException(status_code=400, detail='Unknown video')
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    full, entry = await asyncio.to_thread(_replaceable_track, file)
    if file in _replacing:
        raise HTTPException(
            status_code=409, detail='This track is already being replaced'
        )
    summary = _track_summary(file, entry)
    song = {
        'song_id': f'replace:{file}',
        'name': summary['title'] or full.stem,
        'artists': [
            a.strip() for a in summary['artist'].split(',') if a.strip()
        ],
        'album_name': summary['album'],
        'cover_url': f'/cover?file={quote(file)}',
        'duration': summary['duration'],
        'url': (
            video_id
            if soundcloud is not None
            else f'https://music.youtube.com/watch?v={video_id}'
        ),
        # Tells the queue this job replaces a file's audio: a retry
        # replaces again instead of downloading a new track.
        'replace': {'file': file, 'video_id': video_id},
    }
    job_id = _register_job(song, status='downloading')
    _replacing.add(file)
    await log_activity(
        request,
        'audio_replaced',
        f'{summary["artist"]} - {summary["title"]}'.strip(' -'),
        {'file': file, 'video_id': video_id},
    )
    spawn_task(
        _run_replacement(job_id, song, file, full, video_id, entry),
        name=f'replace-{video_id}',
    )
    return {'job_id': job_id, 'file': file}


async def _run_replacement(
    job_id: str,
    song: dict[str, Any],
    file: str,
    full: Path,
    video_id: str,
    entry: Optional[dict[str, Any]] = None,
) -> None:
    loop = state.loop or asyncio.get_running_loop()
    job = state.download_jobs[job_id]

    def progress(
        pct: float, message: str, provider: Optional[str] = None
    ) -> None:
        job.update(progress=pct, message=message, provider=provider or '')
        asyncio.run_coroutine_threadsafe(
            state.connections.broadcast({
                'song': song,
                'progress': pct,
                'message': message,
                'provider': provider or '',
                'status': 'downloading',
            }),
            loop,
        )

    sem = state.download_semaphore
    try:
        old_key = content_key_for(full) or ''
    except Exception:
        old_key = ''
    try:
        await state.connections.broadcast({
            'song': song,
            'progress': 0,
            'message': 'Replacing audio',
            'status': 'downloading',
        })
        async with sem if sem is not None else contextlib.nullcontext():
            if not await _queue_turn(job_id, job, song):
                _replacing.discard(file)
                return
            async with queue_pause.running():
                await loop.run_in_executor(
                    DOWNLOAD_EXECUTOR,
                    lambda: audio_replace.replace_audio(
                        state.downloader,
                        full,
                        video_id,
                        song=song,
                        progress_cb=progress,
                    ),
                )
    except Exception as exc:
        _replacing.discard(file)
        logger.opt(
            exception=not isinstance(exc, audio_replace.ReplaceError)
        ).warning('Replacing the audio of {} failed: {}', file, exc)
        message = f'Error: {exc}'
        job.update(status='error', message=message)
        await state.connections.broadcast({
            'song': song,
            'progress': 0,
            'message': message,
            'status': 'error',
        })
        return
    _replacing.discard(file)
    await asyncio.to_thread(_after_replacement, file, full, old_key)
    await asyncio.to_thread(
        _remember_replacement, file, full, entry or {}, video_id
    )
    await asyncio.to_thread(
        _mark_hand_replaced,
        file,
        'soundcloud'
        if providers.parse_soundcloud_url(video_id) is not None
        else 'youtube',
    )
    job.update(status='done', progress=100, filename=file, message='Replaced')
    await state.connections.broadcast({
        'song': song,
        'progress': 100,
        'message': 'Replaced',
        'status': 'done',
        'filename': file,
    })
    announce_library_changed()


def _after_replacement(file: str, full: Path, old_key: str = '') -> None:
    """The caches that describe the file by its contents catch up."""

    if state.metadata_cache is not None:
        try:
            state.metadata_cache.refresh(file, full)
        except Exception:
            logger.debug('Metadata cache refresh failed for {}', file)
    # The listing the Library reads, right away (see the function).
    try:
        refresh_library_listing_files(library_context(), [file])
    except Exception:
        logger.opt(exception=True).debug(
            'Library listing refresh failed for {}', file
        )
    if state.track_index is not None:
        spotify_id = state.track_index.spotify_id_for_filename(file)
        if spotify_id:
            state.track_index.register(spotify_id, file, full_path=full)
    if old_key and state.track_owners is not None:
        try:
            new_key = content_key_for(full) or ''
            if new_key:
                state.track_owners.rekey(old_key, new_key, file)
        except Exception:
            logger.opt(exception=True).debug(
                'Could not rekey owners for {}', file
            )
    invalidate_library_paths_cache(notify=False)


# ---------------------------------------------------------------------------
# Marking an album as a various-artists compilation by hand
# ---------------------------------------------------------------------------


def album_override_for(song: dict[str, Any]) -> dict[str, Any]:
    """What an admin set by hand for *song*'s album (see
    ``compilation.CompilationMarks``) - the downloader's
    ``album_override``."""

    marks = state.compilation_marks
    return marks.override_for(song) if marks is not None else {}


@router.post('/api/library/lyrics/offset')
async def shift_lyrics_endpoint(request: Request) -> dict[str, Any]:
    """Move a song's time-synced lyrics: ``{file, offset_ms}`` ->
    ``{file, offset_ms, changed, synced}`` (issue #663).

    ``offset_ms`` > 0 shows each line later, < 0 sooner. The ``.lrc``
    sidecar and synced lyrics in the file's tags are rewritten, so other
    players see the fix too. Any signed-in user may, as with editing tags
    (``PATCH /api/v1/tracks/metadata/batch``); songs hidden from them
    can't be found.
    """

    if not request_user_id(request):
        raise HTTPException(status_code=401, detail='Sign in required')
    payload = await _json_object(request)
    file = str(payload.get('file') or '').strip().replace('\\', '/')
    offset = payload.get('offset_ms')
    if (
        isinstance(offset, bool)
        or not isinstance(offset, int)
        or not offset
        or abs(offset) > lyrics.MAX_LYRICS_SHIFT_MS
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                'offset_ms must be a non-zero whole number of '
                f'milliseconds, at most {lyrics.MAX_LYRICS_SHIFT_MS}'
            ),
        )
    full = resolve_library_file(file, library_context()) if file else None
    visible = await asyncio.to_thread(
        filter_paths_for_request, [file], request
    )
    if full is None or not visible:
        raise HTTPException(status_code=404, detail='File not found')
    old_key = content_key_for(full) or ''
    try:
        changed = await asyncio.to_thread(
            lyrics.shift_track_lyrics, full, offset
        )
    except OSError as exc:
        logger.opt(exception=True).warning(
            'Could not shift lyrics of {}', file
        )
        raise HTTPException(
            status_code=409, detail='Could not rewrite the lyrics'
        ) from exc
    if not changed:
        raise HTTPException(
            status_code=404, detail='This song has no time-synced lyrics'
        )
    # Tags rewritten: the content key may change, and what is keyed by
    # it (owners, hidden rules) follows the file.
    new_key = content_key_for(full) or ''
    if old_key and new_key and new_key != old_key:
        rekey_file_owners(old_key, new_key, file)
    await asyncio.to_thread(_after_replacement, file, full)
    await log_activity(request, 'lyrics_offset', file, {'offset_ms': offset})
    synced = await asyncio.to_thread(lyrics.read_track_lyrics, full)
    return {
        'file': file,
        'offset_ms': offset,
        'changed': changed,
        'synced': synced['synced'],
    }


@router.post('/api/library/compilation')
async def set_album_compilation_endpoint(request: Request) -> dict[str, Any]:
    """Mark (``compilation: true``) or unmark an album as a various-artists
    compilation: ``{files, compilation}`` -> ``{album, album_artist,
    compilation, changed, failed}``. Rewrites only the album-artist tag and
    the compilation flag of every file, keeps them where they are, and
    remembers the album for its later downloads.

    Files already in the asked state are only re-read into the Library's
    listing (``changed`` is empty): the button is only offered from a
    listing that disagrees with the tags, so that listing is what's stale.
    """

    if state.compilation_marks is None:
        raise HTTPException(status_code=500, detail='Library not ready')
    payload = await _json_object(request)
    raw_files = payload.get('files')
    if not isinstance(raw_files, list) or not raw_files:
        raise HTTPException(status_code=400, detail='files is required')
    want = payload.get('compilation')
    if not isinstance(want, bool):
        raise HTTPException(
            status_code=400, detail='compilation must be true or false'
        )
    ctx = library_context()
    files: list[tuple[str, Path]] = []
    for raw in raw_files:
        file = str(raw or '').strip().replace('\\', '/')
        full = resolve_library_file(file, ctx) if file else None
        if full is None:
            raise HTTPException(
                status_code=404, detail=f'File not found: {file}'
            )
        files.append((file, full))
    # A rewrite can change a file's size, so its content key: whatever is
    # keyed by it (owners, hidden rules, provider) follows it below.
    old_keys = {file: content_key_for(full) or '' for file, full in files}

    try:
        result = await asyncio.to_thread(
            compilation.set_album_compilation,
            files,
            compilation=want,
            marks=state.compilation_marks,
        )
    except compilation.AlreadyInStateError as exc:
        for file, full in files:
            await asyncio.to_thread(_after_replacement, file, full)
        announce_library_changed()
        return {
            'album': exc.result.album,
            'album_artist': exc.result.album_artist,
            'compilation': exc.result.compilation,
            'changed': [],
            'failed': [],
        }
    except compilation.CompilationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    for file in result.changed:
        full = dict(files)[file]
        new_key = content_key_for(full) or ''
        if old_keys[file] and new_key and new_key != old_keys[file]:
            rekey_file_owners(old_keys[file], new_key, file)
        await asyncio.to_thread(_after_replacement, file, full)
    if result.changed:
        announce_library_changed()
    await log_activity(
        request,
        'album_compilation',
        f'{result.album_artist} - {result.album}'.strip(' -'),
        {
            'album': result.album,
            'compilation': result.compilation,
            'files': len(result.changed),
        },
    )
    return {
        'album': result.album,
        'album_artist': result.album_artist,
        'compilation': result.compilation,
        'changed': result.changed,
        'failed': result.failed,
    }


# ---------------------------------------------------------------------------
# Library upgrade (scan an existing library, then repair it)
# ---------------------------------------------------------------------------


def _require_upgrade_runner() -> library_upgrade.LibraryUpgradeRunner:
    if state.upgrade_runner is None:
        raise HTTPException(
            status_code=500, detail='Library upgrade not ready'
        )
    return state.upgrade_runner


def _upgrade_options(
    payload: dict[str, Any],
) -> library_upgrade.UpgradeOptions:
    """Request body over the saved defaults."""

    saved = state.settings.get('library_upgrade') or {}
    merged = {**saved, **(payload or {})}
    return library_upgrade.options_from(merged)


def broadcast_upgrade_progress(status: dict[str, Any]) -> None:
    """Push upgrade progress to connected clients from the worker thread."""

    loop = state.loop
    if loop is None:
        return
    asyncio.run_coroutine_threadsafe(
        state.connections.broadcast({
            'type': 'library_upgrade',
            'upgrade': status,
        }),
        loop,
    )


def _upgrade_payload(
    runner: library_upgrade.LibraryUpgradeRunner,
) -> dict[str, Any]:
    payload = runner.status()
    payload['categories'] = list(library_upgrade.CATEGORIES)
    payload['artwork_sources'] = list(cover_sources.ARTWORK_SOURCES)
    payload['deemix_available'] = bool(
        (state.settings.get('deemix') or {}).get('enabled')
    )
    return payload


@router.get('/api/library/upgrade')
def library_upgrade_status() -> dict[str, Any]:
    """The current (or last) upgrade run, its queue counts and scan totals."""

    return _upgrade_payload(_require_upgrade_runner())


@router.get('/api/library/upgrade/jobs')
def library_upgrade_jobs(
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
) -> list[dict[str, Any]]:
    """Tracks in the current run, newest activity first."""

    runner = _require_upgrade_runner()
    run = runner.db.latest_run()
    if run is None:
        return []
    return runner.db.jobs(int(run['id']), status=status, limit=limit)


@router.post('/api/library/upgrade/scan')
async def library_upgrade_scan(
    payload: dict[str, Any] = Body(default={}),
) -> dict[str, Any]:
    """Look at every library track and report what is behind.

    Nothing is written: the scan fills a queue the client then confirms
    with ``/api/library/upgrade/start``.
    """

    runner = _require_upgrade_runner()
    try:
        return runner.start_scan(_upgrade_options(payload))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post('/api/library/upgrade/start')
async def library_upgrade_start(
    payload: dict[str, Any] = Body(default={}),
) -> dict[str, Any]:
    """Begin upgrading the scanned tracks, for the chosen categories."""

    runner = _require_upgrade_runner()
    categories = library_upgrade.normalize_categories(
        (payload or {}).get('categories')
    )
    try:
        return runner.start(categories)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post('/api/library/upgrade/pause')
async def library_upgrade_pause() -> dict[str, Any]:
    """Stop after the track being worked on; the queue is kept."""

    return _require_upgrade_runner().pause()


@router.post('/api/library/upgrade/resume')
async def library_upgrade_resume() -> dict[str, Any]:
    runner = _require_upgrade_runner()
    try:
        return runner.resume()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post('/api/library/upgrade/cancel')
async def library_upgrade_cancel() -> dict[str, Any]:
    """Drop the rest of the queue. Finished tracks stay upgraded."""

    return _require_upgrade_runner().cancel()


async def _schedule_playlist_refresh_after_delete(
    playlist_names: set[str],
) -> None:
    if not playlist_names or state.downloader is None:
        return
    if state.playlist_catalog is None:
        return

    async def _run() -> None:
        logger.info(
            'Library delete: scheduling M3U/Navidrome refresh for {}',
            ', '.join(sorted(playlist_names)[:8])
            + ('; ...' if len(playlist_names) > 8 else ''),
        )
        try:
            await asyncio.to_thread(
                refresh_playlists_after_moves,
                playlist_names,
                settings=state.settings,
                downloader=state.downloader,
                playlist_catalog=state.playlist_catalog,
                track_index=state.track_index,
                monitor_db=state.monitor_db,
                navidrome_index=state.navidrome_index,
                playlist_spotify_cache=state.playlist_spotify_cache,
                cover_cache=state.cover_cache,
                metadata_cache=state.metadata_cache,
            )
        except Exception:
            logger.exception(
                'library delete: background playlist refresh failed for {}',
                ', '.join(sorted(playlist_names)[:5]),
            )

    spawn_task(_run(), name='playlist-refresh-after-delete')


@router.get('/api/library/summary')
def library_summary(request: Request) -> dict[str, Any]:
    """Home-page library stats and a short recent-album shelf.

    Avoids sending every ``GET /tracks`` row to the browser when the
    page only shows counts and a handful of albums. A user's counts leave
    out what an admin hid from users.
    """

    return library_home_summary(
        library_context(), allowed_keys=allowed_entry_keys(request)
    )


@router.get('/api/library/albums')
def library_albums(request: Request) -> list[dict[str, Any]]:
    """Album tiles for the Library page, without every track row."""

    return library_album_index(
        library_context(),
        allowed_keys=allowed_entry_keys(request),
        hidden=admin_hidden_rules(request),
    )


@router.get('/api/library/artists')
def library_artists(request: Request) -> list[dict[str, Any]]:
    """Artist tiles for the Library page and Discover's library payload."""

    liked: set[str] = set()
    if state.likes is not None:
        liked = {
            str(path or '').replace('\\', '/')
            for path in state.likes.paths(likes_scope(request))
        }
    return library_artist_index(
        library_context(),
        liked,
        allowed_keys=allowed_entry_keys(request),
        hidden=admin_hidden_rules(request),
    )


#: Most items one visibility request may carry.
MAX_VISIBILITY_ITEMS = 2000


def _visibility_store() -> LibraryVisibility:
    store = state.library_visibility
    if store is None:
        raise HTTPException(
            status_code=503, detail='Library visibility is not ready'
        )
    return store


def _hidden_paths(rules: HiddenRules) -> set[str]:
    """Paths of the library rows *rules* hide from users right now."""

    return {
        str(entry.get('file') or '').replace('\\', '/')
        for entry in listing_for_request(library_context())
        if rules.hides(entry)
    }


def _apply_visibility_item(
    store: LibraryVisibility,
    action: str,
    item: dict[str, Any],
    by_path: dict[str, dict[str, Any]],
) -> str:
    """Hide or show one item. Its label when the rules changed, else ``''``."""

    kind = str(item.get('kind') or '')
    hide = action == 'hide'
    if kind == library_visibility.KIND_TRACK:
        file = str(item.get('file') or '').strip().replace('\\', '/')
        entry = by_path.get(file)
        title = (
            str(entry.get('title') or entry.get('name') or file)
            if entry
            else file
        )
        artist = str(entry.get('artist') or '') if entry else ''
        label = f'{artist} - {title}' if artist else title
        if not hide:
            key = (
                entry_content_key(entry)
                if entry
                else str(item.get('key') or '')
            )
            changed = store.show(kind, key) if key else False
            return (
                label if store.show_track_by_path(file) > 0 or changed else ''
            )
        if entry is None:
            raise HTTPException(status_code=404, detail='No such track')
        added = store.hide(
            kind,
            entry_content_key(entry),
            label=label,
            detail=str(entry.get('album') or ''),
            path=file,
        )
        return label if added else ''
    if kind == library_visibility.KIND_ALBUM:
        artist = str(item.get('artist') or '').strip()
        title = str(item.get('title') or '').strip()
        if not title:
            raise HTTPException(status_code=400, detail='Album needs a title')
        key = library_visibility.album_key(artist, title)
        if hide:
            changed = store.hide(kind, key, label=title, detail=artist)
        else:
            changed = store.show(kind, key)
        return title if changed else ''
    if kind == library_visibility.KIND_ARTIST:
        name = str(item.get('name') or '').strip()
        if not name:
            raise HTTPException(status_code=400, detail='Artist needs a name')
        key = library_visibility.artist_key(name)
        if hide:
            changed = store.hide(kind, key, label=name)
        else:
            changed = store.show(kind, key)
        return name if changed else ''
    raise HTTPException(status_code=400, detail='Unknown item kind')


@router.get('/api/library/visibility')
def library_visibility_list() -> dict[str, list[dict[str, Any]]]:
    """What admins hid from users: ``{tracks, albums, artists}``."""

    return _visibility_store().items()


@router.post('/api/library/visibility')
async def library_visibility_update(request: Request) -> dict[str, Any]:
    """Hide songs, albums or artists from users (or show them again).

    Body: ``{"action": "hide"|"show", "items": [...]}`` where an item is
    ``{"kind": "track", "file": <library path>}``, ``{"kind": "album",
    "artist", "title"}`` or ``{"kind": "artist", "name"}``. Admins keep
    seeing everything either way.
    """

    payload = await _json_object(request)
    action = str(payload.get('action') or '')
    items = payload.get('items')
    if action not in {'hide', 'show'} or not isinstance(items, list):
        raise HTTPException(
            status_code=400, detail='Needs an action and a list of items'
        )
    if len(items) > MAX_VISIBILITY_ITEMS:
        raise HTTPException(status_code=413, detail='Too many items')
    store = _visibility_store()
    result = await asyncio.to_thread(_update_visibility, store, action, items)
    labels = result.pop('labels')
    if labels:
        shown = ', '.join(labels[:3]) + (' …' if len(labels) > 3 else '')
        await log_activity(
            request,
            'library_hidden' if action == 'hide' else 'library_shown',
            shown,
            {'count': len(labels)},
        )
    return result


def _update_visibility(
    store: LibraryVisibility, action: str, items: list[Any]
) -> dict[str, Any]:
    entries = listing_for_request(library_context())
    by_path = {
        str(entry.get('file') or '').replace('\\', '/'): entry
        for entry in entries
    }
    before = _hidden_paths(store.rules())
    labels: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        label = _apply_visibility_item(store, action, item, by_path)
        if label:
            labels.append(label)
    changed = len(labels)
    if changed:
        # Users' apps learn from the sync feed: poke every row whose
        # visibility flipped so the next sync drops or restores it.
        after = _hidden_paths(store.rules())
        if state.library_sync is not None:
            for path in before ^ after:
                try:
                    state.library_sync.touch(path)
                except Exception:
                    logger.opt(exception=True).debug(
                        'Could not poke the sync feed for {}', path
                    )
        announce_library_changed()
    return {'changed': changed, 'labels': labels, **store.items()}


@router.post('/api/library/lookup')
async def library_lookup(request: Request) -> Any:
    """Library rows for search/link songs that are already downloaded.

    With ``detailed: true``: ``{matches: [{input_index, id?, match, row}]}``,
    one per requested song the library has, matched by catalog id first,
    then by song key (see :mod:`downtify.library_match`).
    """

    payload = await _json_object(request)
    songs = payload.get('songs')
    if not isinstance(songs, list):
        songs = []
    if payload.get('detailed') is True:
        return await asyncio.to_thread(
            _lookup_detailed, request, songs[:LOOKUP_SONG_MAX]
        )
    return lookup_library_songs(
        library_context(), songs, allowed_keys=allowed_entry_keys(request)
    )


def _library_matcher(request: Request, songs: list[Any]) -> LibraryMatcher:
    return build_matcher(
        library_context(),
        allowed_keys=allowed_entry_keys(request),
        track_index=state.track_index,
        download_sources=state.download_sources,
        sources=request_sources(songs),
    )


def _lookup_detailed(request: Request, songs: list[Any]) -> dict[str, Any]:
    matcher = _library_matcher(request, songs)
    matches: list[dict[str, Any]] = []
    for index, raw in enumerate(songs):
        hit = matcher.match(raw)
        if hit is None:
            continue
        row, how = hit
        item: dict[str, Any] = {'input_index': index, 'match': how, 'row': row}
        if raw.get('id') is not None:
            item['id'] = raw['id']
        matches.append(item)
    return {'matches': matches}


def _split_owned(
    request: Request, songs: list[Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """*songs* the library doesn't have yet, and an ``already_in_library``
    report for each it has: ``{input_index, song_id, filename, match}``
    (``skip_if_in_library``, issue #636)."""

    matcher = _library_matcher(request, songs)
    wanted: list[dict[str, Any]] = []
    owned: list[dict[str, Any]] = []
    for index, song in enumerate(songs):
        if not isinstance(song, dict):
            continue
        hit = matcher.match(song)
        if hit is None:
            wanted.append(song)
            continue
        row, how = hit
        owned.append({
            'input_index': index,
            'song_id': str(song.get('song_id') or ''),
            'filename': str(row.get('file') or ''),
            'match': how,
        })
    return wanted, owned


@router.post('/api/library/playlists')
async def create_library_playlist_endpoint(request: Request) -> dict[str, Any]:
    """Create an empty playlist the user can edit in the Library."""

    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    ctx = library_context()
    try:
        result = await asyncio.to_thread(
            create_manual_playlist,
            ctx,
            name,
            state.manual_playlist_owners,
            request_user_id(request),
            state.playlist_shares,
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    invalidate_library_paths_cache()
    return result


@router.put('/api/library/playlists/cover')
async def upload_library_playlist_cover_endpoint(
    request: Request, name: str = Query(...)
) -> dict[str, Any]:
    """Set a manual playlist's own cover (owner or admin only)."""

    entry = require_playlist_visible(name, request, manage=True)
    if not entry.get('manual'):
        raise HTTPException(
            status_code=403,
            detail='Only a Library playlist can change its cover',
        )
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MAX_PLAYLIST_COVER_BYTES:
            raise HTTPException(
                status_code=413, detail='Cover image is too large'
            )
    content_type = request.headers.get('content-type', '').split(';', 1)[0]
    try:
        await asyncio.to_thread(
            save_manual_playlist_cover,
            library_context(),
            str(entry.get('name') or name),
            bytes(data),
            content_type.lower(),
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    await announce_playlists_changed()
    return {'ok': True}


@router.delete('/api/library/playlists/cover')
async def remove_library_playlist_cover_endpoint(
    request: Request, name: str = Query(...)
) -> dict[str, Any]:
    """Remove a manual playlist's own cover (owner or admin only)."""

    entry = require_playlist_visible(name, request, manage=True)
    if not entry.get('manual'):
        raise HTTPException(
            status_code=403,
            detail='Only a Library playlist can change its cover',
        )
    try:
        await asyncio.to_thread(
            remove_manual_playlist_cover,
            library_context(),
            str(entry.get('name') or name),
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    await announce_playlists_changed()
    return {'ok': True}


@router.get('/api/library/playlists/external')
async def external_playlist_candidates(request: Request) -> dict[str, Any]:
    user_id = request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    store = state.external_playlist_imports
    if store is None:
        raise HTTPException(status_code=503, detail='Starting up')
    candidates, warnings, truncated = await asyncio.to_thread(
        discover_external_playlists, library_context()
    )
    imported = await asyncio.to_thread(store.imported, user_id)
    rows = []
    for candidate in candidates:
        files = filter_paths_for_request(list(candidate.files), request)
        if not files and candidate.files and not request_is_admin(request):
            continue
        rows.append({
            'source_id': candidate.source_id,
            'revision': candidate.revision,
            'name': candidate.name,
            'folder': candidate.folder,
            'files': files,
            'count': len(files),
            'missing': candidate.missing + len(candidate.files) - len(files),
            'duplicates': candidate.duplicates,
            'imported_name': imported.get(candidate.source_id, ''),
        })
    return {'playlists': rows, 'warnings': warnings, 'truncated': truncated}


@router.post('/api/library/playlists/external')
async def import_external_playlists_endpoint(
    request: Request,
) -> dict[str, Any]:
    user_id = request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    payload = await _json_object(request)
    selected = payload.get('selected')
    if (
        not isinstance(selected, list)
        or not 1 <= len(selected) <= 50
        or not all(isinstance(item, dict) for item in selected)
    ):
        raise HTTPException(
            status_code=400, detail='Choose between 1 and 50 playlists'
        )
    store = state.external_playlist_imports
    if store is None:
        raise HTTPException(status_code=503, detail='Starting up')
    ctx = library_context()
    candidates, _, _ = await asyncio.to_thread(
        discover_external_playlists, ctx
    )
    by_id = {item.source_id: item for item in candidates}
    results = []
    for wanted in selected:
        candidate = by_id.get(str(wanted.get('source_id') or ''))
        if candidate is None or wanted.get('revision') != candidate.revision:
            results.append({
                'source_id': wanted.get('source_id'),
                'status': 'changed',
                'detail': 'Refresh the preview before importing',
            })
            continue
        files = filter_paths_for_request(list(candidate.files), request)
        if not files:
            results.append({
                'source_id': candidate.source_id,
                'status': 'unavailable',
                'detail': 'No accessible tracks found',
            })
            continue
        try:
            result = await asyncio.to_thread(
                store.import_snapshot, ctx, user_id, candidate, files
            )
            results.append(result)
        except (ManualPlaylistError, OSError):
            results.append({
                'source_id': candidate.source_id,
                'status': 'error',
                'detail': 'Playlist could not be imported',
            })
    invalidate_library_paths_cache()
    await announce_playlists_changed()
    return {'results': results}


@router.get('/api/library/loudness')
async def track_loudness(
    request: Request, file: str = Query(..., min_length=1)
) -> dict[str, Any]:
    if not request_user_id(request) and not request_is_admin(request):
        raise HTTPException(status_code=401, detail='Sign in required')
    if not filter_paths_for_request([file], request):
        raise HTTPException(status_code=404, detail='Track not found')
    full = resolve_library_file(file, library_context())
    if full is None:
        raise HTTPException(status_code=404, detail='Track not found')
    runner = state.loudness_analyzer
    if runner is None:
        return {'state': 'unavailable', 'gain_db': 0.0}
    profile = await asyncio.to_thread(runner.info, file, full)
    return profile or {'state': 'unanalysed', 'gain_db': 0.0}


@router.get('/api/library/loudness/status')
async def loudness_status(request: Request) -> dict[str, Any]:
    if not request_is_admin(request):
        raise HTTPException(status_code=403, detail='This needs an admin')
    if state.loudness_analyzer is None:
        raise HTTPException(status_code=503, detail='Starting up')
    return await asyncio.to_thread(state.loudness_analyzer.status)


@router.post('/api/library/loudness/{action}')
async def control_loudness(request: Request, action: str) -> dict[str, Any]:
    if not request_is_admin(request):
        raise HTTPException(status_code=403, detail='This needs an admin')
    runner = state.loudness_analyzer
    if runner is None:
        raise HTTPException(status_code=503, detail='Starting up')
    try:
        if action == 'start':
            entries = await asyncio.to_thread(entries_for_request, request)
            await asyncio.to_thread(
                runner.start, [entry['file'] for entry in entries]
            )
        elif action == 'pause':
            runner.pause()
        elif action == 'resume':
            runner.resume()
        else:
            raise HTTPException(status_code=404, detail='Unknown action')
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return await asyncio.to_thread(runner.status)


@router.post('/api/library/playlists/tracks')
async def edit_library_playlist_tracks_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Add or remove library files on a manual playlist: its owner's (or
    an admin's) to change, and its editors' - songs only: the source
    artwork (``source_playlist_url``) stays with the owner."""

    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    entry = require_playlist_visible(name, request)
    mine = bool(entry.get('mine', True))
    source_url = str(payload.get('source_playlist_url') or '').strip()
    if not mine and (not entry.get('can_edit_tracks') or source_url):
        raise HTTPException(
            status_code=403,
            detail='Only the owner can change this playlist',
        )
    cover_target = parse_playlist_url(source_url) if source_url else None
    if source_url and cover_target is None:
        raise HTTPException(
            status_code=400, detail='Invalid playlist source URL'
        )
    add = payload.get('add') if isinstance(payload.get('add'), list) else []
    remove = (
        payload.get('remove')
        if isinstance(payload.get('remove'), list)
        else []
    )
    remove_entries = _playlist_entry_refs(payload.get('remove_entries'))
    ctx = library_context()
    # Only songs they can see: one an admin hid is as good as missing.
    added = [path for path in (str(item).strip() for item in add) if path]
    if added:
        allowed = set(
            await asyncio.to_thread(filter_paths_for_request, added, request)
        )
        for path in added:
            if path not in allowed:
                raise HTTPException(
                    status_code=400, detail=f'Track not in the library: {path}'
                )
    try:
        result = await asyncio.to_thread(
            edit_manual_playlist,
            ctx,
            name,
            add=[str(item) for item in add],
            remove=[str(item) for item in remove],
            remove_entries=remove_entries,
            allow_duplicates=payload.get('allow_duplicates') is True,
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    if cover_target is not None:
        path = m3u.find_m3u_for_name(ctx.download_dir, name)
        if path is not None:
            saved = await asyncio.to_thread(
                _download_playlist_cover_for_batch,
                *cover_target,
                path,
                state.settings,
            )
            if saved:
                await asyncio.to_thread(keep_explicit_cover, path)
    invalidate_library_paths_cache()
    if entry.get('visibility', PRIVATE) != PRIVATE:
        # Others have it open: the owner and its other editors.
        await announce_playlists_changed()
    return result


def _playlist_entry_refs(raw: object) -> list[tuple[str, int]]:
    """``[{file, occurrence}]`` from a request as ``(file, occurrence)``:
    one copy of a song a playlist may hold more than once."""

    if not isinstance(raw, list):
        return []
    refs: list[tuple[str, int]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        file = str(item.get('file') or '').strip()
        occurrence = item.get('occurrence', 0)
        if file and isinstance(occurrence, int) and occurrence >= 0:
            refs.append((file, occurrence))
    return refs


@router.put('/api/library/playlists/order')
async def reorder_library_playlist_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Put a manual playlist's songs in a new order: ``{name, files}``,
    every song the caller sees (repeats included) in its new place. For
    its owner (or an admin) and its editors; ``409`` when the playlist
    changed since the caller loaded it."""

    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    entry = require_playlist_visible(name, request)
    if not entry.get('mine', True) and not entry.get('can_edit_tracks'):
        raise HTTPException(
            status_code=403,
            detail='Only the owner can change this playlist',
        )
    files = payload.get('files')
    if not isinstance(files, list):
        raise HTTPException(status_code=400, detail='Send the new order')
    try:
        result = await asyncio.to_thread(
            reorder_manual_playlist,
            library_context(),
            name,
            [str(item) for item in files],
            # What the caller was shown: songs hidden from them keep
            # their places.
            visible=set(entry.get('files') or []),
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    invalidate_library_paths_cache()
    if entry.get('visibility', PRIVATE) != PRIVATE:
        await announce_playlists_changed()
    return result


@router.post('/api/library/playlists/rename')
async def rename_library_playlist_endpoint(request: Request) -> dict[str, Any]:
    """Rename a playlist the user created in the Library."""

    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    new_name = str(payload.get('new_name') or '').strip()
    entry = require_playlist_visible(name, request, manage=True)
    if not entry.get('manual'):
        if entry.get('liked'):
            raise HTTPException(
                status_code=403, detail='Liked songs cannot be renamed'
            )
        reset = payload.get('reset_display_name') is True
        if not reset and (not new_name or len(new_name) > 120):
            raise HTTPException(
                status_code=400,
                detail='Enter a name of at most 120 characters',
            )
        if not reset and is_liked_playlist(new_name):
            raise HTTPException(
                status_code=409, detail='That playlist name is reserved'
            )
        for other in playlists_for_request(request):
            if other['name'] != entry['name'] and share_key(
                other.get('display_name', other['name'])
            ) == share_key(new_name):
                raise HTTPException(
                    status_code=409,
                    detail='A playlist with that name already exists',
                )
        if state.playlist_shares is None:
            raise HTTPException(status_code=503, detail='Starting up')
        await asyncio.to_thread(
            state.playlist_shares.set_display_name,
            playlist_display_identity(entry),
            '' if reset else new_name,
        )
        await announce_playlists_changed()
        return {**entry, 'display_name': entry['name'] if reset else new_name}
    ctx = library_context()
    try:
        result = await asyncio.to_thread(
            rename_manual_playlist, ctx, name, new_name
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    if state.manual_playlist_owners is not None:
        try:
            await asyncio.to_thread(
                state.manual_playlist_owners.rename_owner,
                name,
                str(result.get('name') or new_name),
            )
        except Exception:
            logger.opt(exception=True).debug(
                'Could not move owner for playlist {!r}', name
            )
    if state.external_playlist_imports is not None:
        await asyncio.to_thread(
            state.external_playlist_imports.rename,
            name,
            str(result.get('name') or new_name),
        )
    if state.playlist_shares is not None:
        try:
            await asyncio.to_thread(
                state.playlist_shares.rename,
                name,
                str(result.get('name') or new_name),
            )
        except Exception:
            logger.opt(exception=True).debug(
                'Could not move sharing for playlist {!r}', name
            )
    invalidate_library_paths_cache()
    await announce_playlists_changed()
    return result


async def announce_playlists_changed() -> None:
    """Tell connected clients playlists were shared, followed, copied,
    detached, renamed or deleted, so they list them again."""

    await state.connections.broadcast({'type': 'playlists_changed'})


@router.put('/api/library/playlists/favorite')
async def set_playlist_favorite_endpoint(request: Request) -> dict[str, Any]:
    """Pin an accessible playlist for the signed-in account only."""
    user_id = request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    favorite = payload.get('favorite')
    if not isinstance(favorite, bool):
        raise HTTPException(
            status_code=400, detail='favorite must be a boolean'
        )
    if state.playlist_shares is None:
        raise HTTPException(status_code=503, detail='Starting up')
    if favorite:
        entry = require_playlist_visible(name, request)
        name = str(entry['name'])
    elif not name:
        raise HTTPException(status_code=400, detail='name is required')
    await asyncio.to_thread(
        state.playlist_shares.set_favorite,
        user_id,
        playlist_favorite_identity({'name': name}),
        favorite,
    )
    await announce_playlists_changed()
    return {'name': name, 'favorite': favorite}


def _saved_links_for(request: Request) -> tuple[int, SavedLinks]:
    """The signed-in account behind *request* and the saved-links store."""

    user_id = request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    if state.saved_links is None:
        raise HTTPException(status_code=503, detail='Starting up')
    return user_id, state.saved_links


def _saved_link_target(url: Any) -> LinkTarget:
    """The playlist or album *url* points at, or ``400``."""

    target = saved_link_target(url)
    if target is None:
        raise HTTPException(
            status_code=400,
            detail='Only Spotify, Deezer and YouTube Music playlist and '
            'album links can be saved',
        )
    return target


@router.get('/api/library/saved-links')
async def list_saved_links_endpoint(
    request: Request, url: str = Query('')
) -> dict[str, Any]:
    """The signed-in account's saved links, newest first; with ``url``,
    only the saved link that is that playlist or album (none when it
    isn't saved)."""

    user_id, store = _saved_links_for(request)
    if url:
        link = await asyncio.to_thread(
            store.get, user_id, _saved_link_target(url).url
        )
        links = [link] if link else []
    else:
        links = await asyncio.to_thread(store.list, user_id)
    return {'links': links, 'limit': MAX_SAVED_LINKS}


@router.put('/api/library/saved-links')
async def save_link_endpoint(request: Request) -> dict[str, Any]:
    """Save a playlist or album link for the signed-in account only.
    Saving it again refreshes its name and cover. Nothing is
    downloaded."""

    user_id, store = _saved_links_for(request)
    payload = await _json_object(request)
    target = _saved_link_target(payload.get('url'))
    name = payload.get('name', '')
    cover = payload.get('cover', '')
    if not isinstance(name, str) or not isinstance(cover, str):
        raise HTTPException(
            status_code=400, detail='name and cover must be text'
        )
    try:
        return await asyncio.to_thread(
            store.save, user_id, target, name, cover
        )
    except SavedLinksFull as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.delete('/api/library/saved-links')
async def remove_saved_link_endpoint(
    request: Request, url: str = Query(...)
) -> dict[str, Any]:
    """Forget one of the signed-in account's saved links."""

    user_id, store = _saved_links_for(request)
    canonical = _saved_link_target(url).url
    removed = await asyncio.to_thread(store.remove, user_id, canonical)
    return {'url': canonical, 'removed': removed}


def _owner_of(entry: dict[str, Any]) -> int:
    """The user id that owns the playlist *entry* (``0``: nobody)."""

    if entry.get('owner_id') is not None:
        return int(entry['owner_id'] or 0)
    catalog_names, manual_owners = _playlist_owner_maps()
    owners = manual_owners if entry.get('manual') else catalog_names
    return int(owners.get(share_key(str(entry.get('name') or '')), 0))


@router.put('/api/library/playlists/visibility')
async def set_playlist_visibility_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Share a playlist you own: ``{name, visibility, shared_with,
    editors?}`` with ``visibility`` ``private`` (the default), ``shared``
    (with the usernames in ``shared_with``) or ``public`` (everyone on
    the server). Viewers only play it; ``editors`` - some of
    ``shared_with``, on a Library playlist - may also add and remove its
    songs (left out: the current editors still on the list stay).
    Liked songs are never shareable."""

    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    visibility = str(payload.get('visibility') or '').strip().lower()
    if visibility not in VISIBILITIES:
        raise HTTPException(status_code=400, detail='Unknown visibility')
    if is_liked_playlist(name):
        raise HTTPException(
            status_code=400, detail='Liked songs cannot be shared'
        )
    entry = require_playlist_visible(name, request, manage=True)
    shares = state.playlist_shares
    if shares is None:
        raise HTTPException(status_code=503, detail='Starting up')
    if visibility != PRIVATE and not sharing_enabled():
        raise HTTPException(
            status_code=403, detail='Sharing playlists is turned off'
        )
    owner_id = _owner_of(entry)
    if not owner_id:
        raise HTTPException(
            status_code=400, detail='This playlist has no owner to share it'
        )
    wanted = payload.get('shared_with')
    by_name = {
        username.casefold(): uid for uid, username in _usernames().items()
    }
    user_ids: list[int] = []
    for raw in wanted if isinstance(wanted, list) else []:
        uid = by_name.get(str(raw or '').strip().casefold())
        if uid is None:
            raise HTTPException(status_code=400, detail=f'Unknown user {raw}')
        if uid != owner_id and uid not in user_ids:
            user_ids.append(uid)
    if visibility == SHARED and not user_ids:
        raise HTTPException(
            status_code=400, detail='Choose who to share the playlist with'
        )
    editor_ids = _playlist_editor_ids(
        payload, entry, visibility, user_ids, by_name
    )
    stored = str(entry.get('name') or name)
    await asyncio.to_thread(
        shares.set_visibility, stored, visibility, user_ids, editor_ids
    )
    await announce_playlists_changed()
    usernames = _usernames()
    editors = (await asyncio.to_thread(shares.editors)).get(
        share_key(stored), []
    )
    return {
        'name': stored,
        'visibility': visibility,
        'shared_with': [
            usernames[uid] for uid in user_ids if uid in usernames
        ],
        'editors': [usernames[uid] for uid in editors if uid in usernames],
    }


def _playlist_editor_ids(
    payload: dict[str, Any],
    entry: dict[str, Any],
    visibility: str,
    user_ids: list[int],
    by_name: dict[str, int],
) -> Optional[list[int]]:
    """The ``editors`` of a visibility change as user ids (``None`` when
    left out: the current ones stay); 400 unless each is on the share
    list of a Library playlist."""

    if 'editors' not in payload:
        return None
    raw = payload['editors']
    if not isinstance(raw, list):
        raise HTTPException(status_code=400, detail='editors must be a list')
    editor_ids: list[int] = []
    for value in raw:
        uid = by_name.get(str(value or '').strip().casefold())
        if uid is None:
            raise HTTPException(
                status_code=400, detail=f'Unknown user {value}'
            )
        if uid not in editor_ids:
            editor_ids.append(uid)
    if not editor_ids:
        return editor_ids
    if not entry.get('manual'):
        raise HTTPException(
            status_code=400,
            detail='Only playlists made in the Library can have editors',
        )
    if visibility != SHARED or not set(editor_ids) <= set(user_ids):
        raise HTTPException(
            status_code=400,
            detail='Editors must be among the people it is shared with',
        )
    return editor_ids


@router.post('/api/library/playlists/copy')
async def copy_library_playlist_endpoint(request: Request) -> dict[str, Any]:
    """Save a copy of a playlist you can open (your own, one shared with
    you or a public one) as a new playlist of yours, which you can edit.
    ``{name, new_name?}``; songs an admin hid from users are left out."""

    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    entry = require_playlist_visible(name, request)
    ctx = library_context()
    files = await asyncio.to_thread(
        filter_paths_for_request, list(entry.get('files') or []), request
    )
    taken = existing_playlist_names(ctx.download_dir)
    new_name = str(payload.get('new_name') or '').strip()
    if not new_name:
        base = f'{entry.get("name") or name} (copy)'
        new_name = base
        number = 2
        while new_name.casefold() in taken:
            new_name = f'{base} {number}'
            number += 1
    try:
        result = await asyncio.to_thread(
            copy_playlist,
            ctx,
            files,
            new_name,
            state.manual_playlist_owners,
            request_user_id(request),
            state.playlist_shares,
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    invalidate_library_paths_cache()
    await announce_playlists_changed()
    return result


def _unlink_imported_playlist(entry: dict[str, Any], name: str) -> None:
    """Forget where an imported playlist came from: its catalog row (and
    cached Spotify tracks and batches), its watch, and move its owner to
    the Library playlists'."""

    owner_id = _owner_of(entry)
    key = share_key(name)
    sid = ''
    catalog = state.playlist_catalog
    if catalog is not None:
        exact = next(
            (n for n in catalog.list_playlist_names() if share_key(n) == key),
            None,
        )
        if exact is not None:
            sid = catalog.spotify_id_for_playlist(exact) or ''
            catalog.delete_playlist(exact)
    if state.manual_playlist_owners is not None and owner_id:
        state.manual_playlist_owners.set_owner(name, owner_id)
    # Nothing rewrites it from a source any more: hidden songs simply
    # aren't in it, and can be added back like any other song.
    if state.playlist_hidden is not None:
        state.playlist_hidden.forget(name)
    if state.monitor_db is not None:
        for watch in state.monitor_db.list_playlists(owner_id or None):
            if watch.kind == KIND_PLAYLIST and (
                share_key(watch.name) == key
                or (sid and watch.spotify_id == sid)
            ):
                state.monitor_db.delete_playlist(watch.id)
    if not sid:
        return
    if state.playlist_batch_store is not None:
        state.playlist_batch_store.delete_for_spotify_playlist(
            sid, user_id=owner_id
        )
    still_used = catalog is not None and any(
        row['spotify_id'] == sid
        for row in catalog.list_playlists_with_spotify_id()
    )
    if state.playlist_spotify_cache is not None and not still_used:
        state.playlist_spotify_cache.delete_playlist(sid)


@router.post('/api/library/playlists/detach')
async def detach_library_playlist_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Make an imported (Spotify / YouTube Music) playlist a Library one
    so it can be edited: tracks and owner stay, the link to its source
    and its watch go. ``{name}``."""

    payload = await _json_object(request)
    name = str(payload.get('name') or '').strip()
    entry = require_playlist_visible(name, request, manage=True)
    if entry.get('liked') or entry.get('manual'):
        raise HTTPException(
            status_code=409, detail='This playlist can already be edited'
        )
    ctx = library_context()
    try:
        result = await asyncio.to_thread(
            detach_imported_playlist, ctx, str(entry.get('name') or name)
        )
    except ManualPlaylistError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    try:
        await asyncio.to_thread(
            _unlink_imported_playlist, entry, str(result['name'])
        )
    except Exception:
        logger.opt(exception=True).warning(
            'Could not unlink {!r} from its source', result['name']
        )
    invalidate_library_paths_cache()
    await announce_playlists_changed()
    return result


def _require_playlist_hidden() -> PlaylistHiddenSongs:
    if state.playlist_hidden is None:
        raise HTTPException(status_code=503, detail='Starting up')
    return state.playlist_hidden


def _imported_playlist_to_change(
    name: str, request: Optional[Request]
) -> dict[str, Any]:
    """Imported playlist *name*'s entry, when *request* may change it -
    the owner's or, for an admin, anyone's. 409 for a Library playlist
    (it is edited instead) and for liked songs."""

    entry = require_playlist_visible(name, request, manage=True)
    if entry.get('liked') or entry.get('manual'):
        raise HTTPException(
            status_code=409,
            detail='Songs are removed from a Library playlist, not hidden',
        )
    return entry


def hidden_playlist_songs(
    name: str, request: Optional[Request]
) -> dict[str, Any]:
    """``{name, songs}``: the songs hidden from imported playlist *name*,
    most recently hidden first, each ``{key, label, file, present,
    hidden_at}`` - ``present`` while its file is still in the library."""

    entry = _imported_playlist_to_change(name, request)
    rows = _require_playlist_hidden().items(entry['name'])
    ctx = library_context()
    return {
        'name': entry['name'],
        'songs': [
            {
                'key': row['key'],
                'label': row['label'],
                'file': row['file'],
                'present': bool(row['file'])
                and resolve_library_file(row['file'], ctx) is not None,
                'hidden_at': row['hidden_at'],
            }
            for row in rows
        ],
    }


async def change_hidden_playlist_songs(
    request: Request, name: str, hide: list[str], show: list[str]
) -> dict[str, Any]:
    """Hide the library files *hide* from imported playlist *name* and
    show the hidden songs *show* (their ``key``) again - for the web page
    and the apps alike. ``{name, hidden, keys, shown, restored, files,
    count}``: ``keys`` are the hidden songs' (what *show* takes to undo
    it); ``restored`` of the ``shown`` songs went back into the playlist
    (the others' files are gone; the source brings them back)."""

    if not hide and not show:
        raise HTTPException(status_code=400, detail='Nothing to hide or show')
    entry = _imported_playlist_to_change(name, request)
    store = _require_playlist_hidden()
    ctx = library_context()
    stored = str(entry['name'])
    result: dict[str, Any] = {
        'name': stored,
        'hidden': 0,
        'keys': [],
        'shown': 0,
        'restored': 0,
    }
    try:
        if show:
            result.update(
                await asyncio.to_thread(
                    show_playlist_songs,
                    ctx,
                    store,
                    stored,
                    show,
                    catalog=state.playlist_catalog,
                )
            )
        if hide:
            ids = await asyncio.to_thread(
                source_track_ids,
                stored,
                hide,
                catalog=state.playlist_catalog,
                monitor_db=state.monitor_db,
            )
            result.update(
                await asyncio.to_thread(
                    hide_playlist_songs,
                    ctx,
                    store,
                    stored,
                    hide,
                    track_ids=ids,
                    catalog=state.playlist_catalog,
                )
            )
    except HiddenSongsError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail=str(exc)
        ) from exc
    invalidate_library_paths_cache()
    if _navidrome_playlist_sync_on():
        spawn_task(
            asyncio.to_thread(_sync_navidrome_playlist, stored),
            name='navidrome-sync-hidden-songs',
        )
    await announce_playlists_changed()
    return result


def _navidrome_playlist_sync_on() -> bool:
    settings = state.settings
    return settings.get('sync_navidrome', True) is not False and bool(
        _effective_navidrome_settings(settings).get('enabled')
    )


def _sync_navidrome_playlist(name: str) -> None:
    """Mirror playlist *name*'s M3U into its Navidrome playlist (best
    effort)."""

    settings = state.settings
    ctx = library_context()
    path = m3u.find_m3u_for_name(ctx.download_dir, name)
    if path is None:
        return
    files = m3u.read_m3u_tracks(
        path, ctx.download_dir, ctx.slskd_dir, tuple(ctx.extra_dirs or ())
    )
    songs = [
        enrich_song_from_library_file(
            {'filename': stored}, ctx.download_dir, ctx.slskd_dir
        )
        for stored in files
    ]
    # A watch named its Navidrome playlist with the source's own name.
    synced = next(iter(catalog_names_for(state.playlist_catalog, name)), name)
    try:
        sync_playlist_to_navidrome(
            synced,
            songs,
            settings,
            navidrome_index=state.navidrome_index,
            download_dir=ctx.download_dir,
            trigger_scan=False,
            cover=path.with_suffix('.jpg'),
        )
    except Exception:
        logger.opt(exception=True).warning(
            'Navidrome sync failed for {!r}', synced
        )


@router.get('/api/library/playlists/details')
async def playlist_details_endpoint(
    request: Request, name: str = Query(..., min_length=1)
) -> dict[str, Any]:
    """What the playlist page filters its songs by, for a playlist the
    caller can open: ``{name, providers, navidrome}`` - ``providers`` is
    ``{file: provider}`` for the songs whose provider is known, and
    ``navidrome`` is ``{enabled, unmatched}``: while Navidrome sync is on,
    the songs that have no Navidrome song id yet."""

    entry = require_playlist_visible(name, request)
    files = await asyncio.to_thread(
        filter_paths_for_request, list(entry.get('files') or []), request
    )
    return await asyncio.to_thread(
        _playlist_details, str(entry['name']), files
    )


@router.get('/api/library/playlists/diagnostics')
async def playlist_diagnostics_endpoint(
    request: Request, name: str = Query(..., min_length=1)
) -> dict[str, Any]:
    """Compare a Spotify playlist with its local and Navidrome records."""

    entry = require_playlist_visible(name, request)
    files = await asyncio.to_thread(
        filter_paths_for_request, list(entry.get('files') or []), request
    )
    return await asyncio.to_thread(
        _playlist_diagnostics, str(entry['name']), files, request
    )


def _playlist_diagnostics(
    name: str, files: list[str], request: Request
) -> dict[str, Any]:
    ctx = library_context()
    return build_playlist_diagnostics(
        name,
        files,
        PlaylistDiagnosticsContext(
            catalog=state.playlist_catalog,
            spotify_cache=state.playlist_spotify_cache,
            track_index=state.track_index,
            navidrome_index=state.navidrome_index,
            monitor_db=state.monitor_db,
            hidden=state.playlist_hidden,
            settings=state.settings,
            download_dir=ctx.download_dir,
            slskd_dir=ctx.slskd_dir,
            is_admin=request_is_admin(request),
            user_id=request_user_id(request),
            navidrome_client=NavidromeClient,
        ),
    )


def _playlist_details(name: str, files: list[str]) -> dict[str, Any]:
    by_file = {
        str(row.get('file') or '').replace('\\', '/'): row
        for row in listing_for_request(library_context())
    }
    keys = {
        path: entry_content_key(by_file[path]) if path in by_file else ''
        for path in dict.fromkeys(files)
    }
    enabled = (
        _navidrome_playlist_sync_on() and state.navidrome_index is not None
    )
    unmatched: list[str] = []
    if enabled:
        try:
            matched = state.navidrome_index.matched_files(keys)
        except Exception:
            logger.opt(exception=True).warning(
                'Could not read the Navidrome matches of {!r}', name
            )
            matched = set(keys)
        unmatched = [path for path in keys if path not in matched]
    return {
        'name': name,
        'providers': providers_for(state.file_providers, keys),
        'navidrome': {'enabled': enabled, 'unmatched': unmatched},
    }


@router.get('/api/library/playlists/hidden')
async def hidden_playlist_songs_endpoint(
    request: Request, name: str = Query(..., min_length=1)
) -> dict[str, Any]:
    """The songs hidden from an imported playlist you can change."""

    return await asyncio.to_thread(hidden_playlist_songs, name, request)


@router.post('/api/library/playlists/hidden')
async def change_hidden_playlist_songs_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Hide songs from an imported playlist - and keep them out of it
    when its watch or its link brings them back - or show them again:
    ``{name, hide: [library paths], show: [hidden song keys]}``. The
    audio files stay in the library; the source playlist is untouched."""

    payload = await _json_object(request)
    return await change_hidden_playlist_songs(
        request,
        str(payload.get('name') or '').strip(),
        _string_list(payload.get('hide')),
        _string_list(payload.get('show')),
    )


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if str(item or '').strip()]


@router.delete('/api/library/playlist')
async def delete_library_playlist_endpoint(
    request: Request,
    playlist_name: str = Query(..., min_length=1),
) -> dict[str, Any]:
    """Delete all tracks in a playlist, its M3U, and catalog entry.

    A user deletes their own playlist only: files others still own
    stay on disk (losing just this owner's row), files nobody else
    owns go like a single delete.
    """

    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    if is_liked_playlist(playlist_name):
        # Deleting a playlist deletes its tracks from disk. Here that must
        # only ever mean "unlike everything": the songs are the user's
        # library, the playlist merely lists the ones they hearted.
        await asyncio.to_thread(_clear_likes, likes_scope(request))
        return {
            'ok': True,
            'playlist': playlist_name,
            'files': [],
            'deleted_count': 0,
            'failed_count': 0,
            'failed': [],
            'playlists_affected': [],
            'playlists_refresh_scheduled': False,
        }

    return await _delete_playlist_by_name(request, playlist_name)


async def _delete_playlist_by_name(
    request: Request, playlist_name: str
) -> dict[str, Any]:
    """Shared core of both playlist delete endpoints."""

    if request_is_admin(request):

        def _run() -> dict[str, Any]:
            assert state.downloader is not None
            return delete_playlist_from_library(
                playlist_name,
                Path(state.downloader.download_dir),
                state.settings,
                state,
            )

        result = await asyncio.to_thread(_run)
    else:
        match = require_playlist_visible(playlist_name, request, manage=True)
        result = await _delete_owned_playlist(request, match)
    if not result.get('ok'):
        raise HTTPException(
            status_code=400,
            detail=str(result.get('error') or 'Playlist delete failed'),
        )
    affected = set(result.get('playlists_affected') or [])
    if affected:
        await _schedule_playlist_refresh_after_delete(affected)
    result['playlists_refresh_scheduled'] = bool(affected)
    if state.playlist_shares is not None:
        await asyncio.to_thread(state.playlist_shares.forget, playlist_name)
    if state.playlist_hidden is not None:
        await asyncio.to_thread(state.playlist_hidden.forget, playlist_name)
    if state.external_playlist_imports is not None:
        await asyncio.to_thread(
            state.external_playlist_imports.forget, playlist_name
        )
    await announce_playlists_changed()
    return result


async def _delete_owned_playlist(
    request: Request, match: dict[str, Any]
) -> dict[str, Any]:
    """One user's playlist delete (see
    :func:`delete_library_playlist_endpoint`)."""

    name = str(match.get('name') or '')
    user_id = request_user_id(request)

    def _run() -> dict[str, Any]:
        assert state.downloader is not None
        download_dir = Path(state.downloader.download_dir)
        if state.library_trash is not None:
            result = delete_playlist_from_library(
                name, download_dir, state.settings, state
            )
            if state.manual_playlist_owners is not None:
                state.manual_playlist_owners.forget_owner(name)
            return result
        if match.get('manual'):
            result = delete_playlist_from_library(
                name, download_dir, state.settings, state
            )
            if state.manual_playlist_owners is not None:
                state.manual_playlist_owners.forget_owner(name)
            return result
        files = [
            str(item or '').strip().replace('\\', '/')
            for item in (match.get('files') or [])
            if str(item or '').strip()
        ]
        to_delete: list[str] = []
        released = 0
        for stored in files:
            action, key = ownership_action(stored, request)
            if action == 'delete' and key:
                to_delete.append(stored)
            elif action == 'release' and key:
                release_file_ownership(stored, key, user_id)
                released += 1
        keys = {stored: stored_content_key(stored) for stored in to_delete}
        batch = delete_library_files(
            to_delete, library_context(), state, log_failures=False
        )
        for gone in batch.get('deleted') or []:
            if keys.get(gone):
                drop_file_owners(keys[gone])
        if state.playlist_catalog is not None:
            state.playlist_catalog.delete_playlist(name)
        organize = bool(
            state.settings.get('organize_by_artist', False)
            or state.settings.get('organize_by_album', False)
        )
        shell = remove_playlist_shell(
            name, download_dir, organize_by_artist=organize
        )
        affected = set(batch.get('playlists_affected') or [])
        affected.add(name)
        failed = list(batch.get('failed') or [])
        logger.info(
            'Playlist delete finished for {!r}: {} audio file(s) '
            'removed, {} released, {} failed, {} M3U file(s)',
            name,
            len(batch.get('deleted') or []),
            released,
            len(failed),
            shell['m3u_removed'],
        )
        return {
            'ok': True,
            'playlist': name,
            'files': list(batch.get('deleted') or []),
            'deleted_count': len(batch.get('deleted') or []),
            'released_count': released,
            'failed_count': len(failed),
            'failed': failed,
            'playlists_affected': sorted(affected),
        }

    result = await asyncio.to_thread(_run)
    return result


@router.get('/api/playlists/batches')
async def list_playlist_batches_endpoint(request: Request) -> dict[str, Any]:
    """Tracked Spotify playlist batches (summary from Spotify cache)."""

    scope = _batch_scope(request)
    reports = await asyncio.to_thread(
        _build_playlist_batch_reports, user_id=scope
    )
    return {'playlists': reports, 'count': len(reports)}


@router.get('/api/playlists/batches/{spotify_playlist_id}')
async def get_playlist_batch_detail_endpoint(
    request: Request,
    spotify_playlist_id: str,
    tracks: bool = Query(default=True),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    """Completeness for one playlist using cached Spotify track list."""

    scope = _batch_scope(request)
    report = await asyncio.to_thread(
        _report_for_spotify_playlist,
        spotify_playlist_id,
        mode='spotify',
        include_missing_tracks=tracks,
        refresh=refresh,
        user_id=scope,
    )
    if report is None:
        raise HTTPException(status_code=404, detail='Playlist not found')
    return report


@router.post('/api/playlists/batches/{spotify_playlist_id}/link-existing')
async def link_existing_playlist_tracks_endpoint(
    request: Request,
    spotify_playlist_id: str,
) -> dict[str, Any]:
    """Add the playlist's songs the library already holds to it.

    A downloaded Spotify playlist lists a song as missing when no file was
    downloaded *for it*, even if the library has the very same song from
    another download or an existing music folder (issue #550). This links
    each such song - the same ISRC, else the same lead artist, title and
    length - into the playlist (catalog, M3U, Navidrome) without
    downloading anything. ``{linked, missing_count, playlist_name}``.
    """

    if state.downloader is None or state.playlist_catalog is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    sid = str(spotify_playlist_id or '').strip()
    scope = _batch_scope(request)
    meta = _known_spotify_playlist_sources(scope).get(sid) if sid else None
    if meta is None:
        raise HTTPException(status_code=404, detail='Playlist not found')
    name = str(meta.get('playlist_name') or '').strip()
    added = await _link_library_songs(name, sid)
    report = await asyncio.to_thread(
        _report_for_spotify_playlist,
        sid,
        mode='spotify',
        include_missing_tracks=False,
        refresh=False,
        user_id=scope,
    )
    return {
        'linked': added,
        'missing_count': int((report or {}).get('missing_count') or 0),
        'playlist_name': name,
    }


async def _link_library_songs_for(request: Request, sid: str) -> int:
    """:func:`_link_library_songs` for a playlist *request* may see
    (``0`` for one it can't)."""

    if state.playlist_catalog is None:
        return 0
    meta = _known_spotify_playlist_sources(_batch_scope(request)).get(sid)
    if meta is None:
        return 0
    return await _link_library_songs(
        str(meta.get('playlist_name') or '').strip(), sid
    )


async def _link_library_songs(name: str, sid: str) -> int:
    """Link playlist *sid*'s songs the library already holds into its
    catalog and rewrite its M3U / Navidrome playlist when that added
    any. Returns how many songs joined it."""

    before = await asyncio.to_thread(_catalog_track_count, name)
    await asyncio.to_thread(
        _rebuild_playlist_catalog_from_library, name or sid, sid
    )
    added = max(
        0, await asyncio.to_thread(_catalog_track_count, name) - before
    )
    if added:
        await _refresh_playlist_outputs(name)
    logger.info(
        'Playlist {!r}: {} song(s) added from the library', name, added
    )
    return added


def _catalog_track_count(playlist_name: str) -> int:
    if state.playlist_catalog is None or not playlist_name:
        return 0
    return len(state.playlist_catalog.list_tracks(playlist_name))


async def _refresh_playlist_outputs(playlist_name: str) -> None:
    """Rewrite a playlist's M3U and Navidrome playlist from its catalog,
    when those are on."""

    do_m3u, do_navidrome = playlist_refresh_enabled(state.settings)
    if not playlist_name or not (do_m3u or do_navidrome):
        return
    await asyncio.to_thread(
        refresh_playlists_after_moves,
        {playlist_name},
        settings=state.settings,
        downloader=state.downloader,
        playlist_catalog=state.playlist_catalog,
        track_index=state.track_index,
        monitor_db=state.monitor_db,
        navidrome_index=state.navidrome_index,
        navidrome_scan=bool(
            state.settings.get('navidrome', {}).get(
                'scan_after_download', True
            )
        ),
        playlist_spotify_cache=state.playlist_spotify_cache,
        cover_cache=state.cover_cache,
        metadata_cache=state.metadata_cache,
    )


def _purge_playlist_tracking(spotify_playlist_id: str) -> None:
    sid = str(spotify_playlist_id or '').strip()
    if not sid:
        return
    batches_removed = 0
    if state.playlist_batch_store is not None:
        batches_removed = (
            state.playlist_batch_store.delete_for_spotify_playlist(sid)
        )
    if state.playlist_spotify_cache is not None:
        state.playlist_spotify_cache.delete_playlist(sid)
    monitor_removed = False
    if state.monitor_db is not None:
        monitored = state.monitor_db.get_by_spotify_id(sid)
        if monitored is not None:
            state.monitor_db.delete_playlist(monitored.id)
            monitor_removed = True
    logger.info(
        'Playlist delete: cleared tracking for {} '
        '(batch_rows={}, spotify_cache=yes, monitor={})',
        sid,
        batches_removed,
        'removed' if monitor_removed else 'none',
    )


@router.delete('/api/playlists/batches/{spotify_playlist_id}')
async def delete_playlist_batch_endpoint(
    request: Request,
    spotify_playlist_id: str,
) -> dict[str, Any]:
    """Delete playlist audio, catalog, M3U, and batch/monitor/cache tracking."""

    sid = str(spotify_playlist_id or '').strip()
    if not sid:
        raise HTTPException(
            status_code=400, detail='spotify_playlist_id required'
        )
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    scope = _batch_scope(request)
    meta = _known_spotify_playlist_sources(scope).get(sid)
    if meta is None:
        raise HTTPException(status_code=404, detail='Playlist not found')

    playlist_name = str(meta.get('playlist_name') or sid).strip() or sid
    logger.info(
        'Playlist batch delete requested for {!r} (spotify_id={})',
        playlist_name,
        sid,
    )

    if request_is_admin(request):

        def _run() -> dict[str, Any]:
            assert state.downloader is not None
            result = delete_playlist_from_library(
                playlist_name,
                Path(state.downloader.download_dir),
                state.settings,
                state,
            )
            _purge_playlist_tracking(sid)
            return result

        result = await asyncio.to_thread(_run)
    else:
        batch = meta.get('batch')
        if not isinstance(batch, dict) or not batch.get('id'):
            raise HTTPException(status_code=404, detail='Playlist not found')
        result = await _delete_playlist_by_name(request, playlist_name)
        if state.playlist_batch_store is not None:
            await asyncio.to_thread(
                state.playlist_batch_store.delete_for_spotify_playlist,
                sid,
                request_user_id(request),
            )
    if not result.get('ok'):
        raise HTTPException(
            status_code=400,
            detail=str(result.get('error') or 'Playlist delete failed'),
        )
    affected = set(result.get('playlists_affected') or [])
    if affected:
        await _schedule_playlist_refresh_after_delete(affected)
    result['spotify_playlist_id'] = sid
    result['playlists_refresh_scheduled'] = bool(affected)
    return result


@router.get('/api/playlists/incomplete')
async def list_incomplete_playlists_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Playlist batches that are still missing tracks vs Spotify."""

    scope = _batch_scope(request)
    reports = await asyncio.to_thread(
        _build_incomplete_playlist_reports, user_id=scope
    )
    return {'playlists': reports, 'count': len(reports)}


@router.post('/api/playlists/incomplete/download-missing')
async def download_missing_playlist_tracks_endpoint(
    request: Request,
    body: dict[str, Any] = Body(...),
) -> dict[str, Any]:
    """Queue only tracks from a Spotify playlist that are not in the library."""

    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    spotify_playlist_id = str(body.get('spotify_playlist_id') or '').strip()
    playlist_url = str(body.get('playlist_url') or '').strip()
    if not spotify_playlist_id and playlist_url:
        parsed = spotify.parse_spotify_url(playlist_url)
        if parsed is not None and parsed[0] == 'playlist':
            spotify_playlist_id = parsed[1]
    if not spotify_playlist_id:
        raise HTTPException(
            status_code=400,
            detail='spotify_playlist_id or playlist_url required',
        )

    # Songs the library already holds join the playlist rather than
    # being downloaded a second time (issue #550).
    linked_first = (
        0
        if state.downloader.overwrite_existing_files
        else await _link_library_songs_for(request, spotify_playlist_id)
    )

    playlist_name, resolved_url, missing = await asyncio.to_thread(
        _missing_tracks_for_playlist,
        spotify_playlist_id,
        user_id=_batch_scope(request),
    )
    if not missing:
        if state.playlist_batch_store is not None:
            for batch in state.playlist_batch_store.list_open_batches():
                if batch['spotify_playlist_id'] == spotify_playlist_id:
                    state.playlist_batch_store.mark_complete(batch['id'])
        linked = await asyncio.to_thread(
            _rebuild_playlist_catalog_from_library,
            playlist_name,
            spotify_playlist_id,
        )
        do_m3u, do_navidrome = playlist_refresh_enabled(state.settings)
        if linked and (do_m3u or do_navidrome):
            await asyncio.to_thread(
                refresh_playlists_after_moves,
                {playlist_name},
                settings=state.settings,
                downloader=state.downloader,
                playlist_catalog=state.playlist_catalog,
                track_index=state.track_index,
                monitor_db=state.monitor_db,
                navidrome_index=state.navidrome_index,
                navidrome_scan=bool(
                    state.settings.get('navidrome', {}).get(
                        'scan_after_download', True
                    )
                ),
                playlist_spotify_cache=state.playlist_spotify_cache,
                cover_cache=state.cover_cache,
                metadata_cache=state.metadata_cache,
            )
        return {
            'count': 0,
            'message': 'Playlist already complete',
            'catalog_linked': linked,
            'linked_from_library': linked_first,
            'playlist_refresh': bool(linked and (do_m3u or do_navidrome)),
        }

    generate_m3u = bool(body.get('generate_m3u', True))
    batch_id: Optional[int] = None
    if state.playlist_batch_store is not None:
        batch_id = await asyncio.to_thread(
            state.playlist_batch_store.start_batch,
            spotify_playlist_id,
            playlist_name,
            resolved_url,
            len(missing),
            user_id=request_user_id(request),
        )

    songs: list[dict[str, Any]] = []
    for index, track in enumerate(missing):
        song = dict(track)
        song['downtify_playlist_url'] = resolved_url
        song['downtify_track_order'] = index
        songs.append(song)

    result = await _submit_playlist_batch(
        songs,
        resolved_url,
        generate_m3u=generate_m3u,
        batch_id=batch_id,
        user_id=request_user_id(request),
    )
    result['missing_count'] = len(missing)
    result['playlist_name'] = playlist_name
    result['linked_from_library'] = linked_first
    return result


def _queue_job_visible(job: dict[str, Any], request: Request) -> bool:
    """Whether the queue *job* is *request*'s own (admins see every job).

    A shared job is visible to every account waiting on it; an ownerless
    job (a system retry with no waiter yet) is admin-only.
    """

    if request_is_admin(request):
        return True
    return request_user_id(request) in _job_users(job)


@router.get('/api/queue')
def get_queue(request: Request) -> list[dict[str, Any]]:
    """The download queue: everyone's for an admin, one's own otherwise.

    Every row carries ``position``: the 1-based place among the still
    waiting jobs (``queued`` + ``downloading``) in the order shown, or
    ``None`` once finished. An admin's positions are global, a user's
    count their own slice. ``user_ids`` is the sorted waiter list; a
    shared job shows the same row (and the same position) to everyone
    waiting on it.
    """

    rows: list[dict[str, Any]] = []
    position = 0
    for job in state.download_jobs.values():
        if not _queue_job_visible(job, request):
            continue
        row = dict(job)
        row.pop(_SAVED_FAILED, None)
        if job.get('status') in {'queued', 'downloading'}:
            position += 1
            row['position'] = position
        else:
            row['position'] = None
        row['user_ids'] = sorted(_job_users(job))
        rows.append(row)
    return rows


@router.get('/api/queue/missing')
async def queue_still_missing(request: Request) -> dict[str, Any]:
    """Every song that failed to download and hasn't come in since:
    the watches' failing songs and the saved failed queue jobs, merged
    (see :mod:`downtify.still_missing`). Saved, so it survives a reload
    or a restart. One's own (every one for an admin)."""

    return await asyncio.to_thread(_still_missing_for, request)


def _still_missing_for(request: Request) -> dict[str, Any]:
    admin = request_is_admin(request)
    user_id = request_user_id(request)
    watches: dict[int, dict[str, Any]] = {}
    watch_rows: list[dict[str, Any]] = []
    db = state.monitor_db
    if db is not None:
        for watch in db.list_playlists(None if admin else user_id):
            if watch.kind == KIND_PODCAST:
                continue
            watches[watch.id] = {
                'id': watch.id,
                'name': watch.name,
                'kind': watch.kind,
            }
        watch_rows = db.history.all_failures(watches)
    queue_rows = []
    store = state.pending_downloads
    if store is not None:
        try:
            queue_rows = [
                row
                for row in store.failed_rows()
                if admin or (user_id and user_id in row.user_ids)
            ]
        except Exception:
            logger.exception('Could not read the saved failed downloads')
    running: set[str] = set()
    for song_id in {row.song_id for row in queue_rows}:
        job = state.download_jobs.get(song_id)
        if job is not None and job.get('status') in {'queued', 'downloading'}:
            running.add(song_id)
    downloaded: set[str] = set()
    if db is not None:
        ids = {str(r['track_id']) for r in watch_rows}
        ids |= {row.song_id for row in queue_rows}
        downloaded = db.history.downloaded_track_ids(ids)
    songs = still_missing(
        watch_rows,
        watches,
        queue_rows,
        downloaded=downloaded,
        running=running,
    )
    return {'songs': songs, 'total': len(songs)}


@router.delete('/api/queue')
def clear_queue(request: Request) -> dict:
    """Clear the queue. A job that hasn't started yet never starts;
    downloads already running finish."""

    if request_is_admin(request):
        state.download_jobs.clear()
        _drop_pending()
        _drop_failed()
        return {'cleared': True}
    removed = [
        key
        for key, job in list(state.download_jobs.items())
        if _queue_job_visible(job, request)
    ]
    for song_id in removed:
        del state.download_jobs[song_id]
    _drop_pending(removed)
    _drop_failed(removed)
    return {'cleared': True}


@router.delete('/api/queue/completed')
def clear_completed_queue(request: Request) -> dict:
    """Remove finished jobs so a new playlist queue is easier to read."""
    removed = [
        song_id
        for song_id, job in list(state.download_jobs.items())
        if job.get('status') == 'done' and _queue_job_visible(job, request)
    ]
    for song_id in removed:
        del state.download_jobs[song_id]
    return {'removed': len(removed)}


@router.delete('/api/queue/item')
def remove_queue_item(request: Request, song_id: str = Query(...)) -> dict:
    job = state.download_jobs.get(song_id)
    if job is not None and _queue_job_visible(job, request):
        del state.download_jobs[song_id]
        _drop_pending([song_id])
        _drop_failed([song_id])
        return {'removed': True}
    return {'removed': False}


@router.get('/api/queue/state')
def get_queue_state(request: Request) -> dict[str, Any]:
    """Whether the queue is paused: ``{paused, state, active}``.

    ``state`` is ``running``, ``pausing`` (paused, ``active`` downloads
    still finishing) or ``paused``; ``active`` counts the downloads
    running right now, everyone's. Each change is also a ``queue_state``
    WebSocket frame.
    """

    return {
        **_global_queue_status(),
        'monitors_paused': queue_pause.paused,
        'global_pause_supported': True,
        'can_control': request_is_admin(request)
        and getattr(getattr(request.state, 'principal', None), 'kind', '')
        != 'device',
    }


def _global_queue_status() -> dict[str, Any]:
    status = queue_pause.status()
    runner = state.upgrade_runner
    if status['paused'] and runner is not None and runner.busy():
        status['active'] += 1
        status['state'] = 'pausing'
    return status


async def _set_queue_paused(paused: bool) -> dict[str, Any]:
    if paused:
        queue_pause.pause()
        if state.upgrade_runner is not None and state.upgrade_runner.busy():
            state.upgrade_runner.pause()
    else:
        queue_pause.resume()
    store = state.pending_downloads
    if store is not None:
        try:
            await asyncio.to_thread(store.set_paused, paused)
        except Exception:
            logger.exception('Could not save the queue pause')
    logger.info('Download queue {}', 'paused' if paused else 'resumed')
    await _broadcast_queue_state()
    return _global_queue_status()


@router.post('/api/queue/pause')
async def pause_queue() -> dict[str, Any]:
    """Start no new download until resumed; running ones finish."""

    slskd_outage.watch.admin_took_over()
    disk_guard.guard.admin_took_over()
    return await _set_queue_paused(True)


@router.post('/api/queue/resume')
async def resume_queue() -> dict[str, Any]:
    """Carry on with the waiting jobs, with the current settings."""

    slskd_outage.watch.admin_took_over()
    disk_guard.guard.admin_took_over()
    return await _set_queue_paused(False)


#: Saved in ``download_queue_state``: the versions of the last start, and
#: when the waits of failing watch songs last started over.
_RETRY_FINGERPRINT_KEY = 'retry_fingerprint'
_RETRY_STARTED_OVER_KEY = 'retry_started_over'


def _start_retry_waits_over(reason: str) -> None:
    """Every failing watch song is tried on its watch's next check."""

    moment = retry_backoff.start_over()
    logger.info('Failing watch songs are tried again: {}', reason)
    store = state.pending_downloads
    if store is None:
        return
    try:
        store.set_state_value(_RETRY_STARTED_OVER_KEY, moment.isoformat())
    except Exception:
        logger.exception('Could not save when the retries started over')


def load_retry_waits() -> bool:
    """At startup, before any watch check: when the waits last started
    over. Another Downtify or yt-dlp version than on the last start
    starts them over, and makes the saved failed downloads run again
    (:func:`restore_download_queue`). Whether the version changed."""

    store = state.pending_downloads
    if store is None:
        return False
    try:
        retry_backoff.set_started_over(
            store.state_value(_RETRY_STARTED_OVER_KEY)
        )
        current = retry_backoff.fingerprint()
        saved = store.state_value(_RETRY_FINGERPRINT_KEY)
        if saved == current:
            return False
        store.set_state_value(_RETRY_FINGERPRINT_KEY, current)
    except Exception:
        logger.exception('Could not read the retry state')
        return False
    if saved is None:
        # The first start that keeps it: nothing to compare with.
        return False
    _start_retry_waits_over('Downtify or yt-dlp was updated')
    state.retry_failed_after_update = True
    return True


async def restore_download_queue() -> int:
    """Pick the saved queue back up after a restart; how many jobs.

    The pause switch comes back first, so a queue paused before an
    update stays paused. Jobs run with today's settings and provider
    order. Each playlist's M3U/Navidrome playlist is refreshed once its
    rows are done (as a batch does), loose songs one by one. Nothing is
    started in library-only mode: the rows wait for a later start.
    """

    store = state.pending_downloads
    if store is None:
        return 0
    if await asyncio.to_thread(store.paused):
        queue_pause.pause()
    if state.retry_failed_after_update:
        # A new version may download what failed: the saved failed
        # jobs run again, once, as if each was retried.
        state.retry_failed_after_update = False
        requeued = await asyncio.to_thread(store.requeue_failed)
        if requeued:
            logger.info(
                'Download queue: {} failed job(s) retried after the update',
                requeued,
            )
    rows = await asyncio.to_thread(store.rows)
    await _restore_failed_jobs(store, {row.song_id for row in rows})
    if not rows or state.downloader is None:
        return 0
    if library_only.enabled(state.settings):
        logger.info(
            'Library-only mode: {} saved download(s) left for later',
            len(rows),
        )
        return 0
    for row in rows:
        song = row.song
        if not (song.get('song_id') or song.get('url')):
            song['song_id'] = row.song_id
        for uid in row.user_ids or [0]:
            _register_job(song, status='queued', user_id=uid)
    logger.info(
        'Download queue: {} unfinished job(s) restored{}',
        len(rows),
        ' (paused)' if queue_pause.paused else '',
    )
    spawn_task(_run_restored_queue(rows), name='queue-restore')
    return len(rows)


async def _restore_failed_jobs(
    store: PendingDownloads, skip: Collection[str]
) -> int:
    """Put the saved failed jobs back on the queue as failed - with
    their message, for the same accounts - so **Retry failed** still
    works after a restart (#678). They never run on their own."""

    try:
        failed = await asyncio.to_thread(store.failed_rows)
    except Exception:
        logger.exception('Could not read the saved failed downloads')
        return 0
    restored = 0
    for row in failed:
        if row.song_id in skip or row.song_id in state.download_jobs:
            continue
        song = row.song
        if not (song.get('song_id') or song.get('url')):
            song['song_id'] = row.song_id
        song_id = ''
        for uid in row.user_ids or [0]:
            song_id = _register_job(song, status='error', user_id=uid)
        job = state.download_jobs.get(song_id)
        if job is None:
            continue
        job['message'] = row.message
        sources = row.options.get('sources')
        job['sources'] = sources if isinstance(sources, list) else []
        if job['sources']:
            job['provider'] = str(job['sources'][-1].get('provider') or '')
        job[_SAVED_FAILED] = True
        restored += 1
    if restored:
        logger.info('Download queue: {} failed job(s) restored', restored)
    return restored


async def _run_restored_queue(rows: list[PendingDownload]) -> None:
    groups: dict[str, list[PendingDownload]] = {}
    for row in rows:
        name = str(row.options.get('playlist_name') or '')
        groups.setdefault(name, []).append(row)
    await asyncio.gather(
        *(_run_restored_group(name, group) for name, group in groups.items())
    )


async def _run_restored_group(
    playlist_name: str, rows: list[PendingDownload]
) -> None:
    async def _one(row: PendingDownload) -> Optional[str]:
        options = row.options
        try:
            return await _run_download(
                row.song,
                row.song_id,
                subdir=options.get('subdir') or None,
                delay_seconds=float(options.get('delay_seconds') or 0),
                playlist_name=playlist_name or None,
                spotify_playlist_id=options.get('spotify_playlist_id') or None,
                track_order=int(options.get('track_order') or 0),
                refresh_playlists=not playlist_name,
                user_id=row.user_ids[0] if row.user_ids else 0,
                pending_saved=True,
            )
        except Exception:
            # Already marked failed on the queue (and logged).
            return None

    results = await asyncio.gather(*(_one(row) for row in rows))
    if playlist_name and any(results):
        await _schedule_playlist_refresh_after_download({playlist_name})


@router.post('/api/playlist/m3u')
async def write_playlist_m3u_endpoint(request: Request) -> dict[str, Any]:
    """Write an M3U for the playlist after the per-track downloads.

    The frontend POSTs ``{playlist_url, tracks: [{filename, title,
    artist, duration}, ...]}``, where ``playlist_url`` is a Spotify,
    Deezer or YouTube Music playlist. The playlist name is resolved server-side
    via :func:`monitor.fetch_playlist` so the existing ``/api/song/url``
    shape stays untouched.
    """

    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail='Invalid JSON') from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail='Invalid payload')

    playlist_url = str(payload.get('playlist_url') or '').strip()
    if not playlist_url:
        raise HTTPException(status_code=400, detail='Missing playlist_url')
    source_and_id = parse_playlist_url(playlist_url)
    if source_and_id is None:
        raise HTTPException(
            status_code=400,
            detail='Not a Spotify, Deezer or YouTube Music playlist URL',
        )

    tracks = payload.get('tracks') or []
    if not isinstance(tracks, list):
        raise HTTPException(status_code=400, detail='tracks must be a list')

    try:
        playlist_name, _ = await asyncio.to_thread(
            fetch_playlist, *source_and_id
        )
    except Exception as exc:
        logger.exception('Failed to resolve playlist {}', playlist_url)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    hidden = hidden_songs_for(playlist_name)
    entries = [
        t
        for t in tracks
        if isinstance(t, dict) and not hidden.hides_file(t.get('filename'))
    ]
    playlist_subdir = m3u.sanitize_playlist_name(playlist_name)
    organize = _organize_enabled()
    target, kept = m3u.write_m3u(
        state.downloader.download_dir,
        playlist_name,
        entries,
        playlist_subdir=None if organize else playlist_subdir,
    )
    if target is None:
        raise HTTPException(
            status_code=400, detail='No tracks resolved to a file on disk'
        )
    await asyncio.to_thread(
        download_playlist_cover,
        *source_and_id,
        target,
        state.settings,
    )
    return {'path': str(target), 'count': kept}


def _require_cookies_store() -> CookiesStore:
    if state.cookies_store is None:
        raise HTTPException(
            status_code=503, detail='Cookie storage is not ready yet'
        )
    return state.cookies_store


@router.get('/api/cookies')
def get_cookies_endpoint() -> dict[str, Any]:
    """Current cookie configuration, for the settings UI.

    ``locked`` means ``DOWNTIFY_COOKIES_FILE`` is set: that deployment
    manages its own cookie file, so uploads and deletions are refused.
    """
    return _require_cookies_store().status()


@router.post('/api/cookies')
async def upload_cookies_endpoint(request: Request) -> dict[str, Any]:
    """Store an uploaded Netscape ``cookies.txt``, replacing any previous one.

    The body is the raw file rather than a multipart form so Downtify
    doesn't need ``python-multipart`` just for this — a cookies.txt is
    plain text and never large.
    """
    store = _require_cookies_store()
    if store.is_locked():
        raise HTTPException(
            status_code=409,
            detail=(
                'Cookies are configured through the DOWNTIFY_COOKIES_FILE '
                'environment variable. Unset it to manage the file here.'
            ),
        )
    content = await request.body()
    if len(content) > MAX_COOKIES_BYTES:
        raise HTTPException(status_code=413, detail='File is too large')
    try:
        warnings = await asyncio.to_thread(store.save, content)
    except InvalidCookiesFile as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        logger.exception('Failed to store uploaded cookies file')
        raise HTTPException(
            status_code=500, detail=f'Could not save the file: {exc}'
        ) from exc
    # Tell the settings page right away whether the new jar is signed in,
    # instead of waiting for the next keep-alive run.
    spawn_task(
        asyncio.to_thread(cookie_refresh.refresh_cookies, store),
        name='cookie-check-after-upload',
    )
    return {**store.status(), 'warnings': warnings}


@router.post('/api/cookies/check')
async def check_cookies_endpoint() -> dict[str, Any]:
    """Run the cookie keep-alive now: rotate the session cookies, save the
    new values and report whether YouTube still sees a signed-in account
    (``health`` in the answer - see ``downtify/cookie_refresh.py``)."""
    store = _require_cookies_store()
    await asyncio.to_thread(cookie_refresh.refresh_cookies, store)
    return store.status()


@router.delete('/api/cookies')
async def delete_cookies_endpoint() -> dict[str, Any]:
    store = _require_cookies_store()
    if store.is_locked():
        raise HTTPException(
            status_code=409,
            detail=(
                'Cookies are configured through the DOWNTIFY_COOKIES_FILE '
                'environment variable. Unset it to manage the file here.'
            ),
        )
    try:
        deleted = await asyncio.to_thread(store.delete)
    except OSError as exc:
        logger.exception('Failed to delete stored cookies file')
        raise HTTPException(
            status_code=500, detail=f'Could not delete the file: {exc}'
        ) from exc
    return {**store.status(), 'deleted': deleted}


@router.get('/api/settings')
def get_settings_endpoint(client_id: str = Query('')) -> dict[str, Any]:
    return state.settings


@router.get('/api/fs/dirs')
def suggest_fs_dirs_endpoint(path: str = Query('')) -> dict[str, Any]:
    """Directory names that complete ``path`` as typed in Settings."""

    return {'dirs': suggest_directories(path)}


def _set_library_only(value: Any) -> None:
    if value is True and not library_only.enabled(state.settings):
        if any(
            j.get('status') in {'queued', 'downloading'}
            for j in state.download_jobs.values()
        ) or (state.upgrade_runner and state.upgrade_runner.busy()):
            raise HTTPException(
                status_code=409,
                detail='Wait for external music operations to finish before enabling library-only mode.',
            )
    library_only.policy.set_enabled(state.settings, value)


@router.post('/api/settings/update')
async def update_settings_endpoint(
    request: Request, client_id: str = Query('')
) -> dict[str, Any]:
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    before = json.dumps(state.settings, sort_keys=True, default=str)
    previous = json.loads(before)
    if isinstance(payload, dict):
        # Validated up front so a rejected save changes nothing.
        pending = {**state.settings, **payload}
        slskd_cfg = _effective_slskd_settings(pending)
        navidrome_cfg = _effective_navidrome_settings(pending)
        deemix_cfg = _effective_deemix_settings(pending)
        if deemix_cfg['enabled']:
            try:
                validate_deemix_settings(deemix_cfg)
            except DeemixError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from None
            external = effective_external_library(pending)
            folder = deemix_cfg['source_dir']
            if folder not in external['folders']:
                if len(external['folders']) >= 20:
                    raise HTTPException(
                        status_code=400, detail='Too many library folders'
                    )
                external['folders'].append(folder)
            payload = {**payload, 'external_library': external}
        _validate_integration_settings(
            slskd_cfg if 'slskd' in payload else {},
            navidrome_cfg if 'navidrome' in payload else {},
        )
        if 'library_only' in payload:
            _set_library_only(payload['library_only'])
        for key, raw_value in payload.items():
            if key not in DEFAULT_SETTINGS:
                continue
            if key == 'max_parallel_downloads':
                state.settings[key] = _clamp_parallel_downloads(raw_value)
            elif key == 'min_free_space_gb':
                state.settings[key] = disk_guard.min_free_gb({key: raw_value})
            elif key == 'download_retry_budget_minutes':
                state.settings[key] = _clamp_retry_budget(raw_value)
            elif key == 'download_delay_seconds':
                state.settings[key] = _clamp_download_delay(raw_value)
            elif key == 'max_track_duration_seconds':
                state.settings[key] = _clamp_track_duration(raw_value)
            elif key == 'external_sync_delay_seconds':
                state.settings[key] = _clamp_download_delay(raw_value)
            elif key == 'cover_resolution':
                state.settings[key] = _clamp_cover_resolution(raw_value)
            elif key == 'cover_min_resolution':
                state.settings[key] = _clamp_cover_min_resolution(raw_value)
            elif key == 'backup_interval_hours':
                state.settings[key] = backup.clamp_interval(raw_value)
            elif key == 'artist_watch_musicbrainz_kinds':
                state.settings[key] = _default_musicbrainz_kinds(
                    raw_value, state.settings.get(key)
                )
            elif key in {
                'cover_largest',
                'overwrite_keep_better',
                'match_folder_case',
                'write_replaygain',
                'verify_downloaded_audio',
                'artist_watch_deezer',
                'artist_watch_musicbrainz',
                'artist_watch_complete_albums',
                'aurral_enabled',
                'per_user_library',
                'discover_navidrome_plays',
            }:
                state.settings[key] = raw_value is True
            elif key == 'ui_language':
                # Not a language code: the saved one stays.
                state.settings[key] = _clean_ui_language(raw_value) or (
                    state.settings.get(key, '')
                )
            elif key == 'slskd':
                # The parallel limit is derived from max_parallel_downloads,
                # not stored with slskd's own options.
                state.settings[key] = {
                    k: v
                    for k, v in slskd_cfg.items()
                    if k != 'max_parallel_downloads'
                }
            elif key == 'navidrome':
                state.settings[key] = navidrome_cfg
            elif key == 'avoid_formats':
                state.settings[key] = normalize_formats(
                    raw_value,
                    exclude=[
                        payload.get('format') or state.settings['format']
                    ],
                )
            elif key == 'navidrome_ratings':
                state.settings[key] = navidrome_ratings.effective_settings(
                    raw_value
                )
            elif key == 'deemix':
                state.settings[key] = deemix_cfg
            elif key == 'external_library':
                state.settings[key] = effective_external_library({
                    'external_library': raw_value
                    if isinstance(raw_value, dict)
                    else {}
                })
            elif key == 'lyrics_lrc_beside':
                state.settings[key] = lyrics.coerce_bool(raw_value, True)
            elif key == 'download_music_videos':
                state.settings[key] = raw_value is True
            elif key == 'music_video_name':
                state.settings[key] = music_video.clean_template(raw_value)
            elif key == 'music_video_format':
                state.settings[key] = music_video.clean_format(raw_value)
            elif key == 'lyrics_lrc_dir':
                state.settings[key] = str(raw_value or '').strip()
            else:
                state.settings[key] = raw_value
        if {'audio_providers', 'slskd', 'deemix'} & set(payload):
            state.settings['audio_providers'] = _effective_audio_providers(
                state.settings
            )
            if state.settings['audio_providers'] != (
                _effective_audio_providers(previous)
            ):
                # Other sources may have what failed: every failing
                # watch song is tried on its next check.
                _start_retry_waits_over('the audio sources changed')
        if 'format' in payload:
            # The Downloads format can't be one to avoid.
            state.settings['avoid_formats'] = normalize_formats(
                state.settings.get('avoid_formats'),
                exclude=[state.settings['format']],
            )
        if state.downloader is not None:
            state.downloader.deemix_settings = deemix_cfg
            if {
                'audio_providers',
                'slskd',
                'deemix',
                'max_parallel_downloads',
                'avoid_formats',
                'format',
            } & set(payload):
                state.downloader.slskd_settings = (
                    state.downloader._normalize_slskd_settings(
                        _effective_slskd_settings(state.settings)
                    )
                )
                state.downloader.slskd_settings['output_dir'] = str(
                    state.downloader.download_dir
                )
                state.downloader.audio_providers = _effective_audio_providers(
                    state.settings
                )
            fmt = payload.get('format')
            if isinstance(fmt, str) and fmt:
                state.downloader.audio_format = fmt
            bitrate = payload.get('bitrate')
            if isinstance(bitrate, str) and bitrate:
                state.downloader.audio_bitrate = bitrate
            output = payload.get('output')
            if isinstance(output, str) and output:
                state.downloader.output_template = output.replace(
                    '.{output-ext}', ''
                )
            if 'lyrics_providers' in payload or 'download_lyrics' in payload:
                state.downloader.lyrics_providers = (
                    _effective_lyrics_providers(state.settings)
                )
            if 'lyrics_synced_only' in payload:
                state.downloader.lyrics_synced_only = bool(
                    state.settings.get('lyrics_synced_only')
                )
            if 'organize_by_artist' in payload:
                state.downloader.organize_by_artist = bool(
                    payload['organize_by_artist']
                )
            if 'organize_by_album' in payload:
                state.downloader.organize_by_album = bool(
                    payload['organize_by_album']
                )
            if 'match_folder_case' in payload:
                state.downloader.match_folder_case = state.settings[
                    'match_folder_case'
                ]
            if 'download_cover_art' in payload:
                state.downloader.download_cover_art = bool(
                    payload['download_cover_art']
                )
            if 'cover_min_resolution' in payload:
                state.downloader.cover_min_resolution = state.settings[
                    'cover_min_resolution'
                ]
            if 'cover_largest' in payload:
                state.downloader.cover_largest = state.settings[
                    'cover_largest'
                ]
            if 'write_isrc' in payload:
                state.downloader.write_isrc = bool(
                    state.settings['write_isrc']
                )
            if 'write_replaygain' in payload:
                state.downloader.write_replaygain = state.settings[
                    'write_replaygain'
                ]
            if 'verify_downloaded_audio' in payload:
                state.downloader.verify_downloaded_audio = state.settings[
                    'verify_downloaded_audio'
                ]
            if 'overwrite_existing_files' in payload:
                state.downloader.overwrite_existing_files = bool(
                    payload['overwrite_existing_files']
                )
            if 'overwrite_keep_better' in payload:
                state.downloader.overwrite_keep_better = state.settings[
                    'overwrite_keep_better'
                ]
            if 'max_track_duration_seconds' in payload:
                state.downloader.max_track_duration_seconds = state.settings[
                    'max_track_duration_seconds'
                ]
        if 'max_parallel_downloads' in payload:
            state.download_semaphore = asyncio.Semaphore(
                state.settings['max_parallel_downloads']
            )
            reset_slskd_parallelism(_effective_slskd_settings(state.settings))
        if 'cover_resolution' in payload:
            providers.set_cover_resolution(state.settings['cover_resolution'])
        if 'cover_min_resolution' in payload:
            providers.set_cover_minimum(state.settings['cover_min_resolution'])
        if 'external_library' in payload:
            invalidate_library_paths_cache()
            _unmap_removed_extra_folders(previous, state.settings)
        normalize_lyrics_location(state.settings)
        bind_lrc_resolver()
    if state.settings_path is not None:
        _save_settings(state.settings_path, state.settings)
    after = json.loads(json.dumps(state.settings, sort_keys=True, default=str))
    # Names only: values may be passwords and API keys. The page telling
    # the server its language isn't somebody changing settings.
    changed = sorted(
        key
        for key in after
        if after.get(key) != previous.get(key) and key != 'ui_language'
    )
    if changed:
        await log_activity(
            request, 'settings_changed', ', '.join(changed), {'keys': changed}
        )
    if before != json.dumps(
        state.settings, sort_keys=True, default=str
    ) and previous.get('library_only', False) != state.settings.get(
        'library_only', False
    ):
        await state.connections.broadcast({
            'type': 'music_policy_changed',
            'library_only': library_only.enabled(state.settings),
        })
    return state.settings


async def _json_object(request: Request) -> dict[str, Any]:
    try:
        payload = await request.json()
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


@router.post('/api/deemix/test')
async def test_deemix_endpoint(request: Request) -> dict[str, Any]:
    """Test the unsaved Deemix form without adding any queue item."""
    payload = await _json_object(request)
    cfg = normalize_deemix_settings(payload or state.settings.get('deemix'))
    return await asyncio.to_thread(check_deemix, cfg)


@router.post('/api/slskd/test')
async def test_slskd_endpoint(request: Request) -> dict[str, Any]:
    """Try a slskd configuration without saving it.

    The body is the ``slskd`` settings object as it stands in the form; an
    empty body tests the saved one. A failed test is a normal answer, not
    an error: ``{ok, server, checks: [{id, status, code, detail}]}``.
    """

    payload = await _json_object(request)
    saved = state.settings.get('slskd')
    cfg = _effective_slskd_settings({
        **state.settings,
        'slskd': payload or (saved if isinstance(saved, dict) else {}),
    })
    return await asyncio.to_thread(integration_check.check_slskd, cfg)


@router.post('/api/navidrome/test')
async def test_navidrome_endpoint(request: Request) -> dict[str, Any]:
    """Try a Navidrome configuration without saving it.

    Same shape as ``POST /api/slskd/test``, with the ``navidrome`` settings
    object as the body.
    """

    payload = await _json_object(request)
    saved = state.settings.get('navidrome')
    cfg = _effective_navidrome_settings({
        **state.settings,
        'navidrome': payload or (saved if isinstance(saved, dict) else {}),
    })
    return await asyncio.to_thread(integration_check.check_navidrome, cfg)


@router.post('/api/proxy/test')
async def test_proxy_endpoint() -> dict[str, Any]:
    """Check the configured outbound proxy without exposing its egress IP."""

    return await asyncio.to_thread(integration_check.check_outbound_proxy)


# ---------------------------------------------------------------------------
# Liked songs
# ---------------------------------------------------------------------------


def _require_likes() -> LikedTracks:
    if state.likes is None:
        raise HTTPException(status_code=500, detail='Likes not ready')
    return state.likes


def _admin_like_scope() -> set[int]:
    """Whose likes the shared playlist file holds: every admin's, plus
    pre-feature rows (``user_id`` ``0``, made when likes belonged to
    whoever ran the single-user server)."""

    ids = {0}
    try:
        users = state.auth.users if state.auth is not None else None
        for user in users.list() if users is not None else []:
            if user.get('role') == 'admin':
                ids.add(int(user['id']))
    except Exception:
        logger.opt(exception=True).debug('Could not resolve the admin set')
    return ids


def _sync_liked_playlist() -> None:
    """Rewrite (or remove) the liked songs playlist to match the likes."""

    if state.likes is None or state.downloader is None:
        return
    ctx = library_context()
    try:
        sync_liked_playlist(
            state.likes,
            ctx.download_dir,
            ctx.slskd_dir,
            ctx.extra_dirs,
            user_ids=_admin_like_scope(),
        )
    except Exception:
        logger.exception('Liked songs playlist sync failed')


_LIBRARY_ANNOUNCE_DELAY = 2.0
# The pending "library changed" broadcast, if one is scheduled.
_library_announce: dict[str, Optional[asyncio.TimerHandle]] = {'timer': None}


def _broadcast_library_changed() -> None:
    _library_announce['timer'] = None
    spawn_task(
        state.connections.broadcast({'type': 'library_changed'}),
        name='library-changed',
    )


def _schedule_library_changed() -> None:
    loop = state.loop
    if loop is None or _library_announce['timer'] is not None:
        return
    _library_announce['timer'] = loop.call_later(
        _LIBRARY_ANNOUNCE_DELAY, _broadcast_library_changed
    )


def announce_library_changed() -> None:
    """Tell connected clients (the apps) the library changed, so they
    sync - at most once every couple of seconds, however many files a
    batch download adds. Safe from any thread."""

    loop = state.loop
    if loop is None:
        return
    loop.call_soon_threadsafe(_schedule_library_changed)


add_invalidation_listener(announce_library_changed)


def _announce_likes() -> None:
    """Tell open pages the likes changed, from any thread."""

    loop = state.loop
    if loop is None or state.likes is None:
        return
    asyncio.run_coroutine_threadsafe(
        state.connections.broadcast({
            'type': 'likes',
            'count': state.likes.count(),
        }),
        loop,
    )


def _clear_likes(user_id: Optional[int] = None) -> int:
    likes = _require_likes()
    cleared = likes.clear(user_id)
    _sync_liked_playlist()
    _announce_likes()
    return cleared


def likes_scope(request: Request) -> Optional[int]:
    """Whose likes *request* sees: ``None`` (everyone's) for an admin."""

    return None if request_is_admin(request) else request_user_id(request)


@router.get('/api/likes')
def get_likes(request: Request) -> dict[str, Any]:
    """The liked files, newest like first, and the playlist's name.

    ``files`` are library paths, the same ones ``GET /tracks`` uses.
    A user sees their own hearts; an admin sees everyone's.
    """

    likes = _require_likes()
    files = likes.paths(likes_scope(request))
    return {
        'files': files,
        'count': len(files),
        'playlist': m3u.sanitize_playlist_name(LIKED_PLAYLIST_NAME),
    }


@router.put('/api/likes')
async def set_like(request: Request) -> dict[str, Any]:
    """Like or unlike one library file: ``{file, liked}``.

    Idempotent — sending the state you want twice changes nothing — so a
    client can retry a tap that may not have arrived. Liking needs a file
    that is in the library; unliking accepts any path, so a heart on a
    file that has since vanished can still be cleared. The heart belongs
    to whoever tapped it.
    """

    payload = await _json_object(request)
    file = str(payload.get('file') or '').strip().replace('\\', '/')
    if not file:
        raise HTTPException(status_code=400, detail='file is required')
    liked = bool(payload.get('liked', True))
    result = await apply_like(file, liked, user_id=request_user_id(request))
    await log_activity(request, 'like' if liked else 'unlike', file)
    return result


async def apply_like(
    file: str, liked: bool, user_id: int = 0
) -> dict[str, Any]:
    """Like or unlike a library path (``PUT /api/likes`` and, by track
    id, ``PUT /api/v1/likes``)."""

    likes = _require_likes()

    if liked:
        full = resolve_library_file(file, library_context())
        if full is None:
            raise HTTPException(status_code=404, detail='File not found')
        meta = await asyncio.to_thread(read_audio_metadata, full)
        changed = await asyncio.to_thread(
            lambda: likes.like(
                file,
                content_key=content_key_for(full),
                title=str(meta.get('title') or full.stem),
                artist=str(meta.get('artist') or ''),
                duration=float(meta.get('duration') or 0.0),
                user_id=user_id,
            )
        )
    else:
        changed = await asyncio.to_thread(likes.unlike, file, user_id)

    if changed:
        await asyncio.to_thread(_sync_liked_playlist)
        _announce_likes()
    scope = None if user_id in _admin_like_scope() else user_id
    return {'file': file, 'liked': liked, 'count': likes.count(scope)}


@router.post('/api/likes/clear')
async def clear_likes_endpoint(request: Request) -> dict[str, Any]:
    """Unlike everything of one's own (everything for an admin), which
    also takes the playlist away.

    Only the hearts and the playlist file go; no song is deleted.
    """

    cleared = await asyncio.to_thread(_clear_likes, likes_scope(request))
    return {'cleared': cleared, 'count': 0}


# ── Discover ─────────────────────────────────────────────────────────
def _require_discover() -> DiscoverStore:
    if state.discover is None:
        raise HTTPException(status_code=500, detail='Discover store not ready')
    return state.discover


def _discover_inputs(
    request: Request, store: DiscoverStore, library: list[Any]
) -> tuple[Any, list[Any]]:
    """The listens and library Discover weighs for *request*: with
    *Use Navidrome plays in Discover* on, an admin's also have the
    Navidrome account's plays and starred songs (see
    :mod:`downtify.navidrome_listens`). Unchanged otherwise."""

    if state.settings.get(
        'discover_navidrome_plays'
    ) is not True or not request_is_admin(request):
        return store, library
    cfg = _effective_navidrome_settings(state.settings)
    if not cfg['enabled'] or not NavidromeClient(cfg).configured():
        return store, library
    taste = navidrome_taste(cfg, NavidromeClient)
    if not taste:
        return store, library
    return (
        StoreWithNavidrome(store, taste['listens']),
        with_starred(library, taste['starred']),
    )


@router.post('/api/discover')
async def discover_endpoint(request: Request) -> dict[str, Any]:
    """Artists the library doesn't have yet, suggested from the ones it
    does (see ``downtify.discover``).

    Body ``{library: [{name, tracks, liked}]}``: every library artist with
    its track and liked-track counts, as the Library page groups them. The
    server adds how often each was listened to, and leaves out the library
    and the block list. A Deezer failure for some seeds isn't an error -
    the rest still count, and ``partial`` says so.
    """

    if library_only.enabled(state.settings):
        return local_discovery_for_request(request)
    store = _require_discover()
    payload = await _json_object(request)
    library = payload.get('library')
    if not isinstance(library, list):
        raise HTTPException(status_code=400, detail='library is required')
    store, library = await asyncio.to_thread(
        _discover_inputs, request, store, library
    )
    return await asyncio.to_thread(
        recommendations, store, library, user_id=request_user_id(request)
    )


@router.post('/api/discover/collections')
async def discover_collections_endpoint(request: Request) -> dict[str, Any]:
    """Albums and playlists for the library (see
    ``downtify.discover.collections``).

    Body: the same ``library`` as ``POST /api/discover``, plus ``albums``
    (``{artist, title}`` per library album) and ``playlist_ids`` (Spotify
    ids of downloaded playlists), both left out of the answer.
    """

    if library_only.enabled(state.settings):
        return local_discovery_for_request(request)
    store = _require_discover()
    payload = await _json_object(request)
    library = payload.get('library')
    if not isinstance(library, list):
        raise HTTPException(status_code=400, detail='library is required')
    store, library = await asyncio.to_thread(
        _discover_inputs, request, store, library
    )
    albums = payload.get('albums')
    playlist_ids = payload.get('playlist_ids')
    return await asyncio.to_thread(
        collections,
        store,
        library,
        albums if isinstance(albums, list) else [],
        playlist_ids if isinstance(playlist_ids, list) else [],
    )


def _list_field(payload: dict[str, Any], name: str) -> list[Any]:
    value = payload.get(name)
    return value if isinstance(value, list) else []


@router.post('/api/discover/collections/deezer')
async def discover_deezer_collections_endpoint(
    request: Request,
) -> dict[str, Any]:
    """Albums and playlists for the library from Deezer alone - the web
    page's first answer (see ``downtify.discover.deezer_collections``).

    Body: what ``POST /api/discover/collections`` takes, plus
    ``playlist_names`` (the library's playlist names, so a Deezer playlist
    already downloaded isn't suggested).
    """

    if library_only.enabled(state.settings):
        return local_discovery_for_request(request)
    store = _require_discover()
    payload = await _json_object(request)
    library = payload.get('library')
    if not isinstance(library, list):
        raise HTTPException(status_code=400, detail='library is required')
    store, library = await asyncio.to_thread(
        _discover_inputs, request, store, library
    )
    return await asyncio.to_thread(
        deezer_collections,
        store,
        library,
        _list_field(payload, 'albums'),
        _list_field(payload, 'playlist_names'),
    )


@router.post('/api/discover/collections/spotify')
async def discover_spotify_collections_endpoint(
    request: Request,
) -> dict[str, Any]:
    """What Spotify adds to the Deezer answer, its albums matched to Deezer
    - the web page's second answer (see
    ``downtify.discover.spotify_collections``).

    Body: what ``POST /api/discover/collections`` takes, plus ``shown``
    (the album ``key``\\ s the page already shows, left out unmatched).
    """

    if library_only.enabled(state.settings):
        return {
            'source': 'library',
            'albums': [],
            'more_albums': [],
            'playlists': [],
            'partial': False,
        }
    store = _require_discover()
    payload = await _json_object(request)
    library = payload.get('library')
    if not isinstance(library, list):
        raise HTTPException(status_code=400, detail='library is required')
    store, library = await asyncio.to_thread(
        _discover_inputs, request, store, library
    )
    return await asyncio.to_thread(
        spotify_collections,
        store,
        library,
        _list_field(payload, 'albums'),
        _list_field(payload, 'playlist_ids'),
        _list_field(payload, 'shown'),
    )


@router.get('/api/preview')
async def song_preview_endpoint(
    artist: str = Query(...),
    title: str = Query(...),
    duration: Optional[float] = Query(None),
) -> dict[str, str]:
    """A song's 30 s preview clip from Deezer, for a song without one of
    its own (a YouTube Music result, a long Spotify playlist's later
    tracks). ``""`` when Deezer has no song by that artist with that
    title; ``503`` when Deezer couldn't be asked."""

    try:
        url = await asyncio.to_thread(
            deezer.find_track_preview, artist, title, duration
        )
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {'preview_url': url}


@router.get('/api/buy')
async def buy_links_endpoint(
    artist: str = Query('', max_length=200),
    title: str = Query('', max_length=300),
    album: str = Query('', max_length=300),
    country: str = Query('', max_length=8),
) -> dict[str, Any]:
    """Where to buy a song (``title``), an album (``album``, no title) or
    an artist's music (``artist`` alone), to support the artist - see
    :mod:`downtify.buy_links`. ``country`` (two letters, ``US`` by
    default) picks the iTunes store. ``{kind, query, links}``."""

    artist = artist.strip()
    if not artist:
        raise HTTPException(status_code=400, detail='artist is required')
    website = await asyncio.to_thread(_artist_website, artist)
    return await asyncio.to_thread(
        buy_links,
        artist,
        title,
        album,
        country=country,
        website=website,
    )


def _artist_website(name: str) -> str:
    """The website in *name*'s saved profile (``''`` without one; a
    profile is never fetched for this)."""

    try:
        profile = artist_profile.load_profile(
            _artist_profile_download_dir(), name
        )
    except Exception:
        logger.opt(exception=True).debug('Could not read profile of {}', name)
        return ''
    return str((profile.get('social') or {}).get('website') or '')


@router.get('/api/similar/tracks')
async def similar_tracks_endpoint(
    artist: str = Query('', max_length=200),
    track: str = Query('', max_length=200),
    limit: int = Query(20, ge=1, le=50),
    request: Request = None,
) -> dict[str, Any]:
    """Tracks similar to *track* by *artist*, from YouTube Music's own
    radio mix for the track (see
    ``downtify.providers.youtube_similar_tracks``). Either *artist*
    or *track* alone is enough for a seed.

    Response ``{artist, track, source, tracks}`` - downloadable song
    rows plus ``match``. ``502`` when YouTube Music can't be used.
    """

    if library_only.enabled(state.settings):
        return library_only.similar(
            entries_for_request(request), artist, track, limit
        )
    try:
        return await asyncio.to_thread(
            providers.youtube_similar_tracks,
            artist,
            track,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get('/api/stream')
async def stream_endpoint(
    video_id: str = Query(..., min_length=1, max_length=64),
) -> dict[str, str]:
    """A track's full audio as a fresh direct URL (``?video_id=``).

    What plays in the built-in player when the song behind a row isn't
    downloaded yet: no download, no tags, nothing stored. The URL is
    short-lived and bound to this server's network, so it is fetched
    on demand and never cached or persisted - ask again rather than
    storing it. ``400`` for a malformed id, ``503`` when YouTube can't
    be reached or refuses (including age-gated tracks without usable
    cookies - see Settings > YouTube cookies).
    """

    try:
        vid = stream.clean_video_id(video_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        cookies = await asyncio.to_thread(
            stream.resolve_cookies_file, state.cookies_store
        )
        resolved = await asyncio.to_thread(
            stream.stream_url_for_video, vid, cookies_file=cookies
        )
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {'url': resolved['url']}


@router.get('/api/stream/file')
async def stream_file_endpoint(
    request: Request,
    video_id: str = Query(..., min_length=1, max_length=64),
    duration: float = Query(0, ge=0),
) -> FileResponse:
    """A track's full audio, downloaded once and served from this server.

    ``GET /api/stream/file?video_id=`` is what the web player behind a
    song that isn't downloaded yet plays: the first request downloads
    the audio into ``/data/stream_cache`` (concurrent requests for the
    same video share one download), later ones are served from disk.
    Served with seeking support, pruned least-recently-used past
    ``DOWNTIFY_STREAM_CACHE_MB`` (see ``downtify.stream``). ``duration``
    (seconds, when the caller knows it) refuses long tracks before any
    download; the served file is probed either way. ``400`` for a
    malformed id or a track past the duration limit (Settings →
    Downloads), ``503`` when YouTube can't provide the audio.
    """

    try:
        vid = stream.clean_video_id(video_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    limit = _max_track_duration_seconds()
    if limit and duration > limit:
        raise HTTPException(
            status_code=400, detail=stream.too_long_detail(limit)
        )
    cache = state.stream_cache
    if cache is None:
        raise HTTPException(
            status_code=503, detail='Streaming is not ready yet'
        )
    cookies = stream.resolve_cookies_file(state.cookies_store)
    was_cached = await asyncio.to_thread(cache.cached_path, vid) is not None
    try:
        path = await cache.get(vid, cookies_file=cookies, max_seconds=limit)
    except TrackTooLongError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not was_cached:
        record_stream_fetch_traffic(path, request_user_id(request))
    return FileResponse(
        str(path),
        media_type=stream.media_type_for(path),
        filename=f'{vid}{path.suffix}',
    )


async def _prefetch_stream_video(
    cache: StreamCache,
    video_id: str,
    cookies_file: str,
    max_seconds: Optional[int] = None,
) -> None:
    """Cache one video's audio in the background (never raises)."""

    try:
        await cache.get(
            video_id, cookies_file=cookies_file, max_seconds=max_seconds
        )
    except Exception:
        logger.debug('Stream prefetch failed for videoId={}', video_id)


@router.post('/api/stream/prefetch')
async def stream_prefetch_endpoint(request: Request) -> dict[str, bool]:
    """Start caching a video's audio without waiting for it.

    Body ``{video_id}``; answers ``{queued: true}`` at once while the
    download continues detached, so the player can warm the next track
    up while the current one is still loading. ``400`` for a malformed
    id, ``503`` when streaming isn't ready.
    """

    payload = await _json_object(request)
    try:
        vid = stream.clean_video_id(payload.get('video_id'))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    cache = state.stream_cache
    if cache is None:
        raise HTTPException(
            status_code=503, detail='Streaming is not ready yet'
        )
    cookies = stream.resolve_cookies_file(state.cookies_store)
    spawn_task(
        _prefetch_stream_video(
            cache, vid, cookies, _max_track_duration_seconds()
        ),
        name=f'stream-prefetch-{vid}',
    )
    return {'queued': True}


@router.post('/api/discover/listens')
async def record_listen_endpoint(request: Request) -> dict[str, Any]:
    """Count one listen to ``{artist}`` - sent by the player once a track
    has played long enough to count.

    An app may also send ``track_id`` instead of ``artist`` (the track's
    album artist is used), ``played_at`` (ISO 8601, for plays it reports
    after being offline; a future time counts as now) and ``play_id``
    (the same play reported twice counts once).

    Each counted listen also goes into the account's play history (the
    Stats page, :mod:`downtify.play_history`), with the song's title,
    album, genre and length: from the library for a ``track_id`` or a
    library ``file`` the web player sends, else the ``title``,
    ``album``, ``genre`` and ``duration`` in the body. The answer stays
    Discover's row, as before.
    """

    store = _require_discover()
    payload = await _json_object(request)
    artist = str(payload.get('artist') or '')
    track_id = str(payload.get('track_id') or '')
    library_row: Optional[dict[str, Any]] = None
    if track_id and state.library_sync is not None:
        library_row = await asyncio.to_thread(
            state.library_sync.row_for, track_id
        )
    if not artist and track_id:
        artist = str((library_row or {}).get('album_artist') or '')
    when = _played_at(payload.get('played_at'))
    play_id = str(payload.get('play_id') or '').strip()
    user_id = request_user_id(request)
    row = await asyncio.to_thread(
        store.record_listen, artist, when, play_id, user_id
    )
    if row is None:
        raise HTTPException(status_code=400, detail='artist is required')
    await asyncio.to_thread(
        _note_play, payload, artist, library_row, when, play_id, user_id
    )
    return row


def _library_row_for_file(file: Any) -> Optional[dict[str, Any]]:
    """The ``/tracks`` row of the library file a player names, or
    ``None`` (not text, too long, not a library audio file)."""

    if not isinstance(file, str) or not file.strip() or len(file) > 4096:
        return None
    rows = list_entries_for_stored_paths(library_context(), [file])
    return rows[0] if rows else None


def _note_play(
    payload: dict[str, Any],
    artist: str,
    library_row: Optional[dict[str, Any]],
    when: Optional[datetime],
    play_id: str,
    user_id: int,
) -> None:
    """Add a listen Discover just counted to the account's play history
    (see :mod:`downtify.play_history`). The song's title, album, genre
    and length come from the library when the report names a library
    file (``file``) or track (``track_id``), else from the report itself;
    a field of the wrong type is ignored. Best effort: never fails the
    listen it runs next to."""

    history = state.play_history
    if history is None or not user_id:
        return
    try:
        song = library_row or _library_row_for_file(payload.get('file'))

        def field(name: str) -> Any:
            return (song or {}).get(name) or payload.get(name)

        history.record(
            user_id,
            play_row(
                artist=artist,
                title=field('title'),
                album=field('album'),
                genre=field('genre'),
                seconds=field('duration'),
            ),
            when,
            clean_play_id(play_id),
        )
    except Exception:
        logger.opt(exception=True).warning(
            'Could not add a listen to the play history of user {}', user_id
        )


def _played_at(value: Any) -> Optional[datetime]:
    """``played_at`` from a listen report: ``None`` (now) when missing,
    unreadable or in the future."""

    if not value:
        return None
    try:
        when = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return None if when > datetime.now(timezone.utc) else when


@router.delete('/api/discover/listens')
async def clear_listens_endpoint(request: Request) -> dict[str, Any]:
    """Forget every counted listen of one's own. The library and likes
    are untouched."""

    store = _require_discover()
    scope = None if request_is_admin(request) else request_user_id(request)
    cleared = await asyncio.to_thread(store.clear_listens, scope)
    return {'cleared': cleared}


@router.get('/api/discover/blocked')
async def blocked_artists_endpoint(request: Request) -> list[dict[str, Any]]:
    store = _require_discover()
    scope = None if request_is_admin(request) else request_user_id(request)
    return await asyncio.to_thread(store.blocked, scope)


@router.post('/api/discover/blocked')
async def block_artist_endpoint(request: Request) -> dict[str, Any]:
    """Never suggest ``{name}`` again. Blocking twice is a no-op."""

    store = _require_discover()
    payload = await _json_object(request)
    row = await asyncio.to_thread(
        store.block, str(payload.get('name') or ''), request_user_id(request)
    )
    if row is None:
        raise HTTPException(status_code=400, detail='name is required')
    return row


@router.delete('/api/discover/blocked')
async def unblock_artist_endpoint(
    request: Request, name: str = Query(...)
) -> dict[str, Any]:
    store = _require_discover()
    scope = None if request_is_admin(request) else request_user_id(request)
    removed = await asyncio.to_thread(store.unblock, name, scope)
    return {'name': name, 'removed': removed}


# ── Podcasts ─────────────────────────────────────────────────────────
def _require_podcasts() -> PodcastStore:
    if state.podcasts is None:
        raise HTTPException(status_code=500, detail='Podcast store not ready')
    return state.podcasts


def _podcast_watch(
    feed_url: str, user_id: Optional[int] = None
) -> Optional[MonitoredPlaylist]:
    db = state.monitor_db
    if db is None:
        return None
    return db.get_by_spotify_id(feed_url, user_id)


def _podcast_show_for_request(
    show_id: int, request: Optional[Request]
) -> Optional[dict[str, Any]]:
    """The show when *request* may open it (own or admin's)."""

    podcasts = state.podcasts
    if podcasts is None:
        return None
    show = podcasts.get_show(show_id)
    if show is None:
        return None
    if request_is_admin(request):
        return show
    user_id = request_user_id(request)
    if user_id and int(show.get('user_id') or 0) == user_id:
        return show
    return None


def _podcast_episode_for_request(
    episode_id: int, request: Optional[Request]
) -> Optional[dict[str, Any]]:
    """The episode (with its show) when *request* may open it."""

    podcasts = state.podcasts
    if podcasts is None:
        return None
    episode = podcasts.get_episode(episode_id)
    if episode is None:
        return None
    show = _podcast_show_for_request(episode['show_id'], request)
    if show is None:
        return None
    return episode


def _show_payload(
    show: dict[str, Any],
    watch: Optional[MonitoredPlaylist],
    user_id: int = 0,
) -> dict[str, Any]:
    episodes = (
        state.podcasts.list_episodes(show['id'], user_id=user_id)
        if state.podcasts
        else []
    )
    downloaded = sum(
        1 for e in episodes if e['filename'] and not e['dismissed']
    )
    return {
        **show,
        'watch_id': watch.id if watch else None,
        'interval_minutes': watch.interval_minutes if watch else None,
        'enabled': watch.enabled if watch else None,
        'last_checked': watch.last_checked if watch else None,
        'episode_count': len(episodes),
        'downloaded_count': downloaded,
    }


@router.post('/api/podcasts/resolve')
async def resolve_podcast(request: Request) -> dict[str, Any]:
    """Preview a podcast from a pasted link, before subscribing.

    Accepts a direct RSS feed URL or a Spotify show/episode link (see
    ``downtify.podcasts`` for how the latter is matched to a feed). Use
    ``GET /api/podcasts/search`` for free-text search instead.
    """

    payload = await _json_object(request)
    url = str(payload.get('url') or '').strip()
    if not url:
        raise HTTPException(status_code=400, detail='url is required')

    matched_guid = None
    if spotify.parse_spotify_url(url) is not None:
        try:
            feed, matched_guid = await asyncio.to_thread(
                resolve_spotify_podcast, url
            )
        except PodcastFeedNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail=(
                    f'"{exc.show_name}" has no public RSS feed — likely a '
                    'Spotify-exclusive show, which Downtify cannot download'
                ),
            ) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    else:
        try:
            feed = await asyncio.to_thread(fetch_feed, url)
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail='Could not read a podcast feed from that link',
            ) from exc
        if not feed.episodes and not feed.name:
            raise HTTPException(
                status_code=400,
                detail='That link is not a podcast RSS feed',
            )

    scope = None if request_is_admin(request) else request_user_id(request)
    existing = await asyncio.to_thread(_podcast_watch, feed.feed_url, scope)
    if existing is None and not request_is_admin(request):
        podcasts = _require_podcasts()
        show = await asyncio.to_thread(
            podcasts.get_show_by_feed_url, feed.feed_url, scope
        )
        subscribed = show is not None
    else:
        subscribed = existing is not None
    return {
        'show': {
            'name': feed.name,
            'author': feed.author,
            'description': feed.description,
            'artwork_url': feed.artwork_url,
            'feed_url': feed.feed_url,
            'source_url': url,
        },
        'episodes': [vars(e) for e in feed.episodes],
        'matched_episode_guid': matched_guid,
        'already_subscribed': subscribed,
    }


@router.get('/api/podcasts/search')
async def search_podcasts_endpoint(q: str = '') -> dict[str, Any]:
    """Free-text podcast search, via the iTunes podcast directory."""

    results = await asyncio.to_thread(search_shows, q, 10)
    return {'results': results}


@router.post('/api/podcasts/subscribe')
async def subscribe_podcast(request: Request) -> dict[str, Any]:
    """Subscribe to a show resolved with ``POST /api/podcasts/resolve``.

    Subscriptions belong to whoever subscribes (an admin sees every
    show); the same feed subscribed twice lands in two folders.
    """

    podcasts = _require_podcasts()
    db = _require_monitor_db()
    user_id = request_user_id(request)
    payload = await _json_object(request)
    feed_url = str(payload.get('feed_url') or '').strip()
    name = str(payload.get('name') or '').strip()
    if not feed_url or not name:
        raise HTTPException(
            status_code=400, detail='feed_url and name are required'
        )
    if (
        await asyncio.to_thread(db.get_by_spotify_id, feed_url, user_id)
        is not None
    ):
        raise HTTPException(
            status_code=409, detail='Already subscribed to this podcast'
        )
    retention = max(0, int(payload.get('retention') or 0))
    interval_minutes = int(payload.get('interval_minutes') or 720)

    show = await asyncio.to_thread(
        podcasts.add_show,
        feed_url,
        name,
        author=str(payload.get('author') or ''),
        description=str(payload.get('description') or ''),
        artwork_url=str(payload.get('artwork_url') or ''),
        source_url=str(payload.get('source_url') or feed_url),
        retention=retention,
        user_id=user_id,
    )
    watch = await asyncio.to_thread(
        db.add_playlist,
        feed_url,
        name,
        str(payload.get('source_url') or feed_url),
        interval_minutes,
        KIND_PODCAST,
        user_id=user_id,
    )
    _start_initial_check(watch, db)
    return _show_payload(show, watch, user_id)


@router.get('/api/podcasts/shows')
async def list_podcast_shows(request: Request) -> list[dict[str, Any]]:
    podcasts = _require_podcasts()
    scope = None if request_is_admin(request) else request_user_id(request)
    shows = await asyncio.to_thread(podcasts.list_shows, scope)
    user_id = request_user_id(request)
    return [
        _show_payload(s, _podcast_watch(s['feed_url'], user_id), user_id)
        for s in shows
    ]


@router.get('/api/podcasts/shows/{show_id}')
async def get_podcast_show(request: Request, show_id: int) -> dict[str, Any]:
    show = _podcast_show_for_request(show_id, request)
    if show is None:
        raise HTTPException(status_code=404, detail='Show not found')
    user_id = request_user_id(request)
    return _show_payload(
        show, _podcast_watch(show['feed_url'], user_id), user_id
    )


@router.get('/api/podcasts/shows/{show_id}/episodes')
async def list_podcast_episodes(
    request: Request, show_id: int, include_dismissed: bool = False
) -> dict[str, Any]:
    show = _podcast_show_for_request(show_id, request)
    if show is None:
        raise HTTPException(status_code=404, detail='Show not found')
    podcasts = _require_podcasts()
    user_id = request_user_id(request)
    episodes = await asyncio.to_thread(
        podcasts.list_episodes,
        show_id,
        include_dismissed=include_dismissed,
        user_id=user_id,
    )
    return {'show': show, 'episodes': episodes}


@router.patch('/api/podcasts/shows/{show_id}')
async def update_podcast_show(
    show_id: int, request: Request
) -> dict[str, Any]:
    show = _podcast_show_for_request(show_id, request)
    if show is None:
        raise HTTPException(status_code=404, detail='Show not found')
    podcasts = _require_podcasts()
    payload = await _json_object(request)

    if 'retention' in payload:
        show = await asyncio.to_thread(
            podcasts.update_show,
            show_id,
            retention=max(0, int(payload['retention'] or 0)),
        )
        if show is None:
            raise HTTPException(status_code=404, detail='Show not found')

    user_id = request_user_id(request)
    scope = None if request_is_admin(request) else user_id
    watch = _podcast_watch(show['feed_url'], scope)
    db = state.monitor_db
    if watch is not None and db is not None:
        kwargs: dict[str, Any] = {}
        if 'interval_minutes' in payload:
            kwargs['interval_minutes'] = int(payload['interval_minutes'])
        if 'enabled' in payload:
            kwargs['enabled'] = bool(payload['enabled'])
        if kwargs:
            watch = await asyncio.to_thread(
                db.update_playlist, watch.id, **kwargs
            )

    return _show_payload(show, watch, user_id)


@router.delete('/api/podcasts/shows/{show_id}')
async def delete_podcast_show(
    request: Request, show_id: int, keep_files: bool = False
) -> dict[str, Any]:
    """Unsubscribe, deleting downloaded episodes unless ``keep_files``."""

    show = _podcast_show_for_request(show_id, request)
    if show is None:
        raise HTTPException(status_code=404, detail='Show not found')
    podcasts = _require_podcasts()
    show = await asyncio.to_thread(podcasts.delete_show, show_id)
    if show is None:
        raise HTTPException(status_code=404, detail='Show not found')
    watch = _podcast_watch(show['feed_url'], show['user_id'])
    if watch is not None and state.monitor_db is not None:
        await asyncio.to_thread(state.monitor_db.delete_playlist, watch.id)
    deleted_files = False
    if not keep_files:
        show_dir = (
            Path(state.downloader.download_dir)
            / PODCASTS_DIRNAME
            / show['folder_name']
            if state.downloader is not None
            else None
        )
        if show_dir is not None and show_dir.is_dir():
            await asyncio.to_thread(
                shutil.rmtree, show_dir, ignore_errors=True
            )
            deleted_files = True
        invalidate_library_paths_cache()
    return {'ok': True, 'show': show, 'files_deleted': deleted_files}


@router.post('/api/podcasts/episodes/{episode_id}/download')
async def download_podcast_episode(
    request: Request, episode_id: int
) -> dict[str, Any]:
    """Download one episode on demand, outside the retention policy."""

    episode = _podcast_episode_for_request(episode_id, request)
    if episode is None:
        raise HTTPException(status_code=404, detail='Episode not found')
    podcasts = _require_podcasts()
    show = await asyncio.to_thread(podcasts.get_show, episode['show_id'])
    if show is None:
        raise HTTPException(status_code=404, detail='Show not found')
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')

    info = EpisodeInfo(
        guid=episode['guid'],
        title=episode['title'],
        description=episode['description'],
        published_at=episode['published_at'],
        duration_seconds=episode['duration_seconds'],
        season_number=episode['season_number'],
        episode_number=episode['episode_number'],
        enclosure_url=episode['enclosure_url'],
        enclosure_type=episode['enclosure_type'],
    )
    loop = state.loop or asyncio.get_running_loop()

    def _progress(pct: float) -> None:
        asyncio.run_coroutine_threadsafe(
            state.connections.broadcast({
                'type': 'podcast_progress',
                'show': show['name'],
                'episode': episode['title'],
                'progress': pct,
            }),
            loop,
        )

    try:
        cover_bytes = await asyncio.to_thread(
            best_cover_bytes, show['artwork_url']
        )
        async with queue_pause.running():
            filename = await asyncio.to_thread(
                download_episode,
                info,
                show_name=show['name'],
                author=show['author'],
                folder_name=show['folder_name'],
                download_dir=Path(state.downloader.download_dir),
                cover_bytes=cover_bytes,
                progress=_progress,
            )
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f'Download failed: {exc}'
        ) from exc
    await asyncio.to_thread(podcasts.mark_downloaded, episode_id, filename)
    invalidate_library_paths_cache()
    await state.connections.broadcast({'type': 'podcasts'})
    return await asyncio.to_thread(podcasts.get_episode, episode_id)


@router.delete('/api/podcasts/episodes/{episode_id}')
async def delete_podcast_episode(
    request: Request, episode_id: int
) -> dict[str, Any]:
    """Remove a downloaded episode's file; never auto-downloaded again."""

    episode = _podcast_episode_for_request(episode_id, request)
    if episode is None:
        raise HTTPException(status_code=404, detail='Episode not found')
    podcasts = _require_podcasts()
    if episode['filename'] and state.downloader is not None:
        full = Path(state.downloader.download_dir) / episode['filename']
        try:
            await asyncio.to_thread(full.unlink, missing_ok=True)
        except OSError:
            logger.opt(exception=True).warning(
                'Could not remove podcast episode file {}', full
            )
        invalidate_library_paths_cache()
    await asyncio.to_thread(
        podcasts.prune_download, episode_id, dismissed=True
    )
    await state.connections.broadcast({'type': 'podcasts'})
    return {'ok': True}


@router.put('/api/podcasts/episodes/{episode_id}/playback')
async def set_podcast_playback(
    episode_id: int, request: Request
) -> dict[str, Any]:
    """Save an episode's resume position and/or played state.

    Called periodically while a podcast episode plays (throttled on the
    client) and once more on pause/seek/close, so the position survives
    a reload or a switch to another device.
    """

    podcasts = _require_podcasts()
    if _podcast_episode_for_request(episode_id, request) is None:
        raise HTTPException(status_code=404, detail='Episode not found')
    payload = await _json_object(request)
    position = payload.get('position_seconds')
    played = payload.get('played')
    user_id = request_user_id(request)
    await asyncio.to_thread(
        podcasts.set_playback,
        episode_id,
        position_seconds=float(position) if position is not None else None,
        played=bool(played) if played is not None else None,
        user_id=user_id,
    )
    return await asyncio.to_thread(podcasts.get_episode, episode_id, user_id)


@router.websocket('/api/ws')
async def websocket_endpoint(
    ws: WebSocket, client_id: str = Query(...)
) -> None:
    principal = (ws.scope.get('state') or {}).get('principal')
    await state.connections.connect(
        client_id,
        ws,
        getattr(principal, 'device_id', '') or '',
        getattr(principal, 'user_id', 0) or 0,
        bool(getattr(principal, 'is_admin', False)),
    )
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        state.connections.disconnect(client_id)
    except Exception:
        state.connections.disconnect(client_id)


# ---------------------------------------------------------------------------
# Playlist monitoring endpoints
# ---------------------------------------------------------------------------


def _require_monitor_db() -> PlaylistMonitorDB:
    if state.monitor_db is None:
        raise HTTPException(
            status_code=500, detail='Monitor database not ready'
        )
    return state.monitor_db


def _youtube_artist_for_name(name: str) -> tuple[str, str]:
    """Find the YouTube Music artist channel that matches *name*.

    Spotify's artist embed exposes no discography (only a top-tracks
    preview), so a watched Spotify artist is followed through YouTube
    Music instead — which is also where the audio is fetched from, so
    every release we can see is one we can actually download. Returns
    ``(channel_id, resolved_name)``.

    Only an artist named exactly *name* (by :func:`artist_key`) is
    followed: the first one, YouTube Music's best match when namesakes
    share the name. The top result alone could be someone else entirely,
    so without an exact name ``409`` asks for the artist's YouTube Music
    or MusicBrainz link.
    """

    results = providers.search_artists(name, limit=10)
    if not results:
        raise HTTPException(
            status_code=404,
            detail=(
                f'No YouTube Music artist found for {name!r}: '
                f'{_ARTIST_LINK_HINT}'
            ),
        )
    wanted = artist_key(name)
    best = next(
        (
            r
            for r in results
            if r.get('artist_id') and artist_key(r.get('name')) == wanted
        ),
        None,
    )
    if best is None:
        raise HTTPException(
            status_code=409,
            detail=(
                f'No YouTube Music artist is named exactly {name!r}: '
                f'{_ARTIST_LINK_HINT}'
            ),
        )
    channel_id = str(best['artist_id'])
    return channel_id, str(best.get('name') or name)


#: What to paste when an artist can't be found by name.
_ARTIST_LINK_HINT = (
    "paste the artist's YouTube Music link instead, or their MusicBrainz "
    'link (musicbrainz.org/artist/…) for an artist YouTube Music '
    "doesn't have"
)


async def _musicbrainz_artist_target(artist_id: str) -> tuple[str, str, str]:
    """``(kind, watch_key, name)`` of an artist watched through
    MusicBrainz alone (see :func:`downtify.monitor.musicbrainz_artist_key`)."""

    try:
        name = await asyncio.to_thread(musicbrainz.artist_name, artist_id)
    except musicbrainz.NotFound as exc:
        raise HTTPException(
            status_code=404, detail='MusicBrainz has no such artist'
        ) from exc
    except Exception as exc:
        logger.exception('Failed to resolve MusicBrainz artist {}', artist_id)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return KIND_ARTIST, musicbrainz_artist_key(artist_id), name


async def _spotify_artist_via_musicbrainz(
    spotify_artist_id: str, spotify_name: str
) -> Optional[tuple[str, str, str]]:
    """The MusicBrainz-only watch of a Spotify artist YouTube Music
    doesn't have, when MusicBrainz links one artist to the Spotify page;
    ``None`` otherwise (or when MusicBrainz can't be asked)."""

    try:
        artist_id = await asyncio.to_thread(
            musicbrainz.artist_id_for_spotify, spotify_artist_id
        )
    except Exception:
        logger.opt(exception=True).info(
            'Could not look up Spotify artist {} on MusicBrainz',
            spotify_artist_id,
        )
        return None
    if not artist_id:
        return None
    logger.info(
        'Spotify artist "{}" is not on YouTube Music; following MusicBrainz '
        'artist {} instead',
        spotify_name,
        artist_id,
    )
    return KIND_ARTIST, musicbrainz_artist_key(artist_id), spotify_name


#: A Spotify user (listener) link: an account, never an artist's music.
_SPOTIFY_USER_LINK = re.compile(
    r'(?:spotify\.com/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?user/'
    r'|^\s*spotify:user:)',
    re.IGNORECASE,
)


async def _resolve_watch_target(url: str) -> tuple[str, str, str]:
    """Resolve a pasted URL into ``(kind, watch_key, display_name)``.

    Accepts a Spotify, public Deezer or YouTube Music playlist URL
    (watched by its tracks), and a Spotify artist URL, a YouTube Music
    artist URL (``/channel/UC...`` or ``/@handle``) or a MusicBrainz
    artist URL (watched by their discography).

    A Spotify artist is followed through YouTube Music; when YouTube
    Music has no artist of that name, through the MusicBrainz artist
    MusicBrainz links to the Spotify page, if any. A MusicBrainz link
    follows the artist through MusicBrainz alone - for artists YouTube
    Music doesn't have.
    """

    playlist_target = parse_playlist_url(url)
    if playlist_target is not None:
        source, playlist_id = playlist_target
        try:
            name, _tracks = await asyncio.to_thread(
                fetch_playlist, *playlist_target
            )
        except spotify_companion.CompanionWaiting:
            # A personal mix the Spotify companion hasn't read yet: its
            # name is public, its songs come once the companion reads it
            # (the first check asks for that read).
            try:
                name = await asyncio.to_thread(
                    spotify.playlist_name_from_id, playlist_id
                )
            except Exception as exc:
                logger.exception('Failed to resolve playlist {}', playlist_id)
                raise HTTPException(status_code=502, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception('Failed to resolve playlist {}', playlist_id)
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return KIND_PLAYLIST, playlist_watch_key(source, playlist_id), name

    if _SPOTIFY_USER_LINK.search(url or ''):
        raise HTTPException(
            status_code=400,
            detail=(
                "That is a Spotify user link (a listener's account), not an "
                'artist link. Use the artist page, open.spotify.com/artist/…, '
                'or search the artist by name.'
            ),
        )

    spotify_parsed = spotify.parse_spotify_url(url)
    if spotify_parsed is not None and spotify_parsed[0] == 'artist':
        _, artist_id = spotify_parsed
        try:
            spotify_name = await asyncio.to_thread(
                spotify.artist_name_from_id, artist_id
            )
        except Exception as exc:
            logger.exception('Failed to resolve artist {}', artist_id)
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        try:
            channel_id, name = await asyncio.to_thread(
                _youtube_artist_for_name, spotify_name
            )
        except HTTPException as exc:
            if exc.status_code not in {404, 409}:
                raise
            target = await _spotify_artist_via_musicbrainz(
                artist_id, spotify_name
            )
            if target is None:
                raise
            return target
        return KIND_ARTIST, channel_id, name

    musicbrainz_artist = musicbrainz.parse_artist_url(url)
    if musicbrainz_artist:
        return await _musicbrainz_artist_target(musicbrainz_artist)

    youtube_parsed = providers.parse_youtube_url(url)
    if youtube_parsed is not None and youtube_parsed[0] == 'artist':
        _, channel_or_handle = youtube_parsed
        try:
            channel_id = await asyncio.to_thread(
                providers.resolve_artist_channel_id, channel_or_handle
            )
            info = await asyncio.to_thread(
                providers.artist_info_from_channel_id, channel_id
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception(
                'Failed to resolve artist channel {}', channel_or_handle
            )
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return KIND_ARTIST, channel_id, str(info.get('name') or channel_id)

    raise HTTPException(
        status_code=400,
        detail=(
            'A Spotify, Deezer or YouTube Music playlist URL, or a Spotify, '
            'YouTube Music or MusicBrainz artist URL, is required'
        ),
    )


def _monitor_watch_for_request(
    playlist_id: int, request: Optional[Request]
) -> Optional[MonitoredPlaylist]:
    """The watch when *request* may touch it (own or admin's)."""

    db = state.monitor_db
    if db is None:
        return None
    watch = db.get_playlist(playlist_id)
    if watch is None:
        return None
    if request_is_admin(request):
        return watch
    user_id = request_user_id(request)
    if user_id and watch.user_id == user_id:
        return watch
    return None


@router.get('/api/monitor/artist-suggestions')
def monitor_artist_suggestions(
    request: Request,
    listening_offset: int = Query(0, ge=0),
    library_offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    """Artists to follow, from the asking user's own listens and the
    library they can see (see :mod:`downtify.artist_suggestions`).

    Listens and watches are always the user's own, an admin's too; an
    artist hidden from users stays out of a user's listens as it does
    out of their library. Nothing is searched for here.
    """

    user_id = request_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail='Sign in required')
    artists = library_artist_index(
        library_context(),
        allowed_keys=allowed_entry_keys(request),
        hidden=admin_hidden_rules(request),
    )
    listens = _require_discover().listens(user_id)
    if not request_is_admin(request):
        rules = hidden_rules()
        listens = [
            row
            for row in listens
            if not rules.artist_hidden(row.get('name') or '')
        ]
    return artist_suggestions(
        artists,
        listens,
        _require_monitor_db().list_playlists(user_id),
        listening_offset=listening_offset,
        library_offset=library_offset,
        limit=limit,
    )


@router.get('/api/monitor/artist-suggestions/resolve')
def resolve_monitor_artist_suggestion(
    request: Request,
    name: str = Query(..., min_length=1, max_length=200),
) -> dict[str, Any]:
    """The YouTube Music artist to follow for a suggested *name*, or the
    ones to choose from (see :func:`artist_candidates`).

    Searched for only when the user clicks Follow. It never adds the
    watch: the page then posts the chosen link to
    ``POST /api/monitor/playlists``, as a pasted one.
    """

    if not request_user_id(request):
        raise HTTPException(status_code=401, detail='Sign in required')
    name = name.strip()
    if not name:
        raise HTTPException(status_code=400, detail='Artist name required')
    return artist_candidates(name, providers.search_artists(name, limit=10))


@router.get('/api/monitor/playlists')
async def list_monitor_playlists(request: Request) -> list[dict[str, Any]]:
    db = _require_monitor_db()
    scope = None if request_is_admin(request) else request_user_id(request)
    playlists = await asyncio.to_thread(db.list_playlists, scope)
    # A watch whose playlist/artist keeps failing to read
    # (downtify/watch_reads.py); ``None`` while it reads fine.
    return [
        {**p.to_dict(), 'read_failure': watch_reads.reads.status(p.id)}
        for p in playlists
    ]


@router.get('/api/monitor/playlists/{playlist_id}/cover')
async def monitor_playlist_cover(playlist_id: int, request: Request) -> Any:
    """A watched playlist's picture for the Monitor page: the cover saved
    beside its M3U when there is one, else a redirect to the cover its
    service (Spotify, YouTube Music, Deezer) shows, looked up once and
    remembered (:func:`downtify.monitor.watch_cover_url`). 404 for an
    artist, or when there is neither; the page then keeps the initials."""

    _require_monitor_db()
    watch = await asyncio.to_thread(
        _monitor_watch_for_request, playlist_id, request
    )
    if watch is None or watch.kind != KIND_PLAYLIST:
        raise HTTPException(status_code=404, detail='No cover')
    headers = {'Cache-Control': 'private, max-age=3600'}
    downloader = state.downloader
    if downloader is not None:
        saved = await asyncio.to_thread(
            monitor_saved_watch_cover, watch, downloader
        )
        if saved is not None:
            return FileResponse(
                saved, media_type='image/jpeg', headers=headers
            )
    url = await asyncio.to_thread(monitor_watch_cover_url, watch)
    if not url:
        raise HTTPException(status_code=404, detail='No cover')
    return RedirectResponse(url, status_code=302, headers=headers)


@router.post('/api/monitor/playlists')
async def add_monitor_playlist(request: Request) -> dict[str, Any]:
    db = _require_monitor_db()
    user_id = request_user_id(request)
    try:
        payload = await request.json()
    except Exception:
        payload = {}

    url = payload.get('url', '')
    interval_minutes = int(payload.get('interval_minutes', 60))
    release_types = _release_types_from(payload)

    kind, watch_key, name = await _resolve_watch_target(url)
    # Release filters only mean something for an artist's discography.
    new_only = kind == KIND_ARTIST and bool(payload.get('new_only'))
    if kind != KIND_ARTIST:
        release_types = ALL_RELEASE_TYPES

    existing = await asyncio.to_thread(
        db.get_by_spotify_id, watch_key, user_id
    )
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                'This artist is already being watched'
                if kind == KIND_ARTIST
                else 'This playlist is already being monitored'
            ),
        )

    playlist = await asyncio.to_thread(
        db.add_playlist,
        watch_key,
        name,
        url,
        interval_minutes,
        kind,
        release_types,
        new_only,
        user_id,
    )
    _start_initial_check(playlist, db)
    return playlist.to_dict()


def _release_types_from(payload: dict[str, Any]) -> str:
    """``release_types`` from a request body, in its stored form; every
    type when it isn't given. ``400`` for a list that names none."""

    if 'release_types' not in payload:
        return ALL_RELEASE_TYPES
    types = normalize_release_types(payload.get('release_types'))
    if not types:
        raise HTTPException(
            status_code=400,
            detail='Choose at least one kind of release: album, single or ep',
        )
    return types


def _start_initial_check(
    playlist: MonitoredPlaylist, db: PlaylistMonitorDB
) -> None:
    """Run a watch's first download pass now, in the background.

    Saves waiting up to a full monitor sweep for the initial backfill.
    """
    if state.downloader is None:
        return
    loop = state.loop or asyncio.get_running_loop()

    async def _initial_check() -> None:
        try:
            await check_watch(
                playlist,
                db,
                state.downloader,  # type: ignore[arg-type]
                state.connections.broadcast,
                loop,
                state.settings,
                library_stores(),
                state.podcasts,
            )
        except Exception:
            logger.exception('Initial check failed for watch {}', playlist.id)

    spawn_task(_initial_check(), name='monitor-initial-check')


async def _change_watch_url(
    db: PlaylistMonitorDB,
    current: MonitoredPlaylist,
    url: str,
    user_id: Optional[int] = None,
) -> Optional[MonitoredPlaylist]:
    """Apply a new URL to a watch; return the retargeted watch, if any.

    Another link to the same playlist or artist just replaces the stored
    URL. A link to a different one of the same kind retargets the watch
    (see :meth:`PlaylistMonitorDB.retarget_playlist`).
    """
    kind, watch_key, name = await _resolve_watch_target(url)
    if kind != current.kind:
        raise HTTPException(
            status_code=400,
            detail=(
                'This watch follows an artist; paste an artist URL'
                if current.kind == KIND_ARTIST
                else 'This watch follows a playlist; paste a playlist URL'
            ),
        )
    if watch_key == current.spotify_id:
        await asyncio.to_thread(db.update_playlist, current.id, url=url)
        return None
    other = await asyncio.to_thread(db.get_by_spotify_id, watch_key, user_id)
    if other is not None:
        raise HTTPException(
            status_code=409,
            detail=f'"{other.name}" is already being watched',
        )
    return await asyncio.to_thread(
        db.retarget_playlist, current.id, watch_key, name, url
    )


@router.patch('/api/monitor/playlists/{playlist_id}')
async def update_monitor_playlist(
    playlist_id: int, request: Request
) -> dict[str, Any]:
    db = _require_monitor_db()
    try:
        payload = await request.json()
    except Exception:
        payload = {}

    current = await asyncio.to_thread(
        _monitor_watch_for_request, playlist_id, request
    )
    if current is None:
        raise HTTPException(
            status_code=404, detail='Monitored playlist not found'
        )

    retargeted = None
    url = str(payload.get('url') or '').strip()
    if url and url != current.url:
        retargeted = await _change_watch_url(
            db,
            current,
            url,
            None if request_is_admin(request) else request_user_id(request),
        )

    kwargs: dict[str, Any] = {}
    if 'interval_minutes' in payload:
        kwargs['interval_minutes'] = int(payload['interval_minutes'])
    if 'enabled' in payload:
        kwargs['enabled'] = bool(payload['enabled'])

    # An artist's release filters: a check right away downloads what they
    # now let through (a type just turned on, the back catalog after
    # "new releases only" is turned off) instead of waiting for the
    # next scheduled one.
    filters_changed = False
    if 'musicbrainz_kinds' in payload:
        if current.kind != KIND_ARTIST:
            raise HTTPException(
                status_code=400,
                detail='Release kinds only apply to artist watches',
            )
        kinds = _musicbrainz_kinds_from(payload['musicbrainz_kinds'])
        filters_changed = kinds != current.musicbrainz_kinds
        kwargs['musicbrainz_kinds'] = kinds
    if 'release_types' in payload or 'new_only' in payload:
        if current.kind != KIND_ARTIST:
            raise HTTPException(
                status_code=400,
                detail='Release filters only apply to artist watches',
            )
        if 'release_types' in payload:
            types = _release_types_from(payload)
            filters_changed = types != current.release_types
            kwargs['release_types'] = types
        if 'new_only' in payload:
            new_only = bool(payload['new_only'])
            filters_changed = filters_changed or new_only != current.new_only
            await asyncio.to_thread(db.set_new_only, playlist_id, new_only)

    updated = await asyncio.to_thread(
        db.update_playlist, playlist_id, **kwargs
    )
    if updated is None:
        raise HTTPException(
            status_code=404, detail='Monitored playlist not found'
        )
    if (retargeted is not None or filters_changed) and updated.enabled:
        _start_initial_check(updated, db)
    return updated.to_dict()


#: Most watches one bulk edit may name.
MONITOR_BULK_LIMIT = 5000


@router.patch('/api/monitor/playlists')
async def update_monitor_playlists(request: Request) -> dict[str, Any]:
    """Give several watches the same ``interval_minutes`` and/or
    ``enabled`` at once (the Monitor page's selection). Watches that
    don't exist or belong to another account are left out and listed
    under ``missing``."""

    db = _require_monitor_db()
    payload = await _json_object(request)

    raw_ids = payload.get('ids')
    if not isinstance(raw_ids, list) or not raw_ids:
        raise HTTPException(
            status_code=400, detail='ids is a non-empty list of watch ids'
        )
    if len(raw_ids) > MONITOR_BULK_LIMIT:
        raise HTTPException(
            status_code=400,
            detail=f'At most {MONITOR_BULK_LIMIT} watches at once',
        )
    try:
        ids = list(dict.fromkeys(int(i) for i in raw_ids))
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=400, detail='ids is a non-empty list of watch ids'
        )

    kwargs: dict[str, Any] = {}
    if 'interval_minutes' in payload:
        try:
            interval = int(payload['interval_minutes'])
        except (TypeError, ValueError):
            interval = 0
        if interval < 1:
            raise HTTPException(
                status_code=400,
                detail='interval_minutes is a positive number of minutes',
            )
        kwargs['interval_minutes'] = interval
    if 'enabled' in payload:
        kwargs['enabled'] = bool(payload['enabled'])
    if not kwargs:
        raise HTTPException(
            status_code=400,
            detail='Nothing to change: send interval_minutes or enabled',
        )

    def _apply() -> tuple[list[dict[str, Any]], list[int]]:
        updated: list[dict[str, Any]] = []
        missing: list[int] = []
        for watch_id in ids:
            if _monitor_watch_for_request(watch_id, request) is None:
                missing.append(watch_id)
                continue
            watch = db.update_playlist(watch_id, **kwargs)
            if watch is None:
                missing.append(watch_id)
            else:
                updated.append(watch.to_dict())
        return updated, missing

    updated, missing = await asyncio.to_thread(_apply)
    return {'updated': updated, 'missing': missing}


@router.delete('/api/monitor/playlists/{playlist_id}')
async def delete_monitor_playlist(
    playlist_id: int, request: Request
) -> dict[str, Any]:
    db = _require_monitor_db()
    visible = await asyncio.to_thread(
        _monitor_watch_for_request, playlist_id, request
    )
    if visible is None:
        raise HTTPException(
            status_code=404, detail='Monitored playlist not found'
        )
    deleted = await asyncio.to_thread(db.delete_playlist, playlist_id)
    if not deleted:
        raise HTTPException(
            status_code=404, detail='Monitored playlist not found'
        )
    return {'deleted': True, 'id': playlist_id}


def _default_musicbrainz_kinds(value: Any, saved: Any) -> list[str]:
    """The ``artist_watch_musicbrainz_kinds`` setting from a save: the
    ``musicbrainz.KINDS`` names in *value*, in their order (unknown ones
    dropped); the *saved* list when *value* isn't a list."""

    if not isinstance(value, list):
        value = saved if isinstance(saved, list) else []
    names = {str(kind) for kind in value}
    return [kind for kind in musicbrainz.KINDS if kind in names]


def _musicbrainz_kinds_from(value: Any) -> Optional[str]:
    """A watch's ``musicbrainz_kinds`` from a request: ``None`` (follow
    the setting) or a list of ``musicbrainz.KINDS`` names, stored
    comma-separated. ``400`` for anything else."""

    if value is None:
        return None
    if not isinstance(value, list) or any(
        str(kind) not in musicbrainz.KINDS for kind in value
    ):
        raise HTTPException(
            status_code=400,
            detail='musicbrainz_kinds is a list of: '
            + ', '.join(musicbrainz.KINDS),
        )
    return ','.join(k for k in musicbrainz.KINDS if k in set(map(str, value)))


async def _artist_watch_for_request(
    playlist_id: int, request: Request
) -> MonitoredPlaylist:
    watch = await asyncio.to_thread(
        _monitor_watch_for_request, playlist_id, request
    )
    if watch is None:
        raise HTTPException(
            status_code=404, detail='Monitored playlist not found'
        )
    if watch.kind != KIND_ARTIST:
        raise HTTPException(
            status_code=400, detail='Only an artist watch has releases'
        )
    return watch


def _library_songs() -> Any:
    """The library by song (artist, title, length), to count what it has
    of an artist's releases; ``None`` when it can't be read."""

    try:
        return LibrarySongs(listing_for_request(library_context()))
    except Exception:
        logger.opt(exception=True).warning(
            'Could not read the library to compare with an artist catalogue'
        )
        return None


#: "Check what I have" per artist watch: ``{running, done, total,
#: checked, failed, started_at, finished_at}``, the last one kept.
_inventories: dict[int, dict[str, Any]] = {}


#: ``_artist_releases``'s "read the library yourself" (``None`` is a
#: library that couldn't be read).
_UNSET: Any = object()


def _artist_releases(
    db: PlaylistMonitorDB, watch: MonitoredPlaylist, songs: Any = _UNSET
) -> dict[str, Any]:
    if songs is _UNSET:
        songs = _library_songs()
    kinds = artist_catalogue.watch_kinds(watch, state.settings)
    have = artist_catalogue.library_have(
        db.catalogue.tracks(watch.id),
        songs,
        db.releases.counts(watch.id),
        db.releases.files(watch.id),
    )
    releases = artist_catalogue.catalogue_view(
        db.catalogue.rows(watch.id),
        have=have,
        seen=db.catalogue.seen(watch.id),
        types=set((watch.release_types or ALL_RELEASE_TYPES).split(',')),
        kinds=kinds,
    )
    names = {mb: name for name, mb in musicbrainz.KINDS.items()}
    return {
        'watch': watch.to_dict(),
        'kinds': [names[k] for k in musicbrainz.KINDS.values() if k in kinds],
        'kinds_default': watch.musicbrainz_kinds is None,
        'available_kinds': list(musicbrainz.KINDS),
        'musicbrainz': bool(state.settings.get('artist_watch_musicbrainz')),
        'releases': releases,
        'counts': artist_catalogue.counts(releases),
        'inventory': dict(_inventories.get(watch.id) or {}) or None,
        'missing': artist_catalogue.missing(releases),
        'checking': check_running(watch.id),
    }


@router.get('/api/monitor/playlists/{playlist_id}/releases')
async def artist_watch_releases(
    playlist_id: int, request: Request
) -> dict[str, Any]:
    """An artist watch's whole catalogue, from its last check: one row
    per release with what the library has of it (``state``: complete,
    partly, missing, skipped, not_watched, off, not_own), plus the
    watch's MusicBrainz release kinds. See ``downtify/artist_catalogue.py``."""

    db = _require_monitor_db()
    watch = await _artist_watch_for_request(playlist_id, request)
    return await asyncio.to_thread(_artist_releases, db, watch)


@router.get('/api/monitor/playlists/{playlist_id}/releases/tracks')
async def artist_watch_release_tracks(
    playlist_id: int, request: Request, album_id: list[str] = Query(...)
) -> dict[str, Any]:
    """One release's tracklist (of the first of *album_id* - a release's
    ``album_ids`` - with one kept) and the library file holding each
    track: ``{album_id, tracks: [{position, name, artists, duration,
    file}]}``, ``file`` ``null`` when the library doesn't have it.
    ``tracks`` is empty until a check read the tracklist."""

    db = _require_monitor_db()
    watch = await _artist_watch_for_request(playlist_id, request)

    def build() -> dict[str, Any]:
        kept = db.catalogue.tracks(watch.id)
        chosen = next((a for a in album_id if a in kept), '')
        if not chosen:
            return {'album_id': album_id[0], 'tracks': []}
        recorded = {
            position: filename
            for (position, _track), filename in db.releases.tracks(
                watch.id, chosen
            ).items()
        }
        return {
            'album_id': chosen,
            'tracks': artist_catalogue.track_list(
                kept[chosen], _library_songs(), recorded
            ),
        }

    return await asyncio.to_thread(build)


@router.post('/api/monitor/playlists/{playlist_id}/releases/inventory')
async def check_artist_watch_inventory(
    playlist_id: int, request: Request
) -> dict[str, Any]:
    """ "Check what I have": read, in the background, the tracklist of every
    release of the watch's catalogue that has none kept, so ``GET
    .../releases`` counts what the library has of each. Downloads
    nothing. ``{inventory: {running, done, total, ...}}``; a second call
    while it runs returns the running one."""

    db = _require_monitor_db()
    watch = await _artist_watch_for_request(playlist_id, request)
    job = _inventories.get(watch.id)
    if job and job.get('running'):
        return {'inventory': dict(job)}
    job = {
        'running': True,
        'done': 0,
        'total': 0,
        'checked': 0,
        'failed': 0,
        'started_at': datetime.now(timezone.utc).isoformat(),
        'finished_at': '',
    }
    _inventories[watch.id] = job

    def progress(done: int, total: int) -> None:
        job.update(done=done, total=total)

    async def run() -> None:
        try:
            job.update(
                await asyncio.to_thread(
                    take_inventory, watch, db, progress=progress
                )
            )
        except Exception:
            logger.exception(
                'Checking what the library has of "{}" failed', watch.name
            )
            job['error'] = True
        finally:
            job.update(
                running=False,
                finished_at=datetime.now(timezone.utc).isoformat(),
            )

    spawn_task(run(), name=f'artist-inventory-{watch.id}')
    return {'inventory': dict(job)}


@router.post('/api/monitor/playlists/{playlist_id}/releases/download-missing')
async def download_missing_artist_releases(
    playlist_id: int, request: Request
) -> dict[str, Any]:
    """ "Download missing": a check of the watch that goes through every
    release it downloads again, known or not, and downloads the songs
    missing from them (linking those the library has under another name)
    - as the queue shows. Releases the watch doesn't download are left
    alone; switch one on first. ``{started, missing}``; ``409`` while the
    watch is being checked."""

    db = _require_monitor_db()
    watch = await _artist_watch_for_request(playlist_id, request)
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    if check_running(watch.id):
        raise HTTPException(
            status_code=409, detail='This artist is being checked right now'
        )
    missing = (await asyncio.to_thread(_artist_releases, db, watch))['missing']
    loop = state.loop or asyncio.get_running_loop()

    async def run() -> None:
        try:
            # Asked for: failing songs are tried too, waiting or not.
            with retry_backoff.every_failure():
                await check_watch(
                    watch,
                    db,
                    state.downloader,  # type: ignore[arg-type]
                    state.connections.broadcast,
                    loop,
                    state.settings,
                    library_stores(),
                    state.podcasts,
                    fill_missing=True,
                )
        except Exception:
            logger.exception('Downloading what "{}" misses failed', watch.name)

    spawn_task(run(), name=f'artist-missing-{watch.id}')
    return {'started': True, 'missing': missing}


@router.patch('/api/monitor/playlists/{playlist_id}/releases')
async def switch_artist_watch_releases(
    playlist_id: int, request: Request
) -> dict[str, Any]:
    """Switch releases of an artist watch: ``{album_ids, choice}``, the
    choice ``on`` (download it even when its type isn't watched or it
    came out before a "new releases only" watch), ``off`` (never) or
    ``''`` (follow the watch). Switching on starts a check, so it
    downloads now. Returns the releases as ``GET`` does."""

    db = _require_monitor_db()
    watch = await _artist_watch_for_request(playlist_id, request)
    payload = await _json_object(request)
    album_ids = payload.get('album_ids')
    choice = payload.get('choice')
    if (
        not isinstance(album_ids, list)
        or not album_ids
        or not all(isinstance(a, str) and a for a in album_ids)
        or choice not in artist_catalogue.CHOICES
    ):
        raise HTTPException(
            status_code=400,
            detail="Send album_ids and a choice: 'on', 'off' or ''",
        )
    changed = await asyncio.to_thread(
        db.catalogue.set_choice, watch.id, album_ids, choice
    )
    if not changed:
        raise HTTPException(
            status_code=404, detail='The watch lists no such release'
        )
    if choice == 'on':
        await asyncio.to_thread(
            db.catalogue.forget_skipped, watch.id, album_ids
        )
        if watch.enabled:
            _start_initial_check(watch, db)
    return await asyncio.to_thread(_artist_releases, db, watch)


@router.post('/api/monitor/playlists/{playlist_id}/check')
async def manual_check_playlist(
    playlist_id: int, request: Request
) -> dict[str, Any]:
    db = _require_monitor_db()
    playlist = await asyncio.to_thread(
        _monitor_watch_for_request, playlist_id, request
    )
    if playlist is None:
        raise HTTPException(
            status_code=404, detail='Monitored playlist not found'
        )
    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    if companion_reads(playlist):
        # A personal Spotify mix: the companion reads it next (one read
        # at a time, after the usual gap) and the check follows.
        store = spotify_companion.current()
        if store is not None:
            await asyncio.to_thread(store.request, playlist.id)
        return {'status': 'companion_queued', 'id': playlist_id}

    loop = state.loop or asyncio.get_running_loop()

    async def _run() -> None:
        try:
            # A check asked for tries every failing song, waiting or not
            # (downtify/retry_backoff.py).
            with retry_backoff.every_failure():
                count = await check_watch(
                    playlist,
                    db,
                    state.downloader,
                    state.connections.broadcast,
                    loop,
                    # Was omitted before, which silently ignored the
                    # delay-between-downloads setting on a manual check.
                    state.settings,
                    library_stores(),
                    state.podcasts,
                )
            logger.info(
                'Manual check: downloaded {} new track(s) from "{}"',
                count,
                playlist.name,
            )  # type: ignore[union-attr]
        except Exception:
            logger.exception('Manual check failed for watch {}', playlist_id)

    spawn_task(_run(), name='monitor-manual-check')
    return {'status': 'check_started', 'id': playlist_id}


# ---------------------------------------------------------------------------
# Library storage and download usage (downtify/library_usage.py,
# downtify/storage_scan.py)
# ---------------------------------------------------------------------------

#: How long a walk of the folders is reused, in seconds.
USAGE_SCAN_TTL = 600.0
#: How often the library's size is noted (the day's last reading stays).
USAGE_SNAPSHOT_INTERVAL = 3600
#: The first reading waits for the library listing to be warm.
USAGE_SNAPSHOT_FIRST_DELAY = 300

_usage_scan_lock = threading.Lock()
_usage_scan: dict[str, Any] = {}


def _usage_library_inputs(ctx: LibraryContext) -> dict[str, Any]:
    """The listing and what is known of its files, for
    :func:`downtify.library_usage.usage_report` /
    :func:`~downtify.library_usage.library_snapshot`."""

    entries = listing_for_request(ctx)
    keys = {norm_path(e.get('file')): entry_content_key(e) for e in entries}
    keys.pop('', None)
    store = state.file_providers
    recorded = store.recorded(keys) if store is not None else {}
    referenced = set(recorded)
    if state.track_index is not None:
        referenced.update(state.track_index.list_filenames())
    return {
        'entries': entries,
        'providers': {path: row['provider'] for path, row in recorded.items()},
        'recorded': {
            path: row['recorded_at'] for path, row in recorded.items()
        },
        'sources': _working_sources(ctx),
        'slskd_in_place': bool(
            _effective_slskd_settings(state.settings)['leave_in_place']
        ),
        'referenced': referenced,
    }


def _working_sources(ctx: LibraryContext) -> dict[str, int]:
    """``{library path: size}`` of the slskd transfers copied into the
    library and still on disk."""

    store = state.file_providers
    found: dict[str, int] = {}
    for raw in store.sources() if store is not None else []:
        path = Path(raw)
        try:
            if not path.is_file():
                continue
            size = path.stat().st_size
        except OSError:
            continue
        stored = library_stored_path(
            path, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )
        found[stored] = size
    return found


def _disk_usage(path: Path) -> Optional[dict[str, int]]:
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return None
    return {'total': usage.total, 'used': usage.used, 'free': usage.free}


@router.get('/api/library/usage')
async def library_usage(days: int = DEFAULT_DAYS) -> dict[str, Any]:
    """The library's size, growth, download outcomes, duplicates and
    working copies (admins) - see
    :func:`downtify.library_usage.usage_report`."""

    return await asyncio.to_thread(_library_usage, clamp_days(days))


def _library_usage(days: int) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    ctx = library_context()
    snapshots = state.usage_snapshots
    log = state.download_log
    # One read covers the period and the forecast's own window.
    first_day = min(start.date(), forecast_window_start(now)).isoformat()
    report = usage_report(
        **_usage_library_inputs(ctx),
        snapshots=snapshots.since(first_day) if snapshots is not None else [],
        downloads=log.since(start) if log is not None else [],
        downloads_since=log.first_at() if log is not None else None,
        disk=_disk_usage(ctx.download_dir),
        now=now,
        days=days,
        **_forecast_inputs(),
    )
    if snapshots is not None:
        try:
            snapshots.record(snapshot_of(report), now)
        except Exception:
            logger.opt(exception=True).debug('Could not note the library size')
    return report


def _forecast_inputs() -> dict[str, Any]:
    """What the storage forecast needs from the Playlist Monitor and the
    queue - see :func:`downtify.library_usage.usage_report`."""

    found: dict[str, Any] = {
        'watch_events': [],
        'watched_playlists': [],
        'queued': 0,
    }
    store = state.pending_downloads
    if store is not None:
        try:
            found['queued'] = len(store.rows())
        except Exception:
            logger.opt(exception=True).debug('Could not count the queue')
    db = state.monitor_db
    if db is None:
        return found
    try:
        held = held_counts(db.list_all_downloaded_tracks())
        failing = db.history.failure_counts()
        found['watched_playlists'] = [
            {
                'id': watch.id,
                'name': watch.name,
                'expected': watch.last_track_count,
                'held': held.get(watch.id, 0),
                'failing': failing.get(watch.id, 0),
            }
            for watch in db.list_playlists()
            # Artist watches count releases, not songs.
            if watch.kind == KIND_PLAYLIST
            and watch.enabled
            and watch.last_checked
        ]
        found['watch_events'] = db.history.events()
    except Exception:
        logger.opt(exception=True).warning(
            'Could not read the Playlist Monitor for the storage forecast'
        )
    return found


@router.get('/api/library/usage/scan')
async def library_usage_scan(refresh: bool = False) -> dict[str, Any]:
    """What Downtify's folders hold besides library songs, and what could
    be cleaned up (admins) - see :func:`downtify.storage_scan.scan_folders`.
    Kept for :data:`USAGE_SCAN_TTL` unless *refresh*."""

    return await asyncio.to_thread(_library_usage_scan, refresh)


def _library_usage_scan(refresh: bool) -> dict[str, Any]:
    with _usage_scan_lock:
        cached = _usage_scan.get('result')
        fresh = time.monotonic() - _usage_scan.get('at', 0.0) < USAGE_SCAN_TTL
        if cached is not None and fresh and not refresh:
            return cached
        ctx = library_context()
        folders, lyrics_folder = plan_folders(
            ctx.download_dir,
            ctx.slskd_dir,
            Path(
                str(
                    state.settings.get('lyrics_lrc_dir')
                    or lyrics.DEFAULT_LYRICS_LRC_DIR
                )
            ),
        )
        stems = {
            Path(stored).with_suffix('').as_posix()
            for stored in list_library_paths(ctx)
        }
        result = {
            **scan_folders(folders, lyrics=lyrics_folder, library_stems=stems),
            'scanned_at': datetime.now(timezone.utc).isoformat(),
        }
        _usage_scan.update(result=result, at=time.monotonic())
        return result


def take_usage_snapshot() -> None:
    """Note the library's size for today, and drop download log rows
    older than :data:`downtify.download_log.RETENTION_DAYS`."""

    if state.usage_snapshots is not None:
        inputs = _usage_library_inputs(library_context())
        inputs.pop('recorded')
        state.usage_snapshots.record(
            library_snapshot(**inputs), datetime.now(timezone.utc)
        )
    if state.download_log is not None:
        state.download_log.prune()
    if state.slskd_misses is not None:
        state.slskd_misses.prune()


def _disk_guard_paths() -> list[Path]:
    """The folders downloads and the databases are written to."""

    paths: list[Path] = []
    downloader = state.downloader
    if downloader is not None:
        paths.append(Path(downloader.download_dir))
    if state.settings_path:
        paths.append(Path(state.settings_path).parent)
    return paths


async def disk_guard_tick() -> str:
    """One look at the free space (see :mod:`downtify.disk_guard`)."""

    guard = disk_guard.guard
    limit = disk_guard.min_free_gb(state.settings)
    worst = await asyncio.to_thread(disk_guard.lowest, _disk_guard_paths())
    action = guard.decide(worst, limit, queue_pause.paused)
    if not action:
        return ''
    left = disk_guard.human(worst.free) if worst else '?'
    where = worst.path if worst else '?'
    if action in {'pause', 'repause'}:
        await _set_queue_paused(True)
    if action == 'pause':
        logger.warning(
            'Only {} free in {} (limit {} GB); download queue paused',
            left,
            where,
            limit,
        )
        notifications.emit(
            'disk_space',
            'downloads paused',
            f'Only {left} free in {where}, below the {limit} GB limit '
            '(Settings > Downloads & files). Downloads resume by '
            'themselves once there is room again.',
        )
    elif action == 'warn':
        logger.warning(
            'Only {} free in {} (limit {} GB); the queue stays paused',
            left,
            where,
            limit,
        )
        notifications.emit(
            'disk_space',
            'almost full',
            f'Only {left} free in {where}, below the {limit} GB limit. '
            'The queue is paused already; make room before resuming it.',
        )
    elif action == 'resume':
        if slskd_outage.watch.paused_by_outage:
            # slskd still holds the pause; it resumes it when it's back.
            logger.info('Disk space is back; the queue waits for slskd')
        else:
            await _set_queue_paused(False)
            logger.info('{} free in {}; download queue resumed', left, where)
        notifications.emit(
            'disk_space',
            'room again',
            f'{left} free in {where}.'
            + (
                ' Downloads wait for slskd, which is still away.'
                if slskd_outage.watch.paused_by_outage
                else ' Downloads resumed.'
            ),
        )
    return action


async def disk_guard_loop(
    interval_seconds: float = disk_guard.CHECK_SECONDS,
) -> None:
    """Background task: pause downloads before the disk is full."""

    while True:
        try:
            await disk_guard_tick()
        except Exception:
            logger.exception('Could not check the free disk space')
        await asyncio.sleep(interval_seconds)


async def usage_snapshot_loop(
    interval_seconds: float = USAGE_SNAPSHOT_INTERVAL,
    first_delay: float = USAGE_SNAPSHOT_FIRST_DELAY,
) -> None:
    """Background task: every hour, note the library's size, so the
    usage page has a day-by-day growth even when nobody opens it."""

    await asyncio.sleep(first_delay)
    while True:
        try:
            await asyncio.to_thread(take_usage_snapshot)
        except Exception:
            logger.exception('Could not note the library size')
        await asyncio.sleep(interval_seconds)


# ---------------------------------------------------------------------------
# Playlist Monitor provenance and statistics (downtify/watch_stats.py)
# ---------------------------------------------------------------------------


def _watch_file_facts(
    paths: Iterable[str],
) -> tuple[dict[str, int], dict[str, str]]:
    """``({path: size}, {path: provider})`` for the library files among
    *paths* still on disk.

    Read off the library listing snapshot, so a file it has costs no disk
    access; one it lacks (a download not merged into it yet) is looked up
    on disk.
    """

    wanted = {norm_path(path) for path in paths}
    wanted.discard('')
    if not wanted:
        return {}, {}
    ctx = library_context()
    try:
        listing = listing_for_request(ctx)
    except Exception:
        logger.opt(exception=True).warning(
            'Library listing unavailable for the watch statistics'
        )
        listing = []
    by_file = {}
    for entry in listing:
        name = norm_path(entry.get('file'))
        if name in wanted:
            by_file[name] = entry
    sizes: dict[str, int] = {}
    keys: dict[str, str] = {}
    for name in wanted:
        entry = by_file.get(name)
        if entry is not None:
            sizes[name] = int(entry.get('size') or 0)
            keys[name] = entry_content_key(entry)
            continue
        full = resolve_library_file(name, ctx)
        try:
            size = full.stat().st_size if full is not None else -1
        except OSError:
            size = -1
        if size >= 0:
            sizes[name] = size
            keys[name] = file_content_key_from_name_and_size(name, size) or ''
    return sizes, providers_for(state.file_providers, keys)


def _watch_summary(
    watch: MonitoredPlaylist, usernames: dict[int, str]
) -> dict[str, Any]:
    """What the provenance panel shows of a watch - enough to tell two
    watches of the same link apart (id, owner, when it was added)."""

    return {
        'id': watch.id,
        'name': watch.name,
        'url': watch.url,
        'kind': watch.kind,
        'source': watch.source,
        'enabled': watch.enabled,
        'created_at': watch.created_at,
        'owner': usernames.get(watch.user_id, ''),
    }


def _sees_watch(request: Request, owner_id: int) -> bool:
    """Whether *request* may see a watch of *owner_id* by name."""

    if request_is_admin(request):
        return True
    user_id = request_user_id(request)
    return bool(user_id) and owner_id == user_id


@router.get('/api/monitor/stats')
async def monitor_stats(
    request: Request, days: int = DEFAULT_DAYS
) -> dict[str, Any]:
    """Each watch's storage, download status and activity over the last
    *days* - see :func:`downtify.watch_stats.watch_stats`."""

    db = _require_monitor_db()
    scope = None if request_is_admin(request) else request_user_id(request)
    return await asyncio.to_thread(_monitor_stats, db, scope, days)


def _monitor_stats(
    db: PlaylistMonitorDB, scope: Optional[int], days: int
) -> dict[str, Any]:
    associations = db.list_all_downloaded_tracks()
    sizes, file_providers = _watch_file_facts(
        row['filename'] for row in associations
    )
    return watch_stats(
        [w for w in db.list_playlists(scope) if w.kind != KIND_PODCAST],
        associations,
        db.history.events(),
        sizes,
        now=datetime.now(timezone.utc),
        days=clamp_days(days),
        providers=file_providers,
        failures=db.history.failure_counts(),
    )


@router.get('/api/monitor/provenance')
async def monitor_provenance(
    request: Request, file: str = ''
) -> dict[str, Any]:
    """Which watch first downloaded a library file, and which hold it."""

    db = _require_monitor_db()
    name = norm_path(file)
    if not name:
        raise HTTPException(status_code=400, detail='A file is required')
    return await asyncio.to_thread(_monitor_provenance, db, name, request)


def _monitor_provenance(
    db: PlaylistMonitorDB, name: str, request: Request
) -> dict[str, Any]:
    history = db.history
    holdings = history.holdings(name)
    events = history.events(filename=name)
    if not holdings and not events and state.track_index is not None:
        # The watches may still name the song's old path.
        tid = state.track_index.spotify_id_for_filename(name)
        if tid:
            holdings = history.holdings(name, {tid})
            events = history.events(filename=name, track_ids={tid})
    found = provenance(
        holdings, events, {w.id: w for w in db.list_playlists()}
    )
    usernames = _usernames() if request_is_admin(request) else {}
    watches = [
        {
            **_watch_summary(holder['watch'], usernames),
            'added_at': holder['added_at'],
            'outcome': holder['outcome'],
            'initial': holder['initial'],
        }
        for holder in found['holders']
        if _sees_watch(request, holder['watch'].user_id)
    ]
    origin = found['origin']
    if origin is not None:
        watch = origin.pop('watch')
        if not _sees_watch(request, origin.pop('user_id')):
            # Another account's watch: when, not whose.
            origin = {
                'hidden': True,
                'at': origin['at'],
                'initial': origin['initial'],
                'estimated': origin['estimated'],
            }
        else:
            origin['watch'] = (
                _watch_summary(watch, usernames) if watch else None
            )
    return {
        'file': name,
        'origin': origin,
        'watches': watches,
        'others': len(found['holders']) - len(watches),
    }


def _failures_with_next_try(
    failures: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Each failing song with ``next_try``: when its watch tries it again
    (ISO), ``None`` on the next check (downtify/retry_backoff.py)."""

    waiting = retry_backoff.waiting(failures)
    return [
        {
            **row,
            'next_try': (
                waiting[str(row.get('track_id'))].isoformat()
                if str(row.get('track_id')) in waiting
                else None
            ),
        }
        for row in failures
    ]


@router.delete('/api/monitor/playlists/{playlist_id}/failures')
async def monitor_playlist_clear_failures(
    playlist_id: int, request: Request
) -> dict[str, Any]:
    """Forget a watch's failing songs, so its next checks show only what
    still fails (after a settings change, say). They are tried again on
    the next check either way."""

    db = _require_monitor_db()
    watch = await asyncio.to_thread(
        _monitor_watch_for_request, playlist_id, request
    )
    if watch is None:
        raise HTTPException(
            status_code=404, detail='Monitored playlist not found'
        )
    removed = await asyncio.to_thread(db.history.forget_failures, watch.id)
    return {'removed': removed}


@router.get('/api/monitor/playlists/{playlist_id}/tracks')
async def monitor_playlist_tracks(
    playlist_id: int, request: Request
) -> dict[str, Any]:
    """The songs a watch holds, newest first, as ``GET /tracks`` rows -
    with how and when each got there - plus the ones failing."""

    db = _require_monitor_db()
    watch = await asyncio.to_thread(
        _monitor_watch_for_request, playlist_id, request
    )
    if watch is None:
        raise HTTPException(
            status_code=404, detail='Monitored playlist not found'
        )
    return await asyncio.to_thread(_monitor_watch_tracks, db, watch, request)


def _monitor_watch_tracks(
    db: PlaylistMonitorDB, watch: MonitoredPlaylist, request: Request
) -> dict[str, Any]:
    events = db.history.events()
    firsts = first_events(
        event
        for event in events
        if event['playlist_id'] == watch.id
        and event['watch_key'] == watch.spotify_id
    )
    added: dict[str, dict[str, Any]] = {}
    for track_id, filename in db.get_track_filenames(watch.id).items():
        name = norm_path(filename)
        if not name:
            continue
        first = firsts.get((watch.id, watch.spotify_id, track_id)) or {}
        info = {
            'track_id': track_id,
            'added_at': first.get('happened_at') or '',
            'outcome': first.get('outcome') or OUTCOME_UNKNOWN,
            'initial': bool(first.get('initial')),
            'provider': first.get('provider') or '',
        }
        known = added.get(name)
        if known is None or info['added_at'] < known['added_at']:
            added[name] = info
    order = sorted(added, key=lambda n: added[n]['added_at'], reverse=True)
    on_disk = list_entries_for_stored_paths(library_context(), order)
    holders = holders_by_file(db.list_all_downloaded_tracks())
    fetched_by = {
        **providers_from_events(events),
        **providers_for(
            state.file_providers,
            {entry['file']: entry_content_key(entry) for entry in on_disk},
        ),
    }
    tracks = []
    for entry in visible_entries(on_disk, request):
        name = norm_path(entry['file'])
        info = added.get(name, {})
        tracks.append({
            **entry,
            'watch': {
                **info,
                'provider': fetched_by.get(name) or info.get('provider', ''),
                'shared_with': max(0, len(holders.get(name, ())) - 1),
            },
        })
    return {
        'watch': {
            **watch.to_dict(),
            'read_failure': watch_reads.reads.status(watch.id),
        },
        'tracks': tracks,
        'missing': len(order) - len(on_disk),
        'failures': _failures_with_next_try(db.history.failures(watch.id)),
    }
