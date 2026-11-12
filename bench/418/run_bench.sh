#!/bin/bash
# Brief 418: the bench container. Started detached by:
#   systemd-run --user --unit=bench418-r2t2 --collect -p WorkingDirectory=/home/ryan/bench-archive/418 \
#     -p RuntimeMaxSec=660 /home/ryan/build/wt-418/bench/418/run_bench.sh <gpu_util>
# --network none: no listener at all (stricter than 127.0.0.1); no turn goes to any session.
# --memory 24g: a host-side cap on the container's cgroup, under the computed headroom.
set -u
UTIL="$1"
mkdir -p /home/ryan/bench-archive/418/out /home/ryan/bench-archive/418/home /home/ryan/bench-archive/418/vllm-cache
exec /usr/bin/docker run --rm --name bench418-r2t2 \
  --gpus all --network none --shm-size 4g \
  --memory 24g --memory-swap 24g \
  -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 -e DO_NOT_TRACK=1 \
  -e HOME=/w/home -e VLLM_CACHE_ROOT=/w/vllm-cache -e VLLM_ENABLE_V1_MULTIPROCESSING=0 \
  -e BENCH_GPU_UTIL="$UTIL" -e BENCH_BUDGET_S=600 -e BENCH_WARM_CLIP=20261112T010646.494Z_reachy.wav \
  -v /home/ryan/bench-archive/418:/w \
  -v /home/ryan/bench-archive/418/clips:/clips:ro \
  -v /home/ryan/build/wt-418/bench/418:/b:ro \
  --entrypoint python3 vllm/vllm-openai:v0.33.0 -I /b/r2t2_bench.py
