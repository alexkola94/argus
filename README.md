# Argus (Greek AI News)

Greek-language AI news digest with weekly and daily editions, published as a static site at [`https://ai.generalsvc.com/`](https://ai.generalsvc.com/) alongside RSS and JSON feeds.

## Pipeline stages

1. **Collect** (`pipeline/collect.py`, `pipeline/video.py`, `pipeline/transcribe.py`) — gathers AI news items and video transcripts.
2. **Summarize** (`pipeline/summarize.py`, `pipeline/article.py`, `pipeline/llm.py`, `pipeline/prompts.py`) — reads the article page when a feed gives under 300 characters and the publisher allows it, then produces Greek titles and summaries. A second model call checks each one against its source and corrects it, or the story is dropped.
3. **Build** (`pipeline/build_issue.py`, `pipeline/build_daily.py`) — assembles issue and daily JSON payloads under `data/`.
4. **Review & repair** (`pipeline/review_text.py`, `pipeline/repair_issue.py`) — validates output and enforces the publish gate (`I1`).
5. **English edition** (`pipeline/english_edition.py`) — off unless `ARGUS_ENGLISH` is set. After the Greek issue is out, writes its stories in English from the source text, checks and reviews them, and adds them under `/en/`.
6. **Render** (`pipeline/render.py`) — generates static HTML pages, archive, sitemap, RSS feeds, and JSON feed into `site/` (git-ignored).

## Repository layout

| Path | Role |
|---|---|
| `pipeline/` | Collectors, summarizers, issue builders, renderer (`render.py`), runner scripts (`run.sh`, `daily_run.sh`), and unit tests |
| `data/` | Published weekly issue and daily item JSON records |
| `assets/` | Stylesheets (`newswire.css`), client filter script (`reader.js`), self-hosted Greek fonts, icons, and `404.html` |
| `systemd/` | Reference systemd service and timer units |
| `docs/` | Operational capsule (`docs/capsule.md`) and working patterns (`docs/patterns.md`) |
| `invariants/` | Locked business rules (`I1`, `I16`) and their verification tests |
| `PRODUCT.md`, `DESIGN.md`, `AGENTS.md` | Product scope, visual system, and coding-agent guidelines |

Runtime state (`site/`, `pipeline/run.log`, `pipeline/last-run.json`) and environment files (`config.env`, `.env`) are generated locally and excluded via `.gitignore`.

## Configuration

Copy `config.env.example` to `config.env` for local runs:

```ini
OPENAI_API_KEY=
MAX_ITEMS_PER_ISSUE=15
SITE_BASE_URL=https://ai.generalsvc.com
```

Never commit `config.env`, `.env`, keys, or runtime logs to this public repository.

## Checks and invariants

Tests stub external models, collectors, and publish gates — never invoke live model calls or publish scripts to verify a code change:

```sh
python3 -m unittest discover -s pipeline -p "test_*.py"
python3 -m unittest discover -s invariants/tests -p "test_*.py"
npx github:alexkola94/agent-invariants#v1 check
```

## Documentation

- [AGENTS.md](AGENTS.md) — instructions and rules for coding agents
- [PRODUCT.md](PRODUCT.md) — product purpose and editorial constraints
- [DESIGN.md](DESIGN.md) — Greek newswire visual system
- [docs/capsule.md](docs/capsule.md) — deployment and runtime notes
- [docs/patterns.md](docs/patterns.md) — renderer, feed, and UI guidelines
- [invariants/INVARIANTS.md](invariants/INVARIANTS.md) — locked rules (`I1`, `I16`)

## License

MIT — see [LICENSE](LICENSE).
