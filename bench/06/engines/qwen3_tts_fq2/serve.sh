#!/usr/bin/env bash
# Task 06 Part B: faster-qwen3-tts built LOCALLY from the packaging repo's
# current checkout, on host :8013.
#
#   bash bench/06/engines/qwen3_tts_fq2/serve.sh start|wait|stop|status|logs|exec ...
#
# A copy of bench/05/engines/qwen3_tts_fq/serve.sh with three changes and
# nothing else:
#
#   1. IMAGE is the locally built `faster-qwen3-tts-dgx-spark:local`
#      (bench/06/engines/qwen3_tts_fq2/BUILD.md records the commit, the
#      upstream sha the unpinned clone landed on, and the build wall time),
#      not the published `martinb78/...:latest-streaming` tag, which predates
#      the repo's v6.9 per-request `instruct`.
#   2. The bind sources are bench/06's config directory. `/voices` is still
#      bench/05/ref, read-only: this engine clones from exactly the clip the
#      other five did.
#   3. Nothing else. Same CDI GPU (`--device nvidia.com/gpu=all`), same
#      read-only HF cache at /hf, same HF_HUB_OFFLINE=1 /
#      TRANSFORMERS_OFFLINE=1, same host port 8013, same --max-seq-len 4096
#      (the author's own value for the streaming backend).
#
# The one configuration difference from task 05 is in config/voices.json:
# `"chunk_size": 4`, the value the repo's own changelog used at v2
# ("Reduce latency: CUDA warmup, chunk_size=4, max-seq-len 2048"), against
# the patched server's default of 12.
#
# Env: PORT (8013), IMAGE, NAME, MAX_SEQ_LEN (4096), HF, SNAP, CONFIG_DIR.
#
# CONFIG_DIR (added for the Part C chunk_size addendum, 2026-09-05): the host
# directory bind-mounted at /config. Default `config` -- the Part C directory,
# chunk_size 4 -- so every earlier invocation is unchanged. The addendum runs
# used `config-chunk8` and `config-chunk12`, each a `cp -a` of `config` with
# only `"chunk_size"` changed in voices.json (run_server.py and
# speakers/ref_voice.pt byte-identical; no `seed` key in any of them, so the
# server's derived default 780975343 applies in all three).
set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
B5="$REPO/bench/05"
B6="$REPO/bench/06"
HERE="$B6/engines/qwen3_tts_fq2"

PORT="${PORT:-8013}"
IMAGE="${IMAGE:-faster-qwen3-tts-dgx-spark:local-u026}"
NAME="${NAME:-qwen3-tts-fq2}"
MAX_SEQ_LEN="${MAX_SEQ_LEN:-4096}"
HF="${HF:-/home/ryan/.cache/huggingface}"
SNAP="${SNAP:-hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3}"
CONFIG_DIR="${CONFIG_DIR:-config}"
CFG="$HERE/$CONFIG_DIR"
LOG="$HERE/logs"
mkdir -p "$LOG" "$CFG/speakers"

d() { sg docker -c "$*"; }

case "${1:-start}" in

start)
  if [ ! -d "$HF/$SNAP" ]; then
    echo "ABORT: no model snapshot at $HF/$SNAP" >&2; exit 2
  fi
  d "docker rm -f $NAME" >/dev/null 2>&1
  if [ ! -f "$CFG/voices.json" ]; then
    echo "ABORT: no voices.json in $CFG (CONFIG_DIR=$CONFIG_DIR)" >&2; exit 2
  fi
  echo "[$(date -Is)] starting $NAME from $IMAGE on :$PORT (max-seq-len $MAX_SEQ_LEN, config $CFG, chunk_size $(grep -o '"chunk_size"[^,]*' "$CFG/voices.json" || echo unset))"
  d "docker run -d --name $NAME \
      --device nvidia.com/gpu=all \
      -p 127.0.0.1:$PORT:8000 \
      -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
      -v $HF:/hf:ro \
      -v $B5/ref:/voices:ro \
      -v $CFG:/config:rw \
      $IMAGE \
      python3 /config/run_server.py \
        --model /hf/$SNAP \
        --voices /config/voices.json \
        --port 8000 \
        --max-seq-len $MAX_SEQ_LEN" | tee "$LOG/container-id.txt"
  ;;

wait)
  t0=$(date +%s)
  for i in $(seq 1 900); do
    code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/health" 2>/dev/null)
    if [ "$code" = "200" ]; then
      echo "ready after $(( $(date +%s) - t0 ))s"; exit 0
    fi
    if ! d "docker ps -q -f name=^${NAME}$" | grep -q .; then
      echo "container exited after $(( $(date +%s) - t0 ))s"; exit 3
    fi
    sleep 1
  done
  echo "not ready after $(( $(date +%s) - t0 ))s"; exit 1
  ;;

stop)   d "docker stop -t 30 $NAME"; d "docker rm $NAME" ;;
status) d "docker ps -a -f name=^${NAME}$ --format '{{.Names}} {{.Status}} {{.Image}}'";
        curl -s -o /dev/null -w 'health=%{http_code}\n' "http://127.0.0.1:$PORT/health" ;;
logs)   shift; d "docker logs ${*:---tail 200} $NAME" ;;
exec)   shift; d "docker exec $NAME $*" ;;
*)      sed -n '2,30p' "$0"; exit 2 ;;
esac
