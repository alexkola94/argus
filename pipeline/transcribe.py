#!/usr/bin/env python3
"""BEST-EFFORT video transcription.

Reality check (verified 2026-08-26): the player-page extraction path
(--write-auto-sub, audio download) is bot-blocked from this VPS IP —
"Sign in to confirm you're not a bot" / HTTP 429. So auto-captions can NOT be
reliably fetched here without YouTube cookies/auth.

This script tries anyway (it may work for some videos), and on ANY failure
leaves media.transcript = null and continues. The pipeline stays reliable:
videos still appear as items (title + description captured by video.py), and
the Greek summary is generated from those.

Does not delete items, does not fail the run. Prints what it did.

Usage:
    python3 pipeline/transcribe.py --week 2026-W35 --limit 2 --items-dir data/items
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def fetch_auto_captions(video_id, workdir):
    """Try yt-dlp auto-caption fetch. Returns transcript text or None."""
    out = Path(workdir) / f"cap_{video_id}.vtt"
    subprocess.run(["rm", "-f", str(out)], check=False)
    cmd = [
        "yt-dlp",
        "--js-runtimes", "node:/usr/bin/node",
        "--skip-download",
        "--write-auto-sub", "--sub-format", "vtt",
        "--sub-langs", "en.*",
        "-o", str(Path(workdir) / f"cap_{video_id}.%(id)s"),
        f"https://www.youtube.com/watch?v={video_id}",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if res.returncode != 0:
        return None, res.stderr[-300:]
    if not out.is_file():
        return None, "no vtt produced"
    return _vtt_to_text(out.read_text(errors="replace")), "ok"


def _vtt_to_text(vtt):
    lines = vtt.splitlines()
    text = []
    for line in lines:
        if "-->" in line or line.strip() in ("WEBVTT", "") or line.strip().isdigit():
            continue
        text.append(line.strip())
    return " ".join(t for t in text if t)[:4000]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", required=True)
    ap.add_argument("--limit", type=int, default=2)
    ap.add_argument("--items-dir", default="data/items")
    ap.add_argument("--workdir", default="/tmp")
    args = ap.parse_args()

    path = Path(args.items_dir) / f"{args.week}.json"
    if not path.is_file():
        sys.exit(f"[transcribe] missing items file: {path}")
    items = json.loads(path.read_text())

    videos = sorted(
        (it for it in items if it.get("source") == "youtube" and it.get("media")),
        key=lambda it: it.get("score") or 0, reverse=True,
    )[: args.limit]

    changed = 0
    for it in videos:
        vid = (it["media"] or {}).get("video_id")
        if not vid or (it["media"] or {}).get("transcript"):
            continue
        text, status = fetch_auto_captions(vid, args.workdir)
        if text:
            it["media"]["transcript"] = text
            it["text"] = it.get("text") or text  # enrich item for summarization
            it["media"]["duration_s"] = it["media"].get("duration_s")
            print(f"[transcribe] {vid}: OK ({len(text)} chars)", file=sys.stderr)
            changed += 1
        else:
            print(f"[transcribe] {vid}: {status} (kept without transcript)", file=sys.stderr)

    if changed:
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n")
    print(f"[transcribe] done; transcripts fetched: {changed}", file=sys.stderr)


if __name__ == "__main__":
    main()
