import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import build_issue
import summarize

REPLY = json.dumps({"greek_title": "Τ", "greek_summary": "Π.", "topics": [], "technical": False})


def story(n, source, score, summary=None):
    return {"id": f"{source}{n}", "source": source, "score": score, "title": "t", "text": "x", "technical": source == "papers",
            "processed": bool(summary), "status": "summarized" if summary else "new", "greek_summary": summary}


def papers(items):
    return [it["id"] for it in items if it["source"] in summarize.PAPER_SOURCES]


class PaperQuotaTests(unittest.TestCase):
    def run_weekly(self, items, limit):
        """summarize.py --week on these items; the model is a stub."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "2026-W01.json"
            path.write_text(json.dumps(items), encoding="utf-8")
            argv = ["summarize.py", "--week", "2026-W01", "--items-dir", folder, "--limit", str(limit)]
            with mock.patch.object(summarize.llm, "chat", return_value=REPLY), mock.patch.object(sys, "argv", argv), \
                    contextlib.redirect_stderr(io.StringIO()):
                summarize.main()
            return [it for it in json.loads(path.read_text(encoding="utf-8")) if it.get("greek_summary")]

    def test_papers_do_not_use_up_the_summaries(self):
        items = [story(n, "papers", 95) for n in range(12)] + [story(n, "techcrunch", 60) for n in range(20)]
        done = self.run_weekly(items, 20)
        self.assertEqual(papers(done), ["papers0", "papers1", "papers2"])
        self.assertEqual(len(done), 20)
        issue = build_issue.pick_items(done, 15)
        self.assertEqual((len(issue), len(papers(issue))), (15, 3))

    def test_a_rerun_does_not_add_more_papers(self):
        items = [story(n, "papers", 95, "Π." if n < 2 else None) for n in range(6)]
        self.assertEqual(papers(self.run_weekly(items, 20)), ["papers0", "papers1", "papers2"])

    def test_the_issue_keeps_the_best_papers_only(self):
        items = [story(n, "papers", 80 + n, "Π.") for n in range(8)] + [story(n, "openai", 50, "Π.") for n in range(4)]
        picked = build_issue.pick_items(items, 15)
        self.assertEqual(sorted(papers(picked)), ["papers5", "papers6", "papers7"])
        self.assertEqual(len(picked), 7)


if __name__ == "__main__":
    unittest.main()
