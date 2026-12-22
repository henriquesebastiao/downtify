r"""HTTP routes: discover.

* ``GET  /api/discover/chart`` (Deezer's own global "what's trending"
  chart - no auth, no genre filter - as ``{tracks, albums, artists,
  playlists}``; tracks are shaped like ``/api/songs/search``
  (``source: 'deezer'``, plus ``preview_url`` when Deezer offers a 30s
  clip) and downloadable the same way; albums/artists/playlists are
  read-only summaries - Downtify has no Deezer discography resolver,
  so their ``url`` only opens on Deezer, unlike a YouTube Music/Spotify
  result). Once Deezer has closed its public API, this and the Discover
  answers below come from YouTube Music and Apple's charts instead, in
  the same shape - see ``downtify.discovery.catalogue_fallback``;
  ``country`` picks the chart then, and the answer has ``source`` and
  ``country``
* ``POST /api/discover`` (suggested artists the library doesn't have
  yet - body ``{library: [{name, tracks, liked}]}``, the Library page's
  own artist grouping; response ``{artists: [{name, deezer_id,
  picture_url, fans, score, because}], seeds, partial}`` - see
  ``downtify.discovery.discover``), ``POST /api/discover/collections`` (albums and
  playlists built on those artists - same body plus ``albums: [{artist,
  title}]`` and ``playlist_ids``; response ``{albums, more_albums,
  playlists, artist_urls, partial}``; Spotify only), ``POST
  /api/discover/collections/deezer`` (the same shelves from Deezer
  alone, the web page's first answer - body adds ``playlist_names``;
  every item carries ``source: 'deezer'`` and Deezer ids, albums also
  ``key``, playlists are Deezer's "100% <artist>"), ``POST
  /api/discover/collections/spotify`` (what Spotify adds, the second
  answer - body adds ``shown``, the album ``key``\ s already on the page;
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
"""

from __future__ import annotations

import asyncio
from typing import (
    Any,
    Optional,
)

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
)

from downtify.discovery import catalogue_fallback
from downtify.discovery.discover import (
    DiscoverStore,
    collections,
    deezer_collections,
    recommendations,
    spotify_collections,
)
from downtify.integrations.navidrome import (
    NavidromeClient,
    _effective_navidrome_settings,
)
from downtify.integrations.navidrome_listens import (
    StoreWithNavidrome,
    navidrome_taste,
    with_starred,
)
from downtify.library import library_only
from downtify.metadata import deezer
from downtify.player.play_history import parse_played_at
from downtify.services import access, listens
from downtify.services.state import state
from downtify.web import deps

router = APIRouter(dependencies=[Depends(deps.library_only_guard)])


@router.get('/api/discover/chart')
def discover_chart_endpoint(
    limit: int = Query(25, ge=1, le=50),
    country: str = Query('', max_length=2),
    request: Request = None,
) -> dict[str, Any]:
    try:
        if library_only.enabled(state.settings):
            return access.local_catalog_for_request(
                request, limit=limit, collections=True
            )
        return catalogue_fallback.or_fallback(
            lambda: deezer.fetch_chart(limit=limit),
            lambda: catalogue_fallback.chart(limit, country),
        )
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _discover_inputs(
    request: Request, store: DiscoverStore, library: list[Any]
) -> tuple[Any, list[Any]]:
    """The listens and library Discover weighs for *request*: with
    *Use Navidrome plays in Discover* on, an admin's also have the
    Navidrome account's plays and starred songs (see
    :mod:`downtify.integrations.navidrome_listens`). Unchanged otherwise."""

    if state.settings.get(
        'discover_navidrome_plays'
    ) is not True or not deps.request_is_admin(request):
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
    does (see ``downtify.discovery.discover``).

    Body ``{library: [{name, tracks, liked}]}``: every library artist with
    its track and liked-track counts, as the Library page groups them. The
    server adds how often each was listened to, and leaves out the library
    and the block list. A Deezer failure for some seeds isn't an error -
    the rest still count, and ``partial`` says so.
    """

    if library_only.enabled(state.settings):
        return access.local_discovery_for_request(request)
    store = deps.require_discover()
    payload = await deps.json_object(request)
    library = payload.get('library')
    if not isinstance(library, list):
        raise HTTPException(status_code=400, detail='library is required')
    store, library = await asyncio.to_thread(
        _discover_inputs, request, store, library
    )
    return await asyncio.to_thread(
        catalogue_fallback.discover,
        recommendations,
        store,
        library,
        user_id=deps.request_user_id(request),
    )


@router.post('/api/discover/collections')
async def discover_collections_endpoint(request: Request) -> dict[str, Any]:
    """Albums and playlists for the library (see
    ``downtify.discovery.discover.collections``).

    Body: the same ``library`` as ``POST /api/discover``, plus ``albums``
    (``{artist, title}`` per library album) and ``playlist_ids`` (Spotify
    ids of downloaded playlists), both left out of the answer.
    """

    if library_only.enabled(state.settings):
        return access.local_discovery_for_request(request)
    store = deps.require_discover()
    payload = await deps.json_object(request)
    library = payload.get('library')
    if not isinstance(library, list):
        raise HTTPException(status_code=400, detail='library is required')
    store, library = await asyncio.to_thread(
        _discover_inputs, request, store, library
    )
    albums = payload.get('albums')
    playlist_ids = payload.get('playlist_ids')
    return await asyncio.to_thread(
        catalogue_fallback.discover,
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
    page's first answer (see ``downtify.discovery.discover.deezer_collections``).

    Body: what ``POST /api/discover/collections`` takes, plus
    ``playlist_names`` (the library's playlist names, so a Deezer playlist
    already downloaded isn't suggested).
    """

    if library_only.enabled(state.settings):
        return access.local_discovery_for_request(request)
    store = deps.require_discover()
    payload = await deps.json_object(request)
    library = payload.get('library')
    if not isinstance(library, list):
        raise HTTPException(status_code=400, detail='library is required')
    store, library = await asyncio.to_thread(
        _discover_inputs, request, store, library
    )
    return await asyncio.to_thread(
        catalogue_fallback.discover,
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
    ``downtify.discovery.discover.spotify_collections``).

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
    store = deps.require_discover()
    payload = await deps.json_object(request)
    library = payload.get('library')
    if not isinstance(library, list):
        raise HTTPException(status_code=400, detail='library is required')
    store, library = await asyncio.to_thread(
        _discover_inputs, request, store, library
    )
    return await asyncio.to_thread(
        catalogue_fallback.discover,
        spotify_collections,
        store,
        library,
        _list_field(payload, 'albums'),
        _list_field(payload, 'playlist_ids'),
        _list_field(payload, 'shown'),
    )


@router.post('/api/discover/listens')
async def record_listen_endpoint(request: Request) -> dict[str, Any]:
    """Count one listen to ``{artist}`` - sent by the player once a track
    has played long enough to count.

    An app may also send ``track_id`` instead of ``artist`` (the track's
    album artist is used), ``played_at`` (ISO 8601, for plays it reports
    after being offline; a future time counts as now) and ``play_id``
    (the same play reported twice counts once).

    Each counted listen also goes into the account's play history (the
    Stats page, :mod:`downtify.player.play_history`), with the song's
    title, album, genre and length: from the library for a ``track_id``
    or a library ``file`` the web player sends, else the ``title``,
    ``album``, ``genre`` and ``duration`` in the body. The answer stays
    Discover's row, as before.
    """

    store = deps.require_discover()
    payload = await deps.json_object(request)
    artist = str(payload.get('artist') or '')
    track_id = str(payload.get('track_id') or '')
    library_row: Optional[dict[str, Any]] = None
    if track_id and state.library_sync is not None:
        library_row = await asyncio.to_thread(
            state.library_sync.row_for, track_id
        )
    if not artist and track_id:
        artist = str((library_row or {}).get('album_artist') or '')
    when = parse_played_at(payload.get('played_at'))
    play_id = str(payload.get('play_id') or '').strip()
    user_id = deps.request_user_id(request)
    row = await asyncio.to_thread(
        store.record_listen, artist, when, play_id, user_id
    )
    if row is None:
        raise HTTPException(status_code=400, detail='artist is required')
    await asyncio.to_thread(
        listens.note_play, payload, artist, library_row, when, play_id, user_id
    )
    return row


@router.delete('/api/discover/listens')
async def clear_listens_endpoint(request: Request) -> dict[str, Any]:
    """Forget every counted listen of one's own. The library and likes
    are untouched."""

    store = deps.require_discover()
    scope = (
        None
        if deps.request_is_admin(request)
        else deps.request_user_id(request)
    )
    cleared = await asyncio.to_thread(store.clear_listens, scope)
    return {'cleared': cleared}


@router.get('/api/discover/blocked')
async def blocked_artists_endpoint(request: Request) -> list[dict[str, Any]]:
    store = deps.require_discover()
    scope = (
        None
        if deps.request_is_admin(request)
        else deps.request_user_id(request)
    )
    return await asyncio.to_thread(store.blocked, scope)


@router.post('/api/discover/blocked')
async def block_artist_endpoint(request: Request) -> dict[str, Any]:
    """Never suggest ``{name}`` again. Blocking twice is a no-op."""

    store = deps.require_discover()
    payload = await deps.json_object(request)
    row = await asyncio.to_thread(
        store.block,
        str(payload.get('name') or ''),
        deps.request_user_id(request),
    )
    if row is None:
        raise HTTPException(status_code=400, detail='name is required')
    return row


@router.delete('/api/discover/blocked')
async def unblock_artist_endpoint(
    request: Request, name: str = Query(...)
) -> dict[str, Any]:
    store = deps.require_discover()
    scope = (
        None
        if deps.request_is_admin(request)
        else deps.request_user_id(request)
    )
    removed = await asyncio.to_thread(store.unblock, name, scope)
    return {'name': name, 'removed': removed}
