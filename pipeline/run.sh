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

RUNLOG="$REPO/pipeline/run.log"
[ -f "$RUNLOG" ] && [ "$(stat -c%s "$RUNLOG" 2>/dev/null || echo 0)" -gt 1000000 ] && : > "$RUNLOG"
log() { echo "[run] $(date -u +%FT%TZ) $*" | tee -a "$RUNLOG"; }

# lr_write key value [key value ...] -> pipeline/last-run.json (manual-run status)
lr_write() {
  python3 - "$REPO/pipeline/last-run.json" "$@" <<'PY'
import json, sys
p = sys.argv[1]
d = {}
try:
    d = json.load(open(p))
except Exception:
    pass
args = sys.argv[2:]
for i in range(0, len(args) - 1, 2):
    d[args[i]] = args[i + 1]
json.dump(d, open(p, 'w'), ensure_ascii=False, indent=2)
PY
}

# --- resource guard: never start a weekly run if RAM is already tight -----
AVAIL_MB=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
if [ -n "$AVAIL_MB" ] && [ "$AVAIL_MB" -lt 1200 ]; then
  log "abort: only ${AVAIL_MB}MB available (<1200MB)"; notify "Aποτυχία: λίγη RAM (${AVAIL_MB}MB)."; exit 1
fi

if [ "${1:-}" = "--week" ] && [ -n "${2:-}" ]; then
  WEEK="$2"
else
  WEEK=$(cd pipeline && python3 -c "from collect import current_week; print(current_week())")
fi
log "week=$WEEK start"
lr_write started "$(date -u +%FT%TZ)" week "$WEEK" result running || true

trap 'log "FAILED at stage: $stage"; lr_write result failed stage "$stage" finished "$(date -u +%FT%TZ)" || true; notify "Απέτυχε στο ${stage:-?}."' ERR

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
def clip(s, n):
    s = (s or '').strip()
    if len(s) <= n:
        return s
    cut = s[:n]
    i = cut.rfind(' ')
    return (cut[:i] if i > 0 else cut) + '\u2026'
txt = clip(d.get('editorial', '') or '', 3000)
for it in d.get('items', [])[:12]:
    src = it.get('source') or ''
    url = it.get('url') or ''
    txt += '\n- [%s] %s: %s\n   URL: %s' % (src, it.get('greek_title') or it.get('title') or '', clip(it.get('greek_summary') or '', 300), url)
print(clip(txt, 3000))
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

# Git mutations and Harness sync are opt-in; skip takes precedence.
if [ "${ARGUS_ENABLE_GIT_SYNC:-0}" = "1" ] && [ "${ARGUS_SKIP_GIT_SYNC:-0}" != "1" ]; then
  # archive: commit data/ to the local history (best-effort)
  { git -c safe.directory=$REPO add data/
    git -c safe.directory=$REPO commit -q -m "weekly: $WEEK" || true; } 2>/dev/null || true
  # sync to the harness repo (the source of truth since the weelkly_ai_news repo
  # was deleted by Alex on 2026-09-04): mirror data/ + pipeline/ into
  # projects/argus/ and push. Best-effort, never fails the run.
  HARNESS=/home/deploy/apps/agent_harness_product_driven
  if [ -d "$HARNESS/.git" ]; then
    cp -a "$REPO/data/." "$HARNESS/projects/argus/data/" 2>/dev/null || true
    cp -a "$REPO/pipeline/." "$HARNESS/projects/argus/pipeline/" 2>/dev/null || true
    chown -R deploy:deploy "$HARNESS/projects/argus" 2>/dev/null || true
    runuser -u deploy -- git -C "$HARNESS" add projects/argus >/dev/null 2>&1 || true
    runuser -u deploy -- git -C "$HARNESS" -c user.name=greek-ai-news -c user.email=greek-ai-news@thepaire.org commit -q -m "argus: weekly $WEEK" >/dev/null 2>&1 || true
    runuser -u deploy -- git -C "$HARNESS" push origin main >/dev/null 2>&1 || true
    log "harness sync done"
  fi
else
  log "git sync skipped (set ARGUS_ENABLE_GIT_SYNC=1 to enable; ARGUS_SKIP_GIT_SYNC=1 overrides)"
fi

ISSUE_NUM=$(python3 -c "import json;print(json.load(open('data/issues/$WEEK.json'))['number'])" 2>/dev/null || echo "?")
log "done: issue #$ISSUE_NUM, $WEEK"
lr_write finished "$(date -u +%FT%TZ)" result ok issue "$ISSUE_NUM" || true
notify "Νέο τεύχος #$ISSUE_NUM ready στο https://ai.generalsvc.com/"

trap - ERR
exit 0
