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
        reply = json.dumps({'greek_title': 'T', 'greek_summary': 'S', 'topics': [], 'problems': []})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'items.json')
            path.write_text(json.dumps(items), encoding='utf-8')
            with mock.patch.object(llm, 'chat', return_value=reply) as chat, \
                    mock.patch.object(sys, 'argv', ['summarize.py', '--file', str(path), '--limit', '1']), \
                    contextlib.redirect_stderr(io.StringIO()):
                summarize.main()
            saved = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(chat.call_count, 2)  # the summary and its check, both for the story with text
        self.assertNotIn('Only a title', str(chat.call_args_list))
        self.assertEqual(saved[0]['status'], 'dropped')
        self.assertNotIn('greek_summary', saved[0])
        self.assertEqual(saved[1]['status'], 'summarized')


class SummaryLimit(unittest.TestCase):
    """2026-W51: summaries cut at 1000 characters in the middle of a word blocked the issue."""

    def summary(self, text):
        reply = json.dumps({'greek_title': 'T', 'greek_summary': text, 'topics': []})
        with mock.patch.object(llm, 'chat', return_value=reply):
            return summarize.summarize_item({'source': 's', 'title': 't', 'text': 'x'})['greek_summary']

    def first(self, end):
        """A 900-character opening sentence that finishes with `end`."""
        return ('λέξη ' * 200)[:900 - len(end)] + end

    def test_up_to_the_limit_it_stays_as_it_is(self):
        for text in ('Σύντομο κείμενο χωρίς τελεία ', 'λέξη ' * 200):
            self.assertEqual(self.summary(text), text)

    def test_a_cut_word_takes_its_whole_sentence_with_it(self):
        for end in (' τέλος.', ' «τέλος.»', ' (τέλος).', ' τέλος;', ' τέλος\u037e', ' τέλος!', ' 4.5.', ' Qwen3.5-35B-A3B.'):
            text = self.first(end) + ' Με το finetuned ' + 'μοντέλο ' * 30
            self.assertEqual(self.summary(text), self.first(end))

    def test_a_sentence_that_ends_exactly_at_the_limit_is_kept(self):
        text = self.first(' τέλος.') + ' Ω' + 'α' * 97 + '.'
        self.assertEqual(len(text), 1000)
        self.assertEqual(self.summary(text + ' Και άλλο.'), text)

    def test_dots_inside_a_sentence_are_not_its_end(self):
        for inside in ('83,4% και 4.5 μονάδες', 'το Qwen3.5-35B-A3B', 'π.χ. GPT', '(π.χ. GPT)', 'δηλ. Google',
                       '12 εκατ. Ευρώ', 'U.S. Army', 'J. Smith', 'πρώτα· Μετά'):
            text = self.first(' τέλος.') + ' Το ' + inside + ' ' + 'μοντέλο ' * 30
            self.assertEqual(self.summary(text), self.first(' τέλος.'), inside)

    def test_a_decimal_split_by_the_limit_is_not_an_end(self):
        text = self.first(' τέλος.') + ' Το ' + 'α' * 93 + ' 4.5 μονάδες.'
        self.assertEqual(text[:1000][-2:], '4.')
        self.assertEqual(self.summary(text), self.first(' τέλος.'))

    def test_without_a_sentence_end_it_stops_at_a_whole_word(self):
        self.assertEqual(self.summary('μοντέλο ' * 200), ('μοντέλο ' * 125).strip() + '…')
        self.assertEqual(self.summary('α' * 1200), 'α' * 999 + '…')


if __name__ == '__main__':
    unittest.main()
