"""HTTP routes: search.

* ``GET  /api/songs/search``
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
* ``GET  /api/preview`` (a song's 30 s preview clip from Deezer, for a
  song with no ``preview_url`` of its own - ``?artist=&title=&duration=``,
  response ``{preview_url}``, ``""`` when Deezer has no matching song)
* ``GET  /api/buy`` (where to buy a song, album or artist's music to
  support them - ``?artist=&title=&album=&country=``, response ``{kind,
  query, links}``: the iTunes Store item with its price when found,
  Bandcamp and Qobuz searches, the artist's website from their saved
  profile - see ``downtify.discovery.buy_links``)
* ``GET  /api/similar/tracks`` (tracks similar to ``?artist=&track=``
  via YouTube Music's own radio mix for the track - downloadable song
  rows plus ``match`` - see
  ``downtify.sources.providers.youtube_similar_tracks``)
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
from loguru import logger

from downtify.discovery import artist_profile, catalogue_fallback
from downtify.discovery.buy_links import buy_links
from downtify.library import library_only
from downtify.metadata import apple_catalogue, deezer, spotify
from downtify.metadata.deezer_access import DeezerClosed
from downtify.services import access
from downtify.services import activity as activity_service
from downtify.services import artists as artist_service
from downtify.services import settings as app_settings
from downtify.services.state import state
from downtify.sources import providers
from downtify.web import deps

router = APIRouter(dependencies=[Depends(deps.library_only_guard)])


@router.get('/api/songs/search')
def search_endpoint(
    query: str = Query(''), request: Request = None
) -> list[dict[str, Any]]:
    if library_only.enabled(state.settings):
        return library_only.search(access.entries_for_request(request), query)
    results = providers.search_songs(query, limit=20)
    if results:
        return [{**song, 'download_by_metadata': True} for song in results]
    q = query.strip()
    if not q or 'slskd' not in app_settings.effective_audio_providers(
        state.settings
    ):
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
    wanted = activity_service.user_preferences(request).get(
        'search_albums', state.settings.get('search_albums', True)
    )
    if not wanted:
        return []
    if library_only.enabled(state.settings):
        return access.local_catalog_for_request(request, query, limit)[
            'albums'
        ]
    return providers.search_albums(query, limit=limit)


# A Deezer id, or YouTube Music's while Deezer's public API is closed.
_ARTIST_ID = catalogue_fallback.ANY_ARTIST_ID
_ALBUM_ID = catalogue_fallback.ANY_ALBUM_ID


@router.get('/api/finder/search')
def finder_search_endpoint(
    query: str = Query(''),
    limit: int = Query(25, ge=1, le=50),
    request: Request = None,
) -> dict[str, Any]:
    try:
        if library_only.enabled(state.settings):
            rows = access.local_catalog_for_request(request, query, limit)
            return {
                'songs': rows['tracks'],
                'albums': rows['albums'],
                'artists': rows['artists'],
            }
        return catalogue_fallback.or_fallback(
            lambda: deezer.finder_search(query, limit=limit),
            lambda: catalogue_fallback.search(query, limit),
        )
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get('/api/finder/artist')
def finder_artist_endpoint(
    artist_id: str = Query(..., pattern=_ARTIST_ID),
    lang: str = Query('en', max_length=16),
) -> dict[str, Any]:
    try:
        if catalogue_fallback.is_youtube_artist(artist_id):
            artist = catalogue_fallback.artist(artist_id)
        else:
            artist = deezer.finder_artist(artist_id, lang)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    # Plain text, paragraphs split by a blank line - the same cleanup a
    # saved artist bio gets, so the page never renders Deezer's HTML.
    artist['bio'] = artist_profile._format_bio_text(artist.pop('bio_html'))
    return artist


@router.get('/api/finder/artist/songs')
def finder_artist_songs_endpoint(
    artist_id: str = Query(..., pattern=_ARTIST_ID),
    name: str = Query(..., min_length=1),
) -> dict[str, Any]:
    """A Deezer artist's songs, shaped like a Finder search's
    ``{songs, albums, artists}`` (albums and artists always empty) - see
    ``downtify.metadata.deezer.finder_artist_songs``."""

    try:
        if catalogue_fallback.is_youtube_artist(artist_id):
            songs = catalogue_fallback.artist_songs(artist_id)
        else:
            songs = deezer.finder_artist_songs(artist_id, name)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {'songs': songs, 'albums': [], 'artists': []}


@router.get('/api/finder/artist/albums')
def finder_artist_albums_endpoint(
    artist_id: str = Query(..., pattern=_ARTIST_ID),
) -> list[dict[str, Any]]:
    try:
        if catalogue_fallback.is_youtube_artist(artist_id):
            return catalogue_fallback.artist_albums(artist_id)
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
    album_id: str = Query(..., pattern=_ALBUM_ID),
) -> dict[str, Any]:
    try:
        if catalogue_fallback.is_youtube_album(album_id):
            return catalogue_fallback.album(album_id)
        return deezer.finder_album(album_id)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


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
        except DeezerClosed:
            raise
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
    except (HTTPException, DeezerClosed):
        raise
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception('Failed to resolve URL {}', url)
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get('/api/preview')
async def song_preview_endpoint(
    artist: str = Query(...),
    title: str = Query(...),
    duration: Optional[float] = Query(None),
) -> dict[str, str]:
    """A song's 30 s preview clip from Deezer (Apple Music once Deezer has
    closed its public API), for a song without one of its own (a YouTube
    Music result, a long Spotify playlist's later tracks). ``""`` when
    there is no song by that artist with that title; ``503`` when the
    service couldn't be asked."""

    def find(service: Any) -> str:
        return service.find_track_preview(artist, title, duration)

    try:
        url = await asyncio.to_thread(
            catalogue_fallback.or_fallback,
            lambda: find(deezer),
            lambda: find(apple_catalogue),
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
    :mod:`downtify.discovery.buy_links`. ``country`` (two letters, ``US`` by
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
            artist_service.artist_profile_download_dir(), name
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
    ``downtify.sources.providers.youtube_similar_tracks``). Either *artist*
    or *track* alone is enough for a seed.

    Response ``{artist, track, source, tracks}`` - downloadable song
    rows plus ``match``. ``502`` when YouTube Music can't be used.
    """

    if library_only.enabled(state.settings):
        return library_only.similar(
            access.entries_for_request(request), artist, track, limit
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
