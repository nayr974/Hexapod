#!/bin/sh
# ===========================================================================
# Task 99 Part G arm 10: the 27B with VLLM_WORKER_MULTIPROC_METHOD=spawn.
#
# Derived from standin_27b.sh with exactly three changes, all deliberate:
#   --limit-mm-per-prompt  {"image":4} -> {"image":1}
#   --max-num-seqs         8           -> 2
#   --port                 8006        -> 8008
#
# WHY THESE TWO: the 19:37Z and 19:49Z reads put the kill in the memory
# PROFILING forward pass, after torch.compile and before KV sizing, in both a
# dense 27B and a 35B-A3B MoE. Both ran image:4 and a 16384-token encoder
# budget. The profile allocates for the worst case it is told to expect, so
# the batch width and the image count are the two dials that size it. Every
# production shape here sends at most one image; the 4 was inherited from the
# 4B's unit and was never a requirement.
#
# ARM 2 FAILED AND TAUGHT SOMETHING BETTER THAN A PASS WOULD HAVE. Its log
# carries the profile line VERBATIM IDENTICAL to the image:4 run's:
#   "Encoder cache will be initialized with a budget of 16384 tokens, and
#    profiled with 1 image items of the maximum feature"
# vLLM profiled ONE image in every run, including the one told to allow four.
# So --limit-mm-per-prompt never sized the profiling pass, the dial was
# already where arm 2 moved it, and arm 2 could not have helped. The same
# line appears in the 35B-A3B's log too.
#
# ARM 3 ANSWERED IT, AND THE ANSWER NAMES THIS ARM. With image:0 the profile
# line did not disappear -- it changed modality:
#   "budget of 16384 tokens, and profiled with 1 VIDEO items of the maximum
#    feature size."
# and the very next line is transformers warning that "Qwen3VL video
# processing does not apply the per-frame pixel cap the reference
# implementation (qwen-vl-utils) applies, so some videos cost far more
# tokens". Closing the image budget did not remove the multimodal profile; it
# fell THROUGH to video, which is the more expensive modality of the two.
#
# FIVE ARMS ESTABLISHED THAT THE LIMITS DO NOT SIZE THE PROFILE. vLLM's
# profile_run() takes get_modality_with_max_tokens() -- deliberately the most
# expensive modality the model supports -- and profiles ONE item of it at
# maximum feature size, whatever the limits say. image:4 profiled one image;
# image:0 fell through to video; video:0 landed back on image; and
# --max-model-len 4096 left the encoder budget at 16384, so it is not derived
# from the model length either.
#
# --skip-mm-profiling IS THE DOCUMENTED EXIT (engine/arg_utils.py:598): "skips
# multimodal memory profiling and only profiles with language backbone model
# during engine initialization ... shifts the responsibility to users for
# estimating the peak memory usage of the activation of multimodal encoder and
# embedding cache."
#
# THAT CAVEAT IS WHY THIS FLAG IS ONLY SAFE HERE NOW. It hands peak-memory
# estimation back to the operator. The G.2 watchdog IS that estimate: six
# loads have shown it catching this failure between 15 and 25 GiB with no
# wedge. Without the watchdog this flag would be reckless on this box; with it
# the trade is the right way round.
# ===========================================================================
# Task 99 Part A: the 27B NVFP4 as a Tier B STAND-IN on loopback :8006.
# The live 4B on 192.168.200.2:8004 is never touched.
#
# ---------------------------------------------------------------------------
# WHAT THIS SCRIPT DID, 2026-09-24. READ BEFORE RUNNING IT AGAIN: DO NOT.
#
# Run once at 16:36Z. It wedged the box. MemAvailable fell to 0.23 GiB at
# 16:41:13Z, the robot was mute for 54 minutes, and Ryan power-cycled the
# machine at 17:34Z. Nothing recovered on its own.
#
# The utilisation arithmetic below is mine and it is wrong. Not wrong in a
# number -- wrong in what it accounted for. Every figure in it is a
# STEADY-STATE figure: the weights once resident, the KV once sized. It says
# what the server would hold when it was up. It says nothing about what the
# LOADER touches on the way there, and on a GB10 the loader draws from the
# same unified pool as everything already running. The transient was never
# in the budget, so the budget was never a bound.
#
# What the record shows (docs/results/99-tier-b-27b-bench.md has the rows):
#   - the GPU-side total stopped climbing at 52,079 MiB and stayed flat;
#   - MemAvailable then fell 42.7 -> 0.23 GiB in 18 s with the GPU total
#     unchanged, so the last 42 GiB went to HOST memory, not to the device;
#   - NVRM returned NV_ERR_NO_MEMORY at 16:36:45Z, four and a half minutes
#     BEFORE the wedge, and the loader carried on past it;
#   - the OOM killer never fired -- zero kills in the whole boot. No unit
#     failed or stopped. They stayed active and starved. That is why nothing
#     recovered and why a power cycle was the only way out.
#
# The lesson is not "use a smaller fraction". It is that on this box
# --gpu-memory-utilization bounds the resident server and does not bound the
# load, the kernel will not rescue you, and so nothing may be loaded here
# without an external watchdog that kills by PID on a MemAvailable floor.
# See CLAUDE.md's GB10 load rule.
# ---------------------------------------------------------------------------
#
# THE ARGV DIFF against deploy/gx10-2/tier-b-vllm.service, flag by flag:
#
#   model            Qwen/Qwen3.5-4B          -> unsloth/Qwen3.8-27B-NVFP4
#   --revision       851bf6e8...              -> 57926baca9a82b4d6906b43f2750d55315f5b10f
#   --host           ${HEXAPOD_BIND_ADDR}     -> 127.0.0.1        (loopback, never 0.0.0.0)
#   --port           8004                     -> 8006
#   --gpu-memory-utilization  0.20            -> 0.30             (arithmetic below)
#
# EVERY OTHER FLAG IS IDENTICAL: --served-model-name tier-b (kept, so the
# consumers' own builders reach it unchanged), --tensor-parallel-size 1,
# --enable-prompt-tokens-details, --reasoning-parser qwen3, --max-model-len
# 16384, --max-num-seqs 2, --enable-prefix-caching, --scheduling-policy
# priority, --limit-mm-per-prompt '{"image":1,"video":0}', --enable-auto-tool-choice,
# --tool-call-parser qwen3_coder, --enable-mm-embeds
# --skip-mm-profiling.
#
# NO QUANTISATION FLAG IS PASSED. config.json carries
# quantization_config.quant_method = "compressed-tensors", which vLLM detects
# itself; naming it on the command line would be a second source of truth.
#
# THE UTILISATION, with the arithmetic shown. KEPT VERBATIM as the record of
# what I believed at 16:36Z. It is steady-state only; see the note above.
#   the live 4B holds 21,374 MiB at 0.20, so vLLM sees ~106,870 MiB of total
#   held now: 4B 21,374 + TTS 5,953 + STT 1,305 + other 472 = 29,104 MiB
#   27B NVFP4 weights = 22,358 MiB
#   at 0.30 the budget is 32,061 MiB -> 9,703 MiB for KV, activations, graphs
#   loaded total would be 29,104 + 32,061 = 61,165 of 106,870 MiB (57 %)
#   system reports 72,659 MiB available, so the 32 GiB fits with room
#
# PATH is the live unit's, verbatim: vLLM shells out to ninja and it lives in
# the venv's bin (task 89 learned this the hard way).
# ARM 6 PROVED THE FLAG WORKS AND IS NOT ENOUGH: its log carried "Skipping
# memory profiling for multimodal encoder and encoder cache" and the load
# still died, ~73 GiB in 24 s. With the encoder profile gone, what remained is
# the LANGUAGE BACKBONE dummy run, sized by a number no arm had touched.
#
# ONE NUMBER SIZES BOTH HALVES. vllm/config/scheduler.py:
#     self.max_num_encoder_input_tokens = self.max_num_batched_tokens   (238)
#     self.encoder_cache_size           = self.max_num_batched_tokens   (239)
# both documented "not currently configurable ... overridden by
# max_num_batched_tokens in case max multimodal embedding size is larger";
# and gpu_model_runner.py profiles with
#     self._dummy_run(self.max_num_tokens, is_profile=True)
# where self.max_num_tokens IS scheduler_config.max_num_batched_tokens (551).
#
# Being a VL model raised it to 16384 against vLLM's default of 2048. That
# 16384 is the number every log printed as an "encoder budget" -- it was never
# multimodal-specific, which is why arm 5's --max-model-len 4096 could not
# move it and arms 2-4 could only change WHICH modality got profiled.
#
# THE TRADE, NAMED: below max_model_len, prefill is CHUNKED, not rejected
# (chunked prefill is on; scheduler.py:251-259 warns about rejection for the
# non-chunked case). Planning ruled it acceptable for Tier B's consumers --
# every production prompt on this tier is under 2,048 tokens except an image
# call, and chunking a ~300-token gist or a 245-token intent prompt costs
# nothing that matters. Part B's TTFT column is where the image shape pays.
#
# THE MAMBA LEAD, AND WHY THIS ONE FLAG TESTS IT.
#
# Eight loads have died in the same phase and the cost did not move for ANY
# flag: 68-99 GiB across dense and MoE, cached and cold compile, four
# multimodal configurations, max-model-len cut 4x, the encoder profile removed
# outright and the batch width cut 8x. A term that ignores batch width and
# sequence length is not sized per token.
#
# Both checkpoints are HYBRID MAMBA, and the logs say so:
#   config.py:605     "Mamba cache mode is set to 'align' for
#                      Qwen3_5ForConditionalGeneration by default WHEN PREFIX
#                      CACHING IS ENABLED"
#   interface.py:911  "Setting attention block size to 1568 tokens to ensure
#                      that attention page size is >= mamba page size."
#
# vllm/config/cache.py:137-143 gives the modes -- "none" | "align" | "all" --
# and states that "none" is "set when prefix caching is disabled". So turning
# prefix caching OFF is what selects the cheapest mamba cache mode. Mamba state
# is allocated per SEQUENCE at state width rather than per token, which is
# exactly the shape of a cost that ignores every per-token dial we have turned.
#
# PREFIX CACHING COSTS TIER B NOTHING HERE. Results 88 measured 0 hits over
# 1,171,716 queries on this tier: block_size 528 against a mean prompt of
# 300.6 tokens, so no prompt ever fills a block and nothing is ever reused.
# Turning it off removes a feature this workload has never once benefited from.
#
# THE ONE ENVIRONMENTAL TERM NEVER VARIED, and the reason it is worth an arm.
#
# Ten loads have died in the same phase and the cost moved for NO flag: 68-99
# GiB across dense and MoE, cached and cold compile, four multimodal
# configurations, max-model-len cut 4x, the encoder profile removed, the batch
# width cut 8x, and the mamba cache mode dropped to "none". Every one of those
# is an ARGV term. This is not.
#
# vLLM's default on this install is VLLM_WORKER_MULTIPROC_METHOD=fork (read
# from envs.py earlier in this task). The EngineCore worker is forked from a
# parent that is by then holding ~21 GiB of resident weights. Fork is
# copy-on-write, so it costs nothing until a page is WRITTEN -- and a profiling
# forward pass writes across the model's memory. Under spawn the worker starts
# clean and loads its own copy instead of touching the parent's.
#
# THIS WOULD NOT SHOW IN ANY ARGV, which is exactly why ten arms of flags could
# not reach it and why it is worth one arm now. It is cheap: an environment
# variable, no argv change from arm 9.
#
# IT IS A HYPOTHESIS AND MAY WELL BE WRONG. Spawn also means the worker
# re-imports and re-loads, so a pass that dies later rather than sooner is
# still a death; and if the cost is the mamba page sizing it will not care how
# the worker was started. The prediction is registered so it can fail in
# public: if spawn changes nothing, the term is not the fork and the next dial
# is the checkpoint format or the engine.
#
VLLM_WORKER_MULTIPROC_METHOD=spawn
export VLLM_WORKER_MULTIPROC_METHOD
PATH=/home/ryan/venvs/vllm/bin:/usr/local/cuda/bin:/usr/local/bin:/usr/bin:/bin
export PATH
exec /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 \
  --host 127.0.0.1 \
  --port 8017 \
  --served-model-name tier-b \
  --revision 57926baca9a82b4d6906b43f2750d55315f5b10f \
  --tensor-parallel-size 1 \
  --enable-prompt-tokens-details \
  --gpu-memory-utilization 0.30 \
  --reasoning-parser qwen3 \
  --max-model-len 16384 \
  --max-num-seqs 2 \
  --no-enable-prefix-caching \
  --scheduling-policy priority \
  --limit-mm-per-prompt '{"image":1,"video":0}' \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder \
  --enable-mm-embeds \
  --skip-mm-profiling \
  --max-num-batched-tokens 2048
