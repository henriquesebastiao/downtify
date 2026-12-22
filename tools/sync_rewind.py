"""Merge Rewind's updates into the slides Downtify took from it.

Run: python tools/sync_rewind.py [--report FILE]

frontend/src/vendor/rewind/UPSTREAM.json names the commit those files came
from. Every file changed in Rewind since is merged three ways (git
merge-file), so Downtify's own edits stay. Where both changed the same
lines the usual conflict markers are left to sort out by hand. The Rewind
updates workflow runs this weekly and opens a pull request.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

VENDOR = Path(__file__).parents[1] / 'frontend' / 'src' / 'vendor' / 'rewind'
SHA = re.compile(r'[0-9a-f]{40}')
NOT_FOUND = 404
#: `git merge-file` answers the number of conflicts, at most this.
MOST_CONFLICTS = 127


def download(url, accept='*/*'):
    """The body of `url` as text, None when there is no such file."""
    headers = {'Accept': accept, 'User-Agent': 'downtify-sync-rewind'}
    token = os.environ.get('GITHUB_TOKEN')
    if token and url.startswith('https://api.github.com/'):
        headers['Authorization'] = f'Bearer {token}'
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read().decode('utf-8').replace('\r\n', '\n')
    except urllib.error.HTTPError as exc:
        if exc.code == NOT_FOUND:
            return None
        raise


def newest_commit(repo):
    sha = download(
        f'https://api.github.com/repos/{repo}/commits/HEAD',
        'application/vnd.github.sha',
    )
    if not sha or not SHA.fullmatch(sha.strip()):
        raise SystemExit(f'No commit found for {repo}')
    return sha.strip()


def file_at(repo, commit, path):
    return download(
        f'https://raw.githubusercontent.com/{repo}/{commit}/{path}'
    )


def merge(ours, base, theirs):
    """The three-way merge and how many places conflict."""
    with tempfile.TemporaryDirectory() as folder:
        paths = []
        for name, text in (
            ('downtify', ours),
            ('before', base),
            ('rewind', theirs),
        ):
            path = Path(folder) / name
            path.write_bytes(text.encode('utf-8'))
            paths.append(name)
        done = subprocess.run(
            ['git', 'merge-file', '-p', *paths],
            cwd=folder,
            capture_output=True,
            check=False,
        )
    if not 0 <= done.returncode <= MOST_CONFLICTS:
        raise SystemExit(done.stderr.decode('utf-8', 'replace'))
    return done.stdout.decode('utf-8'), done.returncode


def sync(vendor=VENDOR, newest=newest_commit, fetch=file_at):
    """Merge what changed. Returns the outcome (`none`, `merged` or
    `conflict`) and a report in Markdown."""
    manifest_path = vendor / 'UPSTREAM.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    repo, old = manifest['repo'], manifest['commit']
    new = newest(repo)
    if new == old:
        return 'none', 'Rewind has not changed.'

    merged, conflicts, ported = [], [], []
    for path, name in manifest['files'].items():
        before, after = fetch(repo, old, path), fetch(repo, new, path)
        if before == after:
            continue
        if before is None or after is None:
            conflicts.append(f'`{path}` was moved or removed in Rewind')
            continue
        ours = (vendor / name).read_text(encoding='utf-8')
        text, clashes = merge(ours, before, after)
        (vendor / name).write_text(text, encoding='utf-8', newline='\n')
        if clashes:
            conflicts.append(f'`{name}` (from `{path}`)')
        else:
            merged.append(f'`{name}` (from `{path}`)')
    for path, ours in manifest['ported'].items():
        if fetch(repo, old, path) != fetch(repo, new, path):
            ported.append(f'`{path}`, rewritten in `{ours}`')
    if not (merged or conflicts or ported):
        return 'none', 'Nothing Downtify uses has changed.'

    manifest['commit'] = new
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    lines = [
        f'[What changed in Rewind](https://github.com/{repo}/compare/'
        f'{old}...{new})',
    ]
    for title, items in (
        ('Merged', merged),
        ('Needs a hand', conflicts),
        ('Changed in Rewind, not merged: check by eye', ported),
    ):
        if items:
            lines += ['', f'**{title}**', '', *(f'- {item}' for item in items)]
    return 'conflict' if conflicts else 'merged', '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--report', help='write the report to this file')
    report_path = parser.parse_args().report
    outcome, report = sync()
    print(report)
    if report_path:
        Path(report_path).write_text(report + '\n', encoding='utf-8')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as out:
            out.write(f'outcome={outcome}\n')


if __name__ == '__main__':
    sys.exit(main())
