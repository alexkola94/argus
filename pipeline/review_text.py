#!/usr/bin/env python3
"""Print the text of one issue JSON for the srv-opp-review gate."""
import json
import sys


def clip(s, n):
    s = (s or '').strip()
    if len(s) <= n:
        return s
    cut = s[:n]
    i = cut.rfind(' ')
    return (cut[:i] if i > 0 else cut) + '\u2026'


d = json.load(open(sys.argv[1], encoding='utf-8'))
txt = clip(d.get('editorial', '') or '', 3000)
for it in d.get('items', [])[:12]:
    src = it.get('source') or ''
    url = it.get('url') or ''
    txt += '\n- [%s] %s: %s\n   URL: %s' % (src, it.get('greek_title') or it.get('title') or '', clip(it.get('greek_summary') or '', 300), url)
print(clip(txt, 3000))
