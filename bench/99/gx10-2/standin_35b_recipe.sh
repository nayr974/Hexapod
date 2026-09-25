#!/bin/sh
# Task 99 window 8: the Qwen3.6-35B-A3B NVFP4 on STOCK vLLM, carrying every
# flag of MiaAI's Flash-Next recipe that stock vLLM accepts.
#
# RYAN'S REASONING, which is the brief: "3.6 MOE seems like a far better fit
# for a tier B model, if Flash-Next proves capable there's no reason 3.6 MOE
# wouldn't, it's the same architecture smaller size, we'd just have to find
# the right recipe."
#
# WHAT FLASH-NEXT PROVED, 22:00-22:44Z: it serves here, completes the profiling
# step in 77 s, and answers all five production shapes with thinking off --
# floor classifier 677 ms against its 1.0 s deadline. Eleven stock loads died
# in that same profiling step. The difference is the recipe, so this arm moves
# the recipe's flags onto stock vLLM for the smaller model of the same family.
#
# EVERY ONE OF THESE IS REGISTERED IN vllm/engine/arg_utils.py -- checked
# there, not in `vllm serve --help`, which is an 80-line summary that lists
# none of them and answered "not accepted" for all eleven.
#
# FROM THE RECIPE (bench/58/gx10-2/B-launch-command.sh), transferable:
#   --kv-cache-dtype fp8              the recipe's; stock default is auto
#   --mamba-ssm-cache-dtype bfloat16  THE STANDING SUSPECT. Ten loads died with
#                                     the mamba page sizing untouched by any
#                                     flag; this is the one the recipe sets.
#   --max-num-seqs 4                  recipe's (arm 8 used 2)
#   --max-num-batched-tokens 2048     recipe's, and arm 8's
#   --enable-chunked-prefill          recipe's; needed below max-model-len
#   --load-format safetensors         recipe's; stock default auto
#   --safetensors-load-strategy lazy  recipe's; already the local-disk default
#   --distributed-executor-backend mp recipe's
#   --compilation-config {...}        the recipe's cudagraph shape, capture
#                                     sizes [4,8,12,16], FULL_DECODE_ONLY
#
# NOT TAKEN FROM THE RECIPE, and why:
#   --speculative-config mtp          Flash-Next ships an MTP draft head and a
#                                     bind-mounted draft vocab; the 35B-A3B has
#                                     neither. Passing it would fail on a
#                                     missing head, not on memory.
#   --gpu-memory-utilization 0.786    the recipe's, but it is alone in 100 GiB.
#                                     0.35 here: 37,404 MiB against 25,272 of
#                                     weights. A start condition, not a margin.
#   --max-model-len 262144            16384 here, the live unit's.
#
# OURS, carried from the failed arms because they cost nothing and remove
# terms: --skip-mm-profiling, --limit-mm-per-prompt video:0.
#
# THE WATCHDOG IS THE MARGIN, at floor 16 for an unmeasured shape, now with the
# dwell and the honest failed-kill line (fbc636cf).
PATH=/home/ryan/venvs/vllm/bin:/usr/local/cuda/bin:/usr/local/bin:/usr/bin:/bin
export PATH
exec /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.6-35B-A3B-NVFP4 \
  --host 127.0.0.1 \
  --port 8018 \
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
