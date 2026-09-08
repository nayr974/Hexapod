#!/usr/bin/env bash
#
# GLM-5.3-Flash + DFlash2 speculative decoding, TP2 on 2x DGX Spark (GB10/SM121).
# This is the configuration behind the README's 46.9 tok/s figure.
#
# Prerequisites (see README Quickstart):
#   1. docker pull ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2  (public image; pull on BOTH nodes)
#   2. weights at $MODEL_HOST_PATH on BOTH nodes
#   3. drafter (2.2 GB) at /var/tmp/models/GLM-5.3-Flash-DFlash2 on BOTH nodes
#   4. cp docker/sparse_attn_indexer_kpool_sm121.py $HOME/patches/sparse_attn_indexer_kpool.py
#      on BOTH nodes -- the SM121 top-k fix. Without it the engine dies on any
#      decode past ~24K context (docs/SM121-CRASH-FORENSICS-2026-08-27.md).
#
# Usage: ./launch-glm53-vllm-tp2-dflash2.sh <0|1>   -- worker (1) FIRST, then head (0)
set -euo pipefail

# GLM-5.3-Flash-NVFP4 on Reddie (head, rank 0) + Spark4 (worker, rank 1), vLLM TP2 over the fabric.
# Official day-0 image (vLLM has glm5_next; SGLang support for this NVFP4 quant is still in-flight).
# Day-1: NO speculative decode. MTP phase-2 after base is stable (image has Glm5NextMTPModel).
# Run worker FIRST: Spark4 rank 1, wait ~20s, then Reddie rank 0.
NODE_RANK="${1:?usage: launch-glm53-vllm-tp2.sh <0|1>}"
[[ "$NODE_RANK" == "0" || "$NODE_RANK" == "1" ]] || { echo "rank must be 0 or 1" >&2; exit 2; }

IMAGE="ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2"
NAME="vllm_glm53"
# Checkpoint. The README's documented default is RedHatAI/GLM-5.3-Flash-NVFP4
# (compressed-tensors) because the ModelOpt builds emit intermittent corrupted token IDs
# -- vLLM #54150, measured 4/9/8 U+FFFD on a Hangul probe vs 0/0/0 for RedHatAI. The
# launchers previously hardcoded the ModelOpt path, so the shipped default did not match
# the documented one. Override with MODEL_HOST_PATH=... for the legacy/abliterated builds.
MODEL_HOST_PATH="${MODEL_HOST_PATH:-/var/tmp/glm-5.3-flash-nvfp4}"   # HEXAPOD: the shipped default is not the README's path
MODEL_PATH="/models/glm-5.3-flash-nvfp4"

# Guard: fail loudly if the resolved checkpoint is a ModelOpt build, unless the operator
# opted in. This is the mismatch that shipped for weeks -- the corruption is nearly
# invisible in English prose and only bites inside tool-call blocks, so it will not
# announce itself at boot.
if [ -f "$MODEL_HOST_PATH/config.json" ] && [ "${ALLOW_MODELOPT:-0}" != "1" ]; then
  _q=$(python3 -c "import json;print(json.load(open('$MODEL_HOST_PATH/config.json')).get('quantization_config',{}).get('quant_method',''))" 2>/dev/null || echo "")
  if [ "$_q" = "modelopt" ]; then
    echo "REFUSING: $MODEL_HOST_PATH is a ModelOpt build (quant_method=modelopt)." >&2
    echo "  ModelOpt NVFP4 emits intermittent corrupted token IDs (vLLM #54150)." >&2
    echo "  Use RedHatAI/GLM-5.3-Flash-NVFP4, or set ALLOW_MODELOPT=1 to override." >&2
    exit 5
  fi
fi

CACHE_HOST_PATH="/var/tmp/glm53-vllm-cache"
HEAD_IP="192.168.200.2"                    # HEXAPOD: was 192.168.192.2
MPORT="29521"
PORT="8000"

case "$NODE_RANK" in
  0) HOST_IP=192.168.200.2; HEADLESS="" ;;            # HEXAPOD: gx10-2, the head
  1) HOST_IP=192.168.200.1; HEADLESS="--headless" ;;  # HEXAPOD: gx10-1, was .4
esac

test -f "$MODEL_HOST_PATH/config.json"
mkdir -p "$CACHE_HOST_PATH"
docker rm -f "$NAME" 2>/dev/null || true

# HEXAPOD (attempt 2, 2026-09-08): --kv-cache-memory 6442450944 -> 4445864591
#   6.0 GiB -> 4.14 GiB. Attempt 1 allocated the 6.0 GiB pool cleanly and then
#   starved both boxes inside FlashInfer autotuning -- MemFree under 1 GiB for
#   twenty minutes, GPU idle, 16 GiB of swap untouched, until the power button.
#   docs/GB10-KV-MEMORY-LADDER.md measures this exact ladder on the authors'
#   own pair: 4.14 GiB / 507,041 tokens WORKS 3 of 3; 5.5 GiB, 6.5 GiB and
#   7.5 GiB died in 5 of 5 attempts at or above 5.5. Our 6.0 GiB was inside
#   that band.
#   docs/OPEN-PROBLEMS.md:127-136 is why the flag next to it does not save us:
#   with --kv-cache-memory set, vLLM still profiles but never subtracts the
#   measured peak and --gpu-memory-utilization is IGNORED ENTIRELY, so the pool
#   is taken verbatim with no host headroom. The authors reproduced that "at
#   12 GiB (which locked the node)", which is attempt 1's outcome in their
#   words.
#   The ladder's rule 1: "Take vLLM's suggested --kv-cache-memory verbatim.
#   Every larger value we tried died." We have never seen that suggestion,
#   because pinning suppresses it; if this boot prints one, it is recorded
#   verbatim and it is the number attempt 3 uses.
#
# HEXAPOD changes to the docker run body, all of them in the NCCL block:
#   NCCL_IB_HCA      both HCAs -- the one QSFP cage is two virtual NICs
#   NCCL_IB_GID_INDEX  REMOVED, not set to anything. Index 3 is the IPv4 RoCE
#                    v2 GID on gx10-2 and an IPv6 link-local one on gx10-1, so
#                    no pinned value is correct at both ends; a wrong one hangs
#                    the TP handshake silently.
#   NCCL_IB_ADDR_RANGE  192.168.200.0/22, covering both /30s
#   NCCL_IB_MERGE_NICS  1, the +64% busbw setting
# The *_SOCKET_IFNAME names are unchanged: gx10-1 re-read its own and they
# match gx10-2's exactly.
# HEXAPOD (attempt 3, 2026-09-08 ~07:05Z, Ryan: "I want GLM running"):
#   (1) loader: this v11 launcher carries no --load-format instanttensor (default loader already);
#       the recipe's "disable instanttensor" fix (OPEN-PROBLEMS.md:80-82, README.md:343-345) is its v9 lane.
#       Nothing removed.
#   (2) MTP head dropped from the load on both boxes by excluding model_mtp.safetensors from
#       MODEL_HOST_PATH/model.safetensors.index.json (copy kept as .with-mtp); the main model's
#       load_weights skips spec-decode-layer weights (image: vllm/models/glm5next/nvidia/model.py:813-815)
#       and DFlash2 is the drafter, so the 7.6 GB shard was read and discarded. Ladder lists the drop as
#       untested/future (GB10-KV-MEMORY-LADDER.md:50-52). See bench/24/gx10-1/11-attempt3-index.txt.
#   (3) watchdog on wall clock, 180 s of MemFree < 2 GiB, GPU not required (bench/24/<box>/watchdog.sh).
#   (4) --kv-cache-memory 4445864591 -> 3221225472 (3.0 GiB) at the planning session's word ~07:15Z: the two named
#       fixes were inert here (no instanttensor present; the MTP exclusion spares a 7.6 GB read, not resident memory),
#       attempt 2's head starved at 0.67 GiB MemFree during API-server setup, and the ladder's "take the suggested
#       value" cannot be read under a pin; 3.0 GiB is the recipe's own documented shipping pin
#       (DFLASH2-SPECULATIVE-DECODING.md:133, BENCH-C1-C6-DFLASH2.md:4) and still holds one full 262k context.
docker run --gpus all -d \
  --name "$NAME" --restart no \
  --network host --ipc host --shm-size 32g \
  --ulimit memlock=-1:-1 --cap-add IPC_LOCK \
  --device /dev/infiniband:/dev/infiniband \
  -v "$MODEL_HOST_PATH:$MODEL_PATH:ro" \
  -v "$CACHE_HOST_PATH:/cache" \
  -e VLLM_HOST_IP=$HOST_IP \
  -e HF_HOME=/cache/huggingface \
  -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
  -e VLLM_ENGINE_READY_TIMEOUT_S=3600 \
  -e PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
  -e TORCH_CUDA_ARCH_LIST=12.1a -e FLASHINFER_CUDA_ARCH_LIST=12.1a \
  -e FLASHINFER_DISABLE_VERSION_CHECK=1 \
  -e NCCL_NET=IB -e NCCL_IB_DISABLE=0 \
  -e NCCL_IB_HCA=rocep1s0f0,roceP2p1s0f0 \
  -e NCCL_IB_ROCE_VERSION_NUM=2 -e NCCL_IB_ADDR_FAMILY=AF_INET \
  -e NCCL_IB_ADDR_RANGE=192.168.200.0/22 \
  -e NCCL_SOCKET_IFNAME=enp1s0f0np0 -e GLOO_SOCKET_IFNAME=enp1s0f0np0 \
  -e TP_SOCKET_IFNAME=enp1s0f0np0 -e MN_IF_NAME=enp1s0f0np0 \
  -e NCCL_NVLS_ENABLE=0 -e NCCL_CROSS_NIC=0 -e NCCL_IB_MERGE_NICS=1 \
  -e NCCL_CUMEM_ENABLE=0 -e NCCL_IGNORE_CPU_AFFINITY=1 -e NCCL_DEBUG=WARN \
  -e TORCH_NCCL_ASYNC_ERROR_HANDLING=1 \
  -v $HOME/patches/sparse_attn_indexer_kpool.py:/usr/local/lib/python3.12/dist-packages/vllm/model_executor/layers/sparse_attn_indexer_kpool.py:ro \
  -v /var/tmp/models/GLM-5.3-Flash-DFlash2:/models/dflash2-draft:ro \
  "$IMAGE" \
    "$MODEL_PATH" \
    --served-model-name glm-5.3-flash \
    --host 0.0.0.0 --port "$PORT" \
    --trust-remote-code \
    --tensor-parallel-size 2 \
    --gpu-memory-utilization 0.85 \
    --max-model-len 262144 \
    --max-num-seqs 6 --block-size 2304 --moe-backend marlin --speculative-config '{"method":"dflash","model":"/models/dflash2-draft","num_speculative_tokens":7}' --kv-cache-dtype fp8_e4m3 --kv-cache-memory 3221225472 \
    --enforce-eager --max-num-batched-tokens 8192 \
    --tool-call-parser glm47 --enable-auto-tool-choice \
    --reasoning-parser glm45 --default-chat-template-kwargs '{"enable_thinking":false}' --chat-template /models/glm-5.3-flash-nvfp4/chat_template_mm.jinja \
    --distributed-executor-backend mp \
    --nnodes 2 --node-rank "$NODE_RANK" \
    --master-addr "$HEAD_IP" --master-port "$MPORT" \
    $HEADLESS

echo "launched $NAME rank=$NODE_RANK host=$HOST_IP"
sleep 2
docker ps --format '{{.Names}} {{.Status}}' | grep "$NAME" || {
  echo "$NAME exited; inspect with: docker logs $NAME" >&2
  exit 1
}
