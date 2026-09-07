#!/usr/bin/env bash
# bench/15/partD/run_turns.sh -- task 15 Part D.3's ten harness turns, ON THE HEAD LINK.
#
#     bash bench/15/partD/run_turns.sh <label>
#
# This is `bench/14/partD/run_arm.sh` with the two things task 13's addendum
# check 1 does NOT do taken out:
#
#   * no restart (D.1 restarts the brain exactly once, before this, and the
#     brain must not be restarted again inside the measurement);
#   * **no fixture rows and no presence keepalive**. Check 1's arm is "the brain
#     as it will actually run": the live `state.room_now` row is whatever the
#     robot's own world left there, so the floor gate takes its solo bypass on
#     an absent/stale `n_present` and the mind loop's presence gate is closed.
#     Part D of task 14 wrote a fresh presence row; these ten turns deliberately
#     do not, so the numbers sit against check 1's 3.338 s and Part F's 4.631 s.
#
# Everything else is check 1's: bench/10/mic_feed.py over bench/10/inputs.tsv
# with --drive-speak 0 (the Pi's driven socket is the only speaker), the two
# 1 Hz samplers, the read-only Pi journal, and the four tables.
#
# NOTHING IS KILLED BY PATTERN. Every background process started here has its
# pid written to <out>/*.pid.txt and is stopped with `kill <pid>`.
set -u
LABEL="${1:?usage: run_turns.sh <label>}"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
OUT="$REPO/bench/15/partD/turns"
UV="${UV:-$HOME/.local/bin/uv}"
SAMPLE_S="${SAMPLE_S:-1800}"
mkdir -p "$OUT"
cd "$REPO"

echo "=== task 15 D.3 ten turns on the head link ($LABEL), $(date -u +%Y-%m-%dT%H:%M:%SZ)"

bash bench/12/partE/box_snapshot.sh "$LABEL before" > "$OUT/box-before.txt" 2>&1

# the room row as the turns will find it -- read only, no write
"$UV" run python - <<'PY' > "$OUT/01-room-row-as-found.txt" 2>&1
import json, pathlib, sqlite3, datetime
p = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
row = con.execute("SELECT ts, writer, json FROM state WHERE key='room_now'").fetchone()
con.close()
now = datetime.datetime.now(datetime.UTC)
print("# state.room_now as the ten turns find it (read-only)")
print("row ts:", row[0] if row else None, "writer:", row[1] if row else None)
print("payload:", row[2] if row else None)
if row:
    d = json.loads(row[2])
    ts = d.get("ts")
    if ts:
        age = (now - datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))).total_seconds()
        print(f"payload ts age: {age:.0f} s  (ROOM_FRESH_S=360, FLOOR_N_PRESENT_FRESH_S=90, VOICE_PRESENCE_FRESH_S=60)")
    else:
        print("payload has no ts")
print("now:", now.isoformat(timespec="milliseconds"))
PY
cat "$OUT/01-room-row-as-found.txt"

curl -s -m 5 localhost:18792/health > "$OUT/02-health-before.json"
"$UV" run python bench/14/partD/yield_rows.py --health "$OUT/02-health-before.json" --counters-only \
     | tee "$OUT/02-health-before.txt"

bash bench/05/gpu_sample.sh "$SAMPLE_S" "$OUT/gpu.csv" > "$OUT/gpu_sample.stdout.txt" 2>&1 &
GPU_PID=$!
echo "$GPU_PID" > "$OUT/gpu.pid.txt"
bash bench/12/partE/metrics_sample.sh "$SAMPLE_S" "$OUT/vllm-metrics.csv" \
     > "$OUT/metrics_sample.stdout.txt" 2>&1 &
METRICS_PID=$!
echo "$METRICS_PID" > "$OUT/metrics.pid.txt"
{
  echo "# part F ten turns samplers, started $(date -u +%Y-%m-%dT%H:%M:%SZ), each stopped by the PID here"
  echo "gpu_sample.sh      pid $GPU_PID"
  echo "metrics_sample.sh  pid $METRICS_PID"
} > "$OUT/samplers.txt"
cat "$OUT/samplers.txt"
sleep 5

T_START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
"$UV" run python bench/10/mic_feed.py \
     --inputs bench/10/inputs.tsv --drive-speak 0 \
     --turn-timeout 420 --driven-grace 240 \
     --out "$OUT" --label "$LABEL" \
     > "$OUT/mic_feed.stdout.txt" 2>&1
echo "mic_feed exit $?"
T_END=$(date -u +%Y-%m-%dT%H:%M:%SZ)
tail -n 12 "$OUT/mic_feed.stdout.txt"

curl -s -m 5 localhost:18792/health > "$OUT/03-health-after.json"
for f in "$OUT/gpu.pid.txt" "$OUT/metrics.pid.txt"; do
  p="$(cat "$f")"
  kill "$p" 2>/dev/null && echo "stopped pid $p ($(basename "$f"))"
done
wait "$GPU_PID" "$METRICS_PID" 2>/dev/null || true

"$UV" run python bench/10/pi_summary.py \
     --chain "$OUT/chain.json" --out "$OUT/measure.md" --label "$LABEL" \
     --ssh --journal-out "$OUT/pi-journal.txt" \
     > "$OUT/pi_summary.stdout.txt" 2>&1
echo "pi_summary exit $?"
"$UV" run python bench/12/partE/arm_summary.py "$OUT" --label "$LABEL" > "$OUT/arm-summary.md" 2>&1
"$UV" run python bench/12/partE/pacing_rows.py "$OUT" --label "$LABEL" > "$OUT/pacing-rows.md" 2>&1
"$UV" run python bench/14/partD/yield_rows.py "$OUT" --label "$LABEL" \
     --before "$OUT/02-health-before.json" --after "$OUT/03-health-after.json" \
     --window "$T_START" "$T_END" > "$OUT/yield-rows.md" 2>&1
"$UV" run python bench/14/partD/arm_extras.py "$OUT" --label "$LABEL" > "$OUT/arm-extras.md" 2>&1
echo "window: $T_START .. $T_END" > "$OUT/window.txt"
bash bench/12/partE/box_snapshot.sh "$LABEL after" > "$OUT/box-after.txt" 2>&1
echo "=== task 15 D.3 ten turns on the head link done, $(date -u +%Y-%m-%dT%H:%M:%SZ) -> $OUT"
