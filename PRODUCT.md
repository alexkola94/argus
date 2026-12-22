# ARGUS — Product Context

## What it is
ARGUS is a Greek-language AI news digest with weekly and daily editions and a
static public site with RSS + JSON feeds. Collection, AI summarization/translation
and publication are separate pipeline stages. The weekly systemd timer is
deliberately disabled; runs are manual through North Star. Do not enable it,
invoke models or publish as part of visual refinement or source sync.

## Who it's for
Greek-speaking readers interested in AI who want a curated, readable weekly digest
in their own language — not raw English firehose, not English-only API docs.

## The job of the surface
A "Read" surface: the reader opens the site to understand what happened in AI this
week. The site must be immediately and comfortably readable (long-form Greek
summaries), scan-friendly (clear hierarchy, ruled story entries, sources/topics), and
quick to consume on desktop and mobile. First viewport should signal what the
issue is and invite reading.

## Brand identity
- Name: ARGUS (the all-seeing hundred-eyed watchman — the thing that watches/watchmen).
- Visual direction: a Greek-language newswire. Cool green-tinted paper, deep ink,
  one red signal mark, clear issue dates, a concise story index, and comfortable
  long-form reading. The daily and weekly editions share the same visual system.
- Selected logo: a nine-point watch grid with one red center signal, paired with
  an ink ARGUS wordmark and a red underline (option 3).
- Tonality: precise and readable, never a terminal simulation or a dashboard.
  The news and its sources stay more important than the frame around them.

## Constraints / facts
- Greek is the main edition: UTF-8 throughout, `lang="el"`. New issues can also have an English edition under `/en/`
  (owner, 2026-12-22); older issues stay Greek only.
- No external JS/CSS/font CDN deps; self-hosted fonts with Greek glyphs are allowed.
- Static site rendered from JSON by `pipeline/render.py`; served by nginx at
  https://ai.generalsvc.com/.
- Must respect `prefers-reduced-motion`.
- Content (titles, summaries, editorial) is LLM-generated Greek — do not invent
  facts, do not replace copy meaning.
- The process page discloses AI-generated summaries and links to original sources.
- Search/topic tools filter the current issue with count, empty state and reset;
  every story remains in static HTML without JavaScript.
- Issue headers state edition/date, source/story counts and estimated reading time.
- Escape description attributes; derive sitemap dates from valid publication data
  and omit unknown/invalid dates. Historical daily titles must not say “today.”
- Preserve canonical URLs, feeds, public archive, Google verification and content.
- Search Console access currently covers BrewRadar/Toolbout, not Argus. Grant its
  property before sitemap submission, URL inspection, indexing/CWV review and
  complete 28-day comparisons. No ranking or rich-result outcome is promised.
- The 2026-10-24 local candidate is not live-release proof. Canonical versioned
  source is harness `projects/argus`; `/home/deploy/apps/greek-ai-news` is a distinct
  runtime checkout. Compare current source/output and preserve runtime state
  before release. See repository `docs/product-refinement-2026-10-24.md`.

## What it is NOT
- Not a marketing landing page (Persuade).
- Not a dashboard/editor (Operate).
- Not a portfolio/showcase (Experience).
- Do not add accounts, tiers, pricing, CTAs, or conversion surfaces. The one
  exception is an honest house link to the owner's sibling site (Toolbout): the
  footer link, and one labelled text block at the end of an edition (home,
  daily, weekly). It says whose site it is and that it is in English. Never a
  card, button, banner, image, popup, sticky element or script, never inside
  the story list, and never urgency or claims the linked site does not make.
