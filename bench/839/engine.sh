#!/bin/sh
# Brief 839: the bench engine, F8 or N4, with NO network.
#
#   engine.sh f8|n4 SOCKDIR UTIL [extra vllm args...]
#
# 783's run_bench.sh argv (image by digest, the candidate unit's flags), with
# three changes, the same for both arms:
#   - `--network none`: the container has a loopback and nothing else, so the
#     engine has no route out (no egress is possible; `netcount.py` reads the
#     namespace's own counters, Ip OutNoRoutes counting any attempt);
#   - it serves on a Unix socket (`--uds`) in SOCKDIR (mode 700, ryan's),
#     made world-connectable inside that dir by `umask 000`; the host-side
#     `uds_proxy.py` is the only TCP listener, on 127.0.0.1:18404;
#   - `--gpu-memory-utilization UTIL` (N4 runs at 783's 0.35; F8 carries
#     ~15 GB more expert weights and is sized from its timed load).
# HF_HUB_OFFLINE=1 and TRANSFORMERS_OFFLINE=1 as 783; VLLM_NO_USAGE_STATS=1 and DO_NOT_TRACK=1
# from brief 844 (added before N4; the F8 window ran without them, network-less). No key: the socket
# sits in a mode-700 dir and the proxy binds loopback only.
set -eu
ARM=$1; SOCKDIR=$2; UTIL=$3; shift 3
case "$ARM" in
  f8) MODEL=Qwen/Qwen4-35B-A3B-FP8; REV=4d35041fcd017a5608bd83bb65388757919d029c ;;
  n4) MODEL=primitive-ai/Qwen4-35B-A3B-NVFP4; REV=5e97d1942e826550f81f3b22035fa66c219897c4 ;;
  *) echo "arm must be f8 or n4" >&2; exit 2 ;;
esac
VLLM_ARGS="$MODEL --revision $REV --trust-remote-code \
 --uds /run/b839/vllm.sock \
 --served-model-name tier-b --tensor-parallel-size 1 --enable-prompt-tokens-details \
 --gpu-memory-utilization $UTIL \
 --max-model-len 16384 --max-num-seqs 4 --max-num-batched-tokens 2048 \
 --enable-chunked-prefill --scheduling-policy priority --kv-cache-dtype fp8 \
 --mamba-ssm-cache-dtype float32"
exec /usr/bin/docker run --rm --restart no \
    --name bench839-engine \
    --gpus all --network none --ipc host \
    --cap-add SYS_NICE --cap-add SYS_PTRACE \
    --ulimit memlock=-1 --ulimit stack=67108864 \
    --memory 60g --memory-swap 60g \
    -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    -e VLLM_NO_USAGE_STATS=1 -e DO_NOT_TRACK=1 \
    -e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo \
    -e HF_HOME=/root/.cache/huggingface \
    -v /home/ryan/.cache/huggingface:/root/.cache/huggingface \
    -v /home/ryan/.cache/vllm:/root/.cache/vllm \
    -v "$SOCKDIR":/run/b839 \
    --entrypoint /bin/sh \
    vllm/vllm-openai@sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67 \
    -c 'umask 000; exec vllm serve "$@"' vllm-serve $VLLM_ARGS \
    --engram-config '{"disk_offload": true}' \
    --limit-mm-per-prompt '{"image":1,"video":0}' \
    --skip-mm-profiling \
    --reasoning-parser qwen4 \
    --enable-auto-tool-choice --tool-call-parser qwen4 "$@"
