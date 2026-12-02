"""User-created playlists in the Library, stored as marked M3U files."""

from __future__ import annotations

import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from mutagen.id3 import APIC, ID3, TIT2, TPE1

from downtify.library.catalog import LibraryContext
from downtify.library.paths import library_stored_path
from downtify.playlists import manual as manual_playlists
from downtify.playlists.likes import LIKED_PLAYLIST_NAME
from downtify.playlists.listing import list_library_playlists
from downtify.playlists.m3u import MANUAL_M3U_MARKER, is_manual_m3u, write_m3u
from downtify.playlists.manual import (
    ManualPlaylistError,
    copy_playlist,
    create_manual_playlist,
    detach_imported_playlist,
    drop_manual_playlist,
    edit_manual_playlist,
    prune_files_from_manual_playlists,
    rename_manual_playlist,
    reorder_manual_playlist,
)
from downtify.playlists.mosaic import (
    _filter_complex,
    has_explicit_cover,
    keep_explicit_cover,
    normalize_uploaded_cover,
    unique_cover_images,
)

_JPEG = bytes.fromhex(
    'ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707'
    '070909080a0c140d0c0b0b0c1912130f141d1a1f1e1d1a1c1c20242e2720222c231c'
    '1c2837292c30313434341f27393d38323c2e333432ffc0000b080001000101011100'
    'ffc4001f0000010501010101010100000000000000000102030405060708090a0bff'
    'c400b5100002010303020403050504040000017d01020300041105122131410613'
    '516107227114328191a1082342b1c11552d1f02433627282090a161718191a2526'
    '2728292a3435363738393a434445464748494a535455565758595a636465666768'
    '696a737475767778797a838485868788898a92939495969798999aa2a3a4a5a6a7'
    'a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3'
    'e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffda0008010100003f00fbd3ffd9'
)


def _jpeg(tag: bytes) -> bytes:
    comment = b'\xff\xfe' + (len(tag) + 2).to_bytes(2, 'big') + tag
    return b'\xff\xd8' + comment + _JPEG[2:]


def _mp3(
    path: Path, *, title: str, artist: str, cover: bytes | None = None
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tags = ID3()
    tags.add(TIT2(encoding=3, text=title))
    tags.add(TPE1(encoding=3, text=artist))
    if cover:
        tags.add(
            APIC(encoding=3, mime='image/jpeg', type=3, desc='', data=cover)
        )
    tags.save(str(path), v2_version=3)


def test_create_empty_manual_playlist(tmp_path):
    download = tmp_path / 'downloads'
    download.mkdir()
    ctx = LibraryContext(download_dir=download)
    result = create_manual_playlist(ctx, 'Late night')
    path = download / 'Playlists' / 'Late night.m3u'
    assert result['manual'] is True
    assert result['count'] == 0
    assert path.is_file()
    assert is_manual_m3u(path)
    assert MANUAL_M3U_MARKER in path.read_text(encoding='utf-8')
    listed = list_library_playlists(download)
    assert listed[0]['name'] == 'Late night'
    assert listed[0]['manual'] is True
    assert listed[0]['files'] == []
    assert listed[0]['added'] > 0


def test_add_downloaded_and_extra_tracks(tmp_path):
    download = tmp_path / 'downloads'
    extra = tmp_path / 'ripped'
    download.mkdir()
    native = download / 'Song.mp3'
    imported = extra / 'Other.mp3'
    _mp3(native, title='Harbor Lights', artist='Kenji Aoki')
    _mp3(imported, title='Undertow', artist='Kenji Aoki')
    ctx = LibraryContext(download_dir=download, extra_dirs=(extra,))
    create_manual_playlist(ctx, 'Mix')
    stored_extra = library_stored_path(imported, download, extra_dirs=(extra,))
    edited = edit_manual_playlist(ctx, 'Mix', add=['Song.mp3', stored_extra])
    assert edited['count'] == 2
    assert 'Song.mp3' in edited['files']
    assert stored_extra in edited['files']
    listed = list_library_playlists(download, extra_dirs=(extra,))
    mix = next(item for item in listed if item['name'] == 'Mix')
    assert mix['files'] == edited['files']


def test_edit_manual_playlist_accepts_747_tracks(tmp_path, monkeypatch):
    tracks = [f'Track {index:04}.mp3' for index in range(747)]
    ctx = _plain_library(tmp_path, monkeypatch, *tracks)
    create_manual_playlist(ctx, 'Large mix')

    edited = edit_manual_playlist(ctx, 'Large mix', add=tracks)

    assert edited['count'] == 747
    assert edited['added'] == 747
    assert edited['files'] == tracks


def test_cannot_edit_imported_playlist(tmp_path):
    download = tmp_path / 'downloads'
    track = download / 'Song.mp3'
    _mp3(track, title='Harbor Lights', artist='Kenji Aoki')
    write_m3u(download, 'Spotify Hits', [{'filename': 'Song.mp3'}])
    ctx = LibraryContext(download_dir=download)
    with pytest.raises(ManualPlaylistError) as caught:
        edit_manual_playlist(ctx, 'Spotify Hits', add=['Song.mp3'])
    assert caught.value.status_code == 403


def test_detach_preserves_legacy_paths_and_metadata(tmp_path: Path) -> None:
    path = tmp_path / 'Mix.m3u'
    path.write_bytes(
        b'#EXTM3U\r\n#EXTINF:196,Beyonc\xe9\r\nBeyonc\xe9.mp3\r\n'
    )
    audio = tmp_path / 'Beyoncé.mp3'
    audio.write_bytes(b'audio')

    result = detach_imported_playlist(
        LibraryContext(download_dir=tmp_path), 'Mix'
    )

    assert result['files'] == ['Beyoncé.mp3']
    assert '#EXTINF:196,Beyoncé' in path.read_text(encoding='utf-8')
    assert is_manual_m3u(path)
    assert audio.read_bytes() == b'audio'


def test_drop_manual_keeps_audio(tmp_path):
    download = tmp_path / 'downloads'
    track = download / 'Song.mp3'
    _mp3(track, title='Harbor Lights', artist='Kenji Aoki')
    ctx = LibraryContext(download_dir=download)
    create_manual_playlist(ctx, 'Mix')
    edit_manual_playlist(ctx, 'Mix', add=['Song.mp3'])
    result = drop_manual_playlist(ctx, 'Mix')
    assert result['deleted_count'] == 0
    assert track.is_file()
    assert not (download / 'Playlists' / 'Mix.m3u').exists()
    assert not (download / 'Playlists' / 'Mix.jpg').exists()


def test_prune_missing_file_from_manual_playlist(tmp_path):
    download = tmp_path / 'downloads'
    keep = download / 'Keep.mp3'
    gone = download / 'Gone.mp3'
    _mp3(keep, title='Keep', artist='A')
    _mp3(gone, title='Gone', artist='A')
    ctx = LibraryContext(download_dir=download)
    create_manual_playlist(ctx, 'Mix')
    edit_manual_playlist(ctx, 'Mix', add=['Keep.mp3', 'Gone.mp3'])
    gone.unlink()
    affected = prune_files_from_manual_playlists(ctx, ['Gone.mp3'])
    assert affected == ['Mix']
    listed = list_library_playlists(download)
    mix = next(item for item in listed if item['name'] == 'Mix')
    assert mix['files'] == ['Keep.mp3']


def test_reserved_liked_name_rejected(tmp_path):
    download = tmp_path / 'downloads'
    download.mkdir()
    ctx = LibraryContext(download_dir=download)
    assert LIKED_PLAYLIST_NAME.casefold() == 'downtify liked songs'
    with pytest.raises(ManualPlaylistError) as caught:
        create_manual_playlist(ctx, LIKED_PLAYLIST_NAME)
    assert caught.value.status_code == 409


def test_mosaic_filter_matches_spotify_layouts():
    two = _filter_complex(2)
    three = _filter_complex(3)
    four = _filter_complex(4)
    assert 'hstack' in two
    assert 'vstack' in three
    assert 'hstack' in three
    assert four.count('hstack') == 2
    assert 'vstack' in four


def test_uploaded_jpeg_is_normalized_and_invalid_images_are_rejected():
    if not shutil.which('ffmpeg'):
        pytest.skip('ffmpeg is not installed')
    normalized = normalize_uploaded_cover(_JPEG, 'image/jpeg')
    assert normalized.startswith(b'\xff\xd8')
    with pytest.raises(ValueError, match='JPEG, PNG or WebP'):
        normalize_uploaded_cover(_JPEG, 'image/png')


def test_manual_playlist_cover_uses_distinct_track_art(tmp_path):
    download = tmp_path / 'downloads'
    one = download / 'One.mp3'
    two = download / 'Two.mp3'
    same = download / 'Same.mp3'
    _mp3(one, title='One', artist='A', cover=_jpeg(b'one'))
    _mp3(two, title='Two', artist='B', cover=_jpeg(b'two'))
    _mp3(same, title='Same', artist='A', cover=_jpeg(b'one'))
    ctx = LibraryContext(download_dir=download)
    create_manual_playlist(ctx, 'Mix')
    edit_manual_playlist(ctx, 'Mix', add=['One.mp3', 'Same.mp3', 'Two.mp3'])
    images = unique_cover_images(ctx, ['One.mp3', 'Same.mp3', 'Two.mp3'])
    assert len(images) == 2
    jpg = download / 'Playlists' / 'Mix.jpg'
    if shutil.which('ffmpeg'):
        assert jpg.is_file()
        assert jpg.stat().st_size > 0
    edit_manual_playlist(ctx, 'Mix', remove=['One.mp3', 'Same.mp3', 'Two.mp3'])
    assert not jpg.exists()


def test_rename_manual_playlist_keeps_tracks(tmp_path):
    download = tmp_path / 'downloads'
    track = download / 'Song.mp3'
    _mp3(track, title='Harbor Lights', artist='Kenji Aoki')
    ctx = LibraryContext(download_dir=download)
    create_manual_playlist(ctx, 'tesdte')
    edit_manual_playlist(ctx, 'tesdte', add=['Song.mp3'])
    result = rename_manual_playlist(ctx, 'tesdte', 'Late night')
    assert result['name'] == 'Late night'
    assert result['previous'] == 'tesdte'
    assert result['files'] == ['Song.mp3']
    assert not (download / 'Playlists' / 'tesdte.m3u').exists()
    dest = download / 'Playlists' / 'Late night.m3u'
    assert dest.is_file()
    assert is_manual_m3u(dest)
    listed = list_library_playlists(download)
    mix = next(item for item in listed if item['name'] == 'Late night')
    assert mix['files'] == ['Song.mp3']
    assert track.is_file()


def test_cannot_rename_imported_playlist(tmp_path):
    download = tmp_path / 'downloads'
    track = download / 'Song.mp3'
    _mp3(track, title='Harbor Lights', artist='Kenji Aoki')
    write_m3u(download, 'Spotify Hits', [{'filename': 'Song.mp3'}])
    ctx = LibraryContext(download_dir=download)
    with pytest.raises(ManualPlaylistError) as caught:
        rename_manual_playlist(ctx, 'Spotify Hits', 'New name')
    assert caught.value.status_code == 403


def test_rename_rejects_taken_name(tmp_path):
    download = tmp_path / 'downloads'
    download.mkdir()
    ctx = LibraryContext(download_dir=download)
    create_manual_playlist(ctx, 'Alpha')
    create_manual_playlist(ctx, 'Beta')
    with pytest.raises(ManualPlaylistError) as caught:
        rename_manual_playlist(ctx, 'Alpha', 'Beta')
    assert caught.value.status_code == 409


def test_concurrent_additions_keep_both_tracks(tmp_path, monkeypatch):
    root = tmp_path / 'downloads'
    root.mkdir()
    for name in ('One.mp3', 'Two.mp3'):
        (root / name).write_bytes(b'audio fixture')
    ctx = LibraryContext(download_dir=root)
    monkeypatch.setattr(
        manual_playlists, 'refresh_manual_playlist_cover', lambda *args: None
    )
    create_manual_playlist(ctx, 'Together')
    ready = Barrier(2)

    def add(name):
        ready.wait(timeout=5)
        return edit_manual_playlist(ctx, 'Together', add=[name])

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(add, ['One.mp3', 'Two.mp3']))
    assert sorted(result['count'] for result in results) == [1, 2]
    assert set(
        manual_playlists._read_files(ctx, root / 'Playlists' / 'Together.m3u')
    ) == {'One.mp3', 'Two.mp3'}


def test_concurrent_user_and_admin_edits_keep_neighbours(
    tmp_path, monkeypatch
):
    """An editor's and an admin's edits racing on the same playlist never
    drop each other's tracks nor move the neighbours around: every
    read-modify-write runs under the module lock, adds append at the end
    and removals splice out exactly one path."""
    root = tmp_path / 'downloads'
    root.mkdir()
    for name in ('Alpha.mp3', 'Beta.mp3', 'Gamma.mp3', 'Delta.mp3'):
        (root / name).write_bytes(b'audio fixture')
    ctx = LibraryContext(download_dir=root)
    monkeypatch.setattr(
        manual_playlists, 'refresh_manual_playlist_cover', lambda *args: None
    )
    create_manual_playlist(ctx, 'Together')
    edit_manual_playlist(
        ctx, 'Together', add=['Alpha.mp3', 'Beta.mp3', 'Gamma.mp3']
    )
    ready = Barrier(2)

    def user_adds(name):
        ready.wait(timeout=5)
        return edit_manual_playlist(ctx, 'Together', add=[name])

    def admin_removes(name):
        ready.wait(timeout=5)
        return edit_manual_playlist(ctx, 'Together', remove=[name])

    with ThreadPoolExecutor(max_workers=2) as pool:
        user_result = pool.submit(user_adds, 'Delta.mp3')
        admin_result = pool.submit(admin_removes, 'Alpha.mp3')
        # Both edits applied, in either order.
        assert 'removed' in admin_result.result()
        assert 'added' in user_result.result()
    files = manual_playlists._read_files(
        ctx, root / 'Playlists' / 'Together.m3u'
    )
    assert files == ['Beta.mp3', 'Gamma.mp3', 'Delta.mp3']


def test_concurrent_three_edits_keep_neighbour_order(tmp_path, monkeypatch):
    """Two adds and one removal racing: neighbours Beta and Gamma keep
    their relative order and the Alpha neighbour that an admin removes
    leaves exactly once, whatever order the edits land in."""
    root = tmp_path / 'downloads'
    root.mkdir()
    for name in (
        'Alpha.mp3',
        'Beta.mp3',
        'Gamma.mp3',
        'Delta.mp3',
        'Epsil.mp3',
    ):
        (root / name).write_bytes(b'audio fixture')
    ctx = LibraryContext(download_dir=root)
    monkeypatch.setattr(
        manual_playlists, 'refresh_manual_playlist_cover', lambda *args: None
    )
    create_manual_playlist(ctx, 'Together')
    edit_manual_playlist(
        ctx, 'Together', add=['Alpha.mp3', 'Beta.mp3', 'Gamma.mp3']
    )
    ready = Barrier(3)

    def edit(operation, name):
        ready.wait(timeout=5)
        return edit_manual_playlist(ctx, 'Together', **{operation: [name]})

    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in (
            pool.submit(edit, 'add', 'Delta.mp3'),
            pool.submit(edit, 'add', 'Epsil.mp3'),
            pool.submit(edit, 'remove', 'Alpha.mp3'),
        ):
            result.result()
    files = manual_playlists._read_files(
        ctx, root / 'Playlists' / 'Together.m3u'
    )
    assert sorted(files) == [
        'Beta.mp3',
        'Delta.mp3',
        'Epsil.mp3',
        'Gamma.mp3',
    ]
    assert files.index('Beta.mp3') < files.index('Gamma.mp3')


def _plain_library(tmp_path, monkeypatch, *names: str) -> LibraryContext:
    root = tmp_path / 'downloads'
    root.mkdir()
    for name in names:
        (root / name).write_bytes(b'audio fixture')
    monkeypatch.setattr(
        manual_playlists, 'refresh_manual_playlist_cover', lambda *args: None
    )
    return LibraryContext(download_dir=root)


def test_a_song_is_only_repeated_when_asked(tmp_path, monkeypatch):
    ctx = _plain_library(tmp_path, monkeypatch, 'a.mp3', 'b.mp3')
    create_manual_playlist(ctx, 'Loop')
    edit_manual_playlist(ctx, 'Loop', add=['a.mp3', 'b.mp3'])

    skipped = edit_manual_playlist(ctx, 'Loop', add=['a.mp3'])
    assert skipped['added'] == 0
    assert skipped['already'] == ['a.mp3']
    assert skipped['files'] == ['a.mp3', 'b.mp3']

    repeated = edit_manual_playlist(
        ctx, 'Loop', add=['a.mp3'], allow_duplicates=True
    )
    assert repeated['added'] == 1
    assert repeated['already'] == []
    assert repeated['files'] == ['a.mp3', 'b.mp3', 'a.mp3']
    listed = list_library_playlists(ctx.download_dir)
    assert listed[0]['files'] == ['a.mp3', 'b.mp3', 'a.mp3']
    assert listed[0]['count'] == 3


def test_one_copy_of_a_repeated_song_can_go(tmp_path, monkeypatch):
    ctx = _plain_library(tmp_path, monkeypatch, 'a.mp3', 'b.mp3')
    create_manual_playlist(ctx, 'Loop')
    edit_manual_playlist(
        ctx, 'Loop', add=['a.mp3', 'b.mp3', 'a.mp3'], allow_duplicates=True
    )

    first = edit_manual_playlist(ctx, 'Loop', remove_entries=[('a.mp3', 0)])
    assert first['files'] == ['b.mp3', 'a.mp3']
    assert first['removed'] == 1
    # An occurrence the playlist doesn't have takes nothing.
    assert edit_manual_playlist(ctx, 'Loop', remove_entries=[('a.mp3', 3)])[
        'files'
    ] == ['b.mp3', 'a.mp3']
    # ``remove`` still takes every copy.
    edit_manual_playlist(ctx, 'Loop', add=['a.mp3'], allow_duplicates=True)
    assert edit_manual_playlist(ctx, 'Loop', remove=['a.mp3'])['files'] == [
        'b.mp3'
    ]


def test_reorder_moves_songs_and_repeats(tmp_path, monkeypatch):
    ctx = _plain_library(tmp_path, monkeypatch, 'a.mp3', 'b.mp3', 'c.mp3')
    create_manual_playlist(ctx, 'Loop')
    edit_manual_playlist(
        ctx,
        'Loop',
        add=['a.mp3', 'b.mp3', 'c.mp3', 'a.mp3'],
        allow_duplicates=True,
    )

    result = reorder_manual_playlist(
        ctx, 'Loop', ['c.mp3', 'a.mp3', 'a.mp3', 'b.mp3']
    )
    assert result['files'] == ['c.mp3', 'a.mp3', 'a.mp3', 'b.mp3']
    path = ctx.download_dir / 'Playlists' / 'Loop.m3u'
    assert is_manual_m3u(path)
    assert list_library_playlists(ctx.download_dir)[0]['files'] == [
        'c.mp3',
        'a.mp3',
        'a.mp3',
        'b.mp3',
    ]


def test_reorder_keeps_songs_hidden_from_the_caller_in_place(
    tmp_path, monkeypatch
):
    ctx = _plain_library(tmp_path, monkeypatch, 'a.mp3', 'b.mp3', 'c.mp3')
    create_manual_playlist(ctx, 'Loop')
    edit_manual_playlist(
        ctx,
        'Loop',
        add=['a.mp3', 'b.mp3', 'c.mp3', 'a.mp3'],
        allow_duplicates=True,
    )

    result = reorder_manual_playlist(
        ctx, 'Loop', ['c.mp3', 'a.mp3', 'a.mp3'], visible={'a.mp3', 'c.mp3'}
    )
    assert result['files'] == ['c.mp3', 'b.mp3', 'a.mp3', 'a.mp3']


@pytest.mark.parametrize(
    'order',
    [
        ['b.mp3', 'a.mp3'],
        ['b.mp3', 'a.mp3', 'a.mp3', 'a.mp3'],
        ['b.mp3', 'a.mp3', 'c.mp3'],
    ],
)
def test_reorder_refuses_a_list_that_is_not_the_playlist(
    tmp_path, monkeypatch, order
):
    ctx = _plain_library(tmp_path, monkeypatch, 'a.mp3', 'b.mp3', 'c.mp3')
    create_manual_playlist(ctx, 'Loop')
    edit_manual_playlist(
        ctx, 'Loop', add=['a.mp3', 'b.mp3', 'a.mp3'], allow_duplicates=True
    )

    with pytest.raises(ManualPlaylistError) as caught:
        reorder_manual_playlist(ctx, 'Loop', order)
    assert caught.value.status_code == 409
    path = ctx.download_dir / 'Playlists' / 'Loop.m3u'
    assert manual_playlists._read_files(ctx, path) == [
        'a.mp3',
        'b.mp3',
        'a.mp3',
    ]


def test_imported_playlist_cannot_be_reordered(tmp_path, monkeypatch):
    ctx = _plain_library(tmp_path, monkeypatch, 'a.mp3', 'b.mp3')
    write_m3u(
        ctx.download_dir,
        'Spotify Hits',
        [{'filename': 'a.mp3'}, {'filename': 'b.mp3'}],
    )
    with pytest.raises(ManualPlaylistError) as caught:
        reorder_manual_playlist(ctx, 'Spotify Hits', ['b.mp3', 'a.mp3'])
    assert caught.value.status_code == 403


def test_a_copy_keeps_repeated_songs(tmp_path, monkeypatch):
    ctx = _plain_library(tmp_path, monkeypatch, 'a.mp3', 'b.mp3')
    copied = copy_playlist(ctx, ['a.mp3', 'b.mp3', 'a.mp3'], 'Again')
    assert copied['files'] == ['a.mp3', 'b.mp3', 'a.mp3']


def test_source_cover_survives_edits_rename_and_does_not_change_audio(
    tmp_path,
):
    download = tmp_path / 'downloads'
    extra = tmp_path / 'external'
    native = download / 'One.mp3'
    imported = extra / 'Two.mp3'
    _mp3(native, title='One', artist='A')
    _mp3(imported, title='Two', artist='B')
    original = {
        path: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in (native, imported)
    }
    ctx = LibraryContext(download_dir=download, extra_dirs=(extra,))
    create_manual_playlist(ctx, 'Mix')
    stored = library_stored_path(imported, download, extra_dirs=(extra,))
    edit_manual_playlist(ctx, 'Mix', add=['One.mp3', stored])
    path = download / 'Playlists' / 'Mix.m3u'
    image = _jpeg(b'official-source')
    path.with_suffix('.jpg').write_bytes(image)
    keep_explicit_cover(path)
    keep_explicit_cover(path)
    listed = list_library_playlists(download, extra_dirs=(extra,))
    assert listed[0]['explicit_cover'] is True
    assert listed[0]['cover'].endswith('Mix.jpg')
    result = edit_manual_playlist(ctx, 'Mix', add=['One.mp3', stored])
    assert result['files'] == ['One.mp3', stored]
    assert has_explicit_cover(path)
    assert path.with_suffix('.jpg').read_bytes() == image
    edit_manual_playlist(ctx, 'Mix', remove=['One.mp3'])
    assert path.with_suffix('.jpg').read_bytes() == image
    renamed = rename_manual_playlist(ctx, 'Mix', 'Acoustic')
    assert renamed['files'] == [stored]
    dest = download / 'Playlists' / 'Acoustic.m3u'
    assert is_manual_m3u(dest)
    assert has_explicit_cover(dest)
    assert dest.with_suffix('.jpg').read_bytes() == image
    assert not path.exists()
    assert not path.with_suffix('.jpg').exists()
    drop_manual_playlist(ctx, 'Acoustic')
    assert not dest.with_suffix('.jpg').exists()
    assert {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in original
    } == original


def test_uploaded_cover_replaces_and_remove_restores_mosaic(
    tmp_path, monkeypatch
):
    download = tmp_path / 'downloads'
    ctx = LibraryContext(download_dir=download)
    create_manual_playlist(ctx, 'Mix')
    path = download / 'Playlists' / 'Mix.m3u'
    monkeypatch.setattr(
        manual_playlists, 'normalize_uploaded_cover', lambda *_: _JPEG
    )

    cover = manual_playlists.save_manual_playlist_cover(
        ctx, 'Mix', b'validated image', 'image/png'
    )

    assert cover.read_bytes() == _JPEG
    assert has_explicit_cover(path)
    manual_playlists.remove_manual_playlist_cover(ctx, 'Mix')
    assert not has_explicit_cover(path)
    assert not cover.exists()


def test_missing_explicit_image_allows_normal_mosaic_fallback(tmp_path):
    download = tmp_path / 'downloads'
    _mp3(download / 'One.mp3', title='One', artist='A', cover=_JPEG)
    ctx = LibraryContext(download_dir=download)
    create_manual_playlist(ctx, 'Mix')
    edit_manual_playlist(ctx, 'Mix', add=['One.mp3'])
    path = download / 'Playlists' / 'Mix.m3u'
    path.with_suffix('.jpg').write_bytes(_jpeg(b'official'))
    keep_explicit_cover(path)
    path.with_suffix('.jpg').unlink()
    assert not has_explicit_cover(path)
    edit_manual_playlist(ctx, 'Mix', add=['One.mp3'])
    assert path.with_suffix('.jpg').read_bytes().startswith(b'\xff\xd8')
    assert path.with_suffix('.jpg').read_bytes() != _jpeg(b'official')
    assert not has_explicit_cover(path)
