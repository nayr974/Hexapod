#!/usr/bin/env bash
# bench/14/partD/run_arm.sh -- one arm of task 14 Part D's three, end to end.
#
#     bash bench/14/partD/run_arm.sh <appraiser-on|appraiser-yield|appraiser-off>
#
# | arm | BRAIN_MIND_LOOP | BRAIN_MIND_YIELD | what the brief calls it |
# |---|---|---|---|
# | appraiser-on    | 1 | 0 | the loop running, no yield |
# | appraiser-yield | 1 | 1 | the loop running, yield rule on |
# | appraiser-off   | 0 | - | the loop stopped, the control |
#
# All three run with the appraiser at its real cadence (10 s) and a presence row
# saying someone is present, refreshed every 30 s -- `presence_row.py` has the
# freshness arithmetic. In `appraiser-off` the presence row is still written and
# still refreshed, so the only difference between the control and the other two
# is the loop itself.
#
# WHAT IT DOES, in order:
#   1  the knobs, by anchor sed on the env file, and the restart that loads them
#   2  box-before.txt
#   3  the presence row, then the 30 s keepalive (pid recorded, stopped by pid)
#   4  /health.mind BEFORE: the counters the "ran vs held" numbers subtract from
#   5  the samplers: GPU at 1 Hz, Tier A's queue depth at 1 Hz (pids recorded)
#   6  the ten harness turns: bench/10/mic_feed.py on bench/10/inputs.tsv,
#      --drive-speak 0 so the harness socket submits and the Pi's driven socket
#      is the only speaker (task 13 addendum's arm of record)
#   7  /health.mind AFTER, and every sampler and the keepalive stopped BY PID
#   8  the Pi's journal (pi_summary.py --ssh), the arm table, the pacing rows,
#      and yield_rows.py's appraiser/decode table
#   9  box-after.txt
#
# NOTHING IS KILLED BY PATTERN. Every background process this starts has its pid
# written to <arm>/*.pid.txt and is stopped with `kill <pid>`.
#
# BEFORE THE FIRST ARM: check no other measurement is restarting brain.service
# (`systemctl --user show brain -p NRestarts`), and that `pgrep -a pytest` is
# empty. The Pi at 10.0.0.43 will speak all ten replies out loud in every arm.
set -u
ARM="${1:?usage: run_arm.sh <appraiser-on|appraiser-yield|appraiser-off>}"
# Task 14 Part D.10 added the three `-recheck` names and SKIP_RESTART. The
# re-check arms are the same arms, on the D-D1/D-D2 fix, written to their own
# directories so D.9's runs stay exactly as they were measured; SKIP_RESTART=1
# runs an arm on the knobs a previous step already loaded, which is how the
# control re-check avoids spending a restart it does not need (the fix's own
# restart set LOOP=0 YIELD=1 and the summary was fired under it).
case "$ARM" in
  appraiser-on|appraiser-on-recheck)       LOOP=1; YIELD=0 ;;
  appraiser-yield|appraiser-yield-recheck) LOOP=1; YIELD=1 ;;
  appraiser-off|appraiser-off-recheck)     LOOP=0; YIELD=1 ;;  # yield is moot with no ambient job
  *) echo "unknown arm: $ARM" >&2; exit 2 ;;
esac
SKIP_RESTART="${SKIP_RESTART:-0}"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
OUT="$REPO/bench/14/partD/runs/$ARM"
UV="${UV:-$HOME/.local/bin/uv}"
STORE="$HOME/.local/share/hexapod/hexapod.db"
# 10 turns x up to ~120 s each, plus the restart and the warm.
SAMPLE_S="${SAMPLE_S:-1800}"
mkdir -p "$OUT"
cd "$REPO"

echo "=== arm $ARM: BRAIN_MIND_LOOP=$LOOP BRAIN_MIND_YIELD=$YIELD, $(date -u +%Y-%m-%dT%H:%M:%SZ)"

# 1 -------------------------------------------------------------- the knobs
if [ "$SKIP_RESTART" = "1" ]; then
  {
    echo "# SKIP_RESTART=1: this arm runs on the knobs already loaded."
    echo "\$ date -u -> $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    grep "^BRAIN_MIND_LOOP=" "$HOME/.config/hexapod/brain.env" || echo "(absent)"
    grep "^BRAIN_MIND_YIELD=" "$HOME/.config/hexapod/brain.env" || echo "(absent)"
    systemctl --user show brain -p MainPID -p NRestarts -p ActiveEnterTimestamp -p ActiveState
  } > "$OUT/00-restart.txt" 2>&1
else
  bash bench/14/partD/set_mind_knobs_and_restart.sh "$LOOP" "$YIELD" \
       > "$OUT/00-restart.txt" 2>&1
fi
grep -E "^status:|^restart issued|^status ok|^mind\.|MainPID|NRestarts|SKIP_RESTART" "$OUT/00-restart.txt" | head -12

# 2 ----------------------------------------------------------------- the box
bash bench/12/partE/box_snapshot.sh "$ARM before" > "$OUT/box-before.txt" 2>&1

# 3 ------------------------------------------------------------ the presence
"$UV" run python bench/14/partD/presence_row.py --store "$STORE" \
     > "$OUT/01-presence-first-write.txt" 2>&1
cat "$OUT/01-presence-first-write.txt"
bash bench/14/partD/presence_keepalive.sh "$OUT/presence-keepalive.log" 30 &
PRESENCE_PID=$!
echo "$PRESENCE_PID" > "$OUT/presence.pid.txt"
echo "presence_keepalive.sh pid $PRESENCE_PID (30 s)"

# 4 ------------------------------------------------- /health.mind, before
curl -s -m 5 localhost:18792/health > "$OUT/02-health-before.json"
"$UV" run python bench/14/partD/yield_rows.py --health "$OUT/02-health-before.json" --counters-only \
     | tee "$OUT/02-health-before.txt"

# 5 ------------------------------------------------------------ the samplers
bash bench/05/gpu_sample.sh "$SAMPLE_S" "$OUT/gpu.csv" > "$OUT/gpu_sample.stdout.txt" 2>&1 &
GPU_PID=$!
echo "$GPU_PID" > "$OUT/gpu.pid.txt"
bash bench/12/partE/metrics_sample.sh "$SAMPLE_S" "$OUT/vllm-metrics.csv" \
     > "$OUT/metrics_sample.stdout.txt" 2>&1 &
METRICS_PID=$!
echo "$METRICS_PID" > "$OUT/metrics.pid.txt"
{
  echo "# $ARM samplers, started $(date -u +%Y-%m-%dT%H:%M:%SZ), each stopped by the PID here"
  echo "gpu_sample.sh            pid $GPU_PID"
  echo "metrics_sample.sh        pid $METRICS_PID"
  echo "presence_keepalive.sh    pid $PRESENCE_PID"
} > "$OUT/samplers.txt"
cat "$OUT/samplers.txt"
# Let the 1 Hz samplers put a few rows down before the first turn.
sleep 5

# 6 ------------------------------------------------------------- the ten turns
T_START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
"$UV" run python bench/10/mic_feed.py \
     --inputs bench/10/inputs.tsv --drive-speak 0 \
     --turn-timeout 420 --driven-grace 240 \
     --out "$OUT" --label "$ARM" \
     > "$OUT/mic_feed.stdout.txt" 2>&1
echo "mic_feed exit $?"
T_END=$(date -u +%Y-%m-%dT%H:%M:%SZ)
tail -n 12 "$OUT/mic_feed.stdout.txt"

# 7 ------------------------------- /health.mind after, then stop everything
curl -s -m 5 localhost:18792/health > "$OUT/03-health-after.json"
for f in "$OUT/gpu.pid.txt" "$OUT/metrics.pid.txt" "$OUT/presence.pid.txt"; do
  p="$(cat "$f")"
  kill "$p" 2>/dev/null && echo "stopped pid $p ($(basename "$f"))"
done
wait "$GPU_PID" "$METRICS_PID" "$PRESENCE_PID" 2>/dev/null || true

# 8 ---------------------------------------------------------- the four tables
"$UV" run python bench/10/pi_summary.py \
     --chain "$OUT/chain.json" --out "$OUT/measure.md" --label "$ARM" \
     --ssh --journal-out "$OUT/pi-journal.txt" \
     > "$OUT/pi_summary.stdout.txt" 2>&1
echo "pi_summary exit $?"
"$UV" run python bench/12/partE/arm_summary.py "$OUT" --label "$ARM" > "$OUT/arm-summary.md" 2>&1
"$UV" run python bench/12/partE/pacing_rows.py "$OUT" --label "$ARM" > "$OUT/pacing-rows.md" 2>&1
"$UV" run python bench/14/partD/yield_rows.py "$OUT" --label "$ARM" \
     --before "$OUT/02-health-before.json" --after "$OUT/03-health-after.json" \
     --window "$T_START" "$T_END" > "$OUT/yield-rows.md" 2>&1
tail -n 30 "$OUT/yield-rows.md"

# 9 ----------------------------------------------------------------- the box
bash bench/12/partE/box_snapshot.sh "$ARM after" > "$OUT/box-after.txt" 2>&1
echo "=== arm $ARM done, $(date -u +%Y-%m-%dT%H:%M:%SZ) -> $OUT"
