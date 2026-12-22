#!/usr/bin/env python3
"""The English edition of a published Greek issue. It runs after the Greek one is out, so nothing here can hold that back.

write    reads data/issues/<week>.json and the source text in data/items/<week>.json, writes each story in English from
         the source (never from the Greek), checks it against the source with a second call, and writes a candidate.
publish  copies a reviewed candidate into the issue. run.sh calls it only after srv-opp-review returned 0 (I1).

The candidate has the shape of an issue, with the English text in the usual fields, so review_text.py and
repair_issue.py --drop-only read it as they are.

Usage:
    python3 pipeline/english_edition.py write --week 2026-W52 --out <candidate.json>
    python3 pipeline/english_edition.py publish --week 2026-W52 --candidate <candidate.json>
"""
import argparse
import json
import sys
from pathlib import Path

import llm
import prompts
from repair_issue import MIN_KEEP, REPLY_ROOM
from summarize import _extract_json, _shorten, apply_check

BATCH = 5  # stories per call: a broken reply costs five stories, not the issue
# A correction often opens a sentence with one of these. Without them the no-new-facts guard takes them for names.
ORDINARY = ("According Across After Although And Before Both But During Each Every For From However Human Instead Its More "
            "Most Other Over People Researchers Results Since Some Such Tests That The Their There These They This Those "
            "Under Unlike Until Users Using When Where Which While With Without Authors Company Developers Lawsuit Model")


def ask(prompt):
    """The model's stories by number. A reply that cannot be read gives none, so its stories are left out."""
    reply = _extract_json(llm.chat(prompts.user_message(prompt), room=REPLY_ROOM, system=prompts.ENGLISH_SYSTEM))
    stories = reply.get("stories") if isinstance(reply, dict) else None
    return {s["n"]: s for s in stories if isinstance(s, dict) and isinstance(s.get("n"), int)} if isinstance(stories, list) else {}


def write_stories(items):
    """{story id: checked English draft} for the stories that can be trusted."""
    done = {}
    for start in range(0, len(items), BATCH):
        batch = items[start:start + BATCH]
        drafts = {}
        for n, story in ask(prompts.english_stories(batch)).items():
            title, summary = story.get("title"), story.get("summary")
            if 1 <= n <= len(batch) and all(isinstance(t, str) and t.strip() for t in (title, summary)):
                drafts[n] = {"greek_title": title.strip()[:300], "greek_summary": _shorten(summary.strip())}
        checks = ask(prompts.check_english(batch, drafts)) if drafts else {}
        for n, item in enumerate(batch, 1):
            try:
                if n not in drafts or n not in checks:
                    raise ValueError("no usable reply")
                check = checks[n]
                answer = json.dumps({"problems": check.get("problems"), "greek_title": check.get("title"),
                                     "greek_summary": check.get("summary")})
                source = {**item, "text": f"{item['text']} {ORDINARY}"}
                done[item["id"]], fixes = apply_check(source, drafts[n], answer)
                print(f"[english] {done[item['id']]['greek_title'][:60]} (corrected {fixes})", file=sys.stderr)
            except ValueError as exc:
                print(f"[english] left out: {item['title'][:60]}: {exc}", file=sys.stderr)
    return done


def build_candidate(issue, items):
    texts = {it["id"]: it.get("text") for it in items}
    stories = [{**it, "text": texts[it["id"]]} for it in issue["items"] if (texts.get(it["id"]) or "").strip()]
    english = write_stories(stories)
    kept = [{**it, **english[it["id"]]} for it in issue["items"] if it["id"] in english]
    if len(kept) < MIN_KEEP:
        sys.exit(f"[english] only {len(kept)} stories are usable, an issue needs {MIN_KEEP}")
    editorial = llm.chat(prompts.user_message(prompts.english_editorial(kept)), system=prompts.ENGLISH_SYSTEM).strip()
    if not editorial:
        sys.exit("[english] the introduction came back empty")
    return {"number": issue["number"], "week": issue["week"], "editorial": editorial, "items": kept}


def merge(issue, candidate):
    """Put the reviewed English text in the issue. The Greek text stays as it is."""
    if (issue["number"], issue["week"]) != (candidate["number"], candidate["week"]):
        sys.exit("[english] the candidate belongs to another issue")
    english = {it["id"]: it for it in candidate["items"]}
    unknown = set(english) - {it["id"] for it in issue["items"]}
    if unknown:
        sys.exit(f"[english] the issue does not have these stories: {sorted(unknown)}")
    for it in issue["items"]:
        for field in ("en_title", "en_summary"):
            it.pop(field, None)  # a story that was cut this time must not keep older text
        if it["id"] in english:
            it["en_title"] = english[it["id"]]["greek_title"]
            it["en_summary"] = english[it["id"]]["greek_summary"]
    issue["editorial_en"] = candidate["editorial"]
    return issue


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("write", "publish"))
    ap.add_argument("--week", required=True)
    ap.add_argument("--out", help="write: where the candidate goes, outside data/")
    ap.add_argument("--candidate", help="publish: the reviewed candidate")
    ap.add_argument("--data", default="data")
    args = ap.parse_args()
    if not (args.out if args.action == "write" else args.candidate):
        ap.error("write needs --out, publish needs --candidate")

    def load(path):
        return json.loads(Path(path).read_text(encoding="utf-8"))

    def save(path, content):
        Path(path).write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    issue_path = Path(args.data) / "issues" / f"{args.week}.json"
    issue = load(issue_path)
    if args.action == "write":
        candidate = build_candidate(issue, load(Path(args.data) / "items" / f"{args.week}.json"))
        save(args.out, candidate)
        print(f"[english] {len(candidate['items'])} of {len(issue['items'])} stories -> {args.out}", file=sys.stderr)
    else:
        save(issue_path, merge(issue, load(args.candidate)))
        print(f"[english] added to {issue_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
