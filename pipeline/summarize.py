#!/usr/bin/env python3
"""Summarize/translate items into Greek, assign topics, then check each summary against its source with a second call.
Sequential, batched, checkpointed (processed=true per item) so a rerun resumes.

Usage:
    python3 pipeline/summarize.py --week 2026-W35 --limit 15
"""
import argparse
import json
import re
import sys
from pathlib import Path

import article
import config
import llm
import prompts
from build_issue import MAX_PAPERS, is_paper
from repair_issue import REPLY_ROOM, facts

_MAX_ITEMS_PER_RUN = 15
_BATCH = 5
_QUEUE_PAPERS = MAX_PAPERS + 2  # two spare for broken replies; every other paper would be a wasted paid call
_SUMMARY_LIMIT = 1000
# A sentence ends at . ! ? ; or … (plus closing quotes or brackets) when a capital or a digit starts the next one.
# "·" joins two clauses, so it is not an end.
_SENTENCE_END = re.compile(r"""[.!?;\u037e…]+[»”’"')\]]*(?=\s+[«“‘"'(\[]*[A-ZΑ-ΩΆΈ-Ώ\d]|\s+$)""")
# "π.χ.", "U.S.", "J." and the common short forms: the dot is part of the word.
_ABBREVIATION = re.compile(
    r"(?:[^\W\d_]{1,3}\.)+[^\W\d_]{1,3}|[^\W\d_]|δηλ|κλπ|κτλ|βλ|αρ|σελ|περ|εκατ|δισ|τρισ|vs|dr|mr|mrs|ms|prof|inc|corp|ltd|co|no",
    re.I)


def _extract_json(text):
    """Pull the first JSON object out of the model's reply (it sometimes wraps).
    Fallback: attempt whole string, then a fenced block, then {...} region."""
    text = text.strip()
    candidates = [text]
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fenced:
        candidates.append(fenced.group(1))
    brace = re.search(r"\{.*\}", text, re.S)
    if brace:
        candidates.append(brace.group(0))
    for cand in candidates:
        try:
            return json.loads(cand)
        except (json.JSONDecodeError, TypeError):
            continue
    return None


def _shorten(summary):
    """Keep the whole sentences that fit in the limit; with none, the whole words and "…"."""
    if len(summary) <= _SUMMARY_LIMIT:
        return summary
    end = 0
    for m in _SENTENCE_END.finditer(summary):
        if m.end() > _SUMMARY_LIMIT:
            break
        word = re.search(r"""[^\s«“‘"'(\[]*$""", summary[:m.start()]).group()
        if not (m.group().startswith(".") and _ABBREVIATION.fullmatch(word)):
            end = m.end()
    if end:
        return summary[:end]
    room = _SUMMARY_LIMIT - 1
    words = re.match(r".{1,%d}(?=\s)" % room, summary, re.S)
    return (words.group() if words else summary[:room]).rstrip(" \n\t,·:–-(«") + "…"


def summarize_item(item, temperature=0.3):
    prompt = prompts.summarize_item(item)
    text = llm.chat(prompts.user_message(prompt), max_tokens=800, temperature=temperature)
    parsed = _extract_json(text)
    summary = parsed.get("greek_summary") if isinstance(parsed, dict) else None
    if not isinstance(summary, str) or not summary.strip():
        return None  # broken reply: the caller drops the story, raw model text is never published
    title = parsed.get("greek_title")
    topics = parsed.get("topics")
    return {
        "greek_title": (title if isinstance(title, str) and title.strip() else item["title"])[:300],
        "greek_summary": _shorten(summary),
        "topics": [str(t)[:50] for t in topics][:5] if isinstance(topics, list) else [],
        "technical": bool(parsed.get("technical", False)) or bool(item.get("technical")),
    }


def _new_facts(text, known):
    """Numbers, links and Latin-script names in `text` that `known` does not have."""
    old = facts(known)
    old |= {f.translate(str.maketrans(",.", ".,")) for f in old if f[0].isdigit()}  # 1.5 is 1,5 in Greek
    words = set(re.findall(r"[a-z0-9-]+", known.lower()))  # a name may only change its capitals
    return sorted(f for f in facts(text) - old if f[0].isdigit() or f.lower() not in words)


def apply_check(item, draft, reply):
    """Return (the checked story, how many problems were corrected). ValueError: the story cannot be trusted, drop it."""
    parsed = _extract_json(reply)
    problems = parsed.get("problems") if isinstance(parsed, dict) else None
    if not isinstance(problems, list):
        raise ValueError("broken check reply")
    if not problems:
        return draft, 0  # whatever text came back, nothing was wrong with ours
    title, summary = parsed.get("greek_title"), parsed.get("greek_summary")
    if not all(isinstance(t, str) and t.strip() for t in (title, summary)):
        raise ValueError("broken check reply")
    fixed = {**draft, "greek_title": title.strip()[:300], "greek_summary": _shorten(summary.strip())}
    if fixed == draft:
        raise ValueError("problems found but not corrected")
    known = " ".join((item.get("title") or "", item.get("text") or "", draft["greek_title"], draft["greek_summary"]))
    extra = _new_facts(f"{title} {summary}", known)
    if extra:
        raise ValueError(f"correction brings new facts: {extra[:5]}")
    return fixed, len(problems)


def build_queue(items, limit, force=False, max_papers=None):
    """The stories to summarise now, in score order: those with real text, then the best MAX_THIN thin ones, which keep
    their slots. `max_papers` caps the papers (weekly only; the daily edition has no cap)."""
    todo = [it for it in items if force or not it.get("processed")]
    waiting = {id(it) for it in todo}
    # A rerun must not add thin stories or papers on top of the ones an earlier run already summarised.
    done = [it for it in items if id(it) not in waiting and it.get("greek_summary") and it.get("status") != "dropped"]
    thin_slots = max(0, article.MAX_THIN - sum(map(article.is_thin, done)))
    extra_papers = set()
    if max_papers is not None:
        papers = sorted(filter(is_paper, todo), key=article.is_thin)  # stable: score order, those with text first
        extra_papers = {id(it) for it in papers[max(0, max_papers - sum(map(is_paper, done))):]}
    reader, full, thin = article.Reader(), [], []
    for it in todo:
        # Once the other slots are full, a story still thin can only take a thin slot: no reason to read its page.
        if len(full) < limit - thin_slots:
            reader.enrich(it)
        if not (it.get("text") or "").strip():
            # A story with no source text can only be guessed from its title, so it never reaches the model.
            it["processed"] = True
            it["status"] = "dropped"
        elif id(it) not in extra_papers:
            (thin if article.is_thin(it) else full).append(it)
    reader.report()
    thin = thin[: min(thin_slots, limit)]
    return full[: limit - len(thin)] + thin


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", default=None, help="ISO week e.g. 2026-W35 (weekly mode)")
    ap.add_argument("--file", default=None, help="full path to an items JSON file (daily mode)")
    ap.add_argument("--limit", type=int, default=_MAX_ITEMS_PER_RUN)
    ap.add_argument("--items-dir", default="data/items")
    ap.add_argument("--force", action="store_true", help="re-process already-processed items")
    args = ap.parse_args()

    if args.file:
        path = Path(args.file)
    else:
        if not args.week:
            sys.exit("[summarize] need --week or --file")
        path = Path(args.items_dir) / f"{args.week}.json"
    if not path.is_file():
        sys.exit(f"[summarize] missing items file: {path}")
    items = json.loads(path.read_text(encoding="utf-8"))

    todo = build_queue(items, args.limit, args.force, None if args.file else _QUEUE_PAPERS)
    print(f"[summarize] {len(items)} total, {len(todo)} to process (max {args.limit})", file=sys.stderr)

    corrected = dropped = 0
    try:
        for i, item in enumerate(todo, 1):
            # A draft is a paid summary whose check never came back: the rerun only checks it. It stays out of
            # greek_summary, so build_issue cannot pick an unchecked story.
            draft = None if args.force else item.get("draft")
            draft = item["draft"] = draft or summarize_item(item)
            item["processed"] = False  # also with --force: not done until the check is back
            reason = "broken model JSON"
            result = None
            if draft:
                # Outside the try: a failed call stops the run, only a bad reply drops the story.
                reply = llm.chat(prompts.user_message(prompts.check_summary(item, draft)), room=REPLY_ROOM)
                try:
                    result, fixes = apply_check(item, draft, reply)
                except ValueError as exc:
                    reason = f"check: {exc}"
            del item["draft"]
            item["processed"] = True
            if result is None:
                dropped += 1
                item["status"] = "dropped"
                print(f"[summarize] {i}/{len(todo)} [{item['source']}] dropped: {reason}", file=sys.stderr)
            else:
                corrected += fixes
                item.update(result)
                item["status"] = "summarized"
                print(f"[summarize] {i}/{len(todo)} [{item['source']}] {item['greek_title'][:50]} (corrected {fixes})", file=sys.stderr)
            if i % _BATCH == 0:
                path.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    finally:
        # Keep paid results when the meter stops the run, so a rerun does not charge for them again.
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[summarize] done; {corrected} problems corrected, {dropped} stories dropped; wrote {path}", file=sys.stderr)


if __name__ == "__main__":
    main()
