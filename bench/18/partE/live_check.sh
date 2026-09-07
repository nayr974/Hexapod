#!/usr/bin/env bash
# bench/18/partE/live_check.sh -- task 18 Part E's one live check.
#
#     bash bench/18/partE/live_check.sh [label]
#
# THIRTY HARNESS TURNS AT 15 s ON A PROBE SESSION, THEN 90 s OF QUIET, with
# `/health.history` polled every 5 s throughout. The pass, from the brief:
#
#   * the 30 turns never fight the summariser -- zero summary calls attempted
#     during them, or (if the conversation trips the ceiling+4 backstop) zero
#     of them aborted by a turn; and
#   * the region is folded within 60 s of the room going quiet.
#
# WHAT IT TOUCHES, AND WHAT IT DOES NOT. One websocket to the brain's `/robot`
# on session `fold-probe` -- NOT `reachy` -- exactly as
# `bench/13/history/measure.py` does, so the Pi never sees a frame and **the
# robot does not speak and is not moved**. `/health` is a GET. The store is
# opened READ-ONLY for the `model_gateway` ledger rows. It restarts nothing,
# writes nothing, and kills nothing; there is no background process to stop
# and therefore no PID file. Run it AFTER the pre-night restart, with the
# brain up and the room quiet.
#
# It exits 0 on PASS and 1 on FAIL, and both leave the tables behind.
set -u
LABEL="${1:-live}"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
OUT="$REPO/bench/18/partE"
UV="${UV:-$HOME/.local/bin/uv}"
TURNS="${TURNS:-30}"
SPACING="${SPACING:-15}"
QUIET="${QUIET:-90}"
POLL="${POLL:-5}"
SESSION="${SESSION:-fold-probe}"
mkdir -p "$OUT"
cd "$REPO"

echo "=== task 18 part E live check ($LABEL), $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "    $TURNS turns at ${SPACING}s on session '$SESSION', then ${QUIET}s of quiet"
echo "    the robot must NOT speak: this is a probe session, not 'reachy'"

# The knobs and the region as the check finds them, before anything is sent.
curl -s -m 5 localhost:18792/health > "$OUT/00-health-before.json"
"$UV" run python - "$OUT/00-health-before.json" "$SESSION" <<'PY' | tee "$OUT/00-knobs.txt"
import json, sys
body = json.load(open(sys.argv[1]))
session = sys.argv[2]
hist = body.get("history") or {}
regions = [hist] + list(hist.get("others") or ())
print("# the fold's knobs and every region this brain is holding")
print("layout:", hist.get("layout"), " max_blocks:", hist.get("max_blocks"),
      " sessions:", hist.get("sessions"))
for r in regions:
    if not r.get("session"):
        continue
    print(f"  {r['session']}: turns={r.get('turns')} blocks={r.get('blocks')} "
          f"fold_silence_s={r.get('fold_silence_s')} "
          f"fold_backstop_blocks={r.get('fold_backstop_blocks')} "
          f"backstop_blocks={r.get('backstop_blocks')} "
          f"summaries={r.get('summaries')} deferred_silence={r.get('deferred_silence')} "
          f"backstop_folds={r.get('backstop_folds')} "
          f"summary_deferred={r.get('summary_deferred')} "
          f"summary_failures={r.get('summary_failures')}")
print("ambient aborts:", (body.get("ambient") or {}).get("aborts"))
print("ambient exempted:", (body.get("ambient") or {}).get("exempted"))
PY

T_START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
set +e
"$UV" run python bench/18/partE/live_check.py \
     --session "$SESSION" --turns "$TURNS" --spacing "$SPACING" \
     --quiet "$QUIET" --poll "$POLL" \
     --json "$OUT/01-live-check.json" \
     2>&1 | tee "$OUT/00-live-check.txt"
RC=${PIPESTATUS[0]}
set -e
T_END=$(date -u +%Y-%m-%dT%H:%M:%SZ)

curl -s -m 5 localhost:18792/health > "$OUT/02-health-after.json"
echo "window: $T_START .. $T_END" | tee "$OUT/03-window.txt"

# The brain's own words about the fold, for the window. Read-only journal.
journalctl --user -u brain.service --since "$T_START" --no-pager 2>/dev/null \
  | grep -Ei 'history:|summar|fold|ambient' > "$OUT/04-brain-log.txt" || true
echo "brain log lines about the fold: $(wc -l < "$OUT/04-brain-log.txt")"
tail -n 20 "$OUT/04-brain-log.txt" || true

echo "=== live check done rc=$RC ($([ "$RC" = 0 ] && echo PASS || echo FAIL)), \
$(date -u +%Y-%m-%dT%H:%M:%SZ) -> $OUT"
exit "$RC"
