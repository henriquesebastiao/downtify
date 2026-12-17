import pytest
from loguru import logger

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


def test_classify_vbr_256_is_high():
    assert ql.classify(row('a.mp3', 256, vbr=True), ladder()) == 'high'
    # Real LAME V0 averages ~245: Mid (the VBR share stays 0.85).
    assert ql.classify(row('a.mp3', 245, vbr=True), ladder()) == 'mid'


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


def test_normalize_keeps_floors_descending():
    lad = ladder(band_floors={'high': 200, 'mid': 240, 'low': 300, 'poor': 96})
    floors = lad['band_floors']
    assert floors['high'] == 200
    assert floors['mid'] == floors['low'] == 200
    assert floors['poor'] == 96
    assert floors['trash'] == 0


def test_int_survives_overflow():
    assert ql._int(float('inf'), 7) == 7


# --- migration from the old settings -------------------------------------

from downtify.sources.slskd import _select_download_candidates  # noqa: E402

STRICT_320 = {
    'extensions': ['mp3'],
    'strict_format_priority': True,
    'extensions_whitelist': True,
    'min_bitrate': 320,
}
OLD_DEFAULTS = {'extensions': ['mp3', 'flac'], 'min_bitrate': 256}
UNKNOWN_REJECT = {
    'extensions': ['mp3', 'flac'],
    'min_bitrate': 256,
    'advanced': True,
    'unknown_bitrate': 'reject',
}
FINE_TUNE = {
    'extensions': ['mp3', 'm4a', 'opus'],
    'min_bitrate': 256,
    'advanced': True,
    'format_min_bitrate': {'m4a': 128, 'opus': 160},
}
MAX_CAP = {
    'extensions': ['mp3', 'flac', 'm4a'],
    'min_bitrate': 192,
    'advanced': True,
    'max_bitrate': 320,
}
ODD = [
    {'extensions': [], 'min_bitrate': 0},
    {'extensions': ['wma', 'mp3'], 'min_bitrate': 192},
    {'min_bitrate': 'x', 'extensions': 'mp3,flac'},
]


def test_migrate_user_strict_mp3_320():
    lad = ql.ladder_from_legacy(STRICT_320)
    assert lad['formats'] == ['mp3']
    assert [b for b, on in lad['bands'].items() if on] == ['high']
    assert lad['band_floors']['high'] == 320
    assert lad['order'] == 'format'
    assert ql.steps(lad)['last_resort'] == []
    assert ql.steps(lad)['backup'] == []


def test_migrate_old_defaults():
    lad = ql.ladder_from_legacy(OLD_DEFAULTS)
    assert lad['formats'][:2] == ['mp3', 'flac']
    assert set(lad['formats']) == set(ql.LADDER_FORMATS)
    assert [b for b, on in lad['bands'].items() if on] == [
        'lossless',
        'high',
        'mid',
        'unknown',
    ]
    assert lad['band_floors']['mid'] == 256
    assert lad['order'] == 'quality'
    assert lad['harder_after'] == lad['youtube_after'] == 'unknown'
    assert lad['search_harder'] is False


def test_migrate_unknown_reject():
    assert ql.ladder_from_legacy(UNKNOWN_REJECT)['bands']['unknown'] is False
    # Ignored while "advanced" is off.
    off = {**UNKNOWN_REJECT, 'advanced': False}
    assert ql.ladder_from_legacy(off)['bands']['unknown'] is True


def test_migrate_fine_tune_ignored_when_off():
    base = {
        'extensions': ['mp3', 'm4a'],
        'extensions_whitelist': True,
        'min_bitrate': 128,
        'format_min_bitrate': {'m4a': 128},
    }
    assert ql.ladder_from_legacy(base)['format_overrides'] == {}
    on = ql.ladder_from_legacy({**base, 'advanced': True})
    assert set(on['format_overrides']) == {'m4a'}
    assert on['format_overrides']['m4a']['poor'] == 128


def test_migrate_odd_legacy_values():
    zero = ql.ladder_from_legacy(ODD[0])
    assert zero['formats'][:2] == ['mp3', 'flac']
    assert all(
        zero['bands'][b] for b in ('high', 'mid', 'low', 'poor', 'trash')
    )
    wma = ql.ladder_from_legacy(ODD[1])
    assert 'wma' not in wma['formats']
    assert wma['formats'][0] == 'mp3'
    ql.ladder_from_legacy(ODD[2])
    ql.ladder_from_legacy({})
    ql.ladder_from_legacy(None)


def test_migrate_pins_opus_floor_in_its_own_kbps():
    lad = ql.ladder_from_legacy(OLD_DEFAULTS)
    assert lad['format_overrides']['opus']['mid'] == 256


POOL = [
    row('a.mp3', 320),
    row('b.mp3', 256),
    row('c.mp3', 200),
    row('d.mp3', 128),
    row('e.mp3', 0),
    row('f.mp3', 245, vbr=True),
    row('g.flac', 900),
    row('h.m4a', 256),
    row('i.m4a', 900),
    row('j.m4a', 140),
    row('k.opus', 192),
    row('l.opus', 160),
    row('m.ogg', 192),
]


@pytest.mark.parametrize(
    'legacy',
    [
        STRICT_320,
        OLD_DEFAULTS,
        UNKNOWN_REJECT,
        FINE_TUNE,
        MAX_CAP,
        ODD[0],
        ODD[1],
    ],
)
def test_migrated_ladder_accepts_same_files(legacy):
    old = {
        r['filename']
        for r in _select_download_candidates(
            [dict(r) for r in POOL], {**legacy, 'download_attempts': 100}
        )
    }
    lad = ql.ladder_from_legacy(legacy)
    wanted = set(ql.steps(lad)['normal'] + ql.steps(lad)['last_resort'])
    new = {r['filename'] for r in POOL if ql.classify(r, lad) in wanted}
    assert new == old


def test_migrate_max_bitrate_keeps_lossless_off():
    lad = ql.ladder_from_legacy(MAX_CAP)
    assert lad['bands']['lossless'] is False
    assert ql.classify(row('x.flac', 900), lad) == 'lossless'
    assert 'lossless' not in ql.steps(lad)['normal']


def test_effective_ladder_ignores_a_non_dict_ladder():
    legacy = {'extensions': ['mp3'], 'min_bitrate': 320}
    expected = ql.ladder_from_legacy(legacy)
    assert ql.effective_ladder({**legacy, 'ladder': 'x'}) == expected
    assert ql.effective_ladder({**legacy, 'ladder': ['x']}) == expected
    assert ql.effective_ladder({**legacy, 'ladder': None}) == expected


def test_effective_ladder_warns_once_per_bad_value():
    seen = []
    handle = logger.add(seen.append, level='WARNING')
    try:
        bad = {'ladder': {'formats': ['wma-unique-test']}}
        ql.effective_ladder(bad)
        ql.effective_ladder(bad)
    finally:
        logger.remove(handle)
    assert len(seen) == 1


def test_effective_ladder_fresh_install_is_the_default():
    assert ql.effective_ladder({}) == ql.DEFAULT_LADDER
    # A saved block with no old quality key never had quality settings.
    assert (
        ql.effective_ladder({'enabled': True, 'base_url': 'http://x'})
        == ql.DEFAULT_LADDER
    )
    # Any old quality key still means "migrate".
    assert ql.effective_ladder({'min_bitrate': 320}) != ql.DEFAULT_LADDER
