#!/usr/bin/env bash
# greek-ai-news weekly runner. Invoked by systemd (root): reads the root-only LLM
# key from /etc/openclaw-agent.env via config.py, runs collect -> video ->
# summarize -> build_issue -> render, commits data/, and notifies Alex on Discord.
set -euo pipefail

REPO=/home/deploy/apps/greek-ai-news
cd "$REPO"
export PATH=/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin

LOCK=/tmp/greek-ai-news.lock
exec 9>"$LOCK"
if ! flock -n 9; then echo "[run] already running, abort"; exit 1; fi

notify() { srv-discord "Greek AI News: $1" 2>/dev/null || true; }

log() { echo "[run] $(date -u +%FT%TZ) $*"; }

# --- resource guard: never start a weekly run if RAM is already tight -----
AVAIL_MB=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
if [ -n "$AVAIL_MB" ] && [ "$AVAIL_MB" -lt 1200 ]; then
  log "abort: only ${AVAIL_MB}MB available (<1200MB)"; notify "Aποτυχία: λίγη RAM (${AVAIL_MB}MB)."; exit 1
fi

WEEK=$(cd pipeline && python3 -c "from collect import current_week; print(current_week())")
log "week=$WEEK start"

trap 'log "FAILED at stage: $stage"; notify "Απέτυχε στο ${stage:-?}."' ERR

stage=collect
python3 pipeline/collect.py --week "$WEEK" --limit 20
stage=video
python3 pipeline/video.py --week "$WEEK" --limit 3
stage=transcribe
python3 pipeline/transcribe.py --week "$WEEK" --limit 2 || true   # best-effort
stage=summarize
python3 pipeline/summarize.py --week "$WEEK" --limit 20
stage=build_issue
python3 pipeline/build_issue.py --week "$WEEK" --limit 15

# --- PM review gate (2026-09-04): one critic, argus lens. Blocks only on KILL. ---
stage=review
python3 - "$WEEK" <<'PY' > /tmp/argus-review.txt
import json, sys
w = sys.argv[1]
d = json.load(open('data/issues/%s.json' % w))
txt = d.get('editorial', '') or ''
for it in d.get('items', [])[:12]:
    txt += '\n- %s: %s' % (it.get('greek_title') or it.get('title') or '', (it.get('greek_summary') or '')[:300])
print(txt[:3000])
PY
srv-opp-review /tmp/argus-review.txt --kind article --site argus > /tmp/argus-review.out 2>&1 && rc=0 || rc=$?
if [ "$rc" = "3" ]; then
  trap - ERR
  log "review: KILL — abort publish"
  notify "Review gate KILL το τεύχος $WEEK — δεν δημοσιεύτηκε. Δες /tmp/argus-review.out"
  exit 1
elif [ "$rc" != "0" ]; then
  log "review: rc=$rc (publishing anyway)"
else
  log "review: ship"
fi
stage=render
python3 pipeline/render.py

# archive: commit data/ so there's history (site/ is gitignored, regenerated).
{ git -c safe.directory=$REPO add data/
  git -c safe.directory=$REPO commit -q -m "weekly: $WEEK" || true; } 2>/dev/null || true
# back up history to GitHub (best-effort; never fail the run if offline)
git push origin master 2>/dev/null || true

ISSUE_NUM=$(python3 -c "import json;print(json.load(open('data/issues/$WEEK.json'))['number'])" 2>/dev/null || echo "?")
log "done: issue #$ISSUE_NUM, $WEEK"
notify "Νέο τεύχος #$ISSUE_NUM ready στο https://ai.generalsvc.com/"

trap - ERR
