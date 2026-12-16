import pytest

from downtify.maintenance import jobs
from downtify.maintenance.coordinator import HEAVY_KINDS
from downtify.maintenance.jobs import CannotRebuild, JobSpec


def test_register_and_get():
    spec = JobSpec(
        'x_job', 'X', 'Maintenance', 'x', 'X', build=lambda o: (lambda: 1)
    )
    jobs.register(spec)
    try:
        assert jobs.get('x_job') is spec
        assert 'x_job' in jobs.all_specs()
        # The coordinator's view sees kinds registered later.
        assert HEAVY_KINDS['x_job'] is spec
    finally:
        jobs._specs.pop('x_job', None)


def test_register_again_replaces():
    first = JobSpec('y_job', 'Y', 'Maintenance', 'y', 'Y')
    second = JobSpec('y_job', 'Y2', 'Maintenance', 'y', 'Y')
    jobs.register(first)
    jobs.register(second)
    try:
        assert jobs.get('y_job') is second
    finally:
        jobs._specs.pop('y_job', None)


def test_existing_kinds_kept():
    for kind in (
        'upgrade_scan',
        'upgrade_run',
        'doctor_health',
        'doctor_formats',
        'doctor_convert',
        'doctor_broken',
        'loudness',
        'low_bitrate_find',
    ):
        assert jobs.get(kind) is not None


def test_unknown_kind_is_none():
    assert jobs.get('nope') is None


def test_defaults_and_unbuilt_kinds_cannot_rebuild():
    # The route modules give the built-in kinds their builds (Task 5), so
    # the defaults are checked on a kind nothing has built.
    spec = JobSpec('z_job', 'Z', 'Maintenance', 'z', 'Z')
    assert (spec.on_loop, spec.after, spec.hand_fix, spec.unique) == (
        True,
        (),
        False,
        True,
    )
    with pytest.raises(CannotRebuild):
        spec.build({})
