"""Tests for library path reconciliation."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from downtify.integrations import navidrome
from downtify.library import reconcile
from downtify.library.catalog import LibraryContext
from downtify.library.reconcile import (
    build_disk_content_index,
    reconcile_library_paths,
)
from downtify.library.track_index import TrackIndex
from downtify.playlists.catalog import PlaylistCatalog


def test_reconcile_updates_stale_path(tmp_path: Path) -> None:
    download_dir = tmp_path / 'downloads'
    download_dir.mkdir()
    data = b'x' * 100
    old = download_dir / 'Playlist' / 'Artist - Song.mp3'
    new = download_dir / 'Artist' / 'Artist - Song.mp3'
    old.parent.mkdir(parents=True)
    new.parent.mkdir(parents=True)
    old.write_bytes(data)
    new.write_bytes(data)

    library_db = tmp_path / 'library.db'
    index = TrackIndex(library_db)
    index.register(
        '4uLU6hMCjMI75M1A2tKUQC', 'Playlist/Artist - Song.mp3', full_path=old
    )

    catalog = PlaylistCatalog(library_db)
    catalog.replace_playlist_tracks(
        'My List',
        [
            (
                {'song_id': '4uLU6hMCjMI75M1A2tKUQC'},
                'Playlist/Artist - Song.mp3',
                old,
            )
        ],
    )

    ctx = LibraryContext(download_dir=download_dir)
    old.unlink()
    count, affected = reconcile_library_paths(
        ctx, track_index=index, playlist_catalog=catalog
    )
    assert count >= 1
    assert 'My List' in affected
    assert index.lookup('4uLU6hMCjMI75M1A2tKUQC') == 'Artist/Artist - Song.mp3'
    assert (
        catalog.list_tracks('My List')[0]['filename']
        == 'Artist/Artist - Song.mp3'
    )


def test_build_disk_content_index(tmp_path: Path) -> None:
    download_dir = tmp_path / 'downloads'
    track = download_dir / 'a.mp3'
    track.parent.mkdir(parents=True)
    track.write_bytes(b'xyz')
    ctx = LibraryContext(download_dir=download_dir)
    index = build_disk_content_index(ctx)
    assert len(index) == 1
    assert list(index.values())[0] == 'a.mp3'


def test_a_playlist_refresh_keeps_songs_whose_tags_differ(
    tmp_path: Path, monkeypatch
) -> None:
    """The artist renamed themselves on Spotify: the file is still the
    right song. Converting another song of the playlist refreshes it,
    which must never delete this one."""

    download_dir = tmp_path / 'downloads'
    song = download_dir / 'dennis marcus' / 'dennis marcus - ALL OUT.mp3'
    song.parent.mkdir(parents=True)
    song.write_bytes(b'audio')
    stored = 'dennis marcus/dennis marcus - ALL OUT.mp3'
    track_id = '2kghi7uOz9QrD26aCNZsmF'
    catalog = PlaylistCatalog(tmp_path / 'library.db')
    row = {
        'song_id': track_id,
        'name': 'ALL OUT',
        'artists': ['dennsgh'],
    }
    catalog.replace_playlist_tracks('Liked', [(row, stored, song)])
    monkeypatch.setattr(
        catalog, 'spotify_id_for_playlist', lambda _name: 'playlist'
    )
    monkeypatch.setattr(
        reconcile, 'fetch_playlist_tracks', lambda *_a, **_k: ('Liked', [row])
    )
    monkeypatch.setattr(
        navidrome,
        'read_audio_metadata',
        lambda _path: {'title': 'ALL OUT', 'artists': ['dennis marcus']},
    )

    reconcile.refresh_playlists_after_moves(
        {'Liked'},
        settings={'generate_m3u': True, 'sync_navidrome': False},
        downloader=SimpleNamespace(download_dir=download_dir),
        playlist_catalog=catalog,
    )

    assert song.is_file()
    assert catalog.list_tracks('Liked')[0]['filename'] == stored
    playlist = next(download_dir.rglob('*.m3u*'))
    assert 'dennis marcus - ALL OUT.mp3' in playlist.read_text('utf-8')
