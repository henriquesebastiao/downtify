"""The dashboards that ship with the docs, for Grafana and for
OpenObserve (``docs/public/assets/<tool>/downtify.json``): their queries
ask for metrics the server has, in a way that counts each event once."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / 'docs' / 'public' / 'assets'
GRAFANA = ASSETS / 'grafana' / 'downtify.json'
OPENOBSERVE = ASSETS / 'openobserve' / 'downtify.json'
#: Where the names of the metrics are written down.
SOURCES = (
    ROOT / 'downtify' / 'core' / 'metrics.py',
    ROOT / 'downtify' / 'services' / 'metrics.py',
    ROOT / 'downtify' / 'web' / 'metrics.py',
)
#: What the client library adds to a name on the page.
SUFFIX = re.compile(r'_(bucket|count|sum|total|info)$')
NAME = re.compile(r'\b(?:downtify|http_server)_[a-z0-9_]+')


def grafana_queries() -> list[tuple[str, str, str]]:
    """``(tool, panel title, expression)`` of every Grafana query."""

    dashboard = json.loads(GRAFANA.read_text(encoding='utf-8'))
    return [
        ('Grafana', panel['title'], target['expr'])
        for panel in dashboard['panels']
        for target in panel.get('targets', [])
    ]


def openobserve_panels() -> list[dict]:
    dashboard = json.loads(OPENOBSERVE.read_text(encoding='utf-8'))
    return [panel for tab in dashboard['tabs'] for panel in tab['panels']]


def openobserve_queries() -> list[tuple[str, str, str]]:
    """``(tool, panel title, expression)`` of every OpenObserve query."""

    return [
        ('OpenObserve', panel['title'], query['query'])
        for panel in openobserve_panels()
        for query in panel['queries']
    ]


QUERIES = grafana_queries() + openobserve_queries()


def test_each_dashboard_has_queries():
    assert len(grafana_queries()) > 30
    assert len(openobserve_queries()) > 30


@pytest.mark.parametrize(('tool', 'title', 'expr'), QUERIES)
def test_a_panel_asks_only_for_metrics_the_server_has(tool, title, expr):
    known = '\n'.join(path.read_text(encoding='utf-8') for path in SOURCES)

    for name in NAME.findall(expr):
        assert f"'{SUFFIX.sub('', name)}'" in known, (tool, title, name)


@pytest.mark.parametrize(('tool', 'title', 'expr'), QUERIES)
def test_no_panel_counts_events_in_a_window_as_wide_as_its_step(
    tool, title, expr
):
    """``increase(x[$__interval])`` loses what happens between two
    windows: with a scrape every 30 seconds and a step of a minute, one
    download shows as two or as none."""

    assert '[$__interval]' not in expr, (tool, title)


@pytest.mark.parametrize(
    'panel', openobserve_panels(), ids=lambda panel: panel['title']
)
def test_an_openobserve_panel_steps_as_far_as_it_looks_back(panel):
    """OpenObserve picks a query's step itself, so a panel that takes
    the difference of two readings fixes its step to that distance:
    otherwise an event is counted in several bars, or in none."""

    looked_back = {
        distance
        for query in panel['queries']
        for distance in re.findall(r'offset (\w+)', query['query'])
    }

    if looked_back:
        assert looked_back == {panel['config'].get('step_value')}
