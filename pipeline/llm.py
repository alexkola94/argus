#!/usr/bin/env python3
"""LLM client: every Argus call goes through the shared local meter to Claude Sonnet 5.5.

Uses the installed claude_meter module (tier "draft" = claude-sonnet-5-5). One
attempt only: a retry after a lost reply could charge twice, so any meter failure
raises and stops the run before anything is published.

Usage:
    python3 pipeline/llm.py --test            # one short Greek translation
"""
import sys
from typing import Dict, List

METER_DIR = "/usr/local/share/opportunity"
SYSTEM = (
    "Είσαι ο συντάκτης ενός ελληνικού newsletter για την τεχνητή νοημοσύνη. "
    "Γράφεις σε απλά, φυσικά ελληνικά, με ουδέτερο-τυπικό ύφος. Δεν εφευρίσκεις γεγονότα. "
    "Ακολουθείς ακριβώς τη μορφή απάντησης που ζητά το μήνυμα."
)


def chat(messages: List[Dict[str, str]], max_tokens=None, temperature=None, room=None, system=SYSTEM):
    """Return the assistant text or raise. max_tokens and temperature are ignored:
    the tier's limit leaves room for adaptive thinking and Claude rejects temperature here.
    room raises that limit for a long answer (the repair pass returns a whole JSON of rewritten stories)."""
    if METER_DIR not in sys.path:
        sys.path.insert(0, METER_DIR)
    import claude_meter
    user = "\n\n".join(m["content"] for m in messages if m.get("role") == "user")
    return claude_meter.generate("argus", system, user, "draft", max_tokens=room).strip()


def main():
    if "--test" in sys.argv:
        print("GREEK:", chat([{"role": "user", "content": "Translate into Greek, one short sentence: welcome to weekly AI news."}]))
        return
    print("usage: python3 pipeline/llm.py --test", file=sys.stderr)


if __name__ == "__main__":
    main()
