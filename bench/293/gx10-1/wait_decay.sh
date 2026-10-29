#!/bin/bash
# Waits for the FIRST curiosity.decay row from the new brain child carrying
# open_by_budget (295 step 2's instrument). Ceiling 420 s; exits on EVERY
# terminal state: found, ceiling, or the brain child gone.
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
B='2026-10-29T17:23:59Z'
CHILD=3952667
DEADLINE=$(( $(date +%s) + 420 ))
while :; do
  if [ ! -d /proc/$CHILD ]; then echo "TERMINAL: brain child $CHILD is GONE at $(date -u +%H:%M:%SZ)"; exit 3; fi
  N=$(sqlite3 "$DB" "SELECT count(*) FROM ledger WHERE source='memory' AND json_extract(json,'\$.event')='curiosity.decay' AND ts >= '$B';")
  if [ "$N" -gt 0 ]; then
    echo "FOUND: $N curiosity.decay row(s) since $B at $(date -u +%H:%M:%SZ)"
    sqlite3 "$DB" "SELECT ts, json_extract(json,'\$.open_by_budget'), json_extract(json,'\$.archived'), json_extract(json,'\$.kind_source') FROM ledger WHERE source='memory' AND json_extract(json,'\$.event')='curiosity.decay' AND ts >= '$B' ORDER BY id LIMIT 2;"
    exit 0
  fi
  if [ "$(date +%s)" -ge "$DEADLINE" ]; then echo "TERMINAL: CEILING 420 s reached at $(date -u +%H:%M:%SZ), still 0 curiosity.decay rows since $B"; exit 4; fi
  sleep 10
done
