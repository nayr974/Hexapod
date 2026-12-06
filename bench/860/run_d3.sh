#!/bin/bash
# 860 arm "d3": the live llama.cpp build (llama-server, libllama, libllama-common,
# libmtmd, ggml cpu/cuda, cublas) with the unit's own model and flags and its
# switch (LLAMA_ARG_OFFLINE=1, the unit's Environment=), on --network none,
# build/model/CUDA mounted read-only, host strace inside. Bind 127.0.0.1:18920,
# a bench key. Load: a second container on this netns (not straced).
# Usage: run_d3.sh <tag> [seconds]   env: BENCH_OUT
set -u
TAG=$1; SECS=${2:-900}
OUT=${BENCH_OUT:?}/$TAG
mkdir -p "$OUT/home"
LB=/home/ryan/build/llama.cpp-d3/build/bin
MD=/home/ryan/models/d3-flash-ggml
HERE=$(cd "$(dirname "$0")" && pwd)
docker run -d --rm --name "hexapod-860-$TAG" --network none --hostname hexapod-860-bench \
  --gpus all --user 1000:1000 -e HOME=/out/home -w /out/home \
  -e LLAMA_ARG_OFFLINE=1 -e LLAMA_API_KEY=bench860 \
  -e LD_LIBRARY_PATH=/usr/local/cuda/targets/sbsa-linux/lib \
  -v "$LB:$LB:ro" -v "$MD:$MD:ro" -v /usr/local/cuda-13.0:/usr/local/cuda:ro \
  -v /lib/aarch64-linux-gnu/libgomp.so.1:/lib/aarch64-linux-gnu/libgomp.so.1:ro \
  -v /usr/bin/strace:/usr/bin/strace:ro -v "$OUT:/out" \
  nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04 \
  /usr/bin/strace -f -tt -yy -s 200 -o /out/strace.log \
    -e trace=connect,sendto,sendmsg,sendmmsg,socket,bind,execve,openat,open,readlink,statx,newfstatat \
    $LB/llama-server --model $MD/vllm-d3-flash-Q8_0.gguf --alias decision-d3-flash \
      --host 127.0.0.1 --port 18920 --ctx-size 4096 --batch-size 4096 --ubatch-size 4096 \
      --parallel 1 --flash-attn on --n-gpu-layers 99 --no-webui --log-prefix --log-timestamps
PY=/home/ryan/.local/share/uv/python
VENV=/home/ryan/repos/Hexapod/.venv
docker run --rm --name "hexapod-860-$TAG-load" --network "container:hexapod-860-$TAG" --user 1000:1000 \
  -e BENCH_SECONDS="$SECS" -e PYTHONNOUSERSITE=1 \
  -v "$PY:$PY:ro" -v "$VENV:$VENV:ro" -v "$HERE:/bench:ro" \
  nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04 \
  $VENV/bin/python /bench/http_load.py d3 > "$OUT/load.log" 2>&1
docker logs "hexapod-860-$TAG" > "$OUT/server.log" 2>&1
docker stop -t 15 "hexapod-860-$TAG" >/dev/null
