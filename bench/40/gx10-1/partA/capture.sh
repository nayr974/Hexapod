#!/bin/bash
# A.2's capture: one configuration, N seconds. Every number carries its command.
LABEL="$1"; SECS="${2:-600}"; OUT="bench/40/gx10-1/partA/$LABEL.txt"
DB=~/.local/share/hexapod/hexapod.db
{
  echo "=== A.2 capture: $LABEL ==="
  date -u +"start %Y-%m-%dT%H:%M:%S.%3NZ"
  echo "--- perception pull config, from the live tick_started row (NOT the file) ---"
  sqlite3 -readonly $DB "SELECT ts, json_extract(json,'\$.stages.ingest.detail') FROM ledger WHERE json_extract(json,'\$.event')='tick_started' ORDER BY id DESC LIMIT 1;"
  echo "--- the shell's own camera config ---"
  curl -s --max-time 10 http://192.168.88.2:8765/status | python3 -c 'import json,sys; c=json.load(sys.stdin)["config"]; print({k:c.get(k) for k in ("camera_jpeg_fps","camera_lores_fps","motion_enabled","audio_enabled")})'
  echo "--- the shell's pid and its /proc/<pid>/stat utime+stime, t0 ---"
  PID=$(curl -s --max-time 10 http://192.168.88.2:8765/status | python3 -c 'import json,sys; print(json.load(sys.stdin)["pid"])')
  echo "shell pid $PID"
  ssh -o ConnectTimeout=10 pollen@10.0.0.43 "awk '{print \"t0 utime+stime\", \$14+\$15, \"clk\", 100}' /proc/$PID/stat; grep VmRSS /proc/$PID/status"
  echo "--- perception's pid on gx10-1, t0 ---"
  PPID_=$(systemctl --user show perception -p MainPID --value)
  echo "perception pid $PPID_"
  awk '{print "t0 utime+stime", $14+$15}' /proc/$PPID_/stat; grep VmRSS /proc/$PPID_/status
  echo "--- sleeping ${SECS}s ---"
  sleep "$SECS"
  date -u +"end %Y-%m-%dT%H:%M:%S.%3NZ"
  echo "--- shell CPU delta ---"
  ssh -o ConnectTimeout=10 pollen@10.0.0.43 "awk '{print \"t1 utime+stime\", \$14+\$15}' /proc/$PID/stat; grep VmRSS /proc/$PID/status"
  echo "--- perception CPU delta ---"
  awk '{print "t1 utime+stime", $14+$15}' /proc/$PPID_/stat; grep VmRSS /proc/$PPID_/status
  echo "--- tick_summary rows in the window ---"
  sqlite3 -readonly $DB "SELECT ts, json FROM ledger WHERE source='perception' AND json_extract(json,'\$.event')='tick_summary' AND ts > strftime('%Y-%m-%dT%H:%M:%SZ','now','-$((SECS+30)) seconds') ORDER BY id;"
  echo "--- camera faults in the window ---"
  sqlite3 -readonly $DB "SELECT COUNT(*) FROM ledger WHERE source='perception' AND json_extract(json,'\$.event')='camera_fault' AND ts > strftime('%Y-%m-%dT%H:%M:%SZ','now','-$((SECS+30)) seconds');"
  echo "--- the shell's link and camera counters at the end ---"
  curl -s --max-time 10 http://192.168.88.2:8765/status | python3 -c 'import json,sys; d=json.load(sys.stdin); print("camera:", json.dumps(d.get("camera"))[:400]); print("link:", {k:(d.get("link") or {}).get(k) for k in ("frames_in","frames_out","connected")})'
  date -u +"done %Y-%m-%dT%H:%M:%S.%3NZ"
} > "$OUT" 2>&1
echo "WROTE $OUT"
