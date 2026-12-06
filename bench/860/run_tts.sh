#!/bin/bash
# 860 arm "tts": the live TTS image (torch, triton, numba/llvmlite, scipy,
# onnxruntime, tokenizers ...) run as the unit runs it (same image id, model,
# run_server.py, voice_store.py, the unit's switches), on --network none,
# host strace inside (-f). Voices: a COPY of the store in the bench dir (the
# live /config is rw and is not mounted). A bench key. Load: a second
# container on this netns (not straced).
# Usage: run_tts.sh <tag> [seconds]   env: BENCH_OUT
set -u
TAG=$1; SECS=${2:-900}
OUT=${BENCH_OUT:?}/$TAG
mkdir -p "$OUT/home" "$OUT/config"
cp -a /home/ryan/.local/state/hexapod/tts-voices/voices.json /home/ryan/.local/state/hexapod/tts-voices/voice.wav "$OUT/config/"
mkdir -p "$OUT/config/speakers" && cp -a /home/ryan/.local/state/hexapod/tts-voices/speakers/ref_voice.pt "$OUT/config/speakers/"
D=/home/ryan/repos/Hexapod/deploy/tts-qwen3-vc
HERE=$(cd "$(dirname "$0")" && pwd)
docker run -d --rm --name "hexapod-860-$TAG" --network none --hostname hexapod-860-bench \
  --device nvidia.com/gpu=all --user 1000:1000 --entrypoint /usr/bin/strace \
  -e HOME=/tmp -e TTS_API_KEY=bench860 \
  -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 -e HF_HUB_DISABLE_TELEMETRY=1 \
  -e DO_NOT_TRACK=1 -e ORT_DISABLE_TELEMETRY=1 \
  -e TTS_VOICE_ROOT=/config -e TTS_REF_CONTEXT_FRAMES=50 -e TTS_PRECISION=int8 \
  -v /home/ryan/.cache/huggingface:/hf:ro \
  -v "$OUT/config:/voices:ro" -v "$OUT/config:/config:rw" \
  -v "$D/run_server.py:/srv/run_server.py:ro" -v "$D/voice_store.py:/srv/voice_store.py:ro" \
  -v /usr/bin/strace:/usr/bin/strace:ro -v "$OUT:/out" \
  faster-qwen3-tts-dgx-spark:local-u026 \
  -f -tt -yy -s 200 -o /out/strace.log \
    -e trace=connect,sendto,sendmsg,sendmmsg,socket,bind,execve,openat,open,readlink,statx,newfstatat \
    python3 /srv/run_server.py \
      --model /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3 \
      --voices /config/voices.json --port 8000 --max-seq-len 1024
PY=/home/ryan/.local/share/uv/python
VENV=/home/ryan/repos/Hexapod/.venv
docker run --rm --name "hexapod-860-$TAG-load" --network "container:hexapod-860-$TAG" --user 1000:1000 \
  -e BENCH_SECONDS="$SECS" -e PYTHONNOUSERSITE=1 \
  -v "$PY:$PY:ro" -v "$VENV:$VENV:ro" -v "$HERE:/bench:ro" \
  nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04 \
  $VENV/bin/python /bench/http_load.py tts > "$OUT/load.log" 2>&1
docker logs "hexapod-860-$TAG" > "$OUT/server.log" 2>&1
docker stop -t 30 "hexapod-860-$TAG" >/dev/null
