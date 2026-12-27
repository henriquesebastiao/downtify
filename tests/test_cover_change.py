"""Changing a song's or an album's cover by hand (issue #856)."""

from __future__ import annotations

import base64
import shutil
import subprocess
from functools import cache
from pathlib import Path

import pytest
from mutagen import File as MutagenFile
from mutagen.flac import FLAC
from mutagen.id3 import APIC, ID3, USLT
from starlette.testclient import TestClient

from downtify.core import paths as core_paths
from downtify.library import album_covers
from downtify.metadata import itunes
from downtify.services import state as app_state
from downtify.sources import providers
from downtify.tagging import cover_sources, cover_write
from downtify.tagging.cover_art import extract_embedded_cover
from downtify.tagging.image_size import image_dimensions
from downtify.upgrade import runner
from downtify.web import app as web_app
from downtify.web.routes import covers as cover_routes

pytestmark = pytest.mark.skipif(
    shutil.which('ffmpeg') is None, reason='no ffmpeg'
)

FORMATS = ('mp3', 'flac', 'm4a', 'opus', 'ogg')
_ENCODERS = {'ogg': ['-c:a', 'vorbis', '-strict', '-2', '-ac', '2']}


def _ffmpeg(*args: str) -> bytes:
    return subprocess.run(
        ['ffmpeg', '-v', 'error', '-nostdin', *args],
        check=True,
        capture_output=True,
    ).stdout


@cache
def _image(
    side: int = 600, colour: str = 'red', codec: str = 'mjpeg'
) -> bytes:
    source = f'color=c={colour}:s={side}x{side}'
    return _ffmpeg(
        *('-f', 'lavfi', '-i', source, '-frames:v', '1'),
        *('-c:v', codec, '-f', 'image2pipe', 'pipe:1'),
    )


def _song(path: Path, title: str = 'Harbor Lights') -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lstrip('.')
    _ffmpeg(
        *('-f', 'lavfi', '-i', 'sine=frequency=330:duration=1'),
        *_ENCODERS.get(suffix, []),
        str(path),
    )
    tags = MutagenFile(str(path), easy=True)
    if tags.tags is None:
        tags.add_tags()
    tags['title'], tags['artist'], tags['album'] = (
        title,
        'Ana Luz',
        'Blue Hour',
    )
    tags.save()
    return path


def _data_url(data: bytes, mime: str = 'image/jpeg') -> str:
    return f'data:{mime};base64,{base64.b64encode(data).decode()}'


# ── The picture ───────────────────────────────────────────────────────


@pytest.mark.parametrize('codec', ['mjpeg', 'png'])
def test_a_jpeg_or_png_stays_as_it_is(codec: str) -> None:
    data = _image(codec=codec)

    assert cover_write.prepare(data) is data


def test_other_and_huge_pictures_become_a_jpeg(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gif = cover_write.prepare(_image(codec='gif'))
    assert gif.startswith(b'\xff\xd8\xff')
    assert image_dimensions(gif) == (600, 600)

    monkeypatch.setattr(cover_write, 'MAX_SIDE', 400)
    assert image_dimensions(cover_write.prepare(_image())) == (400, 400)
    # A smaller one isn't blown up on the way.
    small = cover_write.prepare(_image(200, codec='gif'))
    assert image_dimensions(small) == (200, 200)


@pytest.mark.parametrize('data', [b'', b'<html>not found</html>'])
def test_what_is_no_picture_is_refused(data: bytes) -> None:
    with pytest.raises(ValueError, match='Not a valid image'):
        cover_write.prepare(data)


# ── Writing it ────────────────────────────────────────────────────────


@pytest.mark.parametrize('suffix', FORMATS)
def test_replaces_the_cover_and_nothing_else(
    tmp_path: Path, suffix: str
) -> None:
    song = _song(tmp_path / f'song.{suffix}')
    length = MutagenFile(str(song)).info.length
    assert not cover_write.picked_by_hand(song)

    for data in (_image(), _image(700, 'blue', 'png')):
        cover_write.replace_cover(song, data)
        assert extract_embedded_cover(song)[0] == data

    assert extract_embedded_cover(song)[1] == 'image/png'
    assert cover_write.picked_by_hand(song)
    tags = MutagenFile(str(song), easy=True)
    assert tags['title'] == ['Harbor Lights']
    assert tags['artist'] == ['Ana Luz']
    assert tags['album'] == ['Blue Hour']
    assert tags.info.length == pytest.approx(length, abs=0.05)
    assert [p.name for p in tmp_path.iterdir()] == [song.name]


def test_one_cover_is_left_and_lyrics_stay(tmp_path: Path) -> None:
    song = _song(tmp_path / 'song.mp3')
    tags = ID3(song)
    tags.add(USLT(encoding=3, lang='eng', desc='', text='One by one'))
    for kind in (3, 4):
        tags.add(
            APIC(
                encoding=3,
                mime='image/jpeg',
                type=kind,
                desc=f'old {kind}',
                data=_image(100, 'green'),
            )
        )
    tags.save(song)

    cover_write.replace_cover(song, _image())

    tags = ID3(song)
    assert [frame.data for frame in tags.getall('APIC')] == [_image()]
    assert tags.getall('USLT')[0].text == 'One by one'


def test_a_file_that_cannot_be_written_stays_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    song = _song(tmp_path / 'song.flac')
    before = song.read_bytes()

    monkeypatch.setattr(
        cover_write, 'extract_embedded_cover', lambda _path: (None, None)
    )
    with pytest.raises(ValueError, match='read back'):
        cover_write.replace_cover(song, _image())
    monkeypatch.setattr(
        'downtify.tagging.metadata_edit.can_mutate_audio', lambda _path: False
    )
    with pytest.raises(PermissionError):
        cover_write.replace_cover(song, _image())
    with pytest.raises(ValueError, match='no cover'):
        cover_write.replace_cover(tmp_path / 'song.wav', _image())

    assert song.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == [song.name]


# ── Upgrade library leaves it alone ───────────────────────────────────


def test_the_library_upgrade_keeps_a_picked_cover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    song = _song(tmp_path / 'song.opus')
    entry = {'cover_px': 600}
    better = cover_sources.CoverCandidate('itunes', _image(1400), 1400)
    monkeypatch.setattr(cover_sources, 'best_cover', lambda *_a, **_k: better)
    options = runner.UpgradeOptions()

    def upgrade() -> tuple[bool, bytes | None]:
        found = runner.track_findings(entry, song, artwork_min_px=1200)
        picked = runner._pick_artwork({}, song, entry, options=options)
        return runner.CATEGORY_ARTWORK in found, picked.data

    assert upgrade() == (True, better.data)
    cover_write.replace_cover(song, _image())
    assert upgrade() == (False, None)


# ── The album folder's cover.jpg ──────────────────────────────────────


def test_the_folder_picture_follows_a_whole_album_only(
    tmp_path: Path,
) -> None:
    songs = {tmp_path / 'a.mp3', tmp_path / 'b.mp3'}
    for song in songs:
        song.write_bytes(b'')
    picture = tmp_path / album_covers.COVER_NAME

    assert not album_covers.follow_picked_cover(tmp_path, _image(), songs)
    assert not picture.exists()

    picture.write_bytes(_image(1200))
    one = {tmp_path / 'a.mp3'}
    assert not album_covers.follow_picked_cover(tmp_path, _image(), one)
    assert album_covers.saved_size(tmp_path) == 1200
    # Smaller than the old one, and still what was asked for.
    assert album_covers.follow_picked_cover(tmp_path, _image(), songs)
    assert picture.read_bytes() == _image()


# ── Looking for one ───────────────────────────────────────────────────


def test_the_search_alternates_and_survives_a_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def albums(query: str, limit: int) -> list[dict[str, str]]:
        assert query == 'Ana Luz Blue Hour'
        return [
            {'name': 'Blue Hour', 'artist': 'Ana Luz', 'cover_url': 'yt1'},
            {'name': 'No picture', 'artist': 'Ana Luz', 'cover_url': ''},
            {'name': 'Blue', 'artist': 'Ana', 'cover_url': 'yt2'},
        ]

    monkeypatch.setattr(providers, 'search_albums', albums)
    monkeypatch.setattr(
        itunes,
        '_search_itunes',
        lambda *_a, **_k: [
            {
                'collectionName': 'Blue Hour - Single',
                'artistName': 'Ana Luz',
                'artworkUrl100': 'https://a.example/x/100x100bb.jpg',
            },
            {'collectionName': 'No picture'},
        ],
    )

    found = cover_sources.search_covers('Ana Luz Blue Hour')

    size = providers.cover_resolution()
    assert [row['image_url'] for row in found] == [
        'yt1',
        f'https://a.example/x/{size}x{size}bb.jpg',
        'yt2',
    ]
    assert found[1] == {
        'source': 'itunes',
        'name': 'Blue Hour - Single',
        'artist': 'Ana Luz',
        'image_url': f'https://a.example/x/{size}x{size}bb.jpg',
        'thumb_url': 'https://a.example/x/300x300bb.jpg',
    }

    def broken(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError('no network')

    monkeypatch.setattr(providers, 'search_albums', broken)
    rows = cover_sources.search_covers('Ana Luz Blue Hour')
    assert [row['source'] for row in rows] == ['itunes']


# ── The endpoints ─────────────────────────────────────────────────────


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'index.html').write_text('<html></html>', encoding='utf-8')
    downloads = tmp_path / 'downloads'
    data = tmp_path / 'data'
    downloads.mkdir()
    data.mkdir()
    monkeypatch.setattr(core_paths, 'DOWNLOAD_DIR', downloads)
    monkeypatch.setattr(core_paths, 'DATABASE_DIR', data)
    monkeypatch.setattr(core_paths, 'WEB_GUI_LOCATION', str(web))
    for name in vars(app_state.state):
        monkeypatch.setattr(
            app_state.state, name, getattr(app_state.state, name)
        )
    app = TestClient(web_app.build_app(), base_url='http://testserver')
    app.downloads = downloads
    app.post(
        '/api/auth/login', json={'username': 'admin', 'password': 'downtify'}
    )
    return app


def _change(client: TestClient, files: list[str], image: str):
    return client.post(
        '/api/covers/change', json={'files': files, 'image': image}
    )


def test_changes_an_album_from_an_uploaded_picture(
    client: TestClient,
) -> None:
    folder = client.downloads / 'Ana Luz' / 'Blue Hour'
    files = []
    for name in ('One.mp3', 'Two.opus'):
        song = _song(folder / name, title=name[:3])
        cover_write.replace_cover(song, _image(300, 'green'))
        files.append(f'Ana Luz/Blue Hour/{name}')
    (folder / 'cover.jpg').write_bytes(_image(300, 'green'))
    params = {'file': files[1], 'size': '150'}
    small_before = client.get('/cover', params=params).content

    res = _change(
        client, [*files, 'Missing.mp3', files[0]], _data_url(_image())
    )

    assert res.status_code == 200, res.text
    listed = {
        row['file']: row['added'] for row in client.get('/tracks').json()
    }
    assert res.json() == {
        'changed': [{'file': f, 'added': listed[f]} for f in files],
        'failed': [{'file': 'Missing.mp3', 'error': 'File not found'}],
    }
    for file in files:
        shown = client.get('/cover', params={'file': file})
        assert shown.content == _image()
    assert client.get('/cover', params=params).content != small_before
    assert (folder / 'cover.jpg').read_bytes() == _image()
    entries = client.get('/api/activity').json()['entries']
    logged = [e for e in entries if e['kind'] == 'cover_changed']
    assert [(e['summary'], e['detail']) for e in logged] == [
        (files[0], {'count': 2})
    ]


def test_takes_a_picture_from_the_web(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    song = _song(client.downloads / 'Song.m4a')

    class Answer:
        content = _image()

        def raise_for_status(self) -> None:
            pass

    monkeypatch.setattr(
        cover_routes.httpx, 'get', lambda *_args, **_kwargs: Answer()
    )

    res = _change(client, ['Song.m4a'], 'https://img.example/cover.jpg')

    assert [row['file'] for row in res.json()['changed']] == ['Song.m4a']
    assert not res.json()['failed']
    assert extract_embedded_cover(song)[0] == _image()


@pytest.mark.parametrize(
    'body',
    [
        {},
        {'files': [], 'image': 'https://img.example/a.jpg'},
        {'files': ['Song.flac']},
        {'files': 'Song.flac', 'image': 'https://img.example/a.jpg'},
        {'files': ['Song.flac'], 'image': 'file:///etc/passwd'},
        {'files': ['Song.flac'], 'image': 'data:image/jpeg;base64,%%%'},
        {'files': ['Song.flac'], 'image': 'data:image/jpeg,abc'},
        {'files': ['Song.flac'], 'image': _data_url(b'not a picture')},
    ],
)
def test_refuses_what_makes_no_sense(
    client: TestClient, body: dict[str, object]
) -> None:
    song = _song(client.downloads / 'Song.flac')
    before = song.read_bytes()

    assert client.post('/api/covers/change', json=body).status_code == 400
    assert song.read_bytes() == before


def test_refuses_a_picture_that_is_too_large(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cover_routes, '_MAX_CHANGE_BODY', 1000)

    res = _change(client, ['Song.flac'], 'data:' + 'a' * 2000)

    assert res.status_code == 413


def test_library_only_mode_takes_uploads_only(client: TestClient) -> None:
    _song(client.downloads / 'Song.flac')
    app_state.state.settings['library_only'] = True

    link = _change(client, ['Song.flac'], 'https://img.example/a.jpg')
    search = client.get('/api/covers/search', params={'q': 'Blue Hour'})
    upload = _change(client, ['Song.flac'], _data_url(_image()))

    assert (link.status_code, search.status_code) == (409, 409)
    assert upload.json()['changed'][0]['file'] == 'Song.flac'


def test_only_admins_change_covers(client: TestClient) -> None:
    song = _song(client.downloads / 'Song.flac')
    client.post('/api/auth/logout')

    res = _change(client, ['Song.flac'], _data_url(_image()))

    assert res.status_code == 401
    assert not FLAC(song).pictures


def test_the_search_endpoint_passes_the_text_on(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []

    def search(query: str) -> list[dict[str, str]]:
        asked.append(query)
        return [{'source': 'itunes', 'name': 'Blue Hour'}]

    monkeypatch.setattr(cover_sources, 'search_covers', search)

    assert client.get('/api/covers/search').json() == []
    found = client.get('/api/covers/search', params={'q': ' Blue Hour '})

    assert found.json() == [{'source': 'itunes', 'name': 'Blue Hour'}]
    assert asked == ['Blue Hour']
