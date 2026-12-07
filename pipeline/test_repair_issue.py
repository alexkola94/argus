#!/usr/bin/env python3
"""The repair pass may only delete, attribute or soften: a change that brings a new fact is refused."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault('SITE_BASE_URL', 'https://argus.invalid')

import repair_issue
import review_text

REVIEW_OUT = """REVIEW /tmp/x/part-01.txt (article, argus) -> verdict: fix
  [5|blocking] "οπότε και οι δύο ειδήσεις αφορούν" is the editor's own link.
  [1|minor] The Gemini item never states the three trends.
REVIEW /tmp/x/part-02.txt (article, argus) -> verdict: fix
  [2|blocking] "Η εργασία μελετά για πρώτη φορά" needs attribution.
"""


def issue():
    return {'editorial': 'Η Google παρουσίασε το Gemini 4 (google). Οπότε και οι δύο ειδήσεις αφορούν δεδομένα.',
            'items': [{'source': 'google', 'title': 'Gemini 4 Live', 'greek_title': 'Gemini 4 Live',
                       'greek_summary': 'Η Google παρουσίασε το Gemini 4 Live σε 12 χώρες.', 'url': 'https://g.invalid/1'},
                      {'source': 'papers', 'title': 'PokeWorld', 'greek_title': 'PokeWorld',
                       'greek_summary': 'Η εργασία μελετά για πρώτη φορά τα μοντέλα κόσμου.', 'url': 'https://p.invalid/2'}]}


class Findings(unittest.TestCase):
    def test_blocking_first_from_every_part(self):
        notes = repair_issue.findings(REVIEW_OUT)
        self.assertEqual(len(notes), 3)
        self.assertTrue(notes[0].startswith('[5|blocking]') and notes[1].startswith('[2|blocking]'))
        self.assertTrue(notes[2].startswith('[1|minor]'))


class Apply(unittest.TestCase):
    def test_softening_and_attribution_are_kept(self):
        it = issue()
        changed = repair_issue.apply(it, {
            'editorial': 'Η Google παρουσίασε το Gemini 4 Live (google).',
            'items': [{'n': 1, 'greek_title': 'PokeWorld',
                       'greek_summary': 'Οι συγγραφείς αναφέρουν ότι μελετούν πρώτοι τα μοντέλα κόσμου.'}]})
        self.assertEqual(changed, ['intro', 'story 1'])
        self.assertNotIn('Οπότε', it['editorial'])
        self.assertIn('Οι συγγραφείς', it['items'][1]['greek_summary'])

    def test_a_new_number_name_or_link_is_refused(self):
        it = issue()
        before = json.dumps(it, ensure_ascii=False)
        changed = repair_issue.apply(it, {
            'editorial': 'Η Google παρουσίασε το Gemini 4 Live σε 40 χώρες (google).',
            'items': [{'n': 0, 'greek_title': 'Gemini 4 Live', 'greek_summary': 'Η OpenAI απάντησε την ίδια μέρα.'},
                      {'n': 1, 'greek_title': 'PokeWorld', 'greek_summary': 'Δες https://evil.invalid'},
                      {'n': 9, 'greek_title': 'x', 'greek_summary': 'y'}]})
        self.assertEqual(changed, [])
        self.assertEqual(json.dumps(it, ensure_ascii=False), before)

    def test_a_story_with_nothing_concrete_can_leave(self):
        it = issue()
        it['stats'] = {'items_included': 2, 'technical': 0, 'per_source': {'google': 1, 'papers': 1}}
        changed = repair_issue.apply(it, {'drop': [0]})
        self.assertEqual(changed, ['dropped story 0'])
        self.assertEqual([s['source'] for s in it['items']], ['papers'])
        self.assertEqual(it['stats']['items_included'], 1)
        self.assertEqual(it['stats']['per_source'], {'papers': 1})

    def test_never_drops_every_story_or_too_many(self):
        it = issue()
        self.assertEqual(repair_issue.apply(it, {'drop': [0, 1]}), [])
        self.assertEqual(len(it['items']), 2)

    def test_main_writes_the_candidate_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            cand, out = Path(tmp, 'c.json'), Path(tmp, 'review.out')
            cand.write_text(json.dumps(issue(), ensure_ascii=False), encoding='utf-8')
            out.write_text(REVIEW_OUT, encoding='utf-8')
            reply = '```json\n{"editorial": "Η Google παρουσίασε το Gemini 4 Live (google).", "items": []}\n```'
            with mock.patch.object(repair_issue.llm, 'chat', return_value=reply) as chat, \
                    mock.patch.object(sys, 'argv', ['repair_issue.py', str(cand), str(out)]):
                repair_issue.main()
            self.assertEqual(chat.call_count, 1)
            self.assertIn('Gemini 4 Live (google)', json.loads(cand.read_text(encoding='utf-8'))['editorial'])


class EditorialIndex(unittest.TestCase):
    def test_the_intro_part_lists_every_story_url(self):
        parts = review_text.split(issue())
        self.assertIn('https://g.invalid/1', parts[0].split('- [google] Gemini 4 Live: Η Google')[0])
        self.assertIn('https://p.invalid/2', parts[0].split('- [google] Gemini 4 Live: Η Google')[0])


if __name__ == '__main__':
    unittest.main()
