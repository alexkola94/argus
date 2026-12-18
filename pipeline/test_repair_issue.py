#!/usr/bin/env python3
"""The repair pass may only delete, attribute or soften: a change that brings a new fact is refused. The drop-only pass
cuts stories without changing their text. Cuts stay within MAX_DROP stories in total and MIN_KEEP stories left."""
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


def issue(filler=0):
    """Two real stories, then filler stories so a cut can leave MIN_KEEP."""
    it = base()
    it['items'] += [{'source': 'blog', 'title': 'Filler %d' % n, 'greek_title': 'Θέμα %d' % n,
                     'greek_summary': 'Μια ανακοίνωση %d.' % n, 'url': 'https://b.invalid/%d' % n} for n in range(filler)]
    return it


def base():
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
        it = issue(7)
        it['stats'] = {'items_included': 9, 'technical': 0, 'per_source': {'google': 1, 'papers': 1, 'blog': 7}}
        changed = repair_issue.apply(it, {'drop': [0]})
        self.assertEqual(changed, ['dropped story 0'])
        self.assertEqual([s['source'] for s in it['items']][:2], ['papers', 'blog'])
        self.assertEqual(it['stats']['items_included'], 8)
        self.assertEqual(it['stats']['per_source'], {'papers': 1, 'blog': 7})
        self.assertEqual(it['dropped'], ['Gemini 4 Live'])

    def test_w50_refused_rewrite_stays_then_drop_only_cuts_exactly_that_story(self):
        # 2026-W50: the rewrite of one blocked story added a name, so it kept its old text and the issue stayed blocked.
        it = issue(8)
        old = dict(it['items'][0])
        changed = repair_issue.apply(it, {'items': [
            {'n': 0, 'greek_title': 'Gemini 4 Live', 'greek_summary': 'Σύμφωνα με το Ars Technica, σε 12 χώρες.'},
            {'n': 1, 'greek_title': 'PokeWorld', 'greek_summary': 'Οι συγγραφείς αναφέρουν ότι μελετούν τα μοντέλα κόσμου.'}]})
        self.assertEqual(changed, ['story 1'])
        self.assertEqual(it['items'][0], old)
        self.assertNotIn('dropped', it)
        with tempfile.TemporaryDirectory() as tmp:
            cand, out = Path(tmp, 'c.json'), Path(tmp, 'review-2.out')
            cand.write_text(json.dumps(it, ensure_ascii=False), encoding='utf-8')
            out.write_text('REVIEW part-02.txt -> verdict: fix\n  [3|blocking] The Gemini item has no concrete figure.\n',
                           encoding='utf-8')
            with mock.patch.object(repair_issue.llm, 'chat', return_value='{"drop": [0]}'), \
                    mock.patch.object(sys, 'argv', ['repair_issue.py', '--drop-only', str(cand), str(out)]):
                repair_issue.main()
            after = json.loads(cand.read_text(encoding='utf-8'))
        self.assertEqual(after['dropped'], ['Gemini 4 Live'])
        self.assertEqual([s['title'] for s in after['items']], [s['title'] for s in it['items'][1:]])

    def test_never_more_than_three_cuts_in_total(self):
        it = issue(10)
        it['dropped'] = ['Παλιό 1', 'Παλιό 2']
        before = json.dumps(it, ensure_ascii=False)
        self.assertEqual(repair_issue.apply(it, {'drop': [2, 3]}), [])
        self.assertEqual(json.dumps(it, ensure_ascii=False), before)
        self.assertEqual(repair_issue.apply(it, {'drop': [2]}), ['dropped story 2'])
        self.assertEqual(it['dropped'], ['Παλιό 1', 'Παλιό 2', 'Θέμα 0'])
        self.assertEqual(repair_issue.apply(it, {'drop': [2]}), [])

    def test_never_fewer_than_eight_stories_left(self):
        it = issue(6)
        before = json.dumps(it, ensure_ascii=False)
        self.assertEqual(repair_issue.apply(it, {'drop': [0]}), [])
        self.assertEqual(repair_issue.apply(it, {'drop': [0]}, drop_only=True), [])
        self.assertEqual(json.dumps(it, ensure_ascii=False), before)

    def test_drop_only_never_changes_a_storys_text(self):
        it = issue(8)
        texts = [(s['greek_title'], s['greek_summary']) for s in it['items']]
        changed = repair_issue.apply(it, {
            'items': [{'n': 1, 'greek_title': 'PokeWorld', 'greek_summary': 'Οι συγγραφείς αναφέρουν.'},
                      {'n': 2, 'greek_title': 'Θέμα 0', 'greek_summary': 'Μια ανακοίνωση.'}],
            'drop': [0]}, drop_only=True)
        self.assertEqual(changed, ['dropped story 0'])
        self.assertEqual([(s['greek_title'], s['greek_summary']) for s in it['items']], texts[1:])

    def test_drop_only_takes_the_intro_without_the_cut_story(self):
        it = issue(8)
        changed = repair_issue.apply(it, {'drop': [0], 'editorial': 'Οι ειδήσεις αφορούν δεδομένα.'}, drop_only=True)
        self.assertEqual(changed, ['dropped story 0', 'intro'])
        self.assertEqual(it['editorial'], 'Οι ειδήσεις αφορούν δεδομένα.')

    def test_drop_only_refuses_an_intro_with_a_new_fact_but_still_cuts(self):
        it = issue(8)
        editorial = it['editorial']
        changed = repair_issue.apply(it, {'drop': [0], 'editorial': 'Η OpenAI απάντησε.'}, drop_only=True)
        self.assertEqual(changed, ['dropped story 0'])
        self.assertEqual(it['editorial'], editorial)
        self.assertEqual(it['dropped'], ['Gemini 4 Live'])

    def test_drop_only_leaves_the_intro_when_the_cut_is_refused(self):
        it = issue(6)
        before = json.dumps(it, ensure_ascii=False)
        self.assertEqual(repair_issue.apply(it, {'drop': [0], 'editorial': 'Οι ειδήσεις αφορούν δεδομένα.'},
                                            drop_only=True), [])
        self.assertEqual(json.dumps(it, ensure_ascii=False), before)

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

    def test_the_repair_prompt_drops_only_stories_with_a_blocking_finding(self):
        # 2026-W51: a story with only a minor finding was cut, and no cut was left for the blocked one.
        prompt = repair_issue.prompts.repair(issue(), repair_issue.findings(REVIEW_OUT))
        self.assertIn('- [2|blocking] "Η εργασία', prompt)
        self.assertIn('- [1|minor] The Gemini item', prompt)
        self.assertIn('Το [n|blocking] σταματά το τεύχος, το [n|minor]', prompt)
        self.assertIn('Στο drop μπαίνει μόνο θέμα που το αφορά σχόλιο blocking', prompt)
        self.assertIn('μόνο σχόλια minor μένει πάντα στο τεύχος', prompt)
        self.assertNotIn('ή βγάλε το θέμα με drop', prompt)

    def test_main_drop_only_sends_only_blocking_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            cand, out = Path(tmp, 'c.json'), Path(tmp, 'review.out')
            cand.write_text(json.dumps(issue(8), ensure_ascii=False), encoding='utf-8')
            out.write_text(REVIEW_OUT, encoding='utf-8')
            with mock.patch.object(repair_issue.llm, 'chat', return_value='{"drop": [1]}') as chat, \
                    mock.patch.object(sys, 'argv', ['repair_issue.py', '--drop-only', str(cand), str(out)]):
                repair_issue.main()
            prompt = chat.call_args[0][0][0]['content']
            self.assertIn('[2|blocking]', prompt)
            self.assertNotIn('[1|minor]', prompt)
            written = json.loads(cand.read_text(encoding='utf-8'))
            self.assertEqual(written['dropped'], ['PokeWorld'])
            self.assertEqual(len(written['items']), 9)


class EditorialIndex(unittest.TestCase):
    def test_the_intro_part_lists_every_story_url(self):
        parts = review_text.split(issue())
        self.assertIn('https://g.invalid/1', parts[0].split('- [google] Gemini 4 Live: Η Google')[0])
        self.assertIn('https://p.invalid/2', parts[0].split('- [google] Gemini 4 Live: Η Google')[0])


if __name__ == '__main__':
    unittest.main()
