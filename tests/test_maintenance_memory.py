from downtify.maintenance.memory import (
    MemoryLevel,
    MemoryReading,
    budget_bytes,
    read_memory,
    recommend_limit,
    slots,
    trim,
)


def _write_proc(root, rss_kb=512000, total_kb=16000000):
    proc = root / 'proc'
    (proc / 'self').mkdir(parents=True)
    (proc / 'self' / 'status').write_text(
        f'Name:\tpython\nVmRSS:\t  {rss_kb} kB\n'
    )
    (proc / 'meminfo').write_text(f'MemTotal:       {total_kb} kB\n')


def test_cgroup2_working_set_subtracts_inactive_file(tmp_path):
    cg = tmp_path / 'sys/fs/cgroup'
    cg.mkdir(parents=True)
    (cg / 'memory.max').write_text('4294967296\n')
    (cg / 'memory.current').write_text('3000000000\n')
    (cg / 'memory.stat').write_text('anon 1\ninactive_file 1000000000\n')
    r = read_memory(tmp_path)
    assert (r.source, r.used, r.limit) == ('cgroup2', 2000000000, 4294967296)


def test_cgroup2_max_means_no_limit_uses_process(tmp_path):
    cg = tmp_path / 'sys/fs/cgroup'
    cg.mkdir(parents=True)
    (cg / 'memory.max').write_text('max\n')
    _write_proc(tmp_path)
    r = read_memory(tmp_path)
    assert r.source == 'process'
    assert r.used == 512000 * 1024
    assert r.limit is None
    assert r.machine == 16000000 * 1024


def test_cgroup1_working_set(tmp_path):
    cg = tmp_path / 'sys/fs/cgroup/memory'
    cg.mkdir(parents=True)
    (cg / 'memory.limit_in_bytes').write_text('2147483648\n')
    (cg / 'memory.usage_in_bytes').write_text('1500000000\n')
    (cg / 'memory.stat').write_text('cache 1\ntotal_inactive_file 500000000\n')
    r = read_memory(tmp_path)
    assert (r.source, r.used, r.limit) == ('cgroup1', 1000000000, 2147483648)


def test_cgroup1_huge_limit_means_no_limit(tmp_path):
    cg = tmp_path / 'sys/fs/cgroup/memory'
    cg.mkdir(parents=True)
    (cg / 'memory.limit_in_bytes').write_text('9223372036854771712\n')
    (cg / 'memory.usage_in_bytes').write_text('1500000000\n')
    _write_proc(tmp_path)
    r = read_memory(tmp_path)
    # No limit, but the container's count (child programs included).
    assert r.source == 'cgroup1'
    assert r.used == 1500000000
    assert r.limit is None


def test_unknown_when_nothing_readable(tmp_path):
    assert read_memory(tmp_path).source == 'unknown'


def test_budget_auto_and_manual():
    assert (
        budget_bytes(0, MemoryReading(1, 4_000_000_000, None, 'cgroup2'))
        == 3_400_000_000
    )
    assert (
        budget_bytes(0, MemoryReading(1, None, 16_000_000_000, 'process'))
        == 8_000_000_000
    )
    assert (
        budget_bytes(3, MemoryReading(1, None, None, 'unknown')) == 3 * 1024**3
    )
    assert budget_bytes(0, MemoryReading(None, None, None, 'unknown')) is None


def test_budget_never_counts_a_limit_above_the_machine():
    # A 16 GB limit on an 8 GB machine: the machine runs out first.
    machine = 8_000_000_000
    reading = MemoryReading(1, 16_000_000_000, machine, 'cgroup2')
    assert budget_bytes(0, reading) == machine * 85 // 100
    # A limit below the machine stays as it is.
    reading = MemoryReading(1, 4_000_000_000, machine, 'cgroup2')
    assert budget_bytes(0, reading) == 3_400_000_000


def test_hold_has_gap_and_minimum_time():
    lv, b = MemoryLevel(), 1000
    assert lv.update(700, b, 0) == 'careful'
    assert lv.update(850, b, 1) == 'hold'
    assert lv.update(590, b, 20) == 'hold'  # below 60% but < 30 s
    assert lv.update(840, b, 25) == 'hold'  # 84% does not release
    assert lv.update(590, b, 32) == 'careful'  # below 60%, 31 s later
    assert lv.level == 'careful'
    assert lv.update(640, b, 33) == 'normal'  # below 65% leaves careful


def test_unknown_memory_is_normal():
    lv = MemoryLevel()
    assert lv.update(None, None, 0) == 'normal'
    assert lv.update(500, None, 1) == 'normal'


def test_slots():
    assert slots('hold', 900, 1000) == 0
    assert slots('careful', 700, 1000) == 1
    assert slots('normal', 500, 1000) == 1
    assert slots('normal', 300, 1000) == 1
    assert slots('normal', None, None) == 1


def test_slots_never_more_than_one():
    assert slots('normal', 1, 100) == 1
    assert slots('normal', 399, 1000) == 1
    assert slots('hold', 1, 100) == 0


def test_recommend_limit_rounds_up_and_explains():
    r = recommend_limit(70_000, 8)
    assert r.gb * 1024 >= sum(mib for _k, mib in r.parts)
    assert [k for k, _ in r.parts] == [
        'base',
        'library',
        'downloads',
        'headroom',
    ]
    assert recommend_limit(0, 1).gb >= 1


def test_trim_never_raises():
    trim()
