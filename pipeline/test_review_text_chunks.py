#!/usr/bin/env python3
"""Chunk bounds, whitespace, and story preservation for review_text pure helpers."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import review_text

INDEX_INTRO = '\n\nThe stories of this issue (source, title, URL), each reviewed in full in its own part:\n'


def story(summary, title='Title', source='techcrunch', url='https://example.invalid/1'):
    return {
        'source': source,
        'greek_title': title,
        'greek_summary': summary,
        'url': url,
    }


def item_of_size(target, **kwargs):
    item = story('x', **kwargs)
    block = review_text.blocks({'items': [item]})[0]
    pad = target - review_text.size(block)
    if pad < 0:
        raise AssertionError('target %d is below the story block baseline %d' % (target, review_text.size(block)))
    item = story('x' + ('y' * pad), **kwargs)
    block = review_text.blocks({'items': [item]})[0]
    if review_text.size(block) != target:
        raise AssertionError('constructed size %d, wanted %d' % (review_text.size(block), target))
    return item


def index_candidate(issue, width):
    editorial = (issue.get('editorial') or '').strip()
    index = '\n'.join(
        '- [%s] %s: %s' % (
            it.get('source') or '',
            review_text.short(it.get('greek_title') or it.get('title') or '', width),
            it.get('url') or '',
        )
        for it in issue.get('items', [])
    )
    return editorial + (INDEX_INTRO + index if index else '')


class SizeAndShort(unittest.TestCase):
    def test_size_collapses_whitespace_runs_without_stripping_ends(self):
        self.assertEqual(review_text.size('a\n\nb'), 3)
        self.assertEqual(review_text.size('a   b'), 3)
        self.assertEqual(review_text.size('  a  '), 3)
        self.assertEqual(review_text.size('hello'), 5)

    def test_trailing_space_is_a_separate_size_boundary(self):
        self.assertEqual(review_text.size('hello'), 5)
        self.assertEqual(review_text.size('hello '), 6)
        self.assertEqual(review_text.size('hello\n'), 6)
        self.assertEqual(review_text.size('hello  '), 6)

    def test_short_collapses_whitespace_and_truncates_to_width(self):
        self.assertEqual(review_text.short('  hello   world  ', None), 'hello world')
        self.assertEqual(review_text.short('abcdefghij', 5), 'abcd…')
        self.assertEqual(review_text.short('hello', 5), 'hello')
        self.assertEqual(review_text.short('ab cd ef', 5), 'ab c…')


class ChunkBounds(unittest.TestCase):
    def test_a_block_of_exact_limit_is_kept(self):
        item = item_of_size(110, url='https://example.invalid/exact')
        parts = review_text.split({'items': [item]}, 110)
        self.assertEqual(len(parts), 1)
        self.assertEqual(review_text.size(parts[0]), 110)
        self.assertIn(item['greek_summary'], parts[0])
        self.assertIn(item['url'], parts[0])

    def test_a_block_one_over_the_limit_stops_the_run(self):
        item = item_of_size(111, url='https://example.invalid/over')
        with self.assertRaises(ValueError):
            review_text.split({'items': [item]}, 110)

    def test_two_blocks_that_fit_apart_but_not_together_become_two_parts(self):
        first = item_of_size(110, title='One', url='https://example.invalid/one')
        second = item_of_size(110, title='Two', url='https://example.invalid/two')
        joined = '\n'.join(review_text.blocks({'items': [first, second]}))
        self.assertGreater(review_text.size(joined), 160)
        parts = review_text.split({'items': [first, second]}, 160)
        self.assertEqual(len(parts), 2)
        self.assertTrue(all(review_text.size(part) <= 160 for part in parts))
        self.assertIn(first['url'], parts[0])
        self.assertIn(second['url'], parts[1])
        self.assertIn(first['greek_summary'], parts[0])
        self.assertIn(second['greek_summary'], parts[1])

    def test_two_blocks_stay_together_when_the_joined_collapsed_size_fits(self):
        first = item_of_size(110, title='One', url='https://example.invalid/one')
        second = item_of_size(110, title='Two', url='https://example.invalid/two')
        blocks = review_text.blocks({'items': [first, second]})
        joined_size = review_text.size(blocks[0] + '\n' + blocks[1])
        parts = review_text.split({'items': [first, second]}, joined_size)
        self.assertEqual(len(parts), 1)
        self.assertEqual(review_text.size(parts[0]), joined_size)
        self.assertIn(first['url'], parts[0])
        self.assertIn(second['url'], parts[0])


class WhitespaceAndStoryLoss(unittest.TestCase):
    def test_internal_summary_spacing_is_kept_in_the_review_part(self):
        item = story('  hello   world  ', url='https://example.invalid/space')
        parts = review_text.split({'items': [item]}, 200)
        self.assertEqual(len(parts), 1)
        self.assertIn('hello   world', parts[0])
        self.assertNotIn('  hello', parts[0])
        self.assertIn(item['url'], parts[0])

    def test_whitespace_only_editorial_does_not_drop_stories(self):
        items = [
            story('Πρώτη ιστορία', title='A', url='https://example.invalid/a'),
            story('Δεύτερη ιστορία', title='B', url='https://example.invalid/b'),
        ]
        parts = review_text.split({'editorial': '   \n  ', 'items': items}, 400)
        joined = '\n'.join(parts)
        for item in items:
            self.assertIn(item['greek_summary'], joined)
            self.assertIn(item['url'], joined)
            self.assertIn(item['greek_title'], joined)

    def test_index_fallback_still_keeps_every_story_in_full(self):
        items = [
            story('Σώμα άλφα', title='Alpha story title that is long', url='https://example.invalid/alpha'),
            story('Σώμα βήτα', title='Beta story title that is long', url='https://example.invalid/beta'),
        ]
        issue = {'editorial': 'Σύντομο editorial.', 'items': items}
        story_sizes = [review_text.size(review_text.blocks({'items': [item]})[0]) for item in items]
        limit = max(story_sizes)
        self.assertLessEqual(review_text.size(issue['editorial']), limit)
        for item, story_size in zip(items, story_sizes):
            self.assertLessEqual(story_size, limit)
            alone = review_text.split({'items': [item]}, limit)
            self.assertEqual(len(alone), 1)
            self.assertIn(item['greek_summary'], alone[0])
            self.assertIn(item['url'], alone[0])
            self.assertIn(item['greek_title'], alone[0])
        for width in (None, 70, 40):
            self.assertGreater(review_text.size(index_candidate(issue, width)), limit)
        blocks = review_text.blocks(issue, limit)
        self.assertEqual(blocks[0], issue['editorial'])
        parts = review_text.split(issue, limit)
        joined = '\n'.join(parts)
        self.assertIn(issue['editorial'], joined)
        for item in items:
            self.assertIn(item['greek_summary'], joined)
            self.assertIn(item['url'], joined)
            self.assertIn(item['greek_title'], joined)

    def test_a_missing_summary_still_emits_title_and_url(self):
        item = {'source': 's', 'title': 'Only title', 'url': 'https://example.invalid/none'}
        parts = review_text.split({'items': [item]}, 200)
        self.assertEqual(len(parts), 1)
        self.assertIn('Only title', parts[0])
        self.assertIn(item['url'], parts[0])

    def test_greek_editorial_long_index_with_english_brief_reserved_keeps_every_story(self):
        reserved = review_text.LIMIT - review_text.size(review_text.ENGLISH_BRIEF)
        items = [
            story(
                'SUMMARY_ALPHA_ONCE ' + ('σώμα άλφα ' * 160),
                title='Πολύ μακρύς ελληνικός τίτλος ιστορίας άλφα που πρέπει να μείνει ολόκληρος στο review',
                url='https://example.invalid/alpha-long',
            ),
            story(
                'SUMMARY_BETA_ONCE ' + ('σώμα βήτα ' * 160),
                title='Πολύ μακρύς ελληνικός τίτλος ιστορίας βήτα που πρέπει να μείνει ολόκληρος στο review',
                url='https://example.invalid/beta-long',
            ),
            story(
                'SUMMARY_GAMMA_ONCE ' + ('σώμα γάμμα ' * 160),
                title='Πολύ μακρύς ελληνικός τίτλος ιστορίας γάμμα που πρέπει να μείνει ολόκληρος στο review',
                url='https://example.invalid/gamma-long',
            ),
        ]
        issue = {'editorial': 'Ελληνικό editorial για το τρέχον τεύχος.', 'items': items}
        self.assertGreater(review_text.size(review_text.ENGLISH_BRIEF), 0)
        self.assertLess(reserved, review_text.LIMIT)
        for item in items:
            self.assertGreater(len(item['greek_title']), 70)
            block_size = review_text.size(review_text.blocks({'items': [item]})[0])
            self.assertLessEqual(block_size, reserved)
            self.assertGreater(block_size, reserved // 3)
        parts = review_text.split(issue, reserved)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(review_text.size(part) <= reserved for part in parts))
        joined = '\n'.join(parts)
        self.assertIn(issue['editorial'], joined)
        positions = []
        for item in items:
            self.assertEqual(joined.count(item['greek_summary'].strip()), 1)
            self.assertIn(item['url'], joined)
            self.assertIn(item['greek_title'], joined)
            positions.append(joined.index(item['greek_summary'].strip()))
        self.assertEqual(positions, sorted(positions))

    def _long_title_issue(self):
        items = [
            story(
                'Σύντομη σύνοψη %d.' % n,
                title=('Τίτλος ιστορίας %d ' % n) + ('μακρύς ' * 12),
                url='https://example.invalid/long-%d' % n,
            )
            for n in range(1, 9)
        ]
        return {'editorial': 'Ελληνικό editorial.', 'items': items}

    def test_index_width_70_is_used_when_full_titles_exceed_the_limit(self):
        issue = self._long_title_issue()
        full = review_text.size(index_candidate(issue, None))
        mid = review_text.size(index_candidate(issue, 70))
        self.assertGreater(full, mid)
        limit = mid
        self.assertGreater(full, limit)
        self.assertLessEqual(mid, limit)
        for item in issue['items']:
            self.assertGreater(len(item['greek_title'].strip()), 70)
            self.assertLessEqual(review_text.size(review_text.blocks({'items': [item]})[0]), limit)
        first = review_text.blocks(issue, limit)[0]
        self.assertIn(INDEX_INTRO.strip(), first)
        self.assertIn('…', first)
        self.assertLessEqual(review_text.size(first), limit)
        self.assertNotEqual(first, issue['editorial'])

    def test_index_width_40_is_used_when_width_70_still_exceeds_the_limit(self):
        issue = self._long_title_issue()
        mid = review_text.size(index_candidate(issue, 70))
        narrow = review_text.size(index_candidate(issue, 40))
        self.assertGreater(mid, narrow)
        limit = narrow
        self.assertGreater(mid, limit)
        self.assertLessEqual(narrow, limit)
        for item in issue['items']:
            self.assertLessEqual(review_text.size(review_text.blocks({'items': [item]})[0]), limit)
        first = review_text.blocks(issue, limit)[0]
        self.assertIn(INDEX_INTRO.strip(), first)
        self.assertIn('…', first)
        self.assertLessEqual(review_text.size(first), limit)
        for item in issue['items']:
            full_title = item['greek_title'].strip()
            self.assertNotIn(full_title, first)
            self.assertIn(full_title[:20], first)

    def test_width_40_index_split_across_parts_keeps_complete_stories(self):
        items = [
            story(
                'COMPLETE_SUMMARY_%d ' % n + ('πλήρες σώμα ' * 24),
                title=('Μακρύς τίτλος %d ' % n) + ('εκτενής ' * 10),
                url='https://example.invalid/part-%d' % n,
            )
            for n in range(1, 9)
        ]
        issue = {'editorial': 'Ελληνικό editorial πολλαπλών μερών.', 'items': items}
        full = review_text.size(index_candidate(issue, None))
        mid = review_text.size(index_candidate(issue, 70))
        narrow = review_text.size(index_candidate(issue, 40))
        limit = narrow
        self.assertGreater(full, limit)
        self.assertGreater(mid, limit)
        self.assertLessEqual(narrow, limit)
        for item in items:
            self.assertGreater(len(item['greek_title'].strip()), 70)
            self.assertLessEqual(review_text.size(review_text.blocks({'items': [item]})[0]), limit)
        first = review_text.blocks(issue, limit)[0]
        self.assertIn('…', first)
        for item in items:
            self.assertNotIn(item['greek_title'].strip(), first)
        parts = review_text.split(issue, limit)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(review_text.size(part) <= limit for part in parts))
        joined = '\n'.join(parts)
        positions = []
        for item in items:
            summary = item['greek_summary'].strip()
            self.assertEqual(joined.count(summary), 1)
            self.assertIn(item['greek_title'].strip(), joined)
            self.assertIn(item['url'], joined)
            positions.append(joined.index(summary))
        self.assertEqual(positions, sorted(positions))

    def test_editorial_only_issue_has_no_story_index(self):
        parts = review_text.split({'editorial': 'Μόνο editorial.', 'items': []})
        self.assertEqual(parts, ['Μόνο editorial.'])
        self.assertNotIn(INDEX_INTRO.strip(), parts[0])

    def test_oversized_editorial_is_rejected_at_the_english_budget(self):
        reserved = review_text.LIMIT - review_text.size(review_text.ENGLISH_BRIEF)
        editorial = 'Ε' * (reserved + 1)
        self.assertEqual(review_text.size(editorial), reserved + 1)
        with self.assertRaises(ValueError):
            review_text.split({'editorial': editorial, 'items': [story('Σύντομη ιστορία')]}, reserved)


if __name__ == '__main__':
    unittest.main()
