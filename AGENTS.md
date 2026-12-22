# Argus: instructions for coding agents

Argus (Greek AI News) is a Greek-language AI news digest: weekly and daily editions, a static public site at
`https://ai.generalsvc.com/`, and RSS and JSON feeds. This repository is its canonical source.

## Read first

- `docs/capsule.md`: where it runs and what is true live. Read it before any change.
- `PRODUCT.md` and `DESIGN.md`: who it is for, voice, and the visual system.
- `docs/patterns.md`: how to change the renderer, data and design.
- `invariants/INVARIANTS.md`: the locked business rules.

## Layout

| Path | Role |
|---|---|
| `pipeline/` | collect, summarize (reads the article page of thin stories, `article.py`; a second call checks each summary against its source), build_issue, render; `run.sh` (weekly) and `daily_run.sh` |
| `data/` | issue and item JSON; published content, never rewrite it |
| `assets/` | CSS, `reader.js`, self-hosted fonts, icons, 404 page |
| `systemd/` | server units (reference) |
| `invariants/` | I1 and I16 with their tests |

## Checks

```sh
python -m unittest discover -s pipeline -p "test_*.py"
python -m unittest discover -s invariants/tests -p "test_*.py"
npx github:alexkola94/agent-invariants#v1 check
```

Run all three before you finish a change, and report them by exit code.

## Rules

- Never call models, collectors, social posts or the publish scripts to test a change. The tests stub them.
- The story URL comes from the collector, never from a model (I16). Publishing happens only after `srv-opp-review`
  returns 0 (I1).
- Never change `invariants/` or `invariants.lock` to make a check pass. Fix the code or ask the owner.
- `site/`, `pipeline/run.log` and `pipeline/last-run.json` are generated or runtime state and stay out of git.
- No server write, deploy, timer change or restart without the owner's explicit yes. The live checkout on the
  VPS is `/home/deploy/apps/greek-ai-news` (no remote); a release is a reviewed copy into it, made from the
  operator repository `alexkola94/agentic_workspace`, which also owns Caddy, `srv-opp-review` and
  `srv-argus-status`.
- This repository is public. Never commit keys, `.env`/`config.env` files, logs or private notes.
