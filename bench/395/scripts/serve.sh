#!/bin/bash
# Start the bench engine for brief 395. Usage: serve.sh <quant> <spec:none|dflash5> [extra args...]
# Host networking bound to 127.0.0.1 only, internal sockets on loopback
# (VLLM_HOST_IP, GLOO_SOCKET_IFNAME: checklist item 3). Memory capped twice (22 GiB total, planning 2026-11-07):
# --gpu-memory-utilization GMU (default 0.16 of 121.6 GiB) and docker --memory 22g.
QUANT=$1; SPEC=$2; shift 2
ARGS=(bg-digitalservices/Gemma-4-26B-A4B-it-NVFP4A16
  --revision 92b6b7a332bd27e2356321b13473daaa494c5c26
  --served-model-name gemma-4-26b-a4b-it-nvfp4a16
  --host 127.0.0.1 --port 18395
  --quantization "$QUANT"
  --enable-prefix-caching --enable-chunked-prefill --async-scheduling
  --enable-auto-tool-choice --tool-call-parser gemma4 --reasoning-parser gemma4
  --max-model-len "${MML:-262144}"
  --gpu-memory-utilization "${GMU:-0.16}"
  --max-num-seqs "${MNS:-4}" --max-num-batched-tokens "${MNBT:-2560}"
  --kv-cache-dtype fp8
  --enable-prompt-tokens-details
  --scheduling-policy priority
  --mm-processor-cache-gb 0
  --load-format safetensors --safetensors-load-strategy lazy
  --distributed-executor-backend mp
  --tensor-parallel-size 1 --chat-template /templates/gemma4-google-canonical-2026-07-09.jinja)
if [ "$SPEC" = dflash5 ]; then
  ARGS+=(--speculative-config '{"method":"dflash","model":"z-lab/gemma-4-26B-A4B-it-DFlash","revision":"77d4202772dfe50b2396ec7bac9cfffc7b9e7057","num_speculative_tokens":5}')
fi
ARGS+=("$@")
echo "START $(date -u +%FT%T.%3NZ)"
printf '%q ' docker run -d --name bench395-gemma4 --gpus all --ipc=host --network host \
  --memory 22g --memory-swap 22g \
  -e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo -e HF_HUB_OFFLINE=1 \
  -v /home/ryan/.cache/huggingface:/root/.cache/huggingface -v /home/ryan/build/wt-395/bench/395/templates:/templates:ro $EXTRA_MOUNTS \
  vllm/vllm-openai:v0.33.0 "${ARGS[@]}"; echo
docker run -d --name bench395-gemma4 --gpus all --ipc=host --network host \
  --memory 22g --memory-swap 22g \
  -e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo -e HF_HUB_OFFLINE=1 \
  -v /home/ryan/.cache/huggingface:/root/.cache/huggingface -v /home/ryan/build/wt-395/bench/395/templates:/templates:ro $EXTRA_MOUNTS \
  vllm/vllm-openai:v0.33.0 "${ARGS[@]}"
