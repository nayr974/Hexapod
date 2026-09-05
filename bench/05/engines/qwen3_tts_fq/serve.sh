#!/usr/bin/env bash
# Task 05, fifth engine: faster-qwen3-tts (mARTin-B78 GB10 image) on host :8013.
#
#   bash bench/05/engines/qwen3_tts_fq/serve.sh start|stop|status|logs|exec ...
#
# Everything the container needs is a bind mount; nothing is baked and nothing
# is downloaded at start (bench/05/scoping.md §"Fifth engine" F.4):
#
#   /hf      ro  the whole HF hub cache, so the snapshot's relative symlinks
#                (`model.safetensors -> ../../blobs/...`) resolve inside it
#   /models/Qwen3-TTS   -> not used; --model points into /hf directly
#   /voices  ro  bench/05/ref, so voices.json's ref_audio=/voices/voice.wav
#                is Ryan's clip unchanged
#   /config  rw  this directory's config/: run_server.py (verbatim from the
#                repo, sha256 in BUILD.md), voices.json, speakers/ for the
#                cached .pt speaker embedding the server writes itself
#
# GPU comes in over CDI (`--device nvidia.com/gpu=all`), which bench/02
# established works on this box without sudo and without
# `nvidia-ctk runtime configure`. No --runtime nvidia, deliberately.
#
# Env: PORT (8013), TAG (latest-streaming), MAX_SEQ_LEN (4096, the author's
# value for the streaming backend), NAME, IMAGE.
set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
B5="$REPO/bench/05"
HERE="$B5/engines/qwen3_tts_fq"

PORT="${PORT:-8013}"
TAG="${TAG:-latest-streaming}"
IMAGE="${IMAGE:-martinb78/faster-qwen3-tts-dgx-spark:$TAG}"
NAME="${NAME:-qwen3-tts-fq}"
MAX_SEQ_LEN="${MAX_SEQ_LEN:-4096}"
HF="${HF:-/home/ryan/.cache/huggingface}"
SNAP="${SNAP:-hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3}"
LOG="$HERE/logs"
mkdir -p "$LOG" "$HERE/config/speakers"

d() { sg docker -c "$*"; }

case "${1:-start}" in

start)
  if [ ! -d "$HF/$SNAP" ]; then
    echo "ABORT: no model snapshot at $HF/$SNAP" >&2; exit 2
  fi
  d "docker rm -f $NAME" >/dev/null 2>&1
  echo "[$(date -Is)] starting $NAME from $IMAGE on :$PORT (max-seq-len $MAX_SEQ_LEN)"
  d "docker run -d --name $NAME \
      --device nvidia.com/gpu=all \
      -p 127.0.0.1:$PORT:8000 \
      -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
      -v $HF:/hf:ro \
      -v $B5/ref:/voices:ro \
      -v $HERE/config:/config:rw \
      $IMAGE \
      python3 /config/run_server.py \
        --model /hf/$SNAP \
        --voices /config/voices.json \
        --port 8000 \
        --max-seq-len $MAX_SEQ_LEN" | tee "$LOG/container-id.txt"
  ;;

wait)
  # poll /health until 200, printing elapsed seconds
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
