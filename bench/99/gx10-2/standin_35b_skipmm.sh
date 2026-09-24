#!/bin/sh
# Task 99 F.3/Part G: the Qwen3.6-35B-A3B NVFP4 as a Tier B STAND-IN on
# loopback :8007. Run ONLY inside an announced outage, under the G.2 watchdog.
#
# THE ARGV DIFF against deploy/gx10-2/tier-b-vllm.service:
#
#   model       Qwen/Qwen3.5-4B      -> unsloth/Qwen3.6-35B-A3B-NVFP4
#   --revision  851bf6e8...          -> 739af1e7aac320af1682ed1e0cce369af4c5265d
#   --host      ${HEXAPOD_BIND_ADDR} -> 127.0.0.1     (loopback, never 0.0.0.0)
#   --port      8004                 -> 8007
#   --gpu-memory-utilization  0.20   -> 0.35          <-- A FOURTH DEVIATION
#
# THE FOURTH DEVIATION IS FORCED AND IS NAMED HERE RATHER THAN SLIPPED IN.
# The brief said "the same flags as the live unit except host, port and model".
# That is not achievable: this checkpoint's weights are 26.5 GB = 25,272 MiB,
# and 0.20 of the 106,870 MiB vLLM sees on this GB10 is 21,374 MiB -- 3,898 MiB
# SHORT OF THE WEIGHTS ALONE. At 0.20 the server cannot start, and a failure to
# start would say nothing about the question the load is being run to answer.
#   0.30 -> 32,061 MiB, +6,789 for KV and activations (thin)
#   0.35 -> 37,404 MiB, +12,132                       (chosen)
#
# AND THAT ARITHMETIC BOUNDS NOTHING THAT MATTERS. It is steady state: weights
# resident, KV sized. It is the same shape of sum that was wrong this morning.
# The 19:37Z read established that what kills a load here is the PROFILING
# forward pass, which is host-side and which --gpu-memory-utilization does not
# constrain. The number above is chosen so the server CAN start, not as a
# safety margin. The watchdog is the safety margin.
#
# PATH is the live unit's, verbatim: vLLM shells out to ninja from the venv bin.
PATH=/home/ryan/venvs/vllm/bin:/usr/local/cuda/bin:/usr/local/bin:/usr/bin:/bin
export PATH
exec /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.6-35B-A3B-NVFP4 \
  --host 127.0.0.1 \
  --port 8014 \
  --served-model-name tier-b \
  --revision 739af1e7aac320af1682ed1e0cce369af4c5265d \
  --tensor-parallel-size 1 \
  --enable-prompt-tokens-details \
  --gpu-memory-utilization 0.35 \
  --reasoning-parser qwen3 \
  --max-model-len 16384 \
  --max-num-seqs 8 \
  --enable-prefix-caching \
  --scheduling-policy priority \
  --limit-mm-per-prompt '{"image":4}' \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder \
  --enable-mm-embeds \
  --skip-mm-profiling
