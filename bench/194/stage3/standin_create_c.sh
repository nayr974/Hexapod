#!/usr/bin/env bash
# =============================================================================
# 194 stage 3 -- STAND-IN ENGINE create line for gx10-1          REBUILD "c"
#
#   BASE: the model card's own `vllm serve` block, read from
#     /home/ryan/.cache/huggingface/hub/models--nvidia--Qwen3.8-Flash-Next-FP4-
#       Local/snapshots/b9ce18a6887e18c089fdea8509a33e63429a3300/README.md
#     docker run block  = lines 158-174
#     env export block  = lines 180-193
#     vllm serve block  = lines 195-221
#   Every token below is either (card) = taken from that block, (divergence) =
#   ours with a stated reason, (derived) = arithmetic shown, or (measured).
#
#   *** THIS FILE WAS WRITTEN, NOT RUN.  NO CONTAINER WAS CREATED, STARTED,
#   *** STOPPED OR REMOVED.  Ryan executes.  Ryan takes the outage.
#
#   PREVIOUS SPECS: standin_create.sh (43 tokens) and standin_create_b.sh (45)
#   were built as a DIFF FROM THE LIVE ENGINE'S ARGV.  That was the wrong base
#   and both attempts died.  This file does not inherit from the live engine at
#   all; the live argv is used only as the thing we diff AGAINST the card.
#
#   >>> THE LIVE ENGINE qwen38-flash MUST BE STOPPED FIRST. <<<
#   `docker create` will succeed while it is up (create binds nothing); the
#   `docker start` that follows will fail EADDRINUSE on 127.0.0.1:18300.
#
#   >>> ONE THING IN HERE DISAGREES WITH THE MODEL CARD ON PURPOSE AND IS THE
#   >>> MOST LIKELY SINGLE CAUSE OF ANOTHER FAILED ATTEMPT IF I AM WRONG:
#   >>>     --mamba-ssm-cache-dtype float32
#   >>> The card does not set it.  See the block "MAMBA SSM CACHE DTYPE".
# =============================================================================

set -euo pipefail

# -----------------------------------------------------------------------------
# NAME -- fresh.  (divergence; the card uses no --name at all, it runs --rm -it)
# -----------------------------------------------------------------------------
#   `docker ps -a --format '{{.Names}}'` measured 2026-10-16T06:4xZ returns 5:
#       qwen38-flash                        Up           <- THE LIVE ENGINE
#       qwen38-standin-194                  Exited (1)   <- attempt 1
#       qwen38-standin-194b                 Exited (1)   <- attempt 2
#       qwen38-flash-rollback-ee687353b1c1  Exited (0)
#       qwen38-flash-retained-654c40bdb5f6  Exited (0)
#   `docker rm` is refused to this session, so the two dead attempts stay.
#   THIRD NAME CHOSEN: qwen38-standin-194c.  grep -cx over that list = 0.
NAME=qwen38-standin-194c

# -----------------------------------------------------------------------------
# IMAGE -- pinned BY DIGEST (measured: the dated alias does not exist locally)
# -----------------------------------------------------------------------------
#   docker inspect <digest> --format '{{json .RepoTags}}'  ->  []
#   Entrypoint ["/opt/nvidia/nvidia_entrypoint.sh"], Cmd null, WorkingDir
#   /workspace/vllm.  The shim ends `exec "$@"`, so the WHOLE serve line is Cmd.
IMAGE='eugr/spark-vllm-b12x@sha256:03a956544e9f9b4b7ba91690469fbe7848bdbef29a7d2e0f5788368467bb3595'

# -----------------------------------------------------------------------------
# MODEL -- the SNAPSHOT PATH, not the repo id.  (divergence; card uses the id)
# -----------------------------------------------------------------------------
#   measured: this repo's hub cache has blobs/ snapshots/ trees/ and NO refs/.
#   Control: the live repo has refs/main.  With HF_HUB_OFFLINE=1 the default
#   revision resolution reads refs/main, so the repo id cannot resolve here.
#   Our index names 21 files, all under tensors/, all 21 resolve, MISSING=0
#   (re-measured by reading all 21 safetensors headers: 102,138,950,916 B).
#   The b12x loader resolves shard paths through the index relative to the
#   snapshot dir (b12x_loader.py:225-246, :306-313), so tensors/ is fine.
MODEL=/root/.cache/huggingface/hub/models--nvidia--Qwen3.8-Flash-Next-FP4-Local/snapshots/b9ce18a6887e18c089fdea8509a33e63429a3300

# -----------------------------------------------------------------------------
# GPU MEMORY UTILISATION -- derived.  NOT the card's 0.8, NOT the live 0.700.
# -----------------------------------------------------------------------------
#   The card's 0.8 is for an otherwise-empty box.  Here the brain, perception
#   and the Pi link are live and GB10 memory is UNIFIED: device total IS
#   MemTotal, so every GiB of budget is a GiB off MemAvailable, 1:1.
#
#   requested_memory = ceil(total_memory * GMU)       v1/worker/utils.py:539-541
#   and if free_memory < requested_memory the engine raises ValueError BEFORE
#   loading any weights (utils.py:543-552).  A too-HIGH GMU therefore fails in
#   seconds.  available_kv = requested - non_kv_cache - late_persistent -
#   cudagraph_estimate  (gpu_worker.py:819-824), so a too-LOW GMU fails at KV
#   allocation, also cheap.  Both wrong directions are cheap; inference OOM is
#   the expensive one, and it is the one this derivation protects against.
#
#   D  = 121.63 GiB  device total.  MEASURED, live engine's own startup line
#                    ("Free memory on device (112.12/121.63 GiB)"), corroborated
#                    by /proc/zoneinfo managed pages == MemTotal 127535208 kB.
#   T  =  26.822 GiB PLE n-gram table, OFF-DEVICE in the selected mode.
#                    MEASURED EXACTLY: summing safetensors header byte ranges
#                    for /\.ple_embedding\.ngram_embedding\.shard_/ over all 21
#                    files = 28,800,138,240 B (weight 23.842 + scale 2.980).
#   W  =  68.302 GiB on-device weights = 95.124 (header total) - 26.822 (T).
#                    DERIVED from the checkpoint's own headers.  The io_uring
#                    PLE mode filters those shards OUT of the load:
#                    model.py:888-899 checkpoint_file_weight_filter ->
#                    _is_file_backed_ple_weight, honoured by the loader at
#                    b12x_loader.py:219-273.  CONFIRMED to 0.2 GiB by attempt 2:
#                    "Model loading took 68.1 GiB memory and 520.067506 seconds".
#                    UNCERTAINTY: the 68.302 header sum INCLUDES 1.487 GiB of
#                    mtp.* tensors, which load_weights maps away
#                    (WeightsMapper orig_to_new_substr={"mtp.": None},
#                    model.py ~:876).  Either they are loaded anyway or ~1.3 GiB
#                    of allocator overhead closes the gap.  68.302 is the LARGER
#                    figure, so it is the safe one to budget.
#   N  =  3.12 .. 3.59 GiB   NON-TORCH.  *** A RANGE, NOT A CONSTANT. ***
#                    MEASURED twice on the live engine, same image, two boots:
#                    3.59 GiB (01:59Z) and 3.12 GiB (05:20Z).  Same binary, same
#                    argv, 0.47 GiB apart.  I TAKE THE LARGER, 3.59, because an
#                    over-estimate shows up as a smaller KV cache at allocation
#                    time (cheap, visible, one log line) while an under-estimate
#                    shows up as an OOM during inference (expensive, late).
#                    Sensitivity: +/-1 GiB on N moves the GMU by -/+0.008.
#   A  =   1.92 GiB  peak activation.  MEASURED live.  Assumption: unchanged,
#                    because max-num-seqs 4 / max-num-batched-tokens 2048 /
#                    max-model-len 262144 are held equal to live.  NEW KERNELS
#                    COULD MOVE IT; this is the second-weakest term.
#   G  =   0.03 GiB  CUDAGraph.  MEASURED live at capture sizes [1,2,3,4].
#                    UNCERTAIN HERE: we now take the CARD's --compilation-config
#                    (no cudagraph_mode, no capture sizes), so the defaults
#                    apply.  This is tolerable because the engine SUBTRACTS its
#                    own cudagraph estimate from the budget before sizing KV
#                    (gpu_worker.py:819-824, 844-852): if G grows, the engine
#                    shrinks KV itself rather than OOMing.  G's error lands in
#                    KV, not in a crash.
#   K  =   8.39 GiB  KV cache.  A CHOICE, NOT A DERIVATION: hold KV equal to the
#                    live engine's current boot so the comparison is like for
#                    like.  The stand-in's job is comparison, not improvement.
#
#   ARITHMETIC (GiB):
#       GMU = (W + N + A + G + K) / D
#       with N = 3.59 (taken):  (68.302 + 3.59 + 1.92 + 0.03 + 8.39) / 121.63
#                             =  82.232 / 121.63  =  0.67625   ->  0.676
#       with N = 3.12 (lower):  (68.302 + 3.12 + 1.92 + 0.03 + 8.39) / 121.63
#                             =  81.762 / 121.63  =  0.67238   ->  0.672
#   So the non-torch range maps the GMU to [0.672, 0.676].  WE TAKE 0.676.
#
#   HOST FLOOR CHECK (printed floor: MemAvailable >= 8.0 GiB, hard abort 4.0):
#       H = D - GPU_actual - MemAvailable = 121.63 - 82.12 - 24.71 = 14.80 GiB
#           (measured by closure on the live box; conservative, because the old
#            build's separate PleOffloadWorker and my own session both vanish)
#       MemAvailable_after = D - (GMU*D) - H = 121.63 - 82.23 - 14.80
#                          = 24.60 GiB   >= 8.0   margin +16.60 GiB    PASS
#   The PLE table adds nothing to that: in io_uring mode it is read in place
#   with O_DIRECT, 0 device bytes and ~0 host bytes.
#
#   TRIPWIRE: 0.676 is not in live_plan.py's GMU_BASELINES, so that tooling will
#   refuse it -- correctly.  Adding a dated baseline is Ryan's, in the same push.
GMU=0.676

# =============================================================================
# ARGS -- the docker-level tokens.  Card order where the card has one.
# =============================================================================
ARGS=()

ARGS+=( --name "$NAME" )

# (card, lines 159-164) runtime flags, taken verbatim.
ARGS+=( --gpus all )
ARGS+=( --ipc host )
ARGS+=( --network host )
ARGS+=( --shm-size=16g )
ARGS+=( --ulimit memlock=-1 )
ARGS+=( --ulimit stack=67108864 )

# -----------------------------------------------------------------------------
# DECLINED FROM THE CARD: --security-opt seccomp=unconfined  (line 165)
#                         --security-opt apparmor=unconfined (line 166)
# -----------------------------------------------------------------------------
#   seccomp: no longer needed.  Ryan ruled seccomp unconfined DAEMON-WIDE and
#   applied it, so containers here already get an unconfined seccomp profile and
#   io_uring works -- verified OK fd=3 with apparmor still docker-default
#   (enforce).  Adding the flag would be a no-op that implies a per-container
#   exception nobody has to maintain.
#   apparmor: declined because the measurement that mattered (io_uring) was
#   taken WITH docker-default enforcing and passed.  Dropping confinement with
#   no measured need is a cost with no benefit.  If a boot fails on an AppArmor
#   denial, that is the moment to revisit, with the denial in hand.

# -----------------------------------------------------------------------------
# DECLINED FROM THE CARD: --entrypoint /bin/bash (line 173) and --rm -it
# -----------------------------------------------------------------------------
#   The card starts an interactive shell and then types the serve line inside
#   it.  We need a managed container, so the serve line goes in Cmd and the
#   image's own nvidia shim stays as Entrypoint (it ends `exec "$@"`).
#   --rm is declined so the exit state survives for reading, which is the only
#   reason attempts 1 and 2 are diagnosable at all.

# -----------------------------------------------------------------------------
# MOUNTS -- all FIVE from the card (lines 168-172).  Measured present.
# -----------------------------------------------------------------------------
#   The last three are the autotune/compile caches.  Without them the tune is
#   discarded every boot, so the first-boot timeout becomes the EVERY-boot
#   timeout.  Measured sizes on the host: huggingface 195G, vllm 30G,
#   flashinfer 64M, .triton 110M, .cache/b12x 57M (the b12x cache is already
#   warm from attempts 1 and 2 -- that work is not lost).
#   CUTE_DSL_ARCH is part of b12x's compile-cache key (_lib/compiler.py:1626),
#   so the cache and that env var have to agree; they do.
ARGS+=( -v /home/ryan/.cache/huggingface:/root/.cache/huggingface )
ARGS+=( -v /home/ryan/.cache/vllm:/root/.cache/vllm )
ARGS+=( -v /home/ryan/.cache/flashinfer:/root/.cache/flashinfer )
ARGS+=( -v /home/ryan/.triton:/root/.triton )
ARGS+=( -v /home/ryan/.cache/b12x:/root/.cache/b12x )

# -----------------------------------------------------------------------------
# DECLINED FROM THE CARD: -e HF_TOKEN=$HF_TOKEN (line 167)
# -----------------------------------------------------------------------------
#   We resolve offline from the local hub cache.  A token would be a secret in
#   `docker inspect` output for no gain.

# -----------------------------------------------------------------------------
# DROPPED (ruled): ALL NINE PATCHED-MODULE BIND MOUNTS, and the draft vocab
# -----------------------------------------------------------------------------
#   The live engine binds ten files over the image's own Python.  Eight of the
#   nine module targets live under
#   vllm/models/qwen3_8_flash_next/... and vllm/v1/ple_offload/... -- paths that
#   DO NOT EXIST in this image (the package is vllm/models/qwen4_exp/ now; the
#   whole ple_offload package is gone).  The ninth, modelopt.py, DOES exist:
#   binding a dev20073-era patch over dev21830's own file is the single most
#   dangerous token available here.  All nine go.
#   The eleventh live bind, draft_vocab.txt, goes too: its only consumer is
#   VLLM_MTP_DRAFT_VOCAB, which is 0 occurrences in THIS image's envs.py
#   (control: VLLM_PLE_CPU_OFFLOAD is 2 occurrences, same file, same grep), and
#   MTP is off for boot 1 anyway.

# -----------------------------------------------------------------------------
# ENV, PART 1 -- the card's fourteen exports (lines 180-193).  NONE DROPPED.
#   Attempt 1 died because this family was treated as decoration.  For each one
#   I say what reads it.
# -----------------------------------------------------------------------------

#   (card) THE PLE PLACEMENT CONTROL.  envs.py:233 (default None), :1933.
#   "disk" -> b12x "io_uring" (b12x_ple.py:106-107): table read in place with
#   O_DIRECT, 0 device bytes, 0 pinned host bytes, no rebuild.
#   LOAD-BEARING: this checkpoint's ple_embedding_dtype is "nvfp4" (measured in
#   config.json), so with the var UNSET the resolution is "device" -- the whole
#   26.822 GiB on the GPU (b12x_ple.py:100-103).  That breaches the 8.0 GiB
#   floor before a single KV byte.
#   NOTE it was INERT on attempt 1 only because _resolve_ple_table_memory is
#   called from the b12x branch alone (ple_layer.py:148-152) and attempt 1 never
#   reached the b12x branch.  With --linear-backend/--moe-backend b12x set
#   below, that branch IS taken and this var is live.
ARGS+=( -e VLLM_PLE_TABLE_MEMORY=disk )

#   (card) read at b12x sequence/_shared/disk_table.py:172, choices io_uring|gds
#   with "io_uring" as the package default.  Kept to PIN it: "gds" would need
#   GPUDirect Storage, which this box does not have.
ARGS+=( -e B12X_DISK_BACKEND=io_uring )

#   (card, Spark value) part of b12x's COMPILE-CACHE KEY, _lib/compiler.py:1626.
#   Not decoration: it selects the CuTe DSL target arch and it keys the cache we
#   mount.  The card's RTX section sets sm_120a; GB10 is sm_121, and the image's
#   own Config.Env already says TORCH_CUDA_ARCH_LIST=12.1a and
#   FLASHINFER_CUDA_ARCH_LIST=12.1a.  sm_121a is the consistent value.
ARGS+=( -e CUTE_DSL_ARCH=sm_121a )

#   (card) safetensors-library knob for GPU-direct loads.  0 occurrences in
#   vLLM's envs.py; read by the safetensors lib, which I did NOT locate in the
#   image.  KEPT: the card sets it for this device pair, and with a 520 s
#   measured load the load path is not where I want to experiment.
ARGS+=( -e SAFETENSORS_FAST_GPU=1 )

#   (card) envs.py:80 default "fork", accessor :1052-1053.  spawn is required by
#   CUDA-in-subprocess safety and the card sets it.
ARGS+=( -e VLLM_WORKER_MULTIPROC_METHOD=spawn )

#   (card) REQUIRED, not optional.  envs.py:319 (default None), :2129.
#   ple_layer.py:130-131 raises RuntimeError("b12x PLE requires
#   VLLM_SSM_CONV_STATE_LAYOUT=DS") on the b12x path.  :128-129 raises
#   TypeError("b12x PLE requires BF16 activations") -- satisfied by --dtype
#   bfloat16 below.  These two are the second half of attempt 1's lesson.
ARGS+=( -e VLLM_SSM_CONV_STATE_LAYOUT=DS )

#   (card) envs.py:130 default False, accessor :447 (tests == "1").
ARGS+=( -e VLLM_USE_AOT_COMPILE=1 )

#   (card) envs.py:133 default False, accessor :457.  With the three cache
#   mounts these two are what keep the compile cost a first-boot cost.
ARGS+=( -e VLLM_USE_MEGA_AOT_ARTIFACT=1 )

#   (card) envs.py:371 default None, accessor :2415-2416.  The live engine also
#   sets this and its log confirms "Using V2 Model Runner".
ARGS+=( -e VLLM_USE_V2_MODEL_RUNNER=1 )

#   (card) 0 occurrences in vLLM's envs.py AND 0 in b12x/_lib.  I could NOT
#   find its reader.  KEPT anyway: the card sets it, "auto" is the permissive
#   value, and an unknown-but-permissive name costs nothing.  STATED AS AN
#   UNCERTAINTY rather than claimed as verified.
ARGS+=( -e B12X_POLICY_MODE=auto )

#   (card, Spark value) envs.py:217 default False, accessor :1862.  The card's
#   RTX section sets this to 0, so it is device/path-specific -- take 1 for
#   Spark.  Consistent with the checkpoint: lm_head is in quantization_config's
#   ignore list and the card's table stores attention/vision linears as MXFP8.
ARGS+=( -e VLLM_MXFP8_LM_HEAD=1 )

#   (card) envs.py:210 default "0", choices ("0","1","all","w13","w2"), accessor
#   :1837-1838.  Selects which FP4 MoE input scales are maxed; "w13" matches the
#   checkpoint's fused w1/w3 gate-up layout.  A default of "0" is a DIFFERENT
#   numerical policy, so this is not decoration.
ARGS+=( -e VLLM_B12X_MOE_FP4_LAYER_MAX_INPUT_SCALE=w13 )

#   (card) envs.py:207 default False, accessor :1825-1826.
ARGS+=( -e VLLM_B12X_MOE_FP4_FORCE_A16=1 )

#   (card) 0 occurrences in vLLM's envs.py and not found in b12x/_lib either.
#   Same treatment as B12X_POLICY_MODE: kept because the card sets it for this
#   device, reader NOT located, stated as an uncertainty.
ARGS+=( -e B12X_W4A16_A4_PREFILL=1 )

# -----------------------------------------------------------------------------
# ENV, PART 2 -- OURS.  Each one a divergence with its reason.
# -----------------------------------------------------------------------------

#   (divergence) MEASURED: this image's Config.Env sets NEITHER HF_HOME nor the
#   offline flags (it sets only VLLM_BASE_DIR and VLLM_WSL2_ENABLE_PIN_MEMORY,
#   among the nvidia/CUDA names).  The live engine's image DID set HF_HOME.
#   With --network host and no offline flag the engine could reach the Hub.
ARGS+=( -e HF_HOME=/root/.cache/huggingface )
ARGS+=( -e HF_HUB_OFFLINE=1 )
ARGS+=( -e TRANSFORMERS_OFFLINE=1 )

#   (divergence, SECURITY) the engine runs --network host, so these keep vLLM's
#   internal sockets on loopback.  This box has 4 ROUTABLE GLOBAL IPv6
#   ADDRESSES and the container shares the host netns.
ARGS+=( -e VLLM_HOST_IP=127.0.0.1 )
ARGS+=( -e GLOO_SOCKET_IFNAME=lo )

#   (divergence) envs.py:27 default 600, accessor :872-873.  The live engine
#   sets it ZERO times, which was fine because the old image does no autotune.
#   THE MEASUREMENT THAT DECIDES IT: attempt 2's own log,
#       "Model loading took 68.1 GiB memory and 520.067506 seconds"
#   520 s of WEIGHT LOADING alone against a 600 s default -- 80 s of margin
#   before any compile or tune.  The card's --no-enable-flashinfer-autotune does
#   remove the FlashInfer autotune phase, so less headroom is needed than if it
#   were on; MY CONCLUSION IS THAT IT IS STILL NOT ENOUGH, because the 520 s is
#   measured and the remaining AOT-compile cost is not.  A kill mid-compile is
#   the expensive failure, since the artefact is then not cached either.
ARGS+=( -e VLLM_ENGINE_READY_TIMEOUT_S=3600 )

# -----------------------------------------------------------------------------
# DROPPED ENV that the old (live-based) spec carried:
#   VLLM_PLE_PACKED_TABLE_DIR, VLLM_PLE_OFFLOAD_STEP_TIMEOUT,
#   VLLM_MTP_DRAFT_VOCAB -- all three 0 occurrences in THIS image's envs.py,
#     and the LIVE engine already warns about all three on its current boot
#     ("Unknown vLLM environment variable detected: ...").
#   VLLM_PLE_CPU_OFFLOAD -- still a knob (envs.py:169 default True, :2425) but
#     it is a SECOND SPELLING of the placement decision and is reachable only
#     when VLLM_PLE_TABLE_MEMORY is unset (b12x_ple.py:100-102 tests
#     envs.is_set()).  With TABLE_MEMORY=disk it is dead code.  Dropping it
#     makes TABLE_MEMORY the single unambiguous control.  The card does not set
#     it either.
#   The four VLLM_PLE_SHARED_TABLE_* knobs -- read ONLY when TABLE_MEMORY=
#     shared (b12x_ple.py:120-122 returns None otherwise).  Not our mode.
# -----------------------------------------------------------------------------

ARGS+=( "$IMAGE" )

# =============================================================================
# CMD -- the serve line.  CARD ORDER, with our divergences in place.
# =============================================================================
CMD=()

CMD+=( vllm serve "$MODEL" )

# --- BIND (divergence).  Card: --host 0.0.0.0 --port 8000 -------------------
#   0.0.0.0 on this box, with --network host, PUBLISHES THE ENGINE TO THE HOUSE
#   LAN.  4 routable global IPv6 addresses here.  Never 0.0.0.0, never ::.
#   The default is not loopback either (cli_args.py host=None binds everything),
#   so OMITTING --host would publish it as surely as 0.0.0.0 would.
#   18300 is the port the brain already calls.
CMD+=( --host 127.0.0.1 )
CMD+=( --port 18300 )

# --- SERVED NAME (divergence; the card sets none) ---------------------------
#   The brain 404s on any other value.  Live right now: GET /v1/models -> 200,
#   data[0].id = "qwen3.8-flash-next".  The `root` field changes at this swap
#   (it becomes the snapshot path).  THE ID MUST NOT.
CMD+=( --served-model-name qwen3.8-flash-next )

# --- PARALLELISM (card) -----------------------------------------------------
CMD+=( --tensor-parallel-size 1 )
CMD+=( --pipeline-parallel-size 1 )

# --- MAMBA CACHE MODE (card).  NEW vs the live engine, which sets none. -----
#   config/cache.py:198 default "none".  "align" caches mamba state on block
#   boundaries so PREFIX CACHING works across the recurrent layers, and it sets
#   mamba_block_size = block_size (platforms/interface.py:1057-1058).
#   CONSEQUENCE: this changes the prefix-cache geometry the brain's seal sits
#   in.  See the block-size note at the bottom; do not touch BRAIN_PREFIX_BLOCK
#   until you have read this boot's own block-size line.
CMD+=( --mamba-cache-mode align )

# --- PREFIX + CHUNKED PREFILL (card) ----------------------------------------
#   Live set only --enable-chunked-prefill and relied on the prefix default.
#   The card states both; stating both is strictly better than relying on a
#   default that moved once already.
CMD+=( --enable-prefix-caching )
CMD+=( --enable-chunked-prefill )

# --- DTYPE (card).  Also REQUIRED by the b12x PLE path. ---------------------
#   ple_layer.py:128-129 raises TypeError unless model dtype is bfloat16.
#   b12x gdn_prefill independently requires model_dtype == torch.bfloat16
#   (gdn_prefill/_impl.py:83-84).
CMD+=( --dtype bfloat16 )

# --- KV CACHE DTYPE (card, and also ours) -----------------------------------
#   Neither checkpoint declares a KV quant algo (measured:
#   quantization_config.kv_cache_quant_algo = null), so this is a choice, and
#   the card makes the same one.  It is also the dtype at which the live KV
#   figure K=8.39 GiB was measured, so changing it would void the GMU.
CMD+=( --kv-cache-dtype fp8 )

# =============================================================================
# MAMBA SSM CACHE DTYPE -- float32.  THE ONE DELIBERATE DISAGREEMENT WITH THE
# CARD, AND THE FIX FOR ATTEMPT 2.  READ THIS BEFORE RUNNING.
# =============================================================================
#   Attempt 2 died on:  ValueError: state_dtype must be torch.float32
#   The brief's diagnosis was that the spec had INHERITED
#   --mamba-ssm-cache-dtype bfloat16 from the live engine, so dropping it (as
#   the card does) would fix it.  *** THAT IS NOT WHAT THE IMAGE SAYS. ***
#
#   The raiser:  b12x/sequence/gdn_prefill/_impl.py:85-86
#                   if self.state_dtype != torch.float32:
#                       raise ValueError("state_dtype must be torch.float32")
#   unconditional.  (The DECODE kernel is laxer -- gdn_decode/_impl.py:100-103
#   accepts bfloat16 or float32 -- which is why only prefill failed.)
#
#   Where state_dtype comes from:
#       qwen_gdn_linear_attn.py:870-871   state_dtype=self.get_state_dtype()[1]
#       -> MambaStateDtypeCalculator._mamba_state_dtype (mamba_utils.py:98-110)
#            conv_dtype = get_kv_cache_torch_dtype(mamba_cache_dtype, model_dtype)
#            if mamba_ssm_cache_dtype == "auto":  temporal = conv_dtype
#            else:                                temporal = STR_DTYPE[...]
#   config/cache.py:190 mamba_cache_dtype default "auto"; :194
#   mamba_ssm_cache_dtype default "auto"; and the docstring at :196-197 says it
#   outright: "If set to 'auto', the data type for the ssm state will be
#   determined by mamba_cache_dtype."
#
#   SO: with the card's line (the flag omitted) the ssm state resolves to
#   bfloat16 -- EXACTLY the value attempt 2 passed explicitly and died on.
#   Taking the card verbatim here REPRODUCES ATTEMPT 2's FAILURE.
#
#   And the b12x GDN path is not optional once we set --linear-backend b12x:
#   qwen_gdn_linear_attn.py:306-318, _resolve_gdn_backend_selection -- for
#   model_type qwen4_exp_text with linear_backend or moe_backend == "b12x" it
#   returns ("b12x","b12x") even with no GDN flag at all.  The card ALSO sets
#   --gdn-decode-kernel b12x, and :298-304 insists prefill and decode be
#   selected together.  There is no b12x configuration that avoids gdn_prefill.
#
#   THEREFORE: float32, explicitly.  This is a DIVERGENCE FROM THE CARD with a
#   source citation, and it is the token I am least willing to have wrong.
#   IF I AM WRONG, the symptom is cheap and early: the engine will refuse at
#   config time or print a different block size, not fail at inference.
#
#   MEMORY/GEOMETRY CONSEQUENCE -- this is NOT free:
#     GDN state shapes (mamba_utils.py:274-295), tp=1, num_spec=0 (MTP off):
#       conv:     conv_dim = 128*16*2 + 128*48 = 10240, kernel-1 = 3
#                 -> 30,720 elements, bf16 -> 61,440 B
#       temporal: (48, 128, 128) = 786,432 elements
#                 bf16 -> 1,572,864 B      fp32 -> 3,145,728 B
#       mamba page: bf16 1,634,304 B   ->   fp32 3,207,168 B   (x1.962)
#     The PLE short_conv spec is far smaller (10240 x 9, bf16 = 184,320 B) and
#     the platform takes the max (model.py:840-858, interface.py:983-995).
#     The attention block size is then
#       attn_block = KA * cdiv(mamba_page, KA * A)   interface.py:1040-1047
#     so DOUBLING the mamba page roughly DOUBLES the block size.  See the
#     block-size prediction at the bottom of this file.
CMD+=( --mamba-ssm-cache-dtype float32 )

# --- QUANTIZATION (card) ----------------------------------------------------
#   The checkpoint says quant_method "modelopt", quant_algo "MIXED_PRECISION"
#   (measured in config.json), and "modelopt_mixed" is a registered choice in
#   this build (config/model.py:1286; weight_utils.py:311-316, :427).
CMD+=( --quantization modelopt_mixed )

# --- BLOCK SIZE (card) ------------------------------------------------------
#   16 is also the build default (config/cache.py:72), but stating it matters:
#   it enters kernel_block_alignment_size = lcm(min supported kernel block,
#   cache_config.block_size) at interface.py:1011-1017, which is a FACTOR of
#   the final attention block size.  The engine will RAISE this value itself;
#   that is expected and is the number to read back.
CMD+=( --block-size 16 )

# --- LOAD FORMAT (card).  b12x, NOT safetensors. ----------------------------
#   config/load.py:38-39 documents it: "will load safetensors weights directly
#   into CUDA tensors using the b12x checkpoint loader".  It is also the loader
#   that implements the FILE-BACKED PLE path the memory budget depends on
#   (b12x_loader.py:219-273 honours the model's checkpoint_file_weight_filter,
#   which is _is_file_backed_ple_weight exactly when the PLE mode is io_uring).
#   The old spec's --load-format safetensors --safetensors-load-strategy lazy
#   pair is therefore DROPPED: the card does not set it and the b12x loader owns
#   file access now.
CMD+=( --load-format b12x )

# --- SHAPE: card's max-model-len, OUR batch shape ---------------------------
#   (card) 262144 -- same as live.
CMD+=( --max-model-len 262144 )
#   (divergence) card says 8 / 4096.  We hold the LIVE values so the comparison
#   is like-for-like and so A = 1.92 GiB and G = 0.03 GiB stay reusable terms in
#   the GMU derivation above.  MEMORY CONSEQUENCE, stated: half the card's
#   concurrency and half its prefill batch, so peak activation is SMALLER than
#   the card's line would produce and the GMU derived here is NOT transferable
#   to the card's 8/4096.  Raising either voids the derivation.
CMD+=( --max-num-seqs 4 )
CMD+=( --max-num-batched-tokens 2048 )

# --- NO --speculative-config.  MTP IS OFF FOR BOOT 1, BY RULING. ------------
#   The card sets '{"method":"mtp","num_speculative_tokens":4}'.  We omit it:
#   one variable at a time.  Two concrete consequences recorded here so the
#   next reader does not have to rediscover them:
#     (a) num_spec enters the GDN CONV state shape (mamba_utils.py:287,
#         conv_kernel_size - 1 + num_spec), so enabling MTP changes the mamba
#         page AND therefore the attention block size.  If MTP is ever enabled,
#         RE-READ the block size off that boot's own line BEFORE touching
#         BRAIN_PREFIX_BLOCK.
#     (b) the 1.487 GiB of mtp.* weights and the MTP module are not built.

# --- GDN / KERNEL BACKENDS (card).  THE FIX FOR ATTEMPT 1. ------------------
#   Attempt 1: NotImplementedError: PLE format 'nvfp4' requires the b12x
#   execution backend, at ngram_embedding.py:162-165, because uses_b12x()
#   (backend.py:8-10) is true ONLY when kernel_config.linear_backend == "b12x"
#   or .moe_backend == "b12x", and both defaulted to "auto".
#   The old spec reached this with --kernel-config '{"linear_backend":...}'.
#   THAT WORKED BUT INVENTED A ROUTE: there are DEDICATED FLAGS, and the card
#   uses them (arg_utils.py:1811 --moe-backend, :1814 --linear-backend,
#   :1919-1928 --gdn-decode-kernel, whose dest lands in
#   additional_config["gdn_decode_kernel"] at :2805-2806 -- which is precisely
#   where _resolve_gdn_backend_selection reads it).  --kernel-config is DROPPED.
CMD+=( --gdn-decode-kernel b12x )
CMD+=( --linear-backend b12x )
CMD+=( --moe-backend b12x )

# --- FLASHINFER AUTOTUNE: OFF (card) ----------------------------------------
#   The card turns it off; verified the flag exists in this parser.  This is
#   what makes a 3600 s ready timeout generous rather than necessary -- but see
#   the VLLM_ENGINE_READY_TIMEOUT_S note: the 520 s weight load is measured and
#   the AOT-compile cost is not, so the timeout stays raised.
CMD+=( --no-enable-flashinfer-autotune )

# --- MULTIMODAL ENCODER TP MODE (card) --------------------------------------
#   arg_utils.py:1494.  This checkpoint is multimodal
#   (Qwen4ExpForConditionalGeneration, a vision_config with depth 27).  The live
#   engine set nothing here; "data" is the card's value for TP1 on this device.
CMD+=( --mm-encoder-tp-mode data )

# --- PARSERS (card).  NOTE THE TOOL PARSER CHANGE. --------------------------
#   reasoning: qwen3 -- registered in this image (vllm/reasoning/__init__.py,
#   entry "qwen3" at :139).  Same as live.
CMD+=( --reasoning-parser qwen3 )
#   tool calls: qwen3_xml -- THE CARD'S VALUE, and a BRAIN-VISIBLE CHANGE.
#   The live engine uses qwen3_coder.  Both are registered in this image
#   (vllm/tool_parsers/__init__.py: "qwen3_coder" at :185, "qwen3_xml" at :189).
#   Tool-call surface syntax is a property of the CHECKPOINT's chat template,
#   not of our deployment, and this checkpoint ships its own chat_template.jinja
#   -- so the card's parser is the one that matches the weights.  BUT the brain
#   was built against qwen3_coder output.  THIS NEEDS A TOOL-CALL SMOKE TEST
#   (checklist item 8).  If it fails, qwen3_coder is the one-token fallback.
CMD+=( --tool-call-parser qwen3_xml )
#   cli_args.py raises TypeError if --enable-auto-tool-choice is set without a
#   tool-call parser, so these two stay a pair.
CMD+=( --enable-auto-tool-choice )

# --- COMPILATION (card) -----------------------------------------------------
#   Card: '{"pass_config":{"fuse_act_quant":true}}' -- an FP4-specific fusion
#   pass, with cudagraph mode and capture sizes LEFT AT THEIR DEFAULTS.
#   The live engine's '{"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY",
#   "cudagraph_capture_sizes":[1,2,3,4]}' is DROPPED: mode 0 (no compile) was
#   chosen for the OLD build, and this build's whole AOT-compile story
#   (VLLM_USE_AOT_COMPILE, VLLM_USE_MEGA_AOT_ARTIFACT, the b12x cache mount)
#   presumes compilation is ON.  Carrying mode 0 forward would silently disable
#   the thing the card's env block exists to accelerate.
#   UNCERTAINTY, stated: this is the token with the least evidence behind it.
#   It moves G (CUDAGraph memory) and the first-boot compile time, both unknown
#   here.  G's error is absorbed by KV sizing (see the GMU block), compile time
#   is absorbed by the raised ready timeout, so neither is a crash -- but the
#   boot's own CUDAGraph figure must be read (checklist item 5).
CMD+=( --compilation-config '{"pass_config":{"fuse_act_quant":true}}' )

# --- SCHEDULING POLICY (divergence; the card sets none) ---------------------
#   The brain sends priority 0 for voice and 1 for ambient.  THIS WAS SILENTLY
#   LOST ACROSS AN EARLIER SWAP FOR SEVEN BOOTS.  That is why it is written
#   here explicitly AND why checklist item 1 reads it back off the boot's own
#   serve line instead of trusting this file.
CMD+=( --scheduling-policy priority )

# --- MULTIMODAL PROCESSOR CACHE (divergence; the card sets none) ------------
#   0 keeps a host-RAM cache out of a budget we have just closed to the GiB.
CMD+=( --mm-processor-cache-gb 0 )

# --- PROMPT TOKEN DETAILS (divergence; the card sets none) ------------------
#   An API-server arg (cli_args.py:132), not an engine arg.  The brain's
#   accounting reads prompt_tokens_details; the clip spend ledger depends on it.
CMD+=( --enable-prompt-tokens-details )

# --- GPU MEMORY UTILISATION (divergence; card 0.8).  Card order puts it last.
#   DERIVED -- see the GMU block at the top of this file.  0.676, with the
#   non-torch term taken as the LARGER end of a measured 3.12..3.59 GiB range.
CMD+=( --gpu-memory-utilization "$GMU" )

# --- DROPPED: --enable-log-requests  (ruled) --------------------------------
#   The card does not set it.  With it on, `docker logs` carries request
#   BODIES -- Ryan's conversations -- to anyone who can read the daemon.  The
#   live engine has it on, which is also why I did not grep the live log's tail
#   for anything but an exact figure string.  Planning recorded the drop.
#   COST, stated plainly: per-request comparability with the live ledger is
#   lost for boot 1.  Accepted.

# --- DROPPED: --distributed-executor-backend mp -----------------------------
#   The card does not set it and TP=PP=1, so the default executor applies.
#   UNCERTAINTY, stated: this changes the process topology (an in-process
#   worker instead of a separate mp worker), which is a real change to the
#   memory profile the GMU terms were measured under.  It is also why the
#   card's VLLM_WORKER_MULTIPROC_METHOD=spawn may matter less than it looks.
#   Checklist item 5 reads the executor off the boot's own line.  If the boot
#   reports a non-uniproc executor, nothing is wrong -- just record which.

# =============================================================================
# SELF-CHECK -- assert both counts; refuse the create if either moved.
#   Previous specs built 43, then 45.  This one builds 58 Cmd tokens, because
#   the card's serve line is longer than the live engine's.  The old script's
#   guard refusing at 43 when two tokens were added WAS IT WORKING; this guard
#   is the same guard with the new numbers.
# =============================================================================
EXPECT_CMD=58
EXPECT_ARGS=64
if [ "${#CMD[@]}" -ne "$EXPECT_CMD" ]; then
    printf 'REFUSING: expected %d Cmd tokens, built %d\n' "$EXPECT_CMD" "${#CMD[@]}" >&2
    printf '  %s\n' "${CMD[@]}" >&2
    exit 2
fi
if [ "${#ARGS[@]}" -ne "$EXPECT_ARGS" ]; then
    printf 'REFUSING: expected %d docker-level tokens, built %d\n' "$EXPECT_ARGS" "${#ARGS[@]}" >&2
    printf '  %s\n' "${ARGS[@]}" >&2
    exit 2
fi
printf 'Cmd tokens: %d (expected %d) -- OK\n' "${#CMD[@]}" "$EXPECT_CMD"
printf 'docker-level tokens: %d (expected %d) -- OK\n' "${#ARGS[@]}" "$EXPECT_ARGS"
printf 'argv in container = 1 Entrypoint + %d Cmd = %d\n' "${#CMD[@]}" "$(( ${#CMD[@]} + 1 ))"

# =============================================================================
# BLOCK SIZE -- THE FALSIFIABLE PREDICTION.  DO NOT TOUCH BRAIN_PREFIX_BLOCK
# BEFORE YOU HAVE READ THIS BOOT'S OWN LINE.
# =============================================================================
#   The instrument, in THIS image:
#     vllm/platforms/interface.py:1049-1055
#       "Setting attention block size to %d tokens to ensure that attention
#        page size is >= mamba page size."
#   (The live engine's log cites interface.py:915 for the same message; the line
#   MOVED to 1052 in this build.  Grep the STRING, not the line.)
#
#   The formula (interface.py:1040-1047, non-"all" cache mode):
#       attn_block = KA * cdiv(mamba_page, KA * A)
#       KA = lcm(min(backend supported kernel block sizes), block_size=16)
#       A  = per-token attention page bytes
#   _get_indexer_block_alignment returns None here (cuda.py:442-447 needs
#   hf_text_config.index_kpool, and this config.json has no such key), so there
#   is no extra rounding step.
#
#   KNOWN POINTS:
#     live engine  -> 1600 tokens (bf16 ssm state, mamba_page 1,634,304 B)
#     attempt 2    -> 1504 tokens (bf16 ssm state requested, SAME page)
#   The two differ on the SAME mamba page, so A differs between the images.
#   Inverting attempt 2's 1504 at KA=32:  cdiv(1,634,304 , 32A) = 47
#       => 32A in (34772.4, 35528.3]  =>  A in [1087, 1110] B/token
#   (a dense fp8 K+V page for 2 kv heads x 256 head dim is exactly 1024 B/token,
#    so the surplus 63-86 B/token is this model's sparse-indexer tail.)
#
#   PREDICTION for THIS boot (fp32 ssm state, mamba_page 3,207,168 B):
#       attn_block = 32 * cdiv(3,207,168 , 32A)  for A in [1087, 1110]
#                  = 2912 .. 2976 tokens, a multiple of 32
#   FALSIFIABLE:
#     * printing 2912-2976  -> the fp32 reasoning above is right.
#     * printing 1504       -> the ssm state did NOT become fp32; then
#                              --mamba-ssm-cache-dtype float32 did not take
#                              effect and the gdn_prefill ValueError will
#                              return.  STOP and re-read, do not retry.
#     * printing 1600       -> something is reading the OLD image's geometry.
#     * printing anything that is not a multiple of 32 -> KA is not 32 and the
#       inversion of A above is void; re-derive before trusting the GMU's A.
#   WHATEVER IT PRINTS IS THE NUMBER BRAIN_PREFIX_BLOCK HAS TO AGREE WITH.
#   It is ~1.9x the live engine's, so the brain's seal WILL need re-siting.

# =============================================================================
# BOOT CHECKLIST.  Each item: the COMMAND, then what a PASS looks like.
# L = docker logs qwen38-standin-194c   (safe to grep: this container has NO
#     --enable-log-requests, so its log carries no request bodies)
# =============================================================================
# 0. PRE-FLIGHT, before stopping anything
#      curl -s http://127.0.0.1:18300/v1/models | jq -r '.data[0].id'
#        PASS: qwen3.8-flash-next           (records the live baseline)
#      ss -ltn 'sport = :18300'
#        PASS: one row, LISTEN 127.0.0.1:18300
#      docker ps -a --format '{{.Names}}' | grep -cx qwen38-standin-194c
#        PASS: 0
#      grep MemAvailable /proc/meminfo     -- record the number
#
# 1. CREATE -- the guard must pass and the argv must read back
#      bash /dev/shm/hx190/bench/194/stage3/standin_create_c.sh
#        PASS: "Cmd tokens: 58 (expected 58) -- OK",
#              "docker-level tokens: 64 (expected 64) -- OK", then a 64-hex id.
#        FAIL: "REFUSING: expected ..." -- that is the guard working.  Do not
#              edit the expected number to make it pass.
#      docker inspect qwen38-standin-194c --format '{{len .Config.Cmd}} {{len .Config.Entrypoint}}'
#        PASS: 58 1
#      docker inspect qwen38-standin-194c --format '{{json .Config.Cmd}}' | tr ',' '\n' | grep -c 'scheduling-policy'
#        PASS: 1     (this is the token that vanished for seven boots)
#
# 2. FLOOR BEFORE START (after qwen38-flash is stopped)
#      awk '/MemAvailable/{print $2/1048576" GiB"}' /proc/meminfo
#        PASS: >= 90.3 GiB  (82.23 requested + 8.0 floor).  Below 86.3 -> abort;
#        the engine would raise ValueError at v1/worker/utils.py:543 anyway, in
#        seconds, before loading anything.  That failure is CHEAP: take it.
#
# 3. THE TWO ATTEMPT-1 GATES AND THE PLE MODE
#      L 2>&1 | grep -nE "requires the b12x execution backend|VLLM_SSM_CONV_STATE_LAYOUT=DS|requires BF16 activations"
#        PASS: NO MATCHES (count 0).  Any match -> attempt 1 has returned.
#      L 2>&1 | grep -n "Model loading took"
#        PASS: 68.x GiB (predict 68.1, range 67.5-69.0) and a time under 900 s.
#        *** THIS LINE IS THE PLE-MODE DISCRIMINATOR. ***  It is the only
#        figure that separates the four placement modes without trusting a
#        label: io_uring keeps the 26.822 GiB table off the device, so ~68 GiB
#        is io_uring and ~95 GiB is "device" or "mapped_host".  If it prints
#        ~95, STOP: the floor is already breached.
#
# 4. MTP IS OFF
#      L 2>&1 | grep -o 'speculative_config=[^,)]*' | tail -1
#        PASS: speculative_config=None
#        Anything else: stop.  The block size and the whole GMU are void,
#        because num_spec enters the GDN conv state shape.
#
# 5. THE MEMORY FIGURES -- FALSIFIABLE PREDICTION
#      L 2>&1 | grep -nE "Free memory on device|Available KV cache memory|Freed .* GiB before KV cache sizing|GPU KV cache size"
#      (message built at gpu_worker.py:1121-1143 in THIS image.  NOTE: the
#       brief cites gpu_worker.py:919 -- in this image :919 is
#       `return self.model_runner.get_kv_cache_spec()`.  Grep the string.)
#      PREDICTED, each with a fail-loud bound:
#        device total           121.63 GiB   +/- 0.05   (if not, D is wrong)
#        "Desired ... (0.676,   82.2 GiB)"   +/- 0.1
#        consumed (weights+non-torch)  71.9 GiB,  PASS 70.0-74.0
#            = W 68.30 + N 3.12..3.59.  Above 74.0 -> the non-torch term grew
#            past its range; re-derive before a second boot.
#        peak activation         1.92 GiB,  PASS 1.4-2.6
#        CUDAGraph memory        unknown,   RECORD IT (the card's
#            --compilation-config leaves the defaults; G was 0.03 GiB on live)
#        "Available KV cache memory"  8.4 GiB, PASS 7.0-9.5
#            NEGATIVE -> GMU too low.  Cheap, early, and the log prints the
#            exact --kv-cache-memory to use instead.
#        "GPU KV cache size: N tokens"  -- NOT predicted to equal live's
#            615,204.  Both the block size and the mamba page changed.  RECORD.
#      L 2>&1 | grep -nE "Using V2 Model Runner|xecutor"
#        RECORD which executor ran (we dropped --distributed-executor-backend).
#
# 6. BLOCK SIZE -- read it, do not assume it
#      L 2>&1 | grep -n "Setting attention block size"
#        PASS: 2912-2976, a multiple of 32.   1504 or 1600 -> see the
#        prediction block above and STOP rather than retry.
#      L 2>&1 | grep -nE "kv cache group sizes|kv lcm block sizes"
#        (kv_cache_utils.py:752-753)  RECORD both; the LCM is the scheduler's
#        token alignment and the GCD is the prefix-hash granularity.
#      >>> BRAIN_PREFIX_BLOCK IS NOT TO BE TOUCHED UNTIL THIS IS IN HAND. <<<
#
# 7. THE LISTENER IS ON LOOPBACK AND ABSENT FROM THE GLOBAL-BIND LIST
#      ss -ltnp | grep ':18300'
#        PASS: exactly one row, Local Address:Port = 127.0.0.1:18300
#      ss -ltn | awk '$4 ~ /(^0\.0\.0\.0:|^\*:|^\[::\]:)/ {print $4}' | grep -c ':18300$'
#        PASS: 0     (absent from every wildcard bind)
#      ss -ltn | grep -c ':18300'
#        PASS: 1     (and not 2 -- no v4 + v6 pair)
#      FAIL on any of these -> `docker stop` immediately; the engine is on the
#      house LAN and there are 4 routable global IPv6 addresses here.
#
# 8. SERVED NAME, AND THE TOOL-PARSER CHANGE
#      curl -s http://127.0.0.1:18300/v1/models | jq -r '.data[0].id'
#        PASS: qwen3.8-flash-next   (the .root WILL change to the snapshot path)
#      One chat/completions call with a single trivial tool definition.
#        PASS: a parsed choices[0].message.tool_calls array.
#        FAIL (raw XML sitting in .content): the card's qwen3_xml does not match
#        what the brain expects -> change the ONE token back to qwen3_coder and
#        restart.  Record which one won; this is a brain-visible divergence.
#
# 9. STEADY-STATE HOST FLOOR
#      awk '/MemAvailable/{print $2/1048576" GiB"}' /proc/meminfo
#        PASS: >= 8.0 GiB.  HARD ABORT at 4.0.  Predicted 24.6 GiB.
#
# =============================================================================
# RUN IT -- only after qwen38-flash is stopped.
# NOTHING BELOW THIS LINE WAS EXECUTED BY THE SESSION THAT WROTE THIS FILE.
# =============================================================================
docker create "${ARGS[@]}" "${CMD[@]}"
