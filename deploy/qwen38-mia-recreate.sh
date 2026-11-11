#!/usr/bin/env bash
# =====================================================================
# TASK 58 PART B (C.4) -- recreate the voice engine `qwen38-flash` on
# MiaAI-Lab's single-Spark runtime serving
#     local-inference-lab/Qwen3.8-Flash-Next-NVFP4 @ 7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd
# on gx10-1, AS IT SERVED ON gx10-2 (bench/58/gx10-2/), with six named
# deviations and nothing else -- plus D7 (MTP_TOKENS=0, boot 2), OFF unless
# asked for; unset, this file does exactly what it did before D7 -- plus
# D8 (-e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo, SECURITY), ON by
# default since 2026-09-21: every argv from here on carries both unless
# D8_LOOPBACK_INTERNAL=0, which removes both.
# D8 was added with `bash -n` and DRY_RUN=1 only (boot 2 serving); its
# post-boot listener check has not yet met a real boot.
#
# Written on gx10-1, 2026-09-21, with arm C (the EXL3 engine) serving.
# Sibling of deploy/qwen38-exl3-recreate.sh; its conventions are carried
# over (named deviations, DRY_RUN prints the full argv, --restart no on
# the first boot, a watch that only READS, the restart policy applied by
# a detached systemd --user transient SERVICE that reads it back).
#
# WHAT HAS BEEN RUN: `bash -n` and DRY_RUN=1 only, by its author, with
# arm C serving.  NOTHING WAS STAGED, STOPPED, PULLED, BUILT OR STARTED.
# STAGE_ONLY=1 and the real run have never run.  See "WHAT IS NOT
# VERIFIED" at the end of this header.
#
# =====================================================================
# THE APPROACH: (a), MiaAI's start.sh in its own --no-launch mode, and
# OUR execution of the command it writes.  Not (b).
# =====================================================================
#   start.sh does NOT merely issue a `docker run`.  On every launch it
#   (start.sh:563-620):
#     1. extracts NINE pristine vLLM modules from the image
#        (`docker create IMAGE /bin/true`, `docker cp`, `docker rm`) into
#        files/*.orig and files/ple_offload/orig/,
#     2. runs MiaAI's four patch generators plus the draft-vocab one
#        (patch_ple_layer.py, patch_modelopt_mxfp8.py, patch_qsa_fp8_kv.py,
#        patch_mtp_draft_vocab.py, patch_ple_offload.py) over them, and
#     3. bind-mounts the nine REWRITTEN modules read-only over the image's
#        own vllm package (start.sh:765-773) -- that is how the image's
#        modules are "rewritten at container start": not inside the
#        container, but by mounts built on the host before it starts.
#   It also derives --gpu-memory-utilization and the cgroup --memory from
#   this box's MemTotal and HOST_RESERVE_GIB (start.sh:458-487).
#
#   (b), our own `docker run`, would have to reproduce all of that -- the
#   extraction, five generators and the budget arithmetic -- and would
#   then be OUR reimplementation of the runtime rather than the runtime
#   gx10-2 served.  Ryan's ruling (handoff 15:32Z): "MiaAI-Lab's four as
#   they ship at the pinned commit, applied by its own start.sh, none of
#   ours, our deviations only on the argv".  So (a).
#
#   Plain (a) -- `./start.sh` launching -- is refused, for three reasons
#   read in its code:
#     * it binds --host 0.0.0.0 under --network host (start.sh:753, :780):
#       every interface on this box, the house LAN included;
#     * it removes the container by name with `docker rm -f` (start.sh:804)
#       and stops the previous watchdog with `pkill -f` (start.sh:812) --
#       this project stops processes by PID or unit, never by pattern;
#     * it follows `docker logs -f` in the foreground as its watch.
#   So we run start.sh with `--no-launch` (start.sh:74, :786-791), which
#   does steps 1-3 and the budget, writes the command to .last_launch.sh
#   and exits 0 -- exactly what gx10-2 did ("used the script's own
#   --no-launch mode and changed one line to --host 127.0.0.1", handoff
#   17:00Z).  This file then PARSES that written command, applies D1-D6
#   to it, prints the diff, and executes the result itself.
#
#   THE READ-ONLY CLONE STAYS READ-ONLY.  start.sh writes into its own
#   directory (.env is read from it, files/*_patched.py, files/*.orig,
#   files/ple_offload/, .last_launch.sh, logs/).  ~/Repos/Qwen3.8-Flash-
#   Next-Single-DGX-Spark is never written: this file extracts commit
#   e74e7af934c19799eca5a2c0dc9f97bc6decd784 with `git archive` (a read)
#   into STAGE_DIR, checks every staged file against the commit's blob
#   with cmp, copies gx10-2's .env in beside it, and runs THAT copy's
#   start.sh.  STAGE_DIR is persistent (not /dev/shm) because the nine
#   patched modules are BIND-MOUNT SOURCES of a container that will run
#   under unless-stopped: a reboot that cleared tmpfs would bring the
#   container back to a missing mount.  It is written only inside the
#   outage (the engine down), so the page-cache rule is not engaged; the
#   extraction is nine named .py files (their sizes are recorded after).
#   DO NOT DELETE STAGE_DIR WHILE THE CONTAINER EXISTS.
#
#   THE .env IS gx10-2's, BYTE FOR BYTE: bench/58/gx10-2/B-smoke-boot.env
#   (HOST_RESERVE_GIB=30 -- NOT 26, which got attempt 2 killed by the
#   watchdog; MTP 3, fp8 KV, bfloat16 mamba state, 262144, MAX_NUM_SEQS 4,
#   MAX_NUM_BATCHED_TOKENS 2048, KV_TARGET_GIB 20, HOST_SLACK_GIB 5).  Its
#   sha256 must equal the committed blob's, and it must hold no
#   uncommented HF_TOKEN line (counted, never printed; it holds none).
#   Its PORT=8899 and TP1_CONTAINER_NAME=vllm-t58-smoke are LEFT IN IT and
#   replaced on the written command (D1, D3), so the .env that shapes the
#   profile is provably the one that served.  start.sh is run under
#   `env -i` (HOME, USER, PATH, LANG only), because start.sh lets the
#   ENVIRONMENT override the .env (start.sh:92-131) and would copy an
#   HF_TOKEN from our shell into the written command (start.sh:764).
#
#   Guards BEFORE start.sh runs, because --no-launch still acts:
#     * no image  -> start.sh runs `docker pull` (start.sh:571-574);
#     * no table  -> start.sh runs a `docker run --rm` build (start.sh:640-647),
#       which is also NOT evidence the sidecar was validated (it only
#       tests `ls *.packed_u8`).  The table is built explicitly in the
#       window (step 6 below) and verified before this file runs.
#     So the image id and the table's presence are checked first and the
#     staging refuses without them.
#
#   INHERITED AND NAMED -- start.sh:414 runs `pgrep -f "ComfyUI/main.py"`
#   even under --no-launch.  It is a READ (no signal), and its pattern
#   cannot match the searcher (our command lines do not contain it), but
#   it is a pattern search and this project's rule is PID/unit only.  It
#   cannot be removed without editing start.sh, which is read-only here.
#   Stated for the operator; this file itself never calls pgrep/pkill.
#
# =====================================================================
# THE DEVIATIONS -- D1 TO D9, AND NOTHING ELSE ON THE ARGV
# =====================================================================
# D1  BIND: loopback only, 127.0.0.1:18300.  The brain's BRAIN_TIER_A_URL
#     is http://127.0.0.1:18300.  MiaAI writes --network host with
#     --host 0.0.0.0 --port $PORT (8899 from the .env; 8888 is MiaAI's
#     default).  UNDER --network host A `-p` PUBLISH IS DISCARDED BY
#     DOCKER, so `-p 127.0.0.1:18300:<port>` cannot express the bind here;
#     the bind is the engine's own `--host 127.0.0.1 --port 18300`, as on
#     gx10-2 (its B-launch-command.sh: --host 127.0.0.1).  Never 0.0.0.0:
#     the transform refuses any argv still containing 0.0.0.0.
#     THIS IS WEAKER THAN deploy/qwen38-exl3-recreate.sh's DEVIATION 1
#     (bridge + -p, where DOCKER enforces the bind), and it is said so:
#     here a flag inside the container decides what the box exposes.
#     Moving MiaAI's runtime off --network host is a change gx10-2 never
#     served (its PLE offload worker, mp executor and shm handshake have
#     only ever run under host networking), so it is NOT taken; instead
#     the watch READS the result: `ss -Hltn sport = :18300` must show
#     127.0.0.1 only, and every listener the boot added must be loopback
#     (D8's check; it exits 15 otherwise).
# D2  --served-model-name qwen3.8-flash-next.  start.sh ALREADY emits it
#     (SERVED_MODEL_NAME in the .env, start.sh:655), so D2 is a CHECK on
#     the written command, not a change: the transform refuses any other
#     value.  The brain asks for this name; anything else 404s.
# D3  --name qwen38-flash (the .env says vllm-t58-smoke).  The brain's and
#     our scripts' name for Tier A; the way back (arm C) is recreated by
#     deploy/qwen38-exl3-recreate.sh under the same name, and its first
#     act is `docker rm -f qwen38-flash`.  The name no longer says which
#     engine runs; read .Config.Image and .Args.
# D4  --enable-log-requests (ADDED) and --enable-prompt-tokens-details
#     (start.sh ALREADY emits it, start.sh:654 -- checked, not added).
#     CAN MiaAI's argv path take extra vLLM args?  YES: start.sh reads
#     EXTRA_VLLM_ARGS (start.sh:116, :218) and appends it at start.sh:726,
#     after --compilation-config and before --host.  Unquoted in the
#     heredoc, it word-splits into separate args.  We do NOT use it (it
#     would need the .env changed or an env override through `env -i`);
#     the transform inserts the flags at THE SAME POSITION on the written
#     command, so the argv is the one EXTRA_VLLM_ARGS would have produced
#     and the .env stays byte-identical.  D4_LOG_REQUESTS=0 drops it,
#     loudly (the stated fallback if this build's parser refuses it).
# D5  --scheduling-policy priority.  Same mechanism and position as D4.
#     The old engine's live flag, arm C's live flag (docker inspect
#     qwen38-flash .Args, read 2026-09-21), and the brain sends priority
#     0 (voice) / 1 (ambient).  CLAUDE.md: a new engine's argv starts from
#     the previous engine's LIVE argv.  D5_PRIORITY=0 drops it, loudly.
#     NOT VERIFIED on this build with MTP 3 + mamba align; the boot's own
#     config line is the first read.
# D6  --restart no on the FIRST boot (the written command carries none),
#     a watch that only READS (twenty-minute ceiling, the log saved every
#     poll), and `unless-stopped` applied AND READ BACK by a detached
#     `systemd-run --user` TRANSIENT SERVICE with --expand-environment=no
#     that polls /v1/models -- deploy/qwen38-exl3-recreate.sh deviation
#     12's mechanism, copied (proven live 2026-09-21, arm C's 08:24:10Z
#     read-back).  Its ceiling (POLICY_CEILING_S, 2400 s) is longer than
#     the watch's so a slow boot the watch gives up on still gets its
#     policy.
# D7  MTP_TOKENS=0 -- BOOT 2, ONE VARIABLE: MTP off.  (Added 2026-09-21,
#     after boot 1 served.)  Unset (the default) = as the .env says, MTP 3,
#     and the DRY_RUN is byte-identical to the file before D7.
#     WHY: on the live engine (boot 1, MTP 3) every prefix-cache hit is
#     short by exactly ONE whole 1,664-token block.  Settled warm:
#         prompt 16,493   floor 14,976 (= 9 x 1664)   cached 13,312 (= 8 x 1664)
#     That is vLLM's eagle trim: `drop_eagle_block`
#     (single_type_kv_cache_manager.py:769-778), gated on use_eagle, which is
#     set whenever a speculative config is present.  Ryan's ruled second boot
#     is MTP 0, one variable.  MiaAI's own commit, e74e7af -- the commit this
#     file stages -- is "Credit MTP draft weights back at MTP 0": MTP 0 is a
#     path its start.sh supports and budgets.
#     HOW: NOT by editing the argv.  The stage's COPY of gx10-2's .env gets
#     ONE line changed, MTP_NUM_SPECULATIVE_TOKENS=3 -> 0 (the committed .env
#     is untouched and still sha256-checked as the base; the one changed line
#     is printed as a diff; anything but exactly that one line refuses), and
#     start.sh --no-launch then writes what IT writes at MTP 0 (start.sh runs
#     under env -i, so the copy is the only channel).  start.sh's MTP-0 path,
#     read at e74e7af, changes exactly these -- all start.sh's consequence of
#     MTP 0, not further variables of ours:
#       * --speculative-config is NOT WRITTEN (start.sh:678 `if MTP > 0`);
#       * --compilation-config capture sizes: CUDAGRAPH_CAPTURE_SIZES=auto
#         is (1+K)*S for S in 1..MAX_NUM_SEQS (:698-718), so [4,8,12,16] at
#         K=3 becomes [1,2,3,4] at K=0;
#       * the budget: MTP_GIB 1.49 -> 0, and MTP_OFF_CREDIT = MTP_WEIGHTS_GIB,
#         which the .env leaves unset (0), so no credit (:439-444).  The
#         wish (~97.4 GiB) still exceeds the HOST_RESERVE_GIB 30 cap (91.63),
#         so the cap binds and GMU 0.753 / --memory 96g DO NOT CHANGE; only
#         start.sh's printed KV expectation rises by 1.49 GiB.  The
#         invariants still require 0.753 / 96g and refuse anything else.
#       * UNCHANGED, and said: the draft-vocab mount and
#         -e VLLM_MTP_DRAFT_VOCAB=/root/draft_vocab.txt STAY (:761-762 gate
#         on MTP_DRAFT_VOCAB, not on MTP; inert with no drafter), and
#         mtp_patched.py is still generated and mounted (:607, unconditional).
#         No patch generator reads MTP: the nine modules are byte-identical.
#     WHERE: a SEPARATE stage dir, ${STAGE_DIR_MTP3}-mtp0.  Boot 1's stage
#     is the LIVE container's bind-mount source, and start.sh rewrites
#     files/*_patched.py IN PLACE (open(OUT,"w"): truncate then write, same
#     inode) and overwrites .env and .last_launch.sh -- so D7 refuses to
#     stage into boot 1's dir, and refuses any stage dir $NAME mounts.  Both
#     dirs stay: DO NOT DELETE EITHER while a container mounts it.  (The
#     way back to MTP 3 is this file with MTP_TOKENS unset, which restages
#     boot 1's dir -- with nothing mounting it by then.)
#     The invariants: --speculative-config ABSENT (and no speculative token
#     anywhere), the MTP-0 capture list, the draft-vocab env present; any
#     other MTP refuses.  MTP_TOKENS accepts unset or 0, nothing else.
#     EXPECTATION: cached_tokens AT the block floor (no withheld block).
#     THE BLOCK MAY MOVE with MTP off -- on the recipe build auto+MTP 2
#     printed 1600 and MTP 0 printed 800 -- so the brain's
#     BRAIN_PREFIX_BLOCK follows OUR printed "Setting attention block size"
#     line from boot 2, not boot 1's 1664.
#     BOOT 2, EXACTLY (repo root):
#       STAGE_ONLY=1 MTP_TOKENS=0 IMAGE_ID_EXPECTED=sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a deploy/qwen38-mia-recreate.sh
#         (engine may be up: separate stage; READ the diff)
#       systemctl --user stop hexapod-memwatch-qwen38-flash
#       docker stop -t 30 qwen38-flash
#       MTP_TOKENS=0 IMAGE_ID_EXPECTED=sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a deploy/qwen38-mia-recreate.sh
#       then the brain's BRAIN_PREFIX_BLOCK from the printed block (step 12).
# D8  D8_LOOPBACK_INTERNAL=1 (THE DEFAULT) -- TWO env entries on the docker
#     argv, inserted just before the image, in this order:
#         -e VLLM_HOST_IP=127.0.0.1   -e GLOO_SOCKET_IFNAME=lo
#     nothing else changes.  (Added 2026-09-21, SECURITY; the Gloo companion
#     added the same evening on planning's order, for the same sockets.)
#     D8_LOOPBACK_INTERNAL=0 is the escape hatch: it drops BOTH, LOUDLY, and
#     reproduces the exposure below.
#     THE EVIDENCE: the engine runs under --network host, so every socket
#     vLLM opens is a socket on the box.  D1 puts the API on 127.0.0.1:18300,
#     but each boot also ADDED 22 TCP listeners on high ports on the box's
#     GLOBAL IPv6 address, 2001:569:be2a:2700:9cd8:c054:b761:3c06 (re-read
#     2026-09-21 with boot 2 serving: `ss -Hltn | awk '{print $4}' | grep -c
#     2001:569` = 22, ports 34449..46741), and the host firewall (ufw) is
#     disabled (as reported; `ufw status` needs root and was not re-read
#     here -- the ufw.service unit reads "active", which is not the rules).
#     vLLM's and torch's internal sockets carry pickled messages (e.g. the PLE offload worker's pickle.loads on its
#     ZMQ PULL, orig/worker.py:482 -- that one is ipc://, not TCP); reachable
#     from outside, an internal TCP listener is an RCE-class exposure.
#     WHY ARM C DID NOT HAVE IT: deploy/qwen38-exl3-recreate.sh runs BRIDGE
#     networking with `-p 127.0.0.1:...`; its internal sockets live in the
#     container's own network namespace and only the published port reaches
#     the host.  MiaAI's start.sh writes --network host (start.sh:753), so
#     that isolation is gone here (D1 explains why we keep host networking).
#     OWNERSHIP IS INFERENCE: `ss -p` cannot name another user's (the
#     container's root) processes without privilege, so "these 22 are the
#     engine's" rests on their appearing with the boot, not on a PID.  The
#     post-boot read (THE READS, below) CONFIRMS OR REFUTES it: every TCP
#     listener the boot added must be loopback, or this file exits 15 and
#     says "D8 did not take".
#     WHAT THE KNOB IS, AND IS NOT, VERIFIED TO DO: this image's own vLLM
#     (0.1.dev20073+g8e685d198) was NOT read -- that needs a docker cp, not
#     taken.  Upstream (vllm 0.28.0 on this box, ~/venvs/vllm, read
#     2026-09-21): envs.py:703-707 "used in distributed environment to
#     determine the ip address of the current node"; utils/network_utils.py
#     get_ip() returns VLLM_HOST_IP when set, else the source address of a
#     UDP connect to 8.8.8.8 (IPv4 first), then to 2001:4860:4860::8888.
#     Its single-node callers: uniproc_executor.py:81 (tcp init method, only
#     when aiter_requires_tcp_store()), shm_broadcast.py:524 (XPUB only for
#     REMOTE readers), arg_utils.py:2208 (ray DP only); the mp executor's
#     init is a file store or get_loopback_ip() (multiproc_executor.py:135-
#     140; VLLM_LOOPBACK_IP is ITS knob, default already loopback).
#     *** THE READ PREDICTS VLLM_HOST_IP ALONE WILL NOT CLOSE THE 22. ***
#     On this box get_ip() would return 192.168.200.1 (`ip route get
#     8.8.8.8`: via 192.168.200.2 dev enp1s0f0np0), and NONE of the 22 is on
#     it.  Their address is instead exactly what the HOSTNAME resolves to:
#     `getent ahosts gx10-1` lists 2001:569:...:3c06 first (systemd-resolved
#     at 127.0.0.53 synthesises it; /etc/hosts has no gx10-1 line, and a
#     --network host container shares the stub).  That is torch Gloo's
#     default device: ProcessGroupGloo binds each group's listener to the
#     address the hostname resolves to, unless GLOO_SOCKET_IFNAME names an
#     interface (torch 2.13 libtorch_cpu.so strings, this box: "Manually set
#     the network interface to bind to with GLOO_SOCKET_IFNAME").  vLLM
#     opens gloo CPU groups in the engine, and the PLE offload process opens
#     its own gloo world (worker.py:129-134, backend="gloo") -- two
#     processes, several groups each, is the shape of 22.  Hence D8's
#     SECOND entry, GLOO_SOCKET_IFNAME=lo (a torch knob, not a vLLM one; the
#     image's torch was not read either -- its effect is the post-boot
#     read's to prove).  VLLM_HOST_IP stays: it is the knob for whatever in
#     this build does call get_ip(), which would otherwise land on
#     192.168.200.1, the link to gx10-2.  VLLM_LOOPBACK_IP is a third name,
#     already loopback by default, NOT added.
#     TP_SOCKET_IFNAME (torch RPC's TensorPipe) is NOT added: nothing on
#     this path uses torch.distributed.rpc -- grep for
#     'torch.distributed.rpc|tensorpipe|init_rpc|TP_SOCKET_IFNAME' over
#     vllm 0.28.0, the nine staged modules + ple_offload/ (mtp0 stage), and
#     MiaAI's tree at e74e7af returns nothing (2026-09-21).  The image's
#     own vLLM was not read; if the post-boot read flags a listener anyway,
#     that is where to look next.
# D9  --mm-processor-cache-gb 0 (ADDED).  Same mechanism and position as D4
#     and D5: start.sh:726's EXTRA_VLLM_ARGS slot on the written command,
#     after --compilation-config and before --host.  ON by default;
#     D9_MM_CACHE=0 drops it, loudly, and the 4 GiB default is back.
#     NUMBERING, SO THE TWO SCHEMES ARE NOT CONFUSED LATER: planning called
#     this one "D11", which is deploy/qwen38-exl3-recreate.sh's sequence (it
#     runs to 16).  THIS file's deviations are D1..D8, so here it is D9.
#     One flag, two numbers.
#     WHAT IT IS: vLLM's multimodal PROCESSOR cache defaults to 4 GiB
#     (vllm/config/multimodal.py:152, `mm_processor_cache_gb: float =
#     Field(default=4, ge=0)`), registered as a CLI flag at
#     vllm/engine/arg_utils.py:1312 and inherited by AsyncEngineArgs, so it
#     is available on `vllm serve` and not only on the offline LLM class.
#     0 IS LEGAL AND DISABLES IT: vllm/multimodal/registry.py:285-286
#     returns None when mm_processor_cache_gb <= 0, so NEITHER cache is
#     constructed; upstream's own docstring says "Set to `0` to disable this
#     cache completely" (vllm/config/multimodal.py:160).  EngineCore holds
#     it (vllm/v1/engine/core.py:179-181) and inserts every image request
#     into it at core.py:977-979.  It is keyed by a CONTENT HASH of the
#     image, so a camera frame -- which never repeats -- can never hit it.
#     MEASURED ON THIS CONTAINER, not reasoned from the design:
#       * `MM cache hit rate: 0.0%` in 4,085 of 4,085 log samples -- the
#         cache has never produced a single hit in this engine's lifetime,
#         while retaining up to 4 GiB of EngineCore HOST memory;
#       * EngineCore's RssAnon grows 24,484 kB per describe and never
#         returns it, while the API server allocates the same per request
#         and frees back to the exact kilobyte.
#     So the flag costs nothing measurable here and removes the retention.
#     WHY THE ARGV: there is NO environment variable for this in this build
#     -- the only VLLM_MM_* in vllm/envs.py is VLLM_MM_HASHER_ALGORITHM --
#     so the knob has to go on the argv or not at all.
#     NOT VERIFIED: that this image's own vLLM (0.1.dev20073+g8e685d198)
#     accepts the flag; the line numbers above are the vllm 0.28.0 tree on
#     this box, the image's own was not read (that needs a docker cp, not
#     taken).  The boot's argparse is the first read, and D9_MM_CACHE=0 is
#     the stated fallback, as D4_LOG_REQUESTS=0 and D5_PRIORITY=0 are.
#
# EVERYTHING ELSE IS AS gx10-2 SERVED IT, and the transform ASSERTS it on
# the written command (refusing in a real run): image
# vllm/vllm-openai:qwen38-flash-next; model id local-inference-lab/
# Qwen3.8-Flash-Next-NVFP4 under HF_HUB_OFFLINE=1 and HF_HOME=/root/.cache/
# huggingface with -v /home/ryan/.cache/huggingface:/root/.cache/huggingface;
# VLLM_PLE_PACKED_TABLE_DIR=/root/.cache/vllm/ple_cache/local-inference-lab--
# Qwen3.8-Flash-Next-NVFP4 with -v /home/ryan/.cache/vllm:/root/.cache/vllm;
# --max-model-len 262144 (the .env's MAX_MODEL_LEN, YARN=0); --kv-cache-dtype
# fp8; --mamba-ssm-cache-dtype bfloat16; MTP 3 as shipped with the draft
# vocab; --max-num-seqs 4 (the .env; discussion #4 said 8, the shipped
# profile says 4, gx10-2 served 4); --max-num-batched-tokens 2048;
# VLLM_USE_V2_MODEL_RUNNER=1; --gpus all, --ipc host, --network host.
#
# --gpu-memory-utilization AND --memory ARE DERIVED BY start.sh FROM THIS
# BOX'S MemTotal (HOST_RESERVE_GIB 30 binds: GMU = floor((MemTotal-30)/
# MemTotal, 3 d.p.)).  gx10-2's attempt 3 SERVED at GMU 0.753 (its own
# gpu_worker.py:919 line, C-engine-lines-attempt3.txt) -> budget 91.59 GiB
# -> --memory 96g.  gx10-1's MemTotal (127,535,208 kB = 121.63 GiB) is
# gx10-2's (121.63), so start.sh will write 0.753 / 96g here too; the
# transform REFUSES anything else rather than serve a different budget.
# *** DATED 2026-10-03: THAT REFUSAL IS NOW LOAD-BEARING, AND IT WILL FIRE.
# The LIVE engine has been at --gpu-memory-utilization 0.700 since the
# 2026-10-02 cutover (docs/results/130-phase-a-arming.md s5.1/s5.3/s5.4), and
# GMU_SERVED now carries 0.700 to match it.  start.sh still derives 0.753 from
# MemTotal, so a real run REFUSES at :913-914 instead of recreating the engine
# at 0.753 and undoing the reviewed change.  That is deliberate and
# fail-closed, NOT a breakage -- the derivation-side change is deferred.
# --memory 96g is unaffected: it is the host-RAM cgroup cap, independent of
# vLLM's device share.  Read the dated block above GMU_SERVED first. ***
# *** bench/58/gx10-2/B-launch-command.sh SAYS 0.786 / 100g. *** It was
# committed at b08531bf "before the boot proves anything", at
# HOST_RESERVE_GIB=26 -- attempts 1 and 2 -- and was never refreshed when
# the .env was (2fafeb06).  It is the served argv in everything EXCEPT
# those two values.  The dry run's diff against it shows them; they are
# not deviations of ours.
#
# NOT A DEVIATION, A CONSEQUENCE OF "MTP 3 AS SHIPPED": with a speculative
# config the engine withholds one whole block from every prefix-cache hit
# (deploy/qwen38-exl3-recreate.sh deviation 13).  gx10-2 printed a block of
# 1664 tokens; the warm's cached_tokens is the eagle-trim read.  Boot 1 on
# gx10-1 confirmed it (16,493 / floor 14,976 / cached 13,312); D7 is the
# boot that removes it.
#
# MiaAI's WATCHDOG (files/memwatch.sh) RUNS, AS ON gx10-2, and it is an
# ACTOR, not our boot watch: it `docker stop`s the container when host
# MemAvailable < 6 GiB, or MemFree < 2 GiB while MemAvailable < 10 GiB,
# for 5 consecutive 1 s samples (start.sh defaults; the .env sets none of
# them -- counted).  It is the host's second line of defence on unified
# memory and it is what stopped gx10-2's attempt 2.  It kills by container
# NAME via `docker stop -t 30` (no pattern); start.sh/stop.sh stop IT with
# `pkill -f "memwatch.sh <name>"` (start.sh:812, stop.sh:28) -- NOT used.
# Here it runs UNCHANGED from STAGE_DIR as a systemd --user transient
# service `hexapod-memwatch-qwen38-flash`, and is stopped by its unit:
#     systemctl --user stop hexapod-memwatch-qwen38-flash
# ALWAYS stop it BEFORE a graceful `docker stop`, or it can race the stop
# (stop.sh:25-27's own reason).  It exits by itself when the container is
# gone from `docker ps`, and it does NOT come back after a host reboot
# (the container does, under unless-stopped) -- relaunch it by hand then.
#
# THE MEMORY GATE start.sh SKIPS UNDER --no-launch, BY HAND (start.sh:530,
# :549-557): MemAvailable must be >= the written --memory + 4 GiB, with
# /proc/pressure/memory printed in the same read.  The GPU-idle half is a
# REPORT, not a refusal, and that is a named departure: on gx10-1 the GPU
# ALWAYS has co-tenants (read 2026-09-21: gnome-remote-desktop-daemon
# 449 MiB and a uv-built python 754 MiB, besides arm C's VLLM::Worker), so
# start.sh's "any compute app -> refuse" would refuse for ever.  This file
# refuses only on a VLLM:: process (an engine still up).
#
# =====================================================================
# THE WINDOW SEQUENCE, IN ORDER, AS THE OPERATOR RUNS IT
# (written down here, not run by this file; bench/58/gx10-1/B-launch-plan.md
#  carries the same list with the exact lines)
# =====================================================================
#  0. Before the window, engine up: DRY_RUN=1 of this file and of the
#     receiver (arm 3); read both.  Pull the repo so bench/58/gx10-2/
#     carries gx10-2's corrected PLE manifest (3a8ff99f: sidecar 682f7178...).
#  1. ANNOUNCE the outage (step line, this box's `date -u`).
#  2. STOP ARM C: capture its identity first (docker inspect qwen38-flash
#     > bench/58/gx10-1/B-armC-identity-<ts>.json), then
#     `docker stop -t 30 qwen38-flash`.  Not rm: this file removes the
#     STOPPED container by name after re-capturing its identity.
#  3. IMAGE: docker pull vllm/vllm-openai@sha256:fc120ece0a388cc0aa1caad4a9f1cd92113484ab7ec2fd0efadd62585be05bf8
#     docker tag  vllm/vllm-openai@sha256:fc120ece...05bf8 vllm/vllm-openai:qwen38-flash-next
#     IMAGE_ID_EXPECTED="$(docker image inspect vllm/vllm-openai:qwen38-flash-next --format '{{.Id}}')"
#     fingerprint (A.6's construction: sha256 over the RootFS layer
#     digests, newline-joined, no trailing newline) must read
#     08e7f1c140f22bc80c1ff66e31edbcc4e9542830fe0558ff8c6d61ee8539a3c1 over
#     32 layers -- this file's preflight recomputes it (the construction
#     was checked on this box against the EXL3 image's first 32 layers:
#     08e7f1c1... ; over all 57: ef2522d9..., i.e. seen to fail).
#  4. mkdir -p the HF target:
#     /home/ryan/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/$MODEL_REV (the NVFP4 revision, MODEL_REV below)
#  5. RECEIVE the checkpoint (deploy/qwen38-exl3-receive.sh ARM 3), DRY_RUN=1 first:
#     MODEL_REPO_DIR=models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4 \
#     MODEL_REV=7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd RECEIVE_IMAGE=0 \
#     IMAGE_TAG_EXPECTED=vllm/vllm-openai:qwen38-flash-next IMAGE_ID_EXPECTED=<step 3> \
#     HF_CACHE=/home/ryan/.cache/huggingface deploy/qwen38-exl3-receive.sh checkpoint
#     (50 of 50 by size and sha256 against T58-checkpoint-MANIFEST.sha256.)
#  6. THE PACKED PLE TABLE: REBUILD it here from the verified checkpoint
#     (gx10-2's recommendation: 44 s, ~6 GiB RAM, no GPU), NOT received.
#     The builder is MiaAI's files/build_ple_packed_table.py (numpy only).
#     It runs ON THE HOST, no container: the system python has no numpy,
#     the brain's uv venv does (numpy 2.5.2, Python 3.12.14, read-only
#     use), so /home/ryan/Repos/Hexapod/.venv/bin/python -B -u.  Detached as
#     a transient --user service with its own log; read the log on a timer.
#     THE OUT DIR MUST NOT EXIST (or be EMPTY): the builder REFUSES an
#     existing right-sized .packed_u8 whose sidecar differs
#     (build_ple_packed_table.py:88-91, "rebuild explicitly").  Pass the
#     snapshot path .../snapshots/<rev>, so the sidecar's "snapshot" field
#     (os.path.basename(os.path.normpath(snap)), :87) records the REVISION
#     (gx10-2's first build passed /m, a mount point, hence "m").
#     VERIFY against gx10-2's COMMITTED manifest at 3a8ff99f -- BOTH LINES
#     MUST MATCH:
#       ...packed_u8       27fa5c08b71cff6741cc1027bf7fec9ece801a64427ca86f88b0593d55e563aa
#       ...packed_u8.json  682f71786ba992f7031048004cc9186ecf1f56c34575d5f0023b1b9ab44d9d77 (214 B)
#     A binary mismatch is THE GENUINE FINDING (the table is not what
#     served, or the build is not deterministic) -- stop there.  A
#     sidecar-only mismatch means our path argument differed.  A match
#     proves determinism AND binds the table to OUR verified checkpoint,
#     which nothing inside the table itself records.  (The 682f7178...
#     value was also derived independently on this box, by re-serialising
#     the builder's own json.dump with snapshot=<rev> -- the same
#     derivation with "m" reproduces gx10-2's first sidecar f6666b15...
#     to the byte.)  An alternative builder host is the image, as start.sh
#     does it (`docker run --rm --entrypoint python3 ...`): a CONTAINER
#     START, the operator's decision, not this plan's default.
#  7. refs/main:  printf %s 7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd > .../refs/main
#     then READ BACK: [ "$(wc -c < .../refs/main)" = 40 ].  gx10-2's
#     attempt 1 died in 16 s on an `echo`'s trailing newline: start.sh's
#     resolver strips, huggingface_hub does not.
#  8. PROVE the offline lookup.  Without a container: the brain venv's
#     huggingface_hub 1.30.0 on the host, HF_HUB_OFFLINE=1 HF_HOME=/home/ryan/
#     .cache/huggingface, snapshot_download('local-inference-lab/Qwen3.8-
#     Flash-Next-NVFP4') must print the snapshot path.  Inside the image it
#     is a `docker run --rm` ONE-SHOT -- A CONTAINER START; the operator
#     decides; not run by this plan.  (The 40-byte check in this file's
#     preflight covers the newline fault directly either way.)
#  9. STAGE_ONLY=1 IMAGE_ID_EXPECTED=<id> deploy/qwen38-mia-recreate.sh
#     -- runs start.sh --no-launch in STAGE_DIR, prints the written command,
#     the transformed argv and the diff.  READ THE DIFF: D1-D6 only.
# 10. THE LAUNCH:  IMAGE_ID_EXPECTED=<id> deploy/qwen38-mia-recreate.sh
#     (MemAvailable and pressure are printed at the start line.)
# 11. Read the block and KV lines it prints (interface.py:915/939,
#     gpu_worker.py:693/919, kv_cache_utils, worker.py:561 PLE mmap).
# 12. THE BRAIN: BRAIN_PREFIX_BLOCK FOLLOWS THE PRINTED BLOCK -- OURS, not
#     gx10-2's 1664 -- and BRAIN_HISTORY_MAX_BLOCKS is rescaled to the
#     same token span; the brain is restarted at the three-clause quiet
#     gate with `git status` clean in the same call.
# 13. THE POLICY PROVED: the policy unit's log ends "DONE ... exit 0" and
#     `docker inspect qwen38-flash --format '{{.HostConfig.RestartPolicy.Name}}'`
#     reads unless-stopped.  The memwatch unit is active.
# THE WAY BACK (arm C, the engine as it stood):
#     systemctl --user stop hexapod-memwatch-qwen38-flash
#     docker stop -t 30 qwen38-flash        # graceful: --ipc host shm (README)
#     MTP_TOKENS=0 KV_CACHE_DTYPE=auto IMAGE=spark-exl3-qwen3.8-flash-next:local \
#     IMAGE_ID_EXPECTED=sha256:22579bd7fb0f3b2bbb578e2d961f5441d0471968e5f25670399fbbcf2fa3add3 \
#     MAX_MODEL_LEN=131072 MAX_BATCHED_TOKENS=8192 GPU_MEMORY_UTILIZATION=0.75 \
#     ENABLE_LOG_REQUESTS=1 SCHEDULING_POLICY=priority \
#       deploy/qwen38-exl3-recreate.sh --enable-prompt-tokens-details
#     (Dry-run it and diff against the identity captured at step 2 --
#      that invocation is read from results 56 "arm C" and the exl3
#      header, and its argv from `docker inspect` 2026-09-21.)
#
# gx10-2's WARNINGS, CARRIED:
#   * Hardlinks FAIL unprivileged against root-owned files
#     (fs.protected_hardlinks) and ACROSS docker mounts (EXDEV).  With
#     HF_CACHE pointed at the runtime's cache (step 5) the receiver lands
#     the files in place and NO linking is needed; do not link.
#   * A `for f in dir/*` glob SKIPS DOTFILES (.gitattributes): gx10-2
#     counted 49 of 50.  Count with find, and DIFF THE NAMES AGAINST THE
#     MANIFEST -- this file's preflight does both, all 50 names and sizes.
#
# =====================================================================
# WHAT IS NOT VERIFIED
# =====================================================================
#   * STAGE_ONLY=1 and the real run have NEVER RUN.  The transform was
#     exercised in DRY_RUN against gx10-2's B-launch-command.sh as a
#     STAND-IN for start.sh's written command; the real input differs in
#     its --host (0.0.0.0, not 127.0.0.1), --name, --port, paths, GMU and
#     --memory, all of which the transform handles by name.
#   * That this image's vLLM (0.1.dev20073+g8e685d198) accepts
#     --enable-log-requests and --scheduling-policy priority together
#     with MTP 3 and mamba align: the first boot's argparse and config
#     lines are the read (D4_LOG_REQUESTS=0 / D5_PRIORITY=0 are the
#     stated fallbacks, said as such).
#   * The image's entrypoint (["vllm","serve"] expected, because start.sh
#     puts the model id right after the image): checked by the preflight.
#   * Whether a user-service memwatch can read `journalctl -k` (ryan is in
#     `adm`, and a shell read works; the unit's read is not observed).
#   * The listeners vLLM opens besides 18300 under --network host: after
#     the boot every TCP listener the boot ADDED must be loopback (D8), or
#     the run exits 15, "D8 did not take".  The set is a before/after
#     difference, not a PID: a listener something else opened during the
#     boot is counted too, and the message says so.  The classifier is
#     driven against a must-fail set on every run (DRY_RUN included).
#   * D8 (VLLM_HOST_IP) on THIS image's vLLM: not read; see D8.
# =====================================================================
set -euo pipefail

# ---------------------------------------------------------------------
# FIXED BY DESIGN
# ---------------------------------------------------------------------
NAME=qwen38-flash                                         # D3
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BENCH_DIR="${BENCH_DIR:-$REPO_DIR/bench/58/gx10-1}"
GX2_DIR="$REPO_DIR/bench/58/gx10-2"
GX2_CMD="$GX2_DIR/B-launch-command.sh"
ENV_REL="bench/58/gx10-2/B-smoke-boot.env"
ENV_SRC="$REPO_DIR/$ENV_REL"

MIA_REPO="${MIA_REPO:-/home/ryan/Repos/Qwen3.8-Flash-Next-Single-DGX-Spark}"
MIA_COMMIT=e74e7af934c19799eca5a2c0dc9f97bc6decd784
STAGE_DIR_MTP3=/home/ryan/.cache/qwen38-mia-runtime/e74e7af934c1   # boot 1's stage: the LIVE container's mount source

# D7: MTP_TOKENS unset/empty = as the .env says (MTP 3), byte-identical to
# before D7.  MTP_TOKENS=0 = the .env COPY in the stage says 0, and the stage
# is a SEPARATE directory (never boot 1's, whose files the live engine mounts).
MTP_TOKENS="${MTP_TOKENS:-}"
case "$MTP_TOKENS" in
  '') STAGE_DIR="${STAGE_DIR:-$STAGE_DIR_MTP3}" ;;
  0)  STAGE_DIR="${STAGE_DIR:-${STAGE_DIR_MTP3}-mtp0}"
      [ "${STAGE_DIR%/}" != "$STAGE_DIR_MTP3" ] || { echo "!! D7: MTP_TOKENS=0 must not stage into $STAGE_DIR_MTP3 (boot 1's files, bind-mounted by the live engine)" >&2; exit 2; } ;;
  *)  echo "!! D7: MTP_TOKENS must be unset (as the .env says: 3) or 0 (got '$MTP_TOKENS')" >&2; exit 2 ;;
esac
D7_ENV_FROM='MTP_NUM_SPECULATIVE_TOKENS=3'   # the ONE line of the .env copy D7 changes
D7_ENV_TO='MTP_NUM_SPECULATIVE_TOKENS=0'
D7_CG_MTP0='{"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY","cudagraph_capture_sizes":[1,2,3,4]}'  # start.sh:698-718, CUDAGRAPH_CAPTURE_SIZES=auto at K=0, MAX_NUM_SEQS 4

IMAGE=vllm/vllm-openai:qwen38-flash-next
IMAGE_ID_EXPECTED="${IMAGE_ID_EXPECTED:-}"
IMAGE_FP_EXPECTED=08e7f1c140f22bc80c1ff66e31edbcc4e9542830fe0558ff8c6d61ee8539a3c1
IMAGE_LAYERS_EXPECTED=32
ENTRYPOINT_EXPECTED='["vllm","serve"]'

MODEL_ID=local-inference-lab/Qwen3.8-Flash-Next-NVFP4
MODEL_REV=7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd
HF_CACHE=/home/ryan/.cache/huggingface
MODEL_DIR="$HF_CACHE/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4"
SNAP="$MODEL_DIR/snapshots/$MODEL_REV"
CKPT_SIZES="$GX2_DIR/T58-checkpoint-SIZES.tsv"
CKPT_FILES=50

PLE_DIR=/home/ryan/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4
PLE_CTR=/root/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4
PLE_BIN=language_model.model.layers.1.ple.ple_embedding.ngram_embedding.packed_u8
PLE_SIZES="$GX2_DIR/T58-ple-table-SIZES.tsv"
PLE_MANIFEST="$GX2_DIR/T58-ple-table-MANIFEST.sha256"

BIND_ADDR=127.0.0.1                                       # D1
HOST_PORT=18300                                           # D1
SERVED=qwen3.8-flash-next                                 # D2
# ---------------------------------------------------------------------
# DATED 2026-10-03.  GMU_SERVED IS 0.700, THE LIVE ENGINE'S REVIEWED VALUE.
# Moved from 0.753 this date by ruling, so that this file cannot be the thing
# that undoes the reviewed change.  Cutover 2026-10-02 20:54:57Z -> 21:05:11Z;
# the single-flag delta is recorded in docs/results/130-phase-a-arming.md s5.1
# (:589-606) and was PROVED against the live container read-only, before any
# boot, in s5.3 (:736-775: "live argv tokens 41  plan Cmd tokens 41  TOKENS
# CHANGED: 1", "[7] '0.753' -> '0.700'").  Cause, per s5.1:589-591: replay
# subprocesses segfaulted acquiring a CUDA primary context while the kernel
# logged NVRM NV_ERR_NO_MEMORY from kgrctxAllocMainCtxBuffer -- "correlated 7
# events for 7" -- i.e. a second CUDA context on this box is refused beside an
# engine reserving 0.753, which the engine's own log shows holding ~16 GiB of
# device headroom it does not use.  The kernel counts are in s5.4 (:806-810),
# each with its journalctl query: 166 NVRM lines over 13 DISTINCT MINUTES in
# the 21 h before the cutover, 4 lines in 1 minute in the 3 h after, 0 since.
# (s5.4 records an arm-by-arm table and NO ratio, because no ratio re-derives
# -- it strikes "7 of 8 arms" at :816.  Do not quote a ratio.)
#
# MEM_SERVED STAYS 96g, DELIBERATELY, AND IS NOT DERIVED FROM GMU.
# --memory caps the CONTAINER'S HOST-RAM CGROUP; --gpu-memory-utilization is
# vLLM's share of the UNIFIED DEVICE POOL.  They are independent, so freeing
# device headroom does not tighten the cap (results 130 s5.1:600-602, s5.3
# :773-775, which also records live Memory = 103079215104 = 96 GiB exactly,
# asserted as a HostConfig invariant by live_plan.py:157).  The
# "int(0.753 x 121.63 + HOST_SLACK_GIB 5)" on MEM_SERVED below is kept ONLY as
# the PROVENANCE of where the number 96g came from.  IT IS NOT THE DERIVATION:
# 96g was computed from the OLD 0.753 and is kept unchanged; it is NOT
# recomputed from 0.700.  Do not recompute it from GMU_SERVED at all.
#
# THE PAIR IS ENFORCED, so the two cannot be changed independently: :912-914
# checks --gpu-memory-utilization against GMU_SERVED and :915-916 checks
# --memory against MEM_SERVED, both via `fail`, which in a real run (MODE
# real => PF_REPORT=0, :852-853) is `exit 3` at :855.
#
# READ THIS BEFORE YOU RUN THE SCRIPT AND FIND IT REFUSING:
# GMU_SERVED IS A GATE, NOT A SOURCE.  This script never writes
# --gpu-memory-utilization.  transform() has no case branch for it, so the
# value start.sh wrote is copied through verbatim at :757 (docker-side) and
# :777 (engine-side), and GMU_SERVED's ONLY use anywhere in this file is the
# comparison at :912-914.  start.sh derives the flag from this box's MemTotal
# and HOST_RESERVE_GIB (start.sh:458-487, described in the header at :343-364
# and predicted again at :1236), which on gx10-1 yields 0.753.  Therefore:
#   (a) SETTING THIS TO 0.700 DOES NOT MAKE THIS SCRIPT SERVE 0.700.  A real
#       run now REFUSES: :913-914 `fail`s on start.sh's derived 0.753 and
#       exits 3 before any container is created.
#   (b) THAT REFUSAL IS THE INTENT -- FAIL-CLOSED.  Left at 0.753, this file
#       would have silently recreated the engine at 0.753 on its next run and
#       undone the reviewed change, because the committed file is the one that
#       runs.  A loud refusal is strictly better than a silent regression.
#   (c) THE DERIVATION-SIDE CHANGE IS DEFERRED until the mia path is next
#       needed.  Serving 0.700 from here means changing HOST_RESERVE_GIB or
#       start.sh itself, and start.sh lives in the READ-ONLY clone
#       ~/Repos/qwen3.8-Flash-DGX.  That is an engine decision and is not
#       made in this file.
#
# AND THIS SCRIPT NO LONGER RECREATES THE LIVE ENGINE.
# deploy/model-performance-d9d10/live_plan.py is the REVIEWED path and where a
# delta goes; it is what performed the 0.700 cutover.  Its :89 `fixed` baseline
# carried the PRE-cutover 0.753, checked at :90-91 by
# need(args[flag(args, name)] == value, 'baseline drift at ' + name), so it
# refused to capture the live 0.700 engine -- "baseline drift at
# --gpu-memory-utilization".  The ruling of 2026-10-03 moves that baseline to
# 0.700 in turn, in its own commit with its own gates, immediately after this
# one.  Nothing here edits live_plan.py.
#   Recorded because it is the LESSON, not the bug: A TRIPWIRE HAS A
# DIRECTION.  :89 was a drift tripwire and never a parameter, and it correctly
# refused an engine that no longer matched the baseline it had been given.  The
# repair is to move the tooling's baseline in the SAME push as the argv -- the
# tooling half of the argv-sweep rule -- and never to silence the tripwire.
# ---------------------------------------------------------------------
GMU_SERVED=0.700          # the reviewed value, live since 2026-10-02.  This is the
                          # ENFORCED GATE, not the source of the argv -- see above.
                          # Provenance of the old 0.753: gx10-2 attempt 3,
                          # gpu_worker.py:919 (C-engine-lines-attempt3.txt).
MEM_SERVED=96g            # PROVENANCE ONLY, not a derivation (2026-10-03):
                          # int(0.753 x 121.63 + HOST_SLACK_GIB 5), from the OLD
                          # 0.753.  Kept unchanged, NOT recomputed from 0.700; 96g
                          # is the host-RAM cgroup cap, independent of GMU.

D4_LOG_REQUESTS="${D4_LOG_REQUESTS:-1}"
D5_PRIORITY="${D5_PRIORITY:-1}"
D8_LOOPBACK_INTERNAL="${D8_LOOPBACK_INTERNAL:-1}"         # D8: ON by default; 0 = the escape hatch
D9_MM_CACHE="${D9_MM_CACHE:-1}"                           # D9 (planning's "D11"): ON by default; 0 = the escape hatch
D8_ENVS=(VLLM_HOST_IP=127.0.0.1 GLOO_SOCKET_IFNAME=lo)   # D8: exactly these, in this order
D8_SHOW='-e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo'
D8_KNOBS_RE='^(VLLM_HOST_IP|GLOO_SOCKET_IFNAME|VLLM_LOOPBACK_IP|TP_SOCKET_IFNAME)='
for v in D4_LOG_REQUESTS D5_PRIORITY D8_LOOPBACK_INTERNAL D9_MM_CACHE; do
  case "${!v}" in 0|1) ;; *) echo "!! $v must be 0 or 1 (got '${!v}')" >&2; exit 2 ;; esac
done

BOOT_CEILING_S="${BOOT_CEILING_S:-1200}"     # the watch: twenty minutes, then REPORT
POLICY_CEILING_S="${POLICY_CEILING_S:-2400}" # the policy job: longer, so a slow boot still gets it
POLL_S="${POLL_S:-15}"
START_LINE='Application startup complete'

# memwatch.sh's floors: start.sh's defaults (start.sh:197-206); the .env sets none.
MW_MIN_GIB=6; MW_MIN_FREE_GIB=2; MW_FREE_GATE_GIB=10; MW_GRACE=30
MEMWATCH_UNIT="hexapod-memwatch-${NAME}"
POLICY_UNIT="hexapod-restart-policy-${NAME}"
SYS_PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

TS="$(date -u +%Y%m%dT%H%M%SZ)"
MODE=real
[ "${DRY_RUN:-0}" = 1 ] && MODE=dry
[ "${STAGE_ONLY:-0}" = 1 ] && { [ "$MODE" = dry ] && { echo "!! DRY_RUN and STAGE_ONLY are exclusive" >&2; exit 2; }; MODE=stage; }

die() { echo "!! $*" >&2; exit "${DIE_RC:-3}"; }
gib() { awk -v k="$1" 'BEGIN{printf "%.2f", k/1048576}'; }

# NOTE ON PIPELINES: `set -o pipefail` is on, and `cmd | grep -q` returns
# 141 on a SUCCESSFUL match (grep exits first, the writer takes SIGPIPE).
# There is no `| grep -q` in this file: matches are made on files, or on a
# command substitution whose grep reads to the end.

# =====================================================================
# THE WRITTEN COMMAND -> an argv, parsed BY BASH, executing nothing
# =====================================================================
# start.sh writes a one-command bash script (start.sh:749-782) whose JSON
# args sit in single quotes and whose empty expansions leave bare `\`
# lines.  It is parsed by sourcing it in `env -i PATH=/nonexistent` with
# `docker` defined as a FUNCTION that prints its args NUL-separated: bash
# does the word-splitting and quote removal exactly as a run would, no
# docker binary is reachable, and a stray $(...) would fail for want of
# a PATH.  Exactly one `docker` call is required.
WRITTEN=()
parse_written() {  # <file>
  local f="$1" end=__T58_END_OF_CALL__ ends=0 x
  [ -f "$f" ] || die "written command not found: $f"
  local raw=()
  mapfile -d '' -t raw < <(env -i PATH=/nonexistent /bin/bash --noprofile --norc -c \
      'docker() { printf "%s\0" "$@"; printf "%s\0" __T58_END_OF_CALL__; }; . "$1"' _ "$f")
  WRITTEN=()
  for x in "${raw[@]}"; do
    if [ "$x" = "$end" ]; then ends=$((ends+1)); else WRITTEN+=("$x"); fi
  done
  [ "$ends" = 1 ] || die "$f makes $ends docker calls; exactly 1 expected"
  [ "${raw[${#raw[@]}-1]}" = "$end" ] || die "$f: trailing words after the docker call"
  # A TOKEN NEVER REACHES THE SCREEN: checked before anything is printed.
  for x in "${WRITTEN[@]}"; do
    case "$x" in *HF_TOKEN*|*hf_[A-Za-z0-9]*)
      DIE_RC=4 die "the written command carries an HF_TOKEN / hf_ token.  NOT printed.
   start.sh:764 copies HF_TOKEN from its environment or .env; this file runs it
   under env -i and gx10-2's .env has none -- find out where it came from." ;;
    esac
  done
}

# =====================================================================
# THE TRANSFORM -- D1, D3, D4, D5, D6, D8, D9 applied; D2 and D4's half checked
# =====================================================================
RUN=(); OLD_NAME=""; OLD_HOST=""; OLD_PORT=""; NET=""
transform() {
  local n=${#WRITTEN[@]} i=1 a x seen_img=0
  [ "${WRITTEN[0]:-}" = run ] || die "written command is not a 'docker run' (first word '${WRITTEN[0]:-}')"
  RUN=(docker run)
  while [ "$i" -lt "$n" ]; do
    a="${WRITTEN[$i]}"
    if [ "$seen_img" = 0 ]; then
      case "$a" in
        --name)
          OLD_NAME="${WRITTEN[$((i+1))]}"
          RUN+=(--name "$NAME")                 # D3
          RUN+=(--restart no)                   # D6: first boot cannot loop
          i=$((i+2)); continue ;;
        --restart|--restart=*) die "the written command already carries $a; D6 expects none" ;;
        -p|-p*|--publish|--publish=*|-P|--publish-all)
          die "the written command publishes a port ($a); start.sh never does -- stop and read it" ;;
        --network) NET="${WRITTEN[$((i+1))]}" ;;
        VLLM_HOST_IP=*|GLOO_SOCKET_IFNAME=*|VLLM_LOOPBACK_IP=*|TP_SOCKET_IFNAME=*|--env=*_IP=*|--env=*_IFNAME=*|-e*_IP=*|-e*_IFNAME=*)
          die "the written command already carries $a; start.sh never writes it -- stop and read it (D8)" ;;
        "$IMAGE")
          seen_img=1
          if [ "$D8_LOOPBACK_INTERNAL" = 1 ]; then for x in "${D8_ENVS[@]}"; do RUN+=(-e "$x"); done; fi   # D8, just before the image
          RUN+=("$a" "${WRITTEN[$((i+1))]}")    # image, then the model id
          i=$((i+2)); continue ;;
      esac
      RUN+=("$a")
    else
      case "$a" in
        --host)
          OLD_HOST="${WRITTEN[$((i+1))]}"
          case "$OLD_HOST" in 0.0.0.0|127.0.0.1) ;; *) die "unexpected --host '$OLD_HOST' in the written command" ;; esac
          # D5 then D4 then D9, at start.sh:726's EXTRA_VLLM_ARGS position:
          # after --compilation-config, before --host.
          if [ "$D5_PRIORITY" = 1 ]; then RUN+=(--scheduling-policy priority); fi
          if [ "$D4_LOG_REQUESTS" = 1 ]; then RUN+=(--enable-log-requests); fi
          if [ "$D9_MM_CACHE" = 1 ]; then RUN+=(--mm-processor-cache-gb 0); fi
          RUN+=(--host "$BIND_ADDR")            # D1
          i=$((i+2)); continue ;;
        --port)
          OLD_PORT="${WRITTEN[$((i+1))]}"
          RUN+=(--port "$HOST_PORT")            # D1
          i=$((i+2)); continue ;;
        --scheduling-policy|--scheduling-policy=*|--enable-log-requests|--mm-processor-cache-gb|--mm-processor-cache-gb=*)
          die "the written command already carries $a (EXTRA_VLLM_ARGS set?); D4/D5/D9 would double it" ;;
      esac
      RUN+=("$a")
    fi
    i=$((i+1))
  done
  [ "$seen_img" = 1 ] || die "image $IMAGE not found in the written command"
  [ -n "$OLD_HOST" ] || die "no --host in the written command; start.sh:780 always writes one"
  [ -n "$OLD_PORT" ] || die "no --port in the written command; start.sh:781 always writes one"
}

# value of an ENGINE flag (after the image) or a docker flag (before it)
flag_val() {  # <flag> <engine|docker>
  local want="$1" side="$2" i=0 n=${#RUN[@]} img=0
  while [ "$i" -lt "$n" ]; do
    if [ "${RUN[$i]}" = "$want" ]; then
      if { [ "$side" = engine ] && [ "$img" = 1 ]; } || { [ "$side" = docker ] && [ "$img" = 0 ]; }; then
        printf '%s' "${RUN[$((i+1))]:-}"; return 0
      fi
    fi
    if [ "${RUN[$i]}" = "$IMAGE" ]; then img=1; fi   # after the match: the image itself is docker-side
    i=$((i+1))
  done
  return 1
}
has_pair() {  # <a> <b>  -- consecutive argv elements
  local i=0 n=${#RUN[@]}
  while [ "$i" -lt "$((n-1))" ]; do
    [ "${RUN[$i]}" = "$1" ] && [ "${RUN[$((i+1))]}" = "$2" ] && return 0
    i=$((i+1))
  done
  return 1
}
has_arg() { local x; for x in "${RUN[@]}"; do [ "$x" = "$1" ] && return 0; done; return 1; }

# D8: reads `ss` Local Address:Port lines on stdin, prints every one NOT on a
# loopback address.  Loopback = 127.0.0.0/8 (with or without a %lo scope),
# [::1], [::ffff:127.x.x.x].  Everything else -- 0.0.0.0, [::], *, a global
# or link-local address, a LAN address -- is printed.
d8_nonloopback() {
  awk 'NF {
    a = $1
    if (a ~ /^127\.[0-9]+\.[0-9]+\.[0-9]+(%[^:]*)?:[0-9]+$/) next
    if (a ~ /^\[::1\](%[^:]*)?:[0-9]+$/) next
    if (a ~ /^\[::ffff:127\.[0-9]+\.[0-9]+\.[0-9]+\]:[0-9]+$/) next
    print a
  }'
}
# ...and it is seen to fail before it is trusted: a fixed must-fail set (the
# 2026-09-21 exposure's own address first) and a must-pass set, every run.
d8_selftest() {
  local must_fail must_pass got
  must_fail='[2001:569:be2a:2700:9cd8:c054:b761:3c06]:34449
0.0.0.0:41000
[::]:41001
*:41002
192.168.200.1:41003
10.0.0.44:41004
[fe80::32c5:99ff:fe3f:6ad6%enp1s0f0np0]:41005
127.0.0.1.evil:41006'
  must_pass='127.0.0.1:18300
127.0.0.53%lo:53
127.0.1.1:41007
[::1]:631
[::ffff:127.0.0.1]:41008'
  got="$(printf '%s\n' "$must_fail" | d8_nonloopback | wc -l)"
  [ "$got" = "$(printf '%s\n' "$must_fail" | wc -l)" ] && ok "D8 listener classifier FLAGS all $got must-fail addresses (global IPv6, 0.0.0.0, [::], *, LAN, link-local, a lookalike)" \
    || fail "D8 listener classifier flagged only $got of the must-fail set -- the post-boot check cannot be trusted"
  got="$(printf '%s\n' "$must_pass" | d8_nonloopback | wc -l)"
  [ "$got" = 0 ] && ok "D8 listener classifier PASSES all 5 loopback addresses (127/8, %lo, [::1], v4-mapped)" \
    || fail "D8 listener classifier flagged $got loopback address(es)"
}

# =====================================================================
# REPORTING: every check runs in every mode; DRY_RUN/STAGE_ONLY report,
# the real run refuses on the first failure.
# =====================================================================
PF_REPORT=0; PF_FAILED=0
[ "$MODE" != real ] && PF_REPORT=1
ok()   { if [ "$PF_REPORT" = 1 ]; then echo "  ok      $*"; fi; }
fail() { if [ "$PF_REPORT" = 1 ]; then echo "  FAIL    $*"; PF_FAILED=1; return 0; fi; echo "!! $*" >&2; exit 3; }
note() { echo "  note    $*"; }

# ---- the argv as gx10-2 served it, plus D1-D6 and nothing else ----------
invariants() {
  local v
  v="$(flag_val --name docker || true)";   [ "$v" = "$NAME" ] && ok "D3 --name $v" || fail "D3 --name is '$v'"
  has_pair --restart no                    && ok "D6 --restart no (first boot)" || fail "D6 --restart no missing"
  v="$(flag_val --network docker || true)"; [ "$v" = host ] && ok "--network host (as served; why D1 is --host, not -p)" || fail "--network is '$v', not host"
  v="$(flag_val --host engine || true)";   [ "$v" = "$BIND_ADDR" ] && ok "D1 --host $v" || fail "D1 --host is '$v'"
  v="$(flag_val --port engine || true)";   [ "$v" = "$HOST_PORT" ] && ok "D1 --port $v" || fail "D1 --port is '$v'"
  local z; z="$(printf '%s\n' "${RUN[@]}" | grep -c -F '0.0.0.0' || true)"
  [ "$z" = 0 ] && ok "no 0.0.0.0 anywhere in the argv" || fail "0.0.0.0 appears $z time(s) in the argv"
  v="$(flag_val --served-model-name engine || true)"; [ "$v" = "$SERVED" ] && ok "D2 --served-model-name $v (start.sh's own)" || fail "D2 --served-model-name is '$v'"
  has_arg --enable-prompt-tokens-details && ok "D4 --enable-prompt-tokens-details (start.sh's own, :654)" || fail "--enable-prompt-tokens-details missing"
  if [ "$D4_LOG_REQUESTS" = 1 ]; then has_arg --enable-log-requests && ok "D4 --enable-log-requests (added)" || fail "D4 --enable-log-requests missing"
  else note "D4 --enable-log-requests DROPPED by D4_LOG_REQUESTS=0 -- the fallback, SAY SO"; fi
  if [ "$D5_PRIORITY" = 1 ]; then v="$(flag_val --scheduling-policy engine || true)"; [ "$v" = priority ] && ok "D5 --scheduling-policy priority (added)" || fail "D5 missing"
  else note "D5 --scheduling-policy DROPPED by D5_PRIORITY=0 -- the fallback, SAY SO"; fi
  if [ "$D9_MM_CACHE" = 1 ]; then v="$(flag_val --mm-processor-cache-gb engine || true)"; [ "$v" = 0 ] && ok "D9 --mm-processor-cache-gb 0 (added; the 4 GiB default retained EngineCore host memory for a cache measured at 0.0% hits in 4,085 of 4,085 samples)" || fail "D9 --mm-processor-cache-gb is '$v', expected 0"
  else note "D9 --mm-processor-cache-gb DROPPED by D9_MM_CACHE=0 -- the 4 GiB EngineCore cache is BACK, SAY SO"; fi
  # D8: the socket-address knobs anywhere in the argv must be EXACTLY
  # D8_ENVS (on) -- each as an `-e` pair, in order, once -- or NONE (off).
  local d8_have d8_want d8_pairs=0 x
  d8_have="$(printf '%s\n' "${RUN[@]}" | grep -E "$D8_KNOBS_RE" || true)"
  for x in "${D8_ENVS[@]}"; do has_pair -e "$x" && d8_pairs=$((d8_pairs+1)); done
  if [ "$D8_LOOPBACK_INTERNAL" = 1 ]; then
    d8_want="$(printf '%s\n' "${D8_ENVS[@]}")"
    { [ "$d8_have" = "$d8_want" ] && [ "$d8_pairs" = "${#D8_ENVS[@]}" ]; } \
      && ok "D8 $D8_SHOW -- exactly these, as -e pairs (internal sockets on loopback; the post-boot read proves it)" \
      || fail "D8: the argv's socket-address knobs are [$(printf '%s ' $d8_have)], expected exactly [$D8_SHOW] as -e pairs"
  else
    [ -z "$d8_have" ] && note "D8 $D8_SHOW DROPPED by D8_LOOPBACK_INTERNAL=0 -- this REPRODUCES THE EXPOSURE (internal listeners on the global IPv6); SAY SO" \
      || fail "D8 off, yet the argv carries [$(printf '%s ' $d8_have)]"
  fi
  # --- as served on gx10-2 ---
  v="$(flag_val "$IMAGE" docker || true)"; [ "$v" = "$MODEL_ID" ] && ok "model id $v" || fail "model id after the image is '$v'"
  v="$(flag_val --max-model-len engine || true)";          [ "$v" = 262144 ] && ok "--max-model-len $v" || fail "--max-model-len '$v' (262144 served)"
  v="$(flag_val --kv-cache-dtype engine || true)";         [ "$v" = fp8 ] && ok "--kv-cache-dtype $v" || fail "--kv-cache-dtype '$v' (fp8 served)"
  v="$(flag_val --mamba-ssm-cache-dtype engine || true)";  [ "$v" = bfloat16 ] && ok "--mamba-ssm-cache-dtype $v" || fail "--mamba-ssm-cache-dtype '$v' (bfloat16 served)"
  v="$(flag_val --max-num-seqs engine || true)";           [ "$v" = 4 ] && ok "--max-num-seqs $v" || fail "--max-num-seqs '$v' (4 served)"
  v="$(flag_val --max-num-batched-tokens engine || true)"; [ "$v" = 2048 ] && ok "--max-num-batched-tokens $v" || fail "--max-num-batched-tokens '$v' (2048 served)"
  if [ "$MTP_TOKENS" = 0 ]; then
    # D7: start.sh:678 writes NO --speculative-config at MTP 0.  Anything else refuses.
    if flag_val --speculative-config engine >/dev/null; then fail "D7 MTP 0: --speculative-config '$(flag_val --speculative-config engine)' is present; start.sh at MTP 0 writes none"
    else ok "D7 --speculative-config ABSENT (MTP 0, start.sh:678)"; fi
    z="$(printf '%s\n' "${RUN[@]}" | grep -c -E 'num_speculative_tokens|"method":"mtp"' || true)"
    [ "$z" = 0 ] && ok "D7 no speculative token anywhere in the argv" || fail "D7 MTP 0: a speculative setting appears $z time(s) in the argv"
    v="$(flag_val --compilation-config engine || true)"
    [ "$v" = "$D7_CG_MTP0" ] && ok "D7 --compilation-config $v (start.sh's own auto capture at K=0: (1+0)*S, S=1..4)" \
      || fail "D7 --compilation-config '$v', expected start.sh's MTP-0 auto $D7_CG_MTP0"
    has_pair -e VLLM_MTP_DRAFT_VOCAB=/root/draft_vocab.txt && ok "D7 draft vocab env+mount KEPT by start.sh at MTP 0 (:761-762 gate on MTP_DRAFT_VOCAB only; inert with no drafter)" \
      || fail "D7 VLLM_MTP_DRAFT_VOCAB env missing -- start.sh:762 writes it whenever MTP_DRAFT_VOCAB is set"
  else
    v="$(flag_val --speculative-config engine || true)"
    case "$v" in *'"method":"mtp"'*'"num_speculative_tokens":3'*) ok "--speculative-config $v (MTP 3 as shipped)" ;; *) fail "--speculative-config '$v' (MTP 3 served)" ;; esac
  fi
  v="$(flag_val --gpu-memory-utilization engine || true)"
  [ "$v" = "$GMU_SERVED" ] && ok "--gpu-memory-utilization $v (= the reviewed 0.700; results 130 s5.1/s5.3)" \
    || fail "--gpu-memory-utilization '$v' is not the reviewed $GMU_SERVED.  start.sh derives 0.753 on this box from MemTotal + HOST_RESERVE_GIB 30, so THIS REFUSAL IS EXPECTED and is the point -- read the dated block above GMU_SERVED.  0.786 is attempts 1-2 at 26."
  v="$(flag_val --memory docker || true)"
  [ "$v" = "$MEM_SERVED" ] && ok "--memory $v (host-RAM cgroup cap, independent of GMU)" || fail "--memory '$v', not the $MEM_SERVED that served"
  has_pair -e HF_HUB_OFFLINE=1                               && ok "-e HF_HUB_OFFLINE=1" || fail "HF_HUB_OFFLINE=1 missing"
  has_pair -e HF_HOME=/root/.cache/huggingface               && ok "-e HF_HOME=/root/.cache/huggingface" || fail "HF_HOME missing"
  has_pair -v "$HF_CACHE:/root/.cache/huggingface"           && ok "-v $HF_CACHE:/root/.cache/huggingface" || fail "HF cache mount missing"
  has_pair -e "VLLM_PLE_PACKED_TABLE_DIR=$PLE_CTR"           && ok "-e VLLM_PLE_PACKED_TABLE_DIR=$PLE_CTR" || fail "packed table dir env missing"
  has_pair -v /home/ryan/.cache/vllm:/root/.cache/vllm       && ok "-v /home/ryan/.cache/vllm:/root/.cache/vllm" || fail "vllm cache mount missing"
  has_pair -e VLLM_USE_V2_MODEL_RUNNER=1                     && ok "-e VLLM_USE_V2_MODEL_RUNNER=1" || fail "V2 runner pin missing"
  # every bind source must exist (the nine patched modules above all)
  local i=0 n=${#RUN[@]} src nm=0 miss=0
  while [ "$i" -lt "$n" ]; do
    if [ "${RUN[$i]}" = -v ]; then
      src="${RUN[$((i+1))]%%:*}"; nm=$((nm+1))
      [ -e "$src" ] || { miss=$((miss+1)); fail "bind source absent: $src"; }
    fi
    i=$((i+1))
  done
  [ "$miss" = 0 ] && ok "all $nm bind sources exist"
  return 0
}

# ---- the box: image, checkpoint, refs/main, table, port --------------------
preflight() {
  local have fp nl ep
  # -- image, id, layer fingerprint, entrypoint
  if [ -z "$IMAGE_ID_EXPECTED" ]; then
    fail "IMAGE_ID_EXPECTED not set (no default: read it after the pull, window step 3)"
  fi
  have="$(docker image inspect "$IMAGE" --format '{{.Id}}' 2>/dev/null || true)"
  if [ -z "$have" ]; then fail "image absent: $IMAGE (window step 3 pulls it by digest)"
  elif [ -n "$IMAGE_ID_EXPECTED" ] && [ "$have" != "$IMAGE_ID_EXPECTED" ]; then fail "image $IMAGE is $have, expected $IMAGE_ID_EXPECTED"
  else ok "image $IMAGE = $have"; fi
  if [ -n "$have" ]; then
    read -r nl fp <<<"$(docker image inspect "$IMAGE" --format '{{json .RootFS.Layers}}' | python3 -c '
import hashlib, json, sys
L = json.load(sys.stdin)
print(len(L), hashlib.sha256("\n".join(L).encode()).hexdigest())')"
    if [ "$nl" = "$IMAGE_LAYERS_EXPECTED" ] && [ "$fp" = "$IMAGE_FP_EXPECTED" ]; then ok "layer fingerprint $fp over $nl layers"
    else fail "layer fingerprint $fp over $nl layers; expected $IMAGE_FP_EXPECTED over $IMAGE_LAYERS_EXPECTED"; fi
    ep="$(docker image inspect "$IMAGE" --format '{{json .Config.Entrypoint}}' 2>/dev/null || true)"
    [ "$ep" = "$ENTRYPOINT_EXPECTED" ] && ok "entrypoint $ep" || fail "entrypoint $ep, expected $ENTRYPOINT_EXPECTED (start.sh puts the model id right after the image)"
  fi

  # -- the checkpoint: 50 regular files, names and sizes against gx10-2's TSV
  if [ ! -d "$SNAP" ]; then fail "snapshot absent: $SNAP (window steps 4-5)"
  else
    local nf nsl bad
    nf="$(find "$SNAP" -maxdepth 1 -type f | wc -l)"
    nsl="$(find "$SNAP" -maxdepth 1 -type l | wc -l)"
    [ "$nf" = "$CKPT_FILES" ] && ok "snapshot holds $nf regular files" || fail "snapshot holds $nf regular files, expected $CKPT_FILES"
    [ "$nsl" = 0 ] && ok "no symlinks in the snapshot" || fail "$nsl symlink(s) in the snapshot"
    # find, not a glob: a glob skips .gitattributes (gx10-2 counted 49).
    bad="$(diff <(grep -v '^#' "$CKPT_SIZES" | awk -F'\t' 'NF==2{print $2"\t"$1}' | sort) \
                <(find "$SNAP" -maxdepth 1 -type f -printf '%f\t%s\n' | sort) || true)"
    [ -z "$bad" ] && ok "all $CKPT_FILES names and sizes match T58-checkpoint-SIZES.tsv (dotfiles included)" \
      || fail "snapshot names/sizes differ from T58-checkpoint-SIZES.tsv:
$(printf '%s\n' "$bad" | sed 's/^/            /' | head -20)"
  fi
  # -- refs/main: EXACTLY the 40-byte revision, no newline
  local ref="$MODEL_DIR/refs/main"
  if [ ! -f "$ref" ]; then fail "refs/main absent: $ref (window step 7: printf %s)"
  elif [ "$(wc -c < "$ref")" != 40 ]; then fail "refs/main is $(wc -c < "$ref") bytes, not 40 -- a trailing newline killed gx10-2's attempt 1"
  elif [ "$(cat "$ref")" != "$MODEL_REV" ]; then fail "refs/main names another revision"
  else ok "refs/main = $MODEL_REV, 40 bytes"; fi

  # -- the packed table: exactly two files, committed sizes, sidecar hash + fields
  if [ ! -d "$PLE_DIR" ]; then fail "packed table dir absent: $PLE_DIR (window step 6)"
  else
    local ne sz_want sz_have name sc_want sc_have
    ne="$(find "$PLE_DIR" -mindepth 1 -maxdepth 1 | wc -l)"
    [ "$ne" = 2 ] && ok "packed table dir holds exactly 2 entries" || fail "packed table dir holds $ne entries, expected 2 (a .tmp is an unfinished build)"
    while IFS=$'\t' read -r sz_want name; do
      case "$sz_want" in '#'*|'') continue ;; esac
      if [ ! -f "$PLE_DIR/$name" ]; then fail "table file absent: $name"; continue; fi
      sz_have="$(stat -c %s "$PLE_DIR/$name")"
      [ "$sz_have" = "$sz_want" ] && ok "$name  $sz_have B (committed size)" \
        || fail "$name is $sz_have B, T58-ple-table-SIZES.tsv says $sz_want (a sidecar of 214 B against 175 means the TSV predates 3a8ff99f)"
    done < "$PLE_SIZES"
    if [ -f "$PLE_DIR/$PLE_BIN.json" ]; then
      sc_want="$(awk -v n="$PLE_BIN.json" '$2==n{print $1}' "$PLE_MANIFEST")"
      sc_have="$(sha256sum < "$PLE_DIR/$PLE_BIN.json" | cut -d' ' -f1)"
      [ "$sc_have" = "$sc_want" ] && ok "sidecar sha256 $sc_have = committed manifest" \
        || fail "sidecar sha256 $sc_have, committed manifest says ${sc_want:-nothing} (682f7178... is 3a8ff99f's; f6666b15... is the old \"m\" one)"
      local fields
      fields="$(python3 -c '
import json, sys
m = json.load(open(sys.argv[1]))
want = {"rows_per_shard": 2500012, "num_shards": 128, "row_width": 90, "codes_width": 80,
        "scales_width": 10, "total_rows": 320001536, "shard_dtype": "U8", "snapshot": sys.argv[2]}
bad = [k for k in want if m.get(k) != want[k]] + [k for k in m if k not in want]
print("ok" if not bad else "differ: " + ", ".join(bad))' "$PLE_DIR/$PLE_BIN.json" "$MODEL_REV" 2>&1 || true)"
      [ "$fields" = ok ] && ok "sidecar fields: 320001536 rows x 90, U8, snapshot = the revision" || fail "sidecar fields $fields"
    fi
    note "the 26.82 GiB binary is NOT hashed here; window step 6 hashes it against 27fa5c08... before this file runs"
  fi

  # -- the port, on ANY address (host networking)
  local held
  held="$(ss -Hltn "sport = :$HOST_PORT" 2>/dev/null || true)"
  if [ -z "$held" ]; then ok "port $HOST_PORT free on every address"
  elif [ "$MODE" = real ]; then fail "port $HOST_PORT is held -- arm C must be stopped first (window step 2):
$held"
  else fail "port $HOST_PORT held (arm C serving -- EXPECTED before the window): $(printf '%s' "$held" | tr -s ' ' | head -1)"; fi

  # -- the container name
  local st
  st="$(docker inspect "$NAME" --format '{{.State.Status}} {{.Config.Image}}' 2>/dev/null || true)"
  if [ -z "$st" ]; then ok "no container named $NAME"
  elif [ "${st%% *}" = running ]; then fail "$NAME is RUNNING ($st) -- arm C must be stopped first (window step 2)"
  else ok "$NAME exists but is ${st%% *} ($st); it is removed after its identity is captured"; fi
}

# ---- MemAvailable and pressure, one read; start.sh:530's gate by hand ------
mem_read() {  # prints one line; sets MEM_AVAIL_KB
  local line p
  MEM_AVAIL_KB="$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)"
  line="MemAvailable $(gib "$MEM_AVAIL_KB") GiB, MemFree $(gib "$(awk '/^MemFree:/{print $2}' /proc/meminfo)") GiB"
  p="$(tr '\n' ' ' < /proc/pressure/memory)"
  echo "  $(date -u +%FT%TZ)  $line;  pressure: $p"
}
memory_gate() {
  local memg need apps vllm
  mem_read
  memg="$(flag_val --memory docker || true)"; memg="${memg%g}"
  if [ -n "$memg" ]; then
    need=$(( (memg + 4) * 1048576 ))
    if [ "$MEM_AVAIL_KB" -ge "$need" ]; then ok "start.sh:530 by hand: MemAvailable >= --memory ${memg}g + 4 GiB"
    else fail "start.sh:530 by hand: MemAvailable $(gib "$MEM_AVAIL_KB") GiB < ${memg} + 4 GiB"; fi
  fi
  apps="$(nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>/dev/null | sed '/^$/d' || true)"
  if [ -n "$apps" ]; then
    echo "  GPU compute apps now (start.sh:551 would refuse on ANY; on gx10-1 there are always co-tenants):"
    printf '%s\n' "$apps" | sed 's/^/            /'
  fi
  vllm="$(printf '%s\n' "$apps" | grep -c 'VLLM::' || true)"
  [ "$vllm" = 0 ] && ok "no VLLM:: process on the GPU" || fail "$vllm VLLM:: process(es) on the GPU -- an engine is still up"
}

# =====================================================================
# STAGING: the commit extracted, gx10-2's .env beside it, start.sh --no-launch
# =====================================================================
MARKER="$STAGE_DIR/.t58-stage"
stage() {
  local have f nbad=0 envsha cmtsha n t0
  echo ">> STAGE: $STAGE_DIR"
  # guards that keep --no-launch from pulling or building (see the header)
  have="$(docker image inspect "$IMAGE" --format '{{.Id}}' 2>/dev/null || true)"
  [ -n "$IMAGE_ID_EXPECTED" ] || die "IMAGE_ID_EXPECTED not set; start.sh must never pull"
  [ "$have" = "$IMAGE_ID_EXPECTED" ] || die "image $IMAGE is '${have:-absent}', expected $IMAGE_ID_EXPECTED; start.sh would pull"
  [ -f "$PLE_DIR/$PLE_BIN" ] || die "no $PLE_BIN in $PLE_DIR; start.sh would BUILD it in a container.  Window step 6 first."
  [ -f "$SNAP/config.json" ] || die "checkpoint absent at $SNAP; start.sh would refuse"
  git -C "$MIA_REPO" rev-parse --verify --quiet "${MIA_COMMIT}^{commit}" >/dev/null \
    || die "commit $MIA_COMMIT not in $MIA_REPO"
  if [ "$MTP_TOKENS" = 0 ]; then
    # D7: start.sh rewrites files/*_patched.py IN PLACE (open(OUT,"w"): truncate,
    # then write, same inode).  Never do that under a container that mounts them.
    local binds
    binds="$(docker inspect "$NAME" --format '{{json .HostConfig.Binds}}' 2>/dev/null || true)"
    case "$binds" in *"${STAGE_DIR%/}/"*) die "D7: $NAME bind-mounts files from $STAGE_DIR; staging would rewrite them underneath it" ;; esac
    echo "   D7 MTP 0: a SEPARATE stage ($STAGE_DIR); boot 1's $STAGE_DIR_MTP3 is not touched"
  fi

  if [ -e "$STAGE_DIR" ]; then
    [ -f "$MARKER" ] || die "$STAGE_DIR exists without $MARKER -- not ours; move it aside by hand"
    [ "$(sed -n 's/^commit //p' "$MARKER")" = "$MIA_COMMIT" ] || die "$STAGE_DIR was staged from another commit"
    [ "$(sed -n 's/^image_id //p' "$MARKER")" = "$IMAGE_ID_EXPECTED" ] \
      || die "$STAGE_DIR holds .orig modules from ANOTHER image id; move it aside by hand (never rm while a container mounts it)"
    echo "   reusing the stage (same commit, same image id)"
  else
    mkdir -p "$STAGE_DIR"
    git -C "$MIA_REPO" archive --format=tar "$MIA_COMMIT" | tar -x -C "$STAGE_DIR"
    printf 'commit %s\nimage_id %s\nstaged %s\n' "$MIA_COMMIT" "$IMAGE_ID_EXPECTED" "$(date -u +%FT%TZ)" > "$MARKER"
    echo "   extracted $MIA_COMMIT with git archive (the clone is not written)"
  fi
  # every tracked file byte-identical to the commit's blob
  n=0
  while IFS= read -r f; do
    n=$((n+1))
    git -C "$MIA_REPO" show "$MIA_COMMIT:$f" | cmp -s - "$STAGE_DIR/$f" || { nbad=$((nbad+1)); echo "   DIFFERS: $f" >&2; }
  done < <(git -C "$MIA_REPO" ls-tree -r --name-only "$MIA_COMMIT")
  [ "$nbad" = 0 ] || die "$nbad staged file(s) differ from $MIA_COMMIT"
  echo "   $n tracked files cmp-identical to $MIA_COMMIT"

  # gx10-2's .env, byte for byte, secret-free by count
  envsha="$(sha256sum < "$ENV_SRC" | cut -d' ' -f1)"
  cmtsha="$(git -C "$REPO_DIR" show "HEAD:$ENV_REL" | sha256sum | cut -d' ' -f1)"
  [ "$envsha" = "$cmtsha" ] || die "$ENV_REL differs from its committed blob"
  [ "$(grep -c -E '^[[:space:]]*(export[[:space:]]+)?HF_TOKEN=' "$ENV_SRC" || true)" = 0 ] || die "$ENV_REL has an HF_TOKEN line (value NOT printed)"
  [ "$(grep -c -E '^[[:space:]]*(export[[:space:]]+)?(MEMWATCH_|EXTRA_VLLM_ARGS|GPU_MEMORY_UTILIZATION|KV_CACHE_MEMORY|CONTAINER_MEM_GIB)' "$ENV_SRC" || true)" = 0 ] \
    || die "$ENV_REL sets a knob this file assumes unset (MEMWATCH_*/EXTRA_VLLM_ARGS/GMU/KV_CACHE_MEMORY/CONTAINER_MEM_GIB)"
  install -m 600 "$ENV_SRC" "$STAGE_DIR/.env"
  echo "   .env = $ENV_REL (sha256 $envsha, = HEAD's blob, no HF_TOKEN line)"
  if [ "$MTP_TOKENS" = 0 ]; then
    # D7: ONE line of the stage's COPY changed; the committed .env is untouched
    # and was sha256-checked above as the base.  start.sh runs under env -i, so
    # the copy is the only way MTP 0 reaches it -- and then start.sh's OWN
    # MTP-0 path (budget :439-444, :678, :698-718, :761-762) does the rest.
    local nfrom nmtp ndiff
    nfrom="$(grep -c -x -F "$D7_ENV_FROM" "$ENV_SRC" || true)"
    nmtp="$(grep -c -E '^[[:space:]]*(export[[:space:]]+)?MTP_NUM_SPECULATIVE_TOKENS=' "$ENV_SRC" || true)"
    [ "$nfrom" = 1 ] && [ "$nmtp" = 1 ] || die "D7: $ENV_REL must hold exactly one MTP_NUM_SPECULATIVE_TOKENS line, '$D7_ENV_FROM' (found $nfrom exact / $nmtp total)"
    sed -i "s/^${D7_ENV_FROM}\$/${D7_ENV_TO}/" "$STAGE_DIR/.env"
    ndiff="$(diff "$ENV_SRC" "$STAGE_DIR/.env" | grep -c '^[<>]' || true)"
    [ "$ndiff" = 2 ] && [ "$(grep -c -x -F "$D7_ENV_TO" "$STAGE_DIR/.env" || true)" = 1 ] \
      || die "D7: the stage .env copy differs from $ENV_REL by $ndiff line(s), not exactly the one MTP line"
    echo "   D7: the stage's .env COPY differs from $ENV_REL by ONE line (sha256 $(sha256sum < "$STAGE_DIR/.env" | cut -d' ' -f1)):"
    diff "$ENV_SRC" "$STAGE_DIR/.env" | sed 's/^/   | /' || true
  fi

  # start.sh --no-launch, clean environment
  mkdir -p "$BENCH_DIR"
  STAGE_LOG="$BENCH_DIR/B-stage-start-sh-$TS.log"
  t0="$(date +%s)"
  echo "   running: env -i HOME USER LOGNAME PATH LANG bash $STAGE_DIR/start.sh --no-launch"
  echo "   (it runs docker create/cp/rm for nine named modules, and start.sh:414's pgrep -f -- named in the header)"
  if ! (cd / && env -i HOME="$HOME" USER="${USER:-ryan}" LOGNAME="${USER:-ryan}" PATH="$SYS_PATH" LANG=C.UTF-8 \
          /bin/bash "$STAGE_DIR/start.sh" --no-launch) > "$STAGE_LOG" 2>&1; then
    tail -n 30 "$STAGE_LOG" | sed 's/^/   | /' >&2
    die "start.sh --no-launch failed; log $STAGE_LOG"
  fi
  WRITTEN_FILE="$STAGE_DIR/.last_launch.sh"
  [ -f "$WRITTEN_FILE" ] && [ "$(stat -c %Y "$WRITTEN_FILE")" -ge "$t0" ] || die "start.sh wrote no fresh .last_launch.sh"
  cp "$WRITTEN_FILE" "$BENCH_DIR/B-written-command-$TS.sh"
  ( cd "$STAGE_DIR/files" && sha256sum -- *_patched.py ple_offload/*.py *.orig ple_offload/orig/*.py ) \
    > "$BENCH_DIR/B-patched-modules-$TS.sha256"
  echo "   start.sh log      $STAGE_LOG"
  echo "   written command   $BENCH_DIR/B-written-command-$TS.sh"
  echo "   patched modules   $BENCH_DIR/B-patched-modules-$TS.sha256 ($(wc -l < "$BENCH_DIR/B-patched-modules-$TS.sha256") files)"
  grep -E 'GPU budget|host reserve|KV target|container cgroup' "$STAGE_LOG" | sed 's/\x1b\[[0-9;]*m//g; s/^/   | /' || true
}

# =====================================================================
# PRINTING
# =====================================================================
print_argv() {
  local i=0 a
  echo "---- THE ARGV THAT RUNS, one argument per line (true values) ----"
  for a in "${RUN[@]}"; do printf '%3d  %s\n' "$i" "$a"; i=$((i+1)); done
  echo
  echo "---- the same as one copy-pasteable line (%q) ----"
  printf '%q ' "${RUN[@]}"; echo; echo
}
print_diff() {  # <label> <argv file-or-array-name>
  echo "---- DIFF: $1  ->  the argv that runs (one arg per line) ----"
  diff <(printf '%s\n' docker "${WRITTEN[@]}") <(printf '%s\n' "${RUN[@]}") | sed 's/^/  /' || true
  echo
}
print_way_back() {
  cat <<'EOT'
---- THE WAY BACK: arm C, the engine as it stood (repo root) ----
  systemctl --user stop hexapod-memwatch-qwen38-flash     # the watchdog first (stop.sh:25-27)
  docker stop -t 30 qwen38-flash                          # graceful: --ipc host shm
  MTP_TOKENS=0 KV_CACHE_DTYPE=auto IMAGE=spark-exl3-qwen3.8-flash-next:local \
  IMAGE_ID_EXPECTED=sha256:22579bd7fb0f3b2bbb578e2d961f5441d0471968e5f25670399fbbcf2fa3add3 \
  MAX_MODEL_LEN=131072 MAX_BATCHED_TOKENS=8192 GPU_MEMORY_UTILIZATION=0.75 \
  ENABLE_LOG_REQUESTS=1 SCHEDULING_POLICY=priority \
    deploy/qwen38-exl3-recreate.sh --enable-prompt-tokens-details
  (It removes qwen38-flash by name first.  DRY_RUN=1 it and diff against the
   arm-C identity captured at window step 2.  The EXL3 checkpoint, the RadixArk
   snapshot and both images stay on disk.)
EOT
}

# =====================================================================
# THE INPUT: start.sh's written command
# =====================================================================
WRITTEN_FILE=""; INPUT_LABEL=""
case "$MODE" in
  dry)
    if [ -f "$STAGE_DIR/.last_launch.sh" ]; then
      WRITTEN_FILE="$STAGE_DIR/.last_launch.sh"
      INPUT_LABEL="start.sh's written command from the last STAGE (mtime $(date -u -r "$WRITTEN_FILE" +%FT%TZ))"
    else
      WRITTEN_FILE="$GX2_CMD"
      INPUT_LABEL="STAND-IN: gx10-2's bench/58/gx10-2/B-launch-command.sh (nothing is staged yet; the real input is start.sh --no-launch's .last_launch.sh)"
      [ "$MTP_TOKENS" = 0 ] && INPUT_LABEL="$INPUT_LABEL -- D7: the stand-in is MTP 3, so the D7 checks FAIL here; STAGE_ONLY=1 MTP_TOKENS=0 writes the real MTP-0 input"
    fi ;;
  stage|real)
    echo ">> task 58 B: $([ "$MODE" = stage ] && echo 'STAGE ONLY -- start.sh --no-launch, no launch' || echo "recreating $NAME on MiaAI-Lab's runtime")"
    [ "$MODE" = real ] && echo ">> the engine must ALREADY be down and the outage announced (window steps 1-2)"
    stage
    INPUT_LABEL="start.sh --no-launch's written command ($WRITTEN_FILE)" ;;
esac

parse_written "$WRITTEN_FILE"
transform

if [ "$MODE" = dry ]; then
  echo "DRY RUN -- nothing staged, stopped, removed, pulled, built or started; start.sh NOT run."
  echo "INPUT: $INPUT_LABEL"
  echo
fi
print_argv
print_diff "$INPUT_LABEL"
if [ "$WRITTEN_FILE" != "$GX2_CMD" ]; then
  # the same diff against what gx10-2 committed, for the record
  _W=("${WRITTEN[@]}"); parse_written "$GX2_CMD"
  if [ "$MTP_TOKENS" = 0 ]; then
    print_diff "gx10-2's B-launch-command.sh (expected extra lines: staging paths, 0.786/100g -> 0.700/96g, D8's -e, and D7: --speculative-config gone, capture [4,8,12,16] -> [1,2,3,4])"
  else
    print_diff "gx10-2's B-launch-command.sh (expected extra lines: staging paths, 0.786/100g -> 0.700/96g, and D8's -e, see header)"
  fi
  WRITTEN=("${_W[@]}")
fi
echo "---- what changed, by name ----"
echo "  --name $OLD_NAME -> $NAME (D3);  --restart no added (D6)"
echo "  --host $OLD_HOST -> $BIND_ADDR, --port $OLD_PORT -> $HOST_PORT (D1; --network host kept, so no -p)"
[ "$D5_PRIORITY" = 1 ] && echo "  --scheduling-policy priority added before --host (D5; start.sh:726's EXTRA_VLLM_ARGS slot)"
[ "$D4_LOG_REQUESTS" = 1 ] && echo "  --enable-log-requests added before --host (D4; same slot)"
[ "$D9_MM_CACHE" = 1 ] && echo "  --mm-processor-cache-gb 0 added before --host (D9; same slot.  Planning called it \"D11\" -- that is the EXL3 recipe's numbering)"
echo "  --served-model-name and --enable-prompt-tokens-details: start.sh's own, checked (D2, D4)"
if [ "$D8_LOOPBACK_INTERNAL" = 1 ]; then echo "  $D8_SHOW added just before the image (D8: internal sockets off the global IPv6; the post-boot read proves it)"
else echo "  !! D8 OFF (D8_LOOPBACK_INTERNAL=0): no $D8_SHOW -- the internal-listener exposure is REPRODUCED"; fi
if [ "$MTP_TOKENS" = 0 ]; then
  echo "  D7 MTP 0, via the stage's .env COPY ($D7_ENV_FROM -> $D7_ENV_TO), start.sh's OWN MTP-0 path:"
  echo "     --speculative-config not written (start.sh:678);  capture sizes auto at K=0 -> [1,2,3,4] (:698-718);"
  echo "     budget: MTP_GIB 1.49 -> 0, MTP_WEIGHTS_GIB credit 0 (unset) (:439-444) -- the cap still binds, so GMU/--memory unchanged;"
  echo "     draft vocab -v/-e KEPT (:761-762 gate on MTP_DRAFT_VOCAB, not on MTP); mtp_patched.py still mounted (:607, unconditional)"
fi
echo

# start.sh's budget arithmetic for THIS box (start.sh:458-487), as a prediction
echo "---- start.sh's budget for this box, PREDICTED from MemTotal (start.sh writes the real one) ----"
python3 - "$CKPT_SIZES" "$([ "$MTP_TOKENS" = 0 ] && echo 0 || echo 1.49)" <<'PY'
import math, sys
mt = int(next(l.split()[1] for l in open("/proc/meminfo") if l.startswith("MemTotal:"))) / 1048576
ck = sum(int(l.split("\t")[0]) for l in open(sys.argv[1]) if l[:1].isdigit()) / 2**30
fixed = ck - 26.82 + 5.6 + float(sys.argv[2])   # MTP_GIB: 1.49 at MTP>0, 0 at MTP 0 (start.sh:439-444)
wish = fixed + max(262144 * 29482 * 0.58 / 2**30, 20)
cap = mt - 30
gmu = math.floor(min(wish, cap) / mt * 1000) / 1000
print(f"  MemTotal {mt:.2f} GiB, checkpoint {ck:.2f} GiB, wish {wish:.2f} vs cap {cap:.2f} "
      f"({'cap binds' if wish > cap else 'cap does NOT bind'}) -> GMU {gmu:.3f}, "
      f"budget {gmu*mt:.2f} GiB, --memory {int(gmu*mt + 5)}g")
PY
echo

echo "---- argv invariants (as gx10-2 served it + D1-D9) ----"
invariants
d8_selftest
echo
echo "---- preflight ----"
preflight
echo
echo "---- the start line: MemAvailable and pressure; start.sh's memory gate by hand ----"
memory_gate
echo

if [ "$MODE" != real ]; then
  if [ "$PF_FAILED" = 1 ]; then
    echo "  ^^ at least one check would REFUSE right now."
  else
    echo "  all checks pass -- a real run would launch."
  fi
  echo
  echo "---- the container that would be REPLACED (read-only) ----"
  docker inspect "$NAME" --format '  {{.Name}}  {{.Config.Image}}  {{.Image}}  {{.State.Status}}  restart={{.HostConfig.RestartPolicy.Name}}  net={{.HostConfig.NetworkMode}}' 2>/dev/null \
    || echo "  (no container named $NAME)"
  echo
  echo "---- a real run would then (nothing below was launched) ----"
  echo "  docker rm $NAME   (no -f; only a STOPPED container, identity captured first)"
  echo "  the argv above"
  echo "  systemd-run --user --unit=$MEMWATCH_UNIT --collect --expand-environment=no ... \\"
  echo "      /bin/bash $STAGE_DIR/files/memwatch.sh $NAME $MW_MIN_GIB   (floors ${MW_MIN_GIB}/${MW_MIN_FREE_GIB}/${MW_FREE_GATE_GIB} GiB, grace ${MW_GRACE}s)"
  echo "  systemd-run --user --unit=$POLICY_UNIT --collect --expand-environment=no ...   (D6, ceiling ${POLICY_CEILING_S}s)"
  echo "  the watch: ceiling ${BOOT_CEILING_S}s, poll ${POLL_S}s, success = \"$START_LINE\""
  echo
  print_way_back
  exit 0
fi

# =====================================================================
# REAL RUN
# =====================================================================
# (the checks above exited on the first failure)
mkdir -p "$BENCH_DIR"
IDENT="$BENCH_DIR/B-replaced-identity-$TS.txt"
{
  echo "# captured $(date -u +%FT%TZ) on $(hostname), BEFORE removing $NAME"
  if docker inspect "$NAME" >/dev/null 2>&1; then
    docker inspect "$NAME" --format 'container_id  {{.Id}}
image_ref     {{.Config.Image}}
image_id      {{.Image}}
state         {{.State.Status}} exit={{.State.ExitCode}} finished={{.State.FinishedAt}}
restart       {{json .HostConfig.RestartPolicy}}
network       {{.HostConfig.NetworkMode}}
ports         {{json .HostConfig.PortBindings}}
binds         {{json .HostConfig.Binds}}
args          {{json .Args}}'
  else
    echo "(no container named $NAME)"
  fi
} | tee "$IDENT"
if docker inspect "$NAME" >/dev/null 2>&1; then
  echo ">> removing the STOPPED $NAME (docker rm, no -f: refuses a running one)"
  docker rm "$NAME" >/dev/null
fi
held="$(ss -Hltn "sport = :$HOST_PORT" 2>/dev/null || true)"
[ -z "$held" ] || die "port $HOST_PORT still held after removing $NAME:
$held
   Find the holder by its PID and deal with it deliberately.  Not pkill."

LISTEN_BEFORE="$(ss -Hltn 2>/dev/null | awk '{print $4}' | sort -u)"
echo ">> the start line:"; mem_read

trap 'rc=$?; if [ $rc -ne 0 ]; then st=$(docker inspect "$NAME" --format "{{.State.Status}}" 2>/dev/null || true); [ "$st" = created ] && docker rm "$NAME" >/dev/null 2>&1; fi; exit $rc' EXIT
echo ">> starting $NAME"
"${RUN[@]}"
trap - EXIT

# ---------------------------------------------------------------------
# MiaAI's watchdog, UNCHANGED, as a transient --user service (stopped by unit)
# ---------------------------------------------------------------------
MW_LOG="$STAGE_DIR/logs/memwatch-${NAME}-$TS.log"
mkdir -p "$STAGE_DIR/logs/archive"
MW_RC=0
systemd-run --user --unit="$MEMWATCH_UNIT" --collect --expand-environment=no \
  --description="task 58: MiaAI memwatch.sh for $NAME" \
  --setenv=PATH="$SYS_PATH" \
  --setenv=MEMWATCH_MIN_FREE_GIB="$MW_MIN_FREE_GIB" \
  --setenv=MEMWATCH_FREE_GATE_GIB="$MW_FREE_GATE_GIB" \
  --setenv=MEMWATCH_GRACE="$MW_GRACE" \
  --setenv=MEMWATCH_LOG="$MW_LOG" \
  --setenv=MEMWATCH_ARCHIVE_DIR="$STAGE_DIR/logs/archive" \
  --property=StandardOutput=append:"$MW_LOG" \
  --property=StandardError=append:"$MW_LOG" \
  /bin/bash "$STAGE_DIR/files/memwatch.sh" "$NAME" "$MW_MIN_GIB" || MW_RC=$?
if [ "$MW_RC" = 0 ]; then
  echo ">> watchdog: unit $MEMWATCH_UNIT, log $MW_LOG"
  echo "   stop it ONLY by unit:  systemctl --user stop $MEMWATCH_UNIT"
else
  cat >&2 <<EOMW

######################################################################
##  !!  MiaAI's WATCHDOG DID NOT LAUNCH (systemd-run exit $MW_RC).  !!
######################################################################
   $NAME is running WITHOUT the memory watchdog that stopped gx10-2's
   attempt 2 before the host hung.  Launch it by hand now:
     systemd-run --user --unit=$MEMWATCH_UNIT --collect --expand-environment=no \\
       --setenv=PATH=$SYS_PATH --setenv=MEMWATCH_LOG=$MW_LOG \\
       --setenv=MEMWATCH_ARCHIVE_DIR=$STAGE_DIR/logs/archive \\
       --property=StandardOutput=append:$MW_LOG --property=StandardError=append:$MW_LOG \\
       /bin/bash $STAGE_DIR/files/memwatch.sh $NAME $MW_MIN_GIB
######################################################################
EOMW
fi

# ---------------------------------------------------------------------
# D6: the restart policy -- the ONLY writer, detached, READ BACK.
# deploy/qwen38-exl3-recreate.sh deviation 12's job, copied.  Its body is in
# single quotes and contains none; --expand-environment=no hands it to bash
# byte for byte (systemd would otherwise eat ${VAR} and $$).
# ---------------------------------------------------------------------
POLICY_LOG="$BENCH_DIR/B-restart-policy-$TS.log"
MODELS_URL="http://${BIND_ADDR}:${HOST_PORT}/v1/models"
POLICY_LAUNCH_RC=0
systemd-run --user \
  --unit="$POLICY_UNIT" \
  --collect \
  --expand-environment=no \
  --description="task 58 D6: post-serve restart policy for $NAME" \
  --property=StandardOutput=append:"$POLICY_LOG" \
  --property=StandardError=append:"$POLICY_LOG" \
  /bin/bash -c '
set -u
name="$1"; url="$2"; ceiling="$3"; period="$4"; unit="$5"
stamp() { date -u +%FT%TZ; }
echo "# task 58 D6 -- detached restart-policy job for container $name"
echo "# launched  $(stamp)   own pid $$"
echo "# unit      ${unit}.service   -- systemd --user TRANSIENT SERVICE, not a --scope"
echo "# cgroup    $(sed -n "s|^0::||p" /proc/self/cgroup 2>/dev/null)"
echo "#           verify:  systemctl --user show $unit -p ControlGroup -p MainPID"
echo "# poll      $url  every ${period}s, ceiling ${ceiling}s"
echo "# exit      0 applied+proved | 20 container gone | 21 ceiling | 22 read-back wrong"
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
    echo "$(stamp)  200 from $url after ${elapsed}s"
    docker update --restart unless-stopped "$name" >/dev/null 2>&1
    rc=$?
    echo "$(stamp)  docker update --restart unless-stopped $name  -> exit $rc"
    pol="$(docker inspect "$name" --format "{{.HostConfig.RestartPolicy.Name}}" 2>/dev/null || true)"
    echo "$(stamp)  read-back .HostConfig.RestartPolicy.Name = ${pol:-unreadable}"
    if [ "${pol:-}" = "unless-stopped" ]; then
      echo "$(stamp)  DONE  policy PROVED by read-back after ${elapsed}s.  exit 0"
      exit 0
    fi
    echo "$(stamp)  FAIL  read-back is not unless-stopped.  Repair:  docker update --restart unless-stopped $name"
    exit 22
  fi
  if [ "$elapsed" -ge "$ceiling" ]; then
    echo "$(stamp)  FAIL  ceiling ${ceiling}s passed with no 200 from $url (last ${last:-none}); container ${st}."
    echo "                NOT applied.  Repair once it answers:  docker update --restart unless-stopped $name"
    exit 21
  fi
  sleep "$period"
done
' _ "$NAME" "$MODELS_URL" "$POLICY_CEILING_S" "$POLL_S" "$POLICY_UNIT" \
  || POLICY_LAUNCH_RC=$?

if [ "$POLICY_LAUNCH_RC" = 0 ]; then
  cat <<EOPOL

>> D6: the restart policy is the DETACHED job's, not this script's.
   unit  $POLICY_UNIT.service      log  $POLICY_LOG
   read  tail -n 20 $POLICY_LOG     (exit 0 = applied AND read back)
   check systemctl --user show $POLICY_UNIT -p ControlGroup -p MainPID   (no vte-spawn scope)
   repair, if it ends 20/21/22:  docker update --restart unless-stopped $NAME

EOPOL
else
  cat >&2 <<EOPOLFAIL

######################################################################
##  !!  THE RESTART POLICY WILL NOT BE APPLIED (systemd-run exit $POLICY_LAUNCH_RC).  !!
######################################################################
   $NAME is on --restart no.  No fallback, on purpose (setsid nohup was
   measured dying, 2026-09-21 03:55Z).  Once $MODELS_URL answers 200:
       docker update --restart unless-stopped $NAME
       docker inspect $NAME --format '{{.HostConfig.RestartPolicy.Name}}'   # expect unless-stopped
######################################################################
EOPOLFAIL
fi

# =====================================================================
# THE WATCH -- a READER.  It writes nothing to the container.
# =====================================================================
LOGFILE="$BENCH_DIR/B-first-boot-$TS.log"

# ---------------------------------------------------------------------
# 2026-10-03 -- WHY $LOGFILE IS AN ALLOWLISTED EXTRACT AND NOT A FILTER.
# D4_LOG_REQUESTS defaults to 1 (:660) and that becomes --enable-log-requests
# (:766), so `docker logs "$NAME"` CAN CARRY REQUEST BODIES -- Ryan's words.
# $LOGFILE is under $REPO_DIR and we commit it.  So the FULL log now lands
# OUTSIDE the repo at $FULLLOG, and $LOGFILE gets an ALLOWLIST extract.
# An allowlist, not a denylist: a denylist of "request-ish" lines fails OPEN on
# any line shape we did not anticipate, while a prompt cannot match an
# allowlist of engine-structural phrases, which fails CLOSED.  (Standing rule:
# until the redaction helper exists, no hand-rolled filter reads a
# text-bearing source.)
#   GROUP A is mid-line engine phrases: every pattern THE READS need -- the
#   grep -E at :1538 and the block-size sed at :1540 -- plus $START_LINE and
#   the 'KV cache is needed' refusal the watch polls for.
#   GROUP B is failure shapes ANCHORED to the start of a line (after the
#   engine's "(Component pid=N) " prefix).  The anchor is the whole point: a
#   request body is always MID-line, after "... Received request ...:", so
#   anchoring is what stops a bare ERROR/CUDA/assert from matching a prompt
#   that merely contains that word.  Consequence, deliberate: INDENTED
#   traceback FRAMES are not in the extract -- the "Traceback" header and the
#   final "SomeError: ..." line are.  The frames are in $FULLLOG, whose path
#   every operator message below prints.
#   RESIDUAL, stated so nobody re-derives it: group B is the only part that
#   could carry request-derived text, if an engine error line or exception
#   message embeds the input that provoked it, or if a multi-line prompt put an
#   error word at a line start.  refresh_log only ever runs BEFORE
#   "$START_LINE" (the loop breaks there and nothing re-runs it), i.e. before
#   this container can have served anything, which bounds that residual to a
#   re-run against an already-serving container.
# ---------------------------------------------------------------------
FULLLOG="$HOME/bench-archive/58/gx10-1/B-first-boot-$TS.log"
case "$FULLLOG/" in "$REPO_DIR"/*) die "FULLLOG '$FULLLOG' is INSIDE the repo; the unfiltered engine log must never be" ;; esac
mkdir -p "$(dirname "$FULLLOG")"
LOG_ALLOW_A='Application startup complete|KV cache is needed|Setting attention block size|Padding mamba page|Available KV cache memory|GPU KV cache size|Maximum concurrency|Desired GPU memory utilization|PLE offload matched|mmap table attached|PLE weight loading complete|marlin_utils_fp4|scheduling_policy|Supported tasks'
LOG_ALLOW_B='^(\([A-Za-z_]+ pid=[0-9]+\) )?\[?(ERROR|CRITICAL|FATAL|Killed|OOM|NVRM|CUDA|assert|Traceback \(most recent call last\)|[A-Za-z_.]*(Error|Exception)[:( ])'
refresh_log() {
  docker logs "$NAME" > "$FULLLOG" 2>&1 || true
  grep -E -- "$LOG_ALLOW_A|$LOG_ALLOW_B" "$FULLLOG" > "$LOGFILE" || true
}
# The UP and KV predicates read the FULL log on purpose: the boot watch must not
# be able to wedge because the allowlist missed a line.  grep -q prints nothing.
log_has()     { [ -s "$FULLLOG" ] && grep -q -- "$1" "$FULLLOG"; }
echo ">> watching the first boot: ceiling ${BOOT_CEILING_S}s, every ${POLL_S}s"
echo "   full unfiltered log (NOT in the repo, read this one to diagnose): $FULLLOG"
echo "   allowlisted extract (in the repo, committed, every poll):         $LOGFILE"
t0=$SECONDS
while :; do
  elapsed=$(( SECONDS - t0 ))
  read -r st code oom rcount <<<"$(docker inspect "$NAME" \
      --format '{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}} {{.RestartCount}}' 2>/dev/null || echo 'missing - - -')"
  refresh_log
  if [ "$st" != running ]; then
    echo "!! $NAME is $st: exit=$code oom=$oom restarts=$rcount after ${elapsed}s."
    echo "   FULL log (diagnose here): $FULLLOG"
    echo "   last 40 allowlisted lines ($LOGFILE):"
    tail -n 40 "$LOGFILE" | sed 's/^/   /'
    echo "   MiaAI's watchdog (did IT stop the container?):"
    tail -n 15 "$MW_LOG" 2>/dev/null | sed 's/^/   | /' || true
    echo
    print_way_back
    exit 12
  fi
  if log_has "$START_LINE"; then echo ">> UP after ${elapsed}s: \"$START_LINE\""; break; fi
  if log_has 'KV cache is needed'; then
    echo "!! the KV-cache ValueError is in the log at ${elapsed}s.  FULL log: $FULLLOG"
    tail -n 30 "$LOGFILE" | sed 's/^/   /'
    print_way_back; exit 13
  fi
  if [ "$elapsed" -ge "$BOOT_CEILING_S" ]; then
    echo "!! CEILING ${BOOT_CEILING_S}s with no \"$START_LINE\" (status $st, restarts $rcount).  REPORTED, not waited on."
    echo "   FULL log (diagnose here): $FULLLOG"
    tail -n 30 "$LOGFILE" | sed 's/^/   /'
    echo "   The container is still running and NOT removed; the policy job waits to ${POLICY_CEILING_S}s."
    print_way_back; exit 14
  fi
  echo "   ${elapsed}s  $st  restarts=$rcount  $(wc -c < "$FULLLOG" | tr -d ' ')B  $(tail -n 1 "$LOGFILE" | cut -c1-150)"
  sleep "$POLL_S"
done

# =====================================================================
# THE READS: block, KV, PLE, the bind, the new listeners, memory
# =====================================================================
echo
echo ">> the engine's own lines:"
grep -E 'Setting attention block size|Padding mamba page|Available KV cache memory|GPU KV cache size|Maximum concurrency|Desired GPU memory utilization|PLE offload matched|mmap table attached|PLE weight loading complete|marlin_utils_fp4|scheduling_policy|Supported tasks' "$LOGFILE" \
  | cut -c1-400 | sed 's/^/   /' || true
BLOCK="$(sed -n 's/.*Setting attention block size to \([0-9][0-9]*\) tokens.*/\1/p' "$LOGFILE" | tail -n 1)"
echo
echo ">> BRAIN_PREFIX_BLOCK FOLLOWS THIS PRINTED BLOCK: ${BLOCK:-NOT FOUND -- read the log}"
echo "   (gx10-2 printed 1664; set the brain from OUR line; rescale BRAIN_HISTORY_MAX_BLOCKS"
echo "    to the same token span; restart the brain at the three-clause quiet gate.)"
if [ "$MTP_TOKENS" = 0 ]; then
  echo "   D7 MTP 0: the block MAY MOVE with MTP off (the recipe build printed 1600 at auto+MTP 2, 800 at MTP 0);"
  echo "   boot 1 printed 1664.  The brain follows THIS line.  Expect cached_tokens AT the block floor (no eagle trim)."
fi
echo
echo ">> D1, READ: listeners on :$HOST_PORT (must be $BIND_ADDR only):"
ss -Hltn "sport = :$HOST_PORT" | sed 's/^/   /' || true
bad="$(ss -Hltn "sport = :$HOST_PORT" | awk '{print $4}' | grep -v "^${BIND_ADDR}:${HOST_PORT}\$" || true)"
[ -z "$bad" ] && echo "   ok: only ${BIND_ADDR}:${HOST_PORT}" || echo "   !! NON-LOOPBACK LISTENER on :$HOST_PORT: $bad -- take the way back"
echo ">> D8, READ: TCP listeners the boot ADDED (host networking: every one is on the box):"
ADDED="$(comm -13 <(printf '%s\n' "$LISTEN_BEFORE") <(ss -Hltn 2>/dev/null | awk '{print $4}' | sort -u) || true)"
printf '%s\n' "$ADDED" | sed '/^$/d; s/^/   /'
echo "   ($(printf '%s\n' "$ADDED" | sed '/^$/d' | wc -l) added)"
D8_BAD="$(printf '%s\n' "$ADDED" | d8_nonloopback)"
D8_RC=0
if [ -z "$D8_BAD" ]; then
  echo "   ok: every listener the boot added is loopback (D8 took$([ "$D8_LOOPBACK_INTERNAL" = 1 ] || echo ', although D8 was OFF'))"
else
  D8_RC=15
  cat >&2 <<EOD8

######################################################################
##  !!  D8 DID NOT TAKE: $(printf '%s\n' "$D8_BAD" | wc -l) listener(s) the boot added are NOT loopback.  !!
######################################################################
$(printf '%s\n' "$D8_BAD" | sed 's/^/     /')
   D8_LOOPBACK_INTERNAL=$D8_LOOPBACK_INTERNAL$([ "$D8_LOOPBACK_INTERNAL" = 1 ] && echo " ($D8_SHOW WERE on the argv)" || echo " -- D8 was OFF by the escape hatch: the exposure was CHOSEN")
   Under --network host these are reachable from every network the box
   is on (ufw reported disabled).  Internal sockets carry pickled
   messages: treat this as an RCE-class exposure, not a warning.
   The set is before/after, not a PID (ss -p cannot see root's processes
   unprivileged): a listener another process opened during the boot is
   counted too -- check each port's owner is gone once the engine stops.
   With both D8 entries on, the cause is NOT the one D8's header read
   (Gloo on the hostname's address, get_ip()): read this image's own
   vLLM/torch for what binds these ports (the header lists what was and
   was not searched, TP_SOCKET_IFNAME among them).
   $NAME is LEFT RUNNING (this file never stops the engine on its own);
   the detached policy job will still set unless-stopped.  Stopping it,
   or the way back, is the operator's call -- now.
######################################################################
EOD8
fi
echo
echo ">> memory now:"; mem_read
echo
cat <<EOT
>> VERIFY, in order (none of this is the banner):
 1. curl -s http://${BIND_ADDR}:${HOST_PORT}/v1/models    -> 200, id "${SERVED}"
 2. docker inspect ${NAME} --format '{{.Config.Image}} {{.Image}}'; --format '{{json .Args}}' (diff against the argv above)
 3. curl -s http://${BIND_ADDR}:${HOST_PORT}/metrics | grep -i spec_decode   (MTP on: the counters EXIST; D7 MTP 0: expect NONE)
 4. a real completion returning tokens (budget ~400 max_tokens: reasoning comes first -- README)
 5. tail -n 20 ${POLICY_LOG}   -> "DONE ... exit 0"; then
    docker inspect ${NAME} --format '{{.HostConfig.RestartPolicy.Name}}'  -> unless-stopped
 6. systemctl --user show ${MEMWATCH_UNIT} -p ActiveState -p MainPID;  tail -n 5 ${MW_LOG}
 7. the brain's pin (above), and the run field for an orphan left by the swap.
 8. D8: ss -Hltn | awk '{print \$4}' -- no high port on 2001:569:... or any non-loopback address.
EOT
print_way_back
if [ "$D8_RC" != 0 ]; then
  echo "!! D8 did not take: $(printf '%s\n' "$D8_BAD" | wc -l) non-loopback listener(s) added by the boot (listed above).  exit $D8_RC" >&2
  exit "$D8_RC"
fi
