# ARGUS — Product Context

## What it is
ARGUS is a weekly AI news engine that automatically collects AI news, summarizes
and translates it into Greek, and publishes a weekly issue as a static site with
RSS + JSON feeds. It runs itself via systemd (Sunday 06:00 Athens) and notifies
the owner on Discord.

## Who it's for
Greek-speaking readers interested in AI who want a curated, readable weekly digest
in their own language — not raw English firehose, not English-only API docs.

## The job of the surface
A "Read" surface: the reader opens the site to understand what happened in AI this
week. The site must be immediately and comfortably readable (long-form Greek
summaries), scan-friendly (clear hierarchy, per-item cards, sources/topics), and
quick to consume on desktop and mobile. First viewport should signal what the
issue is and invite reading.

## Brand identity
- Name: ARGUS (the all-seeing hundred-eyed watchman — the thing that watches/watchmen).
- Tonality: futuristic "terminal / intelligence" aesthetic, but READABLE, not gimmicky.
  Not a toy, not corporate. Precise, slightly cinematic, restrained.
- The sci-fi gear is the frame, not the content: the content (the AI news) is the
  product and must stay legible and credible.

## Constraints / facts
- Greek language, UTF-8 throughout, `lang="el"`.
- No external JS/CSS/font CDN deps (must stay dependency-free; system fonts only).
- Static site rendered from JSON by `pipeline/render.py`; served by nginx on the
  server IP (http://46.225.237.118), no domain/TLS yet.
- Must respect `prefers-reduced-motion`.
- Content (titles, summaries, editorial) is LLM-generated Greek — do not invent
  facts, do not replace copy meaning.

## What it is NOT
- Not a marketing landing page (Persuade). 
- Not a dashboard/editor (Operate).
- Not a portfolio/showcase (Experience).
- Do not add accounts, tiers, pricing, CTAs, or conversion surfaces.
