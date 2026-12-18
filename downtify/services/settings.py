"""The settings Downtify keeps in ``settings.json``: their defaults, how each value is clamped or cleaned, and the effective provider settings derived from them."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import (
    Any,
)

from fastapi import (
    HTTPException,
)
from loguru import logger

from downtify.downloads import music_video
from downtify.downloads.downloader import (
    AUDIO_PROVIDERS,
    MAX_PARALLEL_DOWNLOADS,
    MAX_TRACK_DURATION_SECONDS,
)
from downtify.integrations import (
    navidrome_ratings,
)
from downtify.library.external import (
    effective_external_library,
)
from downtify.maintenance import slots as maintenance_slots
from downtify.sources import providers, slskd_outage
from downtify.sources.deemix import DEFAULT_SETTINGS as DEEMIX_DEFAULTS
from downtify.sources.deemix import (
    normalize_settings as normalize_deemix_settings,
)
from downtify.sources.quality_ladder import (
    DEFAULT_LADDER,
    effective_ladder,
)
from downtify.sources.slskd import (
    normalize_slskd_quality,
)
from downtify.tagging import cover_sources, lyrics
from downtify.upgrade import runner as library_upgrade
from downtify.upgrade.audio_formats import normalize_formats

MIN_PARALLEL_DOWNLOADS = 1


MIN_DOWNLOAD_DELAY_SECONDS = 0


MAX_DOWNLOAD_DELAY_SECONDS = 300


#: Longest track taken (seconds); ``0`` takes everything. The default
#: is :data:`downtify.downloads.downloader.MAX_TRACK_DURATION_SECONDS`.
MIN_TRACK_DURATION_SETTING_SECONDS = 0


MAX_TRACK_DURATION_SETTING_SECONDS = 6 * 3600


MIN_COVER_RESOLUTION = 300


MAX_COVER_RESOLUTION = 3000


#: iTunes serves up to 3000px; nothing larger is ever offered.
MAX_COVER_MIN_RESOLUTION = 3000


def clamp_retry_budget(value: Any) -> int:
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
    # source (see downtify/upgrade/audio_formats.py).
    'avoid_formats': [],
    # Decode each new YouTube/SoundCloud download once, before it is
    # converted; a damaged one (too short, decoding errors) is replaced by
    # the next best format (downloader._damaged_source).
    'verify_downloaded_audio': True,
    # Keep YouTube's own audio (Opus, else AAC in .m4a) as a stream copy
    # instead of converting it to ``format``; formats to avoid still
    # apply (downloader.youtube_original_spec).
    'keep_youtube_original': False,
    'output': '{artists} - {title}.{output-ext}',
    'generate_m3u': True,
    # Save each downloaded song's music video next to it (issue #680,
    # downtify/downloads/music_video.py), named by ``music_video_name``.
    'download_music_videos': False,
    'music_video_name': music_video.DEFAULT_NAME,
    'music_video_format': music_video.DEFAULT_FORMAT,
    # How tall a video is saved: 720, 1080, 1440, 2160 or 'best'.
    'music_video_quality': music_video.DEFAULT_QUALITY,
    # A lyric video may stand in for a song that has no music video.
    'music_video_lyric_videos': False,
    # Artists music videos are limited to, for new downloads and for the
    # library upgrade's lookup; empty = every artist.
    'music_video_artists': [],
    # A video another song has saved: 'link' gives the next song the same
    # file (a hard link, one download), 'download' a download of its own.
    'music_video_shared': music_video.DEFAULT_SHARED,
    # Files for media servers next to each video: a Kodi/Jellyfin .nfo, a
    # poster and the song's tags in the MP4, plus Plex's -live/-lyrics
    # names (downtify/downloads/music_video_files.py).
    'music_video_media_files': False,
    # A song whose only video is a live one (a check said so) and that
    # isn't a live recording itself: a lookup also looks for its official
    # video, which is then saved next to the live one (music_video_extras).
    'music_video_add_official': False,
    # More live videos for the songs of the artists in music_video_artists
    # that have their video: looked for every night and saved beside it,
    # a few per song (downtify/upgrade/live_videos.py).
    'music_video_more_live': False,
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
    # Download slots kept for maintenance downloads (Low-bitrate Replace,
    # Upgrade YouTube downloads); 0 = they share the
    # "Parallel downloads" slots (downtify/maintenance/slots.py).
    'maintenance_download_slots': 0,
    # Pause downloads while a folder Downtify writes to has less free
    # space than this, in GB (downtify/downloads/disk_guard.py); 0 = never.
    'min_free_space_gb': 5,
    # Memory the heavy library jobs (Doctor, Library upgrade, loudness...)
    # share, in GB; 0 = work it out from the container's own limit.
    'memory_budget_gb': 0,
    'download_delay_seconds': 0,
    'download_retry_budget_minutes': 0,
    'max_track_duration_seconds': MAX_TRACK_DURATION_SECONDS,
    'external_sync_delay_seconds': 0,
    'cover_resolution': providers.DEFAULT_COVER_RESOLUTION,
    # Smallest acceptable cover (px, short side); 0 = off. Below it a
    # larger one is looked for (downloader._download_cover_meeting).
    'cover_min_resolution': 0,
    # Hours between automatic backups (0: off; downtify/core/backup.py).
    'backup_interval_hours': 0,
    # Ask Spotify, iTunes and YouTube Music for every download's cover and
    # embed the largest (downloader._download_cover_meeting).
    'cover_largest': False,
    # Write each download's ISRC, the recording's own code (downtify.metadata.isrc).
    'write_isrc': True,
    # Measure each download and write its ReplayGain track gain, for
    # players that level songs from tags (downtify/tagging/replaygain.py).
    'write_replaygain': False,
    # Identify songs by their sound with AcoustID (downtify/metadata/acoustid.py).
    # Off until an admin turns it on and saves their own API key, which
    # is kept apart from these settings.
    'acoustid_enabled': False,
    # Let Aurral use Downtify as a download source (downtify/integrations/aurral.py,
    # Settings > Apps > Aurral). Off: nothing changes.
    'aurral_enabled': False,
    # The Subsonic API for Subsonic apps (downtify/web/routes/subsonic.py,
    # Settings > Apps > Subsonic apps). Apps still need an app password.
    'subsonic_enabled': True,
    # Subsonic searches also list YouTube Music songs not downloaded yet.
    'subsonic_online_search': True,
    'download_cover_art': True,
    'overwrite_existing_files': True,
    # With overwrite_existing_files on, a song downloaded again only
    # replaces the file of the same name with audio at least as good
    # (downtify/upgrade/audio_quality.py, Downloader._keep_if_worse).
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
        # search for (downtify/sources/slskd_outage.py); 0 = never.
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
        # The quality ladder (downtify/sources/quality_ladder.py). A
        # settings file saved by an older version is migrated on load.
        'ladder': copy.deepcopy(DEFAULT_LADDER),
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
    # Each account downloads into a folder of its own inside the music
    # folder (issue #695, ``downtify/library/user_folders.py``). Off:
    # everything goes straight into the music folder, as before.
    'user_folders': False,
    # The Navidrome account's plays and stars count in admins' Discover
    # (issue #423, ``downtify/integrations/navidrome_listens.py``).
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
    # downtify.integrations.navidrome_ratings).
    'navidrome_ratings': dict(navidrome_ratings.DEFAULTS),
    # Folders of already-tagged audio to include in the library (in
    # place). Synced from Settings → Library; see
    # ``downtify.library.external``.
    'external_library': {
        'folders': [],
    },
    # Keep extracted cover art under /data/cover_cache for faster Library
    # and Player loads.
    'cache_cover_art': False,
    # Defaults the Library upgrade scan starts from (see
    # downtify.upgrade.runner); a scan request may override them.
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


def clamp_parallel_downloads(value: Any) -> int:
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


def clamp_download_delay(value: Any) -> float:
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


def clamp_track_duration(value: Any) -> int:
    """Coerce and clamp the longest track taken, in seconds.

    ``0`` takes everything (mixes included); anything else lands inside
    ``[60, MAX_TRACK_DURATION_SETTING_SECONDS]``. Applies to downloads
    and streams alike (see :mod:`downtify.player.stream`).
    """

    try:
        seconds = int(value)
    except (TypeError, ValueError):
        return int(DEFAULT_SETTINGS['max_track_duration_seconds'])
    if seconds <= 0:
        return MIN_TRACK_DURATION_SETTING_SECONDS
    return min(MAX_TRACK_DURATION_SETTING_SECONDS, max(60, seconds))


_UI_LANGUAGE_RE = re.compile(r'[a-z]{2}(-[A-Z]{2})?')


def clean_ui_language(value: Any) -> str:
    """*value* when it is a language code of the shape the web UI uses
    (``en``, ``pt-BR``), else ``''``. It ends up in ``settings.json`` and in
    other services' requests, so nothing else is kept."""

    code = value.strip() if isinstance(value, str) else ''
    return code if _UI_LANGUAGE_RE.fullmatch(code) else ''


def clamp_cover_resolution(value: Any) -> int:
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


def clamp_cover_min_resolution(value: Any) -> int:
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


def effective_slskd_settings(settings: dict[str, Any]) -> dict[str, Any]:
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
        'ladder': effective_ladder(raw),
        'max_parallel_downloads': _setting_int(
            settings, 'max_parallel_downloads', 3, minimum=1, maximum=8
        ),
        'maintenance_download_slots': _setting_int(
            settings, 'maintenance_download_slots', 0, minimum=0, maximum=8
        ),
        'avoid_formats': normalize_formats(
            settings.get('avoid_formats'),
            exclude=[settings.get('format') or 'mp3'],
        ),
    }


def effective_deemix_settings(settings: dict[str, Any]) -> dict[str, Any]:
    return normalize_deemix_settings(settings.get('deemix'))


def effective_audio_providers(settings: dict[str, Any]) -> list[str]:
    """Enabled audio providers in the configured order.

    slskd (and Deemix) is dropped while it's disabled; with nothing left,
    YouTube Music is used. Otherwise the list is exactly what was chosen:
    slskd on its own stays on its own (issue #471), so a track slskd
    can't find fails rather than coming from YouTube behind the user's
    back.
    """

    slskd_enabled = bool(effective_slskd_settings(settings).get('enabled'))
    out: list[str] = []
    for raw in settings.get('audio_providers') or []:
        name = str(raw or '').strip()
        if name == 'slskd' and not slskd_enabled:
            continue
        if (
            name == 'deemix'
            and not effective_deemix_settings(settings)['enabled']
        ):
            continue
        if name in AUDIO_PROVIDERS and name not in out:
            out.append(name)
    return out or ['youtube-music']


def validate_integration_settings(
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


def effective_lyrics_providers(settings: dict[str, Any]) -> list[str]:
    """The lyrics providers to try, in order."""

    return lyrics.providers_from_settings(settings)


# Defaults that changed for new installs. A settings file saved before,
# without the key, keeps the old default: turning organizing on by itself
# would scatter an existing library's new downloads into other folders.
_PREVIOUS_DEFAULTS: dict[str, Any] = {
    'organize_by_artist': False,
    'organize_by_album': False,
    'download_cover_art_playlists': False,
    'download_cover_art_artist': False,
}


def load_settings(path: Path) -> dict[str, Any]:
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
            merged['max_parallel_downloads'] = clamp_parallel_downloads(
                merged['max_parallel_downloads']
            )
            merged['maintenance_download_slots'] = maintenance_slots.clamp(
                merged['maintenance_download_slots']
            )
            merged['download_delay_seconds'] = clamp_download_delay(
                merged['download_delay_seconds']
            )
            merged['max_track_duration_seconds'] = clamp_track_duration(
                merged.get(
                    'max_track_duration_seconds',
                    DEFAULT_SETTINGS['max_track_duration_seconds'],
                )
            )
            merged['external_sync_delay_seconds'] = clamp_download_delay(
                merged.get(
                    'external_sync_delay_seconds',
                    DEFAULT_SETTINGS['external_sync_delay_seconds'],
                )
            )
            merged['cover_resolution'] = clamp_cover_resolution(
                merged['cover_resolution']
            )
            # From the saved block alone: the defaults merged in above
            # carry the old quality keys and would look like settings
            # to migrate.
            saved_slskd = saved.get('slskd')
            merged['slskd'] = {
                **merged['slskd'],
                'ladder': effective_ladder(
                    saved_slskd if isinstance(saved_slskd, dict) else {}
                ),
            }
            merged['library_only'] = merged.get('library_only') is True
            merged['ui_language'] = clean_ui_language(merged['ui_language'])
            merged['external_library'] = effective_external_library(merged)
            # The music folders come from the running state.
            from downtify.services import state as app_state  # noqa: PLC0415

            app_state.normalize_lyrics_location(merged)
            return merged
    except Exception:
        pass
    return dict(DEFAULT_SETTINGS)


def save_settings(path: Path, settings: dict[str, Any]) -> None:
    try:
        path.write_text(json.dumps(settings, indent=2), encoding='utf-8')
    except Exception as exc:
        logger.warning('Could not persist settings: {}', exc)
