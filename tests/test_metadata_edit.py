import base64
import shutil
import subprocess
from pathlib import Path

import pytest
from mutagen import File as MutagenFile
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1, TXXX

from downtify.library.metadata import read_audio_metadata
from downtify.tagging.metadata_edit import edit_file, validate_changes


def test_validation():
    assert validate_changes({'title': '  Name  ', 'track_number': None}) == {
        'title': 'Name',
        'track_number': None,
    }
    for changes in (
        {},
        {'unknown': 'x'},
        {'track_number': True},
        {'explicit': 'yes'},
    ):
        with pytest.raises(ValueError, match='.+'):
            validate_changes(changes)


def test_edit_preserves_other_tags_and_clears_artist_override(tmp_path: Path):
    path = tmp_path / 'track.mp3'
    if not shutil.which('ffmpeg'):
        pytest.skip('ffmpeg required')
    subprocess.run(
        [
            'ffmpeg',
            '-v',
            'error',
            '-f',
            'lavfi',
            '-i',
            'anullsrc=r=44100:cl=mono',
            '-t',
            '0.1',
            str(path),
        ],
        check=True,
    )
    tags = ID3(path)
    tags.add(TIT2(encoding=3, text=['Old']))
    tags.add(TPE1(encoding=3, text=['Old artist']))
    tags.add(TALB(encoding=3, text=['Album']))
    tags.add(TXXX(encoding=3, desc='ARTISTS', text=['Stale artist']))
    tags.add(APIC(encoding=3, mime='image/jpeg', type=3, data=b'image'))
    tags.save(path)
    edit_file(
        path,
        validate_changes({
            'title': 'New',
            'artist': 'New artist',
            'explicit': True,
        }),
    )
    metadata = read_audio_metadata(path)
    assert metadata['title'] == 'New'
    assert metadata['artist'] == 'New artist'
    assert metadata['artists'] == ['New artist']
    assert metadata['album'] == 'Album'
    assert metadata['explicit'] is True
    assert ID3(path).getall('APIC')[0].data == b'image'


def _vorbis_codec(fmt: str) -> list[str]:
    if fmt != 'ogg':
        return ['-c:a', {'flac': 'flac', 'opus': 'libopus'}[fmt]]
    encoders = subprocess.run(
        ['ffmpeg', '-hide_banner', '-encoders'],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    if ' libvorbis ' in encoders:
        return ['-c:a', 'libvorbis']
    # FFmpeg's own encoder: experimental and stereo only, but it writes a
    # valid Ogg Vorbis file.
    return ['-c:a', 'vorbis', '-strict', '-2', '-ac', '2']


def _vorbis_file(path: Path, **extra: list[str]) -> Path:
    """A short FLAC, Ogg or Opus file with a cover and a few tags."""

    if not shutil.which('ffmpeg'):
        pytest.skip('ffmpeg required')
    subprocess.run(
        [
            'ffmpeg',
            '-v',
            'error',
            '-f',
            'lavfi',
            '-i',
            'anullsrc=r=48000:cl=mono',
            '-t',
            '0.1',
            *_vorbis_codec(path.suffix.lstrip('.')),
            str(path),
        ],
        check=True,
    )
    audio = MutagenFile(path)
    tags = {
        'title': ['Title'],
        'artist': ['Old artist'],
        'album': ['Album'],
        'lyrics': ['A line'],
        **extra,
    }
    for key, value in tags.items():
        audio[key] = value
    picture = Picture()
    picture.type = 3
    picture.mime = 'image/jpeg'
    picture.data = b'image'
    if isinstance(audio, FLAC):
        audio.add_picture(picture)
    else:
        audio['metadata_block_picture'] = [
            base64.b64encode(picture.write()).decode('ascii')
        ]
    audio.save()
    return path


def _raw_tags(path: Path) -> dict[str, list]:
    audio = MutagenFile(path)
    pictures = [picture.data for picture in getattr(audio, 'pictures', [])]
    return {**audio.tags.as_dict(), 'pictures': pictures}


@pytest.mark.parametrize('fmt', ['flac', 'ogg', 'opus'])
@pytest.mark.parametrize(
    ('changes', 'written'),
    [
        ({'artist': 'New artist'}, {'artist': ['New artist']}),
        ({'explicit': True}, {'itunesadvisory': ['1']}),
        ({'compilation': True}, {'compilation': ['1']}),
    ],
    ids=['artist', 'explicit', 'compilation'],
)
def test_edit_sets_a_field_of_a_vorbis_comment_file(
    tmp_path: Path, fmt, changes, written
):
    path = _vorbis_file(tmp_path / f'track.{fmt}')
    before = _raw_tags(path)

    edit_file(path, validate_changes(changes))

    metadata = read_audio_metadata(path)
    assert {field: metadata[field] for field in changes} == changes
    assert _raw_tags(path) == {**before, **written}


@pytest.mark.parametrize('fmt', ['flac', 'ogg', 'opus'])
def test_edit_replaces_what_a_vorbis_comment_file_already_had(
    tmp_path: Path, fmt
):
    path = _vorbis_file(
        tmp_path / f'track.{fmt}',
        artists=['Stale artist', 'Another'],
        itunesadvisory=['1'],
        compilation=['1'],
    )
    expected = _raw_tags(path)
    # The multi-artist tag would win over the new artist when read.
    del expected['artists'], expected['itunesadvisory']
    expected |= {'artist': ['New artist'], 'compilation': ['0']}

    edit_file(
        path,
        validate_changes({
            'artist': 'New artist',
            'explicit': None,
            'compilation': False,
        }),
    )

    metadata = read_audio_metadata(path)
    assert metadata['artists'] == ['New artist']
    assert metadata['explicit'] is False
    assert metadata['compilation'] is False
    assert _raw_tags(path) == expected
