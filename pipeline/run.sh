#!/usr/bin/env bash
# greek-ai-news weekly runner. Invoked by systemd (root): runs collect -> video ->
# summarize (AI via the shared meter) -> build_issue -> review -> render, commits
# data/, and notifies Alex on Discord.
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
# render.py publishes everything in data/, so the issue stays outside it until review returns 0.
CANDIDATE="$REPO/.candidate-$WEEK.json"
python3 pipeline/build_issue.py --week "$WEEK" --limit 15 --out "$CANDIDATE"

# --- PM review gate: one critic, argus lens. Only exit 0 may publish (owner rule). ---
stage=review
# A private folder per run: root must not write to a predictable /tmp name.
REVIEW_DIR=$(mktemp -d /tmp/argus-review.XXXXXX)
# review_all <round> [english]: every part is reviewed, so one repair pass sees every finding. rc is the worst verdict:
# 3 kill, 1 error, 2 fix, 0 ship. With no parts the glob stays literal, so the review fails and nothing publishes.
review_all() {
  local part code
  rc=0
  rm -f "$REVIEW_DIR"/part-*.txt
  last="$REVIEW_DIR/review-$1.out"
  local site=argus
  [ -z "${2:-}" ] || site=argus-en
  python3 pipeline/review_text.py ${2:+--english} "$CANDIDATE" "$REVIEW_DIR" || { rc=1; return 0; }
  for part in "$REVIEW_DIR"/part-*.txt; do
    code=0
    srv-opp-review "$part" --kind article --site "$site" >> "$last" 2>&1 || code=$?
    case "$code" in
      3) rc=3 ;;
      1) [ "$rc" = 3 ] || rc=1 ;;
      0) ;;
      *) [ "$rc" = 0 ] && rc=2 ;;
    esac
  done
  return 0   # a false test above must not become the status of the call (set -e)
}
review_all 1
# A "fix" verdict gets one repair pass (delete, attribute or soften what the findings name; no new facts), then the
# whole issue is reviewed again. Still "fix": one pass that only cuts the stories with a blocking finding (and their
# mention in the intro), then a final review. Cuts stay within 3 stories and 8 left (repair_issue.py).
# Kill and error never get a repair or a cut.
if [ "$rc" = "2" ]; then
  log "review: rc=2, one repair pass"
  if python3 pipeline/repair_issue.py "$CANDIDATE" "$last"; then
    review_all 2
  else
    log "review: the repair pass changed nothing"
  fi
  if [ "$rc" = "2" ]; then
    log "review: rc=2, one cut pass"
    if python3 pipeline/repair_issue.py --drop-only "$CANDIDATE" "$last"; then
      review_all 3
    else
      log "review: the cut pass cut nothing"
    fi
  fi
fi
if [ "$rc" != "0" ]; then
  trap - ERR
  rm -f "$CANDIDATE"
  log "review: rc=$rc, not published"
  lr_write result blocked stage review finished "$(date -u +%FT%TZ)" || true
  # The first blocking finding tells the owner why, in Μέτρον; the full notes stay in the review folder.
  why=$(grep -h -m1 '|blocking]' "$REVIEW_DIR"/review-*.out 2>/dev/null | tail -n1 | sed -E 's/^ *\[[0-9]\|blocking\] *//' | cut -c1-240)
  notify "⚠ Argus: ο έλεγχος σταμάτησε το τεύχος $WEEK (κωδικός $rc), δεν δημοσιεύτηκε. ${why:+Αιτία: $why} (σημειώσεις: $REVIEW_DIR)"
  exit 1
fi
rm -rf "$REVIEW_DIR"
# The cut titles ride in the candidate for this line only; the published issue never carries them.
cut=$(python3 - "$CANDIDATE" <<'PY'
import json, sys
p = sys.argv[1]
d = json.load(open(p, encoding='utf-8'))
if 'dropped' in d:
    cut = d.pop('dropped')
    with open(p, 'w', encoding='utf-8') as f:
        f.write(json.dumps(d, ensure_ascii=False, indent=2) + '\n')
    print('; '.join(cut))
PY
)
log "review: ship${cut:+, cut: $cut}"
[ ! -f "$CANDIDATE" ] || mv "$CANDIDATE" "data/issues/$WEEK.json"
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
notify "Νέο τεύχος #$ISSUE_NUM ready στο https://ai.generalsvc.com/${cut:+ Κόπηκαν: $cut}"

trap - ERR

# --- English edition, after the Greek issue is out: whatever happens here, that one stays published. ---
# ARGUS_ENGLISH: publish = goes out when the review returns 0; preview = waits for the owner; anything else = off.
english() {
  CANDIDATE="$REPO/.candidate-en-$WEEK.json"
  local ready="$REPO/.ready-en-$WEEK.json"
  rm -f "$ready"
  python3 pipeline/english_edition.py write --week "$WEEK" --out "$CANDIDATE" || { why="η συγγραφή απέτυχε"; return 1; }
  REVIEW_DIR=$(mktemp -d /tmp/argus-en-review.XXXXXX) || return 1
  review_all 1 english
  local round
  for round in 2 3; do   # every cut is followed by a full review; the cuts share the limits of repair_issue.py
    [ "$rc" = "2" ] || break
    log "english: rc=2, cut pass"
    python3 pipeline/repair_issue.py --drop-only "$CANDIDATE" "$last" || break
    review_all "$round" english
  done
  if [ "$rc" != "0" ]; then
    why="ο έλεγχος έδωσε κωδικό $rc (σημειώσεις: $REVIEW_DIR)"
    return 1
  fi
  rm -rf "$REVIEW_DIR"
  [ ! -f "$CANDIDATE" ] || mv "$CANDIDATE" "$ready" || return 1
  if [ "$ENGLISH" = "preview" ]; then
    log "english: reviewed, waiting for the owner: $ready"
    notify "Το αγγλικό τεύχος $WEEK πέρασε τον έλεγχο και περιμένει το ναι σου."
    return 0
  fi
  why="η δημοσίευση απέτυχε"
  python3 pipeline/english_edition.py publish --week "$WEEK" --candidate "$ready" || return 1
  python3 pipeline/render.py || return 1
  rm -f "$ready"
  log "english: published"
  notify "Το αγγλικό τεύχος βγήκε: https://ai.generalsvc.com/en/"
}
ENGLISH="${ARGUS_ENGLISH:-$(cd pipeline && python3 -c "import config; print(config.get_env('ARGUS_ENGLISH', 'off'))" 2>/dev/null || echo off)}"
case "$ENGLISH" in
  publish|preview)
    why=""
    if ! english; then
      rm -f "$CANDIDATE"
      log "english: not published${why:+: $why}"
      notify "⚠ Argus: το αγγλικό τεύχος $WEEK δεν βγήκε${why:+: $why}. Το ελληνικό είναι κανονικά στον αέρα."
    fi ;;
esac
exit 0
