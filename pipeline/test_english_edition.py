"""The English edition: written from the source, checked, reviewed, and never able to hold back the Greek issue."""
import contextlib
import importlib.util
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import english_edition
import render
import review_text

ROOT = Path(__file__).resolve().parent.parent
TEXT = "Acme said its Falcon chip is 1.5 times as fast as Raven in the MLPerf test."


def issue(count=10):
    return {"number": 7, "week": "2026-W52", "editorial": "Ελληνική εισαγωγή", "items": [
        {"id": f"{n:016x}", "source": "openai", "url": f"https://example.com/{n}", "title": f"Falcon {n}",
         "greek_title": f"Τίτλος {n}", "greek_summary": "Ελληνική περίληψη", "topics": ["models", "ενέργεια"]}
        for n in range(1, count + 1)]}


def sources(of):
    return [{"id": it["id"], "text": TEXT} for it in of["items"]]


class Model:
    """Answers like the model. `change(kind, n, story)` may alter or remove (None) one story of a reply."""

    def __init__(self, change=lambda kind, n, story: story):
        self.change, self.prompts = change, []

    def __call__(self, messages, **options):
        prompt = messages[0]["content"]
        self.prompts.append(prompt)
        assert options["system"] == english_edition.prompts.ENGLISH_SYSTEM
        if "introduction" in prompt:
            return "Acme reports a faster chip (openai)."
        kind = "check" if "DRAFTS" in prompt else "write"
        stories = []
        for n in sorted({int(n) for n in re.findall(r"^\[(\d+)\] Source:", prompt, re.M)}):
            story = {"n": n, "title": f"Acme presents Falcon {n}", "summary": "According to Acme, Falcon is faster."}
            if kind == "check":
                story["problems"] = []
            story = self.change(kind, n, story)
            if story:
                stories.append(story)
        return json.dumps({"stories": stories})


class WriteTests(unittest.TestCase):
    def build(self, change=lambda kind, n, story: story, count=10):
        model, greek = Model(change), issue(count)
        with mock.patch.object(english_edition.llm, "chat", model), contextlib.redirect_stderr(io.StringIO()):
            return english_edition.build_candidate(greek, sources(greek)), model

    def test_the_prompt_holds_the_source_and_no_greek(self):
        candidate, model = self.build()
        self.assertEqual(len(candidate["items"]), 10)
        self.assertEqual(len(model.prompts), 5)  # two batches, each written and checked, and the introduction
        self.assertIn(TEXT, model.prompts[0])
        self.assertEqual(re.findall("[Ά-ώ]+", "".join(model.prompts)), [])
        self.assertNotIn("text", candidate["items"][0], "the publisher's text must not leave data/items")

    def test_a_correction_may_open_with_an_ordinary_word_but_not_with_a_new_name(self):
        def correct(summary):
            return lambda kind, n, story: {**story, "problems": [{"rule": 6}], "summary": summary} if kind == "check" and n == 1 else story

        good = "Falcon is 1.5 times as fast as Raven in MLPerf. Researchers did not test it."
        self.assertEqual(self.build(correct(good))[0]["items"][0]["greek_summary"], good)
        ids = [it["id"] for it in self.build(correct("Nvidia is 40 times slower."))[0]["items"]]
        self.assertNotIn(f"{1:016x}", ids)
        self.assertEqual(len(ids), 8)  # story 1 of each batch of five

    def test_a_story_without_a_check_is_left_out_and_too_few_stop_the_edition(self):
        missing = lambda bad: lambda kind, n, story: None if kind == "check" and n in bad else story
        self.assertEqual(len(self.build(missing({2}))[0]["items"]), 8)
        with self.assertRaisesRegex(SystemExit, "only 6 stories"):
            self.build(missing({2, 3}))

    def test_a_story_without_source_text_is_never_written(self):
        greek, model = issue(), Model()
        texts = sources(greek)
        texts[0]["text"], texts[1]["text"] = "", None
        with mock.patch.object(english_edition.llm, "chat", model), contextlib.redirect_stderr(io.StringIO()):
            candidate = english_edition.build_candidate(greek, texts)
        self.assertEqual([it["id"] for it in candidate["items"]], [it["id"] for it in greek["items"][2:]])


class PublishTests(unittest.TestCase):
    def candidate(self, greek):
        return {"number": 7, "week": "2026-W52", "editorial": "The introduction (openai).", "items": [
            {**it, "greek_title": "English title", "greek_summary": "English summary."} for it in greek["items"][1:]]}

    def test_only_the_reviewed_stories_get_english_and_the_greek_stays(self):
        greek = issue()
        greek["items"][0].update(en_title="Old", en_summary="Old")
        before = json.loads(json.dumps(greek))
        merged = english_edition.merge(greek, self.candidate(greek))
        self.assertNotIn("en_title", merged["items"][0])
        for old, new in zip(before["items"], merged["items"]):
            self.assertEqual((old["greek_title"], old["greek_summary"]), (new["greek_title"], new["greek_summary"]))
        edition = render.english_issue(merged)
        self.assertEqual((len(edition["items"]), edition["editorial"]), (9, "The introduction (openai)."))
        self.assertEqual(edition["items"][0]["topics"], ["models"])

    def test_a_candidate_of_another_issue_is_refused(self):
        greek = issue()
        for change in ({"week": "2026-W51"}, {"number": 8}, {"items": [{"id": "f" * 16}]}):
            with self.subTest(change), self.assertRaises(SystemExit):
                english_edition.merge(issue(), {**self.candidate(greek), **change})


class ReviewTextTests(unittest.TestCase):
    def test_every_english_part_opens_with_the_rules_and_fits_the_reviewer(self):
        english = issue(15)
        for it in english["items"]:
            it["greek_summary"] = "An English sentence about a chip. " * 25
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "issue.json"
            source.write_text(json.dumps(english), encoding="utf-8")
            with mock.patch("sys.argv", ["review_text.py", "--english", str(source), folder]):
                review_text.main()
            parts = [p.read_text(encoding="utf-8") for p in sorted(Path(folder).glob("part-*.txt"))]
        self.assertGreater(len(parts), 3)
        for part in parts:
            self.assertTrue(part.startswith(review_text.ENGLISH_BRIEF))
            self.assertLessEqual(review_text.size(part), 3500)
        self.assertEqual(sum(part.count("   URL: ") for part in parts), 15)


class RunTests(unittest.TestCase):
    """run.sh itself, with every command stubbed by the harness of the locked invariant tests."""

    def run_weekly(self, mode, greek=0, english=0, write=0):
        spec = importlib.util.spec_from_file_location("argus_invariants", ROOT / "invariants" / "tests" / "test_argus.py")
        harness = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(harness)
        python = harness.STUBS["python3"].replace(
            'case "$1" in', f'case "$*" in\n  *ARGUS_ENGLISH*) echo {mode}; exit 0 ;;\n  *"english_edition.py write"*) exit {write} ;;\n'
                            'esac\ncase "$1" in')
        review = ('#!/bin/sh\necho "srv-opp-review $*" >> "$CALLS"\n'
                  f'case "$*" in *argus-en*) exit {english} ;; *) exit {greek} ;; esac\n')
        discord = '#!/bin/sh\necho "discord $*" >> "$CALLS"\n'
        with mock.patch.dict(harness.STUBS, {"python3": python, "srv-opp-review": review, "srv-discord": discord}):
            done, calls = harness.run_pipeline(ROOT / "pipeline" / "run.sh", greek, ("--week", "2026-W01"))
        return done.returncode, calls

    @staticmethod
    def count(calls, needle):
        return sum(needle in call for call in calls)

    def test_english_is_off_unless_it_is_switched_on(self):
        for mode in ("off", "yes", ""):
            code, calls = self.run_weekly(mode)
            self.assertEqual((code, self.count(calls, "english_edition"), self.count(calls, "render.py")), (0, 0, 1))

    def test_publish_goes_out_only_after_its_own_review(self):
        code, calls = self.run_weekly("publish")
        order = [next(i for i, call in enumerate(calls) if needle in call) for needle in
                 ("--site argus", "render.py", "english_edition.py write", "--site argus-en", "english_edition.py publish")]
        self.assertEqual((code, order == sorted(order), self.count(calls, "render.py")), (0, True, 2))

    def test_a_blocked_or_failed_english_edition_leaves_the_greek_one_published(self):
        for case in ({"english": 1}, {"english": 2}, {"english": 3}, {"write": 1}):
            with self.subTest(case):
                code, calls = self.run_weekly("publish", **case)
                self.assertEqual((code, self.count(calls, "render.py"), self.count(calls, "english_edition.py publish")), (0, 1, 0))
                self.assertEqual(self.count(calls, "--drop-only"), 2 if case == {"english": 2} else 0)
                self.assertEqual(self.count(calls, "--site argus-en"), {1: 1, 2: 3, 3: 1}.get(case.get("english"), 0))
                self.assertEqual(self.count(calls, "discord"), 2)  # the Greek issue is out, the English one is not

    def test_preview_waits_for_the_owner(self):
        code, calls = self.run_weekly("preview")
        self.assertEqual((code, self.count(calls, "--site argus-en"), self.count(calls, "english_edition.py publish"),
                          self.count(calls, "render.py")), (0, 1, 0, 1))

    def test_a_blocked_greek_issue_never_reaches_the_english_step(self):
        code, calls = self.run_weekly("publish", greek=3)
        self.assertEqual((code, self.count(calls, "english_edition"), self.count(calls, "render.py")), (1, 0, 0))


if __name__ == "__main__":
    unittest.main()
