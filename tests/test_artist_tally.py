"""Counting the library's artists for the Monitor page's suggestions
(``downtify.monitor.artist_tally``)."""

import json
import threading

import pytest

from downtify.monitor.artist_tally import (
    ArtistTallyStore,
    filed_under,
    match_key,
    tally_artists,
)
from downtify.monitor.core import (
    KIND_ARTIST,
    PlaylistMonitorDB,
    artist_watch_files,
)


def song(lead, *guests, album='', file='', owner=None, **kw):
    """A library listing row by *lead*, with *guests*."""

    return {
        'file': file or f'{lead}/{album}/{id(object())}.mp3',
        'title': 'Song',
        'artist': '; '.join([lead, *guests]),
        'artists': [lead, *guests],
        'album_artist': lead if owner is None else owner,
        'album': album,
        **kw,
    }


def tally(*songs):
    return {
        row['name']: (
            row['track_count'],
            row['guest_count'],
            row['album_count'],
        )
        for row in tally_artists(songs)
    }


# ── One artist, several spellings ───────────────────────────────────────


@pytest.mark.parametrize(
    ('one', 'other'),
    [
        ('Beyoncé', 'Beyonce'),
        ('Simon & Garfunkel', 'Simon and Garfunkel'),
        ('Henrique & Juliano', 'Henrique e Juliano'),
        ('Wisin & Yandel', 'Wisin y Yandel'),
        ('Florence + the Machine', 'Florence and The Machine'),
        ("Guns N' Roses", 'Guns N’ Roses'),
        ('JAY-Z', 'Jay Z'),
        ('A$AP Rocky', 'ASAP Rocky'),
        ('P!nk', 'Pink'),
        ('The Black Keys', 'Black Keys'),
        ('AC/DC', 'ACDC'),
        ('MØ', 'mo'),
        ('ＹＯＡＳＯＢＩ', 'YOASOBI'),
        ('Panic! At the Disco', 'Panic at the Disco'),
    ],
)
def test_spellings_of_one_artist_match(one, other):
    assert match_key(one)
    assert match_key(one) == match_key(other)


@pytest.mark.parametrize(
    ('one', 'other'),
    [
        # Vowel signs and voicing marks are letters, not decoration.
        ('किशोर', 'कशर'),
        ('ガガ', 'カカ'),
        ('Drake', 'Drake White'),
        ('Earth', 'Earth, Wind & Fire'),
        ('Simon', 'Simon & Garfunkel'),
        ('E-40', 'Four-40'),
    ],
)
def test_different_artists_do_not_match(one, other):
    assert match_key(one) != match_key(other)


@pytest.mark.parametrize(
    'name',
    ['अरिजीत सिंह', '宇多田ヒカル', '방탄소년단', '!!!', 'The The', 'And', 'E'],
)
def test_no_name_is_reduced_to_nothing(name):
    assert match_key(name)


@pytest.mark.parametrize('name', ['', None, '   '])
def test_no_name_no_key(name):
    assert not match_key(name)


# ── Counting ────────────────────────────────────────────────────────────


def test_a_song_counts_for_everyone_on_it():
    assert tally(
        song('Pritam', 'Arijit Singh', album='A'),
        song('Pritam', 'Arijit Singh', 'Shreya Ghoshal', album='B'),
        song('Arijit Singh', album='C'),
        song('Vishal-Shekhar', 'Shreya Ghoshal'),
    ) == {
        'Pritam': (2, 0, 2),
        'Arijit Singh': (3, 2, 1),
        # Never the main artist, but on songs of two different ones.
        'Shreya Ghoshal': (2, 2, 0),
        'Vishal-Shekhar': (1, 0, 0),
    }


def test_someone_named_twice_on_a_song_counts_once():
    assert tally(song('Beyoncé', 'Beyonce', 'BEYONCÉ')) == {
        'Beyoncé': (1, 0, 0)
    }


def test_spellings_are_added_up_under_the_most_used_one():
    assert tally(
        song('Beyonce', album='Lemonade'),
        song('Beyoncé', album='Lemonade'),
        song('Beyoncé', album='4'),
    ) == {'Beyoncé': (3, 0, 2)}


def test_a_guest_of_one_act_only_is_not_an_artist_to_follow():
    """A band's members can be credited one by one on the band's songs."""

    assert tally(
        song('Daft Punk', 'Thomas Bangalter', 'Guy-Manuel'),
        song('Daft Punk', 'Thomas Bangalter', 'Guy-Manuel'),
    ) == {'Daft Punk': (2, 0, 0)}


def test_half_a_duo_is_not_an_artist_even_on_others_songs():
    duo = 'Henrique & Juliano'
    assert tally(
        song(duo, 'Henrique', 'Juliano'),
        song('Marília Mendonça', 'Henrique', 'Juliano'),
    ) == {duo: (1, 0, 0), 'Marília Mendonça': (1, 0, 0)}


def test_a_joint_album_counts_for_each_of_its_artists():
    songs = [song('Drake', album='Views') for _ in range(3)]
    songs += [song('21 Savage', album='Issa')]
    songs += [
        song('Drake', '21 Savage', owner='Drake & 21 Savage', album='Her Loss')
        for _ in range(2)
    ]
    # The tag may hold the joint name only.
    songs += [song('Drake & 21 Savage', album='Her Loss')]
    assert tally(*songs) == {
        'Drake': (6, 0, 2),
        '21 Savage': (4, 0, 2),
    }


def test_a_list_of_credits_is_no_band_and_hides_no_singer():
    """Soundtracks are filed under everyone who worked on them, someone
    seen nowhere else included."""

    everyone = 'Pritam, Arijit Singh, Newcomer'
    counted = tally(
        *[song('Pritam', 'Arijit Singh') for _ in range(3)],
        *[song('Mithoon', 'Arijit Singh') for _ in range(2)],
        song(everyone, album='Film'),
        song(everyone, 'Pritam', 'Arijit Singh', album='Film'),
    )
    assert counted == {
        'Arijit Singh': (7, 5, 1),
        'Pritam': (5, 0, 1),
        'Newcomer': (2, 0, 1),
        'Mithoon': (2, 0, 0),
    }


def test_a_part_of_a_joint_credit_with_no_name_is_nobody():
    counted = tally(
        song('Drake'),
        song('Drake'),
        song('Future'),
        song('Drake, ???, Future'),
    )
    assert counted == {'Drake': (3, 0, 0), 'Future': (2, 0, 0)}


def test_a_busy_guest_stays_beside_an_act_that_names_them():
    """One joint credit too big to be taken apart doesn't make a singer
    with many other songs a member of it."""

    act = 'Unknown Duo & Arijit Singh'
    counted = tally(
        *[song(act, 'Arijit Singh') for _ in range(4)],
        *[song('Pritam', 'Arijit Singh') for _ in range(3)],
        *[song('Mithoon', 'Arijit Singh') for _ in range(3)],
    )
    assert counted['Arijit Singh'] == (10, 10, 0)


def test_a_real_act_with_a_joined_name_stays_one_artist():
    act = 'Earth, Wind & Fire'
    assert tally(song(act), song(act), song('Fire')) == {
        act: (2, 0, 0),
        'Fire': (1, 0, 0),
    }
    # Its names exist on their own, but the act is the bigger one.
    duo = 'Jorge & Mateus'
    assert tally(
        *[song(duo) for _ in range(5)], song('Jorge'), song('Mateus')
    ) == {duo: (5, 0, 0), 'Jorge': (1, 0, 0), 'Mateus': (1, 0, 0)}


def test_a_compilation_song_belongs_to_its_own_artist():
    row = song(
        'Queen', owner='Various Artists', album='Hits', compilation=True
    )
    assert tally(row) == {'Queen': (1, 0, 0)}


def test_songs_without_an_artist_are_left_out():
    assert tally({'file': 'x.mp3'}, song('')) == {}


# ── The artist a watch's downloads are filed under ──────────────────────


def test_a_watch_whose_songs_are_filed_under_another_name():
    rows = [
        song('Kanye West', file=f'k/{n}.mp3', album='Graduation')
        for n in range(4)
    ]
    files = {5: ['k/0.mp3', 'k/1.mp3', 'k\\2.mp3']}
    assert filed_under(rows, {5: 'Ye'}, files) == {5: match_key('Kanye West')}


def test_a_watched_guest_does_not_hide_whom_they_sing_for():
    rows = [song('Pritam', 'Arijit Singh', file=f'{n}.mp3') for n in range(5)]
    files = {1: [f'{n}.mp3' for n in range(5)]}
    assert filed_under(rows, {1: 'Arijit Singh'}, files) == {}


@pytest.mark.parametrize(
    'leads', [['A', 'A'], ['A', 'A', 'A', 'B', 'B'], ['A', 'B', 'C', 'D']]
)
def test_too_few_or_mixed_songs_say_nothing(leads):
    rows = [song(lead, file=f'{n}.mp3') for n, lead in enumerate(leads)]
    files = {1: [row['file'] for row in rows]}
    assert filed_under(rows, {1: 'Watched'}, files) == {}


def test_files_of_artist_watches_only(backend_db):
    db = PlaylistMonitorDB(backend_db)
    artist = db.add_playlist('UC1', 'Ye', 'https://x/1', 60, kind=KIND_ARTIST)
    playlist = db.add_playlist('p1', 'Mix', 'https://x/2', 60)
    db.mark_track_downloaded(artist.id, 't1', 'k/1.mp3')
    db.mark_track_downloaded(artist.id, 't2', None)
    db.mark_track_downloaded(playlist.id, 't3', 'k/3.mp3')
    assert artist_watch_files(db) == {artist.id: ['k/1.mp3']}


# ── Keeping the count ───────────────────────────────────────────────────


class Clock:
    """Stands in for the timer: holds the runs until told."""

    def __init__(self):
        self.waiting = []

    def start(self, delay, run):
        self.waiting.append((delay, run))
        return self

    def cancel(self):
        self.waiting.clear()

    def tick(self):
        _delay, run = self.waiting.pop(0)
        run()


def store(tmp_path, answers, clock=None, name='tally.json'):
    calls = iter(answers)
    kept = ArtistTallyStore(start_timer=(clock or Clock()).start)
    kept.configure(tmp_path / name, lambda: next(calls))
    return kept


def test_the_count_is_made_once_then_kept(tmp_path):
    kept = store(tmp_path, [{'artists': [1], 'filed_under': {}}])
    assert kept.get()['artists'] == [1]
    assert kept.get()['artists'] == [1]


def test_a_library_change_counts_again_in_the_background(tmp_path):
    clock = Clock()
    kept = store(tmp_path, [{'artists': [1]}, {'artists': [2]}], clock)
    assert kept.get()['artists'] == [1]
    for _ in range(50):
        kept.library_changed()
    # One run waits, however many files came in; the old count is served.
    assert len(clock.waiting) == 1
    assert kept.get()['artists'] == [1]
    clock.tick()
    assert kept.get()['artists'] == [2]


def test_a_change_during_a_count_is_picked_up_by_the_next(tmp_path):
    clock = Clock()
    kept = ArtistTallyStore(start_timer=clock.start)
    kept.configure(
        tmp_path / 't.json',
        lambda: kept.library_changed() or {'artists': []},
    )
    clock.tick()
    assert len(clock.waiting) == 1


def test_a_restart_serves_the_last_count_at_once(tmp_path):
    store(tmp_path, [{'artists': [1], 'filed_under': {'5': 'ye'}}]).get()
    again = store(tmp_path, [])
    assert again.get()['artists'] == [1]
    assert again.get()['filed_under'] == {'5': 'ye'}


@pytest.mark.parametrize(
    'text', ['', '{', '[]', '{"version": 0, "artists": [9]}', '{"version": 1}']
)
def test_a_file_that_cannot_be_used_means_a_new_count(tmp_path, text):
    (tmp_path / 'tally.json').write_text(text, 'utf-8')
    kept = store(tmp_path, [{'artists': [1], 'filed_under': {}}])
    assert kept.get()['artists'] == [1]


def test_a_failed_count_keeps_the_last_one(tmp_path):
    clock = Clock()
    kept = store(tmp_path, [{'artists': [1]}], clock)
    kept.get()
    clock.tick()  # nothing left to answer: raises inside
    assert kept.get()['artists'] == [1]


def test_requests_that_arrive_together_share_one_count(tmp_path):
    counted = []
    release = threading.Event()

    def work_out():
        counted.append(1)
        release.wait(5)
        return {'artists': [1]}

    kept = ArtistTallyStore(start_timer=Clock().start)
    kept.configure(tmp_path / 't.json', work_out)
    threads = [threading.Thread(target=kept.get) for _ in range(4)]
    for thread in threads:
        thread.start()
    release.set()
    for thread in threads:
        thread.join(5)
    assert counted == [1]


def test_nothing_happens_before_the_app_started():
    kept = ArtistTallyStore(start_timer=lambda *a: pytest.fail('no timer'))
    kept.library_changed()
    assert kept.get() == {'artists': [], 'filed_under': {}}


def test_stopping_forgets_the_waiting_run(tmp_path):
    clock = Clock()
    kept = store(tmp_path, [], clock)
    kept.stop()
    assert clock.waiting == []
    kept.library_changed()
    assert clock.waiting == []


def test_the_file_is_plain_json(tmp_path):
    store(tmp_path, [{'artists': [], 'filed_under': {}}]).get()
    assert json.loads((tmp_path / 'tally.json').read_text('utf-8')) == {
        'version': 1,
        'artists': [],
        'filed_under': {},
    }
