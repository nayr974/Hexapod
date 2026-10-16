#!/usr/bin/env bash
# =============================================================================
# 194 stage 3 -- STAND-IN ENGINE create line for gx10-1
#
#   DERIVED 2026-10-16T03:37Z..03:52Z with the live engine (qwen38-flash) and
#   the brain BOTH RUNNING.  Every figure below carries its instrument.
#
#   *** THIS SCRIPT WAS WRITTEN, NOT RUN.  NO CONTAINER WAS CREATED. ***
#   Claude created, started, stopped and removed nothing.  Ryan executes.
#
#   STRUCTURE NOTE: the command is assembled into an ARGS array in commented
#   sections and run once at the bottom.  The first draft of this file used the
#   inline `# ...` backtick-comment trick; `bash -n` passed it with exit 0 while
#   a stray backtick in the prose INJECTED TWO ARGUMENTS ("eager", "lazy") into
#   the serve line.  I caught that only by dry-running the line and printing the
#   actual argv.  So: plain comments, real array, and a self-check at the end
#   that asserts the token count instead of trusting it.
#
#   >>> THE LIVE ENGINE MUST BE STOPPED BEFORE THIS RUNS. <<<
#   Port 18300 is held RIGHT NOW by qwen38-flash:
#       ss -ltnp | grep 18300  ->  LISTEN 127.0.0.1:18300   (measured 03:45Z)
#   The engine runs --network host, so there is no port namespace to hide in:
#   two processes cannot bind 127.0.0.1:18300.  THAT COLLISION IS THE WHOLE
#   REASON THE OUTAGE EXISTS.  The `docker create` below will SUCCEED while the
#   live engine is up (create does not bind); the `docker start` that follows
#   will fail with EADDRINUSE.  Stop qwen38-flash first.
#
#   >>> READ THIS BEFORE YOU START IT -- there is an unresolved blocker. <<<
#   See the block "BLOCKER: io_uring under AppArmor".  Three of the four PLE
#   placement modes breach the measured MemAvailable floor, and the fourth (the
#   one specced here) depends on io_uring working inside an unprivileged
#   container on a kernel where
#       /proc/sys/kernel/apparmor_restrict_unprivileged_io_uring = 1
#   I could not test that without starting a container, which I am refused.
# =============================================================================

set -euo pipefail

# -----------------------------------------------------------------------------
# NAME -- checked for collision, twice, across ALL container states
# -----------------------------------------------------------------------------
#   `docker ps -a --format '{{.Names}}'` at 03:38Z and again at 03:50Z returned
#   exactly four names:
#       qwen38-flash                        (Up 2 hours   -- THE LIVE ENGINE)
#       qwen38-flash-retained-654c40bdb5f6  (Exited, 3 weeks)
#       qwen38-flash-rollback-ee687353b1c1  (Exited, 13 days)
#       t194-provenance                     (Created, never started)
#   grep -cx qwen38-standin-194 over that list = 0 on both reads.
#   NO COLLISION.  Nothing has to be removed, which matters because `docker rm`
#   is refused on this box.
NAME=qwen38-standin-194b

# -----------------------------------------------------------------------------
# IMAGE -- pinned BY DIGEST, because the dated alias DOES NOT EXIST locally
# -----------------------------------------------------------------------------
#   CORRECTION TO THE BRIEF.  It said to prefer the dated alias
#   nightly-20261015.  THAT ALIAS IS NOT PRESENT.  Measured:
#       docker images -a --digests  ->  repository eugr/spark-vllm-b12x, the
#                                       TAG COLUMN IS <none>
#       docker inspect <id> --format '{{json .RepoTags}}'  ->  []
#       docker inspect eugr/spark-vllm-b12x  ->  "no such object"
#   The ONLY local reference is the digest.  Resolving by digest also makes the
#   latest-rolls-daily problem moot, which was the point of wanting an alias.
#   If you want the dated alias, create it yourself first (an image op, not a
#   container op):
#       docker tag sha256:a7f76ae9f18c... eugr/spark-vllm-b12x:nightly-20261015
#   Verified properties of this image (docker inspect, 03:38Z):
#       Id          sha256:a7f76ae9f18c7701c9cde5f72c606393d9a21ca94dd8e53b27589935f64fcbe2
#       Size        18186256536 B = 16.94 GiB   (brief's 16.94 GiB CONFIRMED)
#       Entrypoint  ["/opt/nvidia/nvidia_entrypoint.sh"]
#       Cmd         null                        (brief CONFIRMED)
#       WorkingDir  /workspace/vllm
#       vLLM        0.1.dev21830+g8244d1c44.d20261015   (live: 0.1.dev20073+g8e685d198)
#       torch       2.13.0+cu130                 (cuda 13.0, driver 580.173.02)
#   Because the entrypoint ends with exec "$@" and Cmd is null, the WHOLE
#   `vllm serve` line must be the container command.  Token layout:
#   1 Entrypoint + 43 Cmd.  (Live is 2 Entrypoint ["vllm","serve"] + 41 Cmd
#   = 43 argv tokens.  The 43 Cmd tokens are asserted at the bottom.)
IMAGE='eugr/spark-vllm-b12x@sha256:03a956544e9f9b4b7ba91690469fbe7848bdbef29a7d2e0f5788368467bb3595'

# -----------------------------------------------------------------------------
# MODEL -- the SNAPSHOT PATH, not the repo id.  THIS IS A CORRECTION.
# -----------------------------------------------------------------------------
#   The brief says the checkpoint is "already in the local hub cache".  The
#   BLOBS and the SNAPSHOT are there, but the cache entry is INCOMPLETE:
#       ls .../models--nvidia--Qwen3.8-Flash-Next-FP4-Local/
#          -> blobs  snapshots  trees          <-- NO refs/ DIRECTORY
#       ls .../models--nvidia--Qwen3.8-Flash-Next-FP4-Local/refs/
#          -> No such file or directory
#   Control, the LIVE repo, same command:
#       ls .../models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/refs/
#          -> main        and  cat main -> 7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd
#   With HF_HUB_OFFLINE=1, resolving a repo id at its DEFAULT revision reads
#   refs/main to get the commit, then snapshots/<commit>/.  The live engine's
#   own boot log shows that rewrite happening (arg_utils.py:813, "HF_HUB_OFFLINE
#   is True, replace model_id [...] to model_path [...snapshots/7c4f1bc...]").
#   With no refs/main there is nothing for that lookup to read, so passing the
#   repo id risks a resolution failure at startup.
#   Passing the directory instead takes the local path entirely --
#       default_loader.py:182   is_local = os.path.isdir(model_name_or_path)
#   -- and the index's relative refs resolve under it (see the tensors/ note).
#   It also pins the exact snapshot the brief named, which a repo id would not.
#   This is the IN-CONTAINER path, via the HF cache bind below.
MODEL='/root/.cache/huggingface/hub/models--nvidia--Qwen3.8-Flash-Next-FP4-Local/snapshots/b9ce18a6887e18c089fdea8509a33e63429a3300'
#   Measured contents of that snapshot (find -L, 03:44Z):
#       33 files, 102262310289 B = 95.24 GiB    (brief's ~95.24 GiB CONFIRMED)
#       21 *.safetensors, 102192011716 B = 95.17 GiB
#       safetensors HEADER SUM (exact tensor bytes) = 102138950916 B = 95.12 GiB
#       config.json: quant_algo=MIXED_PRECISION, kv_cache_quant_algo=None,
#                    architectures=['Qwen4ExpForConditionalGeneration'],
#                    model_type=qwen4_exp, ple_embedding_dtype=nvfp4
#       (brief's "both already NVFP4, quant format does not change" CONFIRMED)
#   NOTE the shards live in a tensors/ SUBDIRECTORY, which the live checkpoint
#   does not have.  This is SAFE.  I read the new build's own loader:
#   default_loader.py:258-273 -- when model.safetensors.index.json exists,
#   hf_weights_files is built as os.path.join(hf_folder, filename) over the
#   index's weight_map values, each guarded by os.path.isfile().  glob.glob is
#   only the else branch, taken when there is NO index.  The index is present
#   and its 21 refs are all tensors/model-000NN-of-00021.safetensors.  All 21
#   resolve: my header reader opened every one, missing=0.

# -----------------------------------------------------------------------------
# GPU MEMORY UTILISATION -- DERIVED, NOT INHERITED.  0.672, not live's 0.700.
# -----------------------------------------------------------------------------
#   GB10 HAS UNIFIED MEMORY: "GPU memory" and system memory are THE SAME BYTES.
#   Proven two independent ways, both measured tonight:
#     (i)  the live engine's own line, gpu_worker.py:919, CURRENT boot
#          (10-16 02:08:08):  "Free memory on device (112.12/121.63 GiB)"
#     (ii) /proc/zoneinfo managed pages, DMA 158382 + Normal 31725420
#          = 31883802 pages x 4096 B = 121.63 GiB  ==  MemTotal 127535208 kB
#   The device total IS MemTotal.  Therefore every GiB handed to
#   --gpu-memory-utilization is a GiB SUBTRACTED FROM MemAvailable, 1:1.  There
#   is no separate VRAM to spend.  This is exactly why ruling (d) keys to
#   MemAvailable and NOT to --memory: the cgroup charges only 9.00 GiB
#   (memory.current, 03:50Z) while the device holds 82.12 GiB (nvidia-smi).
#   The cgroup cap is not the binding constraint and never was -- the live tree
#   says so itself, in live_plan.py near the GMU comment block:
#     "--memory caps the container's host-RAM cgroup, while
#      --gpu-memory-utilization is vLLM's share of the unified device pool"
#
#   THE INSTRUMENT.  gpu_worker.py:919, the CURRENT boot.  (NOT the log head:
#   `docker logs qwen38-flash` carries 31 boots back to 10-02; I sliced from the
#   last "non-default args" line, 255416 of 259118.  The head would have given
#   me a 10-02 boot and I would not have known.)
#     "Free memory on device (112.12/121.63 GiB) on startup. Desired GPU memory
#      utilization is (0.7, 85.14 GiB). Actual usage is 75.3 GiB for consumed
#      memory (weights + non-torch), 1.92 GiB for peak activation, and 0.03 GiB
#      for CUDAGraph memory."
#     "Available KV cache memory: 7.92 GiB"
#     "GPU KV cache size: 615,204 tokens, Maximum concurrency for 262,144
#      tokens per request: 2.35x"
#
#   TERMS, each with its instrument and its assumption:
#
#     D = 121.63 GiB   device total.  MEASURED, two instruments (above).
#                      Assumption: none.
#
#     T =  26.82 GiB   the PLE n-gram table, OFF-DEVICE.
#                      MEASURED EXACTLY, and IDENTICAL in both checkpoints:
#                      summing safetensors header byte-ranges for tensors
#                      matching /ngram_embedding\.shard_/ gives
#                        live: 256 tensors, 28800138240 B = 26.82 GiB
#                        new : 256 tensors, 28800138240 B = 26.82 GiB
#                      BYTE-FOR-BYTE EQUAL.  Corroborated by config.json:
#                      ngram_vocab_size_base 20000000, ngram_size 3,
#                      heads_per_ngram 8, split_ngram_parts 128,
#                      ple_embed_dim 2560, ple_embedding_dtype nvfp4,
#                      make_ngram_vocab_size_divisible_by 128,
#                      ple_layer_ids [2] -- ALL IDENTICAL between the two
#                      configs.  So the new table's size is NOT an assumption;
#                      it is a measurement.  Also matches the live log's own
#                      "mmap table attached (320001536 rows x 90 B = 26.82 GiB)".
#
#     W =  68.30 GiB   NEW on-device weights = 95.12 (header sum) - 26.82 (T).
#                      Assumption: exactly the ngram shards go off-device and
#                      everything else goes on.  VALIDATED on the live pair:
#                        98.53 - 26.82 = 71.71 GiB on-device, and then
#                        75.30 (measured consumed) - 71.71 = 3.59 GiB = N.
#                      The closure is clean, which is the evidence for it.
#
#     N =   3.59 GiB   non-torch (CUDA context, NCCL, FlashInfer workspaces).
#                      DERIVED from the live closure above.
#                      *** THIS IS THE WEAKEST TERM. ***  The new build is
#                      ~1,757 commits newer with a different FlashInfer, so N
#                      could move.  Sensitivity: +/-1 GiB on N moves the GMU by
#                      -/+0.008.  Check it against the boot's own line (item 5).
#
#     A =   1.92 GiB   peak activation.  MEASURED.  Assumption: unchanged,
#                      because max-num-batched-tokens 2048, max-num-seqs 4 and
#                      max-model-len 262144 are all unchanged.  New kernels
#                      could still move it.
#
#     G =   0.03 GiB   CUDAGraph.  MEASURED.  Capture sizes [1,2,3,4] unchanged
#                      (MTP off, K=0).
#
#     K =   7.92 GiB   KV cache.  A CHOICE, NOT A DERIVATION: hold KV EQUAL to
#                      live so the two boots are comparable.  The stand-in's
#                      job is comparison, not improvement.
#
#   ARITHMETIC:
#       GMU = (W + N + A + G + K) / D
#           = (68.30 + 3.59 + 1.92 + 0.03 + 7.92) / 121.63
#           = 81.76 / 121.63
#           = 0.67220
#   ->  0.672
#
#   Shrink check against the brief: the live device budget at 0.700 was
#   85.14 GiB with consumed 75.30; new consumed is 71.89 (= W+N).  Device-side
#   shrink 75.30 - 71.89 = 3.41 GiB, and the checkpoint header sums differ by
#   98.53 - 95.12 = 3.41 GiB.  The brief's "weights shrink ~3.3 GiB" is right;
#   measured exactly it is 3.41 GiB.
#
#   WHY NOT INHERIT 0.700?  At 0.700 the budget is 85.14 GiB, so KV would be
#   85.14 - 71.89 - 1.92 - 0.03 = 11.30 GiB, i.e. +42.7% KV.  That is SAFE
#   against the floor (MemAvailable ~21.7 GiB) but it changes the prefix-cache
#   working set and CONFOUNDS the comparison the stand-in exists to make.
#   0.700 is safe; it is not derived.
#
#   TRIPWIRE NOTE -- and a CORRECTION to the brief.  The brief cites
#   live_plan.py:89 as the 0.700 baseline-drift tripwire.  THAT LINE NUMBER IS
#   WRONG.  Line 89 of /home/ryan/Repos/Hexapod/deploy/model-performance-d9d10/
#   live_plan.py (mtime 2026-10-03T04:39:56Z) is
#       config['Env'] = env_map(config.get('Env'))
#   inside behavior().  The tripwire is now a DATED TABLE, not a constant:
#       live_plan.py:41-51   GMU_BASELINES = {'2026-10-02': '0.700',
#                                             '2026-09-22': '0.753'}
#       live_plan.py:52      GMU_REVIEWED = GMU_BASELINES['2026-10-02']
#       live_plan.py:109     def proposed_args(args, gmu=GMU_REVIEWED)
#       live_plan.py:126     need(gmu in GMU_BASELINES.values(), ...)
#       live_plan.py:132-134 fixed['--gpu-memory-utilization'] = gmu; drift check
#   The SUBSTANCE of the brief is correct -- 0.700 is a fail-closed drift
#   tripwire -- but the referent moved.  That file's own comment says it:
#   "GREP THOSE SYMBOLS, never a line number".  I did not run live_plan.py in
#   any mode; I read it.  A stand-in at 0.672 WILL trip that tooling, correctly,
#   because 0.672 is not a reviewed baseline.  Adding a dated GMU_BASELINES
#   entry is the repair, and it is Ryan's to make in the same push as the argv.
GMU=0.676
#: 2026-10-16T05:3xZ, REVISED from 0.672 on the engine's OWN boot line after the
#: docker daemon restart. The non-torch term is NOT a constant: 3.59 GiB on the
#: 01:59Z boot and 3.12 on the 05:20Z boot, same image. 0.676 takes the LARGER N
#: (so a wrong guess fails at KV allocation, which is cheap, rather than at
#: inference) and matches KV to this boot's 8.39 GiB rather than the earlier
#: 7.92, so the two engines are compared like for like.

# -----------------------------------------------------------------------------
# PLE TABLE PLACEMENT -- NVMe (b12x io_uring), NOT tmpfs.  SEE THE ARITHMETIC.
# -----------------------------------------------------------------------------
#   The ruling: boot 1 takes the build's tmpfs default if the derived GMU leaves
#   MemAvailable above the printed floor; otherwise an NVMe directory as today.
#   THE MEASUREMENT SELECTS NVMe.  Not narrowly -- tmpfs does not fit at all.
#
#   PRINTED FLOOR:  MemAvailable >= 8.0 GiB        HARD ABORT at 4.0 GiB
#
#   Host-side non-available constant, MEASURED BY CLOSURE on the live box:
#       H = D - GPU_actual - MemAvailable
#         = 121.63 - 82.12 - 24.71 = 14.80 GiB
#     GPU_actual 82.12 GiB = nvidia-smi sum 82519 + 288 + 754 + 504 + 18 + 6
#     MiB = 84089 MiB.  MemAvailable 24.71 GiB measured 03:50:24Z.
#     H reproduces today exactly BY CONSTRUCTION; its assumption is that H is
#     unchanged across the swap.  Two reasons it should FALL rather than rise
#     (both left unclaimed, so the number stays conservative): the old build's
#     separate PleOffloadWorker process (RSS 1.38 GiB) does not exist in the new
#     build, and my own session (RSS 0.61 GiB) will be gone.
#
#   SIDE A -- tmpfs (VLLM_PLE_TABLE_MEMORY=shared, dir /dev/shm/vllm-ple):
#     /dev/shm CAPACITY IS NOT THE CONSTRAINT.  Measured (df -B1, findmnt):
#         tmpfs on /dev/shm, rw,nosuid,nodev,inode64
#         total 65298026496 B = 60.81 GiB   (= MemTotal/2)
#         used   4209745920 B =  3.92 GiB
#         FREE  61088280576 B = 56.89 GiB   -- would hold 26.82 GiB TWICE OVER
#     A naive `df /dev/shm` check says "plenty of room" and is WRONG.  The
#     constraint is MemAvailable, because a tmpfs table occupies its bytes
#     outright: it is Shmem, not page cache, and cannot be reclaimed.
#     Floor-respecting device ceiling, with 26.82 GiB of Shmem taken:
#         D - T - H - floor = 121.63 - 26.82 - 14.80 - 8.0 = 72.01 GiB
#     Device demand BEFORE A SINGLE KV BYTE:
#         W + N + A + G     = 68.30 + 3.59 + 1.92 + 0.03 = 73.84 GiB
#     73.84 > 72.01.  *** THE FLOOR IS BREACHED BY 1.83 GiB BEFORE ANY KV CACHE
#     IS ALLOCATED. ***  For completeness:
#         at minimum viable KV (3.37 GiB, one max-model-len request):
#             MemAvailable = 121.63 - 77.21 - 26.82 - 14.80 =  2.80 GiB  FAIL
#         at live-equal KV (7.92 GiB):
#             MemAvailable = 121.63 - 81.76 - 26.82 - 14.80 = -1.75 GiB  FAIL
#     There is NO GMU at which tmpfs clears the floor.  Not a close call.
#     The same arithmetic rejects VLLM_PLE_TABLE_MEMORY=ram: "ram" and "shared"
#     both resolve to b12x "mapped_host" and both cost the same 26.82 GiB;
#     "shared" additionally cudaHostRegister-PINS them, so they are not even
#     swappable.
#
#   SIDE B -- NVMe (VLLM_PLE_TABLE_MEMORY=disk, b12x "io_uring"):
#     Table costs 0 device bytes and ~0 host bytes.
#         MemAvailable = D - (W+N+A+G+K) - H
#                      = 121.63 - 81.76 - 14.80
#                      = 25.07 GiB       >= 8.0 floor, margin +17.07 GiB
#     SELECTED.
#
#   FOUR CORRECTIONS to the ruling's premises, all read from THIS IMAGE's own
#   source.  I extracted it read-only with `docker cp` from the pre-existing,
#   never-started t194-provenance container; no container was created or run.
#
#   (1) TMPFS IS NOT THE BUILD'S DEFAULT, and the real default is WORSE.
#       vllm/models/qwen4_exp/nvidia/b12x_ple.py:92-113,
#       _resolve_ple_table_memory(additional_config, embedding_dtype):
#           table_memory = envs.VLLM_PLE_TABLE_MEMORY         # default None
#           if table_memory is None:
#               if envs.is_set("VLLM_PLE_CPU_OFFLOAD"):
#                   return "mapped_host" if envs.VLLM_PLE_CPU_OFFLOAD else "device"
#               return "io_uring" if embedding_dtype == "bfloat16" else "device"
#           if table_memory in ("ram","shared"): return "mapped_host"
#           if table_memory == "disk":           return "io_uring"
#           if table_memory == "device":         return "device"
#       The call sites pass config.ple_embedding_dtype -- ple_layer.py:148-150
#       and model.py:894-897 -- and that value is MEASURED as "nvfp4" in BOTH
#       config.json files.  So with nothing set at all the resolution is
#       "device": the whole 26.82 GiB ON THE GPU.  Device demand is then
#       68.30+26.82+3.59+1.92+0.03 = 100.66 GiB before KV, leaving
#       MemAvailable 121.63-100.66-14.80 = 6.22 GiB BEFORE KV -- below the floor
#       already.  /dev/shm/vllm-ple is only the default DIRECTORY, used when
#       VLLM_PLE_TABLE_MEMORY=shared is chosen EXPLICITLY (envs.py:234 and
#       ple_shared_table.py:79 DEFAULT_DIRECTORY).  It is not a default MODE.
#
#   (2) "shared" IS PINNED, NOT CACHE.  ple_shared_table.py module docstring:
#       "The directory must be tmpfs (or another shmem-backed file system): the
#        CUDA driver refuses to pin MAP_SHARED pages of ordinary file systems."
#       The pages are cudaHostRegister'd, so they are neither reclaimable nor
#       swappable.  Relevant context: this box is ALREADY 5.77 GiB into swap
#       (SwapTotal 16.00 GiB, SwapFree 10.23 GiB), and df and Shmem disagree by
#       3.29 GiB, which is tmpfs already paged out.  A 26.82 GiB table is bigger
#       than the whole swap device.
#
#   (3) "shared" BUYS NOTHING HERE.  Its stated purpose, same docstring:
#       "Several TP1 replicas of Qwen3.8-Flash-Next on one host can serve one
#        CPU-resident copy of the n-gram table instead of one cudaHostAlloc copy
#        per process (26.8 GiB for the NVFP4 checkpoint)."
#       We run ONE replica: --tensor-parallel-size 1, one container, and the old
#       build's separate PleOffloadWorker process does not exist in this image.
#       N=1.  The mode's entire benefit is zero; its cost is 26.82 GiB.
#
#   (4) THERE IS NO ~27 GiB REBUILD IN THE SELECTED MODE.  The brief says to
#       assume one.  In io_uring mode the table is read IN PLACE FROM THE
#       CHECKPOINT SHARDS:
#         b12x_ple.py:840-857   source = get_file_tensor_source(loaded_weight)
#                               disk_table.add_shard(shard_index, source.path,
#                                                    source.offset, scale=...)
#         .../b12x/sequence/ple_embedding/_disk.py:60-63
#                               add_shard(self, shard_index, path, offset, ...)
#         .../ple_embedding/__init__.py docstring -- "io_uring uses DiskTable
#                               with O_DIRECT to stage only the current batch."
#         model.py:893-899      in io_uring mode checkpoint_file_weight_filter
#                               returns _is_file_backed_ple_weight, so the
#                               ordinary loader SKIPS those 256 shards.
#       The existing 26.82 GiB packed_u8 at
#         /home/ryan/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4/
#       (28800138240 B, mtime 2026-09-21) is an artifact of the OLD
#       vllm/v1/ple_offload/ architecture.  THAT PACKAGE DOES NOT EXIST IN THIS
#       IMAGE: `docker cp` of v1/ple_offload/{worker,connector,protocol}.py all
#       returned "Could not find the file ... in container t194-provenance".
#       Nothing in the new build reads it.  Leave it; it is 27 GiB of dead NVMe,
#       not a rebuild.  A rebuild WOULD happen in "shared" mode (populating
#       <key>/weight.bin) -- but "shared" is the mode the floor rejects.
#
#   WHAT THIS CHANGES ABOUT LATENCY, and it is the point of boot 1.  O_DIRECT
#   BYPASSES THE PAGE CACHE.  So the failure mode measured at -98.0% earlier
#   tonight -- a bulk write evicting the table -- CANNOT OCCUR, because there is
#   no cache to evict.  But PLE lookups become synchronous NVMe reads on every
#   batch, which is a DIFFERENT latency characteristic from today's evictable
#   mmap (live log worker.py:561 "mmap table attached ... [MADV_RANDOM]" and
#   worker.py:549 "zero-copy, file-backed, evictable").  I am NOT predicting it
#   is faster or slower.  MEASURE IT; do not assume it.
#   For context, the table is essentially cold on NVMe right now anyway:
#   mincore over the packed table gives 76,182 of 7,031,284 pages resident
#   = 1.08% = 0.29 GiB of 26.82 GiB.

# -----------------------------------------------------------------------------
# BLOCKER: io_uring under AppArmor -- READ BEFORE STARTING
# -----------------------------------------------------------------------------
#   Measured on the host, 03:48Z:
#       /proc/sys/kernel/apparmor_restrict_unprivileged_io_uring = 1
#       /proc/sys/kernel/io_uring_group                          = -1  (unset)
#       /proc/sys/kernel/io_uring_disabled                       = 0   (enabled)
#       docker info SecurityOptions = [apparmor, seccomp profile=builtin, cgroupns]
#       docker version 29.2.1
#       live container: Privileged=false, CapAdd=["CAP_SYS_NICE","CAP_SYS_PTRACE"]
#   With that restriction set to 1, creating an io_uring instance requires
#   CAP_SYS_ADMIN in the task's own user namespace, or membership of
#   io_uring_group, which is unset.  The container has NEITHER.  So
#   io_uring_setup(2) may be refused with EPERM inside the container, and the
#   selected PLE mode would fail at startup.
#
#   *** I COULD NOT TEST THIS. ***  Testing it means starting a container, which
#   I am refused.  This is an UNRESOLVED UNCERTAINTY, not a cleared risk, and it
#   is the single most important thing in this file.
#
#   If it fails you will see it at startup, in the worker's traceback, as an
#   EPERM / "Operation not permitted" out of io_uring_setup, or as an
#   ImportError "Qwen4Exp requires b12x.sequence.ple_embedding".  That is the
#   CHEAP kind of failure -- it fails before serving a single token.
#
#   THE FALLBACKS ARE ALL BAD AND NONE OF THEM IS MINE TO CHOOSE:
#     - --cap-add SYS_ADMIN or --security-opt apparmor=unconfined would very
#       likely fix it and are SECURITY REGRESSIONS on a box with --network host
#       and 4 routable global IPv6 addresses.  I am not specifying either.
#     - sysctl kernel.apparmor_restrict_unprivileged_io_uring=0 needs sudo,
#       which I am refused, and is host-wide.
#     - falling back to device/ram/shared mode breaches the printed floor (the
#       arithmetic is above).
#   So: if io_uring is refused in the container, BOOT 1 AS SPECCED IS NOT
#   BOOTABLE, and the next move is a decision about the box, not about argv.

# =============================================================================
# ARGS -- assembled in sections, run once at the bottom
# =============================================================================
ARGS=()

# --- NAME --------------------------------------------------------------------
ARGS+=( --name "$NAME" )

# --- RUNTIME / DEVICE: copied from the live container verbatim ---------------
#   Live HostConfig, measured: Runtime=runc, DeviceRequests=[{Count:-1,
#   Capabilities:[[gpu]]}], CapAdd=[CAP_SYS_NICE,CAP_SYS_PTRACE],
#   SecurityOpt=[label=disable], Ulimits=[memlock -1/-1, stack 64MiB].
#   Unchanged: a stand-in that differs in runtime plumbing is not a stand-in.
ARGS+=( --gpus all )
ARGS+=( --runtime runc )
ARGS+=( --cap-add CAP_SYS_NICE )
ARGS+=( --cap-add CAP_SYS_PTRACE )
ARGS+=( --security-opt label=disable )
ARGS+=( --ulimit memlock=-1:-1 )
ARGS+=( --ulimit stack=67108864:67108864 )

# --- NETWORK: host, same as live.  This is WHY --host 127.0.0.1 matters. -----
ARGS+=( --network host )

# --- IPC: host, same as live.  LOAD-BEARING, and not for the obvious reason. -
#   With --ipc host, Docker shares the HOST /dev/shm (60.81 GiB) and IGNORES
#   --shm-size.  Without it, /dev/shm inside the container is the live
#   container's ShmSize: 67108864 B = 64 MiB.  Evidence that the container does
#   write the host's /dev/shm: cuda.shm.0.fb.1 there has mtime
#   2026-10-16 02:07, which is the minute the live worker registered
#   (worker.py:582 at 02:07:45).  That is INFERENCE FROM MTIME, not a direct
#   observation -- marked as such.  We are not using /dev/shm for the PLE table,
#   but CUDA and torch use it regardless, so keep the live shape.
ARGS+=( --ipc host )

# --- MEMORY CAP: 96 GiB, UNCHANGED from live (103079215104 B) ----------------
#   Deliberately NOT re-derived.  It caps the container's HOST-RAM cgroup, which
#   tonight charges 9.00 GiB (memory.current) and peaked at 34.14 GiB
#   (memory.peak) while the device held 82.12 GiB.  It is not the binding
#   constraint; MemAvailable is.  The live tree makes the same call in
#   live_plan.py: tightening the cgroup while freeing device headroom "would be
#   an unrequested second change whose only effect is added OOM risk".
#   Note MemorySwap == Memory on live, i.e. container swap DISABLED
#   (memory.swap.max = 0).  Kept, so the engine cannot page itself out.
ARGS+=( --memory 103079215104 )
ARGS+=( --memory-swap 103079215104 )

# --- RESTART POLICY: NO ------------------------------------------------------
#   Live is unless-stopped.  The stand-in MUST NOT be, for two reasons: a failed
#   boot would respawn and drag 95 GiB back through NVMe in a loop while the
#   brain is trying to run; and you must be able to stop this and bring the live
#   engine back without racing a supervisor.
ARGS+=( --restart no )

# --- MOUNTS: 2, not 3.  THIS DEPARTS FROM THE BRIEF; reason below. ----------
#   Live has 12.  Nine patched-module binds are DROPPED per the ruling: eight
#   target paths that do not exist in this image (my docker cp of each returned
#   "Could not find the file"), and the model is native here at
#   vllm.models.qwen4_exp, whose package I extracted -- 40 .py files including
#   nvidia/ple_layer.py, nvidia/b12x_ple.py and nvidia/ple_shared_table.py.
#   The brief says the stand-in should have 3 mounts.  I SPEC 2.
#   The twelfth live mount is
#       .../draft_vocab_en_code_47k.txt -> /root/draft_vocab.txt (ro)
#   Its only consumer is VLLM_MTP_DRAFT_VOCAB, which is NOT A KNOB in this
#   build: grep -i draft_vocab over the image's own envs.py = 0 occurrences
#   (control: VLLM_PLE_CPU_OFFLOAD = 2 occurrences, same file, same grep).  The
#   LIVE ENGINE'S OWN LOG already says so on the current boot:
#       "WARNING envs.py:2224 Unknown vLLM environment variable detected:
#        VLLM_MTP_DRAFT_VOCAB"
#   and MTP is off for boot 1 anyway.  A bind whose only consumer does not exist
#   is exactly what survives a swap and misleads the next reader, so it goes.
#   If you want the brief's 3, add it back -- it is read-only and harmless
#   either way.  I am recording the reason, not hiding the choice.
ARGS+=( -v /home/ryan/.cache/huggingface:/root/.cache/huggingface )
ARGS+=( -v /home/ryan/.cache/vllm:/root/.cache/vllm )

#   The three autotune caches the model card mounts and this spec originally did
#   not. Without them the tune is discarded at every boot, so the FIRST-boot
#   timeout above becomes the EVERY-boot timeout and no run is ever warm.
#   flashinfer (64M) and .triton (62M) already exist on the host; .cache/b12x
#   was created empty for this run.
ARGS+=( -v /home/ryan/.cache/flashinfer:/root/.cache/flashinfer )
ARGS+=( -v /home/ryan/.triton:/root/.triton )
ARGS+=( -v /home/ryan/.cache/b12x:/root/.cache/b12x )

# --- ENV: 7 names.  Live passes 10; 3 are dead and 1 is superseded. ---------
#
#   KEPT FOR SECURITY.  The engine runs --network host, so these keep vLLM's own
#   socket bindings on loopback.  Measured listener census, 03:47Z:
#       37 TCP listeners total; 34 IPv4, 3 IPv6.
#       IPv6: [::1]:631, [::]:22, *:3389  ->  2 non-loopback.
#       4 global-scope IPv6 ADDRESSES on this host (2001:569:be2a:2700:...).
#   >>> CORRECTION: the brief says "the 22 global-IPv6 listeners".  22 DOES NOT
#   REPRODUCE from any denominator I could find: 3 IPv6 listeners, 2 of them
#   non-loopback, 4 global IPv6 addresses, 7 IPv6 addresses of any scope, 37 TCP
#   listeners.  The RATIONALE still holds and is stronger than the count: this
#   box has 4 ROUTABLE GLOBAL IPv6 ADDRESSES and the container is on the host
#   netns, so anything bound to :: or 0.0.0.0 is reachable off-box.  Keep these.
ARGS+=( -e VLLM_HOST_IP=127.0.0.1 )
ARGS+=( -e GLOO_SOCKET_IFNAME=lo )

#   KEPT, AND MUST BE PASSED EXPLICITLY: the new image's own Config.Env sets
#   NEITHER HF_HOME NOR the offline flags.  It sets only VLLM_BASE_DIR=
#   /workspace/vllm and VLLM_WSL2_ENABLE_PIN_MEMORY=1.  Without these the engine
#   would try to reach the Hub, and with --network host it could.
ARGS+=( -e HF_HOME=/root/.cache/huggingface )
ARGS+=( -e HF_HUB_OFFLINE=1 )
ARGS+=( -e TRANSFORMERS_OFFLINE=1 )

#   KEPT: still a knob in this build (envs.py:371 default None, plus two
#   references at 2415-2416).  Live passes 1 and the live log confirms it took
#   effect: "gpu_worker.py:500 Using V2 Model Runner".
ARGS+=( -e VLLM_USE_V2_MODEL_RUNNER=1 )

#   THE PLE PLACEMENT CONTROL -- the whole of item 3 reduces to this line.
#   "disk" resolves to b12x "io_uring" (b12x_ple.py:106-107): the table is read
#   in place from the checkpoint shards with O_DIRECT -- 0 device bytes, 0
#   pinned host bytes, no rebuild.  The ONLY one of the four modes that clears
#   the 8.0 GiB floor.
ARGS+=( -e VLLM_PLE_TABLE_MEMORY=disk )

# -----------------------------------------------------------------------------
# VLLM_ENGINE_READY_TIMEOUT_S -- raised, because the default KILLS this boot
# -----------------------------------------------------------------------------
#   envs.py:27 defaults it to 600 and the accessor is :872-873. The live engine
#   sets it ZERO times, so it has always run on the default -- which was fine,
#   because the old image does no autotuning. This build does: another Spark
#   owner's notes report the 600 s default being passed by a ~135 s load plus
#   b12x autotuning, with the engine killed MID-TUNE. A kill mid-tune is the
#   expensive failure, because the tune is then also not cached.
ARGS+=( -e VLLM_ENGINE_READY_TIMEOUT_S=3600 )

#: ATTEMPT 2, 2026-10-16T05:3xZ. Attempt 1 died at ple_layer.py before a token:
#:   NotImplementedError: PLE format 'nvfp4' requires the b12x execution backend
#: uses_b12x() (backend.py) is TRUE only when kernel_config.linear_backend or
#: .moe_backend == "b12x"; both defaulted to "auto" and auto did NOT pick b12x.
#: On the b12x path ple_layer.py:131 then REQUIRES this layout, so it is not
#: optional decoration -- it is the second half of the same requirement. The
#: model card sets it and this spec had dropped the whole B12X/VLLM family as
#: "knobs we do not set", which is exactly what failed.
ARGS+=( -e VLLM_SSM_CONV_STATE_LAYOUT=DS )

#   DROPPED, all three confirmed 0-occurrence in this build's envs.py, and all
#   three already warned about by the LIVE engine on its current boot
#   ("Unknown vLLM environment variable detected: ..."):
#       VLLM_PLE_PACKED_TABLE_DIR, VLLM_PLE_OFFLOAD_STEP_TIMEOUT,
#       VLLM_MTP_DRAFT_VOCAB
#
#   DROPPED DELIBERATELY -- VLLM_PLE_CPU_OFFLOAD (live passes 1).  It is still a
#   knob (envs.py:169 default True, and 2425) but it is now a SECOND SPELLING of
#   the same decision, and reachable only when VLLM_PLE_TABLE_MEMORY is unset
#   (b12x_ple.py:100-102 tests envs.is_set()).  With TABLE_MEMORY=disk it is
#   dead code; dropping it makes TABLE_MEMORY the single unambiguous control.
#
#   NOT SET -- the four VLLM_PLE_SHARED_TABLE_* knobs.  They are read ONLY when
#   VLLM_PLE_TABLE_MEMORY=shared (b12x_ple.py:120-122 returns None otherwise),
#   which the floor arithmetic rejects.  Setting them would imply a mode we are
#   not using.

# --- IMAGE -------------------------------------------------------------------
ARGS+=( "$IMAGE" )

# =============================================================================
# THE 43 Cmd TOKENS
#   Entrypoint is /opt/nvidia/nvidia_entrypoint.sh with Cmd=null, ending
#   exec "$@", so the whole serve line is the command.  1 + 43.
# =============================================================================
CMD=()

CMD+=( vllm serve "$MODEL" )

# --- API SERVER ARGS ---------------------------------------------------------
#   VERIFIED PRESENT in this build.  Both are API-server args, not engine args,
#   which is why they show 0 occurrences in engine/arg_utils.py; they live in
#   vllm/entrypoints/launchers/cli_args.py --
#       :132  enable_prompt_tokens_details: bool = False
#       :105  enable_auto_tool_choice: bool = False
#       :448-449 raises TypeError if enable_auto_tool_choice and no
#                tool_call_parser, so the pair below must stay a pair.
CMD+=( --enable-prompt-tokens-details )

# --- SERVED NAME: THE BRAIN 404s ON ANY OTHER VALUE.  Do not touch. ----------
#   Confirmed live right now: GET /v1/models -> 200, data[0].id =
#   "qwen3.8-flash-next", root = "local-inference-lab/Qwen3.8-Flash-Next-NVFP4",
#   max_model_len 262144.  The root CHANGES at this swap (it becomes the new
#   snapshot path); the ID MUST NOT.
CMD+=( --served-model-name qwen3.8-flash-next )

# --- PARALLELISM: 1.  One GPU, one replica. ----------------------------------
#   Also the reason the "shared" PLE mode buys nothing (correction 3).
CMD+=( --tensor-parallel-size 1 )

# --- THE DERIVED GMU -- see the derivation above.  NOT 0.700. ----------------
CMD+=( --gpu-memory-utilization "$GMU" )

# --- BATCH SHAPE: unchanged from live ----------------------------------------
#   These three are what make A=1.92 GiB and G=0.03 GiB reusable terms in the
#   GMU derivation.  Change any one and the derivation above is void.
CMD+=( --max-num-seqs 4 )
CMD+=( --max-num-batched-tokens 2048 )
CMD+=( --max-model-len 262144 )

# --- KV CACHE DTYPE: fp8.  OUR EXPLICIT CHOICE, kept. -----------------------
#   NEITHER checkpoint declares a KV quant algo -- measured, both config files:
#   quantization_config.kv_cache_quant_algo = None.  So this is not derived from
#   the checkpoint and never was; it is ours.  KEEP IT, for three reasons:
#     (a) the 7.92 GiB -> 615,204 token figure that K rests on was measured AT
#         fp8, so changing it voids the GMU derivation;
#     (b) it is a drift tripwire in live_plan.py:127;
#     (c) bf16 KV would roughly halve the token count at the same bytes,
#         changing the brain's prefix-cache behaviour and confounding the
#         comparison.
#   Verified in the new parser: kv_cache_dtype, 11 occurrences in
#   engine/arg_utils.py.  The live log's cache.py:282 line confirms the upstream
#   message text is unchanged.
CMD+=( --kv-cache-dtype fp8 )

# --- MAMBA SSM CACHE DTYPE: bfloat16, kept.  LOAD-BEARING FOR BLOCK SIZE. ----
#   The live boot sets the attention block size FROM the mamba page size:
#     interface.py:915 "Setting attention block size to 1600 tokens to ensure
#     that attention page size is >= mamba page size."
#   The mamba page size depends on this dtype.  Change it and the block size
#   moves, which puts the brain's seal inside a block.  Hence: DO NOT TOUCH
#   BRAIN_PREFIX_BLOCK until you have READ the stand-in's own block-size line
#   (item 5, step 5).
#   Verified in the new parser: 3 occurrences in engine/arg_utils.py.
CMD+=( --mamba-ssm-cache-dtype bfloat16 )

# --- LOAD FORMAT: safetensors, kept. ----------------------------------------
#   Verified in the new parser: 4 occurrences in engine/arg_utils.py.  The new
#   checkpoint is safetensors-only, 21 shards plus an index.  It is also
#   REQUIRED by the selected PLE mode -- b12x_ple.py:844-848 raises
#     "File-backed PLE tables require safetensors weights from the b12x,
#      instanttensor, fastsafetensors, or safetensors loader"
CMD+=( --load-format safetensors )

# --- SAFETENSORS LOAD STRATEGY: lazy.  VERIFIED, and now LOAD-BEARING. -------
#   The brief asked me to verify this flag still exists in this build's parser
#   by reading the image's own vLLM source.  I DID, and IT DOES:
#       vllm/engine/arg_utils.py:1065
#           load_group.add_argument("--safetensors-load-strategy",
#                                   **load_kwargs["safetensors_load_strategy"])
#       vllm/engine/arg_utils.py:513-515 and :2063  (field + plumbing)
#       vllm/config/load.py:70-83  SafetensorsLoadStrategy, documented:
#           None  -> memory-mapped (lazy); auto-prefetch only on NFS
#           lazy  -> mmap from the file, no NFS auto-prefetch
#           eager -> whole file read into CPU memory upfront
#   The extract at /dev/shm/t194-image-extract was still present but did NOT
#   contain the parser; I pulled arg_utils.py and config/load.py out of the
#   image myself, read-only.  They are saved beside this file in ../imgsrc/.
#   This is the mmap path, so page-cache residency is a latency question -- but
#   ONLY for the 68.30 GiB of non-PLE weights now, because the PLE table goes
#   through O_DIRECT and bypasses the cache entirely.
#   It is ALSO load-bearing for the PLE mode: io_uring needs a FILE SOURCE
#   (path + offset) from the loader, which mmap preserves and the eager strategy
#   would destroy.  Note our filesystem is EXT4 (live log weight_utils.py:866,
#   "Filesystem type for checkpoints: EXT4"), so None and lazy behave
#   identically here; lazy is kept because it is EXPLICIT and immune to a future
#   NFS-detection surprise.
CMD+=( --safetensors-load-strategy lazy )

# --- CHUNKED PREFILL: kept (11 occurrences in the new arg_utils.py) ---------
#   Live log scheduler.py:246 confirms it with max_num_batched_tokens=2048.  It
#   is also what turns prefix caching on, which the mamba "align" cache mode and
#   therefore the block size depend on.
CMD+=( --enable-chunked-prefill )

# --- REASONING PARSER: qwen3.  VERIFIED STILL REGISTERED. -------------------
#   Read from the image's own vllm/reasoning/__init__.py:
#       _REASONING_PARSERS_TO_REGISTER["qwen3"] =
#           ("qwen3_engine_reasoning_parser", "Qwen3ParserReasoningAdapter")
#   37 parsers registered in that table; qwen3 is one of them.
CMD+=( --reasoning-parser qwen3 )

# --- TOOL CALLING: qwen3_coder.  VERIFIED STILL REGISTERED (package moved). --
#   The package MOVED: vllm/entrypoints/openai/tool_parsers/ does NOT exist in
#   this image (docker cp -> "Could not find the file").  It is now
#   vllm/tool_parsers/, and I read its registry:
#       _TOOL_PARSERS_TO_REGISTER["qwen3_coder"] =
#           ("qwen3_engine_tool_parser", "Qwen3EngineToolParser")
#   49 parsers registered; qwen3_coder and qwen3_xml both present.
#   THE FLAG NAME AND VALUE ARE UNCHANGED despite the package move.
CMD+=( --enable-auto-tool-choice )
CMD+=( --tool-call-parser qwen3_coder )

# --- EXECUTOR: mp, unchanged (8 occurrences in the new arg_utils.py) --------
CMD+=( --distributed-executor-backend mp )

# --- COMPILATION: byte-identical to live.  Do not touch. --------------------
#   mode 0 = CompilationMode.NONE (no inductor), FULL_DECODE_ONLY graphs,
#   capture sizes [1,2,3,4].  Those four sizes are the MTP-OFF (K=0) set and are
#   why G = 0.03 GiB in the derivation.
CMD+=( --compilation-config '{"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY","cudagraph_capture_sizes":[1,2,3,4]}' )

# --- SCHEDULING POLICY: priority --------------------------------------------
#   SILENTLY LOST ACROSS AN EARLIER SWAP FOR SEVEN BOOTS.  That is exactly why
#   it is written here explicitly, and why item 5 step 1 reads it back off the
#   boot's own serve line instead of trusting this file.  Verified present: 2
#   occurrences in the new engine/arg_utils.py, and it is a drift tripwire in
#   live_plan.py:129.
CMD+=( --scheduling-policy priority )

# --- LOGGING: kept ----------------------------------------------------------
#   enable-log-requests is 2 occurrences in the new arg_utils.py and is REQUIRED
#   by live_plan.py's check alongside --enable-prompt-tokens-details.  It is also
#   the only way the stand-in's per-request behaviour is comparable to the live
#   ledger.
CMD+=( --enable-log-requests )

# --- MULTIMODAL PROCESSOR CACHE: 0, unchanged (3 occurrences) ---------------
#   This model is multimodal (Qwen4ExpForConditionalGeneration over a Qwen3-VL
#   processor stack) and 0 keeps that cache from taking host RAM we have just
#   finished budgeting to the GiB.
CMD+=( --mm-processor-cache-gb 0 )

# --- BIND: 127.0.0.1 ONLY.  NEVER 0.0.0.0.  NEVER :: . ----------------------
#   With --network host there is no port namespace between this process and the
#   house LAN.  This flag IS the control that keeps the engine API off it.  And
#   the default is NOT loopback -- I read the new build's own
#       vllm/entrypoints/launchers/cli_args.py:260   host: str | None = None
#       vllm/entrypoints/launchers/cli_args.py:262   port: int = 8000
#   host=None binds every interface, so OMITTING --host PUBLISHES THE ENGINE.
#   Port 18300 also differs from the 8000 default, so omitting --port would 404
#   the brain as surely as a wrong served-model-name.
#   For contrast, these are the listeners that SHOULD be on the LAN and are not
#   the engine: 192.168.88.1:18792 and :18800 (the Pi head link), and
#   10.0.0.44:18792 and :18800.  The engine is 127.0.0.1:18300 and stays there.
CMD+=( --kernel-config '{"linear_backend":"b12x","moe_backend":"b12x"}' )

CMD+=( --host 127.0.0.1 )
CMD+=( --port 18300 )

# =============================================================================
# SELF-CHECK -- assert the token count, do not trust it
# =============================================================================
#   The expected layout, from the brief and confirmed against the live
#   container: 1 Entrypoint + 43 Cmd.  If this ever stops being 43, the argv
#   has drifted and the create must not run.
if [ "${#CMD[@]}" -ne 45 ]; then
    printf 'REFUSING: expected 45 Cmd tokens, built %d\n' "${#CMD[@]}" >&2
    printf '  %s\n' "${CMD[@]}" >&2
    exit 2
fi
printf 'Cmd tokens: %d (expected 45) -- OK\n' "${#CMD[@]}"

# MTP IS OFF.  There is NO --speculative-config here, by ruling.  Live runs K=0
# the same way (speculative_config=None in the live boot's EngineCore config
# line, and capture sizes [1,2,3,4]).  Do not add it for boot 1.
#
# NOT PRESENT, deliberately: --enforce-eager, --swap-space, --block-size,
# --num-gpu-blocks-override, and any explicit prefix-caching flag.  Live sets
# none of them and a stand-in that adds one is not a stand-in.  In particular DO
# NOT pass --block-size: the block size must be CHOSEN BY THE ENGINE from the
# mamba page size and then READ BACK (item 5 step 5), because that is the number
# BRAIN_PREFIX_BLOCK has to agree with.

# =============================================================================
# RUN IT -- after the live engine is stopped, and after you have read the
# io_uring blocker above.
# =============================================================================
docker create "${ARGS[@]}" "${CMD[@]}"
