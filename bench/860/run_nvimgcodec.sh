#!/bin/bash
# 875 arm "nvimgcodec": nvidia-nvimgcodec 0.9.0.20 as perception-tick calls it.
# 857/860's method: docker run --network none (lo only), the site-packages
# copied read-only from gx10-1's ~/.cache/uv/archive-v0/x3QYJVr98DZPAVuY
# (nvidia/nvimgcodec + its dist-info, numpy; sha256 equal both boxes), uv
# cpython 3.12.14 and /usr/local/cuda-13.0 read-only, GPU, host strace (6.8)
# inside, a writable work dir at /work (the only rw mount).
# Usage: run_nvimgcodec.sh <tag> [seconds]   env: BENCH_OUT, SP
set -u
TAG=$1; SECS=${2:-900}
OUT=${BENCH_OUT:?}/$TAG
mkdir -p "$OUT/home"
PY=/home/ryan/.local/share/uv/python
HERE=$(cd "$(dirname "$0")" && pwd)
SPD=${SP:?}
exec docker run --rm --name "hexapod-875-$TAG" --network none --hostname hexapod-875-bench \
  --gpus all --user 1000:1000 -e HOME=/work/home -e BENCH_SECONDS="$SECS" \
  -e PYTHONPATH=/sp -e PYTHONNOUSERSITE=1 -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PY:$PY:ro" -v "$SPD:/sp:ro" -v "$HERE:/bench:ro" \
  -v /usr/local/cuda-13.0:/usr/local/cuda-13.0:ro \
  -v /usr/bin/strace:/usr/bin/strace:ro -v "$OUT:/work" \
  nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04 \
  /usr/bin/strace -f -tt -yy -s 200 -o /work/strace.log \
    -e trace=%network,%file,execve,write \
    $PY/cpython-3.12.14-linux-aarch64-gnu/bin/python3.12 /bench/nvimgcodec_bench.py /bench/warmup_jpeg.b64
