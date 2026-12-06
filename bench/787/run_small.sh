#!/bin/sh
# 787 Part 3: one small VLM on gx10-2 BESIDE the live units, loopback only, no key.
# $1 = local model dir under /home/ryan/models/bench787 (read-only mount).
# Image: vllm/vllm-openai:v0.28.0 (already on the box). 0.08 of the GPU's memory
# (~9.7 GiB on GB10), 8192 context, one image per prompt (the gist's read).
exec /usr/bin/docker run --rm --restart no \
    --name small-vlm-bench787 \
    --gpus all --network host --ipc host \
    --memory 16g --memory-swap 16g \
    -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    -e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo \
    -v "/home/ryan/models/bench787/$1":/model:ro \
    sha256:61fc8a896b0a4fbbbdc063bc4b0dbc25ce98e02b5050c24aeb7830ac02039b14 \
    /model \
    --host 127.0.0.1 --port 18420 \
    --served-model-name small \
    --gpu-memory-utilization 0.08 \
    --max-model-len 8192 --max-num-seqs 2 \
    --scheduling-policy priority \
    --limit-mm-per-prompt '{"image":1,"video":0}'
