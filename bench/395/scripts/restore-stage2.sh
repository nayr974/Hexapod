#!/bin/bash
# 395 STAGE (ii) UNCONDITIONAL TIER A RESTORE on gx10-1: the way back, as a guard.
#
# Owned by a transient --user timer (hexapod-tier-a-restore-395b) ARMED BEFORE
# qwen38-flash is stopped, so it outlives the session; disarmed only after the
# successor serves, the brain is published on it and the first warm reads at the
# floor. Fired by hand it is the way back line. Form of stage (i)'s restore.sh.
#
# What it does, in order, and nothing else:
#   1. stops the successor's policy actor and memwatch through THEIR units;
#   2. stops the successor `gemma4-a4b` BY EXACT NAME (restart policy set to `no`
#      first, so docker cannot bring it back) -- never rm, never rename;
#   3. `docker start qwen38-flash` (never recreated; it kept its own config) and
#      waits for /v1/models 200 on the port in ITS argv (18300);
#   4. relaunches qwen38-flash's memwatch in boot_actor.py's exact form;
#   5. if the window moved the brain's pins (marker .pins-moved in the record),
#      writes the qwen38-flash values back with tools/brain_env_set.py and, if
#      the brain was restarted onto them (marker .brain-restarted), publishes
#      the revert with ONE tools/restart_ordered.py.
# Idempotent: with qwen38-flash already serving it changes nothing but the pins.
set -uo pipefail
REPO=/home/ryan/Repos/Hexapod
REC="${RESTORE_REC:?RESTORE_REC=<the window record dir>}"
NEW=gemma4-a4b
OLD=qwen38-flash
log() { echo "$(date -u +%FT%T.%3NZ) restore-395b: $*"; }
T0=$(date +%s)
log "fired (pid $$)"
for u in hexapod-successor-policy "hexapod-memwatch-$NEW"; do
  if [ "$(systemctl --user show "$u" -p ActiveState --value 2>/dev/null)" = active ]; then
    systemctl --user stop "$u"; log "unit $u stopped rc=$?"
  fi
done
st=$(/usr/bin/docker inspect "$NEW" --format '{{.State.Status}}' 2>/dev/null || echo absent)
log "successor $NEW is $st"
if [ "$st" != absent ]; then
  /usr/bin/docker update --restart no "$NEW" >/dev/null 2>&1; log "  restart policy no rc=$?"
  if [ "$st" = running ] || [ "$st" = restarting ]; then
    /usr/bin/docker stop -t 30 "$NEW" >/dev/null 2>&1
    log "  stopped, status now $(/usr/bin/docker inspect "$NEW" --format '{{.State.Status}}')"
  fi
fi
PORT=$(/usr/bin/docker inspect "$OLD" --format '{{json .Args}}' | python3 -c \
  'import json,sys; a=json.load(sys.stdin); print(a[a.index("--port")+1])')
log "$OLD was $(/usr/bin/docker inspect "$OLD" --format '{{.State.Status}}'), port $PORT from its argv"
/usr/bin/docker start "$OLD" >/dev/null 2>&1
log "docker start rc=$?  status now $(/usr/bin/docker inspect "$OLD" --format '{{.State.Status}}')"
ok=0
for _ in $(seq 1 200); do
  s=$(/usr/bin/docker inspect "$OLD" --format '{{.State.Status}}' 2>/dev/null)
  [ "$s" != running ] && { log "  $OLD '$s' after $(( $(date +%s) - T0 ))s -- DIED DURING LOAD"; exit 3; }
  c=$(/usr/bin/curl -s -o /dev/null -w '%{http_code}' --max-time 4 "http://127.0.0.1:$PORT/v1/models")
  if [ "$c" = 200 ]; then ok=1; log "  /v1/models 200 after $(( $(date +%s) - T0 ))s -- RESTORED"; break; fi
  sleep 6
done
[ "$ok" = 1 ] || { log "  CEILING with no 200 -- NOT confirmed serving"; exit 4; }
WU=hexapod-memwatch-$OLD
if [ "$(systemctl --user show "$WU" -p ActiveState --value 2>/dev/null)" != active ]; then
  MW=/home/ryan/.cache/qwen38-mia-runtime/e74e7af934c1-mtp0-d8/files/memwatch.sh
  MD="/home/ryan/bench-archive/model-performance-d9d10/395b-restore-$(date -u +%Y%m%dT%H%M%SZ)"
  mkdir -p "$MD"; chmod 700 "$MD"
  systemctl --user reset-failed "$WU.service" 2>/dev/null
  systemd-run --user --unit="$WU" --collect --service-type=exec --expand-environment=no \
    --setenv=PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    --setenv=MEMWATCH_MIN_FREE_GIB=2 --setenv=MEMWATCH_FREE_GATE_GIB=10 \
    --setenv=MEMWATCH_GRACE=30 --setenv=MEMWATCH_LOG="$MD/memwatch.log" \
    --setenv=MEMWATCH_ARCHIVE_DIR="$MD/archive" \
    --property=StandardOutput=append:"$MD/memwatch.log" \
    --property=StandardError=append:"$MD/memwatch.log" \
    /bin/bash "$MW" "$OLD" 6 5 >/dev/null 2>&1
  sleep 2
  log "memwatch relaunched ($MD): $(systemctl --user show "$WU" -p ActiveState --value)"
fi
if [ -e "$REC/.pins-moved" ]; then
  # The qwen38-flash values. The three keys the live brain.env did not carry
  # before the window are written as the code defaults they read as.
  for kv in BRAIN_PREFIX_BLOCK=1600 BRAIN_HISTORY_MAX_BLOCKS=8 \
            BRAIN_TIER_A_MODEL=qwen3.8-flash-next BRAIN_ENGINE_CONTAINER=qwen38-flash \
            BRAIN_TIER_A_LOCK_LABEL=tier-a BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS=4; do
    /usr/bin/python3 "$REPO/tools/brain_env_set.py" "${kv%%=*}" "${kv#*=}"
    log "  pin ${kv%%=*} -> ${kv#*=} rc=$?"
  done
  rm -f "$REC/.pins-moved"
  if [ -e "$REC/.brain-restarted" ]; then
    /usr/bin/python3 "$REPO/tools/restart_ordered.py"; log "  restart_ordered rc=$?"
    rm -f "$REC/.brain-restarted"
  fi
fi
log "done after $(( $(date +%s) - T0 ))s"
exit 0
