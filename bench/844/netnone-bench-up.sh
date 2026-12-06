#!/bin/bash
set -euo pipefail
docker run -d --rm --restart no --name tierb-bench-844 \
    --gpus all --network none --ipc host \
    --cap-add SYS_NICE \
    --ulimit memlock=-1 --ulimit stack=67108864 \
    --memory 60g --memory-swap 60g \
    -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    -e VLLM_NO_USAGE_STATS=1 -e DO_NOT_TRACK=1 \
    -e HF_HOME=/root/.cache/huggingface \
    -v /home/ryan/.cache/huggingface:/root/.cache/huggingface \
    -v /home/ryan/.cache/vllm:/root/.cache/vllm \
    vllm/vllm-openai:qwen38-flash-next \
    unsloth/Qwen3.6-35B-A3B-NVFP4 \
    --host 127.0.0.1 --port 8004 --served-model-name tier-b \
    --revision 739af1e7aac320af1682ed1e0cce369af4c5265d \
    --tensor-parallel-size 1 --enable-prompt-tokens-details \
    --gpu-memory-utilization 0.35 --max-model-len 16384 --max-num-seqs 4 \
    --max-num-batched-tokens 2048 --enable-chunked-prefill --scheduling-policy priority \
    --kv-cache-dtype fp8 --mamba-ssm-cache-dtype bfloat16 \
    --limit-mm-per-prompt '{"image":1,"video":0}' --skip-mm-profiling \
    --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder
