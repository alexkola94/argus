#!/usr/bin/env python3
"""Assemble the weekly issue JSON from ranked items.

Picks the top scored summarised items, generates a Greek editorial with one LLM
call, writes data/issues/<YYYY-Www>.json and marks them included.

Usage:
    python3 pipeline/build_issue.py --week 2026-W35 --limit 15
"""
import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import llm
import prompts
from article import MAX_THIN, is_thin
from collect import week_window


TECH_QUOTA = 6   # technical items per issue (papers/benchmarks/models)
US_QUOTA = 4     # US-lab items per issue (openai / google / techreview)
US_LAB = {"openai", "google", "techreview"}
MAX_PAPERS = 3   # papers per weekly issue: readers use AI, few research it. By source: `technical` also marks news


def _scored(items, pred=None):
    pool = items if pred is None else [it for it in items if pred(it)]
    return sorted(pool, key=lambda it: it.get("score") or 0, reverse=True)


def is_paper(item):
    return item["source"] in ("papers", "arxiv")


def pick_items(items, limit):
    """Pick `limit` items with balance: TECH_QUOTA technical, US_QUOTA US-lab,
    then top-scored rest, with at most MAX_PAPERS papers. The best MAX_THIN thin stories keep a place and come last;
    stories with text take the places thin ones leave empty. Never the reverse: a shorter issue is better than one the
    review gate blocks."""
    summarised = [it for it in items if it.get("greek_summary") and it.get("status") != "dropped"]
    papers = sorted(_scored(summarised, is_paper), key=is_thin)[:MAX_PAPERS]
    summarised = [it for it in summarised if not is_paper(it)] + papers
    thin = _scored(summarised, is_thin)[: min(MAX_THIN, limit)]
    places = limit - len(thin)
    eligible = [it for it in summarised if not is_thin(it)]

    tech = _scored(eligible, lambda it: it.get("technical"))[:TECH_QUOTA]
    picked = list(tech)
    picked_ids = {it["id"] for it in picked}

    lab = _scored(eligible, lambda it: it["source"] in US_LAB and it["id"] not in picked_ids)[:US_QUOTA]
    picked += lab
    picked_ids |= {it["id"] for it in lab}

    rest = _scored(eligible, lambda it: it["id"] not in picked_ids)
    picked += rest[: max(0, places - len(picked))]

    return _scored(picked[:places]) + thin


def next_number(issues_dir, week):
    """Monotonic issue number, but idempotent per week (reruns keep the same #)."""
    target = Path(issues_dir) / f"{week}.json"
    if target.is_file():
        try:
            return json.loads(target.read_text())["number"]
        except Exception:
            pass
    numbers = []
    for p in Path(issues_dir).glob("*.json"):
        try:
            numbers.append(json.loads(p.read_text())["number"])
        except Exception:
            continue
    return (max(numbers) + 1) if numbers else 1


def build_issue_payload(item, week, date_from, date_to):
    media = item.get("media") or {}
    return {
        "id": item["id"],
        "source": item["source"],
        "url": item["url"],
        "title": item.get("title"),
        "greek_title": item.get("greek_title"),
        "greek_summary": item.get("greek_summary"),
        "topics": item.get("topics", []),
        "technical": bool(item.get("technical")),
        "published_at": item.get("published_at"),
        "media": {"type": media.get("type"), "video_id": media.get("video_id"), "duration_s": media.get("duration_s")}
        if media else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", required=True)
    ap.add_argument("--limit", type=int, default=15)
    ap.add_argument("--items-dir", default="data/items")
    ap.add_argument("--issues-dir", default="data/issues")
    ap.add_argument("--date-from", default=None)
    ap.add_argument("--date-to", default=None)
    ap.add_argument("--out", default=None, help="write here until the review gate passes")
    args = ap.parse_args()

    items_path = Path(args.items_dir) / f"{args.week}.json"
    if not items_path.is_file():
        sys.exit(f"[build_issue] missing items: {items_path}")
    items = json.loads(items_path.read_text())

    if not args.date_from or not args.date_to:
        args.date_from, args.date_to = [
            d.isoformat() for d in week_window(args.week)
        ]

    picked = pick_items(items, args.limit)
    if not picked:
        sys.exit("[build_issue] no summarised items to include (run summarize first)")

    collected = [it for it in items if it.get("status") != "dropped"]
    per_source = Counter(it["source"] for it in picked)
    stats = {
        "items_total": len(collected),
        "items_included": len(picked),
        "technical": sum(1 for it in picked if it.get("technical")),
        "per_source": dict(per_source),
        "videos_transcribed": sum(
            1 for it in picked if (it.get("media") or {}).get("transcript")
        ),
        "videos_total": sum(1 for it in picked if (it.get("media") or {}).get("video_id")),
        "dropped": sum(1 for it in items if it.get("status") == "dropped"),
    }

    # One LLM call for the Greek editorial.
    editorial = llm.chat(
        prompts.user_message(prompts.editorial(picked)),
        max_tokens=400,
        temperature=0.4,
    )

    issue = {
        "number": next_number(args.issues_dir, args.week),
        "week": args.week,
        "date_from": args.date_from,
        "date_to": args.date_to,
        "published_at": datetime.now(timezone.utc).isoformat(),
        "status": "published",
        "editorial": editorial.strip(),
        "items": [build_issue_payload(it, args.week, args.date_from, args.date_to) for it in picked],
        "stats": stats,
    }

    Path(args.issues_dir).mkdir(parents=True, exist_ok=True)
    issue_path = Path(args.out) if args.out else Path(args.issues_dir) / f"{args.week}.json"
    issue_path.write_text(json.dumps(issue, ensure_ascii=False, indent=2) + "\n")
    print(f"[build_issue] wrote issue #{issue['number']} ({args.week}) with {len(picked)} items -> {issue_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
