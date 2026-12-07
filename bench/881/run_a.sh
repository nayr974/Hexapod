#!/bin/bash
# 881 arm A: Parakeet v2 as the live second pass runs it (same nemo-speech 0.1.0
# binary, same q8_0 GGUF, same engine flags), offline: docker --network none, binary
# and model read-only, a bench key (not the live yaml), 127.0.0.1:18895. Host strace
# (6.8) inside over the server only; the client (stdlib, uv cpython) in the same
# container, not traced. Clips read-only at /clips; /work the only writable mount.
# Usage: run_a.sh <tag>   env: BENCH_OUT, CLIPS
set -u
TAG=$1; OUT=${BENCH_OUT:?}/$TAG; mkdir -p "$OUT/home"
NS=/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13
M=/home/ryan/build/nemo-speech/models
P2=$M/nvidia/parakeet-tdt-0.6b-v2/c00e38779b028d48624b08ab3d9909952db43901/parakeet-tdt-0.6b-v2.q8_0.gguf
PY=/home/ryan/.local/share/uv/python/cpython-3.12.14-linux-aarch64-gnu
HERE=$(cd "$(dirname "$0")" && pwd)
exec docker run --rm --name "hexapod-881-$TAG" --network none --hostname hexapod-881-bench \
  --gpus all --user 1000:1000 -e HOME=/work/home -e NEMO_SPEECH_MODEL_DIR=$M -w /work/home \
  -v "$NS:$NS:ro" -v "$M:$M:ro" -v "$PY:$PY:ro" -v "$HERE:/bench:ro" -v "${CLIPS:?}:/clips:ro" \
  -v /usr/bin/strace:/usr/bin/strace:ro -v "$OUT:/work" \
  nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04 \
  /bin/sh -c "/usr/bin/strace -f -tt -yy -s 200 -o /work/strace.log -e trace=%network,%file,execve $NS/bin/nemo-speech serve --host 127.0.0.1 --api-key bench881 --port 18895 --no-ui --asr-model $P2 --device cuda:0 --access-log > /work/server.log 2>&1 & $PY/bin/python3.12 -I /bench/arm_a_client.py /clips /work/out.jsonl > /work/client.log 2>&1"
