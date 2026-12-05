"""Tests for ``downtify.playlists.m3u``."""

from __future__ import annotations

from pathlib import Path

import pytest

from downtify.playlists import m3u

# --- sanitize_playlist_name ------------------------------------------------


def test_sanitize_keeps_allowed_chars():
    assert (
        m3u.sanitize_playlist_name('My Playlist_2024 - Best')
        == 'My Playlist_2024 - Best'
    )


def test_sanitize_strips_filesystem_unsafe_chars():
    assert m3u.sanitize_playlist_name('a/b\\c:d*e?f"g<h>i|j') == 'abcdefghij'


def test_sanitize_keeps_unicode_letters():
    # Accented and non-Latin letters must survive so folder names match
    # the original artist/album titles (regression: "Sólrún" -> "Solrun").
    assert m3u.sanitize_playlist_name('Sólrún') == 'Sólrún'
    assert m3u.sanitize_playlist_name('Renata Béranger') == ('Renata Béranger')


def test_sanitize_keeps_punctuation_and_emoji():
    # Only truly filesystem-unsafe characters are dropped; everything
    # else (punctuation, emoji, em-dash) is preserved.
    assert m3u.sanitize_playlist_name('Été — Café 🎵 #1') == 'Été — Café 🎵 #1'


def test_sanitize_empty_input_falls_back_to_default():
    assert m3u.sanitize_playlist_name('') == 'playlist'
    assert m3u.sanitize_playlist_name('***') == 'playlist'
    assert m3u.sanitize_playlist_name('   ') == 'playlist'


def test_sanitize_collapses_whitespace():
    assert m3u.sanitize_playlist_name('  foo    bar  ') == 'foo bar'


# --- build_m3u_content -----------------------------------------------------


def _touch(tmp_path: Path, name: str) -> Path:
    path = tmp_path / name
    path.write_bytes(b'\x00')
    return path


def _slskd_track(tmp_path: Path) -> tuple[Path, Path, Path]:
    download_dir = tmp_path / 'downloads'
    slskd_dir = tmp_path / 'slskd'
    download_dir.mkdir()
    track = slskd_dir / 'peer' / 'song.mp3'
    track.parent.mkdir(parents=True)
    track.write_bytes(b'\x00')
    return download_dir, slskd_dir, track


def test_build_resolves_slskd_prefixed_paths_relative_to_m3u(tmp_path):
    # An slskd download left in place lives outside download_dir; the M3U
    # still points at it relative to its own folder, so a media server
    # with the same /downloads + /slskd mount layout resolves it.
    download_dir, slskd_dir, _track = _slskd_track(tmp_path)

    content, kept = m3u.build_m3u_content(
        [{'filename': 'slskd/peer/song.mp3', 'title': 'T', 'artist': 'A'}],
        download_dir=download_dir,
        slskd_dir=slskd_dir,
    )
    assert kept == 1
    assert '../../slskd/peer/song.mp3' in content


def test_read_maps_slskd_tracks_back_to_prefixed_paths(tmp_path):
    download_dir, slskd_dir, _track = _slskd_track(tmp_path)
    (download_dir / 'local.mp3').write_bytes(b'\x00')
    target, kept = m3u.write_m3u(
        download_dir,
        'Mix',
        [{'filename': 'local.mp3'}, {'filename': 'slskd/peer/song.mp3'}],
        slskd_dir=slskd_dir,
    )
    assert kept == 2
    assert m3u.read_m3u_tracks(target, download_dir, slskd_dir) == [
        'local.mp3',
        'slskd/peer/song.mp3',
    ]
    # Without the slskd folder the external track is out of bounds.
    assert m3u.read_m3u_tracks(target, download_dir) == ['local.mp3']


def test_read_accepts_absolute_paths(tmp_path):
    # M3U files written with absolute container paths (as the PR's fork
    # did) still read back.
    download_dir, slskd_dir, track = _slskd_track(tmp_path)
    m3u_file = download_dir / 'Playlists' / 'Old.m3u'
    m3u_file.parent.mkdir()
    m3u_file.write_text(f'#EXTM3U\n{track.resolve()}\n', encoding='utf-8')
    assert m3u.read_m3u_tracks(m3u_file, download_dir, slskd_dir) == [
        'slskd/peer/song.mp3'
    ]


def test_build_starts_with_extm3u_header(tmp_path):
    _touch(tmp_path, 'a.mp3')
    content, _ = m3u.build_m3u_content(
        [{'filename': 'a.mp3'}], download_dir=tmp_path
    )
    assert content.startswith('#EXTM3U\n')


def test_build_includes_existing_tracks_in_order(tmp_path):
    _touch(tmp_path, 'first.mp3')
    _touch(tmp_path, 'second.mp3')
    _touch(tmp_path, 'third.mp3')
    content, kept = m3u.build_m3u_content(
        [
            {'filename': 'second.mp3', 'title': 'B', 'artist': 'X'},
            {'filename': 'first.mp3', 'title': 'A', 'artist': 'X'},
            {'filename': 'third.mp3', 'title': 'C', 'artist': 'X'},
        ],
        download_dir=tmp_path,
    )
    assert kept == 3
    # Order is preserved: B, A, C.
    first = content.index('first.mp3')
    second = content.index('second.mp3')
    third = content.index('third.mp3')
    assert second < first < third


def test_build_skips_missing_files(tmp_path):
    _touch(tmp_path, 'present.mp3')
    # 'gone.mp3' is intentionally not created on disk.
    content, kept = m3u.build_m3u_content(
        [
            {'filename': 'gone.mp3', 'title': 'Gone'},
            {'filename': 'present.mp3', 'title': 'Here'},
        ],
        download_dir=tmp_path,
    )
    assert kept == 1
    assert 'gone.mp3' not in content
    assert 'present.mp3' in content


def test_build_skips_entries_without_filename(tmp_path):
    content, kept = m3u.build_m3u_content(
        [
            {'filename': None, 'title': 'Nope'},
            {},
            {'title': 'Also nope'},
        ],
        download_dir=tmp_path,
    )
    assert kept == 0
    assert content == '#EXTM3U\n'


def test_build_uses_paths_relative_to_m3u_dir(tmp_path):
    # Track is flat under download_dir; M3U lives in download_dir/Playlists.
    # Relative path back to the track is therefore '../song.mp3'.
    _touch(tmp_path, 'song.mp3')
    content, _ = m3u.build_m3u_content(
        [{'filename': 'song.mp3'}], download_dir=tmp_path
    )
    assert '../song.mp3' in content
    # Absolute path must NOT leak into the M3U.
    assert str(tmp_path) not in content


def test_build_relative_paths_with_explicit_m3u_dir(tmp_path):
    # Track nested under an artist subdir, M3U sibling at Playlists/.
    artist_dir = tmp_path / 'Artist' / 'Album'
    artist_dir.mkdir(parents=True)
    (artist_dir / 'Track.mp3').write_bytes(b'\x00')
    m3u_dir = tmp_path / 'Playlists'
    m3u_dir.mkdir()
    content, _ = m3u.build_m3u_content(
        [{'filename': 'Artist/Album/Track.mp3'}],
        download_dir=tmp_path,
        m3u_dir=m3u_dir,
    )
    assert '../Artist/Album/Track.mp3' in content


def test_build_extinf_format_with_artist_and_title(tmp_path):
    _touch(tmp_path, 's.mp3')
    content, _ = m3u.build_m3u_content(
        [
            {
                'filename': 's.mp3',
                'title': 'Song',
                'artist': 'Artist',
                'duration': 245,
            }
        ],
        download_dir=tmp_path,
    )
    assert '#EXTINF:245,Artist - Song' in content


def test_build_extinf_handles_missing_duration(tmp_path):
    _touch(tmp_path, 's.mp3')
    content, _ = m3u.build_m3u_content(
        [{'filename': 's.mp3', 'title': 'T', 'artist': 'A'}],
        download_dir=tmp_path,
    )
    assert '#EXTINF:-1,A - T' in content


def test_build_no_extinf_when_no_metadata(tmp_path):
    _touch(tmp_path, 's.mp3')
    content, _ = m3u.build_m3u_content(
        [{'filename': 's.mp3'}], download_dir=tmp_path
    )
    assert '#EXTINF' not in content


# --- write_m3u -------------------------------------------------------------


def test_write_writes_under_playlists_subdir(tmp_path):
    _touch(tmp_path, 'a.mp3')
    target, kept = m3u.write_m3u(tmp_path, 'My Mix', [{'filename': 'a.mp3'}])
    assert target is not None
    assert target == tmp_path / 'Playlists' / 'My Mix.m3u'
    assert target.exists()
    assert kept == 1


def test_write_sanitises_playlist_name_in_filename(tmp_path):
    _touch(tmp_path, 'a.mp3')
    target, _ = m3u.write_m3u(
        tmp_path, 'Bad/Name:Here?', [{'filename': 'a.mp3'}]
    )
    assert target is not None
    assert target.name == 'BadNameHere.m3u'


def test_write_returns_none_when_no_files_resolve(tmp_path):
    target, kept = m3u.write_m3u(
        tmp_path, 'Empty', [{'filename': 'missing.mp3'}]
    )
    assert target is None
    assert kept == 0
    assert not (tmp_path / 'Playlists' / 'Empty.m3u').exists()


def test_write_with_playlist_subdir_places_m3u_inside_playlist_folder(
    tmp_path,
):
    # When a per-playlist sub-folder is given, both tracks and the M3U
    # live under download_dir/<subdir>/, and track paths inside the M3U
    # collapse to bare filenames (no '../').
    pl_dir = tmp_path / 'My Mix'
    pl_dir.mkdir()
    (pl_dir / 'Artist - Song.mp3').write_bytes(b'\x00')
    target, kept = m3u.write_m3u(
        tmp_path,
        'My Mix',
        [{'filename': 'My Mix/Artist - Song.mp3', 'title': 'Song'}],
        playlist_subdir='My Mix',
    )
    assert target == pl_dir / 'My Mix.m3u'
    assert kept == 1
    body = target.read_text(encoding='utf-8')
    assert 'Artist - Song.mp3' in body
    assert '../' not in body


def test_write_utf8_no_bom_lf_line_endings(tmp_path):
    _touch(tmp_path, 's.mp3')
    target, _ = m3u.write_m3u(
        tmp_path,
        'Mix',
        [{'filename': 's.mp3', 'title': 'T', 'artist': 'A'}],
    )
    raw = target.read_bytes()
    assert not raw.startswith(b'\xef\xbb\xbf')  # no BOM
    assert b'\r\n' not in raw  # no CRLF
    assert raw.startswith(b'#EXTM3U\n')


def test_write_overwrites_existing_m3u(tmp_path):
    _touch(tmp_path, 'a.mp3')
    _touch(tmp_path, 'b.mp3')
    m3u.write_m3u(tmp_path, 'Mix', [{'filename': 'a.mp3'}])
    target, kept = m3u.write_m3u(
        tmp_path,
        'Mix',
        [{'filename': 'a.mp3'}, {'filename': 'b.mp3'}],
    )
    assert kept == 2
    assert 'b.mp3' in target.read_text(encoding='utf-8')


# --- read_m3u_tracks ---------------------------------------------------------


def test_read_round_trips_central_playlists_dir(tmp_path):
    _touch(tmp_path, 'a.mp3')
    _touch(tmp_path, 'b.mp3')
    target, _ = m3u.write_m3u(
        tmp_path,
        'Mix',
        [{'filename': 'a.mp3'}, {'filename': 'b.mp3'}],
    )
    assert m3u.read_m3u_tracks(target, tmp_path) == ['a.mp3', 'b.mp3']


def test_read_round_trips_per_playlist_subdir(tmp_path):
    pl_dir = tmp_path / 'My Mix'
    pl_dir.mkdir()
    (pl_dir / 'Artist - Song.mp3').write_bytes(b'\x00')
    target, _ = m3u.write_m3u(
        tmp_path,
        'My Mix',
        [{'filename': 'My Mix/Artist - Song.mp3'}],
        playlist_subdir='My Mix',
    )
    assert m3u.read_m3u_tracks(target, tmp_path) == [
        'My Mix/Artist - Song.mp3'
    ]


def test_read_preserves_track_order(tmp_path):
    _touch(tmp_path, 'c.mp3')
    _touch(tmp_path, 'a.mp3')
    _touch(tmp_path, 'b.mp3')
    target, _ = m3u.write_m3u(
        tmp_path,
        'Mix',
        [
            {'filename': 'c.mp3'},
            {'filename': 'a.mp3'},
            {'filename': 'b.mp3'},
        ],
    )
    assert m3u.read_m3u_tracks(target, tmp_path) == [
        'c.mp3',
        'a.mp3',
        'b.mp3',
    ]


def test_read_skips_deleted_tracks(tmp_path):
    _touch(tmp_path, 'a.mp3')
    b = _touch(tmp_path, 'b.mp3')
    target, _ = m3u.write_m3u(
        tmp_path, 'Mix', [{'filename': 'a.mp3'}, {'filename': 'b.mp3'}]
    )
    b.unlink()
    assert m3u.read_m3u_tracks(target, tmp_path) == ['a.mp3']


def test_read_ignores_extm3u_and_extinf_lines(tmp_path):
    _touch(tmp_path, 'a.mp3')
    target, _ = m3u.write_m3u(
        tmp_path, 'Mix', [{'filename': 'a.mp3', 'title': 'Song'}]
    )
    body = target.read_text(encoding='utf-8')
    assert body.startswith('#EXTM3U\n#EXTINF:')
    assert m3u.read_m3u_tracks(target, tmp_path) == ['a.mp3']


def test_read_returns_empty_list_for_missing_file(tmp_path):
    assert m3u.read_m3u_tracks(tmp_path / 'nope.m3u', tmp_path) == []


def test_read_rejects_path_traversal_outside_download_dir(tmp_path):
    # A track path that escapes download_dir (e.g. a hand-edited or
    # malicious M3U) must never be surfaced.
    outside = tmp_path.parent / 'outside.mp3'
    outside.write_bytes(b'\x00')
    m3u_dir = tmp_path / 'Playlists'
    m3u_dir.mkdir()
    m3u_path = m3u_dir / 'Mix.m3u'
    m3u_path.write_text(f'#EXTM3U\n../../{outside.name}\n', encoding='utf-8')
    assert m3u.read_m3u_tracks(m3u_path, tmp_path) == []


def test_read_empty_playlist_returns_empty_list(tmp_path):
    m3u_path = tmp_path / 'Empty.m3u'
    m3u_path.write_text('#EXTM3U\n', encoding='utf-8')
    assert m3u.read_m3u_tracks(m3u_path, tmp_path) == []


@pytest.mark.parametrize(
    ('encoding', 'suffix', 'label'),
    [
        ('utf-8', '.m3u', 'Beyoncé - 東京 🎵'),
        ('utf-8-sig', '.m3u', 'Beyoncé - 東京 🎵'),
        ('utf-8-sig', '.m3u8', 'Beyoncé - 東京 🎵'),
        ('cp1252', '.M3U', 'Beyoncé – “Déjà Vu”'),
        ('latin-1', '.m3u', 'Beyoncé - Déjà Vu'),
    ],
)
def test_read_preserves_encoded_paths_and_metadata(
    tmp_path: Path, encoding: str, suffix: str, label: str
) -> None:
    filename = f'{label}.mp3'
    audio = tmp_path / filename
    audio.write_bytes(b'audio')
    path = tmp_path / f'Mix{suffix}'
    extinf = f'#EXTINF:196,{label}'
    original = (
        f'#EXTM3U\r\n{m3u.MANUAL_M3U_MARKER}\r\n{extinf}\r\n{filename}\r\n'
    ).encode(encoding)
    path.write_bytes(original)

    assert m3u.is_manual_m3u(path)
    assert m3u.read_m3u_tracks(path, tmp_path) == [filename]
    assert m3u.read_m3u_entries(path, tmp_path) == [(filename, extinf)]
    assert path.read_bytes() == original
    assert audio.read_bytes() == b'audio'


def test_read_legacy_playlist_from_report(tmp_path: Path) -> None:
    path = tmp_path / 'Legacy.m3u'
    original = (
        b'#EXTM3U\r\n#EXTINF:196,Beyonc\xe9 - Pray You Catch Me\r\n'
        b'01-track.mp3\r\n'
    )
    path.write_bytes(original)
    (tmp_path / '01-track.mp3').write_bytes(b'audio')

    assert not m3u.is_manual_m3u(path)
    assert m3u.read_m3u_tracks(path, tmp_path) == ['01-track.mp3']
    assert m3u.read_m3u_entries(path, tmp_path) == [
        ('01-track.mp3', '#EXTINF:196,Beyoncé - Pray You Catch Me')
    ]
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    ('suffix', 'body'),
    [
        ('.m3u', b'#EXTM3U\n#EXTDOWNTIFY:manual\n#bad\x81\nsong.mp3\n'),
        ('.m3u8', b'#EXTM3U\n#EXTINF:196,Beyonc\xe9\nsong.mp3\n'),
        ('.m3u', '#EXTM3U\nsong.mp3\n'.encode('utf-16-le')),
    ],
)
def test_unreadable_playlists_are_not_partially_read_or_edited(
    tmp_path: Path, suffix: str, body: bytes
) -> None:
    path = tmp_path / f'Bad{suffix}'
    path.write_bytes(body)
    (tmp_path / 'song.mp3').write_bytes(b'audio')

    assert not m3u.is_manual_m3u(path)
    assert m3u.read_m3u_tracks(path, tmp_path) == []
    assert m3u.read_m3u_entries(path, tmp_path) == []
    assert m3u.remove_m3u_tracks(path, ['song.mp3'], tmp_path) == 0
    assert not m3u.insert_m3u_track(path, 'song.mp3', 0, '', tmp_path)
    assert path.read_bytes() == body


# --- atomic writes ---------------------------------------------------------


def test_a_rewrite_never_shows_an_empty_or_partial_playlist(
    tmp_path, monkeypatch
):
    """The new content lands with a rename: until then the old file is
    whole. (A plain write truncates it first, and a reader polling the
    folder - a batch's test, a media server's scan - saw it empty.)"""

    _touch(tmp_path, 'a.mp3')
    _touch(tmp_path, 'b.mp3')
    target, _ = m3u.write_m3u(tmp_path, 'Mix', [{'filename': 'a.mp3'}])
    assert target is not None
    before = target.read_text(encoding='utf-8')
    seen = {}
    real_replace = m3u.os.replace

    def replace(src, dst):
        seen['target'] = Path(dst).read_text(encoding='utf-8')
        seen['staged'] = Path(src).read_text(encoding='utf-8')
        real_replace(src, dst)

    monkeypatch.setattr(m3u.os, 'replace', replace)
    m3u.write_m3u(
        tmp_path, 'Mix', [{'filename': 'a.mp3'}, {'filename': 'b.mp3'}]
    )

    assert seen['target'] == before
    assert seen['staged'] == target.read_text(encoding='utf-8')
    assert 'b.mp3' in seen['staged']
    assert [p.name for p in target.parent.iterdir()] == ['Mix.m3u']


def test_a_rewrite_keeps_the_files_permissions(tmp_path):
    _touch(tmp_path, 'a.mp3')
    target, _ = m3u.write_m3u(tmp_path, 'Mix', [{'filename': 'a.mp3'}])
    assert target is not None
    target.chmod(0o640)
    m3u.write_m3u(tmp_path, 'Mix', [{'filename': 'a.mp3'}])
    assert target.stat().st_mode & 0o777 == 0o640


def test_a_failed_write_leaves_the_old_file_and_no_leftover(
    tmp_path, monkeypatch
):
    _touch(tmp_path, 'a.mp3')
    target, _ = m3u.write_m3u(tmp_path, 'Mix', [{'filename': 'a.mp3'}])
    assert target is not None
    before = target.read_text(encoding='utf-8')

    def replace(_src, _dst):
        raise OSError('disk full')

    monkeypatch.setattr(m3u.os, 'replace', replace)
    with pytest.raises(OSError, match='disk full'):
        m3u.write_playlist_text(target, '#EXTM3U\nother.mp3\n')
    assert target.read_text(encoding='utf-8') == before
    assert [p.name for p in target.parent.iterdir()] == ['Mix.m3u']


def test_build_strips_newlines_from_extinf_metadata(tmp_path):
    _touch(tmp_path, 'track.mp3')
    content, kept = m3u.build_m3u_content(
        [
            {
                'filename': 'track.mp3',
                'artist': 'Artist\n#EXTINF:0,Injected',
                'title': 'Song\r\n/etc/passwd',
            }
        ],
        download_dir=tmp_path,
    )
    assert kept == 1
    lines = content.splitlines()
    assert lines[0] == '#EXTM3U'
    assert '#EXTINF:0,Injected' not in lines
    assert '/etc/passwd' not in lines
    assert len(lines) == 3
