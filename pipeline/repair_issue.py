#!/usr/bin/env python3
"""One repair pass after the review gate (srv-opp-review) asked for fixes (exit 2).

Reads the candidate issue and the gate's findings, asks the model once to delete, attribute or soften what the
findings name (or drop up to three stories with nothing concrete), and writes the candidate back. The model may not add facts: a changed text that brings a number,
a link or a Latin-script name that was not in the material before is refused, and that story keeps its old text.
run.sh then reviews the whole issue again; only exit 0 publishes.

Usage:
    python3 pipeline/repair_issue.py <candidate.json> <review.out>
"""
import json
import re
from collections import Counter
import sys
from pathlib import Path

import llm
import prompts

# thinking plus a JSON of up to 15 rewritten stories; the draft tier stops at 8000 (2026-12-07 try)
REPLY_ROOM = 20000
# a story with nothing concrete may leave the issue (the gate asks for it), never more than this many
MAX_DROP = 3
FINDING = re.compile(r"^\s*\[(\d)\|(blocking|minor)\]\s*(.+)$")
NEW_FACT = re.compile(r"\d+(?:[.,]\d+)?|https?://\S+|\b[A-Z][A-Za-z0-9-]{2,}\b")


def findings(text):
    """The finding lines of srv-opp-review output, blocking first, at most 20."""
    found = [(m.group(2) != "blocking", "[%s|%s] %s" % m.groups()) for m in map(FINDING.match, text.splitlines()) if m]
    return [note for _, note in sorted(found, key=lambda pair: pair[0])][:20]


def facts(text):
    return set(NEW_FACT.findall(text or ""))


def parse(reply):
    reply = reply.strip()
    if reply.startswith("```"):
        reply = reply.strip("`")
        reply = reply[reply.index("{"):]
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return json.loads(reply[start:end + 1])


def apply(issue, answer):
    """Apply the model's changes that add no new fact; return the list of what changed."""
    items = issue.get("items", [])
    known = facts(issue.get("editorial")) | set().union(
        *(facts("%s %s %s" % (it.get("greek_title"), it.get("greek_summary"), it.get("title"))) for it in items))
    changed = []
    editorial = (answer.get("editorial") or "").strip()
    if editorial and editorial != (issue.get("editorial") or "").strip():
        extra = facts(editorial) - known
        if extra:
            print("[repair] intro refused, new facts: %s" % sorted(extra)[:5], file=sys.stderr)
        else:
            issue["editorial"] = editorial
            changed.append("intro")
    for change in answer.get("items") or []:
        n = change.get("n")
        if not isinstance(n, int) or not 0 <= n < len(items):
            continue
        it = items[n]
        own = facts("%s %s %s" % (it.get("greek_title"), it.get("greek_summary"), it.get("title")))
        new = {k: (change.get(k) or "").strip() for k in ("greek_title", "greek_summary")}
        if not all(new.values()):
            continue
        extra = facts(" ".join(new.values())) - own
        if extra:
            print("[repair] story %d refused, new facts: %s" % (n, sorted(extra)[:5]), file=sys.stderr)
            continue
        it.update(new)
        changed.append("story %d" % n)
    drops = sorted({n for n in answer.get("drop") or [] if isinstance(n, int) and 0 <= n < len(items)})
    if drops and len(drops) <= MAX_DROP and len(drops) < len(items):
        issue["items"] = [it for n, it in enumerate(items) if n not in drops]
        stats = issue.get("stats")
        if isinstance(stats, dict):
            kept = issue["items"]
            stats["items_included"] = len(kept)
            stats["technical"] = sum(1 for it in kept if it.get("technical"))
            stats["per_source"] = dict(Counter(it.get("source") for it in kept))
        changed.extend("dropped story %d" % n for n in drops)
    elif drops:
        print("[repair] drop refused: %d stories" % len(drops), file=sys.stderr)
    return changed


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: repair_issue.py <candidate.json> <review.out>")
    path = Path(sys.argv[1])
    issue = json.loads(path.read_text(encoding="utf-8"))
    notes = findings(Path(sys.argv[2]).read_text(encoding="utf-8", errors="replace"))
    if not notes:
        sys.exit("[repair] the review output has no findings to fix")
    answer = parse(llm.chat(prompts.user_message(prompts.repair(issue, notes)), room=REPLY_ROOM))
    changed = apply(issue, answer)
    if not changed:
        sys.exit("[repair] nothing usable came back")
    path.write_text(json.dumps(issue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[repair] %d findings, changed: %s" % (len(notes), ", ".join(changed)), file=sys.stderr)


if __name__ == "__main__":
    main()
