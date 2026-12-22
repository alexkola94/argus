# Argus: working patterns

Read when: editing the renderer, the newspaper design, feeds, sitemap or SEO.
These are guidance, not a fresh claim that the live site is healthy. Live facts: `docs/capsule.md`.

## Design

A Greek newswire: cool green paper, deep ink, red signal, condensed headings and comfortable Greek body text.
Stories and cited sources come before decoration. Full system: `DESIGN.md`.

The masthead names dates and edition, story and source counts, and reading time. Keep the ruled story and index
layout, the self-hosted Greek fonts and the same look for daily and weekly editions. Search and topic controls
filter only the current issue, show counts and an explicit empty result, and reset together. Every story stays in
static HTML without JavaScript; `reader.js` only adds the tools.

## Logic and data

The Python renderer turns issue JSON into static home, archive, issue and feed pages. Collect, summarize and
publish are separate stages with external effects.

- Keep Greek text, issue dates and source links exactly. Description attributes stay escaped.
- Sitemap and feed dates come from real publication data; invalid or missing dates are left out (I16), never
  replaced with a made-up fallback. Old daily titles never say "today".
- A story's page address is its `id`, so it survives a title change. Never reuse or rewrite an `id`.
- English lives under `/en/`. An issue has an English edition when its JSON has `editorial_en` and its stories have
  `en_title` and `en_summary`; `english_edition.py` adds them after the Greek issue is out and only after
  `srv-opp-review` returned 0 for the English text. A failure there never touches the Greek issue. Page words are in `pipeline/english.py`; a Greek string without an English one stops
  the render. Greek addresses never change.
- Keep canonical URLs, feeds, the public archive and the Google verification file.

## Read first in source

`PRODUCT.md`, `DESIGN.md`, `assets/newswire.css`, `assets/reader.js`, `pipeline/render.py`,
`pipeline/test_render.py`. The generated `site/` is output, never the source of truth.

## Verify

`python -m unittest discover -s pipeline -p "test_*.py"`, the invariants tests and focused syntax checks. For UI
work, look at home, archive, issue and process pages on desktop and mobile, focus and anchors,
search/topics/reset/empty state, and stories with JavaScript off. Never run collection, models, social posts or the
publish scripts for visual QA.

## Release boundary

Source and the runtime checkout are different trees. A release is a reviewed copy into
`/home/deploy/apps/greek-ai-news`, made with the owner's yes, that keeps runtime logs, state and issue content.
