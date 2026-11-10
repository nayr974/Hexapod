#!/bin/bash
# THE GENERIC TIER A RESTORE (brief 399): stop one engine container, start the
# other, wait for it to serve, and put its memory watchdog back.
#
# The repo source of gx10-1's `~/bench-archive/tier-a-restore.sh` (194) and of
# 395's `bench/395/scripts/restore.sh` / `restore-stage2.sh`, which each named
# the Qwen container as a literal. Here BOTH names come from the caller or from
# a `live_plan.py` plan, never from this file:
#
#   tools/engine_restore.sh --plan <plan.json>
#       a successor plan (`live_plan.py make_successor_plan`, schema 2): STOP its
#       `candidate_name`, START its `source_name` (the way back).
#   tools/engine_restore.sh --stop <container> --start <container>
#   ... --check-only   runs the refusals below and writes nothing (exit 0 or 2)
#
# REFUSES (exit 2) BEFORE ANY DOCKER WRITE if either name is missing, if the two
# are the same container, or if either does not exist (`docker inspect` fails):
# a restore whose two subjects are one, or one of them absent, is not a restore.
#
# What it does, in order, and nothing else (never rm, never rename, never
# recreate):
#   1. `docker update --restart no <stop>` (so docker cannot bring it back), then
#      `docker stop -t 30 <stop>` if it is running;
#   2. reads <start>'s port from ITS OWN argv (`--port`), `docker start <start>`,
#      and waits for /v1/models 200 on that port (RESTORE_POLLS x RESTORE_SLEEP s,
#      default 200 x 6 s = the 1200 s ceiling `tier-a-restore.sh` measured for);
#   3. the memory watchdog: if the PERSISTENT unit `hexapod-memwatch.service` is
#      enabled it watches the PIN, so it is restarted only when the pin names
#      <start>; a pin naming anything else is said and exits 6 (the engine IS
#      restored; move the pin with `tools/brain_env_set.py` and restart the unit).
#      With no persistent unit, `--memwatch-script <path>` (or the plan's
#      `memwatch`) relaunches the bench-window transient form
#      `hexapod-memwatch-<start>` exactly as `boot_actor.py` starts it.
#
# Exit: 0 restored; 2 refused (nothing written); 3 <start> died during load;
# 4 ceiling with no 200; 5 <start>'s argv carries no --port; 6 restored but the
# persistent memwatch does not follow the pin.
set -uo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
log() { echo "$(date -u +%FT%T.%3NZ) engine-restore: $*"; }
refuse() { log "REFUSED (exit 2): $*. NOTHING HAS BEEN STOPPED OR STARTED."; exit 2; }

STOP=""; START=""; PLAN=""; MW_SCRIPT=""; CHECK_ONLY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --plan) PLAN="${2:-}"; shift 2 ;;
    --stop) STOP="${2:-}"; shift 2 ;;
    --start) START="${2:-}"; shift 2 ;;
    --memwatch-script) MW_SCRIPT="${2:-}"; shift 2 ;;
    --check-only) CHECK_ONLY=1; shift ;;
    *) refuse "unknown argument '$1'" ;;
  esac
done
if [ -n "$PLAN" ]; then
  [ -z "$STOP$START" ] || refuse "--plan names both containers; do not also pass --stop/--start"
  _names=$(python3 -c '
import json, sys
p = json.load(open(sys.argv[1]))
print(p.get("candidate_name") or "")
print((p.get("source_name") or "").lstrip("/"))
print(p.get("memwatch") or "")
' "$PLAN" 2>/dev/null) || refuse "the plan $PLAN is unreadable"
  { read -r STOP; read -r START; read -r _plan_mw; } <<<"$_names"
  [ -n "$MW_SCRIPT" ] || MW_SCRIPT="${_plan_mw:-}"
fi
[ -n "$STOP" ] || refuse "no container to stop (--stop, or the plan's candidate_name)"
[ -n "$START" ] || refuse "no container to start (--start, or the plan's source_name)"
[ "$STOP" != "$START" ] || refuse "--stop and --start are the same container ($START)"
for c in "$STOP" "$START"; do
  _st=$(docker inspect "$c" --format '{{.State.Status}}' 2>/dev/null) || _st=""
  [ -n "$_st" ] || refuse "container $c is ABSENT on this box (docker inspect failed)"
done
if [ "$CHECK_ONLY" = 1 ]; then log "check only: stop $STOP, start $START -- both present and distinct"; exit 0; fi

T0=$(date +%s)
log "fired (pid $$): stop $STOP, start $START"
docker update --restart no "$STOP" >/dev/null 2>&1; log "$STOP restart policy no rc=$?"
st=$(docker inspect "$STOP" --format '{{.State.Status}}' 2>/dev/null)
if [ "$st" = running ] || [ "$st" = restarting ]; then
  docker stop -t 30 "$STOP" >/dev/null 2>&1
  log "  stopped $STOP, status now $(docker inspect "$STOP" --format '{{.State.Status}}' 2>/dev/null)"
else
  log "  $STOP was $st, not stopped"
fi

PORT=$(docker inspect "$START" --format '{{json .Args}}' 2>/dev/null | python3 -c '
import json, sys
a = json.load(sys.stdin)
print(a[a.index("--port") + 1])' 2>/dev/null) || PORT=""
[ -n "$PORT" ] || { log "$START's argv carries no --port: Tier A's port comes from the live argv, never a literal"; exit 5; }
log "$START was $(docker inspect "$START" --format '{{.State.Status}}' 2>/dev/null), port $PORT from its argv"
docker start "$START" >/dev/null 2>&1
log "docker start $START rc=$?"
ok=0
for _ in $(seq 1 "${RESTORE_POLLS:-200}"); do
  s=$(docker inspect "$START" --format '{{.State.Status}}' 2>/dev/null)
  [ "$s" != running ] && { log "  $START '$s' after $(( $(date +%s) - T0 ))s -- DIED DURING LOAD, not restored"; exit 3; }
  c=$(curl -s -o /dev/null -w '%{http_code}' --max-time 4 "http://127.0.0.1:$PORT/v1/models" 2>/dev/null)
  if [ "$c" = 200 ]; then ok=1; log "  /v1/models 200 after $(( $(date +%s) - T0 ))s -- RESTORED"; break; fi
  sleep "${RESTORE_SLEEP:-6}"
done
[ "$ok" = 1 ] || { log "  CEILING with no 200 -- $START is '$(docker inspect "$START" --format '{{.State.Status}}' 2>/dev/null)', NOT confirmed serving"; exit 4; }

UNIT=hexapod-memwatch.service
if [ "$(systemctl --user is-enabled "$UNIT" 2>/dev/null)" = enabled ]; then
  pin=$(python3 "$HERE/engine_pin.py" 2>/dev/null) || pin=""
  if [ "$pin" = "$START" ]; then
    systemctl --user restart "$UNIT"
    log "persistent memwatch restarted on the pin ($pin): rc=$? ActiveState=$(systemctl --user show "$UNIT" -p ActiveState --value 2>/dev/null)"
  else
    log "persistent memwatch NOT restarted: it watches the pin, and the pin names '${pin:-<unreadable or empty>}', not $START."
    log "  Move BRAIN_ENGINE_CONTAINER to $START (tools/brain_env_set.py) and restart $UNIT."
    exit 6
  fi
elif [ -n "$MW_SCRIPT" ]; then
  WU="hexapod-memwatch-$START"
  if [ "$(systemctl --user show "$WU" -p ActiveState --value 2>/dev/null)" != active ]; then
    MD="${RESTORE_MEMWATCH_DIR:-$HOME/bench-archive/model-performance-d9d10}/restore-$START-$(date -u +%Y%m%dT%H%M%SZ)"
    mkdir -p "$MD"; chmod 700 "$MD"
    systemctl --user reset-failed "$WU.service" 2>/dev/null
    systemd-run --user --unit="$WU" --collect --service-type=exec --expand-environment=no \
      --setenv=PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
      --setenv=MEMWATCH_MIN_FREE_GIB=2 --setenv=MEMWATCH_FREE_GATE_GIB=10 \
      --setenv=MEMWATCH_GRACE=30 --setenv=MEMWATCH_LOG="$MD/memwatch.log" \
      --setenv=MEMWATCH_ARCHIVE_DIR="$MD/archive" \
      --property=StandardOutput=append:"$MD/memwatch.log" \
      --property=StandardError=append:"$MD/memwatch.log" \
      /bin/bash "$MW_SCRIPT" "$START" 6 5 >/dev/null 2>&1
    log "transient (bench-window) memwatch $WU launched ($MD): $(systemctl --user show "$WU" -p ActiveState --value 2>/dev/null)"
  else
    log "transient memwatch $WU already active"
  fi
else
  log "NO memwatch relaunched: $UNIT is not enabled and no --memwatch-script was given"
fi
log "done after $(( $(date +%s) - T0 ))s"
exit 0
