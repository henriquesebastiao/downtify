import pytest

from downtify.sources import quality_ladder as ql


def row(name, bitrate, score=5, vbr=False):
    return {
        'filename': f'Artist\\Album\\{name}',
        'bitRate': bitrate,
        'isVariableBitRate': vbr,
        'match_score': score,
        'username': 'peer',
    }


def ladder(**changes):
    raw = dict(ql.DEFAULT_LADDER)
    raw.update(changes)
    return ql.normalize_ladder(raw)


def test_classify_mp3_bands():
    lad = ladder()
    assert ql.classify(row('a.mp3', 320), lad) == 'high'
    assert ql.classify(row('a.mp3', 256), lad) == 'mid'
    assert ql.classify(row('a.mp3', 192), lad) == 'low'
    assert ql.classify(row('a.mp3', 128), lad) == 'poor'
    assert ql.classify(row('a.mp3', 64), lad) == 'trash'
    assert ql.classify(row('a.mp3', 0), lad) == 'unknown'


def test_classify_opus_factor():
    lad = ladder()
    assert ql.classify(row('a.opus', 160), lad) == 'mid'
    assert ql.classify(row('a.opus', 130), lad) == 'low'


def test_classify_vbr_mp3_v0_is_high():
    assert ql.classify(row('a.mp3', 256, vbr=True), ladder()) == 'high'


def test_classify_lossless():
    lad = ladder(formats=['mp3', 'm4a', 'flac', 'wav'])
    assert ql.classify(row('a.flac', 0), lad) == 'lossless'
    assert ql.classify(row('a.m4a', 900), lad) == 'lossless'
    assert ql.classify(row('a.wav', 1411), lad) == 'lossless'


def test_classify_format_override():
    lad = ladder(format_overrides={'m4a': {'high': 256}})
    assert ql.classify(row('a.m4a', 256), lad) == 'high'
    assert ql.classify(row('a.mp3', 256), lad) == 'mid'


def test_classify_unlisted_format_none():
    assert ql.classify(row('a.ogg', 320), ladder(formats=['mp3'])) is None


def test_steps_split_by_lines():
    assert ql.steps(ladder()) == {
        'normal': ['high', 'mid'],
        'last_resort': ['low'],
        'backup': ['poor'],
    }


def test_unknown_accepted_as_line():
    lad = ladder(harder_after='unknown', youtube_after='unknown')
    assert lad['harder_after'] == 'unknown'
    assert ql.steps(lad)['normal'] == ['high', 'mid', 'low', 'poor']


def _pool():
    return [
        row('a.m4a', 320, 9),
        row('b.mp3', 256, 10),
        row('c.mp3', 320, 8),
    ]


def _names(rows):
    return [(r['filename'].split('\\')[-1]) for r in rows]


def test_order_quality_first():
    lad = ladder(formats=['mp3', 'm4a'])
    out = ql.order_for_step(_pool(), lad, 'normal', frozenset())
    assert _names(out) == ['c.mp3', 'a.m4a', 'b.mp3']


def test_order_format_first():
    lad = ladder(formats=['mp3', 'm4a'], order='format')
    out = ql.order_for_step(_pool(), lad, 'normal', frozenset())
    assert _names(out) == ['c.mp3', 'b.mp3', 'a.m4a']


def test_order_within_band_match_first():
    lad = ladder()
    pool = [row('a.mp3', 320, 7), row('b.mp3', 320, 9)]
    out = ql.order_for_step(pool, lad, 'normal', frozenset())
    assert _names(out) == ['b.mp3', 'a.mp3']
    lad = ladder(prefer_bitrate=True)
    pool = [row('a.mp3', 300, 9), row('b.mp3', 320, 7)]
    out = ql.order_for_step(pool, lad, 'normal', frozenset())
    assert _names(out) == ['b.mp3', 'a.mp3']


def test_order_skips_global_avoid():
    pool = [row('a.ogg', 320), row('b.mp3', 320)]
    out = ql.order_for_step(
        pool, ladder(), 'normal', frozenset({'ogg', 'oga'})
    )
    assert _names(out) == ['b.mp3']


def test_normalize_rejects_empty_ladder():
    with pytest.raises(ValueError, match='at least one'):
        ladder(bands={b: False for b in ql.BANDS})
    with pytest.raises(ValueError, match='at least one'):
        ladder(formats=[])


def test_normalize_clamps_lines():
    lad = ladder(harder_after='low', youtube_after='high')
    assert lad['youtube_after'] == 'low'


def test_normalize_garbage_gives_defaults():
    assert ql.normalize_ladder(None)['formats'] == [
        'mp3',
        'm4a',
        'ogg',
        'opus',
    ]


def test_best_band_seen():
    pool = [row('a.mp3', 128), row('b.mp3', 64)]
    assert ql.best_band_seen(pool, ladder()) == 'poor'
    assert ql.best_band_seen([], ladder()) is None
