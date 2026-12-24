#!/usr/bin/env python3
"""Property checks that each story stays whole inside one review part."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import review_text


def collapsed_size(text):
    collapsed = []
    previous_space = False
    for char in text:
        if char.isspace():
            if not previous_space:
                collapsed.append(' ')
                previous_space = True
        else:
            collapsed.append(char)
            previous_space = False
    return len(''.join(collapsed))


def story(sentinel, summary, title, source, url):
    return {
        'source': source,
        'greek_title': title,
        'greek_summary': summary,
        'url': url,
        'sentinel': sentinel,
    }


def story_block(item):
    return '- [%s] %s: %s\n   URL: %s' % (
        item['source'],
        item['greek_title'],
        item['greek_summary'].strip(),
        item['url'],
    )


ISSUE = {
    'items': [
        story('SENTINEL_ALPHA', 'SENTINEL_ALPHA σύνοψη\u00a0με ελληνικά', 'Τίτλος Α', 'src-alpha', 'https://example.invalid/a'),
        story('SENTINEL_BETA', 'SENTINEL_BETA κείμενο\u2003με unicode', 'Τίτλος Β', 'src-beta', 'https://example.invalid/b'),
        story('SENTINEL_GAMMA', 'SENTINEL_GAMMA σώμα\u3000ιστορίας', 'Τίτλος Γ', 'src-gamma', 'https://example.invalid/c'),
        story('SENTINEL_DELTA', 'SENTINEL_DELTA τελικό κείμενο', 'Τίτλος Δ', 'src-delta', 'https://example.invalid/d'),
    ],
}

LIMITS = (220, 280, 360, 480, 720)


def part_holding(parts, item):
    holders = [part for part in parts if item['sentinel'] in part]
    if len(holders) != 1:
        raise AssertionError('%s appears in %d parts' % (item['sentinel'], len(holders)))
    return holders[0]


class ReviewSequence(unittest.TestCase):
    def test_each_story_stays_together_in_one_part_in_order(self):
        expected = '\n'.join(story_block(item) for item in ISSUE['items'])
        for limit in LIMITS:
            parts = review_text.split(ISSUE, limit)
            previous_index = -1
            for item in ISSUE['items']:
                part = part_holding(parts, item)
                self.assertIn(story_block(item), part)
                self.assertEqual(sum(part.count(item['sentinel']) for part in parts), 1)
                index = parts.index(part)
                self.assertGreaterEqual(index, previous_index)
                previous_index = index
            self.assertEqual('\n'.join(parts), expected)
            for part in parts:
                self.assertLessEqual(collapsed_size(part), limit)

    def test_a_tight_limit_puts_each_story_in_its_own_part(self):
        limit = max(collapsed_size(story_block(item)) for item in ISSUE['items'])
        for item in ISSUE['items']:
            self.assertLessEqual(collapsed_size(story_block(item)), limit)
        parts = review_text.split(ISSUE, limit)
        self.assertEqual(len(parts), len(ISSUE['items']))
        expected = '\n'.join(story_block(item) for item in ISSUE['items'])
        for part, item in zip(parts, ISSUE['items']):
            self.assertIn(story_block(item), part)
            self.assertEqual(part.count(item['sentinel']), 1)
        self.assertEqual('\n'.join(parts), expected)

    def test_part_count_does_not_rise_when_the_limit_increases(self):
        counts = [len(review_text.split(ISSUE, limit)) for limit in LIMITS]
        self.assertEqual(counts, sorted(counts, reverse=True))
        self.assertGreater(counts[0], 1)
        self.assertEqual(counts[-1], 1)


if __name__ == '__main__':
    unittest.main()
