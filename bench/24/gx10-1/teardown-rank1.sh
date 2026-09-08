#!/usr/bin/env bash
#
# Task 24 Part F -- tear rank 1 down on gx10-1 and record the state left.
#
# Order is the point: the LOG IS CAPTURED FIRST, before stop and before rm.
# The recipe's own deploy report says the same thing twice -- "never let a new
# rank rendezvous with a dying one (teardown BOTH before either relaunch), and
# capture `docker logs` before `rm -f`" (docs/DEPLOY-REPORT.md:90) -- and it is
# the brief's tonight's-lesson rule.
#
# Processes are stopped BY PID, read from the files launch-rank1.sh wrote.
# Never by pattern: `pkill -f` on this box has twice killed something else
# (CLAUDE.md, "Rules for the GX10 session").
#
# DO NOT RUN THIS WHILE PART D OR PART E IS IN FLIGHT.
#
# Usage:  ./teardown-rank1.sh [stop-timeout-seconds]   (default 300)
set -eu

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME="vllm_glm53"
STOP_T="${1:-300}"

now()   { date -u +%Y-%m-%dT%H:%M:%SZ; }
stamp() { date -u +%Y%m%dT%H%M%SZ; }
TS="$(stamp)"
FINAL_LOG="$HERE/rank1-docker.$TS.teardown.log"

echo "$(now) teardown-rank1.sh starting (stop timeout ${STOP_T}s)"

# ---- 1. the log, first, always -------------------------------------------
if docker inspect "$NAME" >/dev/null 2>&1; then
  STATE_BEFORE="$(docker inspect -f 'status={{.State.Status}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}} started={{.State.StartedAt}} finished={{.State.FinishedAt}}' "$NAME" 2>/dev/null || echo unknown)"
  echo "$(now) container state before teardown: $STATE_BEFORE"
  docker logs "$NAME" > "$FINAL_LOG" 2>&1 || true
  echo "$(now) captured $(wc -c < "$FINAL_LOG") bytes to $FINAL_LOG"
else
  STATE_BEFORE="absent"
  echo "$(now) no container named '$NAME'; nothing to capture"
fi

# ---- 2. stop, then remove -------------------------------------------------
if docker inspect "$NAME" >/dev/null 2>&1; then
  T0=$(date -u +%s)
  docker stop -t "$STOP_T" "$NAME" >/dev/null 2>&1 || echo "$(now) docker stop returned non-zero (continuing)"
  echo "$(now) docker stop took $(( $(date -u +%s) - T0 ))s"
  STATE_AFTER_STOP="$(docker inspect -f 'status={{.State.Status}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}} finished={{.State.FinishedAt}}' "$NAME" 2>/dev/null || echo unknown)"
  echo "$(now) container state after stop: $STATE_AFTER_STOP"
  # A second capture: anything the engine printed on the way down.
  docker logs "$NAME" > "$FINAL_LOG" 2>&1 || true
  echo "$(now) re-captured $(wc -c < "$FINAL_LOG") bytes to $FINAL_LOG (post-stop, complete)"
  docker rm "$NAME" >/dev/null && echo "$(now) docker rm $NAME done"
else
  STATE_AFTER_STOP="absent"
fi

# ---- 3. the watchers, by recorded PID only -------------------------------
for f in rank1-logs.pid rank1-gpu.pid rank1-mem.pid; do
  P="$HERE/$f"
  if [ -f "$P" ]; then
    PID="$(cat "$P")"
    if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
      kill "$PID" 2>/dev/null || true
      sleep 1
      if kill -0 "$PID" 2>/dev/null; then kill -9 "$PID" 2>/dev/null || true; fi
      echo "$(now) killed $f pid $PID"
    else
      echo "$(now) $f pid ${PID:-<empty>} not running"
    fi
    mv "$P" "$P.$TS.done"
  else
    echo "$(now) $f absent"
  fi
done

# ---- 4. the state left ----------------------------------------------------
echo
echo "== state after teardown, $(now) =="
grep -E '^(MemTotal|MemFree|MemAvailable|SwapTotal|SwapFree|Cached):' /proc/meminfo
echo
echo "-- nvidia-smi compute apps --"
nvidia-smi --query-compute-apps=pid,process_name,used_gpu_memory --format=csv 2>&1 || true
echo
echo "-- nvidia-smi gpu --"
nvidia-smi --query-gpu=timestamp,power.draw,utilization.gpu,temperature.gpu,clocks.sm --format=csv 2>&1 || true
echo
echo "-- docker ps -a --"
docker ps -a --format '{{.Names}}\t{{.Image}}\t{{.Status}}' 2>&1 || true
echo
echo "== summary =="
echo "container      : $NAME  (before: $STATE_BEFORE)"
echo "after stop     : ${STATE_AFTER_STOP:-n/a}"
echo "log captured   : $FINAL_LOG ($( [ -f "$FINAL_LOG" ] && wc -c < "$FINAL_LOG" || echo 0 ) bytes)"
echo "boot log kept  : $HERE/rank1-docker.log"
echo "gpu samples    : $HERE/rank1-gpu.csv ($( [ -f "$HERE/rank1-gpu.csv" ] && wc -l < "$HERE/rank1-gpu.csv" || echo 0 ) lines)"
echo "mem samples    : $HERE/rank1-mem.csv ($( [ -f "$HERE/rank1-mem.csv" ] && wc -l < "$HERE/rank1-mem.csv" || echo 0 ) lines)"
echo "MemFree now    : $(awk '/^MemFree:/{print $2" kB"}' /proc/meminfo)"
echo "the robot's services stay DOWN until Ryan says (Part A restore list)."
