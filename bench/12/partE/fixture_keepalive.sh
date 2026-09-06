#!/usr/bin/env bash
# bench/11/partF/fixture_keepalive.sh -- keep the fixture's room row inside the
# 360 s freshness window for the length of one Part F arm.
#
#     bash bench/11/partF/fixture_keepalive.sh <log-file> [interval-s]
#     ... then stop it by PID: kill <pid>
#
# `bench/11/partD/fixture_rows.py` stamps `state.room_now.ts` at "12 s ago", and
# `blocks.render_room` withholds the whole roster once that row is older than
# ROOM_FRESH_S = 360 s. A ten-turn arm outlives that window, so without this the
# room block (and the presence and floor gates that read the same row) would
# change shape partway through every arm. Perception will write the row
# continuously when it exists; this is the fixture standing in for that.
#
# It re-runs the fixture whole -- the same 18 rows, the same values, only the
# timestamps moving -- which is what `--store` already does idempotently.
set -u
LOG="${1:?usage: fixture_keepalive.sh <log-file> [interval-s]}"
INTERVAL="${2:-120}"
UV="${UV:-$HOME/.local/bin/uv}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
STORE="$HOME/.local/share/hexapod/hexapod.db"

echo "fixture_keepalive: every ${INTERVAL}s into $STORE" >> "$LOG"
while :; do
  echo "--- $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$LOG"
  "$UV" run --project "$REPO" python "$REPO/bench/11/partD/fixture_rows.py" \
      --store "$STORE" 2>&1 | head -1 >> "$LOG"
  sleep "$INTERVAL"
done
