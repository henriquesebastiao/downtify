"""tools/sync_rewind.py: Rewind's updates merged into Downtify's copy."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
OLD, NEW = 'a' * 40, 'b' * 40
BASE = 'one\ntwo\nthree\nfour\nfive\nsix\nseven\n'
OURS = BASE.replace('two', 'zwei')


@pytest.fixture(scope='module')
def tool():
    spec = importlib.util.spec_from_file_location(
        'sync_rewind', ROOT / 'tools' / 'sync_rewind.py'
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def run(tool, tmp_path):
    (tmp_path / 'slides.js').write_text(OURS, encoding='utf-8')
    manifest = {
        'repo': 'someone/rewind',
        'commit': OLD,
        'files': {'js/slides.js': 'slides.js'},
        'ported': {'js/stats.js': 'yearStory.js'},
    }
    (tmp_path / 'UPSTREAM.json').write_text(json.dumps(manifest))

    def go(newest=NEW, **changed):
        after = {'js/slides.js': BASE, 'js/stats.js': 'stats'}
        before = dict(after)
        after.update({f'js/{name}.js': text for name, text in changed.items()})
        outcome, report = tool.sync(
            tmp_path,
            newest=lambda repo: newest,
            fetch=lambda repo, commit, path: (
                before if commit == OLD else after
            )[path],
        )
        commit = json.loads((tmp_path / 'UPSTREAM.json').read_text())['commit']
        slides = (tmp_path / 'slides.js').read_text(encoding='utf-8')
        return outcome, report, commit, slides

    return go


def test_nothing_new(run):
    assert run(newest=OLD)[0] == 'none'


def test_a_change_elsewhere_in_rewind_is_left_alone(run):
    outcome, _, commit, slides = run()
    assert (outcome, commit, slides) == ('none', OLD, OURS)


def test_a_change_is_merged_and_downtifys_edits_stay(run):
    outcome, report, commit, slides = run(slides=BASE.replace('six', 'SIX'))
    assert (outcome, commit) == ('merged', NEW)
    assert slides == OURS.replace('six', 'SIX')
    assert f'someone/rewind/compare/{OLD}...{NEW}' in report


def test_the_same_line_changed_by_both_is_a_conflict(run):
    outcome, report, _, slides = run(slides=BASE.replace('two', 'deux'))
    assert outcome == 'conflict'
    assert '<<<<<<<' in slides
    assert 'zwei' in slides
    assert 'deux' in slides
    assert 'Needs a hand' in report


def test_a_file_gone_from_rewind_is_kept(run):
    outcome, report, _, slides = run(slides=None)
    assert (outcome, slides) == ('conflict', OURS)
    assert 'moved or removed' in report


def test_a_change_in_a_rewritten_file_is_pointed_out(run):
    outcome, report, commit, slides = run(stats='new stats')
    assert (outcome, commit, slides) == ('merged', NEW, OURS)
    assert '`js/stats.js`, rewritten in `yearStory.js`' in report


def test_downtifys_own_list_is_complete(tool):
    manifest = json.loads((tool.VENDOR / 'UPSTREAM.json').read_text())
    assert tool.SHA.fullmatch(manifest['commit'])
    for name in manifest['files'].values():
        assert (tool.VENDOR / name).is_file()
    for path in manifest['ported'].values():
        assert (ROOT / path).is_file()
