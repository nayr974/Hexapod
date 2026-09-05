#!/usr/bin/env bash
# Task 04 Part D: the contention measurement.
#
#   bash bench/04/runs/partD/run_part_d.sh <engine>
#
# For one engine, back to back:
#   1. with-stt : the STT harness feeding the manifest in a loop, and, after
#                 its first 5 utterances, the task 03 r6 load for 600 s.
#   2. 60 s idle
#   3. no-stt   : the same 600 s load, nothing else running.
# bench/04/gpu_sample.sh at 1 Hz covers each arm; box state is recorded on
# both sides of each arm. Neither vLLM tier is touched.
set -u
REPO=/home/ryan/Repos/Hexapod
cd "$REPO" || exit 1
E="${1:?usage: run_part_d.sh <engine> [label]}"
LABEL="${2:-$E}"
BASE="$REPO/bench/04/runs/partD/$LABEL"
PY_LOAD=/home/ryan/venvs/vllm/bin/python
PY_STT=python3
MANIFEST=$REPO/bench/04/corpus/manifest.tsv
DUR=600

LOADARGS=( "$PY_LOAD" bench/03/loadgen.py --model tier-a
  --route ambient=a --route scene=a --route floor=b
  --interactive-tail-tokens 500 --align-prefix 1600 --priority-mode send
  --duration "$DUR" --floor-deadline 30
  --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b )

case "$E" in
  parakeet_stream)
    export PARAKEET_LIB=/home/ryan/build/parakeet.cpp/build/libparakeet.so
    export PARAKEET_MODEL=/home/ryan/build/parakeet-models/nemotron-3.5-asr-streaming-0.6b-f16.gguf
    export PARAKEET_DEVICE=CUDA0
    export PARAKEET_LANG=en-US ;;
  nemo_speech_stream) : ;;   # adapter defaults, exactly as Part C ran it
  *) echo "unknown engine $E" >&2; exit 2 ;;
esac

say() { echo "[$(date -Is)] $*"; }

box() {  # box <file> <label>
  { echo "=== $2 $(date -Is) ==="
    echo "-- free -h --"; free -h
    echo "-- /health --"
    for p in 8000 8004; do
      echo "  :$p -> $(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:$p/health)"
    done
    echo "-- tier pids --"; ps -p 2167803,1176880 -o pid,etime --no-headers
    echo "-- nvidia-smi compute-apps --"
    nvidia-smi --query-compute-apps=pid,used_memory --format=csv
    echo "-- nvidia-smi head --"; nvidia-smi 2>&1 | head -12
    echo "-- env --"; env | grep -E '^(PARAKEET|NEMO_SPEECH)_' | sort
  } > "$1" 2>&1
}

health_ok() {
  local a b
  a=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8000/health)
  b=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8004/health)
  echo "health A=$a B=$b"
  [ "$a" = 200 ] && [ "$b" = 200 ]
}

# ------------------------------------------------------------- arm 1: with-stt
W="$BASE/with-stt"
mkdir -p "$W"
say "=== ARM with-stt, engine=$E ==="
health_ok || { say "ABORT: health"; exit 9; }
box "$W/box-before.txt" "box-before with-stt"

say "sampler 1 Hz -> $W/gpu.csv"
nohup bash "$REPO/bench/04/gpu_sample.sh" 1500 "$W/gpu.csv" > "$W/gpu_sample.log" 2>&1 &
GPID=$!
sleep 1

# the STT loop: one stream_feed pass after another until STOP appears.
STOP="$W/STOP"
rm -f "$STOP"
cat > "$W/stt_loop.sh" <<'LOOP'
#!/usr/bin/env bash
set -u
W="$1"; E="$2"; PY="$3"; MANIFEST="$4"; REPO="$5"
n=0
while [ ! -f "$W/STOP" ]; do
  n=$((n+1))
  if [ "$n" = 1 ]; then d="$W/stt"; else d="$W/stt-$n"; fi
  mkdir -p "$d"
  echo "[$(date -Is)] stt pass $n -> $d" >> "$W/stt_loop.log"
  "$PY" "$REPO/bench/04/stream_feed.py" --engine "$E" \
      --manifest "$MANIFEST" --gap 1.0 --out "$d" \
      > "$d/stream_feed.log" 2>&1
  echo "[$(date -Is)] stt pass $n exited rc=$?" >> "$W/stt_loop.log"
  [ -f "$W/STOP" ] && break
  sleep 1
done
echo "[$(date -Is)] stt loop done after $n pass(es)" >> "$W/stt_loop.log"
LOOP
chmod +x "$W/stt_loop.sh"

start_stt() {
  nohup bash "$W/stt_loop.sh" "$W" "$E" "$PY_STT" "$MANIFEST" "$REPO" \
      > "$W/stt_loop.nohup" 2>&1 &
  SLPID=$!
  say "stt loop pid $SLPID"
}

# wait for the loop's first pass to reach 5 utterances; 180 s cap
wait_five() {
  local t0 n
  t0=$(date +%s)
  while :; do
    n=$(wc -l < "$W/stt/utterances.jsonl" 2>/dev/null || echo 0)
    [ "${n:-0}" -ge 5 ] && { say "stt reached $n utterances"; return 0; }
    if ! kill -0 "$SLPID" 2>/dev/null; then say "stt loop died"; return 1; fi
    [ $(( $(date +%s) - t0 )) -gt 180 ] && { say "stt did not reach 5 utterances in 180 s"; return 1; }
    sleep 2
  done
}

start_stt
if ! wait_five; then
  say "STT start FAILED -- capturing and retrying once"
  cp -a "$W/stt" "$W/stt-failed-attempt1" 2>/dev/null
  touch "$STOP"; sleep 2
  pkill -P "$SLPID" 2>/dev/null; kill "$SLPID" 2>/dev/null
  pkill -f "stream_feed.py --engine $E" 2>/dev/null
  sleep 20
  rm -f "$STOP"; rm -rf "$W/stt"
  { echo "=== retry $(date -Is) ==="; } >> "$W/stt_retry.txt"
  nvidia-smi --query-compute-apps=pid,used_memory --format=csv >> "$W/stt_retry.txt"
  free -h >> "$W/stt_retry.txt"
  start_stt
  if ! wait_five; then
    say "STT start FAILED TWICE -- aborting with-stt arm"
    touch "$STOP"; kill "$GPID" 2>/dev/null
    exit 8
  fi
fi

STT_T0=$(date -Is)
say "starting load (600 s) -> $W/load"
mkdir -p "$W/load"
LOAD_T0=$(date -Is); LOAD_T0_EPOCH=$(date +%s)
"${LOADARGS[@]}" --out "$W/load" > "$W/load/loadgen.log" 2>&1
LRC=$?
LOAD_T1=$(date -Is); LOAD_T1_EPOCH=$(date +%s)
say "load rc=$LRC, $((LOAD_T1_EPOCH-LOAD_T0_EPOCH)) s"

say "stopping stt loop"
touch "$STOP"
pkill -f "stream_feed.py --engine $E" 2>/dev/null
sleep 3
kill "$SLPID" 2>/dev/null
pkill -f "stt_loop.sh" 2>/dev/null
sleep 2
STT_T1=$(date -Is)

kill "$GPID" 2>/dev/null; wait "$GPID" 2>/dev/null
box "$W/box-after.txt" "box-after with-stt"
{ echo "engine=$E arm=with-stt"
  echo "stt_started=$STT_T0"
  echo "stt_stopped=$STT_T1"
  echo "load_started=$LOAD_T0"
  echo "load_ended=$LOAD_T1"
  echo "load_rc=$LRC"
  echo "load_wall_s=$((LOAD_T1_EPOCH-LOAD_T0_EPOCH))"
} > "$W/times.txt"
say "with-stt arm done"

# ------------------------------------------------------------- 60 s idle
say "60 s idle"
sleep 60

# ------------------------------------------------------------- arm 2: no-stt
N="$BASE/no-stt"
mkdir -p "$N"
say "=== ARM no-stt, engine=$E ==="
if pgrep -f "stream_feed.py" > /dev/null; then
  say "WARNING: a stream_feed is still alive"; pgrep -af "stream_feed.py"
fi
health_ok || { say "ABORT: health"; exit 9; }
box "$N/box-before.txt" "box-before no-stt"
nohup bash "$REPO/bench/04/gpu_sample.sh" 900 "$N/gpu.csv" > "$N/gpu_sample.log" 2>&1 &
GPID2=$!
sleep 1
mkdir -p "$N/load"
L2_T0=$(date -Is); L2_E0=$(date +%s)
"${LOADARGS[@]}" --out "$N/load" > "$N/load/loadgen.log" 2>&1
LRC2=$?
L2_T1=$(date -Is); L2_E1=$(date +%s)
say "load rc=$LRC2, $((L2_E1-L2_E0)) s"
kill "$GPID2" 2>/dev/null; wait "$GPID2" 2>/dev/null
box "$N/box-after.txt" "box-after no-stt"
{ echo "engine=$E arm=no-stt"
  echo "load_started=$L2_T0"
  echo "load_ended=$L2_T1"
  echo "load_rc=$LRC2"
  echo "load_wall_s=$((L2_E1-L2_E0))"
} > "$N/times.txt"
say "no-stt arm done"
say "=== ENGINE $E COMPLETE ==="
