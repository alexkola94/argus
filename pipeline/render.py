#!/usr/bin/env python3
"""Render the current issue + archive + RSS/JSON feeds from data/issues/*.json
into static site/ (gitignored). Pure Python string templating, UTF-8, lang=el.

Usage:
    python3 pipeline/render.py
"""
import html as _html
import hashlib
import json
import math
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import config
import english

_ATHENS = ZoneInfo("Europe/Athens")

_REPO = Path(__file__).resolve().parent.parent
DATA = _REPO / "data"
ISSUES = DATA / "issues"
DAILY = DATA / "daily"
SITE = _REPO / "site"

STYLE = (_REPO / "assets" / "newswire.css").read_text(encoding="utf-8")

STYLE_VERSION = hashlib.sha256(STYLE.encode()).hexdigest()[:12]
READER_VERSION = hashlib.sha256((_REPO / "assets" / "reader.js").read_bytes()).hexdigest()[:12]

# Pull-to-refresh on the masthead logo. Both files are vendored as they are and
# never edited here; reader.js starts the module.
PULL_REFRESH_ASSETS = ("pull-logo-refresh.css", "pull-logo-refresh.global.js")
PULL_REFRESH_CSS_VERSION, PULL_REFRESH_JS_VERSION = (
    hashlib.sha256((_REPO / "assets" / name).read_bytes()).hexdigest()[:12] for name in PULL_REFRESH_ASSETS
)

# Canonical public base for sitemap.xml, robots.txt, canonical links and the
# feeds. config.env on the VPS sets SITE_BASE_URL=https://ai.generalsvc.com.
BASE = config.get_env("SITE_BASE_URL", "https://ai.generalsvc.com").rstrip("/")

OG_IMAGE = "/og-argus.png"
SITE_TAGLINE = "Ειδήσεις τεχνητής νοημοσύνης στα ελληνικά"
SITE_DESC = "Ειδήσεις τεχνητής νοημοσύνης στα ελληνικά — εβδομαδιαία τεύχη και ημερήσιες συνόψεις."


# The English edition reuses these renderers. main() switches it on for the pages under /en/.
PREFIX = ""
BILINGUAL = set()  # paths, without the prefix, that exist in both languages


def use_english(on):
    global PREFIX
    PREFIX = "/en" if on else ""


def _(text):
    return english.STRINGS[text] if PREFIX else text


def english_issue(issue):
    """The English edition of an issue, or None when it has none."""
    items = [{**it, "greek_title": it["en_title"], "greek_summary": it["en_summary"],
              "topics": [t for t in it.get("topics") or [] if not re.search("[Ά-ώ]", t)]}
             for it in issue.get("items", []) if it.get("en_title") and it.get("en_summary")]
    if not issue.get("editorial_en") or not items:
        return None
    return {**issue, "editorial": issue["editorial_en"], "items": items}


def _desc(text, fallback=None):
    """Meta-description from free text: one line, ~155 chars, ellipsis."""
    t = " ".join((text or "").split())
    if not t:
        return fallback or _(SITE_DESC)
    return t[:155].rstrip() + ("…" if len(t) > 155 else "")

def esc(s):
    return _html.escape(s or "", quote=True)


MONTHS_EL = ["Ιαν","Φεβ","Μάρ","Απρ","Μάι","Ιούν","Ιούλ","Αύγ","Σεπ","Οκτ","Νοέ","Δεκ"]


def week_span(issue):
    """The issue's dates for people: 14–21 Δεκ 2026. The ISO week when a date is missing."""
    start, end = (_fmt_date(issue.get(key)).split() for key in ("date_from", "date_to"))
    if not start or not end:
        return issue["week"]
    shared = 2 if start[1:] == end[1:] else 1 if start[2] == end[2] else 0
    return f"{' '.join(start[:3 - shared])}–{' '.join(end)}"


def week_title(issue):
    return f"{_('Τεύχος')} {issue['number']}, {week_span(issue)}"


def _fmt_date(iso):
    if not iso:
        return ""
    try:
        import datetime as _dt
        d = _dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(_ATHENS)
        return f"{d.day} {(english.MONTHS if PREFIX else MONTHS_EL)[d.month-1]} {d.year}"
    except Exception:
        return ""


# A story page with less text than this is still published, but search engines are asked to skip it.
INDEX_MIN_WORDS = 60
# Hacker News gives a title and no text, so those summaries (issues up to 2026-W47) were guessed from the title.
UNSOURCED = {"hackernews"}


def load_edition(path):
    """An edition's JSON without the summaries that have no source text. The file itself never changes."""
    edition = json.loads(path.read_text(encoding="utf-8"))
    for it in edition.get("items", []):
        if it.get("source") in UNSOURCED:
            it["greek_summary"] = ""
    return edition


def story_path(it):
    """The story's own page, or None without a summary to show or an id that can be a file name."""
    story_id = str(it.get("id") or "")
    return f"/stories/{story_id}.html" if it.get("greek_summary") and re.fullmatch(r"[0-9a-f]{16}", story_id) else None


def story_indexed(it):
    return len((it.get("greek_summary") or "").split()) >= INDEX_MIN_WORDS


def _story_meta(it):
    meta = f"<span class='src'>{esc(it.get('source',''))}</span>"
    if it.get("technical"):
        meta += f"<span class='tech'>{_('τεχνικό')}</span>"
    shown_date = _fmt_date(it.get('published_at'))
    if shown_date:
        meta += f"<span class='dot'>·</span><span>{esc(shown_date)}</span>"
    for t in (it.get("topics") or [])[:3]:
        meta += f"<span class='dot'>·</span><span>{esc(t)}</span>"
    if (it.get("media") or {}).get("video_id"):
        meta += f"<span class='dot'>·</span><span>{_('βίντεο')}</span>"
    return meta


def item_block(it, index=None, has_page=False):
    title = it.get("greek_title") or it.get("title") or ""
    link = it.get("url") or "#"
    headline_link = PREFIX + story_path(it) if has_page and story_path(it) else link
    meta = _story_meta(it)
    anchor = f" id='story-{index}'" if index is not None else ""
    return (
        f"<article class='item' data-topics='{esc(json.dumps(it.get('topics') or [], ensure_ascii=False))}'{anchor}><div class='meta'>{meta}</div>"
        f"<h2><a href='{esc(headline_link)}'>{esc(title)}</a></h2>"
        + (f"<p class='summary'>{esc(it['greek_summary'])}</p>" if it.get("greek_summary") else "")
        + f"<a class='source-link' href='{esc(link)}'>{_('Διαβάστε την πηγή')} <span aria-hidden='true'>↗</span></a></article>"
    )


def story_list(items, has_pages=False):
    if not items:
        return ("<div class='wrap wide reading-layout' id='stories'><div class='story-content'>"
                f"<p class='empty-edition'>{_('Δεν υπάρχουν θέματα σε αυτή την έκδοση.')}</p></div></div>")
    links = []
    articles = []
    for index, item in enumerate(items, 1):
        title = item.get("greek_title") or item.get("title") or ""
        links.append(f"<li><a href='#story-{index}'><span>{index:02}</span>{esc(title)}</a></li>")
        articles.append(item_block(item, index, has_pages))
    topics = sorted({str(topic) for item in items for topic in item.get("topics", [])})
    options = "".join(f"<option value='{esc(topic)}'>{esc(topic)}</option>" for topic in topics)
    controls = (f"<form class='reader-tools' role='search' hidden><label>{_('Αναζήτηση στο τεύχος')}<input type='search' id='story-search' aria-controls='story-list' enterkeyhint='search' autocomplete='off' placeholder='{_('Τίτλος, πηγή ή λέξη…')}'></label>"
                f"<label>{_('Θέμα')}<select id='story-topic' aria-controls='story-list'><option value=''>{_('Όλα τα θέματα')}</option>{options}</select></label>"
                f"<button type='reset'>{_('Καθαρισμός')}</button><p id='story-count' role='status' aria-live='polite'></p></form>")
    index_html = f"<ol>{''.join(links)}</ol>"
    return (
        "<div class='wrap wide reading-layout' id='stories'>"
        f"<details class='mobile-index'><summary>{_('Στο δελτίο')} · {len(items)} {_('θέματα')}</summary>{index_html}</details>"
        f"<aside class='desk-index' aria-label='{_('Περιεχόμενα έκδοσης')}'><h2>{_('Στο δελτίο')}</h2>"
        f"<p>{len(items)} {_('θέματα')}</p>{index_html}</aside>"
        f"<div class='story-content'>{controls}<div class='story-list' id='story-list'>{''.join(articles)}</div><p id='no-stories' hidden>{_('Δεν βρέθηκαν θέματα. Δοκιμάστε άλλη λέξη ή κατηγορία.')} <button type='button' class='reset-story-filters'>{_('Καθαρισμός φίλτρων')}</button></p></div></div>"
    )


def _og_image():
    return "/og-argus-en.png" if PREFIX else OG_IMAGE


def _head(title, description="", path="/", og_type="website", robots="index,follow", ld=None):
    # Google-standard head: description, robots, canonical, Open Graph,
    # Twitter card, JSON-LD WebSite, RSS autodiscovery. Every page carries the
    # full set so crawlers (Google, Facebook, X, feed readers) get consistent
    # metadata without extra round-trips.
    desc = _desc(description)
    canonical = BASE + PREFIX + path
    languages = "".join(
        f"<link rel='alternate' hreflang='{lang}' href='{esc(BASE + prefix + path)}'>"
        for lang, prefix in (("el", ""), ("en", "/en"), ("x-default", "/en"))) if path in BILINGUAL else ""
    ld = json.dumps(ld or {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "Argus",
        "url": BASE + PREFIX + "/",
        "inLanguage": "en" if PREFIX else "el",
        "description": _(SITE_DESC),
        "publisher": {"@type": "Organization", "name": "Argus", "url": BASE + "/"},
    }, ensure_ascii=False).replace("<", "\\u003c")
    return (
        f"<!DOCTYPE html><html lang='{'en' if PREFIX else 'el'}'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{esc(title)}</title>"
        f"<meta name='description' content='{esc(desc)}'>"
        f"<meta name='robots' content='{robots}'>"
        f"<link rel='canonical' href='{esc(canonical)}'>{languages}"
        "<meta name='theme-color' content='#eef2ee'>"
        "<link rel='icon' href='/favicon.ico' sizes='any'>"
        "<link rel='icon' type='image/png' sizes='16x16' href='/favicon-16.png'>"
        "<link rel='icon' type='image/png' sizes='32x32' href='/favicon-32.png'>"
        "<link rel='icon' type='image/png' sizes='48x48' href='/favicon-48.png'>"
        "<link rel='icon' type='image/svg+xml' href='/argus-mark.svg'>"
        "<link rel='apple-touch-icon' href='/apple-touch-icon.png'>"
        "<meta name='apple-mobile-web-app-title' content='Argus'>"
        f"<link rel='alternate' type='application/rss+xml' title='Argus RSS' href='{PREFIX}/feed.xml'>"
        f"<meta property='og:site_name' content='Argus'>"
        f"<meta property='og:type' content='{og_type}'>"
        f"<meta property='og:locale' content='{'en_US' if PREFIX else 'el_GR'}'>"
        f"<meta property='og:title' content='{esc(title)}'>"
        f"<meta property='og:description' content='{esc(desc)}'>"
        f"<meta property='og:url' content='{canonical}'>"
        f"<meta property='og:image' content='{BASE}{_og_image()}'>"
        "<meta property='og:image:width' content='1200'><meta property='og:image:height' content='630'>"
        f"<meta property='og:image:alt' content='Argus. {esc(_(SITE_TAGLINE))}'>"
        f"<meta name='twitter:card' content='summary_large_image'>"
        f"<meta name='twitter:title' content='{esc(title)}'>"
        f"<meta name='twitter:description' content='{esc(desc)}'>"
        f"<script type='application/ld+json'>{ld}</script>"
        "<link rel='stylesheet' href='/foundation.css'>"
        f"<link rel='stylesheet' href='/style.css?v={STYLE_VERSION}'>"
        f"<link rel='stylesheet' href='/pull-logo-refresh.css?v={PULL_REFRESH_CSS_VERSION}'>"
        f"<script src='/pull-logo-refresh.global.js?v={PULL_REFRESH_JS_VERSION}' defer></script>"
        f"<script src='/reader.js?v={READER_VERSION}' defer></script><script src='/m.js' defer></script></head><body>"
        f"<a class='foundation-skip-link' href='#content'>{_('Μετάβαση στο περιεχόμενο')}</a>"
    )


def _language_link(path):
    """The same page in the other language, or that language's front page. Nothing until an English issue exists."""
    if not BILINGUAL:
        return ""
    lang, prefix, name, short = ("el", "", "Ελληνικά", "ΕΛ") if PREFIX else ("en", "/en", "English", "EN")
    target = prefix + (path if path in BILINGUAL else "/")
    return f"<a class='language' href='{esc(target)}' lang='{lang}' hreflang='{lang}' aria-label='{name}'>{short}</a>"


def _nav(num_issues=None, has_dailies=True, path="/"):
    archive = f"<a href='{PREFIX}/archive.html'>{_('Αρχείο')}{f' ({num_issues})' if num_issues is not None else ''}</a>"
    daily = "<a href='/daily.html'>Καθημερινά</a>" if has_dailies else ""
    return (
        # data-plr-logo: what the pull-to-refresh gesture animates, the mark and
        # the wordmark as one unit. The header carries the status text a screen
        # reader hears while the page reloads.
        f"<header data-plr-refreshing='{_('Ανανέωση σελίδας')}'><div class='wrap'><div class='identity' data-plr-logo>"
        "<img class='mark' src='/argus-mark.svg' alt='' aria-hidden='true'>"
        f"<a class='logo' href='{PREFIX}/'>ARGUS</a></div>"
        f"<nav aria-label='{_('Κύρια πλοήγηση')}'><a href='{PREFIX}/'>{_('Πρωτοσέλιδο')}</a>{daily}{archive}"
        f"<a href='{PREFIX}/feed.xml'>RSS</a>{_language_link(path)}</nav></div></header>"
    )


# The owner's sibling site. Linked from the footer and from one labelled block
# at the end of an edition; the campaign value names the placement.
TOOLBOUT_URL = "https://toolbout.com/"


def toolbout_url(campaign):
    return f"{TOOLBOUT_URL}?utm_source=argus&utm_medium=referral&utm_campaign={campaign}{'-en' if PREFIX else ''}"


def house_link(campaign):
    """The house link that closes an edition. It stays outside the story list
    and the feeds: the label says whose site it is, the link says its language."""
    return (
        "<aside class='house-link' aria-labelledby='house-link-label'>"
        f"<p class='house-label' id='house-link-label'>{_('Από την ίδια ομάδα')}</p>"
        "<p>" + _("Διαλέγετε εργαλείο AI; Το toolbout συγκρίνει εργαλεία ένα προς ένα, "
                  "με πηγές και ημερομηνία σε κάθε σύγκριση.") + "</p>"
        f"<a href='{esc(toolbout_url(campaign))}' target='_blank' rel='noopener'>{_('Δείτε τις συγκρίσεις (στα αγγλικά)')}</a>"
        "</aside>"
    )


def _footer():
    return (
        "<footer><div class='wrap'><div class='foot'>"
        f"<span class='brand'>ARGUS</span><span>{_(SITE_TAGLINE)}</span>"
        f"<nav><a href='{PREFIX}/about.html'>{_('Πώς λειτουργεί')}</a><a href='{esc(toolbout_url('footer'))}' target='_blank' rel='noopener'>{_('Σύγκριση εργαλείων')}</a><a href='{PREFIX}/feed.xml'>RSS</a><a href='{PREFIX}/feed.json'>JSON</a></nav>"
        "</div></div></footer>"
    )


def issue_facts(issue):
    items = issue.get("items", [])
    sources = len({item.get("source") for item in items if item.get("source")})
    words = len((issue.get("editorial", "") + " " + " ".join(item.get("greek_summary", "") for item in items)).split())
    minutes = max(1, math.ceil(words / 200))
    return f"<p class='issue-facts'>{len(items)} {_('θέματα')} <span>·</span> {sources} {_('πηγές')} <span>·</span> ~{minutes} {_('λεπτά ανάγνωσης')}</p>"


def _hero(latest):
    return (
        "<div class='hero'>"
        f"<time datetime='{esc(latest.get('date_from') or '')}'>{esc(_fmt_date(latest.get('date_from')))} → {esc(_fmt_date(latest.get('date_to')))}</time>"
        f"<h1>{_('Η εβδομάδα στην τεχνητή νοημοσύνη')}</h1><p class='issue-edition'>{_('Τεύχος')} {esc(str(latest['number']))}</p>"
        + issue_facts(latest) +
        f"<a class='jump-stories' href='#stories'>{_('Στα {} θέματα').format(len(latest.get('items', [])))} <span aria-hidden='true'>↓</span></a>"
        "</div>"
    )


def _editorial(latest):
    return (
        f"<section class='editorial'><h2>{_('Η εικόνα της εβδομάδας')}</h2>"
        f"<p>{esc(latest.get('editorial',''))}</p></section>"
    )


# --- daily brief renderers -------------------------------------------------


def daily_title(daily):
    return f"Ημερήσια σύνοψη #{daily['number']} — {_fmt_date(daily.get('day'))}"


def daily_hero(daily):
    return (
        "<div class='hero'>"
        f"<time>{esc(_fmt_date(daily.get('day')))} · ημερήσιο δελτίο</time>"
        f"<h1>Το ημερήσιο δελτίο AI</h1><p class='issue-edition'>{esc(daily_title(daily))}</p>"
        + issue_facts(daily) +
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
    title = f"{daily_title(dailies[0])} | Argus" if dailies else f"{_(SITE_TAGLINE)} | Argus"
    desc = (dailies[0].get("editorial", "") if dailies else latest.get("editorial", ""))
    out = [_head(title, desc, "/"), _nav(num_issues, has_dailies=bool(dailies))]
    if not dailies:
        # no daily brief yet -> fall back to the weekly issue as the homepage
        out.append("<main id='content' tabindex='-1'><div class='wrap'>")
        out.append(_hero(latest))
        out.append(_editorial(latest))
        out.append("</div>")
        out.append(story_list(latest.get("items", []), has_pages=True))
        out.append("<div class='wrap'>")
        out.append(house_link("home"))
        out.append("</div></main>")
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
    out.append(house_link("home"))
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_daily_page(daily):
    out = [_head(f"{daily_title(daily)} | Argus", daily.get("editorial", ""), f"/daily/{esc(daily['day'])}.html"), _nav()]
    out.append("<main id='content' tabindex='-1'><div class='wrap'>")
    out.append(daily_hero(daily))
    out.append(daily_editorial(daily))
    out.append("</div>")
    out.append(story_list(daily.get("items", [])))
    out.append("<div class='wrap'>")
    out.append(house_link("daily"))
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_daily_index(dailies):
    out = [_head("Καθημερινές | Argus", "Όλες οι ημερήσιες συνόψεις του Argus — ειδήσεις τεχνητής νοημοσύνης στα ελληνικά.", "/daily.html"), _nav()]
    out.append("<main id='content' tabindex='-1' class='edition-index'><div class='wrap'>")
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
    out = [_head(f"{_('Αρχείο')} | Argus", _("Το αρχείο όλων των τευχών του Argus — ειδήσεις τεχνητής νοημοσύνης στα ελληνικά."), "/archive.html"), _nav(len(issues) if issues else None, has_dailies=bool(dailies), path="/archive.html")]
    out.append("<main id='content' tabindex='-1' class='edition-index'><div class='wrap'>")
    out.append(f"<div class='hero'><time>{_('Όλα τα τεύχη')}</time><h1>{_('Αρχείο')}</h1></div>")
    if dailies:
        out.append("<section class='editorial'><h2>Καθημερινά</h2></section>")
        for d in reversed(dailies):
            out.append(
                f"<article class='item'><div class='meta'><span class='src'>ΚΑΘΗΜΕΡΙΝΑ #{d['number']}</span>"
                f"<span class='dot'>·</span><span>{esc(_fmt_date(d['day']))}</span>"
                f"<span class='dot'>·</span><span>{len(d.get('items', []))} θέματα</span></div>"
                f"<h2><a href='/daily/{esc(d['day'])}.html'>{esc(daily_title(d))}</a></h2></article>"
            )
    out.append(f"<section class='editorial'><h2>{_('Εβδομαδιαία τεύχη')}</h2></section>")
    for issue in reversed(issues):
        items = issue.get("items", [])
        lead = (items[0].get("greek_title") or items[0].get("title")) if items else None
        headline = week_title(issue) if not lead else lead if len(items) == 1 else _("{} και άλλα {}").format(lead, len(items) - 1)
        out.append(
            f"<article class='item'><div class='meta'><span class='src'>{_('ΤΕΥΧΟΣ')} {issue['number']}</span>"
            f"<span class='dot'>·</span><span>{esc(week_span(issue))}</span>"
            f"<span class='dot'>·</span><span>{len(items)} {_('θέματα')}</span></div>"
            f"<h2><a href='{PREFIX}/issues/{esc(issue['week'])}.html'>{esc(headline)}</a></h2></article>"
        )
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_issue_html(issue, index, has_dailies=True):
    path = f"/issues/{issue['week']}.html"
    out = [_head(f"{_('Νέα τεχνητής νοημοσύνης')} {week_span(issue)} | Argus", issue.get("editorial", ""), path), _nav(has_dailies=has_dailies, path=path)]
    out.append("<main id='content' tabindex='-1'><div class='wrap'>")
    out.append(_hero(issue))
    out.append(_editorial(issue))
    out.append("</div>")
    out.append(story_list(issue.get("items", []), has_pages=True))
    out.append("<div class='wrap'>")
    out.append(house_link("weekly"))
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def related_stories(it, issue, issues, limit=4):
    """Stories that share the most topics, newest first; the rest of the same issue fills the list."""
    topics = set(it.get("topics") or [])
    others = [(other, home) for home in sorted(issues, key=lambda i: i.get("number", 0), reverse=True)
              for other in home.get("items", []) if other is not it and story_path(other)]
    shared = [pair for pair in others if topics & set(pair[0].get("topics") or [])]
    shared.sort(key=lambda pair: -len(topics & set(pair[0].get("topics") or [])))
    picked = shared[:limit]
    picked += [pair for pair in others if pair[1] is issue and pair not in picked][:limit - len(picked)]
    return [pair[0] for pair in picked]


def render_story(it, position, issue, issues):
    title = it.get("greek_title") or it.get("title") or ""
    summary = it.get("greek_summary") or ""
    url = it.get("url") or ""
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    path = story_path(it)
    organization = {"@type": "Organization", "name": "Argus", "url": BASE + "/"}
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": title, "description": _desc(summary),
          "inLanguage": "en" if PREFIX else "el", "mainEntityOfPage": BASE + PREFIX + path, "image": BASE + _og_image(), "isBasedOn": url,
          "author": organization, "publisher": organization}
    if _lastmod(issue.get("published_at")):
        ld["datePublished"] = issue["published_at"]
    original = it.get("title") or ""
    original_html = (f"<p class='story-original'>{_('Αρχικός τίτλος:')} <span lang='en'>{esc(original)}</span></p>"
                     if original and original != title else "")
    related = "".join(
        f"<li><a href='{PREFIX}{story_path(other)}'>{esc(other.get('greek_title') or other.get('title') or '')}</a>"
        f"<span>{esc(other.get('source') or '')}"
        + (f" · {esc(_fmt_date(other.get('published_at')))}" if _fmt_date(other.get("published_at")) else "") + "</span></li>"
        for other in related_stories(it, issue, issues))
    issue_url = f"{PREFIX}/issues/{esc(issue['week'])}.html"
    return "\n".join([
        _head(f"{title} | Argus", summary, path, og_type="article",
              robots="index,follow" if story_indexed(it) else "noindex,follow", ld=ld),
        _nav(has_dailies=False, path=path),
        "<main id='content' tabindex='-1'><div class='wrap story-page'>",
        f"<a class='story-back' href='{issue_url}#story-{position}'><span aria-hidden='true'>←</span> {esc(week_title(issue))}</a>",
        f"<article class='item'><h1>{esc(title)}</h1><div class='meta'>{_story_meta(it)}</div>"
        f"<p class='story-lead'>{esc(summary)}</p>"
        f"<a class='story-source' href='{esc(url)}'>{esc(_('Διαβάστε το στο {}').format(host)) if host else _('Διαβάστε την πηγή')} <span aria-hidden='true'>↗</span></a>"
        f"{original_html}<p class='story-note'>{_('Ο τίτλος και η περίληψη γράφτηκαν με τεχνητή νοημοσύνη.')} <a href='{PREFIX}/about.html'>{_('Πώς λειτουργεί')}</a></p></article>",
        (f"<section class='story-more'><h2>{_('Διαβάστε ακόμα')}</h2><ul>{related}</ul></section>" if related else ""),
        f"<a class='story-all' href='{issue_url}'>{_('Όλο το τεύχος, {} θέματα').format(len(issue.get('items', [])))}</a>",
        "</div></main>", _footer(), "</body></html>",
    ])


def _lastmod(iso):
    """YYYY-MM-DD from an ISO date/datetime — the sitemap lastmod field."""
    if not iso:
        return ""
    s = str(iso)
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).strftime("%Y-%m-%d")
    except Exception:
        return ""


def render_sitemap(issues, dailies, english_issues=()):
    """Google sitemap over every public HTML page (home, archive, daily index,
    issue pages, daily pages) with lastmod from the underlying data."""
    home_mod = _lastmod(dailies[0].get("day")) if dailies else _lastmod((issues[-1].get("modified_at") or issues[-1].get("published_at")) if issues else None)
    urls = [("/", home_mod, "daily", "1.0"), ("/about.html", "", "monthly", "0.3")]
    if issues:
        urls.append(("/archive.html", _lastmod(issues[-1].get("modified_at") or issues[-1].get("published_at")), "weekly", "0.7"))
    if dailies:
        urls.append(("/daily.html", _lastmod(dailies[0].get("day")), "daily", "0.8"))
    for issue in issues:
        urls.append((f"/issues/{issue['week']}.html", _lastmod(issue.get("modified_at") or issue.get("published_at")), "weekly", "0.6"))
        for it in issue.get("items", []):
            if story_path(it) and story_indexed(it):
                urls.append((story_path(it), _lastmod(issue.get("published_at")), "yearly", "0.5"))
    for d in dailies:
        urls.append((f"/daily/{d['day']}.html", _lastmod(d.get("day")), "daily", "0.6"))
    if english_issues:
        urls += [("/en/", _lastmod(english_issues[-1].get("published_at")), "weekly", "0.8"),
                 ("/en/archive.html", _lastmod(english_issues[-1].get("published_at")), "weekly", "0.5"),
                 ("/en/about.html", "", "monthly", "0.3")]
        for issue in english_issues:
            urls.append((f"/en/issues/{issue['week']}.html", _lastmod(issue.get("published_at")), "weekly", "0.6"))
            urls += [("/en" + story_path(it), _lastmod(issue.get("published_at")), "yearly", "0.5")
                     for it in issue["items"] if story_path(it) and story_indexed(it)]
    rows = []
    for path, mod, freq, prio in urls:
        rows.append(
            "<url>"
            f"<loc>{BASE}{path}</loc>"
            + (f"<lastmod>{mod}</lastmod>" if mod else "")
            + f"<changefreq>{freq}</changefreq>"
            f"<priority>{prio}</priority>"
            "</url>"
        )
    return (
        "<?xml version='1.0' encoding='UTF-8'?>\n"
        "<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>\n"
        + "\n".join(rows) + "\n</urlset>\n"
    )


def render_robots():
    return (
        "User-agent: *\n"
        "Allow: /\n"
        "\n"
        f"Sitemap: {BASE}/sitemap.xml\n"
    )


def _rfc822_tag(tag, iso):
    """An RSS date element, or nothing: a bad date is omitted, never replaced by today."""
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return ""
    d = d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
    return f"<{tag}>{d.strftime('%a, %d %b %Y %H:%M:%S +0000')}</{tag}>"


def render_rss(latest):
    items_xml = ""
    for it in latest.get("items", []):
        guid = it.get("url") or it.get("id")
        title = it.get("greek_title") or it.get("title") or ""
        items_xml += (
            "<item>"
            f"<title>{esc(title)}</title>"
            f"<link>{esc(it.get('url', ''))}</link>"
            f"<guid>{esc(guid)}</guid>"
            f"{_rfc822_tag('pubDate', it.get('published_at'))}"
            f"<description>{esc(it.get('greek_summary') or '')}</description>"
            "</item>"
        )
    base = config.get_env("SITE_BASE_URL", "https://ai.generalsvc.com").rstrip("/")
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<rss version='2.0'><channel>"
        "<title>Argus</title>"
        f"<link>{base}{PREFIX}/</link>"
        f"<description>{_('Εβδομαδιαία νέα τεχνητής νοημοσύνης στα ελληνικά')}</description>"
        f"{_rfc822_tag('lastBuildDate', latest.get('published_at'))}"
        f"{items_xml}</channel></rss>"
    )


def render_rss_daily(daily):
    items_xml = ""
    for it in daily.get("items", []):
        guid = it.get("url") or it.get("id")
        title = it.get("greek_title") or it.get("title") or ""
        items_xml += (
            "<item>"
            f"<title>{esc(title)}</title>"
            f"<link>{esc(it.get('url', ''))}</link>"
            f"<guid>{esc(guid)}</guid>"
            f"{_rfc822_tag('pubDate', it.get('published_at'))}"
            f"<description>{esc(it.get('greek_summary') or '')}</description>"
            "</item>"
        )
    base = config.get_env("SITE_BASE_URL", "https://ai.generalsvc.com").rstrip("/")
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<rss version='2.0'><channel>"
        "<title>Argus — Καθημερινά</title>"
        f"<link>{base}/daily.html</link>"
        "<description>Ημερήσια νέα τεχνητής νοημοσύνης στα ελληνικά</description>"
        f"{_rfc822_tag('lastBuildDate', daily.get('published_at'))}"
        f"{items_xml}</channel></rss>"
    )


def render_jsonfeed(latest):
    base = config.get_env("SITE_BASE_URL", "https://ai.generalsvc.com").rstrip("/")
    items = []
    for it in latest.get("items", []):
        entry = {
            "id": it.get("id") or it.get("url"),
            "url": it.get("url"),
            "title": it.get("greek_title") or it.get("title"),
            "summary": it.get("greek_summary"),
            "tags": it.get("topics", []),
        }
        if _rfc822_tag("d", it.get("published_at")):
            entry["date_published"] = it["published_at"]
        items.append(entry)
    return json.dumps({
        "version": "https://jsonfeed.org/version/1.1",
        "title": "Argus",
        "home_page_url": f"{base}{PREFIX}/",
        "feed_url": f"{base}{PREFIX}/feed.json",
        "description": _("Εβδομαδιαία νέα τεχνητής νοημοσύνης στα ελληνικά"),
        "items": items,
    }, ensure_ascii=False, indent=2)



def render_about():
    title = _("Πώς λειτουργεί το Argus")
    return (_head(title, _("Πηγές, σύνοψη με τεχνητή νοημοσύνη και διαφάνεια στο Argus."), "/about.html") + _nav(has_dailies=False, path="/about.html")
        + f"<main id='content' tabindex='-1'><div class='wrap about-copy'><h1>{title}</h1>"
        + (english.ABOUT if PREFIX else "<p>Το Argus συγκεντρώνει ειδήσεις για την τεχνητή νοημοσύνη και τις παρουσιάζει στα ελληνικά. Κάθε θέμα παραπέμπει στην αρχική πηγή του.</p>"
        + "<h2>Συνόψεις με AI</h2><p>Οι ελληνικοί τίτλοι, οι συνόψεις και το σημείωμα της έκδοσης παράγονται με τεχνητή νοημοσύνη. Μπορεί να περιέχουν λάθη ή να παραλείπουν σημαντικό πλαίσιο. Για λεπτομέρειες και επαλήθευση, διαβάστε την αρχική πηγή.</p>"
        + "<h2>Ημερομηνίες και πηγές</h2><p>Η ημερομηνία κάθε θέματος αφορά την αρχική δημοσίευση. Το τεύχος δηλώνει την περίοδο που καλύπτει. Οι παλαιότερες εκδόσεις διατηρούνται στο αρχείο.</p>"
        + "<h2>Επιλέξτε πώς θα διαβάσετε</h2><p>Αναζητήστε λέξεις ή φιλτράρετε θέματα μέσα στο τεύχος. Χωρίς JavaScript, όλα τα θέματα παραμένουν αναγνώσιμα. Μπορείτε επίσης να ακολουθήσετε το <a href='/feed.xml'>RSS</a>.</p>"
        + "<a href='/archive.html'>Περιηγηθείτε στο αρχείο →</a>") + "</div></main>" + _footer() + "</body></html>")

def write_edition(issues, dailies, root):
    """The pages and feeds of one language."""
    latest = issues[-1] if issues else None
    for folder in ("issues", "stories"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text(render_index(dailies, latest, len(issues)), encoding="utf-8")
    (root / "archive.html").write_text(render_archive(issues, dailies), encoding="utf-8")
    (root / "about.html").write_text(render_about(), encoding="utf-8")
    if latest:
        (root / "feed.xml").write_text(render_rss(latest), encoding="utf-8")
        (root / "feed.json").write_text(render_jsonfeed(latest), encoding="utf-8")
    for i, issue in enumerate(issues, 1):
        (root / "issues" / f"{issue['week']}.html").write_text(render_issue_html(issue, i, has_dailies=bool(dailies)), encoding="utf-8")
        for position, it in enumerate(issue.get("items", []), 1):
            if story_path(it):
                (root / story_path(it).lstrip("/")).write_text(render_story(it, position, issue, issues), encoding="utf-8")


def main():
    issues, dailies = [], []

    if ISSUES.is_dir():
        for p in sorted(ISSUES.glob("*.json")):
            try:
                issues.append(load_edition(p))
            except Exception as exc:
                print(f"[render] skip {p.name}: {exc}", file=sys.stderr)
    if DAILY.is_dir():
        for p in sorted(DAILY.glob("*.json")):
            try:
                dailies.append(load_edition(p))
            except Exception as exc:
                print(f"[render] skip {p.name}: {exc}", file=sys.stderr)

    if not issues and not dailies:
        sys.exit("[render] nothing to render (no weekly issues, no daily briefs)")

    issues.sort(key=lambda i: i.get("number", 0))
    dailies.sort(key=lambda d: d.get("day", ""), reverse=True)  # newest first
    english_issues = [edition for edition in map(english_issue, issues) if edition]
    BILINGUAL.clear()
    if english_issues:
        BILINGUAL.update({"/", "/archive.html", "/about.html"})
        for issue in english_issues:
            BILINGUAL.add(f"/issues/{issue['week']}.html")
            BILINGUAL.update(filter(None, map(story_path, issue["items"])))

    SITE.mkdir(parents=True, exist_ok=True)
    for asset in (
        "apple-touch-icon.png", "argus-mark.svg", "favicon-16.png",
        "favicon-32.png", "favicon-48.png", "favicon.ico", "og-argus.png", "og-argus-en.png",
    ):
        shutil.copyfile(_REPO / "assets" / asset, SITE / asset)
    shutil.copyfile(_REPO / "assets" / "foundation.css", SITE / "foundation.css")
    # Google Search Console ownership proof — must stay at the site root forever
    # ("To stay verified, don't remove the file"). Re-copied on every render so
    # a rebuild can never drop the verification.
    shutil.copyfile(_REPO / "assets" / "google406e91747628b83d.html", SITE / "google406e91747628b83d.html")
    shutil.copytree(_REPO / "assets" / "fonts", SITE / "fonts", dirs_exist_ok=True)
    write_edition(issues, dailies, SITE)
    if english_issues:
        use_english(True)
        try:
            write_edition(english_issues, [], SITE / "en")
        finally:
            use_english(False)
    if dailies:
        (SITE / "daily.html").write_text(render_daily_index(dailies), encoding="utf-8")
        (SITE / "feed-daily.xml").write_text(render_rss_daily(dailies[0]), encoding="utf-8")
    (SITE / "style.css").write_text(STYLE, encoding="utf-8")
    shutil.copyfile(_REPO / "assets" / "reader.js", SITE / "reader.js")
    for asset in PULL_REFRESH_ASSETS:
        shutil.copyfile(_REPO / "assets" / asset, SITE / asset)

    # Google: sitemap + robots (crawlers find them at /sitemap.xml + /robots.txt)
    # and a friendly 404 (nginx serves it on missing pages with a real 404 code).
    (SITE / "sitemap.xml").write_text(render_sitemap(issues, dailies, english_issues), encoding="utf-8")
    (SITE / "robots.txt").write_text(render_robots(), encoding="utf-8")
    _404 = _REPO / "assets" / "404.html"
    if _404.is_file():
        shutil.copyfile(_404, SITE / "404.html")

    # Daily per-day pages under site/daily/
    if dailies:
        (SITE / "daily").mkdir(parents=True, exist_ok=True)
        for daily in dailies:
            (SITE / "daily" / f"{daily['day']}.html").write_text(render_daily_page(daily), encoding="utf-8")

    print(
        f"[render] wrote {len(issues)} weekly issue(s), {len(english_issues)} of them in English + {len(dailies)} daily brief(s) + index/archive/feeds -> {SITE}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
