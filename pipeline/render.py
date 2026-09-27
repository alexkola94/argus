#!/usr/bin/env python3
"""Render the current issue + archive + RSS/JSON feeds from data/issues/*.json
into static site/ (gitignored). Pure Python string templating, UTF-8, lang=el.

Usage:
    python3 pipeline/render.py
"""
import html as _html
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import config

_ATHENS = ZoneInfo("Europe/Athens")

_REPO = Path(__file__).resolve().parent.parent
DATA = _REPO / "data"
ISSUES = DATA / "issues"
DAILY = DATA / "daily"
SITE = _REPO / "site"

STYLE = (_REPO / "assets" / "newswire.css").read_text(encoding="utf-8")

def esc(s):
    return _html.escape(s or "", quote=True)


def week_title(issue):
    return f"Τεύχος #{issue['number']} — {issue['week']}"


MONTHS_EL = ["Ιαν","Φεβ","Μάρ","Απρ","Μάι","Ιούν","Ιούλ","Αύγ","Σεπ","Οκτ","Νοέ","Δεκ"]


def _fmt_date(iso):
    if not iso:
        return ""
    try:
        import datetime as _dt
        d = _dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(_ATHENS)
        return f"{d.day} {MONTHS_EL[d.month-1]} {d.year}"
    except Exception:
        return iso or ""


def item_block(it, index=None):
    title = it.get("greek_title") or it.get("title") or ""
    link = it.get("url") or "#"
    meta = f"<span class='src'>{esc(it.get('source',''))}</span>"
    if it.get("technical"):
        meta += "<span class='tech'>τεχνικό</span>"
    meta += f"<span class='dot'>·</span><span>{esc(_fmt_date(it.get('published_at')))}</span>"
    for t in (it.get("topics") or [])[:3]:
        meta += f"<span class='dot'>·</span><span>{esc(t)}</span>"
    if (it.get("media") or {}).get("video_id"):
        meta += f"<span class='dot'>·</span><span>βίντεο</span>"
    anchor = f" id='story-{index}'" if index is not None else ""
    return (
        f"<article class='item'{anchor}><div class='meta'>{meta}</div>"
        f"<h2><a href='{esc(link)}'>{esc(title)}</a></h2>"
        f"<p class='summary'>{esc(it.get('greek_summary') or '')}</p></article>"
    )


def story_list(items):
    links = []
    articles = []
    for index, item in enumerate(items, 1):
        title = item.get("greek_title") or item.get("title") or ""
        links.append(f"<li><a href='#story-{index}'><span>{index:02}</span>{esc(title)}</a></li>")
        articles.append(item_block(item, index))
    index_html = f"<ol>{''.join(links)}</ol>"
    return (
        "<div class='wrap wide reading-layout' id='stories'>"
        f"<details class='mobile-index'><summary>Στο δελτίο · {len(items)} θέματα</summary>{index_html}</details>"
        f"<aside class='desk-index' aria-label='Περιεχόμενα έκδοσης'><h2>Στο δελτίο</h2>"
        f"<p>{len(items)} θέματα</p>{index_html}</aside>"
        f"<div class='story-list'>{''.join(articles)}</div></div>"
    )


def _head(title):
    return (
        "<!DOCTYPE html><html lang='el'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{esc(title)}</title>"
        "<meta name='theme-color' content='#eef2ee'>"
        "<link rel='icon' type='image/svg+xml' href='/argus-mark.svg'>"
        "<link rel='apple-touch-icon' href='/apple-touch-icon.png'>"
        "<meta name='apple-mobile-web-app-title' content='Argus'>"
        "<link rel='stylesheet' href='/foundation.css'>"
        "<link rel='stylesheet' href='/style.css'>"
        "</head><body>"
        "<a class='foundation-skip-link' href='#content'>Μετάβαση στο περιεχόμενο</a>"
    )


def _nav(num_issues=None, has_dailies=True):
    archive = f"<a href='/archive.html'>Αρχείο ({num_issues})</a>" if num_issues is not None else "<a href='/archive.html'>Αρχείο</a>"
    daily = "<a href='/daily.html'>Καθημερινά</a>" if has_dailies else ""
    return (
        "<header><div class='wrap'><div class='identity'>"
        "<img class='mark' src='/argus-mark.svg' alt='' aria-hidden='true'>"
        "<a class='logo' href='/'>ARG<i>U</i>S</a></div>"
        f"<nav aria-label='Κύρια πλοήγηση'><a href='/'>Πρωτοσέλιδο</a>{daily}{archive}"
        "<a href='/feed.xml'>RSS</a></nav></div></header>"
    )


def _footer():
    return (
        "<footer><div class='wrap'><div class='foot'>"
        "<span class='brand'>ARG<i>U</i>S</span><span>Ειδήσεις τεχνητής νοημοσύνης στα ελληνικά</span>"
        "<nav><a href='https://toolbout.com' target='_blank' rel='noopener'>Σύγκριση εργαλείων</a><a href='/feed.xml'>RSS</a><a href='/feed.json'>JSON</a></nav>"
        "</div></div></footer>"
    )


def _hero(latest):
    return (
        "<div class='hero'>"
        f"<time>{esc(_fmt_date(latest.get('date_from')))} → {esc(_fmt_date(latest.get('date_to')))}</time>"
        f"<h1>{esc(week_title(latest))}</h1>"
        f"<a class='jump-stories' href='#stories'>Στα {len(latest.get('items', []))} θέματα <span aria-hidden='true'>↓</span></a>"
        "</div>"
    )


def _editorial(latest):
    return (
        "<section class='editorial'><h2>Η εικόνα της εβδομάδας</h2>"
        f"<p>{esc(latest.get('editorial',''))}</p></section>"
    )


# --- daily brief renderers -------------------------------------------------


def daily_title(daily):
    return f"Σημερινή σύνοψη #{daily['number']} — {_fmt_date(daily.get('day'))}"


def daily_hero(daily):
    return (
        "<div class='hero'>"
        f"<time>{esc(_fmt_date(daily.get('day')))} · σημερινή ενημέρωση</time>"
        f"<h1>{esc(daily_title(daily))}</h1>"
        f"<a class='jump-stories' href='#stories'>Στα {len(daily.get('items', []))} θέματα <span aria-hidden='true'>↓</span></a>"
        "</div>"
    )


def daily_editorial(daily):
    return (
        "<section class='editorial'><h2>Σύνοψη</h2>"
        f"<p>{esc(daily.get('editorial',''))}</p></section>"
    )


def weekly_tease(latest):
    if not latest:
        return ""
    return (
        "<section class='editorial weekly-tease'>"
        "<h2>Εβδομαδιαίο τεύχος</h2>"
        f"<p><a href='/issues/{esc(latest['week'])}.html'>{esc(week_title(latest))}</a> — "
        f"{len(latest.get('items', []))} θέματα (πλήρης ανάλυση στο τεύχος).</p></section>"
    )


def render_index(dailies, latest, num_issues):
    if not dailies and not latest:
        out = [_head("Argus"), _nav(num_issues, has_dailies=False)]
        out.append("<main id='content' tabindex='-1'><div class='wrap'>")
        out.append("<div class='hero'><h1>Argus</h1></div>")
        out.append("</div></main>")
        out.append(_footer())
        out.append("</body></html>")
        return "\n".join(out)
    title = f"{daily_title(dailies[0])} | Argus" if dailies else f"{week_title(latest)} | Argus"
    out = [_head(title), _nav(num_issues, has_dailies=bool(dailies))]
    if not dailies:
        # no daily brief yet -> fall back to the weekly issue as the homepage
        out.append("<main id='content' tabindex='-1'><div class='wrap'>")
        out.append(_hero(latest))
        out.append(_editorial(latest))
        out.append("</div>")
        out.append(story_list(latest.get("items", [])))
        out.append("</main>")
        out.append(_footer())
        out.append("</body></html>")
        return "\n".join(out)

    latest_d = dailies[0]
    out.append("<main id='content' tabindex='-1'><div class='wrap'>")
    out.append(daily_hero(latest_d))
    out.append(daily_editorial(latest_d))
    out.append("</div>")
    out.append(story_list(latest_d.get("items", [])))
    out.append("<div class='wrap'>")
    out.append(weekly_tease(latest))
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_daily_page(daily):
    out = [_head(f"{daily_title(daily)} | Argus"), _nav()]
    out.append("<main id='content' tabindex='-1'><div class='wrap'>")
    out.append(daily_hero(daily))
    out.append(daily_editorial(daily))
    out.append("</div>")
    out.append(story_list(daily.get("items", [])))
    out.append("</main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_daily_index(dailies):
    out = [_head("Καθημερινές | Argus"), _nav()]
    out.append("<main id='content' tabindex='-1'><div class='wrap'>")
    out.append("<div class='hero'><time>Καθημερινά δελτία</time><h1>Καθημερινές</h1></div>")
    for d in dailies:
        out.append(
            f"<article class='item'><div class='meta'><span class='src'>ΚΑΘΗΜΕΡΙΝΑ #{d['number']}</span>"
            f"<span class='dot'>·</span><span>{esc(_fmt_date(d['day']))}</span>"
            f"<span class='dot'>·</span><span>{len(d.get('items', []))} θέματα</span></div>"
            f"<h2><a href='/daily/{esc(d['day'])}.html'>{esc(daily_title(d))}</a></h2></article>"
        )
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_archive(issues, dailies):
    out = [_head("Αρχείο | Argus"), _nav(len(issues) if issues else None, has_dailies=bool(dailies))]
    out.append("<main id='content' tabindex='-1'><div class='wrap'>")
    out.append("<div class='hero'><time>Όλα τα τεύχη</time><h1>Αρχείο</h1></div>")
    if dailies:
        out.append("<section class='editorial'><h2>Καθημερινά</h2></section>")
        for d in dailies:
            out.append(
                f"<article class='item'><div class='meta'><span class='src'>ΚΑΘΗΜΕΡΙΝΑ #{d['number']}</span>"
                f"<span class='dot'>·</span><span>{esc(_fmt_date(d['day']))}</span>"
                f"<span class='dot'>·</span><span>{len(d.get('items', []))} θέματα</span></div>"
                f"<h2><a href='/daily/{esc(d['day'])}.html'>{esc(daily_title(d))}</a></h2></article>"
            )
    out.append("<section class='editorial'><h2>Εβδομαδιαία τεύχη</h2></section>")
    for issue in issues:
        out.append(
            f"<article class='item'><div class='meta'><span class='src'>ΤΕΥΧΟΣ {issue['number']}</span>"
            f"<span class='dot'>·</span><span>{esc(issue['week'])}</span>"
            f"<span class='dot'>·</span><span>{len(issue.get('items', []))} θέματα</span></div>"
            f"<h2><a href='/issues/{esc(issue['week'])}.html'>{esc(week_title(issue))}</a></h2></article>"
        )
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_issue_html(issue, index, has_dailies=True):
    out = [_head(f"{week_title(issue)} | Argus"), _nav(has_dailies=has_dailies)]
    out.append("<main id='content' tabindex='-1'><div class='wrap'>")
    out.append(_hero(issue))
    out.append(_editorial(issue))
    out.append("</div>")
    out.append(story_list(issue.get("items", [])))
    out.append("</main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_rss(latest):
    def pub_date(s):
        try:
            return datetime.fromisoformat(s).strftime("%a, %d %b %Y %H:%M:%S +0000")
        except Exception:
            return datetime.utcnow().strftime("%a, %d %b %Y %H:%M:%S +0000")
    items_xml = ""
    for it in latest.get("items", []):
        guid = it.get("url") or it.get("id")
        title = it.get("greek_title") or it.get("title") or ""
        items_xml += (
            "<item>"
            f"<title>{esc(title)}</title>"
            f"<link>{esc(it.get('url', ''))}</link>"
            f"<guid>{esc(guid)}</guid>"
            f"<pubDate>{pub_date(it.get('published_at'))}</pubDate>"
            f"<description>{esc(it.get('greek_summary') or '')}</description>"
            "</item>"
        )
    base = config.get_env("SITE_BASE_URL", "http://46.225.237.118").rstrip("/")
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<rss version='2.0'><channel>"
        "<title>Argus</title>"
        f"<link>{base}/</link>"
        "<description>Εβδομαδιαία νέα τεχνητής νοημοσύνης στα ελληνικά</description>"
        f"<lastBuildDate>{pub_date(latest.get('published_at'))}</lastBuildDate>"
        f"{items_xml}</channel></rss>"
    )


def render_rss_daily(daily):
    def pub_date(s):
        try:
            return datetime.fromisoformat(s).strftime("%a, %d %b %Y %H:%M:%S +0000")
        except Exception:
            return datetime.utcnow().strftime("%a, %d %b %Y %H:%M:%S +0000")
    items_xml = ""
    for it in daily.get("items", []):
        guid = it.get("url") or it.get("id")
        title = it.get("greek_title") or it.get("title") or ""
        items_xml += (
            "<item>"
            f"<title>{esc(title)}</title>"
            f"<link>{esc(it.get('url', ''))}</link>"
            f"<guid>{esc(guid)}</guid>"
            f"<pubDate>{pub_date(it.get('published_at'))}</pubDate>"
            f"<description>{esc(it.get('greek_summary') or '')}</description>"
            "</item>"
        )
    base = config.get_env("SITE_BASE_URL", "http://46.225.237.118").rstrip("/")
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<rss version='2.0'><channel>"
        "<title>Argus — Καθημερινά</title>"
        f"<link>{base}/daily.html</link>"
        "<description>Ημερήσια νέα τεχνητής νοημοσύνης στα ελληνικά</description>"
        f"<lastBuildDate>{pub_date(daily.get('published_at'))}</lastBuildDate>"
        f"{items_xml}</channel></rss>"
    )


def render_jsonfeed(latest):
    base = config.get_env("SITE_BASE_URL", "http://46.225.237.118").rstrip("/")
    items = []
    for it in latest.get("items", []):
        items.append({
            "id": it.get("id") or it.get("url"),
            "url": it.get("url"),
            "title": it.get("greek_title") or it.get("title"),
            "summary": it.get("greek_summary"),
            "date_published": it.get("published_at"),
            "tags": it.get("topics", []),
        })
    return json.dumps({
        "version": "https://jsonfeed.org/version/1.1",
        "title": "Argus",
        "home_page_url": f"{base}/",
        "feed_url": f"{base}/feed.json",
        "description": "Εβδομαδιαία νέα τεχνητής νοημοσύνης στα ελληνικά",
        "items": items,
    }, ensure_ascii=False, indent=2)


def main():
    issues, dailies = [], []

    if ISSUES.is_dir():
        for p in sorted(ISSUES.glob("*.json")):
            try:
                issues.append(json.loads(p.read_text(encoding="utf-8")))
            except Exception as exc:
                print(f"[render] skip {p.name}: {exc}", file=sys.stderr)
    if DAILY.is_dir():
        for p in sorted(DAILY.glob("*.json")):
            try:
                dailies.append(json.loads(p.read_text(encoding="utf-8")))
            except Exception as exc:
                print(f"[render] skip {p.name}: {exc}", file=sys.stderr)

    if not issues and not dailies:
        sys.exit("[render] nothing to render (no weekly issues, no daily briefs)")

    issues.sort(key=lambda i: i.get("number", 0))
    dailies.sort(key=lambda d: d.get("day", ""), reverse=True)  # newest first
    latest = issues[-1] if issues else None
    n = len(issues)

    SITE.mkdir(parents=True, exist_ok=True)
    _icon = _REPO / "assets" / "apple-touch-icon.png"
    if _icon.is_file():
        shutil.copyfile(_icon, SITE / "apple-touch-icon.png")
    shutil.copyfile(_REPO / "assets" / "argus-mark.svg", SITE / "argus-mark.svg")
    shutil.copyfile(_REPO / "assets" / "foundation.css", SITE / "foundation.css")
    # Google Search Console ownership proof — must stay at the site root forever
    # ("To stay verified, don't remove the file"). Re-copied on every render so
    # a rebuild can never drop the verification.
    shutil.copyfile(_REPO / "assets" / "google406e91747628b83d.html", SITE / "google406e91747628b83d.html")
    shutil.copytree(_REPO / "assets" / "fonts", SITE / "fonts", dirs_exist_ok=True)
    (SITE / "index.html").write_text(render_index(dailies, latest, n), encoding="utf-8")
    (SITE / "archive.html").write_text(render_archive(issues, dailies), encoding="utf-8")
    if dailies:
        (SITE / "daily.html").write_text(render_daily_index(dailies), encoding="utf-8")
        (SITE / "feed-daily.xml").write_text(render_rss_daily(dailies[0]), encoding="utf-8")
    if latest:
        (SITE / "feed.xml").write_text(render_rss(latest), encoding="utf-8")
        (SITE / "feed.json").write_text(render_jsonfeed(latest), encoding="utf-8")
    (SITE / "style.css").write_text(STYLE, encoding="utf-8")
    (SITE / "site.js").unlink(missing_ok=True)

    # Weekly per-issue pages under site/issues/
    (SITE / "issues").mkdir(parents=True, exist_ok=True)
    for i, issue in enumerate(issues, 1):
        (SITE / "issues" / f"{issue['week']}.html").write_text(render_issue_html(issue, i, has_dailies=bool(dailies)), encoding="utf-8")

    # Daily per-day pages under site/daily/
    if dailies:
        (SITE / "daily").mkdir(parents=True, exist_ok=True)
        for daily in dailies:
            (SITE / "daily" / f"{daily['day']}.html").write_text(render_daily_page(daily), encoding="utf-8")

    print(
        f"[render] wrote {len(issues)} weekly issue(s) + {len(dailies)} daily brief(s) + index/archive/feeds -> {SITE}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
