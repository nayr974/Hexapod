#!/usr/bin/env bash
# Part D run driver: health -> warm both -> 1 Hz sampler -> loadgen (detached)
# -> min-N snapshot -> wait -> server-log grep.
# Usage: bash bench/02/run_part_d.sh NAME DURATION SNAP_AFTER_S [extra loadgen args...]
#   e.g. bash bench/02/run_part_d.sh split-60m 3600 1800 \
#            --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b
set -u
R=/home/ryan/Repos/Hexapod
PY=/home/ryan/venvs/vllm/bin/python
NAME="$1"; DUR="$2"; SNAP="$3"; shift 3
OUT="$R/bench/02/runs/$NAME"
mkdir -p "$OUT"
cd "$R" || exit 1

say() { echo "[$(date -Is)] $*"; }

for p in 8000 8004; do
  c=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$p/health")
  say "health $p = $c"
  [ "$c" = "200" ] || { say "ABORT: port $p not healthy"; exit 2; }
done

say "warmup tier-a"
$PY bench/01/warmup.py > "$OUT/warmup-a.txt" 2>&1; say "warmup-a rc=$?"
say "warmup tier-b"
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b $PY bench/01/warmup.py > "$OUT/warmup-b.txt" 2>&1; say "warmup-b rc=$?"

LOGA=bench/02/logs/vllm-a-simul.log
LOGB=bench/02/logs/vllm-b-final.log
wc -l "$LOGA" "$LOGB" > "$OUT/server-log-lines-before.txt"
LA=$(awk 'NR==1{print $1}' "$OUT/server-log-lines-before.txt")
LB=$(awk 'NR==2{print $1}' "$OUT/server-log-lines-before.txt")

say "starting gpu_sample.sh $((DUR+60)) -> $OUT/gpu.csv"
nohup bash bench/02/gpu_sample.sh $((DUR+60)) "$OUT/gpu.csv" > "$OUT/gpu_sample.log" 2>&1 &
GPID=$!
sleep 1

START_ISO=$(date -Is)
say "starting loadgen (duration $DUR) args: $*"
nohup $PY bench/02/loadgen.py --model tier-a --priority-mode send \
    --duration "$DUR" --out "$OUT" "$@" > "$OUT/loadgen.log" 2>&1 &
LPID=$!
echo "run=$NAME loadgen_pid=$LPID gpu_sample_pid=$GPID driver_start=$START_ISO duration=$DUR extra_args=$*" \
    | tee "$OUT/run-meta.txt"

(
  sleep "$SNAP"
  {
    echo "=== snapshot at minute $((SNAP/60)) of $NAME ==="
    echo "=== date -Is ==="; date -Is
    echo "=== free -h ==="; free -h
    echo "=== nvidia-smi ==="; nvidia-smi
    echo "=== tier-a /metrics (prefix_cache|spec_decode|preempt|num_requests) ==="
    curl -s http://127.0.0.1:8000/metrics | grep -E 'prefix_cache|spec_decode|preempt|num_requests'
    echo "=== tier-b /metrics (prefix_cache|spec_decode|preempt|num_requests) ==="
    curl -s http://127.0.0.1:8004/metrics | grep -E 'prefix_cache|spec_decode|preempt|num_requests'
  } > "$OUT/snapshot-min30.txt" 2>&1
  echo "[$(date -Is)] snapshot written"
) &

wait "$LPID"; RC=$?
say "loadgen exited rc=$RC"
wait "$GPID" 2>/dev/null
say "gpu_sample exited"

{
  echo "# server log growth and error grep for $NAME"
  echo "# before: $LOGA=$LA lines, $LOGB=$LB lines"
  echo "# after:  $(wc -l < "$LOGA") / $(wc -l < "$LOGB")"
  for pair in "$LOGA:$LA:tier-a" "$LOGB:$LB:tier-b"; do
    f=${pair%%:*}; rest=${pair#*:}; n=${rest%%:*}; tag=${rest#*:}
    echo
    echo "== $tag ($f), lines $((n+1))..$(wc -l < "$f") =="
    echo "\$ tail -n +$((n+1)) $f | grep -inE 'error|traceback|out of memory|oom|cuda error|abort|exception|restart|preempt'"
    tail -n +$((n+1)) "$f" | grep -inE 'error|traceback|out of memory|oom|cuda error|abort|exception|restart|preempt' || echo "(no matches)"
  done
} > "$OUT/server-log-watch.txt" 2>&1

echo "END_ISO=$(date -Is)" >> "$OUT/run-meta.txt"
say "done $NAME"
