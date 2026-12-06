#!/bin/bash
# 860 arm "venv": numpy/OpenBLAS, tokenizers, sqlite_vec, OpenCV, TensorRT.
# 857's method: docker run --network none (lo only), live venv + uv python
# mounted read-only, perception's `uv run --with` overlay (copied read-only
# from gx10-1's ~/.cache/uv/archive-v0/x3QYJVr98DZPAVuY) first on the path as
# the live perception-tick has it, host strace (libc) inside, GPU for TensorRT.
# Usage: run_venv.sh <tag> [seconds]   env: BENCH_OUT, OVERLAY, PLAN
set -u
TAG=$1; SECS=${2:-900}
OUT=${BENCH_OUT:?}/$TAG
mkdir -p "$OUT/home"
PY=/home/ryan/.local/share/uv/python
VENV=/home/ryan/repos/Hexapod/.venv
MODELS=/home/ryan/.cache/huggingface/hub/models--BAAI--bge-small-en-v1.5
SNAP=$MODELS/snapshots/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(cd "$HERE/../.." && pwd)/perception/src
OVL=${OVERLAY:?}
SP=$OVL/lib/python3.12/site-packages:$VENV/lib/python3.12/site-packages:/src
exec docker run --rm --name "hexapod-860-$TAG" --network none --hostname hexapod-860-bench \
  --gpus all --user 1000:1000 -e HOME=/out/home -e BENCH_SECONDS="$SECS" \
  -e PYTHONPATH="$SP" -e PYTHONNOUSERSITE=1 -e ORT_DISABLE_TELEMETRY=1 \
  -v "$PY:$PY:ro" -v "$VENV:$VENV:ro" -v "$OVL:$OVL:ro" -v "$MODELS:$MODELS:ro" \
  -v "$PLAN:/plan/model.plan:ro" -v "$SRC:/src:ro" -v "$HERE:/bench:ro" \
  -v /usr/local/cuda-13.0:/usr/local/cuda-13.0:ro \
  -v /usr/bin/strace:/usr/bin/strace:ro -v "$OUT:/out" \
  nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04 \
  /usr/bin/strace -f -tt -yy -s 200 -o /out/strace.log \
    -e trace=connect,sendto,sendmsg,sendmmsg,socket,bind,execve,openat,open,readlink,statx,newfstatat \
    $PY/cpython-3.12-linux-aarch64-gnu/bin/python3.12 /bench/venv_bench.py /plan/model.plan "$SNAP/tokenizer.json"
