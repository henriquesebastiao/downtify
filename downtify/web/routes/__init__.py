"""FastAPI router exposed by Downtify.

The endpoints intentionally mirror the surface that the previous
``spotdl``-powered backend exposed so the existing Vue frontend keeps
working without changes.

The library is shared: every account browses every downloaded track,
album and artist - minus what an admin hid from users (see
:mod:`downtify.library.visibility`, ``GET|POST /api/library/visibility``
and ``docs/features/users.md``). Likes, playlists, batches and queue
jobs stay per-user (a ``user`` sees their own; an ``admin`` sees
everything), and who downloaded a file (:mod:`downtify.library.track_owners`)
decides who may delete it. Playing, streaming, searching and asking for
downloads are shared, and files are never stored twice.

Endpoints served by the other routers of this package:

* ``GET  /api/server/info`` (public: server id, name, version,
  ``api_version``, ``require_sign_in`` (always true), capabilities) and
  ``PATCH /api/server`` (``{name}``) - see ``downtify/web/routes/auth.py``
* ``GET  /api/auth/status``, ``POST /api/auth/login`` (``{username,
  password}``), ``POST /api/auth/logout`` (signing in), ``GET|PATCH|DELETE
  /api/auth/devices[/{id}]`` (your paired apps; everyone's for an admin),
  ``POST /api/auth/revoke-all`` (everyone signed out), ``POST
  /api/auth/pairing``, ``GET|DELETE /api/auth/pairing/{id}``, ``POST
  /api/auth/pair`` (pairing an app), ``POST /api/auth/token`` (an app
  signs in: ``{username, password, device_name, platform}``) and ``POST
  /api/auth/ws-ticket`` - see ``downtify/auth/core.py`` for who may call what
* ``GET|PATCH /api/me``, ``PUT /api/me/password``, ``GET|PUT
  /api/me/preferences``, ``POST /api/me/sign-out-everywhere`` (your
  account), ``GET|POST /api/users``, ``PATCH|DELETE /api/users/{id}``
  (admins), ``GET /api/activity``, ``GET /api/activity/now`` (admins) and
  ``POST /api/activity/playback`` (players report what they play, with
  their queue), ``GET /api/playback/sessions`` (the signed-in user's own
  players, for "Continue here") and ``POST /api/playback/transfer``
  (``{id}``: tells that player, over the WebSocket, that another device
  took over) and ``POST /api/playback/command`` (``{id, action,
  position?, queue?}``: drives one of the user's own players over the
  WebSocket; every playback report reaches the user's sockets as a
  ``playback_state`` frame), ``GET|POST|DELETE /api/playback/sync``
  (``{leader, members}``: the user's players play in sync; frames
  ``playback_sync``, and over ``WS /api/ws`` ``clock_ping`` /
  ``clock_pong`` and the leader's ``sync_state``) and ``POST
  /api/playback/sync/leave`` / ``/lead`` (``{id}``: the leader goes, the
  next member takes over; ``playback_sync`` then carries ``handover``) - see
  ``downtify/web/routes/accounts.py``
* ``GET  /api/me/storage`` (your storage quota: ``{used, limit,
  remaining, unlimited, exceeded, source, own}``), ``GET
  /api/users/storage``, ``PUT /api/users/storage/default``, ``PUT
  /api/users/{id}/storage`` (``{quota_bytes}``: bytes, ``-1`` unlimited,
  ``null`` the default) and ``POST /api/users/{id}/storage/reset``
  (admins) - see ``downtify/web/routes/storage_quota.py``. A download asked
  for, or starting, while its account is out of space is refused with
  ``507`` and a message giving the space used and left
* ``GET  /api/stats`` (the signed-in account's own listening and
  download stats - ``?days=`` 7, 30, 90, 365 or 0 for all time,
  ``?tz=`` its UTC offset in minutes: ``{days, from, to, unit,
  tracked_since, listening, downloads, series}`` - top artists, albums,
  songs and genres from its play history, what it downloaded, and both
  per day, week or month - and ``years``, the years it has plays in),
  ``GET /api/stats/year`` (**Your year in music**: ``?year=&tz=`` -
  ``{year, from, to, years, since, totals, top_artists, top_songs,
  top_albums, genres, months, busiest_day, first_song, new_artists,
  streak}``), ``POST /api/stats/listens`` (a streamed song
  that isn't in the library played long enough - body ``{artist, title,
  album, duration, genre, played_at, play_id}``; play history only,
  Discover isn't told) and ``DELETE /api/stats/listens`` (clear the
  account's play history; Discover's listens stay) - see
  ``downtify/web/routes/stats.py``
* ``GET|PATCH /api/me/listenbrainz`` (your own plays sent to your
  ListenBrainz profile: ``{enabled, navidrome_sends, token_set,
  token_hint, server, user_name, refused, sending, sent, last_sent,
  last_error, pending}``; PATCH ``{enabled, navidrome_sends}``) and
  ``PUT /api/me/listenbrainz/token`` (``{token, server}``, checked with
  ListenBrainz first; ``''`` removes it), ``GET
  /api/me/listenbrainz/discovery`` (the weekly playlists ListenBrainz
  makes for you and their watches) and ``PATCH
  /api/me/listenbrainz/discovery/{watch_id}`` (``{mode, weeks}``: what
  happens to songs that leave one) - see
  ``downtify/web/routes/listenbrainz.py``
* ``/api/v1/...``: the apps' API, by track id - ``GET /api/v1/library``
  (``?since=`` change feed), ``GET /api/v1/tracks/{id}`` (and
  ``/stream``, ``/cover``, ``/lyrics``), ``GET|POST|DELETE
  /api/v1/playlists`` (``/rename``, ``/tracks``, ``/order``),
  ``POST|DELETE /api/v1/playlists/follow``, ``POST /api/v1/playlists/seen``,
  ``GET|POST /api/v1/playlists/hidden``,
  ``GET /api/v1/usernames``, ``GET|PUT /api/v1/likes`` and
  ``POST /api/v1/sign`` - see
  ``downtify/web/routes/mobile.py`` and ``docs/mobile-client-contract.md``
* ``GET|POST /rest/<method>[.view]``: the Subsonic API for Subsonic and
  OpenSubsonic apps (signed in with an app password), and ``GET|POST
  /api/auth/subsonic`` (what an app needs; ``{name}`` makes an app
  password, shown once: ``{device, username, password}``) - see
  ``downtify/web/routes/subsonic.py`` and ``docs/features/subsonic.md``
* ``GET  /metrics``: Prometheus metrics (downloads, HTTP requests, queue,
  library, disk), off until ``DOWNTIFY_METRICS=true``; with
  ``DOWNTIFY_METRICS_TOKEN`` it wants ``Authorization: Bearer <token>`` -
  see ``downtify/web/routes/metrics.py`` and ``docs/features/metrics.md``
"""
