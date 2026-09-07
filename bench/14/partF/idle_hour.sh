#!/usr/bin/env bash
# bench/14/partF/idle_hour.sh -- task 14 Part F's one hour of the robot idle
# with the inner-voice loop running.
#
#     bash bench/14/partF/idle_hour.sh [seconds]        # default 3600
#
# WHY THERE IS A PRESENCE ROW IN AN "IDLE" HOUR. `residents.present_now`
# (brain/src/brain/mind_loop/residents.py:118) fails open only when the
# `state.room_now` row is **missing or unreadable**. This store has had a row
# since task 11, so the live brain is judged by the rule verbatim: a row whose
# payload has no `ts`, or a `ts` older than `ROOM_FRESH_S = 360 s`, is
# **absent**, and the appraise job returns without a model call. `/health.mind`
# reads `state: "absent"` right now. So an hour with no presence row would
# measure zero appraisals, zero proposals and a flat mood — the loop's cost of
# doing nothing — which is not what the brief's hour is for. The row is written
# by `bench/14/partD/presence_row.py` (one `state` row, `people: 1,
# unknowns: 0`, the floor gate's solo bypass) and refreshed every 30 s by
# `presence_keepalive.sh`, exactly as Part D's three arms did, and it is
# **cleared at the end**.
#
# NOTHING IS KILLED BY PATTERN: four background processes, four pid files, four
# `kill <pid>`.
set -u
DUR="${1:-3600}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
OUT="$REPO/bench/14/partF/hour"
UV="${UV:-$HOME/.local/bin/uv}"
STORE="$HOME/.local/share/hexapod/hexapod.db"
mkdir -p "$OUT"
cd "$REPO"

echo "=== part F idle hour, ${DUR}s, $(date -u +%Y-%m-%dT%H:%M:%SZ)"
bash bench/12/partE/box_snapshot.sh "idle-hour before" > "$OUT/box-before.txt" 2>&1

# the ledger row census before, by source -- the quiet-job rule's proof
"$UV" run python bench/14/partF/store_rows.py --label before > "$OUT/00-store-before.txt" 2>&1
cat "$OUT/00-store-before.txt"

curl -s -m 5 localhost:18792/health > "$OUT/01-health-before.json"

# 1 ------------------------------------------------------------ the presence
"$UV" run python bench/14/partD/presence_row.py --store "$STORE" \
     > "$OUT/02-presence-first-write.txt" 2>&1
cat "$OUT/02-presence-first-write.txt"
bash bench/14/partD/presence_keepalive.sh "$OUT/presence-keepalive.log" 30 &
PRESENCE_PID=$!
echo "$PRESENCE_PID" > "$OUT/presence.pid.txt"

# 2 ------------------------------------------------------------ the samplers
bash bench/05/gpu_sample.sh "$((DUR + 120))" "$OUT/gpu.csv" > "$OUT/gpu_sample.stdout.txt" 2>&1 &
GPU_PID=$!
echo "$GPU_PID" > "$OUT/gpu.pid.txt"
bash bench/12/partE/metrics_sample.sh "$((DUR + 120))" "$OUT/vllm-metrics.csv" \
     > "$OUT/metrics_sample.stdout.txt" 2>&1 &
METRICS_PID=$!
echo "$METRICS_PID" > "$OUT/metrics.pid.txt"
bash bench/14/partF/health_sample.sh "$OUT/health.jsonl" "$((DUR + 60))" 30 \
     > "$OUT/health_sample.stdout.txt" 2>&1 &
HEALTH_PID=$!
echo "$HEALTH_PID" > "$OUT/health.pid.txt"
{
  echo "# part F idle hour, started $(date -u +%Y-%m-%dT%H:%M:%SZ), each stopped by the PID here"
  echo "presence_keepalive.sh  pid $PRESENCE_PID   (30 s)"
  echo "gpu_sample.sh          pid $GPU_PID        (1 Hz)"
  echo "metrics_sample.sh      pid $METRICS_PID    (1 Hz)"
  echo "health_sample.sh       pid $HEALTH_PID     (30 s)"
} > "$OUT/samplers.txt"
cat "$OUT/samplers.txt"

T_START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
echo "$T_START" > "$OUT/t_start.txt"
echo "idle hour started $T_START; nothing is fed to the robot from here"
sleep "$DUR"
T_END=$(date -u +%Y-%m-%dT%H:%M:%SZ)
echo "$T_END" > "$OUT/t_end.txt"

# 3 ------------------------------------------------- stop everything BY PID
curl -s -m 5 localhost:18792/health > "$OUT/03-health-after.json"
for f in "$OUT/presence.pid.txt" "$OUT/gpu.pid.txt" "$OUT/metrics.pid.txt" "$OUT/health.pid.txt"; do
  p="$(cat "$f")"
  kill "$p" 2>/dev/null && echo "stopped pid $p ($(basename "$f"))"
done
wait "$PRESENCE_PID" "$GPU_PID" "$METRICS_PID" "$HEALTH_PID" 2>/dev/null || true

# 4 --------------------------------------------------------- clear the row
"$UV" run python bench/14/partD/presence_row.py --store "$STORE" --clear \
     > "$OUT/04-presence-cleared.txt" 2>&1
cat "$OUT/04-presence-cleared.txt"

# 5 ------------------------------------------------------------ the tables
"$UV" run python bench/14/partF/store_rows.py --label after --since "$T_START" --until "$T_END" \
     > "$OUT/05-store-after.txt" 2>&1
"$UV" run python bench/14/partF/hour_tables.py "$OUT" --since "$T_START" --until "$T_END" \
     > "$OUT/06-hour-tables.md" 2>&1
journalctl --user -u tier-a-vllm --since "$T_START" --until "$T_END" --no-pager 2>/dev/null \
    | grep -cE "ERROR|Traceback|Exception|CRITICAL" > "$OUT/07-tier-a-errors.txt" || true
journalctl --user -u tier-a-vllm --since "$T_START" --until "$T_END" --no-pager 2>/dev/null \
    | wc -l >> "$OUT/07-tier-a-errors.txt"
bash bench/12/partE/box_snapshot.sh "idle-hour after" > "$OUT/box-after.txt" 2>&1
echo "=== part F idle hour done, $T_END -> $OUT"
