#!/usr/bin/env python3
"""Collect this week's AI videos from YouTube channel RSS feeds (reliable —
no player page, no bot-check, no 429). Merges youtube items into the week file.

Channel IDs come from config VIDEO_CHANNELS (comma-separated). Default: OpenAI.

NOTE on transcription: full player-page extraction (auto-captions / audio) is
bot-blocked from this IP (HTTP 429 / "Sign in to confirm you're not a bot").
So items carry metadata (title, description, link) + transcript:null. See
transcribe.py for the best-effort path; the Greek summary is LLM-generated
from the title + description, which we DO capture reliably.

Usage:
    python3 pipeline/video.py --week 2026-W35 --limit 3 --items-dir data/items
"""
import argparse
import hashlib
import json
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import config
from collect import week_window, current_week, parse_iso, _make_item, score_item

_FEED = "https://www.youtube.com/feeds/videos.xml?channel_id={}"
AT = "{http://www.w3.org/2005/Atom}"
MT = "{http://search.yahoo.com/mrss/}"
YT = "{http://www.youtube.com/xml/schemas/2015}"
DEFAULT_CHANNELS = "UCXZCJLdBC09xxGZ6gcdrc6A"  # OpenAI


def fetch_feed(channel_id):
    url = _FEED.format(channel_id)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_feed(xml_text):
    root = ET.fromstring(xml_text)
    out = []
    for e in root.findall(AT + "entry"):
        vid = e.find(YT + "videoId")
        title = e.find(AT + "title")
        pub = e.find(AT + "published")
        link = e.find(AT + "link")
        grp = e.find(MT + "group")
        desc = grp.find(MT + "description") if grp is not None else None
        if vid is None or title is None:
            continue
        out.append(
            {
                "video_id": vid.text,
                "title": (title.text or "").strip(),
                "published_at": (pub.text if pub is not None else None),
                "url": (link.get("href") if link is not None else f"https://www.youtube.com/watch?v={vid.text}"),
                "description": (desc.text if desc is not None else None),
            }
        )
    return out


def build_video_item(entry, channel_id):
    it = _make_item(
        "youtube",
        entry["url"],
        entry["title"] or "Untitled video",
        entry["description"],
        channel_id,  # channel as author placeholder
        parse_iso(entry["published_at"]),
    )
    it["media"] = {
        "type": "video",
        "video_id": entry["video_id"],
        "channel": channel_id,
        "duration_s": None,
        "transcript": None,
    }
    it["score"] = 0
    return it


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", default=None)
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--items-dir", default="data/items")
    ap.add_argument("--channels", default=None, help="comma-separated channel IDs")
    args = ap.parse_args()

    week = args.week or current_week()
    start, end = week_window(week)
    channels = (args.channels or config.get_env("VIDEO_CHANNELS", DEFAULT_CHANNELS)).split(",")
    channels = [c.strip() for c in channels if c.strip()]

    # Merge into existing weekly file (from collect.py), dedup by id.
    path = Path(args.items_dir) / f"{week}.json"
    items = json.loads(path.read_text()) if path.is_file() else []
    known = {it["id"] for it in items}
    if not any(it["source"] == "youtube" for it in items):
        known = {it["id"] for it in items}

    added = 0
    for channel in channels:
        try:
            entries = parse_feed(fetch_feed(channel))
            inweek = [
                e for e in entries
                if e["published_at"]
                and parse_iso(e["published_at"])
                and start <= parse_iso(e["published_at"]) < end
            ]
            print(f"[video] channel {channel}: {len(entries)} fetched, {len(inweek)} in-week", file=sys.stderr)
            for e in inweek:
                it = build_video_item(e, channel)
                if it["id"] in known:
                    continue
                it["score"] = score_item(it, start, end)
                known.add(it["id"])
                items.append(it)
                added += 1
        except Exception as exc:
            print(f"[video] channel {channel} FAILED: {exc}", file=sys.stderr)

    items.sort(key=lambda it: it.get("score") or 0, reverse=True)
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n")
    print(f"[video] added {added} videos -> {path} (total items: {len(items)})", file=sys.stderr)


if __name__ == "__main__":
    main()
