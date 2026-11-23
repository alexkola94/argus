#!/usr/bin/env bash
# greek-ai-news daily brief runner. Invoked by systemd (root): runs collect ->
# summarize (AI via the shared meter) -> build_daily -> review -> render, commits
# data/, and notifies Alex on Discord. Lighter than the weekly run (no video/transcribe).
set -euo pipefail

REPO=/home/deploy/apps/greek-ai-news
cd "$REPO"
export PATH=/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin

LOCK=/tmp/greek-ai-news-daily.lock
exec 9>"$LOCK"
if ! flock -n 9; then echo "[daily] already running, abort"; exit 1; fi

notify() { srv-discord "Greek AI News Καθημερινά: $1" 2>/dev/null || true; }

log() { echo "[daily] $(date -u +%FT%TZ) $*"; }

# --- resource guard: never start a daily run if RAM is already tight ------
AVAIL_MB=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
if [ -n "$AVAIL_MB" ] && [ "$AVAIL_MB" -lt 1200 ]; then
  log "abort: only ${AVAIL_MB}MB available (<1200MB)"; notify "Αποτυχία: λίγη RAM (${AVAIL_MB}MB)."; exit 1
fi

DAY=$(cd pipeline && python3 -c "from collect import day_window; print(day_window()[2])")
log "day=$DAY start"

trap 'log "FAILED at stage: $stage"; notify "Απέτυχε στο ${stage:-?}."' ERR

stage=collect
python3 pipeline/collect.py --day --limit 40
stage=summarize
python3 pipeline/summarize.py --file "data/items/daily/$DAY.json" --limit 30
stage=build_daily
# render.py publishes everything in data/, so the brief stays outside it until review returns 0.
CANDIDATE="$REPO/.candidate-daily-$DAY.json"
python3 pipeline/build_daily.py --day "$DAY" --limit 12 --out "$CANDIDATE"

# --- PM review gate: only exit 0 may publish (owner rule). ---
stage=review
# A private folder per run: root must not write to a predictable /tmp name.
REVIEW_DIR=$(mktemp -d /tmp/argus-daily-review.XXXXXX)
python3 pipeline/review_text.py "$CANDIDATE" "$REVIEW_DIR"
rc=0
# With no parts the glob stays literal, so the review fails on a missing file and nothing publishes.
for part in "$REVIEW_DIR"/part-*.txt; do
  srv-opp-review "$part" --kind article --site argus >> "$REVIEW_DIR/review.out" 2>&1 || { rc=$?; break; }
done
if [ "$rc" != "0" ]; then
  trap - ERR
  rm -f "$CANDIDATE"
  log "review: rc=$rc, not published"
  notify "Ο έλεγχος σταμάτησε τη σύνοψη $DAY (κωδικός $rc). Δεν δημοσιεύτηκε. Δες $REVIEW_DIR/review.out"
  exit 1
fi
rm -rf "$REVIEW_DIR"
log "review: ship"
[ ! -f "$CANDIDATE" ] || mv "$CANDIDATE" "data/daily/$DAY.json"
stage=render
python3 pipeline/render.py

# archive: commit data/ so there's history (site/ is gitignored, regenerated).
{ git -c safe.directory=$REPO add data/
  git -c safe.directory=$REPO commit -q -m "daily: $DAY" || true; } 2>/dev/null || true

log "done: daily brief, $DAY"
notify "Σημερινή σύνοψη ready στο https://ai.generalsvc.com/"

trap - ERR
