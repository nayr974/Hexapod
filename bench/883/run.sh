#!/bin/bash
# 883: cohere-transcribe-2.0 @48365bd7 served by deploy/gx10-2/cohere-asr/serve.py in
# its own container, measured THROUGH HTTP on loopback inside it. 881's recipe:
# TTS image 85d459f30d60 (torch 2.14.0+cu130, python 3.12) + overlay transformers
# git main 4d3c8dcf / huggingface-hub 2.6.0 / tokenizers 0.23.3, no `kernels`;
# docker --network none; offline flags; weights, overlay, code and clips read-only,
# /work the only writable mount; host strace (6.8) over the whole container.
# Usage: run.sh <tag>   env: BENCH_OUT, CLIPS, B883
set -u
TAG=$1; OUT=${BENCH_OUT:?}/$TAG; mkdir -p "$OUT/home"
B=${B883:?}
HERE=$(cd "$(dirname "$0")" && pwd)
SRV=$(cd "$HERE/../../deploy/gx10-2/cohere-asr" && pwd)
exec docker run --rm --name "hexapod-883-$TAG" --network none --hostname hexapod-883-bench \
  --gpus all --user 1000:1000 -e HOME=/work/home -w /work/home \
  -e BENCH_T0="$(date +%s.%N)" \
  -e PYTHONPATH=/overlay -e PYTHONNOUSERSITE=1 -e PYTHONDONTWRITEBYTECODE=1 \
  -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 -e HF_HUB_DISABLE_TELEMETRY=1 -e DO_NOT_TRACK=1 \
  -e USE_HUB_KERNELS=NO -e HF_HOME=/work/home/hf \
  -v "$B/weights:/model:ro" -v "$B/overlay:/overlay:ro" -v "$HERE:/bench:ro" -v "$SRV:/srv:ro" \
  -v "${CLIPS:?}:/clips:ro" -v /usr/bin/strace:/usr/bin/strace:ro -v "$OUT:/work" \
  --entrypoint /usr/bin/strace faster-qwen3-tts-dgx-spark:local-u026 \
  -f -tt -yy -s 200 -o /work/strace.log -e trace=%network,%file,execve \
  /opt/venv/bin/python3 -I /bench/launch.py /srv/serve.py /model /clips /work
