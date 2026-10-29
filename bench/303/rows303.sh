#!/usr/bin/env bash
# 303+300 first-rows reader. $1 = label, $2 = ISO cutoff (rows with ts >= cutoff), or ALL
set -u
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
LABEL="${1:-read}"; CUT="${2:-ALL}"
if [ "$CUT" = "ALL" ]; then W="1=1"; else W="l.ts >= '$CUT'"; fi
echo "## $LABEL  window: $CUT  (agent-measured, gx10-1 clock $(date -u +%Y-%m-%dT%H:%M:%SZ))"
sq() { sqlite3 "$DB" "$@"; }
echo "-- A: turn_marks source census (all-time)"
sq "SELECT source, COUNT(*) FROM ledger WHERE json_extract(json,'\$.event')='turn_marks' GROUP BY source ORDER BY 2 DESC;"
echo "-- B: stt_source census  [windowed | all-time control]"
sq "SELECT COALESCE(json_extract(l.json,'\$.stt_source'),'(NULL)') v,
      SUM(CASE WHEN $W THEN 1 ELSE 0 END) win, COUNT(*) alltime
    FROM ledger l WHERE l.source='gateway' AND json_extract(l.json,'\$.event')='turn_marks'
    GROUP BY v ORDER BY alltime DESC;"
echo "-- C: second_pass_reason census  [windowed | all-time control]"
sq "SELECT COALESCE(json_extract(l.json,'\$.second_pass_reason'),'(NULL)') v,
      SUM(CASE WHEN $W THEN 1 ELSE 0 END) win, COUNT(*) alltime
    FROM ledger l WHERE l.source='gateway' AND json_extract(l.json,'\$.event')='turn_marks'
    GROUP BY v ORDER BY alltime DESC;"
echo "-- D: second_pass_bound census  [windowed | all-time control]"
sq "SELECT COALESCE(json_extract(l.json,'\$.second_pass_bound'),'(NULL)') v,
      SUM(CASE WHEN $W THEN 1 ELSE 0 END) win, COUNT(*) alltime
    FROM ledger l WHERE l.source='gateway' AND json_extract(l.json,'\$.event')='turn_marks'
    GROUP BY v ORDER BY alltime DESC;"
echo "-- E: second_pass turns with streaming_chars=0 (the phantom shape)  [win | all-time]"
sq "SELECT SUM(CASE WHEN $W THEN 1 ELSE 0 END) win, COUNT(*) alltime
    FROM ledger l WHERE l.source='gateway' AND json_extract(l.json,'\$.event')='turn_marks'
      AND json_extract(l.json,'\$.stt_source') LIKE 'second_pass%'
      AND json_extract(l.json,'\$.streaming_chars')=0;"
echo "-- F: clips at the cap with no onset (lead_s 0.0 AND truncated 1)  [win | all-time]"
sq "SELECT SUM(CASE WHEN $W THEN 1 ELSE 0 END) win, COUNT(*) alltime
    FROM ledger l WHERE l.source='gateway' AND json_extract(l.json,'\$.event')='turn_marks'
      AND json_extract(l.json,'\$.second_pass_lead_s')=0.0
      AND json_extract(l.json,'\$.second_pass_truncated')=1;"
echo "-- G: HIS voice/web turns  [win | all-time], per-source"
sq "SELECT source, SUM(CASE WHEN ts >= CASE WHEN '$CUT'='ALL' THEN '0' ELSE '$CUT' END THEN 1 ELSE 0 END) win,
      COUNT(*) alltime FROM turns WHERE source IN ('voice','web') GROUP BY source;"
echo "-- H: his last voice/web turn (ts, source, speaker, turn_seq)"
sq "SELECT ts, source, COALESCE(speaker,'(NULL tag)'), turn_seq FROM turns
    WHERE source IN ('voice','web') ORDER BY ts DESC LIMIT 3;"
echo "-- I: 300: mind_taste job registered? (jobs table, not state)"
sq "SELECT COUNT(*) FROM jobs WHERE key LIKE '%mind_taste%';"
sq "SELECT key, json_extract(json,'\$.last_status'), json_extract(json,'\$.last_run_ts') FROM jobs WHERE key LIKE '%mind_taste%' LIMIT 5;"
echo "-- J: 300: taste charges and opinions written (all-time control)"
sq "SELECT COUNT(*) FROM state WHERE key LIKE 'mind.taste%';"
sq "SELECT COUNT(*) FROM ledger l WHERE json_extract(l.json,'\$.event')='mind_taste' AND 1=1;"
echo "-- K: brain_started rows (last 3)"
sq "SELECT l.ts, l.source FROM ledger l WHERE json_extract(l.json,'\$.event')='brain_started' ORDER BY l.ts DESC LIMIT 3;"
echo "-- L: perception tick_started rows (last 3)"
sq "SELECT l.ts, l.source FROM ledger l WHERE json_extract(l.json,'\$.event')='tick_started' ORDER BY l.ts DESC LIMIT 3;"
echo "-- M: mute state (console.robot_action, last 3)"
sq "SELECT l.ts, json_extract(l.json,'\$.action'), json_extract(l.json,'\$.mic_muted') FROM ledger l
    WHERE json_extract(l.json,'\$.event')='console.robot_action' ORDER BY l.ts DESC LIMIT 5;"
