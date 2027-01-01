"""HTTP routes: settings.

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
  ratings for the Navidrome library, see downtify/integrations/navidrome_ratings.py)
* ``GET  /api/slskd/unreliable`` (admin: the Soulseek users asked last
  for now), ``DELETE /api/slskd/unreliable/{username}`` and
  ``DELETE /api/slskd/unreliable`` (a fresh start for one, or for all)
* ``POST /api/proxy/test`` (admin: test outbound proxy reachability)
* ``GET  /api/cookies`` (current YouTube cookie configuration)
* ``POST /api/cookies`` (upload a Netscape cookies.txt as the raw request
  body - no multipart, so no ``python-multipart`` dependency)
* ``POST /api/cookies/check`` (keep-alive now: rotate and save the session
  cookies, then report ``health``)
* ``DELETE /api/cookies`` (remove the uploaded cookies.txt)
"""

from __future__ import annotations

import asyncio
import json
from typing import (
    Any,
)

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
)
from loguru import logger

from downtify.core import backup
from downtify.core.fs_suggest import suggest_directories
from downtify.downloads import disk_guard, music_video
from downtify.integrations import check as integration_check
from downtify.integrations import (
    navidrome_ratings,
)
from downtify.integrations.navidrome import (
    _effective_navidrome_settings,
)
from downtify.library import library_only
from downtify.library.external import (
    effective_external_library,
)
from downtify.library.paths_cache import (
    invalidate_library_paths_cache,
)
from downtify.maintenance import memory
from downtify.maintenance import slots as maintenance_slots
from downtify.metadata import musicbrainz
from downtify.services import activity as activity_service
from downtify.services import downloads as download_service
from downtify.services import library as library_service
from downtify.services import settings as app_settings
from downtify.services import state as app_state
from downtify.services.state import state
from downtify.sources import providers, slskd_peers
from downtify.sources.deemix import DeemixError, check_deemix
from downtify.sources.deemix import (
    normalize_settings as normalize_deemix_settings,
)
from downtify.sources.deemix import (
    validate_settings as validate_deemix_settings,
)
from downtify.sources.quality_ladder import normalize_ladder
from downtify.sources.slskd import (
    reset_slskd_parallelism,
)
from downtify.sources.ytdlp import cookie_refresh
from downtify.sources.ytdlp.cookies import (
    MAX_COOKIES_BYTES,
    CookiesStore,
    InvalidCookiesFile,
)
from downtify.tagging import lyrics
from downtify.upgrade.audio_formats import normalize_formats
from downtify.web import deps

router = APIRouter(dependencies=[Depends(deps.library_only_guard)])


@router.get('/api/slskd/misses')
def slskd_misses_summary(request: Request) -> dict[str, Any]:
    """Why downloads didn't come from slskd: counts per reason, what was
    used instead, and the latest songs (admins only)."""

    if not deps.request_is_admin(request):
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

    if not deps.request_is_admin(request):
        raise HTTPException(status_code=403, detail='Admins only')
    store = state.slskd_misses
    return {'removed': store.reset() if store is not None else 0}


@router.get('/api/slskd/unreliable')
def slskd_unreliable(request: Request) -> dict[str, Any]:
    """The Soulseek users who kept transfers waiting and are asked after
    the others for now, never blocked (admins only)."""

    if not deps.request_is_admin(request):
        raise HTTPException(status_code=403, detail='Admins only')
    return {'users': slskd_peers.rows()}


@router.delete('/api/slskd/unreliable')
def slskd_unreliable_clear(request: Request) -> dict[str, Any]:
    """Give all of them a fresh start."""

    if not deps.request_is_admin(request):
        raise HTTPException(status_code=403, detail='Admins only')
    return {'removed': slskd_peers.forget_all()}


@router.delete('/api/slskd/unreliable/{username:path}')
def slskd_unreliable_forget(request: Request, username: str) -> dict[str, Any]:
    """Give one user a fresh start. Their name may hold slashes."""

    if not deps.request_is_admin(request):
        raise HTTPException(status_code=403, detail='Admins only')
    return {'removed': int(slskd_peers.forget(username))}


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
    app_state.spawn_task(
        asyncio.to_thread(cookie_refresh.refresh_cookies, store),
        name='cookie-check-after-upload',
    )
    return {**store.status(), 'warnings': warnings}


@router.post('/api/cookies/check')
async def check_cookies_endpoint() -> dict[str, Any]:
    """Run the cookie keep-alive now: rotate the session cookies, save the
    new values and report whether YouTube still sees a signed-in account
    (``health`` in the answer - see ``downtify/sources/ytdlp/cookie_refresh.py``)."""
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
        if 'memory_budget_gb' in payload:
            try:
                memory.parse_budget_gb(payload['memory_budget_gb'])
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from None
        slskd_payload = payload.get('slskd')
        if isinstance(slskd_payload, dict) and slskd_payload.get('ladder'):
            try:
                if not isinstance(slskd_payload['ladder'], dict):
                    raise ValueError('The quality ladder must be an object.')
                normalize_ladder(slskd_payload['ladder'])
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from None
        slskd_cfg = app_settings.effective_slskd_settings(pending)
        navidrome_cfg = _effective_navidrome_settings(pending)
        deemix_cfg = app_settings.effective_deemix_settings(pending)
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
        app_settings.validate_integration_settings(
            slskd_cfg if 'slskd' in payload else {},
            navidrome_cfg if 'navidrome' in payload else {},
        )
        if 'library_only' in payload:
            _set_library_only(payload['library_only'])
        for key, raw_value in payload.items():
            if key not in app_settings.DEFAULT_SETTINGS:
                continue
            if key == 'max_parallel_downloads':
                state.settings[key] = app_settings.clamp_parallel_downloads(
                    raw_value
                )
            elif key == 'maintenance_download_slots':
                state.settings[key] = maintenance_slots.clamp(raw_value)
            elif key == 'min_free_space_gb':
                state.settings[key] = disk_guard.min_free_gb({key: raw_value})
            elif key == 'memory_budget_gb':
                state.settings[key] = memory.parse_budget_gb(raw_value)
            elif key == 'download_retry_budget_minutes':
                state.settings[key] = app_settings.clamp_retry_budget(
                    raw_value
                )
            elif key == 'download_delay_seconds':
                state.settings[key] = app_settings.clamp_download_delay(
                    raw_value
                )
            elif key == 'max_track_duration_seconds':
                state.settings[key] = app_settings.clamp_track_duration(
                    raw_value
                )
            elif key == 'external_sync_delay_seconds':
                state.settings[key] = app_settings.clamp_download_delay(
                    raw_value
                )
            elif key == 'cover_resolution':
                state.settings[key] = app_settings.clamp_cover_resolution(
                    raw_value
                )
            elif key == 'cover_min_resolution':
                state.settings[key] = app_settings.clamp_cover_min_resolution(
                    raw_value
                )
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
                'keep_youtube_original',
                'artist_watch_deezer',
                'artist_watch_musicbrainz',
                'artist_watch_complete_albums',
                'aurral_enabled',
                'subsonic_enabled',
                'subsonic_online_search',
                'per_user_library',
                'user_folders',
                'discover_navidrome_plays',
            }:
                state.settings[key] = raw_value is True
            elif key == 'ui_language':
                # Not a language code: the saved one stays.
                state.settings[key] = app_settings.clean_ui_language(
                    raw_value
                ) or (state.settings.get(key, ''))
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
            elif key in {'download_music_videos', 'music_video_lyric_videos'}:
                state.settings[key] = raw_value is True
            elif key == 'music_video_artists':
                state.settings[key] = music_video.clean_artists(raw_value)
            elif key == 'music_video_name':
                state.settings[key] = music_video.clean_template(raw_value)
            elif key == 'music_video_format':
                state.settings[key] = music_video.clean_format(raw_value)
            elif key == 'music_video_quality':
                state.settings[key] = music_video.clean_quality(raw_value)
            elif key == 'music_video_shared':
                state.settings[key] = music_video.clean_shared(raw_value)
            elif key == 'lyrics_lrc_dir':
                state.settings[key] = str(raw_value or '').strip()
            else:
                state.settings[key] = raw_value
        if {'audio_providers', 'slskd', 'deemix'} & set(payload):
            state.settings['audio_providers'] = (
                app_settings.effective_audio_providers(state.settings)
            )
            if state.settings['audio_providers'] != (
                app_settings.effective_audio_providers(previous)
            ):
                # Other sources may have what failed: every failing
                # watch song is tried on its next check.
                download_service.start_retry_waits_over(
                    'the audio sources changed'
                )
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
                'maintenance_download_slots',
                'avoid_formats',
                'format',
            } & set(payload):
                state.downloader.slskd_settings = (
                    state.downloader._normalize_slskd_settings(
                        app_settings.effective_slskd_settings(state.settings)
                    )
                )
                state.downloader.slskd_settings['output_dir'] = str(
                    state.downloader.download_dir
                )
                state.downloader.audio_providers = (
                    app_settings.effective_audio_providers(state.settings)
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
                    app_settings.effective_lyrics_providers(state.settings)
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
            if 'keep_youtube_original' in payload:
                state.downloader.keep_youtube_original = state.settings[
                    'keep_youtube_original'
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
        if 'max_parallel_downloads' in payload and (
            state.settings['max_parallel_downloads']
            != app_settings.clamp_parallel_downloads(
                previous.get('max_parallel_downloads')
            )
        ):
            # A new pool: downloads already running keep the slot they
            # hold in the old one.
            state.download_semaphore = asyncio.Semaphore(
                state.settings['max_parallel_downloads']
            )
            reset_slskd_parallelism(
                app_settings.effective_slskd_settings(state.settings)
            )
        if 'maintenance_download_slots' in payload and (
            maintenance_slots.dedicated(state.settings)
            != maintenance_slots.dedicated(previous)
        ):
            # A new pool: maintenance downloads already running keep the
            # slot they hold in the old one.
            state.maintenance_semaphore = maintenance_slots.build(
                state.settings
            )
            reset_slskd_parallelism(
                app_settings.effective_slskd_settings(state.settings)
            )
        if (
            'max_parallel_downloads' in payload
            or 'maintenance_download_slots' in payload
        ):
            # The maintenance downloads still waiting move to the new
            # slots, and Focus gets its new number of them.
            maintenance_slots.refresh()
        if 'cover_resolution' in payload:
            providers.set_cover_resolution(state.settings['cover_resolution'])
        if 'cover_min_resolution' in payload:
            providers.set_cover_minimum(state.settings['cover_min_resolution'])
        if 'external_library' in payload:
            invalidate_library_paths_cache()
            library_service.unmap_removed_extra_folders(
                previous, state.settings
            )
        app_state.normalize_lyrics_location(state.settings)
        app_state.bind_lrc_resolver()
    if state.settings_path is not None:
        app_settings.save_settings(state.settings_path, state.settings)
    after = json.loads(json.dumps(state.settings, sort_keys=True, default=str))
    # Names only: values may be passwords and API keys. The page telling
    # the server its language isn't somebody changing settings.
    changed = sorted(
        key
        for key in after
        if after.get(key) != previous.get(key) and key != 'ui_language'
    )
    if changed:
        await activity_service.log_activity(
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


@router.post('/api/deemix/test')
async def test_deemix_endpoint(request: Request) -> dict[str, Any]:
    """Test the unsaved Deemix form without adding any queue item."""
    payload = await deps.json_object(request)
    cfg = normalize_deemix_settings(payload or state.settings.get('deemix'))
    return await asyncio.to_thread(check_deemix, cfg)


@router.post('/api/slskd/test')
async def test_slskd_endpoint(request: Request) -> dict[str, Any]:
    """Try a slskd configuration without saving it.

    The body is the ``slskd`` settings object as it stands in the form; an
    empty body tests the saved one. A failed test is a normal answer, not
    an error: ``{ok, server, checks: [{id, status, code, detail}]}``.
    """

    payload = await deps.json_object(request)
    saved = state.settings.get('slskd')
    cfg = app_settings.effective_slskd_settings({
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

    payload = await deps.json_object(request)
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


def _default_musicbrainz_kinds(value: Any, saved: Any) -> list[str]:
    """The ``artist_watch_musicbrainz_kinds`` setting from a save: the
    ``musicbrainz.KINDS`` names in *value*, in their order (unknown ones
    dropped); the *saved* list when *value* isn't a list."""

    if not isinstance(value, list):
        value = saved if isinstance(saved, list) else []
    names = {str(kind) for kind in value}
    return [kind for kind in musicbrainz.KINDS if kind in names]
