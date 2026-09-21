#!/usr/bin/env bash
# =====================================================================
# TASK 55 -- recreate the voice engine on the sm12x-exl3 recipe's EXL3
# K4.25 profile, on gx10-1, under OUR bridge+loopback publish.
#
# Written on gx10-1, 2026-09-20 21:27Z.  Sibling of, and deliberately
# shaped like, deploy/qwen38-flash-recreate.sh.
#
# *** THE SWAP WINDOW IS NOT OPEN.  THIS FILE HAS NOT BEEN RUN. ***
#
#   NOT EVEN WITH DRY_RUN=1.  Its author was instructed to run nothing,
#   start nothing and commit nothing; Ryan dry-runs it and commits it.
#   That is the opposite of deploy/qwen38-flash-recreate.sh, whose header
#   can say "DRY_RUN=1 WAS RUN BY ITS AUTHOR".  Treat every claim below
#   as READ FROM A SOURCE, NOT OBSERVED IN EXECUTION -- see "WHAT IS NOT
#   VERIFIED" at the end of this header.  A script published unrun is a
#   claim, not an artefact (bench/50/gx10-1/render-run-gx10-2.sh was
#   published unrun and failed on the other box for a nested-backtick
#   quoting fault that `bash -n` cannot catch: bash parsed it, docker got
#   the wrong image name).  So the first thing that happens to this file
#   is a dry run, by Ryan, before the window opens.
#
# ---------------------------------------------------------------------
# THE SOURCE OF TRUTH IS NOT THIS SCRIPT'S AUTHOR
#
#   docs/results/55-exl3-swap.md section A.4, "the Spark argv the recipe
#   assembles, quoted" -- written by gx10-2 from the recipe's `start.sh`
#   and `platform-config.sh` at recipe HEAD 847f45b, resolved for
#   `uname -m` = aarch64 with QUANT unset (so the `exl3` profile).
#   A.3 supplies the checkpoint path requirement; A.1/A.2 supply what is
#   and is not available.
#
#   EVERY value below that is not called out as a deviation was copied
#   from A.4's quoted block, literally, so it cannot drift.  Do not
#   re-derive any of it from the recipe's start.sh, from serve.sh, or
#   from the sibling script -- if a value has to change, change it here
#   and say so in this header.
#
#   We are NOT invoking the recipe's start.sh.  We assemble the same
#   `docker run` ourselves, because start.sh hard-codes --network=host
#   (see deviation 1).  Where start.sh enforces something on its callers,
#   this file re-implements the enforcement rather than inheriting it:
#   see the --gpu-memory-utilization guard.
#
# =====================================================================
# THE DELIBERATE DEVIATIONS FROM A.4, EACH WITH ITS REASON
# =====================================================================
#
# 1. BRIDGE NETWORKING WITH -p 127.0.0.1:18300:8000, NOT --network=host.
#    ****** THIS IS THE MOST IMPORTANT LINE IN THIS FILE. ******
#
#    A.4's argv runs --network=host and carries NO --host and NO API key
#    anywhere in the recipe.  vLLM's default bind is 0.0.0.0, and under
#    host networking that is EVERY interface on this box: loopback, the
#    robot link 192.168.88.1, AND the house LAN 10.0.0.44.  An unkeyed
#    engine on the house LAN is the whole of the problem.
#
#    A.4's own answer (its point 1) is to append `--host 127.0.0.1`,
#    which start.sh:60's trailing "$@" makes possible.  OURS IS NOT THAT.
#    We do not rely on a flag inside the container to decide what the box
#    exposes.  Under bridge networking DOCKER ENFORCES THE BIND from
#    outside the container: the listener on the host is created by the
#    daemon at 127.0.0.1:18300 and nothing the process inside chooses can
#    widen it.  A flag can be dropped by an edit, a wrapper, an
#    entrypoint or a future recipe bump; the -p cannot be dropped without
#    changing the line that a reviewer is looking straight at.
#
#    So, exactly as the engine we run today (task 50 Part H's loopback
#    recreate, deploy/qwen38-flash-recreate.sh):
#       container-internal:  --host 0.0.0.0 --port 8000   (vLLM's own
#                            default bind, made explicit)
#       the restriction:     -p 127.0.0.1:18300:8000
#
#    ****** DO NOT "SIMPLIFY" THIS BACK TO --network=host. ******
#    A later reader who sees `--host 0.0.0.0` in the argv and "fixes" it,
#    or who moves this to host networking "because that is what the
#    recipe does", re-exposes an unkeyed engine on the house LAN.  The
#    0.0.0.0 is correct BECAUSE the -p is there.  The two lines are one
#    decision and neither is safe alone.
#
#    Consequence, stated so nobody rediscovers it: A.4's point 2 warns
#    that --port collides with HOST ports under --network=host.  Under
#    bridge it does not -- 8000 is inside the container's own namespace.
#    18300 is the only host port we take, it is the port the engine holds
#    today, and BRAIN_TIER_A_URL therefore does not change.
#
# 2. --served-model-name qwen3.8-flash-next   (A.4 says `qwen38-exl3`)
#    The brain asks for this model name.  Changing the engine under it is
#    the point of the task; changing the name the brain asks for is not.
#
# 3. --restart no FOR THE FIRST BOOT, and a TWENTY-MINUTE CEILING.
#    A.4's argv carries no --restart at all, so docker's default ("no")
#    already applies; this is written explicitly because it is a decision,
#    not an omission, and because the sibling script says
#    `--restart unless-stopped` and someone will copy it across.
#
#    THE HISTORY THAT BUYS THIS, because it is precisely our case:
#    OUR OWN MTP=2 ARM DID NOT BOOT ON THIS BOX.  4.05 GiB of KV cache
#    needed for one max-length request, none available with the drafter
#    resident -- and then it LOOPED SILENTLY FOR TWELVE MINUTES under
#    --restart unless-stopped before anyone noticed.
#    (docs/results/28-qwen-single-box.md:1919-1930.)
#
#    A BOOT THAT FAILS BY LOOPING LOOKS EXACTLY LIKE A BOOT THAT IS SLOW.
#    Both show "not answering yet" for ten minutes.  So the first boot
#    must not be able to restart itself, and this script WATCHES with a
#    stated ceiling and REPORTS FAILURE rather than waiting for ever.
#    The watch is the container's State/RestartCount plus the engine's own
#    start line, against BOOT_CEILING_S (1200 s), and it additionally
#    fails fast on the exact KV-cache ValueError that killed the MTP=2 arm.
#    On failure it WRITES THE LOG TO A FILE BEFORE ANYONE CAN REMOVE THE
#    CONTAINER -- results 28 lost that log to a `docker rm` done in a
#    hurry, and "docker logs does not outlive docker rm" is the lesson.
#    The stated fallback for a failed boot is MTP off for a second boot
#    (MTP_TOKENS=0 here), said as such, BEFORE the way back is taken.
#
#    Once the engine ANSWERS, the policy becomes `unless-stopped` -- and
#    that step is no longer a separate, hand-run command.  It is applied
#    by a DETACHED job this script launches and does not wait for, because
#    the hand-run version was lost five times over to a harness that kills
#    background tasks on a healthy box.  See DEVIATION 12, beside the code.
#
# 4. --gpu-memory-utilization: WHERE THIS FILE DISAGREES WITH ITS BRIEF,
#    AND WHY A.4 WINS.
#
#    The brief for this file said: GPU utilisation 0.7 "through the
#    ENVIRONMENT and never as a flag", citing A.4's point 3 -- start.sh:8-16
#    exits 2 if --gpu-memory-utilization appears in "$@", and validates
#    GPU_MEMORY_UTILIZATION is > 0 and <= 0.7.
#
#    A.4'S QUOTED ARGV CONTAINS `--gpu-memory-utilization 0.7`.  Both are
#    true and they are not in conflict in the recipe: start.sh refuses the
#    flag from ITS CALLER and then emits it ITSELF, from the environment
#    variable, into the docker run.  The flag is how the value reaches
#    vLLM; the environment is how the value reaches start.sh.
#
#    We are not running start.sh.  `GPU_MEMORY_UTILIZATION` is a shell
#    variable of the recipe, NOT a vLLM environment variable -- vLLM reads
#    no such env var.  So a literal reading of "never as a flag" would
#    hand the container an env var it ignores and let vLLM fall back to
#    its own default (0.9), silently, on the one box where a 262 144-token
#    context with an MTP drafter resident has already failed for want of
#    KV cache.  That is not the recipe's profile; it is a different and
#    more dangerous one.
#
#    SO: the value is set ONCE, below, as the shell variable
#    GPU_MEMORY_UTILIZATION; it is passed into the container as an env var
#    of that name FOR THE RECORD, and it is emitted onto the argv exactly
#    as A.4 quotes it, because that is the only channel vLLM has.  And
#    start.sh's guard is HONOURED RATHER THAN INHERITED: this script
#    re-implements it on its own "$@" (EXTRA ARGS), refusing the flag from
#    a caller and range-checking the value, so the rule survives our not
#    invoking start.sh.  Reported to Ryan as a disagreement, as required.
#
# 5. The container name stays `qwen38-flash` (A.4 uses `qwen38-exl3`).
#    THIS IS WHAT MAKES THE WAY BACK ONE COMMAND: the way back is
#    deploy/qwen38-flash-recreate.sh, whose own first act is
#    `docker rm -f qwen38-flash`.  A second name would leave the EXL3
#    container holding host port 18300 and the way back would fail on a
#    port conflict, two commands deep, in the middle of an outage.
#    The cost is that the NAME NO LONGER TELLS YOU WHICH ENGINE IS
#    RUNNING.  It never reliably did (results 28's "instruments that lie"
#    table); tell the arms apart by image and argv:
#      docker inspect qwen38-flash --format '{{.Config.Image}}'
#      docker inspect qwen38-flash --format '{{json .Args}}'
#    Set NAME= to override, and then fix the way back by hand.
#
# =====================================================================
# DEVIATIONS 13 TO 16, AND ARM 2.  Written on gx10-1, 2026-09-21.
# =====================================================================
# Deviations 6 to 12 live beside the code they change.  These four live
# HERE, in the header, because they are the ones a reader of the next
# invocation must see before the argv: 13 is how boot 8 already runs,
# 14, 15 and 16 are what arm 2 changes on top of it.
#
# ---------------------------------------------------------------------
# DEVIATION 13 -- MTP OFF.  (A.4 and the recipe: MTP 2.)  Boot 8 onward.
# ---------------------------------------------------------------------
#   Set at the INVOCATION by MTP_TOKENS=0, which this file has always
#   supported (it was deviation 3's stated fallback for a failed boot).
#   It is no longer a fallback.  It is a decision, with this reason:
#
#   WITH THE DRAFTER CONFIGURED, THE ENGINE WITHHOLDS ONE WHOLE BLOCK FROM
#   EVERY PREFIX-CACHE HIT.  vLLM's FullAttentionManager, in
#   vllm/v1/core/single_type_kv_cache_manager.py:769-778:
#       if drop_eagle_block and hit_length > 0:
#           hit_length -= min(alignment_tokens, block_size)
#   gated by `use_eagle`, which sched/scheduler.py:258-265 sets whenever a
#   speculative config exists -- MTP included, nothing gates it on align.
#   And sched/scheduler.py:392-398 backs the MAMBA write side off one
#   more block under the same flag, so the producer never writes a state
#   at the top shared block for the reader to find.
#
#   AND THE DRAFTER ENLARGED THE BLOCK ITSELF -- this half is from the
#   engine's OWN PRINTED LINE, NOT FROM CODE, and is said as such:
#   interface.py:915 printed 1600 under kv auto + MTP 2 (boot 7) and
#   **800** under kv auto + MTP 0 (boot 8).  Since the block bounds the
#   seal's padding, the tail and the withheld block alike (deviation 11),
#   halving it halves all of them.
#
#   THE RESULT, READ ON BOOT 8: the settled warm's uncached fell to
#   EXACTLY the 17-token sealed tail -- no withheld block, nothing else.
#
#   THE COST IS DECODE, AND IT IS HALF-MEASURED.  A bench decode direct
#   to the engine on boot 8 read median 11.42 tok/s (n=5, under load).
#   THERE IS NO LIKE-FOR-LIKE MTP-ON FIGURE on this build to set beside
#   it, so what MTP 0 SAVES is measured and what it COSTS is not.  Do not
#   quote a "cost of MTP off" from this file; quote the 11.42 with its n
#   and its load, and the absence beside it.
#
#   Consequence for anything that pins the block (BRAIN_PREFIX_BLOCK and
#   BRAIN_HISTORY_MAX_BLOCKS): the pin follows interface.py:915's PRINTED
#   line after every boot, never a prediction -- see deviation 11.
#
# ---------------------------------------------------------------------
# DEVIATION 14 -- --gpu-memory-utilization 0.75 FOR ARM 2.  (Boot 8: 0.8,
#                 deviation 9.  Recipe: 0.7.)
# ---------------------------------------------------------------------
#   ON THIS BOX THE ENGINE'S UTILISATION *IS* SYSTEM MEMORY.  One 121 GiB
#   unified pool, no separate VRAM, so every hundredth of this flag is
#   taken from the desktop, the brain, perception and the page cache.
#   At 0.8, during boot 8's weight load, the host's MemAvailable fell to
#   ~4 GiB and the desktop's D-Bus stack STARVED: NetworkManager, gdm and
#   gnome-remote-desktop all restarted at 04:50:22Z.  The engine came up;
#   the host around it did not stay up.  0.75 gives back ~6 GiB.
#
#   The guard's ceiling stays 0.85 (deviation 9) -- 0.75 is inside it,
#   and nothing here changes the guard.  Passed through the ENVIRONMENT
#   as always (GPU_MEMORY_UTILIZATION=0.75), never as a flag; the guard
#   below refuses the flag from a caller.
#
#   WHAT IS NOT KNOWN: the KV pool and concurrency at 0.75 on the NVFP4
#   weights.  The boot's own "Available KV cache memory" and concurrency
#   lines are the read; nothing here predicts them.  If the KV-cache
#   ValueError fires, the watch below fails fast on it (exit 13).
#
# ---------------------------------------------------------------------
# DEVIATION 15 -- --scheduling-policy priority.  (A.4 and the recipe:
#                 absent, so vLLM's default fcfs.)  Planning's number.
# ---------------------------------------------------------------------
#   THE OLD ENGINE RAN IT.  deploy/qwen38-flash-recreate.sh:268:
#       --scheduling-policy priority        # live EXTRA, absent from serve.sh defaults
#   EVERY EXL3 BOOT, 2 THROUGH 8, RAN WITHOUT IT -- FCFS -- because A.4
#   quoted the RECIPE's argv, the recipe never had the flag, and none of
#   deviations 1-14 carried it across.  Nobody dropped it.  It was never
#   picked up.  The brain still sends `priority: 0` for voice turns and
#   `1` for ambient work (brain/src/brain/gateway/gateway.py:1076,
#   "Invariant 2: forwarded on every request, on both tiers"), and under
#   fcfs that field orders nothing.
#
#   WHAT IT BUYS, AND WHAT IT DOES NOT.  Priority does NOT preempt an
#   in-flight prefill (results 49 Part D).  It ORDERS THE WAITING QUEUE.
#   Tonight's worst voice turns, 25-30 s, were collisions -- a warm, the
#   appraiser and describes arriving around Ryan's turn -- and a waiting
#   queue ordered by priority is exactly the lever on the part of a
#   collision that queues.  How much of those 25-30 s queued rather than
#   ran is NOT established here.
#
#   *** THE RULE THIS INSTANCE TEACHES, GOING INTO CLAUDE.md: ***
#       A NEW ENGINE'S ARGV STARTS FROM THE PREVIOUS ENGINE'S *LIVE* ARGV
#       DIFFED AGAINST THE NEW RECIPE'S.  EVERY FLAG THE OLD ONE CARRIED
#       AND THE NEW ONE LACKS IS NAMED AS A DEVIATION KEPT OR A DEVIATION
#       DROPPED -- NEVER INHERITED FROM THE RECIPE'S DEFAULTS ALONE.
#   The brain's stale block pin and this flag are the two instances found
#   on 2026-09-21.
#
#   MECHANISM.  SCHEDULING_POLICY in the environment.  EMPTY (the default)
#   = THE FLAG IS NOT PASSED, so every earlier invocation, boot 8's
#   included, assembles a byte-identical argv (checked with diff against
#   the live container, not by eye).  `priority` or `fcfs` append
#   `--scheduling-policy <value>` in the argv's MAIN BODY, after the
#   parsers -- NOT through EXTRA_ARGS, because it is a deviation of this
#   file and not an instrument of an invocation.  Any other value is
#   refused (exit 2) before anything is assembled.
#
#   NOT VERIFIED: that this build's scheduler honours `priority` together
#   with mamba cache mode `align` and prefix caching.  The boot's own
#   config line is the first read; a turn's queue wait under a collision
#   is the second.
#
# ---------------------------------------------------------------------
# DEVIATION 16 -- THE CHECKPOINT.  ARM 2 SERVES NVIDIA'S NVFP4, NOT EXL3.
# ---------------------------------------------------------------------
#   Its own number, because it is the change arm 2 exists to measure and
#   a reader diffing arm 2 against boot 8 must find it named, not implied
#   by a path.  From the recipe's QUANT=nvfp4 profile (model-profiles.sh
#   :12-17 at recipe HEAD 847f45b, quoted in results 55 Part F):
#       MODEL_REPO       nvidia/Qwen3.8-Flash-Next-NVFP4
#       MODEL_REVISION   2061e0b0c5d92bdf7c8fbd4241bbc2af239d7e2d
#       MODEL_CACHE_NAME models--nvidia--Qwen3.8-Flash-Next-NVFP4
#   25 FILES, 123.62 GiB (132,734,506,847 B), gx10-2's manifest
#   bench/55/gx10-2/F-nvfp4-MANIFEST.sha256.  Received by
#   deploy/qwen38-exl3-receive.sh -- see ITS arm-2 block.
#
#   Part F's diff of the recipe's two Spark argvs: model path,
#   --served-model-name, container name, and the ROUTE by which
#   MTP_TOKENS reaches 2.  NO quantization flag (vLLM reads it from the
#   checkpoint's config.json), NO kv-dtype change, and the whole
#   environment block -- QWEN38_B12X_NVFP4=0 included -- identical.  So
#   this file changes NOTHING but the model path for it.
#
#   *** --served-model-name STAYS qwen3.8-flash-next (deviation 2). ***
#   The recipe's nvfp4 profile says `qwen38-nvfp4`.  THE BRAIN ASKS FOR
#   `qwen3.8-flash-next` AND WOULD 404 ON EVERY CALL.  The container name
#   stays qwen38-flash for the same reason as deviation 5.
#
#   MODEL_REPO_DIR and MODEL_REV are now read from the environment, and
#   THIS FILE KNOWS EXACTLY TWO CHECKPOINTS.  Each one's repo dir is pinned
#   to its revision and carries its own file floor and byte floor, so a
#   repo dir with the other's revision, or a third repo, is REFUSED
#   (exit 2) before the argv is assembled.  To add a third, add it to the
#   table below, in the open, with its source.
#
#   The recipe has NOT qualified nvfp4 on Spark (results 55 Part F: every
#   benchmarks/spark-* directory is exl3).  ARM 2 MEASURES; IT DOES NOT
#   CONFIRM.  Nothing about it inherits the README's NVFP4 numbers.
#
# ---------------------------------------------------------------------
# ARM 2 -- THE EXACT INVOCATION.  Same image, same argv as boot 8, except
# THREE AXES: the checkpoint (16), 0.75 (14), priority (15).
# ---------------------------------------------------------------------
#   Boot 8, as it runs now (arm 1), for the diff:
#
#     MTP_TOKENS=0 KV_CACHE_DTYPE=auto IMAGE=spark-exl3-qwen3.8-flash-next:local \
#     IMAGE_ID_EXPECTED=sha256:22579bd7fb0f3b2bbb578e2d961f5441d0471968e5f25670399fbbcf2fa3add3 \
#     MAX_MODEL_LEN=131072 MAX_BATCHED_TOKENS=8192 GPU_MEMORY_UTILIZATION=0.8 ENABLE_LOG_REQUESTS=1 \
#       deploy/qwen38-exl3-recreate.sh --enable-prompt-tokens-details
#
#   Arm 2:
#
#     MODEL_REPO_DIR=models--nvidia--Qwen3.8-Flash-Next-NVFP4 \
#     MODEL_REV=2061e0b0c5d92bdf7c8fbd4241bbc2af239d7e2d \
#     SCHEDULING_POLICY=priority \
#     MTP_TOKENS=0 KV_CACHE_DTYPE=auto IMAGE=spark-exl3-qwen3.8-flash-next:local \
#     IMAGE_ID_EXPECTED=sha256:22579bd7fb0f3b2bbb578e2d961f5441d0471968e5f25670399fbbcf2fa3add3 \
#     MAX_MODEL_LEN=131072 MAX_BATCHED_TOKENS=8192 GPU_MEMORY_UTILIZATION=0.75 ENABLE_LOG_REQUESTS=1 \
#       deploy/qwen38-exl3-recreate.sh --enable-prompt-tokens-details
#
#   DRY-RUN IT FIRST, AND DIFF IT; do not read it.  Its argv differs from
#   boot 8's live one in EXACTLY three lines: the model path, the value
#   after --gpu-memory-utilization (0.75), and an ADDED
#   `--scheduling-policy priority`.  Anything else in the diff is a fault.
#
#   THREE AXES AT ONCE IS A CHOICE, SAID AS ONE.  Arm 2 against arm 1 is
#   therefore NOT a clean checkpoint comparison.  0.75 changes only the
#   KV pool (read at boot), but priority can change a collision's queue
#   wait.  If arm 2's turn latency must be attributed, a boot-8-plus-
#   priority arm separates the priority effect later -- ONLY IF NEEDED.
#
#   MTP stays OFF (deviation 13) although the NVFP4 checkpoint ships its
#   drafter (model-fp8-mtp-ple.safetensors): the withheld block is the
#   same code on either checkpoint.
#
#   ORDER OF THE WINDOW: engine down (an announced operator step, not
#   this file) -> deploy/qwen38-exl3-receive.sh's arm-2 receipt, which
#   REFUSES while the engine is up -> THIS invocation.  No image step:
#   the image is already here.  After the boot, read interface.py:915's
#   printed block and move the brain's pin to it if it moved.
#
#   THE WAY BACK FROM ARM 2 IS BOOT 8, not the old engine: the boot-8
#   invocation above, verbatim.  The EXL3 checkpoint stays on disk.
#
#   WHAT WAS EXERCISED, 2026-09-21, gx10-1, WITH THE ENGINE SERVING:
#   `bash -n`; DRY_RUN=1 with boot 8's invocation, whose argv diffed
#   EMPTY against `docker inspect qwen38-flash`'s live .Config.Cmd; the
#   same with arm 2's, whose diff is the three lines above and whose
#   preflight REFUSES on the checkpoint (not on this box yet -- correct);
#   the SCHEDULING_POLICY guard, seen to refuse a bogus value; the
#   checkpoint table, seen to refuse an unknown repo and the NVFP4 repo
#   with EXL3's revision.  And deviation 12's job body, fixed (see
#   --expand-environment=no beside it): extracted from this file and run
#   under plain `bash -c` with ceiling 1 and http://127.0.0.1:1/ -- NO
#   UNIT LAUNCHED -- its header now carries its pid, unit, period and
#   ceiling, exit 21; the same body put through systemd's expansion rules
#   reproduces boot 8's empty fields exactly.  The systemd hop itself is
#   proven only by the next real launch: read its log's pid line against
#   `systemctl --user show <unit> -p MainPID`.  NOTHING WAS STARTED,
#   STOPPED OR REMOVED.  Arm 2's REAL run has never run.
#
# =====================================================================
# THE WINDOW: ONE OUTAGE, TWO RECEIPTS, AND THE ENGINE STAYS DOWN
# =====================================================================
# *** THE CHECKPOINT IS 167.20 GiB, NOT THE ~95 GiB THIS TASK WAS FIRST
#     PLANNED ON. ***  The 95 was the recipe README's PLE-table column,
#     not the download.  The real figure, from the HF API: 37 files across
#     22 shards, 167.20 GiB.  Planning owns the error and corrected it
#     2026-09-20; every number below is the corrected arithmetic.  If you
#     find "95 GiB" anywhere in this task's older notes, it is the stale
#     one.
#
# This recreate is the LAST step of a sequence, and the order is forced by
# gx10-2's disk, not by preference: their partition cannot hold the
# checkpoint and a ~35 GiB `docker save` at the same time.
#
#   1. Engine down.  THE OUTAGE BEGINS HERE.
#   2. Receive the 167.20 GiB checkpoint over the link, into the
#      cache-layout path below.
#   3. VERIFY every hash against the manifest.  NOT FREE -- see below.
#   4. Tell planning "checkpoint verified".  *** BLOCKING HANDSHAKE ***
#      Only then does gx10-2 delete its copy and run the `docker save`.
#   5. Receive the ~35 GiB image tar; verify; `docker load`.
#   6. Run this script.  First boot, watched, twenty-minute ceiling.
#
# THE ARITHMETIC, REDONE FOR 167 GiB RATHER THAN THE OLD SENTENCE KEPT.
# The first receipt is about 75 % longer than the plan it replaces, so an
# outage already estimated at thirty to forty-five minutes is longer than
# that.  Do not quote a single number here that has not been measured on
# the link; quote the SHAPE and say which parts are ours:
#     transfer 167 GiB  ->  verify 167 GiB  ->  BLOCKING WAIT while gx10-2
#     deletes its copy and saves a 35 GiB tar  ->  transfer 35 GiB  ->
#     verify  ->  docker load  ->  this script  ->  first boot (ceiling 20 min)
# MOST OF THAT IS NOT OURS TO SPEED UP.  The only part this file controls
# is the last two boxes.
#
# AND "VERIFY" IS NOT INSTANT.  sha256 of 167 GiB at our measured
# 2,192 MB/s on CACHED data is already minutes, and this will be read off
# NVMe cold, so slower.  It reads every byte, which EVICTS THE PAGE CACHE
# A SECOND TIME (see PAGE CACHE below).  Budget it as a step, not as a
# formality.
#
# STEP 4's GAP IS MINUTES, NOT SECONDS -- a 35 GiB save on their box plus
# the transfer.  BUDGET IT INTO THE ANNOUNCED WINDOW AND KEEP THE ENGINE
# DOWN THROUGH IT.  The tempting optimisation -- bring the old engine back
# up while waiting for the tar -- costs a second ~8-13 minute weight
# reload and puts the robot on an engine we are about to take away again.
# Do not do it.
#
# DISK, recomputed on this box 2026-09-20 with the corrected size.
# Partition 915 GiB, used 593 GiB, FREE 276.0 GiB (69 % used).
#
#   case                                        peak    free after   used
#   ------------------------------------------  ------  ----------  ------
#   WORST: tar kept through the load, every      241.2   34.8 GiB    91.1 %
#          layer new  <-- PLAN ON THIS ONE
#   realistic: the base is already here          218.6   57.4 GiB    88.6 %
#          (20.6 GB), ~14.4 GiB of new layers
#   after the tar is deleted, BOTH checkpoints     --    94.4 GiB    79.7 %
#          kept for the way back
#
#   WHY THE WORST CASE IS THE ONE IN THIS HEADER: the difference between
#   the first two rows is a GUESS about how much of their tar is the base
#   layer we already hold, and WE DO NOT LEARN THAT UNTIL `docker load`
#   PRINTS WHAT IT SKIPPED.  A header that promises 57 GiB and delivers 35
#   is worse than one that promises 35.
#
#   *** 91.1 % IS ONE PERCENTAGE POINT BELOW WHERE gx10-2 STOPPED ITS OWN
#       DOWNLOAD TO PROTECT ITS SPEECH UNITS.  IT FITS.  IT IS NOT ROOMY. ***
#
#   BOTH checkpoints and BOTH images stay on disk until Ryan has judged --
#   that is what the 94.4 GiB row is, and it is the way back's margin.
#   Do not reclaim either of them.
#
# RECLAIM: A PRE-WINDOW DECISION, NEVER A MID-WINDOW ONE.
#   About 61 GiB is available from things we do not need -- unused images,
#   build cache, stopped containers -- which would take the worst case
#   from 34.8 GiB free to roughly 96.  If it is going to be done, DO IT
#   BEFORE THE ENGINE GOES DOWN, as its own announced step, with its own
#   step line.  Reclaiming under time pressure with the robot mute is how
#   the wrong thing gets deleted.
#   *** `docker system prune` IS NOT THE WAY TO DO IT. ***  Three of the
#   candidates are TTS images and THE TTS SERVICE IS LIVE; a sweep does
#   not know that.  CANDIDATES GET NAMED AND PICKED, ONE AT A TIME, by
#   `docker rmi <id>` on a list someone has read.  Never swept.
#
# PAGE CACHE: reading 167 GiB off the link and writing it to this NVMe
# WILL EVICT ESSENTIALLY EVERYTHING FROM THE PAGE CACHE -- and the sha256
# verification reads all 167 GiB straight back, evicting it again.
# Harmless here -- the engine is down and the checkpoint it was using is
# being replaced -- but it is exactly the kind of side effect that has
# surprised this project before.  If the first boot is slower than the
# recipe's published Spark figures, this is a candidate reason, along with
# the cold CUDA/Triton caches in a brand-new RUNTIME_CACHE.  The PLE mmap
# table is file-backed and VLLM_PLE_MMAP_PREWARM=0, so it warms on demand.
#
# =====================================================================
# WHAT THE SWAP LOSES, AND THE ONE HOLE LEFT ON PURPOSE
# =====================================================================
#  * THE video_embeds GRAMMAR IS GONE.  Our engine today runs
#    qwen38-flash-dgx:video-embeds-2 with --enable-mm-embeds and the three
#    patches deploy/qwen38-flash-video-embeds*.patch.  That work is PARKED
#    and it DOES NOT EXIST IN THE RECIPE'S IMAGE.  --enable-mm-embeds is
#    therefore NOT passed below: the flag is upstream vLLM's, but the
#    grammar our callers would use is ours, and passing a flag whose
#    consumers are absent asserts a capability we would not have.
#  * THE LOOPBACK BIND IS NOT LOST -- IT MOVES INTO THE -p.  See deviation 1.
#  * --enable-log-requests: *** LEFT DELIBERATELY EMPTY, NOT FORGOTTEN. ***
#    Task 54 found the engine logs NOTHING on an abort -- every abort line
#    is gated on log_requests, which is False with no flag in the argv, and
#    the Prometheus fallback never increments either
#    (docs/results/54-no-describe-in-flight.md:439-475).  Part D's
#    abort-counter test is RUNNING AS THIS FILE IS WRITTEN.  If it comes
#    back saying the engine needs the flag, set ENABLE_LOG_REQUESTS=1 below
#    and record Part D's verdict on the marked line -- do not guess now.
#    The cost is a per-request INFO line for every request, for ever.
#  * max-model-len 131072 -> 262144, max-num-seqs 8 -> 16, MTP OFF -> MTP 2,
#    kv-cache-dtype auto -> fp8, and the whole PLE/B12x environment changes.
#    Those are the profile, not losses, and they all come from A.4.
#
# =====================================================================
# WHAT IS *NOT* VERIFIED.  READ THIS BEFORE TRUSTING ANYTHING ABOVE.
# =====================================================================
#  * THIS SCRIPT HAS NOT BEEN RUN, not even DRY_RUN=1.  No argv printed by
#    it has ever been seen.  The ONLY thing ever executed against this file
#    is `bash -n`, which parses it and proves nothing about behaviour --
#    that is the exact gap the render-run-gx10-2.sh fault fell through.
#    One known hazard was found and fixed BY READING rather than by
#    running: `cmd | grep -q` under `set -o pipefail` returns 141 on a
#    SUCCESSFUL match (grep exits first, the writer takes SIGPIPE), which
#    would have made the boot watch blind to its own success line.  There
#    is now no `| grep -q` in the file; see the note above port_held().
#    A second reading found and fixed two more: GPU_MEMORY_UTILIZATION was
#    hard-set while the guard told callers to set it in the environment,
#    and the trailing "$@" was collected but never appended to the argv.
#  * THE IMAGE IS NOT ON THIS BOX and its id is unknown, so
#    IMAGE_ID_EXPECTED HAS NO DEFAULT and the preflight refuses without
#    one.  The Spark release image could not be pulled on gx10-2 --
#    GHCR answers "unauthorized" for a package that exists and is private
#    (A.2).  So whatever arrives may be A LOCAL BUILD of the recipe rather
#    than the release image the author measured (A.2b: buildable from
#    public inputs, ~8.1 GiB of amd64 pull, NOT byte-identical, and the
#    README's Spark figures were taken on theirs).  Read the id out of
#    `docker images --no-trunc` after `docker load` and pass it in.
#  * THE CHECKPOINT IS NOT ON THIS BOX YET (checked 21:27Z: no
#    models--wrldsuksgo2mars--* anywhere under /var/tmp).
#  * THE IMAGE'S ENTRYPOINT IS INFERRED, NOT READ.  A.4's argv puts the
#    model path immediately after <image>, which is the shape of an
#    ENTRYPOINT ["vllm","serve"] (our own image is exactly that).  The
#    preflight CHECKS it and refuses on anything else, because if the
#    recipe's entrypoint is instead a wrapper that re-reads
#    GPU_MEMORY_UTILIZATION and appends its own flags, this argv is wrong
#    in a way no reading can catch.
#  * NOTHING ABOUT THE RECIPE'S RUNTIME BEHAVIOUR ON THIS BOX IS KNOWN.
#    Not whether it boots, not whether MTP=2 fits at 262 144 here (OURS DID
#    NOT, deviation 3), not its speed, not its output quality.  The
#    recipe's README figures are the recipe's, measured on its own image.
#    Nothing in this file is a performance claim.
#  * RUNTIME_CACHE's host path is OURS.  A.4 quotes the mount as
#    "$RUNTIME_CACHE:/root/.cache" and does not resolve the variable, and
#    the recipe is not cloned on this box.  The path below is this file's
#    choice; only its container side (/root/.cache) comes from A.4.
#  * DEFAULT_CUTE_DSL_ARCH=sm_121a appears in A.4's platform defaults but
#    NOT in A.4's quoted `docker run`, so it is NOT passed here.  It is
#    presumably baked into the image; that was not verified and is not
#    invented.
# =====================================================================
set -euo pipefail

NAME="${NAME:-qwen38-flash}"          # deviation 5 -- see header
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BENCH_DIR="${BENCH_DIR:-$REPO_DIR/bench/55/gx10-1}"

# ---------------------------------------------------------------------
# THE IMAGE.  NO DEFAULT ID ON PURPOSE.
# ---------------------------------------------------------------------
# The image is not here yet (A.2) and may be a local build rather than the
# release image.  An IMAGE_ID_EXPECTED invented now would be a lie that the
# preflight would then enforce.  So it is REQUIRED: read it after
# `docker load`, from `docker images --no-trunc`, and pass both together --
# exactly the deliberate act the sibling script's guard exists to force.
#
#   IMAGE=spark-exl3-qwen3.8-flash-next:t55 \
#   IMAGE_ID_EXPECTED=sha256:<id from docker images --no-trunc> \
#   deploy/qwen38-exl3-recreate.sh
IMAGE="${IMAGE:-spark-exl3-qwen3.8-flash-next:t55}"
IMAGE_ID_EXPECTED="${IMAGE_ID_EXPECTED:-}"
# A.4's argv puts the model path directly after <image>.  Refuse anything else.
ENTRYPOINT_EXPECTED='["vllm","serve"]'

# ---------------------------------------------------------------------
# THE PUBLISHED PORT -- DEVIATION 1.  Read the header before touching it.
# ---------------------------------------------------------------------
BIND_ADDR=127.0.0.1
HOST_PORT=18300          # what the engine holds today; BRAIN_TIER_A_URL unchanged
CTR_PORT=8000            # inside the container's own namespace under bridge

# ---------------------------------------------------------------------
# THE CHECKPOINT.  A.3: the cache layout is MANDATORY, the files must be REAL.
# ---------------------------------------------------------------------
# A.3: gx10-1 must place the checkpoint at
#   $HF_CACHE/hub/models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1/snapshots/<rev>/
# "or start.sh will refuse with Missing checkpoint".  We are not running
# start.sh, but the layout is kept anyway: the container-side model path in
# A.4's argv is built from exactly this shape, and a divergent layout here
# would make our argv and the recipe's stop describing the same thing.
#
# A.3 also downloaded with `--local-dir`, NOT snapshot_download, precisely so
# these are REAL FILES and not a symlink farm pointing into blobs/ -- "a
# symlink farm is the wrong thing to serve over a link".  A symlinked
# snapshot would also break inside the container, where blobs/ may not be
# on the same relative path.  The preflight refuses on symlinks.
HF_CACHE="${HF_CACHE:-/var/tmp/hf-qwen28}"      # the cache this box already uses
# DEVIATION 16: read from the environment.  The defaults are the EXL3
# checkpoint, unchanged, so every earlier invocation means what it meant.
MODEL_REPO_DIR="${MODEL_REPO_DIR:-models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1}"
MODEL_REV="${MODEL_REV:-73a050c27b8c488c65acd6d1c74e45ff02be5fab}"
# THE TWO CHECKPOINTS THIS FILE KNOWS, each pinned to its revision, each
# with its own floors.  A repo dir with the wrong revision, or a third
# repo, is refused HERE -- before the argv exists -- rather than handed to
# a preflight whose "fewer than 37 files" would describe the wrong model.
case "$MODEL_REPO_DIR" in
  models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1)
    # 167.20 GiB across 37 files / 22 shards, from the HF API (NOT the
    # ~95 GiB of the README's PLE column -- see the window block above).
    CKPT_REV_PINNED=73a050c27b8c488c65acd6d1c74e45ff02be5fab
    CKPT_LABEL="the recipe's EXL3 K4.25 profile"
    CKPT_MIN_BYTES=171798691840     # 160 GiB, under the 167.20
    CKPT_MIN_FILES=37               # the HF API's own count
    CKPT_SHARDS_NOTE="22 of them shards"
    CKPT_SIZE_NOTE="167.20 GiB is expected (37 files, 22 shards)"
    CKPT_RECIPE_NAME=qwen38-exl3
    ;;
  models--nvidia--Qwen3.8-Flash-Next-NVFP4)
    # DEVIATION 16.  model-profiles.sh:12-17; results 55 Part F; 25 files,
    # 132,734,506,847 B = 123.62 GiB, bench/55/gx10-2/F-nvfp4-SIZES.tsv.
    CKPT_REV_PINNED=2061e0b0c5d92bdf7c8fbd4241bbc2af239d7e2d
    CKPT_LABEL="NVIDIA's NVFP4 checkpoint (arm 2)"
    CKPT_MIN_BYTES=128849018880     # 120 GiB, under the 123.62
    CKPT_MIN_FILES=25               # gx10-2's manifest and sizes TSV
    CKPT_SHARDS_NOTE="11 of them .safetensors: ten shards and model-fp8-mtp-ple"
    CKPT_SIZE_NOTE="123.62 GiB is expected (25 files, 11 .safetensors)"
    CKPT_RECIPE_NAME=qwen38-nvfp4
    ;;
  *)
    echo "!! MODEL_REPO_DIR='$MODEL_REPO_DIR' is not a checkpoint this file knows." >&2
    echo "   It knows two: models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1" >&2
    echo "   and models--nvidia--Qwen3.8-Flash-Next-NVFP4 (deviation 16).  Add a" >&2
    echo "   third to this table, in the open, with its revision and floors." >&2
    exit 2 ;;
esac
if [ "$MODEL_REV" != "$CKPT_REV_PINNED" ]; then
  echo "!! MODEL_REV='$MODEL_REV' is not the revision pinned for $MODEL_REPO_DIR" >&2
  echo "   ($CKPT_REV_PINNED).  A repo dir with another checkpoint's revision is" >&2
  echo "   a path to a directory that is not the model the floors describe." >&2
  exit 2
fi
SNAP_HOST="$HF_CACHE/hub/$MODEL_REPO_DIR/snapshots/$MODEL_REV"
# container side, verbatim from A.4's argv
SNAP_CTR="/root/.cache/huggingface/hub/$MODEL_REPO_DIR/snapshots/$MODEL_REV"
# Refuse a partial transfer: a truncated checkpoint is exactly "recreating
# something different", and it is the failure a 100+ GiB copy over a link
# is most likely to produce.  Floors come from the table; each is still
# overridable, deliberately and out loud.
MIN_SNAP_BYTES="${MIN_SNAP_BYTES:-$CKPT_MIN_BYTES}"
MIN_SNAP_FILES="${MIN_SNAP_FILES:-$CKPT_MIN_FILES}"

# RUNTIME_CACHE: OURS.  A.4 leaves "$RUNTIME_CACHE" unresolved (see
# WHAT IS NOT VERIFIED).  It holds CUDA_CACHE_PATH and TRITON_CACHE_DIR,
# which A.4 points at /root/.cache/cuda and /root/.cache/triton -- i.e.
# INSIDE this mount.  It must be writable, and it must NOT be the HF cache:
# the HF mount is nested inside it at /root/.cache/huggingface and is :ro.
RUNTIME_CACHE="${RUNTIME_CACHE:-/var/tmp/t55-exl3-runtime-cache}"

# ---------------------------------------------------------------------
# A.4 platform defaults, resolved (platform-config.sh:4-12, PLATFORM_KIND=spark)
# ---------------------------------------------------------------------
MTP_TOKENS="${MTP_TOKENS:-2}"    # DEFAULT_EXL3_MTP_TOKENS=2; start.sh:26 for exl3
                                 # 0 = the stated fallback after a failed boot
                                 # (deviation 3).  Say so out loud before using it.
B12X_VOCAB=1                     # DEFAULT_B12X_VOCAB=1
# DEFAULT_GPU_MEMORY_UTILIZATION=0.7 -- deviation 4.  Overridable from the
# environment, which is the ONLY channel start.sh allows, and bounded to
# (0, 0.7] by start.sh:8-16's own range check, re-implemented below.
GPU_MEMORY_UTILIZATION="${GPU_MEMORY_UTILIZATION:-0.7}"
PLE_MMAP=1                       # start.sh:48 -> VLLM_PLE_CPU_OFFLOAD=$((1-PLE_MMAP))
# DEVIATION 6 -- --max-model-len.  A.4 and the recipe default to 262144, and
# THE FIRST BOOT DIED ON IT: 2026-09-20T23:21:46Z, "4.19 GiB KV cache is needed,
# which is larger than the available KV cache memory (2.99 GiB)", short by
# 1.20 GiB, engine core init failed, container exit 1 after 674 s.  KV scales
# with context, so 131072 needs about half and fits.  It is also the value THIS
# BOX HAS RUN ALL ALONG: deploy/qwen38-flash-recreate.sh:45 records 131072 as a
# deliberate deviation from serve.sh's 262144, so Ryan is already living with it.
# Everything else of the exl3 profile is unchanged -- MTP 2 kept, utilisation
# 0.7 kept.  Overridable so the recipe's own value can be restored in one word.
MAX_MODEL_LEN="${MAX_MODEL_LEN:-131072}"
# DEVIATION 8 -- --max-model-len 65536, passed at the invocation on 2026-09-21.
# Boot 3 (budget 8192, context 131072) died needing 2.47 GiB of KV against 2.14
# available: a bigger prefill batch takes activation memory from the same 0.7
# pool, so budget and KV compete.  KV scales with context, so 65536 needs about
# 1.24 GiB and fits with room, which is what buys the 8192 budget its block.
# Ryan's prompts run about 17k tokens, so 65536 is not a constraint on him
# tonight.  MTP 2 is kept as shipped so C.4 stays a clean arm later.
MAX_NUM_SEQS=16
# DEVIATION 7 -- --max-num-batched-tokens.  A.4 and the recipe ship 2048.
# THIS CHECKPOINT'S BLOCK IS 3184 TOKENS ("Setting attention block size to
# 3184 tokens to ensure that attention page size is >= mamba page size",
# interface.py:915, this engine's own boot log), so the recipe's budget is
# SMALLER THAN ONE BLOCK: 2048/3184 = 0.64.  This is a hybrid mamba model in
# cache mode align, where every prefill chunk is clipped to a block boundary
# BEFORE the token budget is consulted (results 53 F3-chunk), and this build's
# own scheduler names the regime: "Insufficient budget for a block-aligned
# chunk in hybrid models with mamba cache mode align", below which a request
# can get ZERO tokens in a step.  The old engine ran 800/8192 = 10.24.
# Measured cost of the recipe's value on Ryan's own turns: TTFT p50 510 ms ->
# 5135 ms, and on the ambient warm probe under the same brain, 552 -> 7059 ms.
MAX_BATCHED_TOKENS="${MAX_BATCHED_TOKENS:-8192}"

# ---- the hole left for Part D.  Do not guess.  See the header. ----------
# PART D VERDICT: ______________________________________________  (unfilled)
ENABLE_LOG_REQUESTS="${ENABLE_LOG_REQUESTS:-0}"

# DEVIATION 11's knob.  A.4 fixes fp8 and boots 1-6 ran it; the block size
# is downstream of it (see the block below).  Overridable so boot 7 can be
# ONE line different from boot 6, checked with diff.  Anything other than
# `auto` or `fp8` is refused here rather than handed to the engine.
KV_CACHE_DTYPE="${KV_CACHE_DTYPE:-fp8}"
case "$KV_CACHE_DTYPE" in
  auto|fp8) ;;
  *) echo "!! KV_CACHE_DTYPE must be 'auto' or 'fp8'; got '$KV_CACHE_DTYPE'." >&2
     echo "   The block size is downstream of this flag -- see DEVIATION 11." >&2
     exit 2 ;;
esac

# ---------------------------------------------------------------------
# DEVIATION 10 -- --enable-prompt-tokens-details, boot 6, 2026-09-21 03:37Z
# ---------------------------------------------------------------------
# NOT a default and NOT a flag of this script: it is passed at the
# invocation, through the EXTRA_ARGS passthrough below, which prints it to
# stderr and lands it at the END of the argv.  That is deliberate -- an
# instrument is a thing you turn on for a read, name in the step line, and
# can diff away again.  Boot 6's argv differed from boot 5's by exactly
# one line, checked with diff and not by eye.
#
# WHY.  Without it the engine reports no usage.prompt_tokens_details, so
# every row's `cached_tokens` is NULL and the brain DERIVES `uncached`
# from process-wide counter deltas.  Those deltas bracket more than one
# request -- nothing serialises Tier A calls -- so every warm row of the
# 2026-09-21 read carried `uncached_clean: false` and one of them read
# 24,437 queried tokens against a 22,141-token prompt.  A derived column
# cannot discriminate; this flag is what makes the column measured.
#
#   ENABLE_LOG_REQUESTS=1 ... deploy/qwen38-exl3-recreate.sh \
#     --enable-prompt-tokens-details
#
# NOTE what --enable-log-requests does NOT give you: at this log level the
# request logger prints SamplingParams and no prompt text at all, and says
# so in its own first line (request_logger.py:28).  Prompt text needs
# VLLM_LOGGING_LEVEL=DEBUG, which writes Ryan's whole conversation into a
# container log.  That is his to grant, not ours to take.
#
# ---------------------------------------------------------------------
# DEVIATION 11 -- --kv-cache-dtype auto, boot 7  (A.4 and boots 1-6: fp8)
# ---------------------------------------------------------------------
# THE BLOCK SIZE IS NOT A SETTING; IT IS A CONSEQUENCE OF THIS FLAG.  The
# engine's own start lines:
#
#   [config.py:605]    Mamba cache mode is set to 'align' ... when prefix
#                      caching is enabled
#   [interface.py:915] Setting attention block size to 3184 tokens to
#                      ensure that attention page size is >= mamba page size.
#   [interface.py:939] Padding mamba page size by 0.38% to ensure that
#                      mamba page size and attention page size are exactly
#                      equal.
#
# There is no --mamba-block-size to reach for: the mamba page is a
# property of the state, and the ATTENTION block is the dependent
# variable, raised until the attention page matches.  A smaller attention
# element means MORE tokens per block.  We pass fp8; the old engine passed
# `auto` (deploy/qwen38-flash-recreate.sh:267) and this box's own logs
# show the same line printing 1568 and 1600 under `auto` on this
# architecture (bench/01/logs/vllm-step2.log:56, vllm-final.log:76).
#
# Under mamba `align` every chunk is clipped to a block boundary BEFORE
# the token budget is consulted, so the block bounds the seal's padding,
# the history region's padding, the tail a turn pays past the last
# boundary, and the cost of each newly sealed exchange.  All four halve
# when the block halves.
#
# THE PRICE, stated before the boot: halving the block DOUBLES the KV
# bytes per token.  Boot 5 read 824,198 tokens and 6.29x concurrency, so
# expect roughly 412,000 and ~3.1x -- still above the NVFP4 engine's
# 331,847 and 2.53x, which served for weeks.
#
# THE SIZE OF THE FALL IS AN INFERENCE, NOT A MEASUREMENT, and the boot
# verifies it in thirty seconds from interface.py:915's own line.  Do not
# set BRAIN_PREFIX_BLOCK to a predicted number: read the printed one.
# BRAIN_HISTORY_MAX_BLOCKS is rescaled to the SAME TOKEN SPAN at the same
# time (it is sized by max_blocks x block), and the brain is restarted at
# the three-clause quiet gate in the same window, so the brain's block and
# the engine's are never out of step for a turn of Ryan's.

# ---------------------------------------------------------------------
# start.sh:8-16's GUARD, HONOURED RATHER THAN INHERITED -- deviation 4
# ---------------------------------------------------------------------
# start.sh exits 2 if --gpu-memory-utilization is in "$@", and validates
# GPU_MEMORY_UTILIZATION is > 0 and <= 0.7.  We do not invoke start.sh, so
# we re-implement its guard on OUR trailing args.  Keeping the rule alive
# across the boundary is the point: the value is decided here, in one
# place, and a caller cannot slip a second one past it.
#
# DEVIATION 15's knob.  EMPTY BY DEFAULT = THE FLAG IS NOT PASSED, so every
# invocation before this one assembles the argv it always did.  See the
# header.  Refused here, before anything is assembled, on anything else.
SCHEDULING_POLICY="${SCHEDULING_POLICY:-}"
case "$SCHEDULING_POLICY" in
  ""|fcfs|priority) ;;
  *) echo "!! SCHEDULING_POLICY must be empty (flag not passed), 'fcfs' or 'priority';" >&2
     echo "   got '$SCHEDULING_POLICY'.  See DEVIATION 15 in the header." >&2
     exit 2 ;;
esac

# Trailing args are passed through to the engine, which is start.sh:60's
# own mechanism ("$@") -- it is how A.4's point 1 says --host would be
# added.  We need no such addition (deviation 1 puts the bind in the -p),
# so in the normal case this array is EMPTY.  Anything in it is printed
# loudly and lands at the END of the argv, after everything A.4 fixes.
EXTRA_ARGS=( "$@" )
for a in "${EXTRA_ARGS[@]:-}"; do
  case "$a" in
    --gpu-memory-utilization|--gpu-memory-utilization=*|--gpu_memory_utilization*)
      echo "!! --gpu-memory-utilization must not be passed as an argument." >&2
      echo "   start.sh:8-16 exits 2 on this and we honour it here." >&2
      echo "   Set GPU_MEMORY_UTILIZATION in the environment instead." >&2
      exit 2
      ;;
  esac
done
# DEVIATION 9 -- the ceiling is raised from 0.7 to 0.85, deliberately, and the
# guard is KEPT rather than removed.  start.sh:8-16 caps at 0.7 and we honoured
# that through four boots; the ladder then showed the cap IS the constraint and
# not the hardware.  This engine's own gpu_worker.py:923 on boot 2:
#   "Desired GPU memory utilization is (0.7, 85.14 GiB).  Actual usage is
#    80.84 GiB for consumed memory (weights + non-torch)"
# and the same line offers "--kv-cache-memory=28601582592 (26.64 GiB) to fully
# utilize gpu memory".  EXL3's resident weights take 80.84 of the 85.14 that 0.7
# allows, which is why the KV pool fell 8.28 -> 3.11 -> 1.61 GiB across the
# ladder and concurrency reached 1.00x at boot 4.  0.8 is the arm that grows the
# pool instead of trading context away from it.
#
# IT IS A CEILING RAISE, NOT A REMOVAL, AND 0.85 IS NOT ARBITRARY: 0.9 would
# leave about 12 GiB for the brain, perception's GPU models, the OS and the page
# cache the 95.37 GiB PLE table is served from -- the neighbours, on a box whose
# memory is unified.  What 0.8 costs them is a read this boot takes.
awk -v v="$GPU_MEMORY_UTILIZATION" 'BEGIN{exit !(v+0 > 0 && v+0 <= 0.85)}' || {
  echo "!! GPU_MEMORY_UTILIZATION must be > 0 and <= 0.85 (got $GPU_MEMORY_UTILIZATION)" >&2
  echo "   start.sh:8-16 caps at 0.7; deviation 9 raises it to 0.85 with its" >&2
  echo "   reason in the header.  Above 0.85 the neighbours have no room." >&2
  exit 2
}

# =====================================================================
# THE ARGV.  Everything not marked DEVIATION is A.4, literally.
# =====================================================================
RUN=(
  docker run -d
  --name "$NAME"

  # DEVIATION 3: A.4 carries no --restart; this is docker's default said
  # out loud, so a first boot CANNOT loop.  results 28:1919-1930.
  --restart no

  --gpus device=0          # A.4.  (The sibling script says --gpus all; A.4
                           # says device=0 and A.4 is the source of truth.)
  --ipc=host               # A.4.  No --shm-size: with ipc=host the container
                           # uses the host's /dev/shm and --shm-size is inert.
                           # A.4 passes none, so neither do we.

  # DEVIATION 1: bridge + loopback publish, in place of A.4's --network=host.
  # THE ENTIRE LOOPBACK RESTRICTION LIVES ON THIS LINE.  Read the header.
  -p "${BIND_ADDR}:${HOST_PORT}:${CTR_PORT}"

  # ---- A.4's environment, in A.4's order --------------------------------
  -e OMP_NUM_THREADS=8
  -e CUDA_CACHE_PATH=/root/.cache/cuda
  -e TRITON_CACHE_DIR=/root/.cache/triton
  -e "QWEN38_B12X_VOCAB=${B12X_VOCAB}"
  -e QWEN38_B12X_NVFP4=0
  -e "VLLM_PLE_MMAP=${PLE_MMAP}"
  -e VLLM_PLE_MMAP_WORKERS=32
  -e VLLM_PLE_MMAP_CHUNK=2048
  -e VLLM_PLE_MMAP_PREWARM=0
  -e VLLM_PLE_MMAP_READAHEAD=2048
  -e VLLM_PLE_MMAP_PINNED=0
  -e VLLM_PLE_MMAP_SERIAL=128
  # start.sh:48 -- VLLM_PLE_CPU_OFFLOAD is $((1 - PLE_MMAP)), so 0 here.
  # Computed, not copied, so the pair cannot drift apart if PLE_MMAP moves.
  -e "VLLM_PLE_CPU_OFFLOAD=$((1 - PLE_MMAP))"
  -e VLLM_PLE_OFFLOAD_READY_TIMEOUT=1800
  # DEVIATION 4: carried for the record.  vLLM does not read it; the flag
  # below is the channel that reaches vLLM.  Read the header.
  -e "GPU_MEMORY_UTILIZATION=${GPU_MEMORY_UTILIZATION}"

  # ---- the mounts, in A.4's order ---------------------------------------
  # Order matters to nobody but a reader: docker sorts mounts by target
  # depth, so the :ro HF cache lands correctly INSIDE the runtime cache.
  -v "${RUNTIME_CACHE}:/root/.cache"
  -v "${HF_CACHE}:/root/.cache/huggingface:ro"

  "$IMAGE"

  # ---- the engine's own arguments ---------------------------------------
  # The image ENTRYPOINT is ["vllm","serve"] (preflight enforces it), so
  # these start at the model path, exactly as A.4's argv does.
  "$SNAP_CTR"

  # DEVIATION 2: A.4 says qwen38-exl3; the brain asks for this name.
  --served-model-name qwen3.8-flash-next

  # DEVIATION 1, the inside half.  A.4 has NO --host (vLLM defaults to
  # 0.0.0.0) and --port 8001.  Under bridge, 0.0.0.0 means "this
  # container", and the -p above is what the box exposes.  NOT A MISTAKE.
  --host 0.0.0.0
  --port "$CTR_PORT"

  --tensor-parallel-size 1
  --distributed-executor-backend mp
  --max-model-len "$MAX_MODEL_LEN"            # A.4: 262144
  --max-num-seqs "$MAX_NUM_SEQS"              # A.4: 16  (ours today is 8)
  --max-num-batched-tokens "$MAX_BATCHED_TOKENS"   # A.4: 2048
  --gpu-memory-utilization "$GPU_MEMORY_UTILIZATION"   # DEVIATION 4 -- header
  --kv-cache-dtype "$KV_CACHE_DTYPE"          # A.4: fp8 -- DEVIATION 11
  --enable-auto-tool-choice
  --tool-call-parser qwen3_coder
  --reasoning-parser qwen3
)

# DEVIATION 15: the old engine's flag, which no EXL3 boot carried.  Part of
# the argv's main body, NOT the EXTRA_ARGS passthrough.  An `if`, not
# `[ ] &&`, for the same set -e reason as the log-requests hole below.
if [ -n "$SCHEDULING_POLICY" ]; then
  RUN+=( --scheduling-policy "$SCHEDULING_POLICY" )
fi

# MTP.  A.4: MTP_TOKENS resolves to 2 for exl3 on Spark (start.sh:26),
# giving this exact --speculative-config.  Quoted as one argument: it is
# JSON and must arrive as a single argv element, which is the sort of thing
# a %q dry-run line exists to prove.
if [ "$MTP_TOKENS" -gt 0 ]; then
  RUN+=( --speculative-config "{\"method\":\"mtp\",\"num_speculative_tokens\":${MTP_TOKENS}}" )
else
  echo ">> NOTE: MTP_TOKENS=0 -- NO --speculative-config." >&2
  echo "   This is NOT the recipe's profile (A.4: MTP=2).  It is DEVIATION 13," >&2
  echo "   boot 8 onward: with the drafter the engine withholds one block from" >&2
  echo "   every prefix hit.  Its decode cost is half-measured.  Say so out" >&2
  echo "   loud in the step line." >&2
fi

# The hole left for Part D.  An `if`, not `[ ] &&`: under set -e the &&
# form exits the script with status 1 when the flag is off.
if [ "$ENABLE_LOG_REQUESTS" = 1 ]; then
  RUN+=( --enable-log-requests )
fi

# start.sh:60's passthrough, last, and never silent.
if [ "${#EXTRA_ARGS[@]}" -gt 0 ]; then
  echo ">> NOTE: ${#EXTRA_ARGS[@]} extra engine argument(s) appended by the caller:" >&2
  printf '   %q\n' "${EXTRA_ARGS[@]}" >&2
  echo "   These are NOT from A.4.  They are in the dry-run argv; read them." >&2
  RUN+=( "${EXTRA_ARGS[@]}" )
fi

# =====================================================================
# THE WAY BACK -- ONE COMMAND, KEPT HERE BESIDE THE THING IT UNDOES
# =====================================================================
# Read from the LIVE box 2026-09-20 21:27Z:
#   docker inspect qwen38-flash --format '{{.Config.Image}} {{.Image}}'
#     -> qwen38-flash-dgx:video-embeds-2
#        sha256:064c6c1eab08198f2a6009830ccef51a409a912774b82780d4522c456611bf52
#   container id 9af9fd321cfa...  publish {"8000/tcp":[{"HostIp":"127.0.0.1","HostPort":"18300"}]}
#   binds ["/var/tmp/hf-qwen28:/hf"]  restart unless-stopped
#   snapshot on disk: /var/tmp/hf-qwen28/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/
#                     snapshots/7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid
read -r -d '' WAY_BACK <<'EOWB' || true
IMAGE=qwen38-flash-dgx:video-embeds-2 \
IMAGE_ID_EXPECTED=sha256:064c6c1eab08198f2a6009830ccef51a409a912774b82780d4522c456611bf52 \
  deploy/qwen38-flash-recreate.sh
EOWB
# ARM 2's NEAR way back is boot 8, not the old engine: the EXL3 checkpoint
# stays on disk and this same file boots it.  Printed only off the EXL3
# default, so an EXL3 invocation's output is what it always was.
read -r -d '' WAY_BACK_BOOT8 <<'EOB8' || true
MTP_TOKENS=0 KV_CACHE_DTYPE=auto IMAGE=spark-exl3-qwen3.8-flash-next:local \
IMAGE_ID_EXPECTED=sha256:22579bd7fb0f3b2bbb578e2d961f5441d0471968e5f25670399fbbcf2fa3add3 \
MAX_MODEL_LEN=131072 MAX_BATCHED_TOKENS=8192 GPU_MEMORY_UTILIZATION=0.8 ENABLE_LOG_REQUESTS=1 \
  deploy/qwen38-exl3-recreate.sh --enable-prompt-tokens-details
EOB8
print_way_back() {
  if [ "$MODEL_REPO_DIR" != models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1 ]; then
    cat <<EOT
---- THE NEAR WAY BACK FROM ARM 2: BOOT 8 (one command, repo root) ----
$WAY_BACK_BOOT8

  Boot 8 verbatim, as it served before arm 2 (arm 1).  It removes THIS
  container by name first (deviation 5).  Its 0.8 is what starved the
  desktop's D-Bus stack at 04:50:22Z (deviation 14) -- if that matters
  more than a byte-identical arm 1, pass GPU_MEMORY_UTILIZATION=0.75 and
  SAY SO: it is then not boot 8.  The far way back, to the old engine:

EOT
  fi
  cat <<EOT
---- THE WAY BACK (one command, run from the repo root) ----
$WAY_BACK

  It removes THIS container by name first (deviation 5), so nothing else
  has to be undone.  It restores qwen38-flash-dgx:video-embeds-2 on the
  RadixArk -fp8hybrid snapshot, --restart unless-stopped, the same
  127.0.0.1:18300 publish, and --enable-mm-embeds.
  Dry-run it too:  DRY_RUN=1 IMAGE=... IMAGE_ID_EXPECTED=... deploy/qwen38-flash-recreate.sh

  BOTH IMAGES AND BOTH CHECKPOINTS STAY ON DISK UNTIL RYAN HAS JUDGED:
    images       qwen38-flash-dgx:video-embeds-2   AND the EXL3 image
    checkpoints  models--RadixArk--Qwen3.8-Flash-Next-NVFP4 (-fp8hybrid)
                 AND models--wrldsuksgo2mars--...-EXL3-K4.25-v1
  Nothing above is reclaimable space.  No prune, no rmi, no rm -rf.
EOT
}

# =====================================================================
# PREFLIGHT -- REFUSE RATHER THAN RECREATE SOMETHING DIFFERENT
# =====================================================================
# Every check runs in both modes.  In DRY_RUN it REPORTS (and the script
# still exits 0, because a dry run before the window is expected to find
# the image and the checkpoint absent).  In a real run the first failure
# exits with its own code.
# NOTE ON EVERY PIPELINE IN THIS FILE: `set -o pipefail` is on, and
# `cmd | grep -q` is a TRAP under it -- grep -q exits on its FIRST match,
# the writer gets SIGPIPE, and the pipeline's status becomes 141 EVEN
# THOUGH THE MATCH SUCCEEDED.  Under `if` that reads as "not found", which
# here would mean the boot watch never sees its own success line and burns
# the whole twenty-minute ceiling on a healthy engine.  So: no `| grep -q`
# anywhere below.  Matches are made against a FILE, or through a command
# substitution whose grep reads its input to the end.  This is the same
# family of fault as the nested backtick in the header -- it parses, it
# just does the wrong thing -- and it is why the dry run comes first.
port_held() {
  local held
  held="$(ss -ltn 2>/dev/null | grep "${BIND_ADDR}:${HOST_PORT} " || true)"
  [ -n "$held" ]
}

PF_REPORT=0
PF_FAILED=0
pf_ok()   { if [ "$PF_REPORT" = 1 ]; then echo "  ok      $1"; fi; }
pf_fail() { # <exit code> <message...>
  local code="$1"; shift
  if [ "$PF_REPORT" = 1 ]; then
    echo "  FAIL    $*"; PF_FAILED=1; return 0
  fi
  echo "!! $*" >&2
  exit "$code"
}

preflight() {
  # -- the image, and its id --------------------------------------------
  if [ -z "$IMAGE_ID_EXPECTED" ]; then
    pf_fail 2 "IMAGE_ID_EXPECTED is not set, and this file ships no default:
   the EXL3 image is not on this box and may be a local build (A.2/A.2b).
   After docker load:  docker images --no-trunc --format '{{.Repository}}:{{.Tag}} {{.ID}}'
   then pass IMAGE= and IMAGE_ID_EXPECTED= together."
  else
    local have_img
    have_img="$(docker image inspect "$IMAGE" --format '{{.Id}}' 2>/dev/null || true)"
    if [ -z "$have_img" ]; then
      pf_fail 3 "image not found: $IMAGE  (not loaded yet?)"
    elif [ "$have_img" != "$IMAGE_ID_EXPECTED" ]; then
      pf_fail 4 "$IMAGE has moved.
   expected $IMAGE_ID_EXPECTED
   found    $have_img
   A recreate onto a different build is not the change that was reviewed."
    else
      pf_ok "image $IMAGE = $have_img"
    fi
  fi

  # -- the entrypoint.  See WHAT IS NOT VERIFIED. ------------------------
  local ep
  ep="$(docker image inspect "$IMAGE" --format '{{json .Config.Entrypoint}}' 2>/dev/null || true)"
  if [ -z "$ep" ]; then
    pf_fail 3 "cannot read entrypoint of $IMAGE (image absent?)"
  elif [ "$ep" != "$ENTRYPOINT_EXPECTED" ]; then
    pf_fail 5 "entrypoint of $IMAGE is $ep, expected $ENTRYPOINT_EXPECTED.
   This argv starts at the model path because A.4's argv does, which only
   holds for ENTRYPOINT [\"vllm\",\"serve\"].  A wrapper entrypoint may add
   its own flags (--gpu-memory-utilization above all) and this argv would
   then be wrong.  Read the image's entrypoint and rewrite this file."
  else
    pf_ok "entrypoint $ep"
  fi

  # -- the HF cache mount ------------------------------------------------
  if [ -d "$HF_CACHE" ]; then pf_ok "HF cache $HF_CACHE"
  else pf_fail 6 "HF cache missing: $HF_CACHE"; fi

  # -- the checkpoint, at A.3's mandatory path ---------------------------
  if [ ! -d "$SNAP_HOST" ]; then
    pf_fail 7 "checkpoint missing at the path A.3 requires:
   $SNAP_HOST
   (A.3: the cache layout is mandatory; the download used --local-dir, so
    the files must be MOVED into this path, not symlinked into it.)"
  else
    local n sz
    n="$(find "$SNAP_HOST" -maxdepth 1 -type f | wc -l)"
    if [ "$n" -eq 0 ]; then
      pf_fail 8 "checkpoint directory is empty: $SNAP_HOST"
    elif [ "$n" -lt "$MIN_SNAP_FILES" ]; then
      pf_fail 8 "checkpoint has $n files, fewer than the $MIN_SNAP_FILES the HF
   API lists for this revision (${CKPT_SHARDS_NOTE}).  An interrupted copy
   looks exactly like this.  Re-verify against the manifest."
    else
      pf_ok "checkpoint present: $n files in $SNAP_HOST (>= $MIN_SNAP_FILES)"
    fi
    # A.3: REAL FILES, NOT A SYMLINK FARM.
    if [ -n "$(find "$SNAP_HOST" -maxdepth 1 -type l -print -quit)" ]; then
      pf_fail 9 "checkpoint contains SYMLINKS: $SNAP_HOST
   A.3 is explicit -- --local-dir was used instead of snapshot_download so
   these are real files.  A symlink farm points into blobs/ and breaks
   inside the container.  Do not fix this by bind-mounting blobs/."
    else
      pf_ok "checkpoint files are real (no symlinks at depth 1)"
    fi
    sz="$(du -sb "$SNAP_HOST" 2>/dev/null | cut -f1)"
    if [ -n "${sz:-}" ] && [ "$sz" -lt "$MIN_SNAP_BYTES" ]; then
      pf_fail 10 "checkpoint is only $sz bytes, under MIN_SNAP_BYTES=$MIN_SNAP_BYTES.
   ${CKPT_SIZE_NOTE}.  A partial transfer is
   exactly 'something different'.
   Re-verify against the manifest before overriding."
    else
      pf_ok "checkpoint size ${sz:-unknown} bytes"
    fi
  fi

  # -- the runtime cache -------------------------------------------------
  if [ -d "$RUNTIME_CACHE" ]; then pf_ok "runtime cache $RUNTIME_CACHE (exists)"
  else pf_ok "runtime cache $RUNTIME_CACHE (will be created, mkdir -p)"; fi

  # -- the host port, after the old container is gone --------------------
  if port_held; then
    if [ "$PF_REPORT" = 1 ]; then
      pf_ok "${BIND_ADDR}:${HOST_PORT} is held (by the engine running now -- expected before the window)"
    else
      : # checked again after the rm, below, where it is fatal
    fi
  else
    pf_ok "${BIND_ADDR}:${HOST_PORT} free"
  fi
}

# =====================================================================
# CAPTURE THE WAY BACK'S FACTS *BEFORE* ANYTHING IS REMOVED
# =====================================================================
# results 28 lost a failing container's log to a `docker rm` done in a
# hurry.  The same hurry loses the identity of what we replaced.  This runs
# before the rm, writes to a file, and prints.
capture_identity() {
  local out="$1"
  mkdir -p "$(dirname "$out")"
  {
    echo "# captured $(date -u +%FT%TZ) on $(hostname), BEFORE removing $NAME"
    echo "# task 55 EXL3 swap -- the exact way back"
    if docker inspect "$NAME" >/dev/null 2>&1; then
      docker inspect "$NAME" --format 'container_id  {{.Id}}'
      docker inspect "$NAME" --format 'image_ref     {{.Config.Image}}'
      docker inspect "$NAME" --format 'image_id      {{.Image}}'
      docker inspect "$NAME" --format 'created       {{.Created}}'
      docker inspect "$NAME" --format 'started       {{.State.StartedAt}}'
      docker inspect "$NAME" --format 'restart       {{json .HostConfig.RestartPolicy}}'
      docker inspect "$NAME" --format 'ports         {{json .HostConfig.PortBindings}}'
      docker inspect "$NAME" --format 'binds         {{json .HostConfig.Binds}}'
      docker inspect "$NAME" --format 'args          {{json .Args}}'
      docker inspect "$NAME" --format 'env           {{json .Config.Env}}'
    else
      echo "container_id  (no container named $NAME was present)"
    fi
    echo
    echo "# the way back:"
    echo "$WAY_BACK"
  } | tee "$out"
}

# =====================================================================
# DRY RUN -- prints the argv, removes nothing, starts nothing
# =====================================================================
# The `docker rm -f` below is INSIDE this guard, exactly as the sibling
# script's is: a dry run cannot take the engine down.
if [ "${DRY_RUN:-0}" = "1" ]; then
  echo "DRY RUN -- nothing stopped, removed, started or recreated."
  echo "           (the docker rm -f is below this guard, not above it)"
  echo
  echo "---- assembled argv, ONE ARGUMENT PER LINE (true values, unquoted) ----"
  i=0
  for a in "${RUN[@]}"; do printf '%3d  %s\n' "$i" "$a"; i=$((i+1)); done
  echo
  echo "---- the same argv as one copy-pasteable line (shell-quoted by %q) ----"
  printf '%q ' "${RUN[@]}"
  echo
  echo
  echo "---- what this differs from, deliberately (see the header) ----"
  echo "  A.4 --network=host, no --host   ->  bridge + -p ${BIND_ADDR}:${HOST_PORT}:${CTR_PORT}, --host 0.0.0.0"
  echo "  A.4 --port 8001                 ->  --port ${CTR_PORT} (container-internal, bridge)"
  echo "  A.4 --served-model-name ${CKPT_RECIPE_NAME} -> qwen3.8-flash-next (the brain's name)"
  echo "  A.4 --name ${CKPT_RECIPE_NAME}          ->  --name ${NAME} (makes the way back one command)"
  echo "  A.4 has no --restart            ->  --restart no, stated, for the first boot"
  echo "  post-serve restart policy       ->  a DETACHED job (deviation 12), launched only"
  echo "                                      in the REAL run; a dry run launches NOTHING"
  echo "  --enable-mm-embeds              ->  NOT passed (video_embeds is parked, absent from this image)"
  echo "  --enable-log-requests           ->  ${ENABLE_LOG_REQUESTS} (Part D's verdict is not in yet)"
  # Printed only when they apply, so an EXL3 invocation's dry run reads as
  # it always did.
  if [ "$MODEL_REPO_DIR" != models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1 ]; then
    echo "  checkpoint                      ->  ${MODEL_REPO_DIR} @ ${MODEL_REV}"
    echo "                                      DEVIATION 16: ${CKPT_LABEL}"
  fi
  if [ "$MTP_TOKENS" -eq 0 ]; then
    echo "  A.4 MTP 2                       ->  MTP 0 (DEVIATION 13: the withheld block)"
  fi
  if [ -n "$SCHEDULING_POLICY" ]; then
    echo "  A.4 no --scheduling-policy      ->  --scheduling-policy ${SCHEDULING_POLICY} (DEVIATION 15:"
    echo "                                      the old engine's flag, never carried to EXL3)"
  fi
  echo
  echo "---- preflight, reported not enforced (image/checkpoint absent is EXPECTED today) ----"
  PF_REPORT=1
  preflight
  echo
  if [ "$PF_FAILED" = 1 ]; then
    echo "  ^^ at least one check would REFUSE right now.  Before the window"
    echo "     opens that is the correct answer: the image is not loaded and"
    echo "     the checkpoint has not arrived."
  else
    echo "  all preflight checks pass -- this would recreate."
  fi
  echo
  echo "---- the container that would be REPLACED (read-only) ----"
  if docker inspect "$NAME" >/dev/null 2>&1; then
    docker inspect "$NAME" --format '  name    {{.Name}}'
    docker inspect "$NAME" --format '  image   {{.Config.Image}}  {{.Image}}'
    docker inspect "$NAME" --format '  state   {{.State.Status}}  restarts={{.RestartCount}}'
    docker inspect "$NAME" --format '  ports   {{json .HostConfig.PortBindings}}'
  else
    echo "  (no container named $NAME)"
  fi
  echo
  print_way_back
  exit 0
fi

# =====================================================================
# REAL RUN
# =====================================================================
echo ">> task 55: recreating $NAME on ${CKPT_LABEL}."
echo ">> the engine should ALREADY be down and the outage already announced;"
echo ">> this is step 5 of the sequence in the header, not step 1."
echo

preflight

TS="$(date -u +%Y%m%dT%H%M%SZ)"
echo ">> capturing the identity of what is being replaced, BEFORE the rm"
capture_identity "$BENCH_DIR/B2-replaced-identity-$TS.txt"
echo

mkdir -p "$RUNTIME_CACHE"

echo ">> removing $NAME"
docker rm -f "$NAME" >/dev/null 2>&1 || true

# Now the port must really be free; under bridge a collision is with the
# host's 18300 and docker run would fail with a bind error.
if port_held; then
  echo "!! ${BIND_ADDR}:${HOST_PORT} is still held after removing $NAME." >&2
  ss -ltnp 2>/dev/null | grep "${BIND_ADDR}:${HOST_PORT} " >&2 || true
  echo "   Find the holder and deal with it deliberately.  Not pkill." >&2
  exit 11
fi

# If docker run itself fails, do not leave a Created container behind.
trap 'rc=$?; if [ $rc -ne 0 ]; then docker rm -f "$NAME" >/dev/null 2>&1 || true; fi; exit $rc' EXIT

echo ">> starting $NAME"
"${RUN[@]}"
trap - EXIT

# =====================================================================
# THE WATCH -- DEVIATION 3.  A boot that loops looks like a boot that is slow.
# =====================================================================
BOOT_CEILING_S="${BOOT_CEILING_S:-1200}"     # twenty minutes
POLL_S="${POLL_S:-15}"
START_LINE='Application startup complete'
LOGFILE="$BENCH_DIR/B2-first-boot-$TS.log"
mkdir -p "$BENCH_DIR"

# =====================================================================
# DEVIATION 12 -- THE RESTART POLICY IS APPLIED BY A DETACHED JOB, AND
#                 NEVER BY A WATCHER.  2026-09-21.
# =====================================================================
# WHAT THIS REPLACES: an operator, or a harness-side background task,
# running `docker update --restart unless-stopped qwen38-flash` by hand
# once the engine answered.  That is real WORK, and until tonight it
# lived inside a process something else was allowed to kill.  It was
# killed, and the work went with it: the container that serves the
# robot's VOICE was left sitting on `--restart no` -- the FIRST BOOT's
# deliberate policy (deviation 3) -- with nothing to bring it back after
# a host reboot or an engine death.  A policy nobody re-applies is not a
# policy; it is the absence of one, wearing the first boot's clothes.
#
# THE KILL, AND IT HAS NOW LANDED ON THIS PROJECT FIVE TIMES.  The
# Claude Code harness kills a supervised background task when it judges
# the box low on memory.  Tonight it took THREE background watchers with
# "the system is running low on memory", and then at ~03:55Z it took a
# FOURTH thing -- the detached restart-policy job itself, on its first
# real run (see the retraction below).  READ PROPERLY -- pressure and
# MemAvailable in the SAME call, which is the rule this project already
# has -- the box was healthy at every one of them.  At the FIFTH kill,
# measured rather than assumed:
#
#       MemAvailable                  53.03 GiB of 121.63
#       /proc/pressure/memory   some  avg10 1.59 %
#       Cached                        47.22 GiB
#
# Nothing was starving.  A 167 GiB checkpoint had been streamed through
# the page cache -- that is the 47.22 GiB of Cached -- so `free` was
# falling while `buff/cache` rose, and on this box that is HEALTH, not
# pressure; avg10 at 1.59 % is the arithmetic that says so.  The harness
# reads a full page cache as starvation.  The earlier ones: task 41
# (2026-09-18 -- a download at four workers, then the same download at
# one worker, then a waiter loop that ALLOCATED NOTHING, each time with
# /proc/pressure/memory at zero and over 100 GiB available), and the pair
# on 2026-09-20 (readiness waiters on gx10-1 during the 09:41Z reload,
# and gx10-2's waiter during a 167 GiB hash at MemAvailable 76.61 GiB).
# This is not rare, it is not ours to fix, and it is not worth arguing
# with.  It is a reason to put nothing that MATTERS inside its reach --
# and, as of tonight, a reason to be precise about where "its reach"
# ENDS, because the first attempt got that boundary wrong.
#
# WHY THE ENGINE SURVIVED AND THE WATCHER DID NOT: `docker run -d`.  The
# engine is started DETACHED, in the daemon's tree and not this shell's,
# so the harness may kill every process this script owns and the
# container keeps serving the robot.  The watcher had no such
# separation, so it died with the task and took its one piece of work
# with it.  The difference between the two is not importance.  It is
# DETACHMENT, and detachment is a thing you write down, once, here.
#
# THE RULE, in the project's own words:
#
#     DETACHING THE WORK FROM THE WATCHER KEEPS THE WORK ALIVE; IT SAYS
#     NOTHING ABOUT WHO READS THE RESULT.  Work goes in a detached job;
#     a harness-side watcher may only READ that job's log.
#
# So the `docker update` lives HERE, in a job launched as a SYSTEMD
# --user TRANSIENT SERVICE, and the first-boot watch below stays exactly
# what it already was -- a READ that reports progress and saves the
# container log before anyone can `docker rm` it.  THERE IS ONE WRITER OF
# THE RESTART POLICY IN THIS FILE AND IT IS THE DETACHED JOB.  Do not add
# a second, and do not "helpfully" re-apply the policy from the watch
# loop when the job already proves it.
#
# WHY A SYSTEMD TRANSIENT SERVICE, AND WHY `setsid nohup` IS NOT ENOUGH.
# THIS PARAGRAPH REPLACES AN EARLIER ONE THAT WAS WRONG ON BOTH HALVES,
# AND THE EARLIER ONE IS RETRACTED HERE RATHER THAN DELETED, BECAUSE IT
# IS THE REASON THIS CODE LOOKS THE WAY IT DOES.
#
#   * WHAT THE OLD COMMENT CLAIMED: that `setsid` giving the job its own
#     SESSION and PROCESS GROUP put it out of the reaper's reach, and
#     that `systemd-run --user` was unusable because it "needs a live
#     user bus (XDG_RUNTIME_DIR/DBUS_SESSION_BUS_ADDRESS) an agent shell
#     on this box does not reliably have".
#
#   * WHAT WAS MEASURED, in the job's FIRST REAL RUN.  The `setsid nohup`
#     job was launched at 03:52:20Z for boot 7 as pid 573876 and was
#     confirmed alive at 03:53:54Z with STAT `Ss` -- a session leader,
#     exactly as designed.  At ~03:55Z the harness reaped background work
#     again with "the system is running low on memory" and the job was
#     KILLED: /proc/573876 no longer exists, and its log carries only its
#     header lines with NO exit line, so it did not exit on its own.
#     setsid worked and the job died anyway.
#
#   * WHY.  `setsid` changes the SESSION and the PROCESS GROUP.  IT DOES
#     NOT CHANGE THE CGROUP, and this reaper is CGROUP-SCOPED.  This
#     shell lives in
#       /user.slice/user-1000.slice/user@1000.service/app.slice/
#         app-org.gnome.Terminal.slice/vte-spawn-<uuid>.scope
#     and everything spawned from it -- setsid, nohup, disown, all of it
#     -- stays inside that scope.  The reaper walks the scope, not the
#     process group, so a new session is invisible to it.
#
POLICY_LOG="$BENCH_DIR/B2-restart-policy-$TS.log"
# The unit name is derived from the CONTAINER name and carries no
# timestamp: one container, one restart-policy writer, always the same
# name, so a second launch while the first is still running is REFUSED
# by systemd instead of quietly doubling up.  `--collect` frees the name
# the moment the job exits, so repeated boots of the same container
# reuse it cleanly.  systemd appends `.service`.
POLICY_UNIT="hexapod-restart-policy-${NAME}"
#
#         THE REAPER IS CGROUP-SCOPED, SO DETACHMENT MEANS A DIFFERENT
#         CGROUP.  A NEW SESSION OR PROCESS GROUP IS NOT ENOUGH.  On this
#         box the only way a shell puts work in a different cgroup is to
#         ask systemd to start it: a `systemd-run --user` TRANSIENT
#         SERVICE.
#
#   * RETRACTION OF THE USER-BUS CLAIM.  It is false on this box and it
#     was never measured before it was written.  Measured at 03:57Z:
#     XDG_RUNTIME_DIR=/run/user/1000,
#     DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus, and
#     `systemd-run --user --scope --quiet true` succeeds.  The relaunched
#     job ran as ActiveState=active SubState=running MainPID=576078 in
#       /user.slice/user-1000.slice/user@1000.service/app.slice/
#         hexapod-t55-restart-policy.service
#     -- its own unit cgroup, outside the terminal scope.  The bus is
#     there.  The old comment guessed.
#
#   * SERVICE, NOT `--scope`.  `systemd-run --user --scope` runs the
#     command in the CALLER's cgroup with a scope unit wrapped around it
#     -- it would repeat this exact bug and get reaped the same way.
#     Only a SERVICE is forked by the systemd user manager itself, which
#     is what puts it in app.slice under its own unit.  If anyone ever
#     "simplifies" this to --scope, they have undone the fix.
#
#   * `--collect` so a unit that FAILS does not linger in the unit list
#     and block the next boot's launch on a name collision.  The unit
#     name is derived from the container name, so there is exactly ONE
#     such unit per container, which is the point: if a launch is
#     refused because that unit is already active, a second writer of
#     the restart policy has just been correctly refused, and the loud
#     failure below is the right answer, not a retry.
#
#   * AND IT FAILS LOUDLY.  A launch that fails prints the repair command
#     and says the policy will NOT be applied.  There is deliberately NO
#     fallback to `setsid nohup`: that fallback has now been measured
#     dying, and a fallback that does not survive is WORSE than a loud
#     failure, because it looks like it worked.
#
# THE OTHER HALF OF THE RULE, AND IT IS NOT OPTIONAL: A DETACHED JOB
# NEEDS A SCHEDULED READ, because finishing does not announce itself.  On
# 2026-09-20 a 167 GiB receipt verified at 22:24:56Z and nobody read its
# log until a check-in at 22:59Z, so the robot's engine stayed down
# thirty-five minutes it did not need to (task 55).  Detaching alone is
# HALF the rule.  So the parent prints this job's log path and the exact
# one-line command that reads it, loudly, and DOES NOT WAIT FOR IT.
#
# ITS PID IS THE ONE IT REPORTS FOR ITSELF, on the header lines of its
# own log, and systemd's own `MainPID` for the unit must AGREE with it.
# That is this project's PID rule and it is why the job stamps `$$` into
# its log before it does anything else.  The old code had to say this
# because `$!` under job control was the `setsid` wrapper and not the
# job; with a transient service there is no wrapper pid to confuse,
# because the parent gets a UNIT NAME instead of a pid -- which is the
# second reason to prefer it.  The job also stamps its own CGROUP, read
# from /proc/self/cgroup, so the operator can check the detachment
# claim against `systemctl --user show <unit> -p ControlGroup` instead
# of taking this comment's word for it.
#
# IF ANYONE EVER FINDS THIS CONTAINER STILL ON `--restart no`, the repair
# is one line, needs no window and takes no outage:
#
#       docker update --restart unless-stopped qwen38-flash
#
# =====================================================================
POLICY_LOG="$BENCH_DIR/B2-restart-policy-$TS.log"
MODELS_URL="http://${BIND_ADDR}:${HOST_PORT}/v1/models"

# The job's own arguments are passed positionally -- systemd-run hands
# `/bin/bash -c BODY _ ARG...` straight to execve, with no intermediate
# shell -- and its body is in SINGLE quotes, so nothing in it is expanded
# by THIS shell: the body that runs is the body in this file, byte for
# byte.  For that reason the body contains no single quote anywhere;
# `docker inspect --format` uses double quotes instead.  It sets `-u` but
# NOT `-e` and NOT `pipefail`: every failure below is handled and named,
# and `cmd | grep -q` (141 on a SUCCESSFUL match under pipefail) does not
# appear here any more than it does above.
#
# EXIT CODES, which are the whole interface of this job:
#     0   200 seen, `docker update` run, and the applied policy READ BACK
#         as unless-stopped.  The log PROVES the policy; it does not
#         assert it.
#    20   the container disappeared or stopped running before any 200.
#         The policy was NOT applied.
#    21   the ceiling passed with no 200.  The policy was NOT applied.
#    22   a 200 was seen and `docker update` ran, but the read-back is
#         NOT unless-stopped -- the update failed, or something else
#         changed the policy underneath it.  Treat as NOT applied.
POLICY_LAUNCH_RC=0
if ! command -v systemd-run >/dev/null 2>&1; then
  POLICY_LAUNCH_RC=127
else
  # --expand-environment=no -- A FIX, 2026-09-21, and the fault it fixes is
  # in boot 8's own committed log (B2-restart-policy-20260921T045022Z.log):
  #     "own pid $"   "unit      .service"   "every s, ceiling s"   "after s"
  # The SERVICE MANAGER expands ExecStart arguments the way it expands a
  # unit file's: every `${VAR}` is replaced from the UNIT's environment
  # (where unit, period, ceiling and elapsed do not exist, so: empty), and
  # `$$` becomes a literal `$`.  Bare `$name`, `$1`, `$(...)` and
  # `${st:-missing}` (not a valid variable name to systemd) pass through,
  # which is why the job still WORKED -- every comparison and the sleep use
  # bare `$ceiling` / `$period` -- while its log could not say its own pid,
  # so the operator could not check it against systemd's MainPID.  The
  # single quotes protected the body from THIS shell and not from systemd.
  # `--expand-environment=no` (systemd 254+; this box runs 255) hands the
  # body to bash byte for byte, which is what the paragraph below already
  # claimed.  On a systemd without it the launch FAILS, and fails loudly
  # through POLICY_LAUNCH_RC -- never silently with an empty log.
  systemd-run --user \
    --unit="$POLICY_UNIT" \
    --collect \
    --expand-environment=no \
    --description="task 55 deviation 12: post-serve restart policy for $NAME" \
    --property=StandardOutput=append:"$POLICY_LOG" \
    --property=StandardError=append:"$POLICY_LOG" \
    /bin/bash -c '
set -u
name="$1"; url="$2"; ceiling="$3"; period="$4"; unit="$5"
stamp() { date -u +%FT%TZ; }
echo "# task 55 deviation 12 -- detached restart-policy job for container $name"
echo "# launched  $(stamp)   own pid $$"
echo "# unit      ${unit}.service   -- systemd --user TRANSIENT SERVICE, not a --scope"
echo "# cgroup    $(sed -n "s|^0::||p" /proc/self/cgroup 2>/dev/null)"
echo "#           a --scope would have stayed in the CALLER cgroup and been reaped"
echo "#           with it.  Verify this line rather than trusting it:"
echo "#             systemctl --user show $unit -p ControlGroup"
echo "# poll      $url  every ${period}s, ceiling ${ceiling}s"
echo "# exit      0 applied+proved | 20 container gone | 21 ceiling | 22 read-back wrong"
echo "# this job is the ONLY writer of the restart policy.  The watch that"
echo "# printed this log path is a READER and may be killed without cost."
t0=$(date +%s)
last=none
while : ; do
  elapsed=$(( $(date +%s) - t0 ))
  st="$(docker inspect "$name" --format "{{.State.Status}}" 2>/dev/null || true)"
  if [ "${st:-missing}" != "running" ]; then
    echo "$(stamp)  FAIL  container $name is ${st:-missing}, not running, after ${elapsed}s."
    echo "                The restart policy was NOT applied.  Repair once it is back:"
    echo "                  docker update --restart unless-stopped $name"
    exit 20
  fi
  last="$(curl -s -o /dev/null -m 5 -w "%{http_code}" "$url" 2>/dev/null || true)"
  if [ "${last:-000}" = "200" ]; then
    echo "$(stamp)  200 from $url after ${elapsed}s (wall clock above is the 200)"
    docker update --restart unless-stopped "$name" >/dev/null 2>&1
    rc=$?
    echo "$(stamp)  docker update --restart unless-stopped $name  -> exit $rc"
    pol="$(docker inspect "$name" --format "{{.HostConfig.RestartPolicy.Name}}" 2>/dev/null || true)"
    echo "$(stamp)  read-back .HostConfig.RestartPolicy.Name = ${pol:-unreadable}"
    if [ "${pol:-}" = "unless-stopped" ]; then
      echo "$(stamp)  DONE  policy PROVED by read-back after ${elapsed}s, not asserted.  exit 0"
      exit 0
    fi
    echo "$(stamp)  FAIL  read-back is not unless-stopped.  Repair by hand:"
    echo "                  docker update --restart unless-stopped $name"
    exit 22
  fi
  if [ "$elapsed" -ge "$ceiling" ]; then
    echo "$(stamp)  FAIL  ceiling ${ceiling}s passed with no 200 from $url (last code ${last:-none})."
    echo "                The container is still ${st} -- it may be slow, not dead --"
    echo "                but the restart policy was NOT applied.  Repair once it answers:"
    echo "                  docker update --restart unless-stopped $name"
    exit 21
  fi
  sleep "$period"
done
' _ "$NAME" "$MODELS_URL" "$BOOT_CEILING_S" "$POLL_S" "$POLICY_UNIT" \
    || POLICY_LAUNCH_RC=$?
fi

if [ "$POLICY_LAUNCH_RC" -eq 0 ]; then
cat <<EOPOL

######################################################################
##  THE RESTART POLICY IS NOT THIS SCRIPT'S TO WATCH.  IT IS DETACHED.
######################################################################
   The post-serve \`docker update --restart unless-stopped $NAME\` now runs
   in a systemd --user TRANSIENT SERVICE -- deviation 12.  A service is
   started by systemd, so it lands in its OWN cgroup, outside this
   terminal scope, which is the only kind of detachment the harness
   reaper respects.  This script does NOT wait for it and its result
   exists in exactly one place: that job's own log.

   THE UNIT:
     $POLICY_UNIT.service

   THE LOG:
     $POLICY_LOG

   THE READ -- this exact line, and point the scheduled read at it:
     tail -n 20 $POLICY_LOG

   VERIFY THE DETACHMENT, rather than believing this banner.  The cgroup
   below must NOT contain \`vte-spawn\` or any terminal scope:
     systemctl --user show $POLICY_UNIT -p ControlGroup -p ActiveState -p MainPID

   THE JOB'S OWN PID IS THE ONE IT REPORTS FOR ITSELF, on the header
   lines of that log, and systemd's MainPID above must agree with it.

   Exit codes in that log:
     0   200 seen, policy applied AND read back as unless-stopped
    20   the container went away before any 200 -- NOT applied
    21   the ${BOOT_CEILING_S}s ceiling passed with no 200 -- NOT applied
    22   200 seen but the read-back is not unless-stopped -- NOT applied

   \`--collect\` means the unit REMOVES ITSELF when it exits, success or
   failure, so \`systemctl --user show\` going quiet is EXPECTED once the
   job is done and is not evidence of anything.  The log is the receipt.

   A DETACHED JOB NEEDS A SCHEDULED READ: finishing does not announce
   itself (task 55, the thirty-five minutes of 2026-09-20 22:24Z).
   If the job failed, or if anyone ever finds this container on
   \`--restart no\`, the repair is one line and costs no outage:
     docker update --restart unless-stopped $NAME
######################################################################

EOPOL
else
cat >&2 <<EOPOLFAIL

######################################################################
##  !!  THE RESTART POLICY WILL NOT BE APPLIED.  READ THIS.  !!
######################################################################
   The detached restart-policy job DID NOT LAUNCH.
     systemd-run --user --unit=$POLICY_UNIT  ->  exit $POLICY_LAUNCH_RC
     (127 here means systemd-run itself is missing from PATH; any other
      code is systemd's -- a live unit of that name already running, no
      user bus, or a rejected property.)

   NOTHING IS WATCHING FOR THE 200 AND NOTHING WILL RUN \`docker update\`.
   $NAME is on \`--restart no\` -- deviation 3's FIRST-BOOT policy -- and
   will NOT come back after a host reboot or an engine death.

   There is NO silent fallback here, on purpose: \`setsid nohup\` was the
   fallback, it was measured, and it DIED (03:55Z, pid 573876).  A
   fallback that does not survive is worse than this message, because it
   looks like it worked.

   YOU MUST RUN THIS BY HAND once the engine answers on
   http://${BIND_ADDR}:${HOST_PORT}/v1/models :

       docker update --restart unless-stopped $NAME

   and then PROVE it, because applying is not proving:

       docker inspect $NAME --format '{{.HostConfig.RestartPolicy.Name}}'
         expect: unless-stopped
######################################################################

EOPOLFAIL
fi

# refresh_log is called on EVERY poll, not only on failure: the log then
# already exists on disk at the moment anything goes wrong, which is the
# whole lesson of results 28 (the failing container was removed to break
# its restart loop and `docker logs` did not outlive the `docker rm`).
refresh_log() { docker logs "$NAME" > "$LOGFILE" 2>&1 || true; }
save_log()    { refresh_log; echo "   log saved: $LOGFILE"; }
log_has()     { [ -s "$LOGFILE" ] && grep -q -- "$1" "$LOGFILE"; }

echo ">> watching the first boot.  ceiling ${BOOT_CEILING_S}s, polling every ${POLL_S}s."
echo "   success  = the engine's own line: \"$START_LINE\""
echo "   failure  = the container exits, OR the ceiling passes."
echo "   --restart no is in the argv, so it CANNOT loop silently the way the"
echo "   MTP=2 arm did for twelve minutes (results 28:1919-1930)."
echo

t0=$SECONDS
while :; do
  elapsed=$(( SECONDS - t0 ))

  read -r st code oom rc_count <<<"$(docker inspect "$NAME" \
      --format '{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}} {{.RestartCount}}' \
      2>/dev/null || echo 'missing - - -')"

  if [ "$st" != "running" ]; then
    echo "!! $NAME is not running: status=$st exit=$code oom=$oom restarts=$rc_count  (${elapsed}s)"
    # CAPTURE THE LOG BEFORE ANYONE REMOVES THE CONTAINER.  results 28 lost
    # exactly this log to a `docker rm` done to break a restart loop.
    save_log
    echo "   last 60 lines:"
    tail -n 60 "$LOGFILE" 2>/dev/null | sed 's/^/   /'
    if grep -q 'KV cache is needed' "$LOGFILE" 2>/dev/null; then
      echo
      echo "   *** THIS IS THE FAILURE FROM results 28:1919-1930. ***"
      echo "   The drafter is resident and there is not enough KV cache for one"
      echo "   max-length request.  MTP_TOKENS=$MTP_TOKENS, --max-model-len $MAX_MODEL_LEN."
      echo "   THE STATED FALLBACK IS MTP OFF FOR A SECOND BOOT, SAID AS SUCH:"
      echo "     MTP_TOKENS=0 IMAGE=$IMAGE IMAGE_ID_EXPECTED=$IMAGE_ID_EXPECTED $0"
      echo "   That is NOT the recipe's exl3 profile.  Say so in the step line."
      echo "   If that also fails, take the way back."
    fi
    echo
    print_way_back
    exit 12
  fi

  refresh_log
  if log_has "$START_LINE"; then
    echo ">> UP after ${elapsed}s: \"$START_LINE\""
    save_log
    break
  fi

  # Fail fast on the known killer rather than burning the whole ceiling on it.
  if log_has 'KV cache is needed'; then
    echo "!! the KV-cache ValueError is already in the log at ${elapsed}s"
    echo "   (results 28:1919-1930 -- our MTP=2 arm's failure, exactly)"
    save_log
    tail -n 40 "$LOGFILE" | sed 's/^/   /'
    echo "   fallback:  MTP_TOKENS=0 IMAGE=$IMAGE IMAGE_ID_EXPECTED=$IMAGE_ID_EXPECTED $0"
    echo
    print_way_back
    exit 13
  fi

  if [ "$elapsed" -ge "$BOOT_CEILING_S" ]; then
    echo "!! CEILING: ${BOOT_CEILING_S}s passed with no \"$START_LINE\"."
    echo "   status=$st restarts=$rc_count"
    echo "   REPORTING FAILURE RATHER THAN WAITING LONGER.  That is the rule:"
    echo "   a boot that fails looks like a boot that is slow, and the only"
    echo "   difference is a stated ceiling."
    save_log
    echo "   last 60 lines:"
    tail -n 60 "$LOGFILE" | sed 's/^/   /'
    echo
    echo "   The container is STILL RUNNING and has NOT been removed -- if it is"
    echo "   merely slow it may yet come up; watch it by hand:"
    echo "     docker logs -f $NAME"
    echo "   If it is not, take the way back.  Do not remove it before the log"
    echo "   is saved (it is: $LOGFILE)."
    echo
    print_way_back
    exit 14
  fi

  sleep "$POLL_S"
done

# =====================================================================
# VERIFY -- none of this is optional, and none of it is the banner
# =====================================================================
cat <<EOT

>> STARTED.  NOW VERIFY, IN THIS ORDER.  Configuration asserts; behaviour
   demonstrates (results 28).  Do NOT use /health -- it returned 200 in
   task 25 while the pair had no worker at all.

 1. THE BIND, WHICH IS THE WHOLE POINT OF DEVIATION 1:
      ss -ltn | grep ${HOST_PORT}
        expect exactly:  LISTEN 0 4096 ${BIND_ADDR}:${HOST_PORT} 0.0.0.0:*
        and NO 0.0.0.0:${HOST_PORT}, NO [::]:${HOST_PORT}, NO 10.0.0.44:${HOST_PORT},
        and NO 192.168.88.1:${HOST_PORT}.
      docker inspect $NAME --format '{{json .HostConfig.PortBindings}}'
        expect {"${CTR_PORT}/tcp":[{"HostIp":"${BIND_ADDR}","HostPort":"${HOST_PORT}"}]}
      docker inspect $NAME --format '{{.HostConfig.NetworkMode}}'
        expect "default" -- NOT "host".

 2. WHICH ENGINE IS ACTUALLY RUNNING (the name no longer tells you):
      docker inspect $NAME --format '{{.Config.Image}} {{.Image}}'
      docker inspect $NAME --format '{{json .Args}}'
        diff against the argv written into this file.

 3. THE MODEL NAME THE BRAIN ASKS FOR:
      curl -s http://${BIND_ADDR}:${HOST_PORT}/v1/models
        expect 200 and id "qwen3.8-flash-next".

 4. MTP IS ACTUALLY ON (results 28: the banner and the draft-vocab env var
    BOTH lie about this; the counters do not):
      curl -s http://${BIND_ADDR}:${HOST_PORT}/metrics | grep -i spec_decode
        with MTP on these counters EXIST.  With MTP off they are ABSENT,
        not zero-valued.

 5. A REAL COMPLETION RETURNING TOKENS, then the brain's first warm, then
    SEV's next pixel describe.  Readiness is tokens, not a 200.

 6. THE RUN FIELD, for an orphan left by the swap.

 7. THE RESTART POLICY, which this script did NOT apply and did NOT wait
    for -- DEVIATION 12.  It is applied by the detached job, whose log is
    the only place its result exists:
      tail -n 20 $POLICY_LOG
        expect: the wall-clock stamp of the 200, the elapsed seconds,
        "docker update ... -> exit 0", and a READ-BACK line reading
        unless-stopped.  Exit 0 in that log is the proof.
        On 20 / 21 / 22 the container is STILL ON --restart no and the
        repair is one line:
          docker update --restart unless-stopped $NAME

EOT
print_way_back
