#!/bin/sh
# TASK 101 ARM 2: the venv that FAILED, with FlashInfer's precompiled kernels.
#
# THE HYPOTHESIS UNDER TEST (results 101, the env diff). The venv carries
# `flashinfer-python` and NOT `flashinfer-cubin` or `flashinfer-jit-cache`,
# which the image has. Without them FlashInfer JIT-COMPILES its kernels at
# runtime -- host-side work, nvcc/ptxas and LLVM -- and the twelve failures
# were host-side, GPU-flat, inside `profile_run`, 68-99 GiB in twenty seconds,
# invariant to every flag. The two packages are 6.7 GB of precompiled kernels,
# which is the size of the work being done at load time instead.
#
# THE BASE IS A KNOWN FAILURE, ON PURPOSE. This is
# bench/99/gx10-2/standin_35b_recipe.sh -- task 99's window 8, the venv arm
# with the full recipe flag set, which DIED in profile_run -- with only the
# venv path and the port changed. So the variable is the packages, not the
# flags.
#
# THE LIVE VENV IS NOT TOUCHED. It is the 4B's way back. This runs from
# /home/ryan/venvs/vllm-arm2, a `cp -a` on the same filesystem whose package
# set was compared against the original's and found IDENTICAL (195 packages)
# before the two flashinfer artefacts were added from the image itself --
# copied out of vllm/vllm-openai:v0.28.0 rather than resolved from an index,
# so they are the exact artefacts that serve there and no version drifted.
#
# SERVES -> the twelve failures were a missing build-time package, and nothing
#           about vLLM, GB10, unified memory, Mamba page sizing or any flag.
# DIES   -> the hypothesis is refuted and transformers 5.16.1 vs 5.15.1 is
#           arm 3. "Hypothesis" stays the word until it serves.
#
# ONE CONFOUND, NAMED: this runs from a COPY, so "copy + packages" is strictly
# what changed. The copy was proved package-identical to the original before
# the install, which is as close as this gets without spending another outage
# re-running the original.
PATH=/home/ryan/venvs/vllm-arm2/bin:/usr/local/cuda/bin:/usr/local/bin:/usr/bin:/bin
export PATH
exec /home/ryan/venvs/vllm-arm2/bin/vllm serve unsloth/Qwen3.6-35B-A3B-NVFP4 \
  --host 127.0.0.1 \
  --port 8020 \
  --served-model-name tier-b \
  --revision 739af1e7aac320af1682ed1e0cce369af4c5265d \
  --tensor-parallel-size 1 \
  --enable-prompt-tokens-details \
  --gpu-memory-utilization 0.35 \
  --reasoning-parser qwen3 \
  --max-model-len 16384 \
  --max-num-seqs 4 \
  --max-num-batched-tokens 2048 \
  --enable-chunked-prefill \
  --kv-cache-dtype fp8 \
  --mamba-ssm-cache-dtype bfloat16 \
  --load-format safetensors \
  --safetensors-load-strategy lazy \
  --distributed-executor-backend mp \
  --compilation-config '{"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY","cudagraph_capture_sizes":[4,8,12,16]}' \
  --scheduling-policy priority \
  --limit-mm-per-prompt '{"image":1,"video":0}' \
  --skip-mm-profiling \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder \
  --enable-mm-embeds
