#!/usr/bin/env bash
# bench/14/partE/run_arm.sh -- one arm of the history-ceiling curve, end to end.
#
#     bash bench/14/partE/run_arm.sh <arm-name> <on|off> <max_blocks> <priming-cap>
#
# 1. set the two history knobs on their anchor lines and restart brain.service
#    (bench/14/partE/set_history_and_restart.sh; the only unit restarted, ever)
# 2. prime a session named after the arm until its region is AT the ceiling
#    with at least one drop-oldest behind it (skipped when history is off; the
#    baseline gets three warm-up turns instead so its session is not cold)
# 3. Tier A prefix-cache counters, before
# 4. the ten harness turns -- bench/13/history/measure.py's ten, unchanged and
#    identical for every arm
# 5. Tier A prefix-cache counters, after, and the region as it ended
set -u
ARM="${1:?usage: run_arm.sh <arm> <on|off> <max_blocks> <priming-cap>}"
ON="${2:?}"
BLOCKS="${3:?}"
CAP="${4:-120}"
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
OUT="$ROOT/bench/14/partE/$ARM"
mkdir -p "$OUT"
cd "$ROOT"

echo "=== arm $ARM: BRAIN_HISTORY=$ON BRAIN_HISTORY_MAX_BLOCKS=$BLOCKS, $(date -u +%Y-%m-%dT%H:%M:%SZ)"
bash bench/14/partE/set_history_and_restart.sh "$ON" "$BLOCKS" > "$OUT/00-restart.txt" 2>&1
grep -E "^status:|^restart issued|^status ok|MainPID|ActiveEnterTimestamp" "$OUT/00-restart.txt" | head -8

LOG="$HOME/.local/state/hexapod/log/brain.log"
LOGLINES=$(wc -l < "$LOG" 2>/dev/null || echo 0)

if [ "$ON" = "on" ]; then
  uv run python bench/14/partE/prime.py --session "$ARM" --ceiling "$BLOCKS" \
      --max-turns "$CAP" --json "$OUT/01-priming.json" > "$OUT/01-priming.txt" 2>&1
  echo "priming exit $?"
  tail -n 6 "$OUT/01-priming.txt"
else
  uv run python bench/14/partE/prime.py --session "$ARM" --ceiling 99 \
      --max-turns 3 --json "$OUT/01-priming.json" > "$OUT/01-priming.txt" 2>&1 || true
  echo "baseline warm-up turns done (history off: no region to fill)"
  tail -n 4 "$OUT/01-priming.txt"
fi

uv run python bench/14/partE/metrics.py > "$OUT/02-metrics-before.json"
uv run python bench/13/history/measure.py --session "$ARM" \
    --json "$OUT/03-ten-turns.json" > "$OUT/03-ten-turns.txt" 2>&1
echo "measure exit $?"
uv run python bench/14/partE/metrics.py > "$OUT/04-metrics-after.json"
curl -s -m 5 localhost:18792/health > "$OUT/05-health-after.json"
tail -n +$((LOGLINES + 1)) "$LOG" | grep -E "history|prefix warm|reseal|re-sealed" > "$OUT/06-arm-log.txt" || true
grep -E "^ttft_ms n=|^steps in cached_tokens|every step a whole block" "$OUT/03-ten-turns.txt"
echo "=== arm $ARM done, $(date -u +%Y-%m-%dT%H:%M:%SZ)"
