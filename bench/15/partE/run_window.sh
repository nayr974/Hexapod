#!/usr/bin/env bash
# bench/15/partE/run_window.sh -- one Part E.2 measurement window.
#
#   run_window.sh <label> <host> <fps> <seconds>
#
# Starts a read-only `top` sampler on the CM4 over ssh (Wi-Fi, so the sampler
# never rides the link being measured), runs the frame puller on the GX10 for
# the window, then stops the sampler BY PID. Nothing is written to the robot.
set -u
LABEL="$1"; HOST="$2"; FPS="$3"; SECS="$4"
OUT="bench/15/partE/runs"
ARCH="$HOME/bench-archive/15/partE"
mkdir -p "$OUT" "$ARCH"

# the five CM4 processes that matter: daemon, rrrobot main, its two spawned
# workers, and the coral sidecar (PIDs read from ps at scope time, E.1)
PIDS="356899,356974,357011,357020,357025"
NSAMP=$(( ( ${SECS%.*} / 5 ) + 2 ))

echo "== $LABEL == $(date -u +%FT%TZ) host=$HOST fps=$FPS secs=$SECS" | tee "$OUT/$LABEL.top.txt"
ssh -o BatchMode=yes pollen@10.0.0.43 \
  "top -b -d 5 -n $NSAMP -w 220 -p $PIDS" >> "$OUT/$LABEL.top.txt" 2>&1 &
TOP_PID=$!
echo "top ssh pid $TOP_PID" >> "$OUT/$LABEL.top.txt"

uv run --with pillow python bench/15/partE/pull_frames.py \
  --url "http://$HOST:8765/camera/latest.jpg" \
  --fps "$FPS" --seconds "$SECS" --label "$LABEL" \
  --out "$OUT" --archive "$ARCH"
RC=$?

wait "$TOP_PID" 2>/dev/null
echo "== end $LABEL $(date -u +%FT%TZ) puller rc=$RC ==" >> "$OUT/$LABEL.top.txt"
exit $RC
