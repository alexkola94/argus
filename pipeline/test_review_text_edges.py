#!/usr/bin/env python3
"""Non-duplicate edge coverage for argus/pipeline/review_text.py:
- short() rstrip before ellipsis when cut falls on whitespace
- blocks() index fallback to `title` and missing source/url with editorial
- main() 10+ parts (%02d naming, Part 10+ of N header, <= 3500 reviewer cap under --english)
- main() bad argv exits with usage message and writes nothing.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import review_text

REVIEWER_LIMIT = 3500
ISSUE_PATH = 'edge-issue.json'
OUT_DIR = 'edge-out'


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


class ReviewTextEdges(unittest.TestCase):
    def setUp(self):
        MemoryPath.files = {}
        MemoryPath.writes = []

    def test_short_strips_trailing_space_before_ellipsis(self):
        self.assertEqual(review_text.short('abc   def', 5), 'abc…')
        self.assertEqual(review_text.short('ab  cd', 4), 'ab…')

    def test_blocks_index_falls_back_to_title_and_handles_missing_source_and_url(self):
        issue = {
            'editorial': 'Σύντομη εισαγωγή.',
            'items': [{'title': 'English Fallback Title'}],
        }
        blocks = review_text.blocks(issue)
        self.assertEqual(len(blocks), 2)
        self.assertIn('- [] English Fallback Title: ', blocks[0])
        self.assertIn('- [] English Fallback Title: \n   URL: ', blocks[1])

    def test_main_english_handles_double_digit_parts_within_3500_cap(self):
        items = [
            {
                'source': 'feed',
                'greek_title': 'Ιστορία %02d' % n,
                'greek_summary': 'TENPLUS_%02d ' % n + ('αβγδεζηθικ ' * 180),
                'url': 'https://example.invalid/s/%02d' % n,
            }
            for n in range(1, 12)
        ]
        issue = {'editorial': 'Editorial.', 'items': items}
        MemoryPath.files[ISSUE_PATH] = json.dumps(issue, ensure_ascii=False)
        with mock.patch.object(review_text.sys, 'argv', ['review_text.py', '--english', ISSUE_PATH, OUT_DIR]), \
                mock.patch.object(review_text, 'Path', MemoryPath):
            review_text.main()

        total = len(MemoryPath.writes)
        self.assertGreaterEqual(total, 10)
        expected_names = ['%s/part-%02d.txt' % (OUT_DIR, n) for n in range(1, total + 1)]
        self.assertEqual(MemoryPath.writes, expected_names)
        for number, name in enumerate(expected_names, 1):
            text = MemoryPath.files[name]
            self.assertTrue(text.startswith(review_text.ENGLISH_BRIEF))
            self.assertIn('Part %d of %d of one issue.' % (number, total), text)
            self.assertLessEqual(review_text.size(text), REVIEWER_LIMIT)

    def test_main_rejects_wrong_argument_count_without_writing(self):
        with mock.patch.object(review_text.sys, 'argv', ['review_text.py', ISSUE_PATH]), \
                mock.patch.object(review_text, 'Path', MemoryPath):
            with self.assertRaises(SystemExit) as ctx:
                review_text.main()
        self.assertIn('usage:', str(ctx.exception))
        self.assertEqual(MemoryPath.writes, [])


if __name__ == '__main__':
    unittest.main()
