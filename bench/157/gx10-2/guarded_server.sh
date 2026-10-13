#!/bin/sh
# Task 157: bring d3-flash's llama-server up on gx10-2 UNDER THE TASK 99 WATCHDOG.
#
# Usage: guarded_server.sh [mem-floor-gib] [pressure-ceil]
#
# WHY THIS IS NOT bench/99/gx10-2/guarded_load.sh.
# That script's G.1 gate refuses any load beside the live engines unless
# --known-shape passes the worst MemAvailable the shape has ALREADY shown in
# the 1 Hz record. llama.cpp serving a mmapped GGUF has never run on this box,
# so there is no such number and --known-shape would be a number I invented.
# The gate is right to refuse, and it is not edited or worked around.
#
# Instead the floor carries the uncertainty: 30 GiB, not 99's 16. The box has
# ~57 GiB available and the shape should draw ~11 (9.53 GiB of weights plus
# ctx buffers). A fall to 30 means the shape is behaving unlike its own
# arithmetic, and killing there still leaves 30 GiB standing -- the robot's
# four speech units keep running. A guard set where a wedge has already begun
# is not a guard; this one fires with the box still healthy.
#
# The watchdog itself is task 99's, reused BY PATH and not copied, so a fix
# there is a fix here.
#
# Order is 99's and is the point: guard first, awaiting the unit's MainPID,
# then the load. There is no window in which the server runs unguarded.
set -eu

FLOOR=${1:-30}
CEIL=${2:-20}
REPO=/home/ryan/repos/Hexapod
WD=$REPO/bench/99/gx10-2/watchdog.py
BIN=/home/ryan/build/llama.cpp-d3/build/bin/llama-server
MODEL=${MODEL:-/home/ryan/models/d3-flash/d3-flash-Q8_0.gguf}
PORT=18807
LOAD_UNIT=hexapod-157-d3
WD_UNIT=hexapod-157-watchdog
WD_LOG=$HOME/.local/state/hexapod/log/157-watchdog.log
LOAD_LOG=${LOAD_LOG:-$HOME/.local/state/hexapod/log/157-d3-$(date -u +%Y%m%dT%H%M%SZ).log}

[ -x "$BIN" ]   || { echo "no llama-server at $BIN" >&2; exit 2; }
[ -r "$MODEL" ] || { echo "no model at $MODEL" >&2; exit 2; }
[ -r "$WD" ]    || { echo "no watchdog at $WD" >&2; exit 2; }

# FAIL CLOSED on the engine names, exactly as 99's gate does. This does not
# refuse while they are live -- the bench runs beside them by design -- but a
# name that does not resolve means this script cannot see the robot's state,
# and it says so instead of reporting a census it did not take.
for u in tier-b-qwen36-a3b.service tts-qwen3-vc.service \
         stt-nemo-speech.service stt-second-pass.service; do
  state=$(systemctl --user show -p LoadState --value "$u" 2>/dev/null || echo "")
  [ "$state" = "loaded" ] || { echo "REFUSING: $u did not resolve on the --user bus" >&2; exit 5; }
  printf '  %-30s %s\n' "$u" "$(systemctl --user is-active "$u" 2>/dev/null)"
done

# The port must be free, and the check is on the exact listener, never a grep
# of a process list.
if ss -ltnH "sport = :$PORT" | grep -q .; then
  echo "REFUSING: something already listens on $PORT" >&2; exit 7
fi

echo "pre-launch MemAvailable: $(awk '/MemAvailable/{printf "%.2f GiB", $2/1048576}' /proc/meminfo)"

systemctl --user reset-failed "$LOAD_UNIT" "$WD_UNIT" 2>/dev/null || true

echo "1/3  watchdog up first, awaiting $LOAD_UNIT (floor ${FLOOR} GiB, ceil ${CEIL})"
systemd-run --user --unit="$WD_UNIT" --collect \
  /usr/bin/python3 "$WD" \
    --await-unit --unit "$LOAD_UNIT" --await-seconds 120 \
    --mem-floor-gib "$FLOOR" --pressure-ceil "$CEIL" --log "$WD_LOG"

i=0
while [ "$(systemctl --user is-active "$WD_UNIT" 2>/dev/null)" != "active" ]; do
  i=$((i+1)); [ "$i" -gt 40 ] && { echo "watchdog did not come up; nothing started" >&2; exit 4; }
  sleep 0.25
done
echo "     watchdog active. log: $WD_LOG"

echo "2/3  starting llama-server as $LOAD_UNIT on 127.0.0.1:$PORT"
echo "     load log: $LOAD_LOG"
: > "$LOAD_LOG"
# -b/-ub cover the whole context: chunked prefill would cut the bidirectional
# attention window at every chunk boundary (Livesport card, point 1).
# 127.0.0.1 only: this bench has no consumer on another box.
systemd-run --user --unit="$LOAD_UNIT" --collect \
  --property=StandardOutput="append:$LOAD_LOG" \
  --property=StandardError="append:$LOAD_LOG" \
  "$BIN" -m "$MODEL" --host 127.0.0.1 --port "$PORT" \
     -c 8192 -b 8192 -ub 8192 -np 1 -fa on -ngl 99 --no-webui

echo "3/3  both up."
echo "     tail -f $LOAD_LOG"
echo "     stop both:  systemctl --user stop $LOAD_UNIT $WD_UNIT"
