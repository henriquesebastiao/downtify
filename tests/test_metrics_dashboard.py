"""The Grafana dashboard that ships with the docs
(``docs/public/assets/grafana/downtify.json``): its queries ask for
metrics the server has, in a way that counts each event once."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = ROOT / 'docs' / 'public' / 'assets' / 'grafana' / 'downtify.json'
#: Where the names of the metrics are written down.
SOURCES = (
    ROOT / 'downtify' / 'core' / 'metrics.py',
    ROOT / 'downtify' / 'services' / 'metrics.py',
    ROOT / 'downtify' / 'web' / 'metrics.py',
)
#: What the client library adds to a name on the page.
SUFFIX = re.compile(r'_(bucket|count|sum|total|info)$')
NAME = re.compile(r'\b(?:downtify|http_server)_[a-z0-9_]+')


def queries() -> list[tuple[str, str]]:
    """``(panel title, expression)`` of every query on the dashboard."""

    dashboard = json.loads(DASHBOARD.read_text(encoding='utf-8'))
    return [
        (panel['title'], target['expr'])
        for panel in dashboard['panels']
        for target in panel.get('targets', [])
    ]


def test_the_dashboard_has_queries():
    assert len(queries()) > 30


@pytest.mark.parametrize(('title', 'expr'), queries())
def test_a_panel_asks_only_for_metrics_the_server_has(title, expr):
    known = '\n'.join(path.read_text(encoding='utf-8') for path in SOURCES)

    for name in NAME.findall(expr):
        assert f"'{SUFFIX.sub('', name)}'" in known, (title, name)


@pytest.mark.parametrize(('title', 'expr'), queries())
def test_no_panel_counts_events_in_a_window_as_wide_as_its_step(title, expr):
    """``increase(x[$__interval])`` loses what happens between two
    windows: with a scrape every 30 seconds and a step of a minute, one
    download shows as two or as none."""

    assert '[$__interval]' not in expr, title
