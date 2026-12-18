"""HTTP routes: library tools.

* ``GET  /api/library/replace/candidates`` (versions of a library track
  to pick from: YouTube Music and YouTube results, or a pasted link) and
  ``POST /api/library/replace`` (body ``{file, video_id}``: replace the
  track's audio with that video in place, as a queue job - see
  ``downtify/upgrade/audio_replace.py``); ``POST /api/library/replace/upload``
  (``?file=&name=``, the raw audio file as the body: replace with an
  uploaded file), ``GET|DELETE /api/library/replace/protected``
  (``?file=``: whether downloads leave a hand-replaced file alone, and
  lifting that - ``downtify/upgrade/hand_replaced.py``)
* ``POST /api/library/compilation`` (body ``{files, compilation}``: mark
  or unmark an album as a various-artists compilation - rewrites its
  album-artist tag and compilation flag in place and remembers it for
  later downloads; see ``downtify/tagging/compilation.py``)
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
* ``GET  /api/library/upgrade/music-videos`` (the music videos a
  ``music_video_lookup`` run found for songs without one, not downloaded
  yet) and ``POST /api/library/upgrade/music-videos/discard`` (body
  ``{files}`` or ``{all: true}``: take them off that list)
* ``GET  /api/library/upgrade/music-videos/flagged`` (the saved music
  videos a ``music_video_check`` run found are not their song's: a
  playthrough, the song's audio with a picture), ``POST
  /api/library/upgrade/music-videos/remove`` and ``POST
  /api/library/upgrade/music-videos/keep`` (body ``{files}``: remove those
  videos, or keep them as they are)
* ``GET  /api/library/loudness`` (``?file=``: a visible track's playback
  loudness profile ``{state, gain_db, ...}``; ``unanalysed`` with a
  zero gain when it has no valid measurement - see
  ``downtify/tagging/loudness.py``), ``GET /api/library/loudness/status`` and
  ``POST /api/library/loudness/{start,pause,resume}`` (admin: the
  analysis queue's counts; ``start`` queues the whole library again,
  reusing the measurements of unchanged files)
"""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from dataclasses import replace as replace_spec
from pathlib import Path
from typing import (
    Any,
    Callable,
    Optional,
)
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Query,
    Request,
)
from fastapi.responses import JSONResponse
from loguru import logger

from downtify.downloads import download_sources, music_video
from downtify.downloads.downloader import (
    DOWNLOAD_EXECUTOR,
)
from downtify.downloads.queue import (
    queue_pause,
)
from downtify.integrations.navidrome import (
    NavidromeClient,
    _effective_navidrome_settings,
)
from downtify.library import song_details as song_details_lib
from downtify.library.catalog import (
    refresh_library_listing_files,
    resolve_library_file,
)
from downtify.library.delete import remove_music_video
from downtify.library.metadata import read_audio_metadata
from downtify.library.paths import locate_library_file
from downtify.library.paths_cache import (
    invalidate_library_paths_cache,
)
from downtify.maintenance import coordinator as coordinator_module
from downtify.maintenance import gate as maintenance_gate
from downtify.maintenance import jobs
from downtify.maintenance import slots as maintenance_slots
from downtify.playlists.likes import (
    content_key_for,
)
from downtify.services import access, library_events, ownership
from downtify.services import activity as activity_service
from downtify.services import downloads as download_service
from downtify.services import state as app_state
from downtify.services.state import state
from downtify.sources import providers
from downtify.tagging import compilation, cover_sources, lyrics
from downtify.upgrade import audio_replace
from downtify.upgrade import runner as library_upgrade
from downtify.web import deps

router = APIRouter(dependencies=[Depends(deps.library_only_guard)])

_VIDEO_ID_RE = re.compile(r'^[A-Za-z0-9_-]{11}$')


# Files whose audio is being replaced right now.
_replacing: set[str] = set()
#: Files an upload is arriving for, or being handed to the maintenance
#: line for: a second upload of the same song is refused meanwhile.
_uploading: set[str] = set()
#: Replacements started (by hand or from the maintenance line), newest
#: last, for the Maintenance page: ``{id, file, state, error}``.
_replace_runs: list[dict[str, Any]] = []
#: Replacements kept in :data:`_replace_runs`.
REPLACE_RUNS_KEPT = 10


def _replace_run(file: str) -> dict[str, Any]:
    run = {'id': uuid.uuid4().hex[:12], 'file': file, 'state': 'running'}
    run['error'] = ''
    _replace_runs.append(run)
    del _replace_runs[:-REPLACE_RUNS_KEPT]
    return run


def _end_run(
    run: Optional[dict[str, Any]], state: str, error: str = ''
) -> None:
    if run is not None:
        run.update(state=state, error=error[:300])


def replace_runs() -> list[dict[str, Any]]:
    """The latest replacements (copies), for the task sources."""

    return [dict(run) for run in _replace_runs]


def _replace_waiting(file: str) -> bool:
    """Whether a replacement of *file* already waits its turn."""

    coord = coordinator_module.coordinator
    if coord is None:
        return False
    return any(
        run['kind'] == 'replace_audio'
        and (run.get('options') or {}).get('file') == file
        for run in coord.view()['waiting']
    )


def _refuse_if_replacing(file: str) -> None:
    if file in _replacing or file in _uploading or _replace_waiting(file):
        raise HTTPException(
            status_code=409, detail='This track is already being replaced'
        )


def _with_file(out: Any, file: str) -> Any:
    """A start answer; a 202 (waiting its turn) also names the file."""

    if isinstance(out, JSONResponse) and out.status_code == 202:
        body = json.loads(out.body)
        return JSONResponse(status_code=202, content={**body, 'file': file})
    return out


def _replaceable_track(file: str) -> tuple[Path, dict[str, Any]]:
    """A library file and its tags, or 404/400."""

    full = resolve_library_file(file, app_state.library_context())
    if full is None:
        raise HTTPException(status_code=404, detail='File not found')
    try:
        audio_replace.replacement_format(full)
    except audio_replace.ReplaceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return full, read_audio_metadata(full)


def track_summary(file: str, entry: dict[str, Any]) -> dict[str, Any]:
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
        'track': track_summary(file, entry),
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
    summary = track_summary(file, entry)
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
) -> Any:
    """Replace a library track's audio with an audio file uploaded as the
    raw request body (``name`` is its file name, for its format):
    ``{file, duration_before, duration_after, converted,
    hand_replaced}``. Same format: used as it is; another: converted to
    the file's own. The file keeps its path and tags, and downloads
    leave it alone from then on. A hand fix: it goes before the other
    library jobs, and waits only for the one running (a 202 with
    ``waiting``; the upload is kept beside the file until its turn)."""

    file = file.strip().replace('\\', '/')
    try:
        fmt = audio_replace.upload_format(name)
    except audio_replace.ReplaceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    full, entry = await asyncio.to_thread(_replaceable_track, file)
    _refuse_if_replacing(file)
    # Held until the line has the run (or started it), so a second upload
    # of this song can't slip in between.
    _uploading.add(file)
    try:
        # A name of its own: an upload kept until its turn is never
        # written over by another.
        staged = audio_replace.upload_staging_path(full, fmt, unique=True)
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
                raise HTTPException(
                    status_code=400, detail='The file is empty'
                )
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
        summary = track_summary(file, entry)
        await activity_service.log_activity(
            request,
            'audio_replaced',
            f'{summary["artist"]} - {summary["title"]}'.strip(' -'),
            {'file': file, 'upload': Path(name).name},
        )
        # A run that fails to start, or is removed from the line, takes
        # the upload away (_drop_replace_audio).
        out = await maintenance_gate.run(
            'replace_audio',
            options={
                'file': file,
                'staged': str(staged),
                'name': Path(name).name,
            },
        )
    finally:
        _uploading.discard(file)
    if isinstance(out, asyncio.Future):
        return await out
    return _with_file(out, file)


def _start_upload_replacement(file: str, staged: Path) -> asyncio.Task:
    """Replace *file*'s audio with the upload kept at *staged*, as a task
    (the route waits for it, so the answer is the replacement's)."""

    try:
        full, entry = _replaceable_track(file)
        if file in _replacing:
            raise HTTPException(
                status_code=409, detail='This track is already being replaced'
            )
    except BaseException:
        # It never began: the upload kept for it goes.
        staged.unlink(missing_ok=True)
        raise
    _replacing.add(file)
    run = _replace_run(file)
    task = app_state.spawn_task(
        _replace_from_upload(file, full, entry, staged, run),
        # Not "replace-": an upload is no external music operation.
        name='audio-upload-replace',
    )
    # Started from the line, nobody waits for it: its error is in *run*.
    task.add_done_callback(lambda t: t.cancelled() or t.exception())
    return task


async def _replace_from_upload(
    file: str,
    full: Path,
    entry: dict[str, Any],
    staged: Path,
    run: dict[str, Any],
) -> dict[str, Any]:
    try:
        try:
            old_key = content_key_for(full) or ''
        except Exception:
            old_key = ''
        bitrate = str(getattr(state.downloader, 'audio_bitrate', '') or '320')
        # A track gain like a new download's (downtify/tagging/replaygain.py).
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
    except BaseException as exc:
        _end_run(run, 'failed', str(getattr(exc, 'detail', '') or exc))
        raise
    finally:
        staged.unlink(missing_ok=True)
        _replacing.discard(file)
    await asyncio.to_thread(after_replacement, file, full, old_key)
    await asyncio.to_thread(_mark_hand_replaced, file, 'file')
    await asyncio.to_thread(_remember_replacement, file, full, entry, '')
    library_events.announce_library_changed()
    _end_run(run, 'done')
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

    payload = await deps.json_object(request)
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
    _full, entry = await asyncio.to_thread(_replaceable_track, file)
    _refuse_if_replacing(file)
    summary = track_summary(file, entry)
    await activity_service.log_activity(
        request,
        'audio_replaced',
        f'{summary["artist"]} - {summary["title"]}'.strip(' -'),
        {'file': file, 'video_id': video_id},
    )
    out = await maintenance_gate.run(
        'replace_audio', options={'file': file, 'video_id': video_id}
    )
    return _with_file(out, file)


def _start_video_replacement(file: str, video_id: str) -> dict[str, Any]:
    """Register the queue job that replaces *file*'s audio with
    *video_id* and start it: ``{job_id, file}``."""

    if state.downloader is None:
        raise HTTPException(status_code=500, detail='Downloader not ready')
    full, entry = _replaceable_track(file)
    if file in _replacing:
        raise HTTPException(
            status_code=409, detail='This track is already being replaced'
        )
    soundcloud = providers.parse_soundcloud_url(video_id)
    summary = track_summary(file, entry)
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
    download_service.mark_queued_by(song, 'replace')
    job_id = download_service.register_job(song, status='downloading')
    _replacing.add(file)
    run = _replace_run(file)
    app_state.spawn_task(
        _run_replacement(job_id, song, file, full, video_id, entry, run),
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
    run: Optional[dict[str, Any]] = None,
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
        # A fix by hand: the normal slots, or every slot during Focus.
        async with maintenance_slots.turn(hand_fix=True):
            if not await download_service.queue_turn(
                job_id, job, song, maintenance=True
            ):
                _replacing.discard(file)
                _end_run(run, 'stopped')
                return
            async with queue_pause.running(maintenance=True):
                if job.get('status') != 'downloading':
                    # It waited out a pause, shown as queued.
                    job['status'] = 'downloading'
                    await state.connections.broadcast({
                        'song': song,
                        'progress': 0,
                        'message': 'Replacing audio',
                        'status': 'downloading',
                    })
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
        _end_run(run, 'failed', str(exc))
        job.update(status='error', message=message)
        await state.connections.broadcast({
            'song': song,
            'progress': 0,
            'message': message,
            'status': 'error',
        })
        return
    _replacing.discard(file)
    await asyncio.to_thread(after_replacement, file, full, old_key)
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
    _end_run(run, 'done')
    await state.connections.broadcast({
        'song': song,
        'progress': 100,
        'message': 'Replaced',
        'status': 'done',
        'filename': file,
    })
    library_events.announce_library_changed()


def after_replacement(file: str, full: Path, old_key: str = '') -> None:
    """The caches that describe the file by its contents catch up."""

    if state.metadata_cache is not None:
        try:
            state.metadata_cache.refresh(file, full)
        except Exception:
            logger.debug('Metadata cache refresh failed for {}', file)
    # The listing the Library reads, right away (see the function).
    try:
        refresh_library_listing_files(app_state.library_context(), [file])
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
    # The music video's .nfo and tags say what the song's tags say.
    download_service.write_media_files(file)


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

    if not deps.request_user_id(request):
        raise HTTPException(status_code=401, detail='Sign in required')
    payload = await deps.json_object(request)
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
    full = (
        resolve_library_file(file, app_state.library_context())
        if file
        else None
    )
    visible = await asyncio.to_thread(
        access.filter_paths_for_request, [file], request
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
        ownership.rekey_file_owners(old_key, new_key, file)
    await asyncio.to_thread(after_replacement, file, full)
    await activity_service.log_activity(
        request, 'lyrics_offset', file, {'offset_ms': offset}
    )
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
    payload = await deps.json_object(request)
    raw_files = payload.get('files')
    if not isinstance(raw_files, list) or not raw_files:
        raise HTTPException(status_code=400, detail='files is required')
    want = payload.get('compilation')
    if not isinstance(want, bool):
        raise HTTPException(
            status_code=400, detail='compilation must be true or false'
        )
    ctx = app_state.library_context()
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
            await asyncio.to_thread(after_replacement, file, full)
        library_events.announce_library_changed()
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
            ownership.rekey_file_owners(old_keys[file], new_key, file)
        await asyncio.to_thread(after_replacement, file, full)
    if result.changed:
        library_events.announce_library_changed()
    await activity_service.log_activity(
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
    return _with_video_links(
        runner.db.jobs(int(run['id']), status=status, limit=limit)
    )


#: The library upgrade's music video runs.
_VIDEO_RUNS = frozenset({
    library_upgrade.CATEGORY_VIDEO_LOOKUP,
    library_upgrade.CATEGORY_VIDEO,
    library_upgrade.CATEGORY_VIDEO_CHECK,
    library_upgrade.CATEGORY_VIDEO_FILES,
})


def _with_video_links(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """*jobs* of a music video run, each with ``video_url``: where the
    video it found, saved or checked plays on YouTube, to look at.
    Left out for a song that has neither any more, and in other runs."""

    store = state.music_videos
    about_videos = [
        job for job in jobs if set(job.get('categories') or ()) & _VIDEO_RUNS
    ]
    if store is None or not about_videos:
        return jobs
    video_ids = {row['file']: row['video_id'] for row in store.finds()}
    for job in about_videos:
        file = str(job.get('file') or '')
        url = music_video.watch_url(
            video_ids.get(file) or store.video_id(file)
        )
        if url:
            job['video_url'] = url
    return jobs


def _refuse_if_upgrade_busy(runner: Any) -> None:
    """A second scan or start while one runs is refused at once, as it
    always was, instead of waiting in line to run again later."""

    if runner.busy():
        raise HTTPException(
            status_code=409, detail='A library upgrade is already running'
        )


@router.post('/api/library/upgrade/scan')
async def library_upgrade_scan(
    payload: dict[str, Any] = Body(default={}),
) -> Any:
    """Look at every library track and report what is behind.

    Nothing is written: the scan fills a queue the client then confirms
    with ``/api/library/upgrade/start``.
    """

    runner = _require_upgrade_runner()
    options = _upgrade_options(payload)
    _refuse_if_upgrade_busy(runner)
    # Everything the scan was asked for (the Deemix audio mode too), so a
    # run that waits, or is started again after a restart, scans the same.
    return await maintenance_gate.run(
        'upgrade_scan',
        options={
            'categories': list(getattr(options, 'categories', None) or []),
            'options': options.as_dict(),
        },
    )


@router.post('/api/library/upgrade/start')
async def library_upgrade_start(
    payload: dict[str, Any] = Body(default={}),
) -> Any:
    """Begin upgrading the scanned tracks, for the chosen categories."""

    runner = _require_upgrade_runner()
    categories = library_upgrade.normalize_categories(
        (payload or {}).get('categories')
    )
    _refuse_if_upgrade_busy(runner)
    return await maintenance_gate.run(
        'upgrade_run', options={'categories': list(categories)}
    )


@router.post('/api/library/upgrade/pause')
async def library_upgrade_pause() -> dict[str, Any]:
    """Stop after the track being worked on; the queue is kept."""

    return _require_upgrade_runner().pause()


@router.post('/api/library/upgrade/resume')
async def library_upgrade_resume() -> Any:
    """Carry on a paused upgrade.

    Paused by hand, the upgrade still counts as the running job: it holds
    the queue's turn, so it resumes at once. Paused by a failed last step
    (the Deemix imports), it is reported failed and the queue moved on:
    then it takes its turn like any start (a 202 while another job runs).
    """

    runner = _require_upgrade_runner()
    if runner.status().get('finalization_error'):
        _refuse_if_upgrade_busy(runner)
        return await maintenance_gate.run(
            'upgrade_run', options={'resume': True}
        )
    try:
        return runner.resume()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post('/api/library/upgrade/cancel')
async def library_upgrade_cancel() -> dict[str, Any]:
    """Drop the rest of the queue. Finished tracks stay upgraded."""

    return _require_upgrade_runner().cancel()


def _require_music_videos() -> Any:
    if state.music_videos is None:
        raise HTTPException(
            status_code=500, detail='Music videos are not ready'
        )
    return state.music_videos


def _entries_of(files: list[str]) -> dict[str, dict[str, Any]]:
    """The library songs *files* as their tags say (the metadata cache),
    by path; a song whose file is gone has none."""

    runner = state.upgrade_runner
    ctx = runner.deps.context() if runner is not None else None
    if ctx is None or ctx.metadata_cache is None:
        return {}
    items = []
    for file in files:
        full = locate_library_file(
            file, ctx.download_dir, ctx.slskd_dir, ctx.extra_dirs
        )
        if full is not None:
            items.append((file, full))
    return {
        str(entry.get('file') or ''): entry
        for entry in ctx.metadata_cache.get_entries_batch(items)
    }


@router.get('/api/library/upgrade/music-videos')
def library_upgrade_music_videos() -> dict[str, Any]:
    """The music videos a lookup found for songs that have none, waiting
    to be picked: ``{total, shared, found: [{file, song_title,
    song_artist, album, video_id, video_title, video_artist, seconds,
    official, kind, found_at, beside}]}``, by song path. ``beside`` is
    the kind of the video the song has (``live``: this one is its official
    video, saved next to it), ``''`` when it has none. ``album`` is the song's,
    by its tags: what tells apart the songs one video was found for.
    ``kind`` is ``video``, ``live`` or ``lyric``. Only the songs of the
    artists videos are limited to (``music_video_artists``), by their
    tags: the rest wait for the list to name them again. ``shared`` is
    ``music_video_shared``: with ``link`` a video found for several
    songs is downloaded once. Nothing in it has been downloaded."""

    store = _require_music_videos()
    finds = store.finds()
    entries = _entries_of([row['file'] for row in finds])
    only = music_video.clean_artists(state.settings.get('music_video_artists'))
    # What the song has already: its official video is saved next to a
    # live one (music_video_add_official).
    had = {row['file']: row['kind'] for row in store.all()}
    found = []
    for row in finds:
        entry = entries.get(row['file']) or {}
        if only and not music_video.artist_wanted(only, entry):
            continue
        row['album'] = str(entry.get('album') or '')
        row['beside'] = had.get(row['file'], '')
        found.append(row)
    return {
        'total': len(found),
        'shared': music_video.clean_shared(
            state.settings.get('music_video_shared')
        ),
        'found': found,
    }


@router.post('/api/library/upgrade/music-videos/discard')
def library_upgrade_discard_music_videos(
    payload: dict[str, Any] = Body(default={}),
) -> dict[str, int]:
    """Take found videos off the list without saving them: the songs in
    ``files``, or every one with ``all: true``. Their songs count as
    looked at, so the next lookup doesn't bring the same videos back
    before "Don't check a track again for" has passed."""

    store = _require_music_videos()
    runner = _require_upgrade_runner()
    body = payload or {}
    if body.get('all') is True:
        files = [row['file'] for row in store.finds()]
    else:
        raw = body.get('files')
        if not isinstance(raw, list) or not raw:
            raise HTTPException(
                status_code=400,
                detail='Name the songs in "files", or send "all": true',
            )
        files = [str(item) for item in raw]
    listed = {row['file'] for row in store.finds()}
    dropped = [file for file in files if file in listed]
    removed = store.forget_finds(dropped)
    # A song with a video was looked up for its official one.
    had = {row['file'] for row in store.all()}
    runner.db.record_checks(
        [
            (
                file,
                [
                    library_upgrade.CHECK_VIDEO_OFFICIAL
                    if file in had
                    else library_upgrade.CHECK_VIDEO
                ],
            )
            for file in dropped
        ],
        app_version=runner.deps.version,
    )
    return {'removed': removed, 'total': store.count_finds()}


@router.get('/api/library/upgrade/music-videos/flagged')
def library_upgrade_flagged_music_videos() -> dict[str, Any]:
    """The saved music videos a check (``music_video_check``) found are
    not their song's and nobody kept: ``{total, flagged: [{file, video,
    video_id, video_title, kind, song_title, song_artist, album}]}``, by
    song path. ``kind`` is ``other`` (about the song: a playthrough, a
    making-of) or ``audio`` (its audio with a picture); ``video_title``
    is the video's YouTube title; the song's fields are its tags."""

    flagged = _require_music_videos().flagged()
    entries = _entries_of([row['file'] for row in flagged])
    for row in flagged:
        entry = entries.get(row['file']) or {}
        row['song_title'] = str(entry.get('title') or '')
        row['song_artist'] = str(entry.get('artist') or '')
        row['album'] = str(entry.get('album') or '')
    return {'total': len(flagged), 'flagged': flagged}


def _flagged_files(payload: Any, store: Any) -> list[str]:
    """The songs ``files`` of *payload* names that are on the flagged
    list; ``400`` when it names none at all."""

    raw = (payload or {}).get('files')
    if not isinstance(raw, list) or not raw:
        raise HTTPException(
            status_code=400, detail='Name the songs in "files"'
        )
    listed = {row['file'] for row in store.flagged()}
    return list(dict.fromkeys(str(item) for item in raw if item in listed))


@router.post('/api/library/upgrade/music-videos/remove')
def library_upgrade_remove_music_videos(
    payload: dict[str, Any] = Body(default={}),
) -> dict[str, int]:
    """Remove the flagged videos of the songs in ``files``: their files
    and rows. Those songs have no video then (or the live one their
    official video was saved next to, which takes its place), the next
    lookup asks for theirs again (to replace one, start a lookup for
    them), and the next check reads the title of the video they get. A
    song not on the flagged list keeps its video. ``{removed, flagged}``."""

    store = _require_music_videos()
    runner = _require_upgrade_runner()
    files = _flagged_files(payload, store)
    ctx = runner.deps.context()
    removed = sum(1 for file in files if remove_music_video(store, file, ctx))
    # Looked up again, and whatever video it gets next checked again.
    runner.db.forget_checks(
        files,
        [library_upgrade.CHECK_VIDEO, library_upgrade.CHECK_VIDEO_TITLE],
    )
    return {'removed': removed, 'flagged': store.count_flagged()}


@router.post('/api/library/upgrade/music-videos/keep')
def library_upgrade_keep_music_videos(
    payload: dict[str, Any] = Body(default={}),
) -> dict[str, int]:
    """Keep the flagged videos of the songs in ``files`` as they are:
    off the list until another video takes their place. ``{kept,
    flagged}``."""

    store = _require_music_videos()
    kept = store.keep(_flagged_files(payload, store))
    return {'kept': kept, 'flagged': store.count_flagged()}


@router.get('/api/library/loudness')
async def track_loudness(
    request: Request, file: str = Query(..., min_length=1)
) -> dict[str, Any]:
    if not deps.request_user_id(request) and not deps.request_is_admin(
        request
    ):
        raise HTTPException(status_code=401, detail='Sign in required')
    if not access.filter_paths_for_request([file], request):
        raise HTTPException(status_code=404, detail='Track not found')
    full = resolve_library_file(file, app_state.library_context())
    if full is None:
        raise HTTPException(status_code=404, detail='Track not found')
    runner = state.loudness_analyzer
    if runner is None:
        return {'state': 'unavailable', 'gain_db': 0.0}
    profile = await asyncio.to_thread(runner.info, file, full)
    return profile or {'state': 'unanalysed', 'gain_db': 0.0}


@router.get('/api/library/loudness/status')
async def loudness_status(request: Request) -> dict[str, Any]:
    if not deps.request_is_admin(request):
        raise HTTPException(status_code=403, detail='This needs an admin')
    if state.loudness_analyzer is None:
        raise HTTPException(status_code=503, detail='Starting up')
    return await asyncio.to_thread(state.loudness_analyzer.status)


def _loudness_start() -> dict[str, Any]:
    """Measure the whole library (an admin's start: the routes that start
    it are admin-only); returns the status. Refuses while a scan runs, so
    a run that waited never measures the library twice at once."""

    runner = state.loudness_analyzer
    if runner is None:
        raise HTTPException(status_code=503, detail='Starting up')
    if runner.status().get('active'):
        raise HTTPException(
            status_code=409, detail='An analysis is already running'
        )
    try:
        entries = access.listing_for_request(app_state.library_context())
        runner.start([entry['file'] for entry in entries])
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return runner.status()


async def refuse_if_loudness_active() -> None:
    """A second Loudness start while one runs is refused at once, not
    queued to measure the whole library again."""

    runner = state.loudness_analyzer
    if runner is None:
        return
    if (await asyncio.to_thread(runner.status)).get('active'):
        raise HTTPException(
            status_code=409, detail='An analysis is already running'
        )


@router.post('/api/library/loudness/{action}')
async def control_loudness(request: Request, action: str) -> Any:
    if not deps.request_is_admin(request):
        raise HTTPException(status_code=403, detail='This needs an admin')
    runner = state.loudness_analyzer
    if runner is None:
        raise HTTPException(status_code=503, detail='Starting up')
    if action == 'start':
        await refuse_if_loudness_active()
        return await maintenance_gate.run('loudness', options={})
    if action == 'resume':
        # Pausing ended the scan's turn: carrying on takes a new one.
        await refuse_if_loudness_active()
        return await maintenance_gate.run('loudness', options={'resume': True})
    try:
        if action == 'pause':
            runner.pause()
        else:
            raise HTTPException(status_code=404, detail='Unknown action')
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return await asyncio.to_thread(runner.status)


# ── The library jobs on the maintenance line ───────────────────────────


def _build_upgrade_scan(options: dict[str, Any]) -> Callable[[], Any]:
    runner = _require_upgrade_runner()
    _refuse_if_upgrade_busy(runner)
    saved = options.get('options')
    if isinstance(saved, dict):
        chosen = library_upgrade.options_from(saved)
    else:
        # Saved before the whole choice was: its categories over the
        # saved defaults.
        categories = options.get('categories')
        chosen = _upgrade_options(
            {'categories': categories} if categories else {}
        )

    def start() -> dict[str, Any]:
        try:
            return runner.start_scan(chosen)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    return start


def _build_upgrade_run(options: dict[str, Any]) -> Callable[[], Any]:
    runner = _require_upgrade_runner()
    _refuse_if_upgrade_busy(runner)
    categories = library_upgrade.normalize_categories(
        options.get('categories')
    )
    resume = bool(options.get('resume'))

    def start() -> dict[str, Any]:
        try:
            if resume:
                # The paused run carries on with its own categories.
                return runner.resume()
            return runner.start(categories)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    return start


def _loudness_resume() -> dict[str, Any]:
    """Carry on a paused scan where it stopped; returns the status.
    Refuses while a scan runs, like :func:`_loudness_start`."""

    runner = state.loudness_analyzer
    if runner is None:
        raise HTTPException(status_code=503, detail='Starting up')
    if runner.status().get('active'):
        raise HTTPException(
            status_code=409, detail='An analysis is already running'
        )
    try:
        runner.resume()
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return runner.status()


def _build_loudness(options: dict[str, Any]) -> Callable[[], Any]:
    return _loudness_resume if options.get('resume') else _loudness_start


def _newest(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """A request that joins a waiting run: its choice wins (a start over
    a resume, or the other way round)."""

    return dict(new)


def _build_replace_audio(options: dict[str, Any]) -> Callable[[], Any]:
    file = str(options.get('file') or '')
    if not file:
        raise jobs.CannotRebuild('The saved replacement names no file')
    staged = options.get('staged')
    if staged:
        path = Path(str(staged))
        if not path.is_file():
            raise jobs.CannotRebuild(
                'The uploaded file is gone: upload it again'
            )
        return lambda: _start_upload_replacement(file, path)
    video_id = str(options.get('video_id') or '')
    if not video_id:
        raise jobs.CannotRebuild('The saved replacement names no video')
    return lambda: _start_video_replacement(file, video_id)


def _drop_replace_audio(options: dict[str, Any]) -> None:
    """An upload replacement that never began: its upload goes. Only a
    file this route kept (beside the track, under the staging marker)
    is removed."""

    staged = options.get('staged')
    if not staged:
        return
    path = Path(str(staged))
    if audio_replace.UPGRADE_STAGING_MARKER not in path.name:
        return
    path.unlink(missing_ok=True)


def _register_kinds() -> None:
    for kind, build, extra in (
        ('upgrade_scan', _build_upgrade_scan, {}),
        ('upgrade_run', _build_upgrade_run, {'after': ('upgrade_scan',)}),
        # Listing the library can take a while: a worker thread.
        ('loudness', _build_loudness, {'on_loop': False, 'merge': _newest}),
    ):
        spec = jobs.get(kind)
        if spec is None:  # pragma: no cover - jobs.py registers them
            continue
        jobs.register(replace_spec(spec, build=build, **extra))
    # A short fix to one song: before the other jobs, one at a time.
    jobs.register(
        jobs.JobSpec(
            'replace_audio',
            'Replace audio',
            'Library',
            'replace_audio',
            'Replace audio',
            build=_build_replace_audio,
            on_drop=_drop_replace_audio,
            # Each song keeps its own "stopped by a restart" row.
            slot=lambda options: str(options.get('file') or ''),
            hand_fix=True,
            unique=False,
        )
    )


_register_kinds()


# ── Song details (#394, item 3) ─────────────────────────────────────────


def _song_details(file: str) -> dict[str, Any]:
    stores = song_details_lib.SongDetailsStores(
        track_index=state.track_index,
        file_providers=state.file_providers,
        monitor_db=state.monitor_db,
        navidrome_index=state.navidrome_index,
        navidrome_enabled=bool(
            state.settings.get('sync_navidrome', True)
            and _effective_navidrome_settings(state.settings).get('enabled')
        ),
    )
    found = song_details_lib.song_details(
        file, app_state.library_context(), stores
    )
    if found is None:
        raise HTTPException(status_code=404, detail='Not a library file')
    return found


@router.get('/api/library/song-details')
async def library_song_details(file: str = '') -> dict[str, Any]:
    """Everything Downtify saved about one library file (admins: it
    shows where files are on the server). Reads only; see
    :mod:`downtify.library.song_details`."""

    return await asyncio.to_thread(_song_details, file)


@router.get('/api/library/song-details/navidrome')
async def library_song_details_navidrome(file: str = '') -> dict[str, Any]:
    """Ask Navidrome now how this file matches: the saved id, and every
    search playlist sync would make with the songs it offered (``409
    navidrome_off`` when Navidrome isn't set up)."""

    details = await asyncio.to_thread(_song_details, file)
    if not details['navidrome'].get('enabled'):
        raise HTTPException(status_code=409, detail='navidrome_off')
    client = NavidromeClient(_effective_navidrome_settings(state.settings))
    if not client.configured():
        raise HTTPException(status_code=409, detail='navidrome_off')
    try:
        return await asyncio.to_thread(
            song_details_lib.navidrome_check, client, details
        )
    except Exception as exc:
        logger.info(
            'Song details: Navidrome check failed: {}', type(exc).__name__
        )
        raise HTTPException(
            status_code=502, detail='navidrome_unreachable'
        ) from exc
