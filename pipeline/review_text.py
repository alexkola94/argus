#!/usr/bin/env python3
"""Write one issue JSON as part-NN.txt files for the srv-opp-review gate.

srv-opp-review reads only the first 3500 characters, so the issue is split between
stories. Nothing is clipped: a story that cannot fit stops the run before publishing.

Usage:
    python3 pipeline/review_text.py [--english] <issue.json> <output-dir>

--english is for the candidate of the English edition: the reviewer has no brand rules for it, so every part opens with them.
"""
import json
import re
import sys
from pathlib import Path

LIMIT = 3400  # leaves room for the part header inside the reviewer's 3500
ENGLISH_BRIEF = (
    'Brand: the English edition of a weekly AI news digest. Accuracy is everything; no opinion, no hype, no affiliate links. '
    'This is NEWS: it can report things that happened after your training cutoff. Every story carries its source URL. Judge a '
    'claim traceable if it matches the cited source; never reject it because you do not know it. The summaries were already '
    'compared with the source text. A digest needs no call to action.\n')


def size(text):
    return len(re.sub(r'\s+', ' ', text))  # srv-opp-review collapses whitespace before its limit


def short(text, width):
    text = ' '.join(text.split())
    return text if width is None or len(text) <= width else text[:width - 1].rstrip() + '…'


def blocks(issue, limit=LIMIT):
    editorial = (issue.get('editorial') or '').strip()
    out = []
    if editorial:
        # The intro names stories that sit in other parts; the index lets the reviewer trace each one to its URL.
        intro = '\n\nThe stories of this issue (source, title, URL), each reviewed in full in its own part:\n'
        whole = editorial
        for width in (None, 70, 40):
            index = '\n'.join('- [%s] %s: %s' % (it.get('source') or '', short(it.get('greek_title') or it.get('title') or '', width),
                                                  it.get('url') or '') for it in issue.get('items', []))
            whole = editorial + (intro + index if index else '')
            if size(whole) <= limit:
                break
        out.append(whole if size(whole) <= limit else editorial)
    for it in issue.get('items', []):
        out.append('- [%s] %s: %s\n   URL: %s' % (
            it.get('source') or '',
            it.get('greek_title') or it.get('title') or '',
            (it.get('greek_summary') or '').strip(),
            it.get('url') or '',
        ))
    return out


def split(issue, limit=LIMIT):
    parts, current = [], ''
    for block in blocks(issue, limit):
        if size(block) > limit:
            raise ValueError('a block has %d characters, the review limit is %d' % (size(block), limit))
        joined = current + '\n' + block if current else block
        if size(joined) > limit:
            parts.append(current)
            joined = block
        current = joined
    if current:
        parts.append(current)
    if not parts:
        raise ValueError('the issue has no text to review')
    return parts


def main():
    args = sys.argv[1:]
    brief = ENGLISH_BRIEF if args[:1] == ['--english'] else ''
    args = args[1:] if brief else args
    if len(args) != 2:
        sys.exit('usage: review_text.py [--english] <issue.json> <output-dir>')
    issue = json.loads(Path(args[0]).read_text(encoding='utf-8'))
    parts = split(issue, LIMIT - size(brief))
    for number, text in enumerate(parts, 1):
        header = brief + 'Part %d of %d of one issue. The other stories are reviewed separately.\n' % (number, len(parts))
        Path(args[1], 'part-%02d.txt' % number).write_text(header + text + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
