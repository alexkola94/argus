#!/usr/bin/env python3
"""The review gate must see every story in full, and stories with no text never reach the model."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault('SITE_BASE_URL', 'https://argus.invalid')

import llm
import review_text
import summarize


def story(number, summary):
    return {'source': 'techcrunch', 'greek_title': 'Title %d' % number, 'greek_summary': summary,
            'url': 'https://example.invalid/%d' % number}


class ReviewParts(unittest.TestCase):
    def test_every_story_is_whole_and_inside_the_limit(self):
        items = [story(n, ('summary%d ' % n) * 100) for n in range(15)]
        parts = review_text.split({'editorial': 'Editorial text', 'items': items})
        joined = '\n'.join(parts)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(review_text.size(part) <= review_text.LIMIT for part in parts))
        for item in items:
            self.assertIn(item['greek_summary'].strip(), joined)
            self.assertIn(item['url'], joined)

    def test_a_story_too_long_to_review_stops_the_run(self):
        with self.assertRaises(ValueError):
            review_text.split({'items': [story(1, 'x' * 4000)]})

    def test_an_empty_issue_stops_the_run(self):
        with self.assertRaises(ValueError):
            review_text.split({'editorial': '', 'items': []})


class StoriesWithoutText(unittest.TestCase):
    def test_they_are_dropped_without_a_model_call(self):
        items = [{'id': 'a', 'source': 'hackernews', 'title': 'Only a title', 'text': None},
                 {'id': 'b', 'source': 'techcrunch', 'title': 'Has text', 'text': 'Body'}]
        reply = json.dumps({'greek_title': 'T', 'greek_summary': 'S', 'topics': []})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'items.json')
            path.write_text(json.dumps(items), encoding='utf-8')
            with mock.patch.object(llm, 'chat', return_value=reply) as chat, \
                    mock.patch.object(sys, 'argv', ['summarize.py', '--file', str(path), '--limit', '1']), \
                    contextlib.redirect_stderr(io.StringIO()):
                summarize.main()
            saved = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(chat.call_count, 1)
        self.assertEqual(saved[0]['status'], 'dropped')
        self.assertNotIn('greek_summary', saved[0])
        self.assertEqual(saved[1]['status'], 'summarized')


if __name__ == '__main__':
    unittest.main()
