from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response

from downtify.discovery.mixes import TRACKS_PER_MIX, make_mixes
from downtify.player.play_history import play_row
from downtify.web.routes import mixes


def song(title, *, genre='Rock', extension='mp3'):
    return {
        'file': f'{title}.{extension}',
        'artist': 'Artist',
        'title': title,
        'genre': genre,
    }


def test_mixes_are_bounded_stable_and_prefer_flac():
    tracks = [song(f'Song {index}') for index in range(50)]
    tracks[0]['isrc'] = 'USABC2600001'
    tracks.append(dict(song('Song 0', extension='flac'), isrc='USABC2600001'))
    key = play_row(artist='Artist', title='Song 0')['track_key']
    today = date(2026, 12, 9)
    plays = {key: (9, '2026-12-01')}
    result = make_mixes(tracks, plays, today, 1)
    assert result == make_mixes(tracks, plays, today, 1)
    assert all(len(mix['tracks']) <= TRACKS_PER_MIX for mix in result)
    assert result[0]['tracks'][0]['file'] == 'Song 0.flac'
    assert all(
        track['file'] != 'Song 0.mp3'
        for mix in result
        for track in mix['tracks']
    )
    assert result[1]['kind'] == 'weekly'
    assert all(track['file'] != 'Song 0.flac' for track in result[1]['tracks'])
    assert make_mixes([], plays, today, 1) == []


def test_mix_endpoint_is_opt_in_and_scoped_to_account(monkeypatch):
    monkeypatch.setattr(mixes.deps, 'request_user_id', lambda request: 0)
    with pytest.raises(HTTPException) as error:
        mixes.mixes(None, Response())
    assert error.value.status_code == 401

    account = SimpleNamespace(id=42, visible=[song('Visible')])
    monkeypatch.setattr(
        mixes.deps, 'request_user_id', lambda request: request.id
    )
    monkeypatch.delenv('DOWNTIFY_LOCAL_MIXES', raising=False)
    assert mixes.mixes(account, Response()) == []

    def plays(user_id):
        assert user_id == 42
        return {
            play_row(artist='Artist', title='Hidden')['track_key']: (9, '')
        }

    monkeypatch.setattr(
        mixes.access, 'entries_for_request', lambda req: req.visible
    )
    monkeypatch.setattr(
        mixes.state, 'play_history', SimpleNamespace(song_plays=plays)
    )
    monkeypatch.setenv('DOWNTIFY_LOCAL_MIXES', 'true')
    response = Response()
    result = mixes.mixes(account, response)
    assert response.headers['Cache-Control'] == 'private, no-store'
    assert {track['file'] for mix in result for track in mix['tracks']} == {
        'Visible.mp3'
    }


def test_weekly_mix_prefers_familiar_artists_with_unplayed_tracks():
    tracks = [song('Played'), song('Unplayed by familiar artist')]
    for index in range(40):
        tracks.append(dict(song(f'Unplayed {index}'), artist='Other'))
    key = play_row(artist='Artist', title='Played')['track_key']
    result = make_mixes(tracks, {key: (1, '')}, date(2026, 12, 9), 1)
    assert result[1]['kind'] == 'weekly'
    assert result[1]['tracks'][0]['title'] == 'Unplayed by familiar artist'
