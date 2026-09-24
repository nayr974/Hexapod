#!/bin/sh
# Task 89: a stand-in Tier B on loopback :8005. Same venv, same model repo and
# revision as the live unit; ONLY --host and --port differ, so the argv diff is
# exactly two flags. The live unit on 192.168.200.2:8004 is never touched.
#
# Loopback only, never 0.0.0.0.
#
# PATH MATTERS AND IS PART OF THE FIDELITY. The first attempt failed with
# FileNotFoundError: 'ninja' during determine_available_memory -- vLLM shells
# out to ninja for a JIT step, ninja lives in the venv's bin, and the live
# unit runs with that bin FIRST on PATH. Matching the argv is not enough; the
# environment is part of what makes this the same server.
PATH=/home/ryan/venvs/vllm/bin:/usr/local/cuda/bin:/usr/local/bin:/usr/bin:/bin
export PATH
exec /home/ryan/venvs/vllm/bin/vllm serve Qwen/Qwen3.5-4B \
  --host 127.0.0.1 \
  --port 8005 \
  --served-model-name tier-b \
  --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a \
  --tensor-parallel-size 1 \
  --enable-prompt-tokens-details \
  --gpu-memory-utilization 0.20 \
  --reasoning-parser qwen3 \
  --max-model-len 16384 \
  --max-num-seqs 8 \
  --enable-prefix-caching \
  --scheduling-policy priority \
  --limit-mm-per-prompt '{"image":4}' \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder \
  --enable-mm-embeds
