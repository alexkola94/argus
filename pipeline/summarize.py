#!/usr/bin/env python3
"""Summarize/translate items into Greek, assign topics. Sequential, batched,
checkpointed (processed=true per item) so a rerun resumes.

Usage:
    python3 pipeline/summarize.py --week 2026-W35 --limit 15
"""
import argparse
import json
import re
import sys
from pathlib import Path

import config
import llm
import prompts

_MAX_ITEMS_PER_RUN = 15
_BATCH = 5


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
    # Truncated JSON (model hit max_tokens): salvage the fields we care about.
    title = re.search(r'"greek_title"\s*:\s*"([^"]*)"', text)
    summary = re.search(r'"greek_summary"\s*:\s*"([^"]*)"', text)
    if title or summary:
        return {
            "greek_title": title.group(1) if title else None,
            "greek_summary": summary.group(1) if summary else "",
        }
    return None


def summarize_item(item, temperature=0.3):
    prompt = prompts.summarize_item(item)
    text = llm.chat(prompts.user_message(prompt), max_tokens=800, temperature=temperature)
    parsed = _extract_json(text)
    if not parsed:
        # Fallback: never leak the model's JSON scaffolding into the description.
        flat = re.sub(r"```(?:json)?", "", text).strip()
        return {"greek_title": item["title"], "greek_summary": flat[:500], "topics": [], "technical": bool(item.get("technical"))}
    return {
        "greek_title": str(parsed.get("greek_title", item["title"]))[:300],
        "greek_summary": str(parsed.get("greek_summary", ""))[:1000],
        "topics": [str(t)[:50] for t in parsed.get("topics", [])][:5],
        "technical": bool(parsed.get("technical", False)) or bool(item.get("technical")),
    }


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
    items = json.loads(path.read_text())

    todo = [it for it in items if args.force or not it.get("processed")]
    print(f"[summarize] {len(items)} total, {len(todo)} to process (max {args.limit})", file=sys.stderr)
    todo = todo[: args.limit]

    for i, item in enumerate(todo, 1):
        if not item.get("text") and not item.get("title"):
            item["processed"] = True
            item["status"] = "dropped"
            continue
        result = summarize_item(item)
        item.update(result)
        item["processed"] = True
        item["status"] = "summarized"
        print(f"[summarize] {i}/{len(todo)} [{item['source']}] {item['greek_title'][:50]}", file=sys.stderr)
        if i % _BATCH == 0:
            path.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n")

    path.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n")
    print(f"[summarize] done; wrote {path}", file=sys.stderr)


if __name__ == "__main__":
    main()
