"""Sharper artist photos and banners: downtify/discovery/artist_art_sources.py
(which service's picture wins) and downtify/discovery/artist_art_sharpen.py
(the background pass over pictures already saved)."""

from __future__ import annotations

import asyncio
import os
import struct
from datetime import datetime, timedelta, timezone

import pytest

from downtify.discovery import (
    artist_art_sharpen,
    artist_art_sources,
    artist_profile,
)
from downtify.metadata import apple_music
from downtify.tagging.image_size import image_dimensions

PHOTO = artist_profile.KIND_PHOTO
BANNER = artist_profile.KIND_BANNER

YT = 'https://lh3.googleusercontent.com/abc=w1200-h1200-l90-rj'
YT_BIG = 'https://lh3.googleusercontent.com/abc=w3000-h3000-l90-rj'
YT_SMALL = 'https://lh3.googleusercontent.com/abc=w200-h200-l90-rj'


def _png(width: int, height: int) -> bytes:
    """A PNG saying *width* x *height* in its header (image_dimensions reads
    only the header)."""

    return (
        b'\x89PNG\r\n\x1a\n'
        + struct.pack('>I', 13)
        + b'IHDR'
        + struct.pack('>II', width, height)
        + b'\x08\x02\x00\x00\x00'
        # Real pictures take room: an empty one would look blank.
        + bytes(width * height // 50)
    )


class _Web:
    """Every service and picture an artist has, faked: ``sizes`` maps a
    picture URL to its pixel size; every download is recorded."""

    def __init__(self, monkeypatch, sizes=None, **services):
        self.sizes = dict(sizes or {})
        self.downloads: list[str] = []
        self.services = services
        monkeypatch.setattr(artist_art_sources, 'fetch_picture', self.fetch)
        monkeypatch.setattr(
            apple_music,
            'artist_artwork',
            lambda artist_id: services.get(
                'apple', {'photo': None, 'banner': None}
            ),
        )
        monkeypatch.setattr(
            artist_art_sources.spotify,
            'artist_image_url_from_id',
            lambda artist_id: services.get('spotify_photo', ''),
        )
        monkeypatch.setattr(
            artist_art_sources.spotify,
            'artist_banner_url_from_id',
            lambda artist_id: services.get('spotify_banner', ''),
        )
        monkeypatch.setattr(
            artist_art_sources.providers,
            'artist_info_from_channel_id',
            lambda channel_id: {'cover_url': services.get('youtube', '')},
        )
        monkeypatch.setattr(
            artist_art_sources._Services,
            'deezer',
            lambda self, kind: (
                artist_art_sources._Candidate(
                    'deezer', services['deezer'], (1000, 1000)
                )
                if kind == PHOTO and services.get('deezer')
                else None
            ),
        )

    def fetch(self, source, url):
        self.downloads.append(url)
        size = self.sizes.get(url)
        if size is None:
            return None
        return artist_art_sources.Picture(source, url, _png(*size), *size)


IDS = {
    'spotify': 'sp1',
    'applemusic': 'artist/123',
    'youtubemusic': 'UC1',
    'deezer': '9',
}


def _apple(url, width, height):
    return {'url': url, 'width': width, 'height': height}


# ── which picture wins ──────────────────────────────────────────────────


def test_apple_musics_big_photo_beats_spotifys_640(monkeypatch):
    web = _Web(
        monkeypatch,
        sizes={
            'https://apple/photo.jpg': (1825, 1825),
            'https://spotify/photo': (640, 640),
        },
        apple={'photo': _apple('https://apple/photo.jpg', 1825, 1825)},
        spotify_photo='https://spotify/photo',
    )
    picture = artist_art_sources.best_picture(PHOTO, IDS)
    assert (picture.source, picture.width) == ('applemusic', 1825)
    # Spotify gives no size up front, so its photo is downloaded too.
    assert web.downloads == [
        'https://apple/photo.jpg',
        'https://spotify/photo',
    ]


def test_a_slightly_larger_picture_does_not_replace_the_preferred_one(
    monkeypatch,
):
    # Spotify's banner first; YouTube's 3000 px is not clearly larger than
    # 2660, so the artist's Spotify header stays.
    _Web(
        monkeypatch,
        sizes={
            'https://spotify/banner': (2660, 1140),
            YT_SMALL: (200, 133),
            YT_BIG: (3000, 1996),
        },
        spotify_banner='https://spotify/banner',
        youtube=YT,
    )
    picture = artist_art_sources.best_picture(BANNER, IDS)
    assert picture.source == 'spotify'


def test_a_clearly_larger_picture_wins(monkeypatch):
    _Web(
        monkeypatch,
        sizes={
            'https://spotify/banner': (1494, 640),
            YT_SMALL: (200, 133),
            YT_BIG: (3000, 1996),
        },
        spotify_banner='https://spotify/banner',
        youtube=YT,
    )
    picture = artist_art_sources.best_picture(BANNER, IDS)
    assert (picture.source, picture.url) == ('youtube', YT_BIG)


def test_a_wide_youtube_picture_is_never_a_photo(monkeypatch):
    web = _Web(
        monkeypatch,
        sizes={YT_SMALL: (200, 112), YT_BIG: (3000, 1687)},
        youtube=YT,
    )
    assert artist_art_sources.best_picture(PHOTO, IDS) is None
    # Its shape came from the small copy; the big one wasn't downloaded.
    assert YT_BIG not in web.downloads


def test_a_square_picture_is_never_a_banner(monkeypatch):
    _Web(
        monkeypatch,
        sizes={YT_SMALL: (200, 200), YT_BIG: (1600, 1600)},
        youtube=YT,
    )
    assert artist_art_sources.best_picture(BANNER, IDS) is None


def test_a_known_size_that_cannot_win_is_not_downloaded(monkeypatch):
    web = _Web(
        monkeypatch,
        sizes={'https://apple/photo.jpg': (2400, 2400)},
        apple={'photo': _apple('https://apple/photo.jpg', 2400, 2400)},
        deezer='https://deezer/1000x1000.jpg',
    )
    picture = artist_art_sources.best_picture(PHOTO, IDS)
    assert picture.source == 'applemusic'
    assert 'https://deezer/1000x1000.jpg' not in web.downloads


def test_beat_returns_only_a_clearly_sharper_picture(monkeypatch):
    _Web(
        monkeypatch,
        sizes={'https://apple/photo.jpg': (700, 700)},
        apple={'photo': _apple('https://apple/photo.jpg', 700, 700)},
    )
    assert artist_art_sources.best_picture(PHOTO, IDS, beat=640) is None
    assert artist_art_sources.best_picture(PHOTO, IDS, beat=500) is not None


def test_no_linked_services_means_no_picture(monkeypatch):
    web = _Web(monkeypatch)
    assert artist_art_sources.best_picture(PHOTO, {}) is None
    assert web.downloads == []


def test_youtube_addresses_ask_for_the_largest_size():
    assert artist_art_sources.larger_url(YT) == YT_BIG
    other = 'https://cdn-images.dzcdn.net/images/artist/h/1000x1000-0.jpg'
    assert artist_art_sources.larger_url(other) == other


# ── Apple Music's artwork template ─────────────────────────────────────


def test_apple_artwork_is_asked_for_at_its_original_size():
    found = apple_music._artwork_image({
        'url': 'https://is1.mzstatic.com/x/{w}x{h}{c}.{f}',
        'width': 1825,
        'height': 1825,
        'defaultCropCode': 'bb',
    })
    assert found == {
        'url': 'https://is1.mzstatic.com/x/1825x1825bb.jpg',
        'width': 1825,
        'height': 1825,
    }


def test_apple_artwork_larger_than_the_cap_is_scaled_down_in_proportion():
    found = apple_music._artwork_image({
        'url': 'https://is1.mzstatic.com/x/{w}x{h}sr.jpg',
        'width': 4320,
        'height': 2160,
    })
    assert (found['width'], found['height']) == (3000, 1500)
    assert found['url'].endswith('/3000x1500sr.jpg')


@pytest.mark.parametrize(
    'artwork',
    [None, {}, {'url': 'https://x/fixed.jpg', 'width': 9, 'height': 9}],
)
def test_apple_artwork_without_a_template_is_ignored(artwork):
    assert apple_music._artwork_image(artwork) is None


# ── the background pass ─────────────────────────────────────────────────


def _saved(tmp_path, name, kind, size):
    artist_profile.save_image(tmp_path, name, kind, _png(*size), origin='/old')
    profile = artist_profile.load_profile(tmp_path, name)
    profile['platforms_id'] = {**profile['platforms_id'], **IDS}
    artist_profile._save_profile(tmp_path, name, profile)
    return artist_profile.image_path_for(tmp_path, name, kind)


def _size_on_disk(tmp_path, name, kind):
    return image_dimensions(
        artist_profile.image_path_for(tmp_path, name, kind).read_bytes()
    )


def test_a_small_photo_is_replaced_by_a_sharper_one(monkeypatch, tmp_path):
    _Web(
        monkeypatch,
        sizes={'https://apple/photo.jpg': (1825, 1825)},
        apple={'photo': _apple('https://apple/photo.jpg', 1825, 1825)},
    )
    _saved(tmp_path, 'Drake', PHOTO, (640, 640))
    outcome = artist_art_sharpen.sharpen_one(tmp_path, 'Drake', PHOTO)
    assert outcome == artist_art_sharpen.REPLACED
    assert _size_on_disk(tmp_path, 'Drake', PHOTO) == (1825, 1825)
    profile = artist_profile.load_profile(tmp_path, 'Drake')
    assert profile['current_cover'] == '/photo.jpg'
    assert profile['art_checked'][PHOTO]['at']


def test_a_square_banner_is_replaced_by_a_wide_one(monkeypatch, tmp_path):
    _Web(
        monkeypatch,
        sizes={'https://spotify/banner': (2660, 1140)},
        spotify_banner='https://spotify/banner',
    )
    # What the old YouTube Music fallback saved as a "banner".
    _saved(tmp_path, 'Drake', BANNER, (1200, 1200))
    outcome = artist_art_sharpen.sharpen_one(tmp_path, 'Drake', BANNER)
    assert outcome == artist_art_sharpen.REPLACED
    assert _size_on_disk(tmp_path, 'Drake', BANNER) == (2660, 1140)


def test_an_uploaded_picture_is_never_touched(monkeypatch, tmp_path):
    web = _Web(monkeypatch)
    artist_profile.save_image(
        tmp_path, 'Drake', PHOTO, _png(300, 300), source='upload'
    )
    outcome = artist_art_sharpen.sharpen_one(tmp_path, 'Drake', PHOTO)
    assert outcome == artist_art_sharpen.SKIPPED
    assert web.downloads == []


def test_a_sharp_picture_is_left_alone_without_asking(monkeypatch, tmp_path):
    web = _Web(monkeypatch)
    _saved(tmp_path, 'Drake', PHOTO, (1600, 1600))
    outcome = artist_art_sharpen.sharpen_one(tmp_path, 'Drake', PHOTO)
    assert outcome == artist_art_sharpen.SKIPPED
    assert web.downloads == []


def test_nothing_sharper_keeps_the_picture_and_waits_before_asking_again(
    monkeypatch, tmp_path
):
    web = _Web(
        monkeypatch,
        sizes={'https://spotify/photo': (640, 640)},
        spotify_photo='https://spotify/photo',
    )
    path = _saved(tmp_path, 'Drake', PHOTO, (640, 640))
    before = path.read_bytes()
    assert (
        artist_art_sharpen.sharpen_one(tmp_path, 'Drake', PHOTO)
        == artist_art_sharpen.KEPT
    )
    assert path.read_bytes() == before
    asked = len(web.downloads)
    # Looked at recently: not asked again...
    assert (
        artist_art_sharpen.sharpen_one(tmp_path, 'Drake', PHOTO)
        == artist_art_sharpen.SKIPPED
    )
    assert len(web.downloads) == asked
    # ...until the look is old.
    profile = artist_profile.load_profile(tmp_path, 'Drake')
    old = datetime.now(timezone.utc) - timedelta(days=31)
    profile['art_checked'][PHOTO]['at'] = old.isoformat()
    artist_profile._save_profile(tmp_path, 'Drake', profile)
    assert (
        artist_art_sharpen.sharpen_one(tmp_path, 'Drake', PHOTO)
        == artist_art_sharpen.KEPT
    )


def test_a_picture_changed_since_the_look_is_looked_at_again(
    monkeypatch, tmp_path
):
    _Web(monkeypatch)
    path = _saved(tmp_path, 'Drake', PHOTO, (640, 640))
    artist_art_sharpen.sharpen_one(tmp_path, 'Drake', PHOTO)
    stamp = path.stat().st_mtime + 5
    os.utime(path, (stamp, stamp))
    assert (
        artist_art_sharpen.sharpen_one(tmp_path, 'Drake', PHOTO)
        == artist_art_sharpen.KEPT
    )


def test_a_picture_replaced_while_the_services_answer_is_kept(
    monkeypatch, tmp_path
):
    web = _Web(
        monkeypatch,
        sizes={'https://apple/photo.jpg': (1825, 1825)},
        apple={'photo': _apple('https://apple/photo.jpg', 1825, 1825)},
    )
    path = _saved(tmp_path, 'Drake', PHOTO, (640, 640))
    real_fetch = web.fetch

    def fetch_while_the_user_uploads(source, url):
        path.write_bytes(_png(800, 800))
        stamp = path.stat().st_mtime + 5
        os.utime(path, (stamp, stamp))
        return real_fetch(source, url)

    monkeypatch.setattr(
        artist_art_sources, 'fetch_picture', fetch_while_the_user_uploads
    )
    outcome = artist_art_sharpen.sharpen_one(tmp_path, 'Drake', PHOTO)
    assert outcome == artist_art_sharpen.SKIPPED
    assert _size_on_disk(tmp_path, 'Drake', PHOTO) == (800, 800)


def test_the_pass_covers_only_the_kinds_asked_for(monkeypatch, tmp_path):
    _Web(
        monkeypatch,
        sizes={
            'https://apple/photo.jpg': (1825, 1825),
            'https://spotify/banner': (2660, 1140),
        },
        apple={'photo': _apple('https://apple/photo.jpg', 1825, 1825)},
        spotify_banner='https://spotify/banner',
    )
    _saved(tmp_path, 'Drake', PHOTO, (640, 640))
    _saved(tmp_path, 'Drake', BANNER, (600, 600))
    counts = artist_art_sharpen.sharpen_all(tmp_path, (PHOTO,), pause=0)
    assert counts[artist_art_sharpen.REPLACED] == 1
    assert _size_on_disk(tmp_path, 'Drake', PHOTO) == (1825, 1825)
    # The banner file ends in '.banner.jpg': not taken for a photo.
    assert _size_on_disk(tmp_path, 'Drake', BANNER) == (600, 600)


def test_a_picture_without_a_profile_is_skipped(monkeypatch, tmp_path):
    web = _Web(monkeypatch)
    artist_profile._write_image(tmp_path, 'Ghost', PHOTO, _png(300, 300))
    counts = artist_art_sharpen.sharpen_all(tmp_path, (PHOTO,), pause=0)
    assert counts == {
        artist_art_sharpen.REPLACED: 0,
        artist_art_sharpen.KEPT: 0,
        artist_art_sharpen.SKIPPED: 1,
    }
    assert web.downloads == []


def test_the_pass_stops_when_asked(monkeypatch, tmp_path):
    _Web(monkeypatch)
    _saved(tmp_path, 'A', PHOTO, (640, 640))
    _saved(tmp_path, 'B', PHOTO, (640, 640))
    counts = artist_art_sharpen.sharpen_all(
        tmp_path, (PHOTO,), should_stop=lambda: True, pause=0
    )
    assert sum(counts.values()) == 0


def test_the_loop_does_nothing_in_library_only_mode(monkeypatch, tmp_path):
    ran = []
    monkeypatch.setattr(artist_art_sharpen, 'FIRST_RUN_DELAY', 0)
    monkeypatch.setattr(
        artist_art_sharpen, 'sharpen_all', lambda *a, **k: ran.append(a)
    )

    async def one_round():
        task = asyncio.create_task(
            artist_art_sharpen.sharpen_loop(
                lambda: tmp_path,
                {'library_only': True},
                lambda settings: (PHOTO,),
            )
        )
        await asyncio.sleep(0.05)
        task.cancel()

    asyncio.run(one_round())
    assert ran == []


# ── the picker asks YouTube Music for its largest copy ─────────────────


def test_a_picked_youtube_picture_is_saved_at_its_largest(
    monkeypatch, tmp_path
):
    _Web(monkeypatch, sizes={YT_BIG: (2400, 2400)})
    artist_profile.fetch_and_save_image(
        tmp_path, 'Drake', PHOTO, YT, source='youtube'
    )
    assert _size_on_disk(tmp_path, 'Drake', PHOTO) == (2400, 2400)
    # Still named by the address the picker offered, so it stays marked.
    profile = artist_profile.load_profile(tmp_path, 'Drake')
    assert profile['current_cover'] == '/abc=w1200-h1200-l90-rj'


# ── blank pictures ──────────────────────────────────────────────────────


def _blank(width, height):
    return _png(width, height)[:33]


def test_a_blank_banner_never_wins(monkeypatch):
    web = _Web(
        monkeypatch,
        sizes={YT_SMALL: (200, 112), YT_BIG: (3000, 1687)},
        spotify_banner='https://spotify/banner',
        youtube=YT,
    )
    real_fetch = web.fetch

    def fetch(source, url):
        if url == 'https://spotify/banner':
            # Drake's Spotify header: 2660 x 1140, all black, 5.5 KB.
            return artist_art_sources.Picture(
                source, url, _blank(2660, 1140), 2660, 1140
            )
        return real_fetch(source, url)

    monkeypatch.setattr(artist_art_sources, 'fetch_picture', fetch)
    picture = artist_art_sources.best_picture(BANNER, IDS)
    assert picture.source == 'youtube'


def test_a_saved_blank_banner_is_replaced(monkeypatch, tmp_path):
    _Web(
        monkeypatch,
        sizes={YT_SMALL: (200, 112), YT_BIG: (3000, 1687)},
        youtube=YT,
    )
    artist_profile.save_image(
        tmp_path, 'Drake', BANNER, _blank(2660, 1140), source='spotify'
    )
    profile = artist_profile.load_profile(tmp_path, 'Drake')
    profile['platforms_id'] = {**profile['platforms_id'], **IDS}
    artist_profile._save_profile(tmp_path, 'Drake', profile)
    outcome = artist_art_sharpen.sharpen_one(tmp_path, 'Drake', BANNER)
    assert outcome == artist_art_sharpen.REPLACED
    assert _size_on_disk(tmp_path, 'Drake', BANNER) == (3000, 1687)


def test_a_picture_picked_by_hand_is_never_touched(monkeypatch, tmp_path):
    web = _Web(monkeypatch, sizes={YT_BIG: (640, 640)})
    artist_profile.fetch_and_save_image(
        tmp_path, 'Drake', PHOTO, YT, source='youtube'
    )
    profile = artist_profile.load_profile(tmp_path, 'Drake')
    profile['platforms_id'] = {**profile['platforms_id'], **IDS}
    artist_profile._save_profile(tmp_path, 'Drake', profile)
    asked = len(web.downloads)
    outcome = artist_art_sharpen.sharpen_one(tmp_path, 'Drake', PHOTO)
    assert outcome == artist_art_sharpen.SKIPPED
    assert len(web.downloads) == asked


def test_removing_a_picked_picture_forgets_it_was_picked(tmp_path):
    artist_profile.save_image(tmp_path, 'Drake', PHOTO, _png(640, 640))
    artist_profile.set_picked(tmp_path, 'Drake', PHOTO, True)
    artist_profile.delete_image(tmp_path, 'Drake', PHOTO)
    assert not artist_profile.load_profile(tmp_path, 'Drake')['art_picked']


def test_the_pass_tells_how_far_it_got(monkeypatch, tmp_path):
    _Web(monkeypatch)
    _saved(tmp_path, 'A', PHOTO, (640, 640))
    _saved(tmp_path, 'B', PHOTO, (640, 640))
    told = []
    artist_art_sharpen.sharpen_all(
        tmp_path,
        (PHOTO,),
        pause=0,
        on_progress=lambda done, total, counts: told.append((done, total)),
    )
    assert told == [(0, 2), (1, 2), (2, 2)]


def test_a_kind_switched_off_is_left_alone(monkeypatch, tmp_path):
    web = _Web(monkeypatch)
    _saved(tmp_path, 'A', PHOTO, (640, 640))
    counts = artist_art_sharpen.sharpen_all(
        tmp_path, (PHOTO,), pause=0, still_wanted=lambda kind: False
    )
    assert sum(counts.values()) == 0
    assert web.downloads == []


def test_stop_ends_a_running_pass_and_says_so(monkeypatch, tmp_path):
    _Web(monkeypatch)
    _saved(tmp_path, 'A', PHOTO, (640, 640))
    _saved(tmp_path, 'B', PHOTO, (640, 640))

    def spawn(coro, name):
        artist_art_sharpen.stop()
        asyncio.run(coro)

    monkeypatch.setattr(artist_art_sharpen, '_run', None)
    artist_art_sharpen.start_pass(tmp_path, (PHOTO,), spawn)
    run = artist_art_sharpen.run_report()
    assert run['active'] is False
    assert run['stopped'] == 'asked'
    assert run['total'] == 2
    assert run['done'] == 0


def test_the_pass_steps_aside_when_asked(monkeypatch, tmp_path):
    _Web(monkeypatch)
    _saved(tmp_path, 'A', PHOTO, (640, 640))
    monkeypatch.setattr(artist_art_sharpen, '_run', None)
    artist_art_sharpen.start_pass(
        tmp_path,
        (PHOTO,),
        lambda coro, name: asyncio.run(coro),
        step_aside=lambda: True,
    )
    assert artist_art_sharpen.run_report()['stopped'] == 'step_aside'
