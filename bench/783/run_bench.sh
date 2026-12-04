#!/bin/sh
# Brief 783 step 2 bench: the candidate unit's argv with the bench's bind
# (127.0.0.1:18404), its own container name, and NO key (loopback only).
exec /usr/bin/docker run --rm --restart no \
    --name tierb-qwen4-bench \
    --gpus all --network host --ipc host \
    --cap-add SYS_NICE --cap-add SYS_PTRACE \
    --ulimit memlock=-1 --ulimit stack=67108864 \
    --memory 60g --memory-swap 60g \
    -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    -e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo \
    -e HF_HOME=/root/.cache/huggingface \
    -v /home/ryan/.cache/huggingface:/root/.cache/huggingface \
    -v /home/ryan/.cache/vllm:/root/.cache/vllm \
    vllm/vllm-openai@sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67 \
    primitive-ai/Qwen4-35B-A3B-NVFP4 \
    --revision 5e97d1942e826550f81f3b22035fa66c219897c4 \
    --trust-remote-code \
    --host 127.0.0.1 --port 18404 \
    --served-model-name tier-b \
    --tensor-parallel-size 1 \
    --enable-prompt-tokens-details \
    --gpu-memory-utilization 0.35 \
    --max-model-len 16384 --max-num-seqs 4 --max-num-batched-tokens 2048 \
    --enable-chunked-prefill \
    --scheduling-policy priority \
    --kv-cache-dtype fp8 \
    --mamba-ssm-cache-dtype float32 \
    --engram-config '{"disk_offload": true}' \
    --limit-mm-per-prompt '{"image":1,"video":0}' \
    --skip-mm-profiling \
    --reasoning-parser qwen4 \
    --enable-auto-tool-choice --tool-call-parser qwen4 "$@"
