"""Argus invariants: R1 (publish only after review) and R16 (every story has a real source)."""
import contextlib
import importlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True  # importing product modules must not write inside the repo

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'pipeline' / 'run.sh').is_file())
ARGUS = ROOT / 'pipeline'


def git_bash():
    """Git Bash on Windows (never System32 bash, which is WSL); plain bash elsewhere."""
    if os.name != 'nt':
        bash = shutil.which('bash')
        if not bash:
            raise AssertionError('bash is not on PATH: this invariant cannot be checked')
        return bash
    exec_path = subprocess.run(['git', '--exec-path'], capture_output=True, text=True, check=True).stdout.strip()
    git_root = re.sub(r'[\\/](?:mingw64|clangarm64|mingw32)[\\/].*$', '', exec_path)
    bash = Path(git_root) / 'bin' / 'bash.exe'
    if not bash.is_file():
        raise AssertionError(f'Git Bash not found at {bash}: this invariant cannot be checked')
    return str(bash)


def posix(path):
    text = str(path).replace('\\', '/')
    if os.name == 'nt' and re.match(r'^[A-Za-z]:/', text):
        return f'/{text[0].lower()}{text[2:]}'
    return text


STUBS = {
    'python3': '#!/bin/sh\necho "python3 $*" >> "$CALLS"\ncase "$1" in\n  -) cat >/dev/null ;;\n  -c) echo 2026-01-01 ;;\nesac\nexit 0\n',
    'srv-opp-review': '#!/bin/sh\necho "srv-opp-review $*" >> "$CALLS"\nexit "${REVIEW_RC:-0}"\n',
    'flock': '#!/bin/sh\nexit 0\n',
    'awk': '#!/bin/sh\necho 4096\n',
    'srv-discord': '#!/bin/sh\nexit 0\n',
    'git': '#!/bin/sh\necho "git $*" >> "$CALLS"\nexit 0\n',
}


def run_pipeline(script, review_rc, args=()):
    """Run the real shell script with only its paths redirected and every external command stubbed."""
    if not script.is_file():
        raise AssertionError(f'{script} is missing')
    text = script.read_bytes().decode('utf-8').replace('\r\n', '\n')
    with tempfile.TemporaryDirectory(prefix='inv-argus-') as tmp:
        tmp = Path(tmp)
        stub_dir, repo, scratch = tmp / 'stub', tmp / 'repo', tmp / 'tmp'
        for folder in (stub_dir, repo / 'pipeline', repo / 'data', scratch):
            folder.mkdir(parents=True)
        for name, body in STUBS.items():
            (stub_dir / name).write_bytes(body.encode())
            (stub_dir / name).chmod(0o755)
        for pattern, replacement in ((r'^REPO=.*$', f'REPO={posix(repo)}'),
                                     (r'^export PATH=(.*)$', f'export PATH={posix(stub_dir)}:\\1')):
            text, count = re.subn(pattern, replacement, text, count=1, flags=re.M)
            if count != 1:
                raise AssertionError(f'{script}: expected line {pattern} was not found')
        text = text.replace('/tmp/', posix(scratch) + '/')
        copy = tmp / script.name
        copy.write_bytes(text.encode('utf-8'))
        calls = tmp / 'calls.log'
        calls.write_text('')
        env = {k: v for k, v in os.environ.items() if not k.startswith('ARGUS_')}
        env.update(CALLS=posix(calls), REVIEW_RC=str(review_rc))
        done = subprocess.run([git_bash(), '--noprofile', '--norc', posix(copy), *args], env=env,
                              capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        return done, calls.read_text().splitlines()


def called(lines, needle):
    return next((i for i, line in enumerate(lines) if needle in line), None)


class Rule01PublishGate(unittest.TestCase):
    def test_weekly_run_publishes_only_after_review_returned_zero(self):
        script = ARGUS / 'run.sh'
        done, lines = run_pipeline(script, 0, ('--week', '2026-W01'))
        review, render = called(lines, 'srv-opp-review'), called(lines, 'pipeline/render.py')
        self.assertIsNotNone(review, f'{script}: srv-opp-review was not called: {done.stderr[-300:]}')
        self.assertIsNotNone(render, f'{script}: review 0 did not reach render.py: {done.stderr[-300:]}')
        self.assertLess(review, render, f'{script}: render.py ran before srv-opp-review')
        for rc in (1, 2, 3, 4, 127):
            with self.subTest(review_exit=rc):
                _, lines = run_pipeline(script, rc, ('--week', '2026-W01'))
                self.assertIsNotNone(called(lines, 'srv-opp-review'), f'{script}: review did not run')
                self.assertIsNone(called(lines, 'pipeline/render.py'),
                                  f'{script}: srv-opp-review exit {rc} still reached render.py (publishes)')

    def test_daily_run_publishes_only_after_review_returned_zero(self):
        script = ARGUS / 'daily_run.sh'
        done, lines = run_pipeline(script, 0)
        review, render = called(lines, 'srv-opp-review'), called(lines, 'pipeline/render.py')
        self.assertIsNotNone(render, f'{script}: the run did not reach render.py: {done.stderr[-300:]}')
        self.assertIsNotNone(review, f'{script}: render.py publishes with no srv-opp-review gate')
        self.assertLess(review, render, f'{script}: render.py ran before srv-opp-review')
        for rc in (1, 2, 3, 4, 127):
            with self.subTest(review_exit=rc):
                _, lines = run_pipeline(script, rc)
                self.assertIsNone(called(lines, 'pipeline/render.py'),
                                  f'{script}: srv-opp-review exit {rc} still reached render.py (publishes)')


def load_argus():
    names = ('config', 'llm', 'prompts', 'collect', 'summarize', 'build_issue', 'render')
    saved = {name: sys.modules.pop(name, None) for name in names}
    sys.path.insert(0, str(ARGUS))
    try:
        with mock.patch.dict(os.environ, {'SITE_BASE_URL': 'https://argus.invalid'}):
            config = importlib.import_module('config')
            config._load_dotenv = lambda _path: {}  # no env file is ever read by these tests
            return {name: importlib.import_module(name) for name in names}
    finally:
        sys.path.remove(str(ARGUS))
        for name, module in saved.items():
            sys.modules.pop(name, None)
            if module is not None:
                sys.modules[name] = module


def story(number):
    url = f'https://collector.example/story-{number}'
    return {'id': f'story{number}', 'source': 'techcrunch', 'url': url, 'title': f'Title {number}', 'text': 'Body',
            'author': None, 'published_at': '2026-09-24T12:00:00+00:00', 'topics': [], 'score': 90 - number, 'hn_points': None,
            'media': None, 'processed': False, 'technical': False, 'greek_title': None, 'greek_summary': None, 'status': 'new'}


class Rule16ArgusStories(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mods = load_argus()

    def summarize(self, replies, items):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'items.json'
            path.write_text(json.dumps(items), encoding='utf-8')
            with mock.patch.object(self.mods['llm'], 'chat', side_effect=replies), \
                    mock.patch.object(sys, 'argv', ['summarize.py', '--file', str(path), '--limit', '10']), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.mods['summarize'].main()
            return json.loads(path.read_text(encoding='utf-8'))

    def test_broken_model_json_drops_the_story(self):
        raw = 'RAW-MODEL-TEXT this reply is not JSON at all'
        good = json.dumps({'greek_title': 'Good', 'greek_summary': 'Good summary', 'topics': ['t']})
        items = self.summarize([good, '{"problems": []}', raw], [story(1), story(2)])
        picked = self.mods['build_issue'].pick_items(items, 10)
        self.assertIn('story1', [it['id'] for it in picked], 'summarize.py: the valid story was lost')
        leaked = [key for key, value in items[1].items() if isinstance(value, str) and 'RAW-MODEL-TEXT' in value]
        self.assertEqual(leaked, [], f'pipeline/summarize.py: raw model text stored in {leaked}')
        self.assertNotIn('story2', [it['id'] for it in picked],
                         'pipeline/summarize.py + build_issue.py: a story with broken model JSON is still published')

    def test_story_url_is_the_collector_url(self):
        forged = 'https://model.invalid/made-up'
        reply = json.dumps({'greek_title': 'T', 'greek_summary': 'S', 'topics': [], 'url': forged, 'source_url': forged, 'link': forged})
        items = self.summarize([reply, '{"problems": []}'], [story(1)])
        payload = self.mods['build_issue'].build_issue_payload(items[0], '2026-W01', '2026-01-01', '2026-01-07')
        self.assertEqual(payload['url'], story(1)['url'], 'pipeline/build_issue.py: story URL is not the collector URL')
        html = self.mods['render'].item_block(payload)
        self.assertIn(story(1)['url'], html, 'pipeline/render.py: the collector URL is not rendered')
        self.assertNotIn(forged, json.dumps(items) + html, 'pipeline: a model-made URL was kept')

    def test_invalid_dates_are_omitted(self):
        bad = 'not-a-date'
        collect, render = self.mods['collect'], self.mods['render']
        with self.subTest('collect.parse_iso'):
            self.assertIsNone(collect.parse_iso(bad), 'pipeline/collect.py: parse_iso kept an invalid date')
        with self.subTest('collect.parse_date'):
            try:
                value = collect.parse_date(bad)
            except Exception as error:
                self.fail(f'pipeline/collect.py: parse_date raises {type(error).__name__} on an invalid date instead of omitting it')
            self.assertIsNone(value, 'pipeline/collect.py: parse_date kept an invalid date')
        item = {**story(1), 'published_at': bad, 'greek_title': 'T', 'greek_summary': 'S'}
        with self.subTest('render.item_block'):
            self.assertNotIn(bad, render.item_block(item), 'pipeline/render.py: _fmt_date prints an invalid date')
        issue = {'number': 1, 'week': '2026-W01', 'published_at': '2026-01-05T06:00:00+00:00', 'editorial': 'E', 'items': [item],
                 'day': '2026-01-05', 'date_from': '2026-01-01', 'date_to': '2026-01-07'}
        for name in ('render_rss', 'render_rss_daily'):
            with self.subTest(f'render.{name}'):
                entry = re.search(r'<item>.*?</item>', getattr(render, name)(issue), re.S).group(0)
                self.assertNotIn('<pubDate>', entry, f'pipeline/render.py: {name} invents a pubDate for an invalid date')
        with self.subTest('render.render_jsonfeed'):
            feed = json.loads(render.render_jsonfeed(issue))
            self.assertFalse(feed['items'][0].get('date_published'),
                             'pipeline/render.py: render_jsonfeed publishes an invalid date')


if __name__ == '__main__':
    unittest.main()
