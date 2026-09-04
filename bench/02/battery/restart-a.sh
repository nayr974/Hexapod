#!/usr/bin/env bash
# Task 02 Part E. Restart Tier A ONLY, with a given --speculative-config, then warm it.
#   ./restart-a.sh <label> '<spec-config-json>'
# Never touches Tier B (:8004). Uses `kill <pid>` on the Tier A pid found by its
# exact serve command line -- NOT pkill on the venv path, which would take Tier B
# with it (both servers run the same /home/ryan/venvs/vllm/bin/vllm).
set -euo pipefail
L="${1:?label}"; SC="${2:?spec config json}"

# Find a server by MODEL, but only among real vllm processes: `pgrep -f` also
# matches any shell whose own command line happens to contain the pattern, which
# during interactive use includes the very command doing the lookup.
srv_pid() {  # $1 = model repo id
  ps -eo pid=,args= | awk -v m="$1" -v self="$$" '
    $2 ~ /^\/home\/ryan\/venvs\/vllm\/bin\/python$/ && $0 ~ m && $1 != self { print $1; exit }'
}
R=/home/ryan/Repos/Hexapod
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
LOG="$R/bench/02/logs/vllm-a-$L.log"

PID="$(srv_pid 'unsloth/Qwen3.8-27B-NVFP4' || true)"
echo "[$(date -Is)] tier-a pid=$PID  tier-b pid=$(srv_pid 'Qwen/Qwen3.5-4B')"
if [ -n "$PID" ]; then
  kill "$PID"
  for i in $(seq 1 120); do kill -0 "$PID" 2>/dev/null || break; sleep 1; done
  kill -0 "$PID" 2>/dev/null && { echo "pid $PID still alive after 120 s"; exit 1; }
  echo "[$(date -Is)] tier-a exited"
fi
for i in $(seq 1 60); do
  ss -ltn 2>/dev/null | grep -q '127.0.0.1:8000' || { echo "[$(date -Is)] port 8000 free"; break; }
  sleep 1
done
ss -ltn | grep -q '127.0.0.1:8000' && { echo "port 8000 still bound"; exit 1; }
echo "[$(date -Is)] tier-b still up: $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/health)"

T0=$(date +%s)
GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 LOG="$LOG" SPEC_CONFIG="$SC" "$R/bench/01/vllm/serve.sh"
for i in $(seq 1 600); do
  [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health 2>/dev/null)" = 200 ] && break
  sleep 1
done
T1=$(date +%s)
[ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health)" = 200 ] || { echo "NOT READY after 600 s, see $LOG"; tail -40 "$LOG"; exit 1; }
echo "[$(date -Is)] /health 200, time to ready ${DUR:=$((T1-T0))} s"
echo "[$(date -Is)] new tier-a pid=$(srv_pid 'unsloth/Qwen3.8-27B-NVFP4')"

VLLM_BASE=http://127.0.0.1:8000 SERVED=tier-a /home/ryan/venvs/vllm/bin/python "$R/bench/01/warmup.py"
echo "[$(date -Is)] warm; tier-b health $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/health)"
echo "TIME_TO_READY=${DUR}"
