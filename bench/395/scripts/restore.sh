#!/bin/bash
# 395 UNCONDITIONAL Tier A restore on gx10-1, owned by a transient --user timer
# (hexapod-tier-a-restore-395) armed BEFORE qwen38-flash is stopped, so it
# outlives the session. Form of ~/bench-archive/tier-a-restore.sh (194), except
# it stops the ONE bench container by exact name, bench395-gemma4, first (it
# holds the GPU memory, not 18300). Idempotent: a no-op start when Tier A is up.
# It never removes or recreates anything. It also relaunches the memwatch in
# boot_actor.py's exact start_watch form if that unit is not active.
set -uo pipefail
log() { echo "$(date -u +%FT%T.%3NZ) restore-395: $*"; }
T0=$(date +%s)
REC=/home/ryan/bench-archive/395
WINLOG="${RESTORE_WINLOG:-$REC/window.log}"
log "fired (pid $$)"
for c in bench395-gemma4; do
  st=$(/usr/bin/docker inspect "$c" --format '{{.State.Status}}' 2>/dev/null || echo absent)
  log "bench container $c is $st"
  if [ "$st" = running ] || [ "$st" = restarting ]; then
    /usr/bin/docker stop -t 20 "$c" >/dev/null 2>&1
    log "  stopped, status now $(/usr/bin/docker inspect "$c" --format '{{.State.Status}}' 2>/dev/null || echo absent)"
  fi
done
rm -f "$REC/.gemma-memwatch-on"
PRE=$(/usr/bin/docker inspect qwen38-flash --format '{{.State.Status}}' 2>/dev/null || echo UNREADABLE)
log "qwen38-flash was $PRE"
/usr/bin/docker start qwen38-flash >/dev/null 2>&1
log "docker start rc=$?  status now $(/usr/bin/docker inspect qwen38-flash --format '{{.State.Status}}' 2>/dev/null || echo UNREADABLE)"
ok=0
for i in $(seq 1 200); do
  st=$(/usr/bin/docker inspect qwen38-flash --format '{{.State.Status}}' 2>/dev/null)
  [ "$st" != "running" ] && { log "  container '$st' after $(( $(date +%s) - T0 ))s -- DIED DURING LOAD, not restored"; exit 3; }
  c=$(/usr/bin/curl -s -o /dev/null -w '%{http_code}' --max-time 4 http://127.0.0.1:18300/v1/models 2>/dev/null)
  if [ "$c" = "200" ]; then
    log "  /v1/models 200 after $(( $(date +%s) - T0 ))s (measured) -- RESTORED"
    echo "$(date -u +%FT%T.%3NZ) QWEN_200 (restore-395, $(( $(date +%s) - T0 ))s after its start)" >> "$WINLOG"
    ok=1; break
  fi
  sleep 6
done
if [ "$ok" != 1 ]; then
  log "  CEILING: $(( $(date +%s) - T0 ))s with no 200 -- qwen38-flash is '$(/usr/bin/docker inspect qwen38-flash --format '{{.State.Status}}' 2>/dev/null)', NOT confirmed serving"
  exit 4
fi
WU=hexapod-memwatch-qwen38-flash
if [ "$(systemctl --user show "$WU" -p ActiveState --value 2>/dev/null)" != active ]; then
  MW=/home/ryan/.cache/qwen38-mia-runtime/e74e7af934c1-mtp0-d8/files/memwatch.sh
  MD="/home/ryan/bench-archive/model-performance-d9d10/395-$(date -u +%Y%m%dT%H%M%SZ)"
  mkdir -p "$MD"; chmod 700 "$MD"
  systemctl --user reset-failed "$WU.service" 2>/dev/null
  systemd-run --user --unit=$WU --collect \
    --service-type=exec --expand-environment=no \
    --setenv=PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    --setenv=MEMWATCH_MIN_FREE_GIB=2 --setenv=MEMWATCH_FREE_GATE_GIB=10 \
    --setenv=MEMWATCH_GRACE=30 --setenv=MEMWATCH_LOG="$MD/memwatch.log" \
    --setenv=MEMWATCH_ARCHIVE_DIR="$MD/archive" \
    --property=StandardOutput=append:"$MD/memwatch.log" \
    --property=StandardError=append:"$MD/memwatch.log" \
    /bin/bash "$MW" qwen38-flash 6 5 >/dev/null 2>&1
  sleep 2
  a=$(systemctl --user show "$WU" -p ActiveState --value 2>/dev/null)
  log "memwatch relaunched, record $MD, ActiveState=$a"
  [ "$a" = active ] && echo "$(date -u +%FT%T.%3NZ) memwatch active ($MD)" >> "$WINLOG"
else
  log "memwatch already active"
fi
exit 0
