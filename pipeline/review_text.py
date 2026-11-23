#!/usr/bin/env python3
"""Write one issue JSON as part-NN.txt files for the srv-opp-review gate.

srv-opp-review reads only the first 3500 characters, so the issue is split between
stories. Nothing is clipped: a story that cannot fit stops the run before publishing.

Usage:
    python3 pipeline/review_text.py <issue.json> <output-dir>
"""
import json
import re
import sys
from pathlib import Path

LIMIT = 3400  # leaves room for the part header inside the reviewer's 3500


def size(text):
    return len(re.sub(r'\s+', ' ', text))  # srv-opp-review collapses whitespace before its limit


def blocks(issue):
    editorial = (issue.get('editorial') or '').strip()
    out = [editorial] if editorial else []
    for it in issue.get('items', []):
        out.append('- [%s] %s: %s\n   URL: %s' % (
            it.get('source') or '',
            it.get('greek_title') or it.get('title') or '',
            (it.get('greek_summary') or '').strip(),
            it.get('url') or '',
        ))
    return out


def split(issue):
    parts, current = [], ''
    for block in blocks(issue):
        if size(block) > LIMIT:
            raise ValueError('a block has %d characters, the review limit is %d' % (size(block), LIMIT))
        joined = current + '\n' + block if current else block
        if size(joined) > LIMIT:
            parts.append(current)
            joined = block
        current = joined
    if current:
        parts.append(current)
    if not parts:
        raise ValueError('the issue has no text to review')
    return parts


def main():
    if len(sys.argv) != 3:
        sys.exit('usage: review_text.py <issue.json> <output-dir>')
    issue = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    parts = split(issue)
    for number, text in enumerate(parts, 1):
        header = 'Part %d of %d of one issue. The other stories are reviewed separately.\n' % (number, len(parts))
        Path(sys.argv[2], 'part-%02d.txt' % number).write_text(header + text + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
