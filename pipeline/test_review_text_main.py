#!/usr/bin/env python3
"""In-memory coverage of review_text.main headers, parts, and write suppression."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import review_text

REVIEWER_LIMIT = 3500
ISSUE_PATH = 'memory-issue.json'
OUT_DIR = 'memory-out'


def story(number, summary):
    return {
        'source': 'techcrunch',
        'greek_title': 'Τίτλος %d' % number,
        'greek_summary': summary,
        'url': 'https://example.invalid/main-%d' % number,
    }


def bulky_issue():
    return {
        'editorial': 'Συνθετικό editorial για το main.',
        'items': [
            story(n, 'MAIN_SUMMARY_%d ' % n + ('σώμα ιστορίας ' * 90))
            for n in range(1, 6)
        ],
    }


class MemoryPath:
    files = {}
    writes = []

    def __init__(self, *parts):
        self.path = '/'.join(str(part).replace('\\', '/') for part in parts)

    def read_text(self, encoding='utf-8'):
        if self.path not in self.files:
            raise AssertionError('unexpected read: %s' % self.path)
        return self.files[self.path]

    def write_text(self, text, encoding='utf-8'):
        self.writes.append(self.path)
        self.files[self.path] = text


class ReviewMain(unittest.TestCase):
    def setUp(self):
        MemoryPath.files = {}
        MemoryPath.writes = []

    def run_main(self, issue, english=False):
        MemoryPath.files[ISSUE_PATH] = json.dumps(issue, ensure_ascii=False)
        argv = ['review_text.py']
        if english:
            argv.append('--english')
        argv.extend([ISSUE_PATH, OUT_DIR])
        with mock.patch.object(review_text.sys, 'argv', argv), \
                mock.patch.object(review_text, 'Path', MemoryPath):
            review_text.main()

    def written_parts(self):
        names = ['%s/part-%02d.txt' % (OUT_DIR, n) for n in range(1, len(MemoryPath.writes) + 1)]
        self.assertEqual(MemoryPath.writes, names)
        return [MemoryPath.files[name] for name in names]

    def assert_parts(self, issue, english):
        parts = self.written_parts()
        self.assertGreater(len(parts), 1)
        brief = review_text.ENGLISH_BRIEF if english else ''
        joined = '\n'.join(parts)
        for number, text in enumerate(parts, 1):
            header = brief + 'Part %d of %d of one issue. The other stories are reviewed separately.\n' % (
                number, len(parts))
            self.assertTrue(text.startswith(header))
            if english:
                self.assertTrue(text.startswith(review_text.ENGLISH_BRIEF))
            else:
                self.assertFalse(text.startswith(review_text.ENGLISH_BRIEF))
            self.assertLessEqual(review_text.size(text), REVIEWER_LIMIT)
        self.assertIn(issue['editorial'], joined)
        positions = []
        for item in issue['items']:
            summary = item['greek_summary'].strip()
            self.assertEqual(joined.count(summary), 1)
            self.assertIn(item['url'], joined)
            self.assertIn(item['greek_title'], joined)
            positions.append(joined.index(summary))
        self.assertEqual(positions, sorted(positions))

    def test_default_main_writes_numbered_parts_without_the_english_brief(self):
        issue = bulky_issue()
        self.run_main(issue, english=False)
        self.assert_parts(issue, english=False)

    def test_english_main_prefixes_the_brief_and_keeps_every_story_once(self):
        issue = bulky_issue()
        self.run_main(issue, english=True)
        self.assert_parts(issue, english=True)

    def test_oversized_payload_writes_nothing(self):
        issue = {'editorial': 'Σύντομο.', 'items': [story(1, 'υπερβολικό ' * 800)]}
        MemoryPath.files[ISSUE_PATH] = json.dumps(issue, ensure_ascii=False)
        with mock.patch.object(review_text.sys, 'argv', ['review_text.py', ISSUE_PATH, OUT_DIR]), \
                mock.patch.object(review_text, 'Path', MemoryPath):
            with self.assertRaises(ValueError):
                review_text.main()
        self.assertEqual(MemoryPath.writes, [])
        self.assertEqual(set(MemoryPath.files), {ISSUE_PATH})


if __name__ == '__main__':
    unittest.main()
