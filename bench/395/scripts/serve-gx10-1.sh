#!/bin/bash
# 395 bench engine on gx10-1. Usage: serve-gx10-1.sh <none|dflash5> [extra args]
# 127.0.0.1:18395 only; internal sockets on loopback; gmu 0.30; docker --memory 48g.
SPEC=$1; shift
D=/home/ryan/bench-archive/395
ARGS=(nvidia/Gemma-4-26B-A4B-NVFP4 --revision a19cfe00be84568a6867111c9a68c9c44fdcffe6
  --served-model-name gemma-4-26b-a4b-nvfp4
  --host 127.0.0.1 --port 18395
  --quantization modelopt_fp4
  --enable-prefix-caching --enable-chunked-prefill --async-scheduling
  --enable-auto-tool-choice --tool-call-parser gemma4 --reasoning-parser gemma4
  --max-model-len 262144 --gpu-memory-utilization 0.30
  --max-num-seqs 4 --max-num-batched-tokens 2560
  --kv-cache-dtype fp8 --enable-prompt-tokens-details --scheduling-policy priority
  --mm-processor-cache-gb 0 --load-format safetensors --safetensors-load-strategy lazy
  --distributed-executor-backend mp --tensor-parallel-size 1
  --chat-template /templates/gemma4-google-canonical-2026-07-09.jinja)
if [ "$SPEC" = dflash5 ]; then
  ARGS+=(--speculative-config '{"method":"dflash","model":"z-lab/gemma-4-26B-A4B-it-DFlash","revision":"77d4202772dfe50b2396ec7bac9cfffc7b9e7057","num_speculative_tokens":5}')
fi
ARGS+=("$@")
echo "START $(date -u +%FT%T.%3NZ)"
printf '%q ' docker run -d --name bench395-gemma4 --gpus all --ipc=host --network host --memory 48g --memory-swap 48g -e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo -e HF_HUB_OFFLINE=1 -v $D/hf:/root/.cache/huggingface -v $D/templates:/templates:ro vllm/vllm-openai:v0.33.0 "${ARGS[@]}"; echo
docker run -d --name bench395-gemma4 --gpus all --ipc=host --network host \
  --memory 48g --memory-swap 48g \
  -e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo -e HF_HUB_OFFLINE=1 \
  -v $D/hf:/root/.cache/huggingface -v $D/templates:/templates:ro \
  vllm/vllm-openai:v0.33.0 "${ARGS[@]}"
