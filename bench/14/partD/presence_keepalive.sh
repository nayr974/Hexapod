#!/usr/bin/env bash
# bench/14/partD/presence_keepalive.sh -- keep the presence row fresh for one arm.
#
#     bash bench/14/partD/presence_keepalive.sh <log-file> [interval-s] &
#     echo $!  >  <arm>/presence.pid.txt      # and stop it by THAT pid, only
#
# 30 s, not 120. `bench/11/partF/fixture_keepalive.sh` refreshed inside the
# 360 s room window; Part D's arms also have to stay inside the floor gate's
# `FLOOR_N_PRESENT_FRESH_S = 90 s` and the voice-presence gate's
# `VOICE_PRESENCE_FRESH_S = 60 s`, or a ten-turn arm would decide two different
# ways about the same room and the yield comparison would be measuring that
# instead. 30 s is under half the tightest window (`presence_row.py`'s table).
#
# It writes exactly one `state` row, `room_now`, with a fresh timestamp. It
# starts, stops and restarts nothing.
set -u
LOG="${1:?usage: presence_keepalive.sh <log-file> [interval-s]}"
INTERVAL="${2:-30}"
UV="${UV:-$HOME/.local/bin/uv}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
STORE="${STORE:-$HOME/.local/share/hexapod/hexapod.db}"

echo "presence_keepalive: every ${INTERVAL}s into $STORE (pid $$)" >> "$LOG"
while :; do
  echo "--- $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$LOG"
  "$UV" run --project "$REPO" python "$REPO/bench/14/partD/presence_row.py" \
      --store "$STORE" 2>&1 | head -1 >> "$LOG"
  sleep "$INTERVAL"
done
