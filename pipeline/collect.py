#!/usr/bin/env python3
"""Collect AI news items from all sources into data/items/<YYYY-Www>.json.

Stdlib only. Usage:
    python3 pipeline/collect.py --week 2026-W35 --limit 30

Week window is Mon 00:00 -> next Mon 00:00 Europe/Athens, stored as UTC.
"""
import argparse
import hashlib
import html
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

ATHENS = ZoneInfo("Europe/Athens")
UA = "Mozilla/5.0 (compatible; greek-ai-news/1.0; +https://thepaire.org)"
TIMEOUT_S = 30

# Source weight used as the freshness-decayed score base.
# US lab coverage: openai/google/techreview carry Anthropic/Google/Meta model news.
SOURCE_BASE = {"techcrunch": 70, "hackernews": 0, "arxiv": 55, "openai": 80,
               "papers": 95, "google": 88, "techreview": 78, "venturebeat": 72,
               "theverge": 66, "wired": 68, "arstechnica": 70, "decrypt": 62,
               "the-decoder": 64}

# Model-release signal — lift model announcements (GPT/Gemini/Claude/Llama...) so they surface.
_MODEL_RE = re.compile(
    r"\b(gpt-?\d|gemini|claude|llama|gemma|mistral|qwen|glm|deepseek|kimi|grok|phi[ -]?|command|"
    r"nova|pixtral|olmo|mamba|dbrx|model release|new model|flagship model|next model|"
    r"model update|price[- ]perfor\w*|state[- ]of[- ]the[- ]art)\b",
    re.I,
)

# AI-relevance filter — drop non-AI items from general feeds (e.g. MIT Tech Review).
_AI_RE = re.compile(
    r"\b(ai|a\.i\.|llm|gpt|gemini|claude|anthropic|openai|gemma|deepmind|neural|"
    r"machine[- ]learning|deep[- ]learning|large[- ]language[- ]model|foundation[- ]model|"
    r"generative|agent|robot|chatbot|benchmark|diffusion|transformer|inference|"
    r"fine[- ]tun|artificial[- ]intelligence|model|dataset)\b",
    re.I,
)

# Technical-depth signal for HN/arXiv/papers items (extra score).
_TECH_RE = re.compile(
    r"\b(paper|benchmark|training|weights|open.?source|transformer|diffusion|"
    r"quantiz\w*|fine.?tun\w*|from scratch|post.?train\w*|arxiv|distill\w*|"
    r"reasoning|architecture)\b",
    re.I,
)


class _TextExtractor(HTMLParser):
    """Strip HTML tags, keep visible text."""

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def strip_html(raw):
    if not raw:
        return ""
    p = _TextExtractor()
    try:
        p.feed(raw)
    except Exception:
        return html.unescape(raw)
    text = " ".join(" ".join(p.parts).split())
    return html.unescape(text)[:4000]


def fetch(url, binary=False):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        data = resp.read()
    return data if binary else data.decode("utf-8", errors="replace")


def parse_iso(text):
    """Parse ISO-8601-ish timestamps; naive assumed UTC; returns aware datetime."""
    if not text:
        return None
    text = text.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def parse_date(text):
    """RFC822 (RSS pubDate) or ISO."""
    if not text:
        return None
    try:
        return parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return parse_iso(text)


def week_window(week):
    """Return (start, end) aware datetimes in UTC for an ISO week (Mon-Sun Athens)."""
    iso = datetime.strptime(week + "-1", "%G-W%V-%u").replace(tzinfo=ATHENS)
    start = iso
    end = iso + timedelta(days=7)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def current_week():
    now = datetime.now(ATHENS)
    # A weekly run is scheduled Sunday morning (timer). If it slips past midnight
    # into Monday, the issue must still cover the week that just ended, not the
    # brand-new (empty) week. On Monday, roll back one day to Sunday first.
    if now.weekday() == 0:  # Monday
        now = now - timedelta(days=1)
    monday = (now - timedelta(days=now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return monday.strftime("%G-W%V")


def day_window():
    """Rolling last-24h window ending now (Athens). Returns (start_utc, end_utc, day_str).
    day_str is today's local date (the daily file name + label)."""
    now = datetime.now(ATHENS)
    start = now - timedelta(hours=24)
    return start.astimezone(timezone.utc), now.astimezone(timezone.utc), now.strftime("%Y-%m-%d")


# --- Sources -------------------------------------------------------------


def fetch_techcrunch(limit):
    items = []
    url = "https://techcrunch.com/category/artificial-intelligence/feed/"
    root = ET.fromstring(fetch(url))
    ns = {"dc": "http://purl.org/dc/elements/1.1/"}
    for node in root.findall(".//item")[:limit]:
        title = node.findtext("title", "").strip()
        link = node.findtext("link", "").strip()
        desc = strip_html(node.findtext("description", ""))
        author = node.findtext("dc:creator", "", ns)
        published = parse_date(node.findtext("pubDate", ""))
        if title and link:
            items.append(
                _make_item("techcrunch", link, title, desc, author, published)
            )
    return items


def fetch_hackernews(limit, start):
    items = []
    # Algolia full-text search returns old popular stories; pin the date
    # window via created_at_i so only this week's stories come back.
    params = urllib.parse.urlencode(
        {
            "query": "AI",
            "tags": "story",
            "numericFilters": f"points>30,created_at_i>{int(start.timestamp())}",
            "hitsPerPage": limit,
        }
    )
    data = json.loads(fetch(f"https://hn.algolia.com/api/v1/search_by_date?{params}"))
    for hit in data.get("hits", []):
        link = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
        title = (hit.get("title") or "").strip()
        if not title:
            continue
        items.append(
            _make_item(
                "hackernews",
                link,
                title,
                None,
                hit.get("author"),
                parse_iso(hit.get("created_at")),
                hn_points=hit.get("points"),
            )
        )
    return items


def fetch_arxiv(limit):
    items = []
    params = urllib.parse.urlencode(
        {
            "search_query": "cat:cs.AI OR cat:cs.CL",
            "sortBy": "submittedDate",
            "sortOrder": "descending",
            "max_results": limit,
        }
    )
    url = f"http://export.arxiv.org/api/query?{params}"
    root = ET.fromstring(fetch(url))
    ns = {"a": "http://www.w3.org/2005/Atom"}
    for entry in root.findall("a:entry", ns)[:limit]:
        title = re.sub(r"\s+", " ", entry.findtext("a:title", "", ns)).strip()
        link = entry.findtext("a:id", "", ns).strip()
        summary = strip_html(entry.findtext("a:summary", "", ns))
        authors = [a.findtext("a:name", "", ns) for a in entry.findall("a:author", ns)]
        published = parse_iso(entry.findtext("a:published", "", ns))
        if title and link:
            items.append(
                _make_item(
                    "arxiv",
                    link,
                    title,
                    summary,
                    ", ".join(a for a in authors if a) or None,
                    published,
                )
            )
    return items


def fetch_openai(limit):
    items = []
    url = "https://openai.com/news/rss.xml"
    root = ET.fromstring(fetch(url))
    for node in root.findall(".//item")[:limit]:
        title = node.findtext("title", "").strip()
        link = node.findtext("link", "").strip()
        desc = strip_html(node.findtext("description", ""))
        published = parse_date(node.findtext("pubDate", ""))
        if title and link:
            items.append(_make_item("openai", link, title, desc, None, published))
    return items


def _fetch_rss_feed(source, url, limit):
    """Generic RSS 2.0 fetcher (urllib follows HTTP redirects, e.g. blog.google)."""
    items = []
    root = ET.fromstring(fetch(url))
    ns = {"dc": "http://purl.org/dc/elements/1.1/", "atom": "http://www.w3.org/2005/Atom",
          "content": "http://purl.org/rss/1.0/modules/content/"}
    for node in root.findall(".//item")[:limit]:
        title = node.findtext("title", "").strip()
        link = node.findtext("link", "").strip()
        # Some feeds carry the article text next to a one-line description; the summary needs the longer one.
        desc = max(strip_html(node.findtext("description", "")), strip_html(node.findtext("content:encoded", "", ns)), key=len)
        pub = node.findtext("pubDate", "") or node.findtext("dc:date", "", ns) or node.findtext("atom:updated", "", ns)
        author = node.findtext("dc:creator", "", ns)
        if title and link:
            items.append(_make_item(source, link, title, desc, author or None, parse_date(pub)))
    return items


def fetch_google(limit):
    """Google AI blog — Gemini/Gemma, DeepMind, Google model + product news."""
    return _fetch_rss_feed("google", "https://blog.google/technology/ai/rss/", limit)


def fetch_techreview(limit):
    """MIT Technology Review — comprehensive AI/tech coverage incl. US labs."""
    return _fetch_rss_feed("techreview", "https://www.technologyreview.com/feed/", limit)


def fetch_venturebeat(limit):
    """VentureBeat AI — product/research news, big-lab releases, startups."""
    return _fetch_rss_feed("venturebeat", "https://venturebeat.com/category/ai/feed/", limit)


def fetch_theverge(limit):
    """The Verge — broad tech; the AI-relevance filter keeps only AI items."""
    return _fetch_rss_feed("theverge", "https://www.theverge.com/rss/index.xml", limit)


def fetch_wired(limit):
    """Wired AI tag — analysis + news."""
    return _fetch_rss_feed("wired", "https://www.wired.com/feed/tag/ai/latest/rss", limit)


def fetch_arstechnica(limit):
    """Ars Technica AI — technical deep-dives and policy."""
    return _fetch_rss_feed("arstechnica", "https://arstechnica.com/ai/feed/", limit)


def fetch_decrypt(limit):
    """Decrypt — AI + crypto/emerging-tech news."""
    return _fetch_rss_feed("decrypt", "https://decrypt.co/feed", limit)


def fetch_the_decoder(limit):
    """The Decoder — AI industry news, model releases, business moves."""
    return _fetch_rss_feed("the-decoder", "https://the-decoder.com/feed/", limit)




def fetch_papers(limit):
    """HuggingFace Daily Papers JSON API — curated technical picks.
    (The /papers/rss feed is auth-gated 401 from this IP; the API is open.)"""
    items = []
    url = "https://huggingface.co/api/daily_papers"
    data = json.loads(fetch(url))
    for p in data[:limit]:
        paper = p.get("paper") or {}
        pid = paper.get("id") if isinstance(paper, dict) else None
        title = (p.get("title") or "").strip()
        if not pid or not title:
            continue
        link = f"https://huggingface.co/papers/{pid}"
        desc = (p.get("summary") or "")[:4000]
        published = parse_iso(p.get("publishedAt"))
        items.append(_make_item("papers", link, title, desc, None, published,
                                hn_points=paper.get("upvotes")))
    return items


SOURCES = {
    "techcrunch": fetch_techcrunch,
    "hackernews": fetch_hackernews,
    "arxiv": fetch_arxiv,
    "openai": fetch_openai,
    "papers": fetch_papers,
    "google": fetch_google,
    "techreview": fetch_techreview,
    "venturebeat": fetch_venturebeat,
    "theverge": fetch_theverge,
    "wired": fetch_wired,
    "arstechnica": fetch_arstechnica,
    "decrypt": fetch_decrypt,
    "the-decoder": fetch_the_decoder,
}


# --- Normalisation --------------------------------------------------------


def _make_item(source, url, title, text, author, published, hn_points=None):
    return {
        "id": hashlib.sha1(url.encode()).hexdigest()[:16],
        "source": source,
        "url": url,
        "title": title[:500],
        "text": (text or "")[:4000] or None,
        "author": author,
        "published_at": published.isoformat() if published else None,
        "topics": [],
        "score": None,  # filled after week filter
        "hn_points": hn_points,
        "media": None,
        "processed": False,
        "technical": source in ("arxiv", "papers"),
        "greek_title": None,
        "greek_summary": None,
        "status": "new",
    }


def _is_ai_relevant(item):
    text = ((item.get("title") or "") + " " + (item.get("text") or "")).lower()
    return bool(_AI_RE.search(text))


def score_item(item, start, end):
    base = SOURCE_BASE.get(item["source"], 40)
    if item["source"] == "hackernews":
        base = min(item.get("hn_points") or 0, 150)
    # Technical-depth bonus for HN deep dives; papers/arxiv are inherently technical.
    title = item.get("title") or ""
    if item["source"] == "hackernews" and _TECH_RE.search(title):
        base += 25
    # Model-release bonus (GPT/Gemini/Claude/Llama...) — favours model news over product news.
    if _MODEL_RE.search(title):
        base += 20
    if not item["published_at"]:
        return base
    published = parse_iso(item["published_at"])
    if published is None:
        return base
    # Future-dated rows (bad upstream data) clamp to 0.
    days_old = max(0.0, (end - published).total_seconds() / 86400)
    return max(0, int(base - days_old * 5))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", default=None, help="ISO week e.g. 2026-W35 (default: current)")
    ap.add_argument("--day", nargs="?", const="auto", default=None,
                    help="daily mode: <YYYY-MM-DD> or 'auto' (default today). Rolling last-24h window.")
    ap.add_argument("--limit", type=int, default=30, help="max items per source")
    ap.add_argument("--out", default="data/items")
    args = ap.parse_args()

    if args.day is not None:
        # Daily mode: rolling 24h window, filename = the day string (default today).
        start, end, day_labels = day_window()
        depth = "daily"
    else:
        week = args.week or current_week()
        start, end = week_window(week)
        day_labels = week
        depth = ""

    seen, out, failures = set(), [], []
    for name, fn in SOURCES.items():
        try:
            raw = fn(args.limit, start) if name == "hackernews" else fn(args.limit)
            kept = [
                it
                for it in raw
                if it["published_at"]
                and parse_iso(it["published_at"])
                and start <= parse_iso(it["published_at"]) < end
            ]
            print(f"[collect] {name}: fetched {len(raw)}, in-week {len(kept)}", file=sys.stderr)
            for it in kept:
                if it["id"] in seen:
                    continue
                seen.add(it["id"])
                it["score"] = score_item(it, start, end)
                out.append(it)
        except Exception as exc:  # one dead source must not kill the run
            failures.append(f"{name}: {exc}")
            print(f"[collect] {name} FAILED: {exc}", file=sys.stderr)

    # Drop non-AI items from general feeds (arxiv/papers are AI by definition).
    out = [it for it in out if it["source"] in ("arxiv", "papers") or _is_ai_relevant(it)]
    out.sort(key=lambda it: it["score"] or 0, reverse=True)

    Path(args.out).mkdir(parents=True, exist_ok=True)
    if depth:
        Path(args.out, depth).mkdir(parents=True, exist_ok=True)
    dest = Path(args.out) / depth / f"{day_labels}.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")

    print(f"[collect] wrote {len(out)} items -> {dest}", file=sys.stderr)
    if failures:
        print(f"[collect] sources failed: {'; '.join(failures)}", file=sys.stderr)
    if not out and len(failures) == len(SOURCES):
        sys.exit(1)


if __name__ == "__main__":
    main()
