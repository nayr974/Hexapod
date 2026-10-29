#!/usr/bin/env bash
# Bounded watcher: 303's first rows + 300's knob-off prediction. Fails LOUDLY.
set -u
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
BOUND='2026-10-29T20:40:00.339Z'   # the new brain child's own brain_started
CEIL=$(date -u -d '2026-10-29T20:57:00Z' +%s)
echo "watch303 armed $(date -u +%Y-%m-%dT%H:%M:%SZ) ceiling 2026-10-29T20:57:00Z bound $BOUND"
while :; do
  NOW=$(date -u +%s)
  MARKS=$(sqlite3 "$DB" "SELECT COUNT(*) FROM ledger WHERE source='gateway' AND json_extract(json,'\$.event')='turn_marks' AND ts >= '$BOUND';") || { echo "FAILED: sqlite3 marks read exit $?"; exit 3; }
  HIS=$(sqlite3 "$DB" "SELECT COUNT(*) FROM turns WHERE source IN ('voice','web') AND ts >= '$BOUND';") || { echo "FAILED: sqlite3 turns read exit $?"; exit 3; }
  TJ=$(sqlite3 "$DB" "SELECT last_start||'|'||last_status||'|'||wall_cap_s FROM jobs WHERE key='mind_taste';") || { echo "FAILED: sqlite3 jobs read exit $?"; exit 3; }
  [ -n "$MARKS" ] || { echo "FAILED: empty marks read (blind sample)"; exit 4; }
  [ -n "$TJ" ] || { echo "FAILED: empty jobs read (blind sample)"; exit 4; }
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ)  turn_marks_since_boot=$MARKS  his_turns_since_boot=$HIS  mind_taste[last_start|status|cap]=$TJ"
  if [ "$MARKS" -gt 0 ]; then echo "CONDITION MET: turn_marks rows exist since boot"; break; fi
  if [ "$NOW" -ge "$CEIL" ]; then echo "CEILING REACHED at $(date -u +%Y-%m-%dT%H:%M:%SZ) with turn_marks_since_boot=$MARKS"; break; fi
  sleep 30
done
echo "=== final reads $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
sqlite3 "$DB" "SELECT COALESCE(json_extract(json,'\$.stt_source'),'(NULL)') v, COUNT(*) FROM ledger WHERE source='gateway' AND json_extract(json,'\$.event')='turn_marks' AND ts >= '$BOUND' GROUP BY v;"
echo "-- second_pass_reason since boot --"
sqlite3 "$DB" "SELECT COALESCE(json_extract(json,'\$.second_pass_reason'),'(NULL)') v, COUNT(*) FROM ledger WHERE source='gateway' AND json_extract(json,'\$.event')='turn_marks' AND ts >= '$BOUND' GROUP BY v;"
echo "-- second_pass_bound since boot --"
sqlite3 "$DB" "SELECT COALESCE(json_extract(json,'\$.second_pass_bound'),'(NULL)') v, COUNT(*) FROM ledger WHERE source='gateway' AND json_extract(json,'\$.event')='turn_marks' AND ts >= '$BOUND' GROUP BY v;"
echo "-- his turns since boot, with the console-relevant speaker tag --"
sqlite3 "$DB" "SELECT ts, source, COALESCE(speaker,'(NULL tag)'), turn_seq FROM turns WHERE source IN ('voice','web') AND ts >= '$BOUND' ORDER BY ts;"
echo "-- mind_taste jobs row (prediction: last_start STILL 2026-10-29T20:30:00.060Z, cap STILL 120.0) --"
sqlite3 -header "$DB" "SELECT key, last_start, last_status, wall_cap_s, updated_at FROM jobs WHERE key='mind_taste';"
echo "watch303 DONE"
