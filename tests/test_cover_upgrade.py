"""Playlist and album pictures at the best size there is
(``cover_variants``, ``cover_upgrade``, ``album_covers``)."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest

from downtify.downloads import downloader as downloader_mod
from downtify.downloads.downloader import Downloader
from downtify.library import album_covers
from downtify.playlists import cover_upgrade
from downtify.playlists.cover_upgrade import (
    KEEP,
    REPLACE,
    AlbumTarget,
    CoverCheck,
    PlaylistTarget,
    decide,
    save_watch_cover,
)
from downtify.tagging.cover_variants import larger_variants, picture_id
from downtify.tagging.image_size import image_short_side

#: The real cover download: conftest swaps it for an offline one.
_REAL_DOWNLOAD_COVER = downloader_mod._download_cover

EDITORIAL = 'https://image-cdn-fa.spotifycdn.com/image/ab67706f00000003{h}'
MADE = (
    'https://pickasso.spotifycdn.com/image/ab67c0de0000{size}'
    '/dt/v1/img/topic/chill/06HL4z0CvFAxyc27GXpf02/en'
)
DEEZER = (
    'https://cdn-images.dzcdn.net/images/playlist/0b92c2f9e94a1a3650f0de769c4f'
    'c07c/{size}x{size}-000000-80-0-0.jpg'
)


def _jpeg(px: int, tag: bytes = b'') -> bytes:
    """A JPEG header of *px* x *px* (enough for image_short_side)."""

    app0 = b'\xff\xe0' + struct.pack('>H', 16) + b'JFIF\x00' + b'\x00' * 9
    sof0 = (
        b'\xff\xc0'
        + struct.pack('>H', 17)
        + b'\x08'
        + struct.pack('>HH', px, px)
        + b'\x03' * 10
    )
    return b'\xff\xd8' + app0 + sof0 + b'\xff\xda' + tag + b'\x00' * 32


# ── Sizes the pages don't list ────────────────────────────────────────


def test_an_editorial_playlist_is_asked_for_at_1280px():
    for listed in ('ab67706f00000002', 'ab67706f00000003'):
        url = f'https://i.scdn.co/image/{listed}59466c5f516e22f9029c3549'
        assert larger_variants(url) == [
            'https://i.scdn.co/image/ab67706f0000000459466c5f516e22f9029c3549'
        ]


def test_a_spotify_mix_is_asked_for_at_1280px():
    assert larger_variants(MADE.format(size='deef')) == [
        MADE.format(size='bada')
    ]
    # Already the biggest: nothing else to ask for.
    assert larger_variants(MADE.format(size='bada')) == []


def test_a_deezer_playlist_is_asked_for_at_1200px():
    assert larger_variants(DEEZER.format(size=1000)) == [
        DEEZER.format(size=1200)
    ]


def test_other_addresses_have_no_bigger_variant():
    assert larger_variants('') == []
    assert larger_variants('https://lh3.googleusercontent.com/x=w1200') == []
    assert larger_variants('https://i.scdn.co/image/ab67616d0000b273abc') == []


def test_the_same_picture_at_another_size_has_the_same_id():
    small = 'https://i.scdn.co/image/ab67706f00000002aaa'
    large = 'https://image-cdn-fa.spotifycdn.com/image/ab67706f00000004aaa'
    assert picture_id(small) == picture_id(large)
    assert picture_id(small) != picture_id(
        'https://i.scdn.co/image/ab67706f00000002bbb'
    )
    assert picture_id(MADE.format(size='deef')) == picture_id(
        MADE.format(size='bada')
    )
    assert picture_id(DEEZER.format(size=1000)) == picture_id(
        DEEZER.format(size=1200)
    )


def test_a_download_tries_the_bigger_size_first(monkeypatch):
    asked: list[str] = []
    big = _jpeg(1280)

    def fetch(url, *, quiet=False):
        asked.append(url)
        return big if 'bada' in url else _jpeg(320)

    monkeypatch.setattr(downloader_mod, '_fetch_cover', fetch)
    assert _REAL_DOWNLOAD_COVER(MADE.format(size='deef')) == big
    assert asked == [MADE.format(size='bada')]


def test_a_download_falls_back_when_the_bigger_size_is_missing(monkeypatch):
    asked: list[str] = []

    def fetch(url, *, quiet=False):
        asked.append(url)
        return None if '00000004' in url else _jpeg(640)

    monkeypatch.setattr(downloader_mod, '_fetch_cover', fetch)
    url = EDITORIAL.format(h='abc')
    assert image_short_side(_REAL_DOWNLOAD_COVER(url)) == 640
    assert asked[-1] == url


# ── Never a smaller copy of the same picture ──────────────────────────


@pytest.mark.parametrize(
    ('saved', 'record', 'new', 'expected'),
    [
        (0, None, 300, REPLACE),  # nothing saved yet
        (320, None, 1280, REPLACE),  # bigger
        (1280, {'picture': 'a'}, 640, KEEP),  # same picture, smaller
        (1280, {'picture': 'a'}, 1280, KEEP),  # same picture, same size
        (1280, {'picture': 'b'}, 640, REPLACE),  # a new picture
        (1280, None, 640, KEEP),  # unknown: never smaller on a guess
        (640, None, 640, REPLACE),  # unknown, same size: as before
    ],
)
def test_decide(saved, record, new, expected):
    assert decide(saved, record, 'a', new) == expected


def _serve(monkeypatch, pictures: dict[str, bytes]) -> None:
    monkeypatch.setattr(downloader_mod, '_download_cover', pictures.get)


def test_a_smaller_answer_never_replaces_the_saved_picture(
    monkeypatch, tmp_path
):
    m3u = tmp_path / 'Mix.m3u'
    small = MADE.format(size='deef')
    big = MADE.format(size='bada')
    _serve(monkeypatch, {big: _jpeg(1280, b'big'), small: _jpeg(320)})

    first = save_watch_cover(big, m3u)
    assert first.changed
    assert first.after == 1280

    # The 1280 px size didn't answer this time: the 320 px one is kept out.
    again = save_watch_cover(small, m3u)
    assert not again.changed
    assert again.kept_bigger
    assert image_short_side(m3u.with_suffix('.jpg').read_bytes()) == 1280


def test_a_new_picture_replaces_the_old_one_whatever_its_size(
    monkeypatch, tmp_path
):
    m3u = tmp_path / 'Mix.m3u'
    old = 'https://i.scdn.co/image/ab67706f00000004old'
    new = 'https://i.scdn.co/image/ab67706f00000003new'
    _serve(monkeypatch, {old: _jpeg(1280), new: _jpeg(640, b'new')})

    save_watch_cover(old, m3u)
    saved = save_watch_cover(new, m3u)

    assert saved.changed
    assert image_short_side(m3u.with_suffix('.jpg').read_bytes()) == 640


def test_the_records_survive_a_restart(monkeypatch, tmp_path):
    cover_upgrade.configure(tmp_path / 'data')
    m3u = tmp_path / 'music' / 'Mix.m3u'
    big = MADE.format(size='bada')
    _serve(monkeypatch, {big: _jpeg(1280)})
    save_watch_cover(big, m3u)

    saved = json.loads(
        (tmp_path / 'data' / 'playlist_covers.json').read_text()
    )
    assert saved[str(m3u.with_suffix('.jpg'))]['px'] == 1280
    cover_upgrade.configure(tmp_path / 'data')  # as after a restart
    assert cover_upgrade.records.get(m3u.with_suffix('.jpg'))['px'] == 1280


# ── Album folders ─────────────────────────────────────────────────────


def test_an_album_cover_follows_a_bigger_song_cover(tmp_path):
    (tmp_path / 'cover.jpg').write_bytes(_jpeg(300))

    assert album_covers.follow_song_cover(tmp_path, _jpeg(1200))
    assert album_covers.saved_size(tmp_path) == 1200
    # Never smaller, never the same size again.
    assert not album_covers.follow_song_cover(tmp_path, _jpeg(640))
    assert not album_covers.follow_song_cover(tmp_path, _jpeg(1200))
    assert album_covers.saved_size(tmp_path) == 1200


def test_an_album_without_a_cover_file_is_left_alone(tmp_path):
    assert not album_covers.follow_song_cover(tmp_path, _jpeg(1200))
    assert not (tmp_path / 'cover.jpg').exists()


def test_a_later_download_upgrades_the_album_cover(tmp_path):
    dl = Downloader(
        download_dir=tmp_path, audio_format='mp3', organize_by_album=True
    )
    (tmp_path / 'cover.jpg').write_bytes(_jpeg(300))

    dl._save_album_cover(tmp_path, {'cover_url': ''}, _jpeg(640))

    assert album_covers.saved_size(tmp_path) == 640


# ── Check covers / Upgrade covers ─────────────────────────────────────


def _album(folder: Path, cover_px: int, song_px: int) -> AlbumTarget:
    folder.mkdir(parents=True)
    (folder / 'cover.jpg').write_bytes(_jpeg(cover_px))
    song = folder / '01 - Song.mp3'
    song.write_bytes(b'')
    return AlbumTarget(folder, folder.name, [(song, song_px)])


def _targets(monkeypatch, tmp_path):
    small = MADE.format(size='deef')
    _serve(monkeypatch, {small: _jpeg(1280)})
    playlist_dir = tmp_path / 'Soft Mix'
    playlist_dir.mkdir()
    (playlist_dir / 'Soft Mix.jpg').write_bytes(_jpeg(320))
    playlists = [
        PlaylistTarget(
            'Soft Mix', playlist_dir / 'Soft Mix.m3u', lambda: small
        ),
        PlaylistTarget('Gone', playlist_dir / 'Gone.m3u', lambda: ''),
    ]
    behind = _album(tmp_path / 'Artist' / 'Old', 300, 1200)
    fine = _album(tmp_path / 'Artist' / 'New', 1200, 1200)
    monkeypatch.setattr(
        album_covers,
        'extract_embedded_cover',
        lambda path: (_jpeg(1200), 'image/jpeg'),
    )
    return playlists, [behind, fine]


def test_check_covers_lists_and_writes_nothing(monkeypatch, tmp_path):
    playlists, albums = _targets(monkeypatch, tmp_path)
    run = CoverCheck()

    out = run.start(
        lambda: (playlists, albums),
        look_only=True,
        sleep=lambda _s: None,
        wait=True,
    )

    assert out['state'] == 'done'
    assert out['counts'] == {
        'upgraded': 0,
        'can_upgrade': 2,
        'best': 1,
        'none': 1,
        'failed': 0,
    }
    assert [(i['name'], i['before'], i['after']) for i in out['items']] == [
        ('Soft Mix', 320, 1280),
        ('Old', 300, 1200),
    ]
    jpg = tmp_path / 'Soft Mix' / 'Soft Mix.jpg'
    assert image_short_side(jpg.read_bytes()) == 320
    assert album_covers.saved_size(tmp_path / 'Artist' / 'Old') == 300


def test_upgrade_covers_replaces_the_small_ones(monkeypatch, tmp_path):
    playlists, albums = _targets(monkeypatch, tmp_path)
    finished: list[dict] = []
    run = CoverCheck()
    run.on_finish = finished.append

    out = run.start(
        lambda: (playlists, albums),
        look_only=False,
        sleep=lambda _s: None,
        wait=True,
    )

    assert out['counts']['upgraded'] == 2
    jpg = tmp_path / 'Soft Mix' / 'Soft Mix.jpg'
    assert image_short_side(jpg.read_bytes()) == 1280
    assert album_covers.saved_size(tmp_path / 'Artist' / 'Old') == 1200
    assert finished
    assert finished[0]['state'] == 'done'


def test_a_second_check_is_refused_while_one_runs(tmp_path):
    run = CoverCheck()
    run._status = {'state': 'running'}
    with pytest.raises(ValueError, match='already running'):
        run.start(lambda: ([], []), look_only=True)


def test_stop_ends_the_check_between_items(monkeypatch, tmp_path):
    playlists, albums = _targets(monkeypatch, tmp_path)
    run = CoverCheck()

    def stop_after_first(_seconds):
        run.stop()

    out = run.start(
        lambda: (playlists, albums),
        look_only=True,
        sleep=stop_after_first,
        wait=True,
    )

    assert out['state'] == 'stopped'
    assert out['done'] == 1
