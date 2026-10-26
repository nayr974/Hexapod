#!/bin/bash
# marker: 290 step 2b, gx10-1 -- bounded post-restart flap watch, agent scratch 290-step2b
# Subject: the brain's roonapi cycle lines after the 06:44:55Z restart.
# Ceiling: hard. Exits on EVERY terminal state: both marks read, OR the brain
# unit leaving active, OR the ceiling. Never writes to /dev/null.
set -u
LOG=/home/ryan/.local/state/hexapod/log/brain.log
OUT="$1"; BOOT_EPOCH="$2"; PY=/usr/bin/python3
SCRIPT=/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/290-step2b/count_since.py
M15=$((BOOT_EPOCH + 900)); M30=$((BOOT_EPOCH + 1800)); CEIL=$((BOOT_EPOCH + 2100))
echo "WATCH START $(date -u +%FT%T.%3NZ) boot_epoch=$BOOT_EPOCH mark15=$M15 mark30=$M30 ceiling=$CEIL" >> "$OUT"
read_mark () {
  echo "---- MARK $1 at $(date -u +%FT%T.%3NZ) ----" >> "$OUT"
  "$PY" -I "$SCRIPT" "$LOG" "$BOOT_EPOCH" >> "$OUT" 2>&1
  echo "   brain unit: $(systemctl --user show brain.service -p ActiveState --value) child=$(systemctl --user show brain.service -p MainPID --value)" >> "$OUT"
}
done15=0; done30=0
while : ; do
  NOW=$(date -u +%s)
  ST=$(systemctl --user show brain.service -p ActiveState --value)
  if [ "$ST" != "active" ]; then
    echo "TERMINAL: brain.service ActiveState=$ST at $(date -u +%FT%T.%3NZ) -- the subject is gone" >> "$OUT"
    read_mark "UNIT-LEFT-ACTIVE"
    echo "WATCH FINAL (unit left active)" >> "$OUT"; exit 0
  fi
  if [ "$done15" = 0 ] && [ "$NOW" -ge "$M15" ]; then read_mark "+15min"; done15=1; fi
  if [ "$done30" = 0 ] && [ "$NOW" -ge "$M30" ]; then read_mark "+30min"; done30=1; fi
  if [ "$done15" = 1 ] && [ "$done30" = 1 ]; then echo "WATCH FINAL (both marks read)" >> "$OUT"; exit 0; fi
  if [ "$NOW" -ge "$CEIL" ]; then
    echo "TERMINAL: CEILING reached at $(date -u +%FT%T.%3NZ) with done15=$done15 done30=$done30" >> "$OUT"
    echo "WATCH FINAL (ceiling)" >> "$OUT"; exit 0
  fi
  sleep 20
done
