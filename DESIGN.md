---
name: ARGUS
description: A Greek-language AI newswire — cool green-tinted paper, deep ink and one red signal mark, built for comfortable long-form reading.
colors:
  bg: "oklch(0.955 0.008 159)"
  bg-sunken: "oklch(0.91 0.015 159)"
  surface: "oklch(0.987 0.004 159)"
  line: "oklch(0.82 0.018 159)"
  line-strong: "oklch(0.66 0.03 159)"
  text: "oklch(0.22 0.025 159)"
  text-muted: "oklch(0.42 0.027 159)"
  text-faint: "oklch(0.51 0.025 159)"
  primary: "oklch(0.51 0.155 29)"
  primary-hover: "oklch(0.42 0.132 29)"
  focus: "oklch(0.48 0.13 29)"
typography:
  masthead:
    fontFamily: "Fira Sans Condensed, Segoe UI, sans-serif"
    fontSize: "5rem"
    fontWeight: 600
    lineHeight: 1
    letterSpacing: "-.035em"
  display-hero:
    fontFamily: "Fira Sans Condensed, Segoe UI, sans-serif"
    fontSize: "3.5rem"
    fontWeight: 600
    lineHeight: 1.03
  headline:
    fontFamily: "Fira Sans Condensed, Segoe UI, sans-serif"
    fontSize: "2rem"
    fontWeight: 600
    lineHeight: 1.12
  title:
    fontFamily: "Fira Sans Condensed, Segoe UI, sans-serif"
    fontSize: "1.406rem"
    fontWeight: 600
    lineHeight: 1.2
  body:
    fontFamily: "Source Sans 3, Segoe UI, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Source Sans 3, Segoe UI, sans-serif"
    fontSize: "0.9rem"
    fontWeight: 700
  small:
    fontFamily: "Source Sans 3, Segoe UI, sans-serif"
    fontSize: "0.9rem"
    fontWeight: 400
    lineHeight: 1.35
rounded:
  sm: "2px"
spacing:
  3xs: "4px"
  2xs: "8px"
  xs: "12px"
  sm: "16px"
  md: "24px"
  lg: "32px"
  xl: "48px"
  2xl: "64px"
  3xl: "96px"
components:
  masthead:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
  nav-link:
    textColor: "{colors.text-muted}"
  source-label:
    textColor: "{colors.primary}"
    typography: "{typography.label}"
  story-headline:
    textColor: "{colors.text}"
    typography: "{typography.headline}"
  story-summary:
    textColor: "{colors.text}"
    typography: "{typography.body}"
  footer:
    backgroundColor: "{colors.bg-sunken}"
    textColor: "{colors.text-muted}"
---

# Design System: ARGUS

## Overview

**Creative North Star: "The Greek Newswire" («Πρακτορείο ειδήσεων»)**

ARGUS reads like a well-set wire service printed on cool, green-tinted paper:
deep ink, hairline rules, a condensed headline face and one red signal mark
that points at sources, numbers and the way into the stories. It is a reading
surface first — long Greek summaries at a comfortable measure — and the frame
never competes with the news it carries. The weekly and daily editions share
the same system. This records the 2026-10-24 local candidate, not live-release
or live-search-performance proof. The final source is `assets/newswire.css`,
`assets/reader.js` and `pipeline/render.py`.

There is almost no motion: story-headline links fade their color over 150ms
and in-page jumps scroll smoothly, and both collapse under
`prefers-reduced-motion`. No animation runs on its own.

One gesture answers the reader's hand (owner request, 2026-12-21): pulling down
at the top of a page, by touch or by wheel, slides the stories down while the
masthead identity (mark and wordmark together) grows a little and dims from the
top; a full pull reloads the page. The identity stays inside the sticky
masthead. Under `prefers-reduced-motion` nothing moves and only the
dimming remains. The module is vendored unchanged as
`assets/pull-logo-refresh.css` and `assets/pull-logo-refresh.global.js`;
`assets/reader.js` starts it.

**Key Characteristics:**
- Cool paper, deep ink, one red signal; no dashboard or terminal styling.
- Condensed display headlines over a relaxed, 18px body.
- Stories are ruled entries in one column, not cards.
- A numbered story index beside the column on desktop, a folded list on mobile.
- Greek throughout, with self-hosted Greek font subsets.
- Larger newspaper masthead, clear issue facts and progressively enhanced issue filters.

## Colors

One neutral green-gray ramp (hue 159) and one red signal (hue 29), all defined
in OKLCH in `assets/newswire.css`.

### Primary
- **Signal Red** (`oklch(0.51 0.155 29)`): the center of the watch-grid mark and wordmark underline, story source
  labels, story-index numbers, section labels, the "to the stories" jump link,
  the mobile index toggle, and link hover. **Signal Red Deep**
  (`oklch(0.42 0.132 29)`) is plain-link hover; **Focus Red**
  (`oklch(0.48 0.13 29)`) is the keyboard focus ring.

### Neutral
- **Paper** (`oklch(0.955 0.008 159)`): the page.
- **Paper Sunken** (`oklch(0.91 0.015 159)`): the footer band.
- **Sheet** (`oklch(0.987 0.004 159)`): the masthead and reader controls.
- **Hairline** (`oklch(0.82 0.018 159)`) and **Rule** (`oklch(0.66 0.03 159)`):
  story separators, and the stronger rules that open a section.
- **Ink** (`oklch(0.22 0.025 159)`), **Muted Ink** (`oklch(0.42 0.027 159)`),
  **Faint Ink** (`oklch(0.51 0.025 159)`): headlines, summaries, and meta.
- Text selection inverts to Ink on Sheet.

The shared contract also defines ok / warn / error roles; the reading surface
shows no status UI, so they are not used.

### Named Rules
**The One Signal Rule.** Red marks where to look or go — source, number,
label, jump — and nothing else. It is never a background fill, never body text.

## Typography

**Display Font:** Fira Sans Condensed 600 (Greek and Latin subsets, self-hosted)
for the wordmark, issue headline, story headlines and index title.
**Body Font:** Source Sans 3 400–700 for everything else. No webfont CDN.

**Character:** a newswire rhythm — tight, condensed headlines against a
generous, even reading texture.

### Hierarchy
- **Display Hero** (600, 3.5rem, line-height 1.03, balanced): the issue
  headline; 2.5rem at ≤640px.
- **Masthead** (600, 5rem, line-height 1, tracking -.035em): wordmark;
  3.5rem at ≤800px.
- **Headline** (600, 2rem, 1.12): each story, 1.7rem at ≤640px; the
  refined story headline measure is 31ch.
- **Title** (600, 1.406rem, 1.2): the story-index heading and footer brand.
- **Body** (400, 1.125rem, 1.55; summaries and editorial at 1.62): reading text,
  max 72ch.
- **Label** (700, 0.9rem): sources, section labels, the jump link; nav links use
  the same size at 600.
- **Small** (400, 0.9rem, 1.35): dates, meta, index entries; index numbers are
  tabular.

### Named Rules
**The Measure Rule.** Body copy never runs wider than 72ch; the refined issue
headline uses 19ch (22ch on smaller screens), and story headlines 31ch.
Comfort beats filling the screen.

## Layout

Since 2026-11-10 the site follows the shared calm linear language
(`projects/design-foundation/calm-linear.md`) on its own tokens.

A centered column up to 1184px with 32px side padding (16px at ≤640px). The
masthead is a slim sticky bar (64px, 56px at ≤640px): page colour at 80% over a
16px blur with a hairline below, the watch-grid mark at 32px and the ARGUS
wordmark at 1.75rem with its red underline. The mark hides at ≤480px so the
three nav links stay on one row.

The issue opens centred in one column: date range, a large headline (fluid
2.6–4.75rem), edition, source/story counts with reading time, and an Ink pill
that jumps to the stories. The editor's note follows as the page's one raised
sheet (760px, 32px radius, lift shadow) with its red label above the text.

The reading layout pairs a 232px sticky story index with a 760px story column
(gap scales from 40px to 88px), centred. At ≤800px the index folds into a
rounded `<details>` panel above the stories. Archive, daily and issue lists use
the same centred 900px column with plain section headings.

## Elevation & Depth

Soft and sparing. Two Ink-tinted shadows exist: **lift** under the editor's
note and **rest** under the weekly-tease sheet. The masthead is a translucent
layer over the page. Stories stay flat, separated by hairlines and space.

### Named Rules
**The One Sheet Rule.** Only the editor's note is raised. Stories are never
cards; if they need separating, use a hairline or space.

## Shapes

Rounded and consistent: **pill** (999px) for the jump action, the search field,
topic select and reset button; **24px** for the reader-tools bar, the folded
index and the empty state (32px on the editor's note); **8px** for the
watch-grid mark and index rows.

## Components

### Navigation
- **Masthead:** watch-grid mark + Ink wordmark with a Signal Red underline on the left,
  nav links on the right; links are Muted Ink Label type and turn red on hover
  and focus.
- **Jump link:** "Στα N θέματα ↓" under the issue headline, Signal Red, bold;
  underlines on hover.

### Story Index
- **Desktop:** sticky list beside the stories; each entry is a tabular red
  number plus a Muted Ink title, separated by hairlines; hover turns red.
- **Mobile (≤800px):** the same list inside a `<details>` whose summary is a red
  bold label, capped at 320px with its own scroll.

### Story Item (signature)
- A ruled entry: a meta line (source in bold red, topic in Muted Ink, dates in
  Faint Ink, dot separators in Rule color), the headline as a link with a 1px
  underline in Rule color — on hover the text and underline turn Signal Red
  Deep — then the summary in Ink.
- The first story opens with a Rule line; the rest are separated by hairlines.

### Story Page
- One weekly story at `/stories/<id>.html`: a link back to its issue, the headline
  as h1, the meta line, the summary at 1.25rem, one Ink pill to the original source,
  the original title, the AI note, then up to four related stories as a ruled list.
- Flat: no sheet, no card, no motion. The headline in an issue opens this page; the
  source link under each story still goes to the original.
- Summaries under 60 words get `noindex` and stay out of the sitemap.
- A story without source text (Hacker News) shows no summary and has no page: its
  headline goes to the original.

### Language Link
- The last masthead link, `EN` or `ΕΛ`, opens the same page in the other language, or that
  language's front page. It shows only once an English issue exists. On phones it takes the
  place of RSS, which stays in the footer.

### Reader Tools
- Search and topic selection filter only the current issue; indexes follow the
  filtered stories. Controls are 44px minimum height, with visible focus.
- Count, explicit empty result and reset expose the actual filter state. Search
  spans a full row on phones. Tools remain hidden until JavaScript initializes;
  all stories remain readable in static HTML without it.
- Original-source links are 44px targets. The process page explains AI-generated
  summaries. Preserve article copy, source URLs and publication dates.

### Editorial Note
- A red Label heading in the left column and a 1.62 line-height paragraph
  beside it; the weekly teaser adds a Rule line above.

### House Link
- Closes an edition (home, daily, weekly), after the last story and the weekly
  teaser and outside the story list: a hairline, a red Label naming the owner's
  sibling site as such, one Body sentence in Muted Ink and one red underlined
  link that states the language. Flat: no sheet, fill, shadow, pill or motion.

### Footer
- A Paper Sunken band with the brand in the display face and muted links.

## Do's and Don'ts

### Do:
- **Do** keep the news loudest: condensed headlines, summaries at 72ch.
- **Do** spend red only on sources, index numbers, labels, the jump link and hover.
- **Do** separate stories with hairlines and whitespace.
- **Do** keep daily and weekly editions on the same system.
- **Do** self-host every font with its Greek subset and set `lang="el"`.

### Don't:
- **Don't** turn stories into cards, or add gradients, terminal or dashboard styling,
  or shadows beyond the two named ones.
- **Don't** use red as a fill or for body text.
- **Don't** load fonts or scripts from a CDN.
- **Don't** add motion beyond the one opening sequence, control feedback and smooth
  jumps; all of it stops under `prefers-reduced-motion`.
