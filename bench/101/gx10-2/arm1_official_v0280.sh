#!/bin/sh
# TASK 101 ARM 1: the 35B-A3B in UPSTREAM'S OWN v0.28.0 IMAGE.
#
# WHY THIS ARM EXISTS, and it exists because results 99's conclusion was too
# coarse. Twelve loads of this checkpoint died in `profile_run` on vLLM
# 0.28.0 installed as a pip/uv WHEEL in a venv; the same checkpoint serves on
# a SOURCE BUILD in a container (v0.1.dev20073+g8e685d198). That was read as
# "the build is the difference" and the next step was a bisect from 8e685d198
# down to 0.28.0.
#
# vLLM's own recipe page then reported this exact model measured and SERVING
# on a GB10 at TP1 on vLLM 0.28.0, from `vllm/vllm-openai:v0.28.0`, at 6,265
# prefill / 97.7 decode tok/s (results 101 A.2). Both facts are only
# compatible if the VERSION NUMBER is not the difference. So the bisect was
# struck and this arm takes its place.
#
#   IT SERVES  -> the difference is our VENV WHEEL and its environment, not
#                 the version. The bisect would have measured an axis with no
#                 signal in it.
#   IT DIES    -> the version is back in play and the source read resumes.
#
# Either outcome is a result. The arm is otherwise IDENTICAL to task 99's
# window 9 (bench/99/gx10-2/standin_35b_oldbuild.sh) -- same flags, same
# checkpoint and revision, same --memory cap, same port -- so the ONLY
# variable is the image. Same deliberate omission carried over: no
# VLLM_USE_V2_MODEL_RUNNER, because the twelve 0.28.0 arms did not have it and
# including it would confound the image with that env var.
#
# --host 127.0.0.1 is right HERE and is not a breach of the bind rule: this is
# a bench stand-in whose only consumer is a curl on this same box. The rule is
# that a server binds the one address its consumer is on; for this arm that is
# loopback.
# WHAT THIS TESTS. Flash-Next served here in 77 s on vLLM
# v0.1.dev20073+g8e685d198 (image built 2026-08-26) with NINE patch files
# bind-mounted over it and PLE CPU offload against a 27 GB packed table.
# Twelve stock loads died on vLLM 0.28.0 in the venv (installed 2026-09-06).
# Those are different builds, so nothing measured so far says which of the
# three -- build, patches, offload -- is the difference.
#
# This arm takes the IMAGE (hence the build) and drops the other two:
#   NO patch bind-mounts  -- they are written for Qwen3.8-Flash-Next's
#                            architecture and would be wrong here anyway
#   NO VLLM_PLE_* env     -- no offload, no packed table
#   NO --speculative-config -- the 35B has no MTP draft head
#
# So: if it LOADS, the build is the difference and 0.28.0 is the regression.
# If it DIES in the same profiling step, the build is not the difference and
# the patches or the offload are -- which is task 101 Part A's source question.
#
# ONE DELIBERATE OMISSION, NAMED: the recipe also passes
# -e VLLM_USE_V2_MODEL_RUNNER=1. It is not a patch and not the offload, but
# the twelve 0.28.0 arms did not have it either, so including it would confound
# "the build" with "that env var". Left out on purpose; if this arm dies it is
# the first thing to add back.
#
# --memory 60g, not the recipe's 100g: the pool has to keep the watchdog's
# floor and the three live units are stopped but their memory is not the only
# claim on it. The cap is the primary guard, the watchdog the backstop, and
# the watchdog runs on its CONTAINER path because a container's main process
# is root-owned and os.kill from this user returns EPERM (fbc636cf).
set -eu
exec docker run --rm \
  --name vllm-101a1-35b \
  --gpus all --network host --ipc host \
  --cap-add SYS_NICE --cap-add SYS_PTRACE --ulimit memlock=-1 --ulimit stack=67108864 \
  --memory 60g --memory-swap 60g \
  -e HF_HUB_OFFLINE=1 \
  -e TRANSFORMERS_OFFLINE=1 \
  -e HF_HOME=/root/.cache/huggingface \
  -v /home/ryan/.cache/huggingface:/root/.cache/huggingface \
  -v /home/ryan/.cache/vllm:/root/.cache/vllm \
  vllm/vllm-openai:v0.28.0 \
  unsloth/Qwen3.6-35B-A3B-NVFP4 \
  --host 127.0.0.1 \
  --port 8019 \
  --served-model-name tier-b \
  --revision 739af1e7aac320af1682ed1e0cce369af4c5265d \
  --tensor-parallel-size 1 \
  --enable-prompt-tokens-details \
  --gpu-memory-utilization 0.35 \
  --max-model-len 16384 \
  --max-num-seqs 4 \
  --max-num-batched-tokens 2048 \
  --enable-chunked-prefill \
  --kv-cache-dtype fp8 \
  --mamba-ssm-cache-dtype bfloat16 \
  --limit-mm-per-prompt '{"image":1,"video":0}' \
  --skip-mm-profiling \
  --reasoning-parser qwen3 \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder
