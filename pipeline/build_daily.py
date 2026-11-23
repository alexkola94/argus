#!/usr/bin/env python3
"""Assemble a daily AI-news brief from the day's summarised items.

Picks the top scored summarised items (last 24h), generates a short Greek
editorial with one LLM call, writes data/daily/<YYYY-MM-DD>.json and marks them
included. Idempotent per day (rerun overwrites the same file, keeps the number).

Usage:
    python3 pipeline/build_daily.py --day 2026-08-27 --limit 6
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import llm
import prompts
from collect import day_window
from build_issue import build_issue_payload

_REPO = Path(__file__).resolve().parent.parent
DAILY_DIR = _REPO / "data" / "daily"


def _scored(items, pred=None):
    pool = items if pred is None else [it for it in items if pred(it)]
    return sorted(pool, key=lambda it: it.get("score") or 0, reverse=True)


def pick_items(items, limit):
    """Top `limit` items, dropping any without a Greek summary or that were dropped."""
    eligible = [it for it in items if it.get("greek_summary") and it.get("status") != "dropped"]
    return _scored(eligible)[:limit]


def next_number(day):
    """Monotonic daily issue number, idempotent per day (reruns keep the same #)."""
    target = DAILY_DIR / f"{day}.json"
    if target.is_file():
        try:
            return json.loads(target.read_text())["number"]
        except Exception:
            pass
    numbers = []
    for p in DAILY_DIR.glob("*.json"):
        try:
            numbers.append(json.loads(p.read_text())["number"])
        except Exception:
            continue
    return (max(numbers) + 1) if numbers else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=None, help="<YYYY-MM-DD> (default: today)")
    ap.add_argument("--limit", type=int, default=12)
    ap.add_argument("--items-dir", default="data/items/daily")
    ap.add_argument("--out", default=None, help="write here until the review gate passes")
    args = ap.parse_args()

    start, end, day = day_window()
    if args.day:
        day = args.day

    items_path = Path(args.items_dir) / f"{day}.json"
    if not items_path.is_file():
        sys.exit(f"[build_daily] missing items: {items_path}")
    items = json.loads(items_path.read_text())

    picked = pick_items(items, args.limit)
    if not picked:
        sys.exit("[build_daily] no summarised items to include (run summarize first)")

    collected = [it for it in items if it.get("status") != "dropped"]
    per_source = {}
    for it in picked:
        per_source[it["source"]] = per_source.get(it["source"], 0) + 1
    stats = {
        "items_total": len(collected),
        "items_included": len(picked),
        "technical": sum(1 for it in picked if it.get("technical")),
        "per_source": per_source,
        "dropped": sum(1 for it in items if it.get("status") == "dropped"),
    }

    # One LLM call for the Greek editorial (short, day-level).
    editorial = llm.chat(
        prompts.user_message(
            prompts.daily_editorial([it.get("greek_title") or it.get("title", "") for it in picked])
        ),
        max_tokens=300,
        temperature=0.4,
    )

    issue = {
        "kind": "daily",
        "day": day,
        "number": next_number(day),
        "date_from": start.isoformat(),
        "date_to": end.isoformat(),
        "published_at": datetime.now(timezone.utc).isoformat(),
        "status": "published",
        "editorial": editorial.strip(),
        "items": [build_issue_payload(it, day, start.isoformat(), end.isoformat()) for it in picked],
        "stats": stats,
    }

    DAILY_DIR.mkdir(parents=True, exist_ok=True)
    issue_path = Path(args.out) if args.out else DAILY_DIR / f"{day}.json"
    issue_path.write_text(json.dumps(issue, ensure_ascii=False, indent=2) + "\n")
    print(
        f"[build_daily] wrote daily brief #{issue['number']} ({day}) with {len(picked)} items -> {issue_path}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
