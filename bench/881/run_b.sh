#!/bin/bash
# 881 arm B: cohere-transcribe-2.0 in the TTS image (torch 2.14.0+cu130, python 3.12)
# with an overlay of transformers git main + huggingface-hub 2.6.0 + tokenizers 0.23.3
# (no `kernels` package; USE_HUB_KERNELS=NO), all offline switches set, docker
# --network none, weights/overlay/clips read-only, /work the only writable mount,
# host strace (6.8) inside over the whole arm. Usage: run_b.sh <tag>  env: BENCH_OUT, CLIPS, B881
set -u
TAG=$1; OUT=${BENCH_OUT:?}/$TAG; mkdir -p "$OUT/home"
B=${B881:?}
HERE=$(cd "$(dirname "$0")" && pwd)
exec docker run --rm --name "hexapod-881-$TAG" --network none --hostname hexapod-881-bench \
  --gpus all --user 1000:1000 -e HOME=/work/home -w /work/home \
  -e PYTHONPATH=/overlay -e PYTHONNOUSERSITE=1 -e PYTHONDONTWRITEBYTECODE=1 \
  -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 -e HF_HUB_DISABLE_TELEMETRY=1 -e DO_NOT_TRACK=1 \
  -e USE_HUB_KERNELS=NO -e HF_HOME=/work/home/hf \
  -v "$B/weights:/model:ro" -v "$B/overlay:/overlay:ro" -v "$HERE:/bench:ro" -v "${CLIPS:?}:/clips:ro" \
  -v /usr/bin/strace:/usr/bin/strace:ro -v "$OUT:/work" \
  --entrypoint /usr/bin/strace faster-qwen3-tts-dgx-spark:local-u026 \
  -f -tt -yy -s 200 -o /work/strace.log -e trace=%network,%file,execve \
  /opt/venv/bin/python3 /bench/arm_b.py /model /clips /work/out.jsonl
