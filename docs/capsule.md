---
id: argus
type: project-capsule
project: argus
updated: 2026-12-11
verified_at: 2026-12-04
verify_command: sudo -n srv-argus-status
---

# Argus / Greek AI News: capsule

Purpose: a Greek-language AI news digest and public site, `https://ai.generalsvc.com/`.

- **Source:** this repository (`alexkola94/argus`) since 2026-12-11. History up to then came over from
  `projects/argus` in the operator repository `alexkola94/agentic_workspace` (formerly `agent_harness_product_driven`); it kept 29 commits.
- **Runtime:** `/home/deploy/apps/greek-ai-news` on the VPS, branch `codex/recovered-vps-20261030`, no remote.
  It is a separate checkout. On 2026-11-18 its tracked files matched this source except `assets/404.html` (source
  adds favicon links) and `.gitignore` (source also ignores run state). Compare the two before any release.
- **Serving:** Caddy serves `site/` itself since 2026-12-01 (`/srv/static/argus`, real 404 page); the old nginx
  container and its config were retired.
- **Schedule:** the weekly systemd timer is enabled and stays so (owner, 2026-12-05): Monday 06:00 Athens. Live
  `run.sh` skips git sync by default. Never change the timer as part of a source change.
- **Publish gate:** `srv-opp-review` (operator repository) must return 0 before `render.py` runs (I1).
- **English edition:** `ARGUS_ENGLISH` (environment or `/etc/srv-secrets/argus.env`) is `off` by default. `preview`
  writes and reviews the English text and keeps it in `.ready-en-<week>.json` for the owner; `publish` also puts it live.
  The first English issue needs the owner's yes (2026-12-22). To publish a waiting one:
  `python3 pipeline/english_edition.py publish --week <week> --candidate .ready-en-<week>.json`, then `render.py`.
- **Visits:** Μέτρον «Κίνηση» counts visits since 2026-11-18 (site id `argus`, cookieless beacon `/m.js` + `/_m`).
  The tag lives in `pipeline/render.py` and `assets/404.html`.
- **Backup:** the runtime checkout is in the encrypted Kopia source `/home/deploy/apps/greek-ai-news`.
- **State to keep:** generated issues and items in `data/`. New item files (they hold article text), logs and `last-run.json` stay out of git.

Verification: `sudo -n srv-argus-status` checks the latest pipeline result and the site.

- **Verified 2026-12-04:** timer active. The 2026-11-30 run (W48, issue 13) ended `blocked` at `review`; the latest
  issue was W47.
- **Seen 2026-12-11:** `greek-ai-news.service` has been in `failed` since 2026-12-07 04:09 UTC. Not investigated yet.
