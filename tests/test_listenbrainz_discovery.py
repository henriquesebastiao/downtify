"""ListenBrainz playlists as watches, and the songs that leave them."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from downtify.metadata import listenbrainz_playlists as lbp
from downtify.monitor import core as monitor
from downtify.monitor import discovery_rotation as rotation
from downtify.monitor.discovery_rotation import SongFacts, decide
from downtify.playlists.catalog import PlaylistCatalog
from downtify.services import discovery_cleanup
from downtify.services import state as app_state

USER_URL = (
    'https://listenbrainz.org/user/me/recommendations/#weekly-exploration'
)
USER_KEY = 'listenbrainz:weekly-exploration:me'
PLAYLIST_ID = '22c1d0ed-8ad1-4ad0-b9cd-06ee6bbfdd28'
PLAYLIST_URL = f'https://listenbrainz.org/playlist/{PLAYLIST_ID}/'

TRACK = {
    'album': 'Seeker',
    'creator': 'Carbon Based Lifeforms',
    'duration': 331000,
    'extension': {
        'https://musicbrainz.org/doc/jspf#track': {
            'additional_metadata': {
                'artists': [
                    {
                        'artist_credit_name': 'Carbon Based Lifeforms',
                        'join_phrase': '',
                    }
                ],
                'caa_id': 36023983670,
                'caa_release_mbid': '77e9b1b4-e332-4c9b-859c-d397582dd64a',
            },
        }
    },
    'identifier': [
        'https://musicbrainz.org/recording/22c7fa7f-2404-4103-8267-6a98b4b1f8ee'
    ],
    'title': 'Fauna',
}


# Links and reading


@pytest.mark.parametrize(
    ('url', 'parsed'),
    [
        (PLAYLIST_URL, ('playlist', PLAYLIST_ID)),
        (USER_URL, ('recommendations', 'weekly-exploration:me')),
        (
            'https://listenbrainz.org/user/me/recommendations/#daily-jams',
            ('recommendations', 'daily-jams:me'),
        ),
        ('https://listenbrainz.org/user/me/recommendations/', None),
        ('https://listenbrainz.org/user/me/recommendations/#nope', None),
        ('https://example.org/playlist/' + PLAYLIST_ID, None),
    ],
)
def test_links(url, parsed):
    assert lbp.parse_url(url) == parsed


def test_keys_split_back():
    assert lbp.split_key(USER_KEY) == ('weekly-exploration', 'me')
    assert lbp.split_key(lbp.playlist_key(PLAYLIST_ID)) == ('', PLAYLIST_ID)
    assert lbp.watch_name(USER_KEY) == 'Weekly Exploration (me)'


def test_a_track_is_a_musicbrainz_song():
    song = lbp.song_from_track(TRACK, with_cover=False)
    assert song == {
        'song_id': 'mb-22c7fa7f-2404-4103-8267-6a98b4b1f8ee',
        'name': 'Fauna',
        'artists': ['Carbon Based Lifeforms'],
        'album_name': 'Seeker',
        'cover_url': '',
        'duration': 331,
        'url': 'https://musicbrainz.org/recording/22c7fa7f-2404-4103-8267-6a98b4b1f8ee',
        'source': 'musicbrainz',
    }
    assert lbp.song_from_track({**TRACK, 'identifier': []}) is None
    assert lbp.song_from_track({**TRACK, 'title': ''}) is None


def _made_for(*rows: tuple[str, str, str]) -> dict[str, Any]:
    return {
        'playlists': [
            {
                'playlist': {
                    'title': title,
                    'date': date,
                    'identifier': f'https://listenbrainz.org/playlist/{pid}',
                    'extension': {
                        'https://musicbrainz.org/doc/jspf#playlist': {
                            'additional_metadata': {
                                'algorithm_metadata': {
                                    'source_patch': title
                                    .split(' for ')[0]
                                    .lower()
                                    .replace(' ', '-')
                                }
                            }
                        }
                    },
                }
            }
            for title, date, pid in rows
        ]
    }


def test_the_newest_of_the_kind_is_read(monkeypatch):
    old = '11111111-1111-1111-1111-111111111111'
    new = '22222222-2222-2222-2222-222222222222'
    jams = '33333333-3333-3333-3333-333333333333'
    answer = _made_for(
        ('Weekly Jams for me', '2026-12-07T00:00:00', jams),
        ('Weekly Exploration for me', '2026-11-30T00:00:00', old),
        ('Weekly Exploration for me', '2026-12-07T00:00:00', new),
    )
    monkeypatch.setattr(lbp, '_get', lambda path, token='', **kw: answer)

    assert lbp.latest_created_for('me', 'weekly-exploration') == new
    assert lbp.latest_created_for('me', 'weekly-jams') == jams
    with pytest.raises(lbp.ListenBrainzPlaylistError):
        lbp.latest_created_for('me', 'daily-jams')


def test_a_watch_reads_the_newest_playlist_under_one_name(monkeypatch):
    seen = []
    monkeypatch.setattr(
        lbp, 'latest_created_for', lambda user, kind, token='': 'pid-' + kind
    )

    def playlist(pid, token='', with_covers=True):
        seen.append(pid)
        return 'Weekly Exploration for me, week of 2026-12-07', ['song']

    monkeypatch.setattr(lbp, 'playlist_from_id', playlist)
    assert lbp.read_watch(USER_KEY) == ('', ['song'], 'pid-weekly-exploration')
    assert monitor.fetch_playlist_named('listenbrainz', USER_KEY) == (
        '',
        ['song'],
    )
    assert monitor.fetch_playlist('listenbrainz', USER_KEY)[0] == (
        'Weekly Exploration (me)'
    )


def test_monitor_knows_listenbrainz_links():
    assert monitor.watch_source(USER_URL) == monitor.SOURCE_LISTENBRAINZ
    assert monitor.parse_playlist_url(USER_URL) == (
        'listenbrainz',
        'weekly-exploration:me',
    )
    assert (
        monitor.playlist_watch_key('listenbrainz', 'weekly-exploration:me')
        == USER_KEY
    )
    assert monitor.playlist_watch_key('listenbrainz', USER_KEY) == USER_KEY
    assert not monitor.fetch_playlist_cover_url('listenbrainz', USER_KEY)


# What happens to songs that left


@pytest.mark.parametrize(
    ('mode', 'facts', 'verdict'),
    [
        ('keep', SongFacts(downloaded_here=True), 'keep'),
        ('unless_kept', SongFacts(downloaded_here=True), 'trash'),
        ('unless_kept', SongFacts(downloaded_here=False), 'keep'),
        ('unless_kept', SongFacts(downloaded_here=True, liked=True), 'keep'),
        (
            'unless_kept',
            SongFacts(downloaded_here=True, held_elsewhere=True),
            'keep',
        ),
        (
            'unless_kept',
            SongFacts(downloaded_here=True, navidrome={'starred': True}),
            'keep',
        ),
        (
            'unless_kept',
            SongFacts(downloaded_here=True, navidrome={'rating': 2}),
            'keep',
        ),
        (
            'unless_kept',
            SongFacts(downloaded_here=True, navidrome={'plays': 2}),
            'trash',
        ),
        (
            'unless_kept',
            SongFacts(downloaded_here=True, navidrome={'plays': 3}),
            'keep',
        ),
        (
            'unless_kept',
            SongFacts(downloaded_here=True, downtify_plays=3),
            'keep',
        ),
        (
            'unless_played',
            SongFacts(downloaded_here=True, navidrome={'plays': 1}),
            'keep',
        ),
        (
            'unless_played',
            SongFacts(downloaded_here=True, downtify_plays=1),
            'keep',
        ),
        ('unless_played', SongFacts(downloaded_here=True), 'trash'),
        (
            'unless_played',
            SongFacts(downloaded_here=True, navidrome=rotation.UNKNOWN),
            'wait',
        ),
    ],
)
def test_decide(mode, facts, verdict):
    assert decide(mode, facts)[0] == verdict


def test_options_default_to_keeping_everything(tmp_path):
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist(USER_KEY, 'Weekly Exploration (me)', USER_URL)

    assert db.discovery.options(watch.id) == {'mode': 'keep', 'weeks': 4}
    assert db.discovery.set_options(watch.id, mode='unless_played') == {
        'mode': 'unless_played',
        'weeks': 4,
    }
    assert db.discovery.set_options(watch.id, weeks=2)['mode'] == (
        'unless_played'
    )
    assert db.discovery.set_options(watch.id, mode='bogus', weeks=99) == {
        'mode': 'unless_played',
        'weeks': 2,
    }


def test_songs_leave_wait_their_weeks_and_can_come_back(tmp_path):
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist(USER_KEY, 'Weekly Exploration (me)', USER_URL)
    week1 = datetime(2026, 12, 7, tzinfo=timezone.utc)
    known = {'a': 'a.mp3', 'b': 'b.mp3', 'c': 'c.mp3'}

    assert db.discovery.note_check(watch.id, {'c'}, known, now=week1) == 2
    # Noted once: the next check doesn't move the date.
    assert (
        db.discovery.note_check(
            watch.id, {'c'}, known, now=week1 + timedelta(days=1)
        )
        == 0
    )
    assert db.discovery.due(watch.id, 4, now=week1 + timedelta(weeks=3)) == []
    due = db.discovery.due(watch.id, 4, now=week1 + timedelta(weeks=4))
    assert [row['track_id'] for row in due] == ['a', 'b']

    # 'b' is recommended again: no longer out.
    db.discovery.note_check(watch.id, {'b', 'c'}, known)
    due = db.discovery.due(watch.id, 4, now=week1 + timedelta(weeks=4))
    assert [row['track_id'] for row in due] == ['a']
    db.discovery.mark(watch.id, ['a'], rotation.STATE_TRASHED, 'not_kept')
    assert db.discovery.summary(watch.id) == {
        'out': 0,
        'kept': 0,
        'trashed': 1,
    }


# A whole check


class _Downloader:
    organize_by_artist = False
    organize_by_album = False
    overwrite_existing_files = False
    slskd_settings: dict = {}

    def __init__(self, root: Path) -> None:
        self.download_dir = root
        self.calls: list[str] = []

    def download(self, song: dict, _callback: Any, subdir: str = '') -> str:
        self.calls.append(song['song_id'])
        filename = f'{subdir}/{song["name"]}.mp3'
        path = self.download_dir / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'fixture')
        return filename

    @staticmethod
    def existing_filename_for(_song: dict, subdir: str = '') -> None:
        return None


def _song(n: int) -> dict[str, Any]:
    return {
        'song_id': f'mb-0000000{n}-0000-0000-0000-000000000000',
        'source': 'musicbrainz',
        'name': f'Song {n}',
        'artists': ['Someone'],
        'duration': 200,
    }


def test_a_new_week_replaces_the_playlist_and_notes_who_left(
    monkeypatch, tmp_path
):
    week = {'songs': [_song(1), _song(2)]}
    monkeypatch.setattr(
        lbp,
        'read_watch',
        lambda key, token='': ('', list(week['songs']), 'pid'),
    )
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist(
        USER_KEY, 'Weekly Exploration (me)', USER_URL, user_id=1
    )
    assert monitor.is_discovery_watch(watch)
    downloader = _Downloader(tmp_path / 'downloads')
    catalog = PlaylistCatalog(tmp_path / 'library.db')

    async def sweep() -> int:
        async def broadcast(_message: dict) -> None:
            pass

        current = db.get_playlist(watch.id)
        return await monitor.check_playlist(
            current,
            db,
            downloader,
            broadcast,
            asyncio.get_running_loop(),
            {'generate_m3u': False},
            monitor.LibraryStores(playlist_catalog=catalog),
        )

    assert asyncio.run(sweep()) == 2
    name = 'Weekly Exploration (me)'
    assert len(catalog.list_tracks(name)) == 2

    # Next week: song 2 stays recommended, song 1 leaves, song 3 is new.
    week['songs'] = [_song(2), _song(3)]
    assert asyncio.run(sweep()) == 1
    assert len(catalog.list_tracks(name)) == 2
    far = datetime.now(timezone.utc) + timedelta(weeks=5)
    assert [r['track_id'] for r in db.discovery.due(watch.id, 4, now=far)] == [
        _song(1)['song_id']
    ]

    # A week with nothing new still drops the songs that left.
    week['songs'] = [_song(3)]
    assert asyncio.run(sweep()) == 0
    assert len(catalog.list_tracks(name)) == 1
    # Each song was downloaded by this watch.
    assert db.discovery.downloaded_here(watch.id, _song(1)['song_id'])


# The cleanup


def _cleanup_setup(monkeypatch, tmp_path, mode='unless_kept'):
    db = monitor.PlaylistMonitorDB(tmp_path / 'monitor.db')
    watch = db.add_playlist(
        USER_KEY, 'Weekly Exploration (me)', USER_URL, user_id=1
    )
    db.discovery.set_options(watch.id, mode=mode, weeks=1)
    for n in range(1, 5):
        db.history.record_added(
            watch.id,
            f't{n}',
            f'song{n}.mp3',
            outcome='downloaded' if n != 4 else 'linked',
        )
    long_ago = datetime.now(timezone.utc) - timedelta(weeks=2)
    db.discovery.note_check(
        watch.id,
        set(),
        {f't{n}': f'song{n}.mp3' for n in range(1, 5)},
        now=long_ago,
    )
    monkeypatch.setattr(app_state.state, 'monitor_db', db)
    monkeypatch.setattr(app_state.state, 'likes', None)
    monkeypatch.setattr(app_state.state, 'play_history', None)
    monkeypatch.setattr(app_state.state, 'track_owners', None)
    monkeypatch.setattr(app_state.state, 'settings', {})
    monkeypatch.setattr(app_state, 'library_context', lambda: None)
    monkeypatch.setattr(
        discovery_cleanup,
        'list_entries_for_stored_paths',
        lambda _ctx, files: [
            {'file': f, 'title': f, 'artist': 'Someone'} for f in files
        ],
    )
    monkeypatch.setattr(
        discovery_cleanup, '_held_elsewhere', lambda _watch: {'song2.mp3'}
    )
    return db, db.get_playlist(watch.id)


def test_the_cleanup_trashes_only_songs_nobody_kept(monkeypatch, tmp_path):
    db, watch = _cleanup_setup(monkeypatch, tmp_path)
    listening = {'song1.mp3': {'plays': 0}, 'song3.mp3': {'starred': True}}
    monkeypatch.setattr(
        discovery_cleanup,
        '_navidrome_facts',
        lambda client, entry: listening.get(entry['file']),
    )

    plan = discovery_cleanup.plan_watch(watch)

    assert [f for _t, f, _r in plan['trash']] == ['song1.mp3']
    kept = {f: r for _t, f, r in plan['keep']}
    assert kept == {
        'song2.mp3': 'elsewhere',
        'song3.mp3': 'starred',
        'song4.mp3': 'not_downloaded_here',
    }


def test_the_cleanup_waits_when_navidrome_cant_say(monkeypatch, tmp_path):
    _db, watch = _cleanup_setup(monkeypatch, tmp_path, 'unless_played')
    monkeypatch.setattr(
        discovery_cleanup,
        '_navidrome_facts',
        lambda client, entry: rotation.UNKNOWN,
    )
    plan = discovery_cleanup.plan_watch(watch)
    assert {f for _t, f, _r in plan['wait']} == {'song1.mp3', 'song3.mp3'}
    assert plan['trash'] == []


def test_the_cleanup_trashes_through_the_music_trash_for_admins(
    monkeypatch, tmp_path
):
    db, watch = _cleanup_setup(monkeypatch, tmp_path)
    monkeypatch.setattr(
        discovery_cleanup, '_navidrome_facts', lambda client, entry: None
    )
    trashed = []

    async def trash(files, user_id):
        trashed.append((files, user_id))
        return files

    monkeypatch.setattr(discovery_cleanup, 'trash_ready', lambda: True)
    monkeypatch.setattr(discovery_cleanup, 'is_admin', lambda uid: False)
    done = asyncio.run(discovery_cleanup.run_watch(watch, trash))
    assert trashed == []
    assert done['waiting'] == 2

    monkeypatch.setattr(discovery_cleanup, 'is_admin', lambda uid: True)
    done = asyncio.run(discovery_cleanup.run_watch(watch, trash))
    assert trashed == [(['song1.mp3', 'song3.mp3'], 1)]
    assert done['trashed'] == 2
    assert db.discovery.summary(watch.id)['trashed'] == 2
    # Decided songs aren't looked at again.
    assert (
        asyncio.run(discovery_cleanup.run_watch(watch, trash))['trashed'] == 0
    )


def test_keep_mode_never_looks(monkeypatch, tmp_path):
    _db, watch = _cleanup_setup(monkeypatch, tmp_path, 'keep')
    plan = discovery_cleanup.plan_watch(watch)
    assert plan == {'trash': [], 'keep': [], 'wait': []}
