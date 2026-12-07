"""yt-dlp repairing itself when YouTube downloads keep failing
(downtify/sources/ytdlp/update.py, runtime.py, deno.py)."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from downtify.sources.ytdlp import deno as ytdlp_deno
from downtify.sources.ytdlp import runtime as ytdlp_runtime
from downtify.sources.ytdlp import update as ytdlp_update
from downtify.sources.ytdlp.update import YtdlpUpdater

RUNNING = '2099.1.1'
STABLE = '2099.1.5'
NIGHTLY = '2099.1.6.1234.dev0'
NIGHTLY_SAYS = '2099.01.06.001234'
OLD_NIGHTLY = '2099.1.4.999.dev0'

EJS_PIN = "Requires-Dist: yt-dlp-ejs==0.9.0; extra == 'default'"
DENO_WISH = "Requires-Dist: deno>=2.9.8; extra == 'deno'"


def _wheel(version: str, metadata: str = '') -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as archive:
        archive.writestr('yt_dlp/__init__.py', 'from . import version\n')
        archive.writestr('yt_dlp/version.py', f'__version__ = {version!r}\n')
        archive.writestr(
            f'yt_dlp-{version}.dist-info/METADATA',
            'Name: yt-dlp\n' + metadata + '\n',
        )
    return buf.getvalue()


def _ejs_wheel() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as archive:
        archive.writestr('yt_dlp_ejs/__init__.py', "version = '0.9.0'\n")
        archive.writestr('yt_dlp_ejs-0.9.0.dist-info/METADATA', 'Name: x\n')
    return buf.getvalue()


def _files(name: str, data: bytes, when: str) -> list[dict]:
    return [
        {
            'packagetype': 'bdist_wheel',
            'filename': name,
            'url': f'https://files.example/{name}',
            'digests': {'sha256': hashlib.sha256(data).hexdigest()},
            'size': len(data),
            'upload_time_iso_8601': when,
        }
    ]


class _Fake:
    """PyPI, the test process, Deno and the notifications."""

    def __init__(self, metadata: str = '', nightly: str = NIGHTLY):
        self.wheels = {
            STABLE: _wheel(STABLE, metadata),
            nightly: _wheel(NIGHTLY_SAYS, metadata),
        }
        self.ejs = _ejs_wheel()
        self.releases = {
            STABLE: _files(
                f'yt_dlp-{STABLE}-py3-none-any.whl',
                self.wheels[STABLE],
                '2099-01-05T01:00:00',
            ),
            nightly: _files(
                f'yt_dlp-{nightly}-py3-none-any.whl',
                self.wheels[nightly],
                '2099-01-06T00:12:34',
            ),
        }
        self.got: list[str] = []
        self.configs: list[tuple[str, dict]] = []
        self.sent: list[tuple[str, str, str]] = []
        self.restarts = 0
        self.repaired = 0
        # (folder, config) -> test result
        self.decide = lambda _folder, _config: {'ok': True}
        self.deno_have = '2.9.8'
        self.deno_installs = 0

    def get(self, url, **_kw):
        self.got.append(url)
        if url == ytdlp_update.PYPI_URL:
            return _Resp(
                payload={
                    'info': {'version': STABLE},
                    'urls': self.releases[STABLE],
                    'releases': self.releases,
                }
            )
        if url == ytdlp_update.EJS_URL.format(version='0.9.0'):
            return _Resp(
                payload={
                    'urls': _files(
                        'yt_dlp_ejs-0.9.0-py3-none-any.whl',
                        self.ejs,
                        '2099-01-01T00:00:00',
                    )
                }
            )
        if url.endswith('yt_dlp_ejs-0.9.0-py3-none-any.whl'):
            return _Resp(content=self.ejs)
        for version, data in self.wheels.items():
            if url.endswith(f'yt_dlp-{version}-py3-none-any.whl'):
                return _Resp(content=data)
        raise AssertionError(f'unexpected request {url}')

    def run(self, args, **_kw):
        folder, config = args[4], json.loads(args[5])
        self.configs.append((folder, config))
        result = dict(self.decide(folder, config))
        if result.get('ok') and 'version' not in result:
            result['version'] = self.version_in(folder)
        return SimpleNamespace(
            stdout='YTDLP_TEST ' + json.dumps(result) + '\n', stderr=''
        )

    @staticmethod
    def version_in(folder: str) -> str:
        if not folder:
            return RUNNING
        text = (Path(folder) / 'yt_dlp' / 'version.py').read_text()
        return text.split("'")[1]

    def emit(self, event, title, text):
        self.sent.append((event, title, text))

    def restart(self):
        self.restarts += 1
        return True

    def install_deno(self):
        self.deno_installs += 1
        path = Path(self.base) / 'deno' / '3.0.0' / 'deno'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('#!deno')
        return {'version': '3.0.0', 'path': str(path)}

    def titles(self):
        return [title for _e, title, _t in self.sent]


class _Resp:
    def __init__(self, *, payload=None, content=b''):
        self._payload = payload
        self.content = content

    @staticmethod
    def raise_for_status():
        return None

    def json(self):
        return self._payload


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(ytdlp_update, 'running_version', lambda: RUNNING)
    monkeypatch.delenv('DOWNTIFY_YT_PLAYER_CLIENTS', raising=False)
    ytdlp_runtime.configure(tmp_path)
    yield
    ytdlp_runtime.configure(None)


def _updater(tmp_path, fake, *, enabled=True, **kwargs):
    fake.base = tmp_path
    up = YtdlpUpdater(
        tmp_path,
        http_get=fake.get,
        run=fake.run,
        emit=fake.emit,
        restart=fake.restart,
        on_repaired=lambda: setattr(fake, 'repaired', fake.repaired + 1),
        deno_version=lambda _path: fake.deno_have,
        install_deno=fake.install_deno,
        boot={'source': 'image'},
        **kwargs,
    )
    up.configure(enabled=enabled)
    return up


def _repair(up):
    up.ask_soon()
    return up.check_now()


def _clients(config):
    args = (config['options'].get('extractor_args') or {}).get('youtube')
    return 'own' if args else 'ytdlp'


# -- PyPI: releases and nightly builds --------------------------------------


def test_the_nightly_counts_only_when_it_came_after_the_release():
    fake = _Fake()
    payload = fake.get(ytdlp_update.PYPI_URL).json()

    found = ytdlp_update.read_releases(payload)

    assert found['stable']['version'] == STABLE
    assert found['nightly']['version'] == NIGHTLY

    payload['releases'][NIGHTLY][0]['upload_time_iso_8601'] = (
        '2099-01-04T00:00:00'
    )
    assert ytdlp_update.read_releases(payload)['nightly'] is None


def test_published_times_order_a_nightly_and_the_release_after_it():
    state = {
        'released': {
            '2099.1.6.1234.dev0': '2099-01-06T00:12:34',
            '2099.1.6': '2099-01-06T01:00:00',
        }
    }

    # By number the nightly reads higher; it came out first.
    assert YtdlpUpdater._newer('2099.1.6', '2099.1.6.1234.dev0', state)
    assert not YtdlpUpdater._newer('2099.1.6.1234.dev0', '2099.1.6', state)
    # Its own spelling ("2099.01.06.001234") finds the same time.
    assert YtdlpUpdater._newer('2099.1.6', '2099.01.06.001234', state)


# -- the repair ladder ------------------------------------------------------


def test_clearing_the_cache_is_tried_first_and_needs_no_download(tmp_path):
    fake = _Fake()
    fake.decide = lambda _f, config: {'ok': config['clear_cache']}
    up = _updater(tmp_path, fake)

    status = _repair(up)

    assert fake.configs[0][1]['clear_cache'] is True
    assert status['repair']['ok'] is True
    assert "cleared yt-dlp's cache" in status['repair']['text']
    assert status['active'] is None
    assert not any(url.endswith('.whl') for url in fake.got)
    assert fake.titles() == ['YouTube downloads repaired']
    assert fake.repaired == 1


def test_yt_dlps_own_player_clients_are_tried_and_kept(tmp_path):
    fake = _Fake()
    fake.decide = lambda _f, config: {'ok': _clients(config) == 'ytdlp'}
    up = _updater(tmp_path, fake)

    status = _repair(up)

    assert [_clients(c) for _f, c in fake.configs] == ['own', 'ytdlp']
    assert status['player_clients'] == ytdlp_runtime.YTDLP_CLIENTS
    assert "yt-dlp's own player clients" in status['repair']['text']
    # Downloads now leave the clients to yt-dlp - without a restart.
    assert 'extractor_args' not in ytdlp_runtime.youtube_options()
    assert status['restart_pending'] is False

    # Settings can go back to Downtify's list.
    up.use('clients')
    assert ytdlp_runtime.youtube_options()['extractor_args']['youtube'][
        'player_client'
    ] == list(ytdlp_runtime.DEFAULT_PLAYER_CLIENTS)


def test_the_environment_variable_keeps_its_clients(tmp_path, monkeypatch):
    monkeypatch.setenv('DOWNTIFY_YT_PLAYER_CLIENTS', 'web')
    fake = _Fake()
    fake.decide = lambda folder, config: {
        'ok': bool(folder) and _clients(config) == 'own',
        'error': 'boom',
    }
    up = _updater(tmp_path, fake)

    _repair(up)

    assert {_clients(c) for _f, c in fake.configs} == {'own'}
    assert up.load()['player_clients'] == ytdlp_runtime.OWN_CLIENTS


def test_switched_off_only_the_local_repairs_run(tmp_path):
    fake = _Fake()
    fake.decide = lambda _f, _c: {'ok': False, 'error': 'page needs reload'}
    up = _updater(tmp_path, fake, enabled=False)

    status = _repair(up)

    assert not any(url.endswith('.whl') for url in fake.got)
    assert status['repair']['ok'] is False
    assert fake.titles() == ['YouTube downloads still failing']
    text = fake.sent[0][2]
    assert f'yt-dlp {STABLE} is out' in text
    assert 'Update yt-dlp by itself' in text


def test_the_nightly_build_is_used_when_the_release_fails_too(tmp_path):
    fake = _Fake()
    fake.decide = lambda folder, _c: {
        'ok': bool(folder) and fake.version_in(folder) == NIGHTLY_SAYS,
        'error': 'The page needs to be reloaded',
    }
    up = _updater(tmp_path, fake)

    status = _repair(up)

    assert status['active'] == NIGHTLY
    assert status['channel'] == ytdlp_update.NIGHTLY
    assert status['restart_pending'] is True
    assert (tmp_path / 'yt-dlp' / NIGHTLY / 'yt_dlp').is_dir()
    assert fake.titles() == [f'Updated to {NIGHTLY} (nightly build)']
    # The release that failed is not turned down for good: it failed
    # while YouTube was broken for everything.
    assert STABLE not in up.load()['rejected']
    assert status['repair']['ok'] is True


def test_nothing_working_says_what_was_tried(tmp_path):
    fake = _Fake()
    fake.decide = lambda _f, _c: {'ok': False, 'error': 'HTTP Error 403'}
    up = _updater(tmp_path, fake)

    status = _repair(up)

    assert status['active'] is None
    assert status['repair']['ok'] is False
    assert fake.titles() == ['YouTube downloads still failing']
    text = fake.sent[0][2]
    assert f'yt-dlp {STABLE}: HTTP Error 403' in text
    assert f'yt-dlp {NIGHTLY}: HTTP Error 403' in text
    assert not list((tmp_path / 'yt-dlp').glob('.new-*'))


# -- back to stable ---------------------------------------------------------


def test_a_newer_release_brings_a_nightly_back_to_stable(tmp_path):
    fake = _Fake(nightly=OLD_NIGHTLY)
    fake.wheels[OLD_NIGHTLY] = _wheel('2099.01.04.000999')
    up = _updater(tmp_path, fake)
    (tmp_path / 'yt-dlp' / OLD_NIGHTLY / 'yt_dlp').mkdir(parents=True)
    up._update(
        active=OLD_NIGHTLY,
        channel=ytdlp_update.NIGHTLY,
        released={OLD_NIGHTLY: '2099-01-04T00:09:99'},
    )
    fake.releases[OLD_NIGHTLY][0]['upload_time_iso_8601'] = (
        '2099-01-04T00:09:59'
    )

    status = up.check_now()

    assert status['active'] == STABLE
    assert status['channel'] == ytdlp_update.STABLE
    assert status['previous'] == OLD_NIGHTLY


def test_a_release_older_than_the_nightly_in_use_is_left_alone(tmp_path):
    fake = _Fake()
    up = _updater(tmp_path, fake)
    up._update(active=NIGHTLY, channel=ytdlp_update.NIGHTLY)

    status = up.check_now()

    assert status['active'] == NIGHTLY
    assert not any(url.endswith('.whl') for url in fake.got)


# -- the challenge solver and Deno -----------------------------------------


def test_the_challenge_solver_yt_dlp_asks_for_comes_along(tmp_path):
    fake = _Fake(metadata=EJS_PIN)
    up = _updater(tmp_path, fake)

    status = up.check_now()

    assert status['active'] == STABLE
    folder = tmp_path / 'yt-dlp' / STABLE
    assert (folder / 'yt_dlp_ejs' / '__init__.py').is_file()
    assert (folder / 'yt_dlp_ejs-0.9.0.dist-info' / 'METADATA').is_file()


def test_no_solver_on_pypi_doesnt_stop_the_update(tmp_path):
    fake = _Fake(metadata=EJS_PIN)
    fake.ejs = b'not a zip'
    up = _updater(tmp_path, fake)

    assert up.check_now()['active'] == STABLE
    assert not (tmp_path / 'yt-dlp' / STABLE / 'yt_dlp_ejs').exists()


def test_a_newer_deno_is_installed_when_yt_dlp_asks_for_one(tmp_path):
    fake = _Fake(metadata=DENO_WISH)
    fake.deno_have = '2.5.0'
    up = _updater(tmp_path, fake)

    status = up.check_now()

    assert fake.deno_installs == 1
    assert status['active'] == STABLE
    deno = up.load()['deno']
    assert deno['version'] == '3.0.0'
    # The test ran with it, and so do downloads from now on.
    tested = fake.configs[0][1]['options']['js_runtimes']['deno']['path']
    assert tested == deno['path']
    assert ytdlp_runtime.youtube_options()['js_runtimes'] == {
        'deno': {'path': deno['path']}
    }


def test_a_new_deno_whose_test_fails_is_not_kept(tmp_path):
    fake = _Fake(metadata=DENO_WISH)
    fake.deno_have = '2.5.0'
    fake.decide = lambda folder, _c: {'ok': not folder, 'error': 'nope'}
    up = _updater(tmp_path, fake)

    up.check_now()

    assert up.load()['deno'] is None
    assert 'js_runtimes' not in ytdlp_runtime.youtube_options()
    assert not (tmp_path / 'deno' / '3.0.0').exists()


def test_a_test_pointing_at_deno_gets_a_newer_one(tmp_path):
    fake = _Fake()
    fake.decide = lambda _f, config: (
        {'ok': True}
        if 'js_runtimes' in config['options']
        else {
            'ok': False,
            'error': 'Requested format is not available',
            'deno': {'version': '2.1.0', 'supported': False},
        }
    )
    up = _updater(tmp_path, fake)

    status = _repair(up)

    assert fake.deno_installs == 1
    assert status['active'] is None
    assert up.load()['deno']['version'] == '3.0.0'
    assert status['repair']['ok'] is True


def test_deno_wish_and_version_reading():
    meta = f'Name: yt-dlp\n{EJS_PIN}\n{DENO_WISH}\n'
    assert ytdlp_deno.wanted_version(meta) == '2.9.8'
    assert ytdlp_deno.wanted_version('Name: yt-dlp\n') is None

    def run(args, **_kw):
        return SimpleNamespace(stdout='deno 2.9.8 (stable, release)\nv8\n')

    assert ytdlp_deno.program_version('/bin/deno', run) == '2.9.8'
    assert ytdlp_deno.program_version(None, run) is None


def test_deno_from_pypi_is_checked_and_must_run(tmp_path, monkeypatch):
    program = b'#!/bin/sh\necho deno 3.0.0\n'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as archive:
        archive.writestr('deno-3.0.0.data/scripts/deno', program)
        archive.writestr('deno/__init__.py', '')
    data = buf.getvalue()
    monkeypatch.setattr(ytdlp_deno, '_wheel_tag', lambda: 'manylinux_x')
    monkeypatch.setattr(ytdlp_deno.sys, 'platform', 'linux')
    release = {
        'info': {'version': '3.0.0'},
        'urls': [
            {
                'packagetype': 'bdist_wheel',
                'filename': 'deno-3.0.0-py3-none-manylinux_x.whl',
                'url': 'https://files.example/deno.whl',
                'digests': {'sha256': hashlib.sha256(data).hexdigest()},
            }
        ],
    }

    def get(url, **_kw):
        if url == ytdlp_deno.PYPI_URL:
            return _Resp(payload=release)
        return _Resp(content=data)

    def run(args, **_kw):
        ok = Path(args[0]).read_bytes() == program
        return SimpleNamespace(stdout='deno 3.0.0\n' if ok else '')

    installed = ytdlp_deno.install(tmp_path, http_get=get, run=run)

    assert installed['version'] == '3.0.0'
    assert Path(installed['path']).read_bytes() == program
    assert [p.name for p in (tmp_path / 'deno').iterdir()] == ['3.0.0']

    release['urls'][0]['digests']['sha256'] = 'b' * 64
    (tmp_path / 'deno' / '3.0.0' / 'deno').unlink()
    with pytest.raises(ytdlp_deno.DenoError, match='checksum'):
        ytdlp_deno.install(tmp_path, http_get=get, run=run)


def test_deno_from_pypi_finds_the_images_glibc(tmp_path, monkeypatch):
    """On the Alpine image the stock Deno can't load glibc by itself:
    it runs behind a launcher pointing at the image's glibc."""

    program = b'\x7fELF stock deno'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as archive:
        archive.writestr('deno-3.0.0.data/scripts/deno', program)
    data = buf.getvalue()
    monkeypatch.setattr(ytdlp_deno, '_wheel_tag', lambda: 'manylinux_x')
    monkeypatch.setattr(ytdlp_deno.sys, 'platform', 'linux')
    glibc = tmp_path / 'glibc'
    monkeypatch.setattr(ytdlp_deno, 'IMAGE_GLIBC', glibc)
    release = {
        'info': {'version': '3.0.0'},
        'urls': [
            {
                'packagetype': 'bdist_wheel',
                'filename': 'deno-3.0.0-py3-none-manylinux_x.whl',
                'url': 'https://files.example/deno.whl',
                'digests': {'sha256': hashlib.sha256(data).hexdigest()},
            }
        ],
    }

    def get(url, **_kw):
        if url == ytdlp_deno.PYPI_URL:
            return _Resp(payload=release)
        return _Resp(content=data)

    def run(args, **_kw):
        path = Path(args[0])
        launcher = path.read_text(encoding='utf-8', errors='replace')
        ok = (
            f'LD_LIBRARY_PATH={glibc}' in launcher
            and path.with_name('deno-bin').read_bytes() == program
        )
        return SimpleNamespace(stdout='deno 3.0.0\n' if ok else '')

    data_dir = tmp_path / 'data'
    with pytest.raises(ytdlp_deno.DenoError, match='does not run here'):
        ytdlp_deno.install(data_dir, http_get=get, run=run)

    glibc.mkdir()
    installed = ytdlp_deno.install(data_dir, http_get=get, run=run)

    folder = Path(installed['path']).parent
    assert sorted(p.name for p in folder.iterdir()) == ['deno', 'deno-bin']
    launcher = Path(installed['path']).read_text(encoding='utf-8')
    assert launcher.startswith('#!/bin/sh\n')


# -- restarting while YouTube is failing ------------------------------------


def test_a_fix_restarts_soon_while_youtube_fails(tmp_path):
    fake = _Fake()
    waits = []

    def restart_while_failing(waited):
        waits.append(waited)
        return waited >= 300

    up = _updater(
        tmp_path,
        fake,
        is_idle=lambda: False,
        is_failing=lambda: True,
        restart_while_failing=restart_while_failing,
    )
    up._update(active=STABLE)

    assert up.maybe_restart(now=1000.0) is False
    assert up.maybe_restart(now=1200.0) is False
    assert up.maybe_restart(now=1300.0) is True
    assert waits == [0.0, 200.0, 300.0]
    assert fake.restarts == 1


def test_while_youtube_works_a_busy_queue_still_holds_the_restart(tmp_path):
    fake = _Fake()
    up = _updater(
        tmp_path,
        fake,
        is_idle=lambda: False,
        is_failing=lambda: False,
        restart_while_failing=lambda _w: True,
    )
    up._update(active=STABLE)

    assert up.maybe_restart(now=1.0) is False
    assert fake.restarts == 0


def test_going_back_to_the_image_drops_every_repair_choice(tmp_path):
    fake = _Fake()
    up = _updater(tmp_path, fake)
    up._update(
        active=NIGHTLY,
        channel=ytdlp_update.NIGHTLY,
        player_clients=ytdlp_runtime.YTDLP_CLIENTS,
        deno={'version': '3.0.0', 'path': str(tmp_path / 'x')},
    )

    status = up.use('image')

    assert status['enabled'] is False
    assert status['player_clients'] == ytdlp_runtime.OWN_CLIENTS
    assert up.load()['deno'] is None
    assert up.load()['channel'] == ytdlp_update.STABLE
