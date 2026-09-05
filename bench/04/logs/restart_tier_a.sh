#!/usr/bin/env bash
# Task 03 Part C: restart Tier A on a new configuration, sequentially, Tier B
# left alone, and record everything the results file needs.
#
#   bash bench/03/restart_tier_a.sh OLD_PID LABEL LOGFILE [VAR=VAL ...]
#
# e.g. bash bench/03/restart_tier_a.sh 1224364 batched8192 \
#          bench/03/logs/vllm-a-step7-batched8192.log MAX_NUM_BATCHED_TOKENS=8192
#
# It kills OLD_PID by PID only (never by name), waits for the process to leave
# the table and for :8000 to be free, records `free -h` on both sides of the
# gap, launches bench/01/vllm/serve.sh detached with GPU_MEM_UTIL=0.50 STEP=7
# (both overridable through the trailing VAR=VAL list), polls /health once a
# second, and writes the time to ready, the new PID, the KV-pool lines and the
# max_num_scheduled_tokens warning (or its absence) into
# bench/04/logs/tier-a-restart-<LABEL>.txt.  Tier B's /health is checked before
# and after, so the record shows it stayed up.
set -u
R=/home/ryan/Repos/Hexapod
cd "$R" || exit 1
OLDPID="$1"; LABEL="$2"; LOGF="$3"; shift 3
OUT="$R/bench/04/logs/tier-a-restart-$LABEL.txt"
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH

exec > >(tee "$OUT") 2>&1
echo "=== Tier A restart: $LABEL ==="
echo "=== date -Is ==="; date -Is
echo "=== overrides: GPU_MEM_UTIL=${GPU_MEM_UTIL:-0.50} STEP=${STEP:-7} $* ==="
echo "=== tier B /health BEFORE: $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/health) ==="

echo "=== old Tier A, before the kill ==="
ps -o pid,lstart,etime,args -p "$OLDPID" | cut -c1-200
echo "=== free -h before kill ==="; free -h

echo "=== kill $OLDPID  ($(date -Is)) ==="
kill "$OLDPID"
t0=$(date +%s)
while kill -0 "$OLDPID" 2>/dev/null; do
  sleep 1
  [ $(( $(date +%s) - t0 )) -gt 180 ] && { echo "STILL ALIVE after 180 s -- aborting, NOT escalating"; exit 4; }
done
echo "=== pid $OLDPID gone after $(( $(date +%s) - t0 )) s ($(date -Is)) ==="
while ss -ltn 2>/dev/null | grep -q '127.0.0.1:8000'; do
  echo "  :8000 still listening, waiting"; sleep 2
  [ $(( $(date +%s) - t0 )) -gt 240 ] && { echo ":8000 never freed -- aborting"; exit 5; }
done
echo "=== :8000 free after $(( $(date +%s) - t0 )) s ==="
ss -ltnp 2>/dev/null | grep -E '8000|8004' || echo "(nothing on 8000; tier B on 8004 above)"
echo "=== free -h after kill, before launch ==="; free -h

echo "=== launch ($(date -Is)) ==="
LAUNCH_ISO=$(date -Is); LT0=$(date +%s)
echo "COMMAND-LINE: env $* GPU_MEM_UTIL=${GPU_MEM_UTIL:-0.50} STEP=${STEP:-7} DETACH=1 LOG=$LOGF bench/01/vllm/serve.sh"
env "$@" GPU_MEM_UTIL="${GPU_MEM_UTIL:-0.50}" STEP="${STEP:-7}" DETACH=1 LOG="$LOGF" bash bench/01/vllm/serve.sh

code=000
while [ "$code" != "200" ]; do
  sleep 2
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health || echo 000)
  el=$(( $(date +%s) - LT0 ))
  [ $((el % 30)) -lt 2 ] && echo "  t+${el}s health=$code"
  [ $el -gt 900 ] && { echo "NOT READY after 900 s -- aborting"; exit 6; }
done
READY_S=$(( $(date +%s) - LT0 ))
echo "=== /health 200 at t+${READY_S}s ($(date -Is)); launched $LAUNCH_ISO ==="
echo "TIME_TO_READY_S=$READY_S"

NEWPID=$(ss -ltnp 2>/dev/null | awk '/127.0.0.1:8000/{print $0}' | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2)
echo "NEW_TIER_A_PID=$NEWPID"
ps -o pid,ppid,lstart,etime,args -p "$NEWPID" | cut -c1-400
echo "=== /proc/$NEWPID/cmdline ==="
tr '\0' ' ' < "/proc/$NEWPID/cmdline"; echo

echo "=== COMMAND line from $LOGF ==="
grep -n '^COMMAND' "$LOGF" | tail -1

echo "=== KV pool / concurrency / batched-tokens lines from $LOGF ==="
grep -n -E 'Available KV cache memory|GPU KV cache size|Maximum concurrency|max_num_scheduled_tokens|max_num_batched_tokens|Chunked prefill|kv cache memory in use' "$LOGF" | tail -20

echo "=== the max_num_scheduled_tokens 2048 warning, present or gone ==="
if grep -q 'max_num_scheduled_tokens is set to 2048' "$LOGF"; then
  echo "PRESENT:"; grep -n 'max_num_scheduled_tokens is set to 2048' "$LOGF"
else
  echo "GONE (no 'max_num_scheduled_tokens is set to 2048' line in $LOGF)"
  grep -n 'max_num_scheduled_tokens' "$LOGF" || echo "(no max_num_scheduled_tokens line at all)"
fi

echo "=== errors in $LOGF ==="
grep -inE 'error|traceback|out of memory|cuda error' "$LOGF" | head -10 || true
echo "=== free -h after ready ==="; free -h
echo "=== tier B /health AFTER: $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/health) ==="
ps -o pid,lstart,etime -p 1176880 | tail -1
echo "=== done $(date -Is) ==="
