#!/usr/bin/env bash
# =====================================================================
# Recreate the LIVE engine container `qwen38-flash` on gx10-1, with the
# published port bound to LOOPBACK and nothing else changed.
#
# Written on gx10-1, 2026-09-20.  DRY_RUN=1 WAS RUN BY ITS AUTHOR BEFORE
# THIS FILE WAS PUBLISHED; the argv it printed is pasted in the results.
# The container itself was NOT stopped, removed, started or recreated by
# the author.  The main session executes this at the quiet gate.
#
# AUTHORISED BY RYAN, 2026-09-20 07:16Z, verbatim:
#   "I keep telling you I don't care about the robot's uptime while we
#    build it out, so #1. Yes."
# (#1 = bind the engine's :18300 to loopback.)
#
# ---------------------------------------------------------------------
# THE ONLY TWO INTENDED DIFFERENCES FROM WHAT IS RUNNING NOW
#
#   1. -p 127.0.0.1:18300:8000   was `-p 18300:8000`, which docker
#      publishes on 0.0.0.0 AND [::].  See deploy/qwen38-flash-serve-loopback.patch
#      for the why: /inference/v1/generate needs no key and one POST on it
#      kills the engine (task 50 Part H, a 9m58s outage).
#
#   2. --enable-mm-embeds  appended to the argv.  VERIFIED SAFE against
#      THIS image's own vllm/engine/arg_utils.py before being written here
#      -- see "THE --enable-mm-embeds VERDICT" below.  Set
#      ENABLE_MM_EMBEDS=0 to leave it out; everything else is unchanged
#      either way.
#
# NO LATENCY CLAIM ATTACHES TO THIS RECREATE.  The slowness read found the
# engine is NOT slower since the crash, and a restart is NEUTRAL for the
# n-gram table: VLLM_PLE_MMAP_PREWARM=0 and the page cache behind the
# mmapped table is file-backed, so a restart neither warms nor evicts it.
# Do not claim a speed-up or a slow-down from running this.
#
# ---------------------------------------------------------------------
# EVERY VALUE BELOW WAS READ FROM `docker inspect qwen38-flash` ON
# 2026-09-20, ON THE RUNNING CONTAINER -- **NOT** from
# ~/Repos/qwen3.8-Flash-DGX/scripts/serve.sh.
#
# serve.sh's defaults differ from the live container on SIX values, and a
# recreate rebuilt from those defaults would silently change all six:
#
#   value                 serve.sh default        LIVE container
#   --------------------  ----------------------  ------------------------
#   HF cache bind         $HOME/.cache/huggingface  /var/tmp/hf-qwen28
#   --max-model-len       262144  (CTX)           131072
#   --gpu-memory-util     0.80    (GPU_MEM)       0.70
#   MODE / snapshot       nvfp4 snapshot          ...-fp8hybrid  (+ VLLM_FP8_HYBRID=1,
#                                                 VLLM_USE_DEEP_GEMM=0)
#   speculative config    MTP=2 -> --speculative-config present   ABSENT (MTP off)
#   extra flags           EXTRA= (empty)          --scheduling-policy priority
#                                                 --enable-prompt-tokens-details
#
# They are written in literally here so they cannot drift.  If you change
# one, change it here and say so; do not re-derive it from serve.sh.
# ---------------------------------------------------------------------
#
# THE --enable-mm-embeds VERDICT  (read from the LIVE IMAGE, 2026-09-20)
#
# The image was read with a throwaway container (`docker create`, never
# started, removed afterwards) and single named files copied to /dev/shm.
# Image: qwen38-flash-dgx:latest, sha256:92f31d96618b...49377, vLLM
# 0.1.dev20073+g8e685d198.
#
#   * THE FLAG EXISTS UNDER THAT EXACT NAME.
#     vllm/engine/arg_utils.py:1303 registers "--enable-mm-embeds"; the
#     field is vllm/config/multimodal.py:121 `enable_mm_embeds: bool = False`.
#
#   * IT LOADS NOTHING AND ALLOCATES NOTHING AT STARTUP.  Every consumer
#     in this build is either a per-request gate or a no-op here:
#       - entrypoints/chat_utils.py:1000,1028,1173,1210 -- raise unless the
#         flag is set, when a request carries `*_embeds`.  Request time.
#       - multimodal/processing/context.py:476 -- same refusal deeper in;
#         :364 returns the expected hidden size for validating a request.
#       - multimodal/registry.py:138 -- only reached when ALL modality
#         limits are 0.  NOT our case: no --limit-mm-per-prompt is passed,
#         so every supported modality defaults to 999
#         (config/multimodal.py:500, "Unspecified modality is set to 999"),
#         and the model's own config.json has language_model_only=false.
#       - multimodal/encoder_budget.py:89 -- `embed_only_modalities` is
#         built from modalities whose limit == 0.  With all limits at 999
#         that set is EMPTY, so `active_modalities` and therefore
#         `get_mm_max_toks_per_item` and the encoder-cache budget are
#         byte-identical with and without the flag.
#
#   * IT DOES NOT ENTER ANY CONFIGURATION HASH.
#       - MultiModalConfig.compute_hash() factors (config/multimodal.py:475)
#         are mm_encoder_attn_backend, mm_encoder_tp_mode,
#         mm_encoder_attn_dtype, mm_encoder_fp8_scale_path,
#         mm_device_do_normalize.  enable_mm_embeds is NOT among them.
#       - ModelConfig.compute_hash() (config/model.py:400) puts
#         "multimodal_config" in ignored_factors and re-adds exactly one
#         multimodal key, language_model_only.  enable_mm_embeds is an
#         InitVar (config/model.py:378) and dataclasses.fields() -- which is
#         what get_hash_factors() iterates (config/utils.py:366) -- does not
#         return InitVars.
#     So the torch-compile cache key does not move and no recompile is
#     triggered by adding it.
#
#   * THE ENGINE IS ALREADY IN MULTIMODAL MODE, so the flag cannot flip a
#     text-only engine into loading an encoder.  The live log proves it:
#       encoder_runner.py:120 "Encoder cache will be initialized with a
#       budget of 16384 tokens, and profiled with 1 image items of the
#       maximum feature size."
#       base.py:235 "Multi-modal warmup completed in 12.950s"
#     That budget is unchanged by this flag, for the encoder_budget reason
#     above.
#
#   VERDICT: SAFE TO ADD IN THIS RECREATE.  It is purely permissive -- it
#   admits a `*_embeds` content-part type that is otherwise rejected.
#   Upstream's own warning still stands and is the real cost:
#   "The vLLM engine may crash if incorrect shape of embeddings is passed.
#    Only enable this flag for trusted users!"  With the port on loopback
#   after this recreate, "trusted users" is this box.
#
# ---------------------------------------------------------------------
# WHAT THIS SCRIPT DELIBERATELY DOES NOT PASS, so a reviewer can confirm
# the absence by reading rather than searching:
#   --security-opt label=disable   The live container shows
#       HostConfig.SecurityOpt = ["label=disable"], but serve.sh never
#       passed it and this box has no SELinux (`docker info` ->
#       apparmor, seccomp, cgroupns only).  It is added by the daemon's
#       handling of the GPU device request, not by the caller, so it is
#       re-derived on its own.  NOT CONFIRMED BY EXPERIMENT -- if the
#       recreated container's inspect lacks it, add it explicitly.
#   --network / --dns / --add-host   absent.  Live NetworkMode is the
#       default "bridge" with no custom network.
#   --entrypoint   absent.  The image's ENTRYPOINT is already
#       ["vllm","serve"] (docker image inspect), which is why Args[0] is
#       "serve" and the trailing arguments below start at the model path.
#   image-baked env   the 22 vars the container carries that come from the
#       image (PATH, NVARCH, CUDA_VERSION, LD_LIBRARY_PATH,
#       NVIDIA_VISIBLE_DEVICES=all, NVIDIA_DRIVER_CAPABILITIES, UV_*,
#       TORCH_CUDA_ARCH_LIST, VLLM_ENABLE_CUDA_COMPATIBILITY=0,
#       VLLM_USAGE_SOURCE, VLLM_BUILD_*, VLLM_IMAGE_TAG, DEBIAN_FRONTEND)
#       are NOT re-passed.  They were diffed against `docker image inspect
#       qwen38-flash-dgx`: the container overrides NONE of them and drops
#       NONE of them, so the image supplies them identically.  The 15 vars
#       that the run DID supply are all passed explicitly below.
# ---------------------------------------------------------------------
# TASK 56 ARM B (added 2026-09-21; docs/tasks/56-engine-bench.md)
#
# The checkpoint is overridable by MODEL_REPO_DIR + MODEL_REV, and ONLY to
# one of two pinned pairs (anything else exits 6 before any docker call):
#   default  models--RadixArk--Qwen3.8-Flash-Next-NVFP4
#              @ 7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid
#   arm B    models--nvidia--Qwen3.8-Flash-Next-NVFP4
#              @ 2061e0b0c5d92bdf7c8fbd4241bbc2af239d7e2d
# With neither set, the argv is byte-for-byte what it was before.
#
# Arm B is an UNTESTED COMBINATION: the vendor image's model class may
# expect the RadixArk (fp8hybrid) layout, and the env below (incl.
# VLLM_FP8_HYBRID=1) is left as-is on purpose -- only the model path
# moves.  A boot that fails is a result.
#
#   arm A (baseline, the old engine as it ran):
#     IMAGE=qwen38-flash-dgx:video-embeds-2 \
#     IMAGE_ID_EXPECTED=sha256:064c6c1eab08198f2a6009830ccef51a409a912774b82780d4522c456611bf52 \
#     deploy/qwen38-flash-recreate.sh
#
#   arm B (same image, same argv, nvidia checkpoint):
#     IMAGE=qwen38-flash-dgx:video-embeds-2 \
#     IMAGE_ID_EXPECTED=sha256:064c6c1eab08198f2a6009830ccef51a409a912774b82780d4522c456611bf52 \
#     MODEL_REPO_DIR=models--nvidia--Qwen3.8-Flash-Next-NVFP4 \
#     MODEL_REV=2061e0b0c5d92bdf7c8fbd4241bbc2af239d7e2d \
#     deploy/qwen38-flash-recreate.sh
#
# Recorded, NOT changed: the live old engine ran --gpu-memory-utilization
# 0.70, --max-num-seqs 8, --scheduling-policy priority,
# --enable-prompt-tokens-details, MTP off.  These are the arm A/B argv
# as-is.
# =====================================================================
set -euo pipefail

NAME=qwen38-flash

# --- image.  Source: docker inspect -> Config.Image / .Image -------------
# The defaults are the build the engine was running when this file was
# written.  The preflight refuses if the tag has moved, because a recreate
# onto a different build is a different change than the one authorised.
#
# BOTH are overridable, and BOTH must be given together -- an override of
# the tag alone would be checked against the old id and refuse.  Passing
# them is a deliberate act with the new id read out of `docker images
# --no-trunc` and quoted in the announcement, which is exactly the care the
# guard exists to force.  Task 53 D.3 recreates onto the video_embeds
# overlay this way:
#
#   IMAGE=qwen38-flash-dgx:video-embeds \
#   IMAGE_ID_EXPECTED=sha256:<id of that tag> \
#   deploy/qwen38-flash-recreate.sh
#
# The overlay adds three layers (172,532 bytes) on top of this image's 58
# and changes no argv, so everything else in this file still describes what
# runs.
IMAGE="${IMAGE:-qwen38-flash-dgx}"
IMAGE_ID_EXPECTED="${IMAGE_ID_EXPECTED:-sha256:92f31d96618b1f2ba9f81ca3ad98b4de88fe28ee43b26fffb5e61c4ae6849377}"

# --- the published port.  THE ONE INTENDED CHANGE. -----------------------
# Live: PortBindings {"8000/tcp":[{"HostIp":"","HostPort":"18300"}]}
# An empty HostIp is what put the listener on 0.0.0.0 AND [::].
BIND_ADDR=127.0.0.1
HOST_PORT=18300
CTR_PORT=8000

# --- the HF cache bind.  Source: HostConfig.Binds ------------------------
# NOT $HOME/.cache/huggingface, which is what serve.sh would have used.
HF_BIND=/var/tmp/hf-qwen28

# --- the model snapshot, as the live Args carry it -----------------------
# Note the "-fp8hybrid" suffix: this is the hybrid side-layer snapshot, not
# the plain NVFP4 one.  It lives inside the bind above.
# Task 56 arm B: overridable, but pinned to two known pairs (header).
MODEL_REPO_DIR="${MODEL_REPO_DIR:-models--RadixArk--Qwen3.8-Flash-Next-NVFP4}"
MODEL_REV="${MODEL_REV:-7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid}"
case "${MODEL_REPO_DIR}@${MODEL_REV}" in
  models--RadixArk--Qwen3.8-Flash-Next-NVFP4@7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid) ;;
  models--nvidia--Qwen3.8-Flash-Next-NVFP4@2061e0b0c5d92bdf7c8fbd4241bbc2af239d7e2d) ;;
  *)
    echo "!! REFUSED: unknown checkpoint ${MODEL_REPO_DIR} @ ${MODEL_REV}" >&2
    echo "   only the RadixArk fp8hybrid and nvidia 2061e0b0 pairs are allowed" >&2
    exit 6
    ;;
esac
SNAP="/hf/hub/${MODEL_REPO_DIR}/snapshots/${MODEL_REV}"
SNAP_HOST="${HF_BIND}/hub/${MODEL_REPO_DIR}/snapshots/${MODEL_REV}"
# Arm B preflight: the nvidia snapshot must be there, whole: 25 regular
# files (123.62 GiB).  Read-only; runs in DRY_RUN too.
if [ "$MODEL_REPO_DIR" = models--nvidia--Qwen3.8-Flash-Next-NVFP4 ]; then
  [ -d "$SNAP_HOST" ] || { echo "!! nvidia snapshot missing: $SNAP_HOST" >&2; exit 5; }
  nfiles="$(find "$SNAP_HOST" -maxdepth 1 -type f | wc -l)"
  [ "$nfiles" -eq 25 ] || { echo "!! nvidia snapshot has $nfiles regular files, expected 25: $SNAP_HOST" >&2; exit 5; }
fi

# --- the second intended change.  See the verdict block above. -----------
ENABLE_MM_EMBEDS="${ENABLE_MM_EMBEDS:-1}"

# --- splitting ops, verbatim from the live Args --------------------------
SPLIT_OPS='-cc.splitting_ops=["vllm::unified_attention_with_output","vllm::unified_mla_attention_with_output","vllm::mamba_mixer2","vllm::mamba_mixer","vllm::short_conv","vllm::qwen3_8_flash_next_ple_short_conv","vllm::qwen3_8_flash_next_qsa_with_output","vllm::linear_attention","vllm::qwen_gdn_attention_core","vllm::qwen_gdn_attention_core_fused_norm_packed","vllm::sparse_attn_indexer","vllm::ple_mmap_lookup"]'

# =====================================================================
# THE ARGV
# =====================================================================
RUN=(
  docker run -d
  --name "$NAME"

  # HostConfig.RestartPolicy = {"Name":"unless-stopped","MaximumRetryCount":0}
  --restart unless-stopped

  # HostConfig.DeviceRequests = [{Count:-1, Capabilities:[["gpu"]]}]  == --gpus all
  --gpus all

  # HostConfig.IpcMode = "host"
  --ipc=host

  # HostConfig.ShmSize = 17179869184 bytes == 16 GiB
  --shm-size 16g

  # THE CHANGE.  Live HostIp was "" (0.0.0.0 + [::]); now loopback only.
  -p "${BIND_ADDR}:${HOST_PORT}:${CTR_PORT}"

  # HostConfig.Binds = ["/var/tmp/hf-qwen28:/hf"]   (read-write, as live)
  -v "${HF_BIND}:/hf"

  # ---- the 15 run-supplied Env vars, verbatim from Config.Env ----------
  # The PLE mmap family.  PREWARM=0 is why a restart neither warms nor
  # evicts the table; MADVISE=random keeps the page cache clean; MMAP=1
  # turns the mmapped n-gram table on at all; WORKERS=32 sizes the gather
  # pool.  All four are load-bearing and all four are read from the live
  # container, not from serve.sh.
  -e VLLM_PLE_MMAP=1
  -e VLLM_PLE_MMAP_PREWARM=0
  -e VLLM_PLE_MMAP_MADVISE=random
  -e VLLM_PLE_MMAP_WORKERS=32

  -e HF_HOME=/hf
  -e HF_HUB_OFFLINE=1

  # hybrid side layers -- pairs with the -fp8hybrid snapshot above
  -e VLLM_FP8_HYBRID=1
  -e VLLM_USE_DEEP_GEMM=0
  -e VLLM_FP8_PAD_M4=0

  # deterministic QSA top-k kernel
  -e VLLM_QSA_DET_TOPK=1
  -e VLLM_QSA_DET_LIB=/opt/llm/kernel-det/_C_det.so
  -e VLLM_QSA_EXACT_TOPK=0

  # carried by the live container even though MTP is off in the argv;
  # reproduced because the instruction is to match what is running.
  -e VLLM_MTP_DRAFT_VOCAB=/opt/llm/draft_vocab_65536.npy

  -e VLLM_USE_FLASHINFER_SAMPLER=1
  -e VLLM_ALLOW_LONG_MAX_MODEL_LEN=0

  "$IMAGE"

  # ---- Args, verbatim from the live container -------------------------
  # inspect shows Args[0] = "serve"; that comes from the image ENTRYPOINT
  # ["vllm","serve"], so the trailing arguments start at the model path.
  "$SNAP"
  --served-model-name qwen3.8-flash-next
  # container-internal bind; the loopback restriction is on the -p above
  --host 0.0.0.0
  --port 8000
  --load-format safetensors
  --max-model-len 131072      # live.  serve.sh's CTX default is 262144
  --max-num-seqs 8
  --gpu-memory-utilization 0.70   # live.  serve.sh's GPU_MEM default is 0.80
  --enable-prefix-caching
  --enable-chunked-prefill
  --max-num-batched-tokens 8192
  -cc.cudagraph_mode=PIECEWISE
  "$SPLIT_OPS"
  --no-enable-flashinfer-autotune
  --kv-cache-dtype auto
  --scheduling-policy priority        # live EXTRA, absent from serve.sh defaults
  --enable-prompt-tokens-details      # live EXTRA, absent from serve.sh defaults
  --enable-auto-tool-choice
  --tool-call-parser qwen3_coder
  --reasoning-parser qwen3
  # NO --speculative-config.  The live container has none: MTP is off.
  # serve.sh's MTP default is 2 and WOULD have added one.
)

# NB: an `if`, not `[ ... ] && ...`.  Under `set -e` the && form exits the
# script with status 1 when ENABLE_MM_EMBEDS=0.
if [ "$ENABLE_MM_EMBEDS" = 1 ]; then
  RUN+=( --enable-mm-embeds )
fi

# =====================================================================
# DRY RUN
# =====================================================================
# DRY_RUN=1 prints the argv this script assembles and starts nothing --
# and, just as importantly, REMOVES NOTHING.  The `docker rm -f` below is
# inside the same guard, so a dry run cannot take the engine down.
#
# This exists because bench/50/gx10-1/render-run-gx10-2.sh was published
# unrun and failed on the other box for a quoting fault that `bash -n`
# cannot catch.  A script published unrun is a claim, not an artefact.
if [ "${DRY_RUN:-0}" = "1" ]; then
  echo "DRY RUN -- nothing stopped, removed, started or recreated."
  echo
  echo "---- assembled argv, ONE ARGUMENT PER LINE (true values, unquoted) ----"
  i=0
  for a in "${RUN[@]}"; do printf '%3d  %s\n' "$i" "$a"; i=$((i+1)); done
  echo
  echo "---- the same argv as one copy-pasteable line (shell-quoted by %q) ----"
  printf '%q ' "${RUN[@]}"
  echo
  echo

  # ---- self-check against the LIVE container, if it is still there ------
  # This is what makes the dry run an artefact rather than a claim: it
  # proves the assembled argv differs from what is running ONLY in the two
  # intended ways.
  if docker inspect "$NAME" >/dev/null 2>&1 && command -v python3 >/dev/null; then
    echo "---- diff vs the LIVE container (docker inspect $NAME) ----"
    {
      docker inspect "$NAME" --format '{{json .Args}}'
      docker inspect "$NAME" --format '{{json .Config.Env}}'
      docker image inspect "$IMAGE" --format '{{json .Config.Env}}'
      printf '%s\0' "${RUN[@]}"
    } | python3 -c '
import json, sys
raw = sys.stdin.buffer.read()
a, b, c, rest = raw.split(b"\n", 3)
live_args  = json.loads(a)[1:]          # drop "serve" (image ENTRYPOINT)
live_env   = json.loads(b)
image_env  = json.loads(c)
run        = [x.decode() for x in rest.split(b"\0")[:-1]]

img_i      = run.index("'"$IMAGE"'")
new_args   = run[img_i+1:]
new_env    = [run[i+1] for i, x in enumerate(run[:img_i]) if x == "-e"]
live_run_env = [e for e in live_env if e not in set(image_env)]

def rep(title, live, new):
    only_live = [x for x in live if x not in new]
    only_new  = [x for x in new  if x not in live]
    print(f"  {title}:")
    for x in only_live: print(f"    LIVE ONLY  {x}")
    for x in only_new:  print(f"    NEW  ONLY  {x}")
    if not only_live and not only_new:
        print("    identical")

rep("engine args", live_args, new_args)
rep("run-supplied env", sorted(live_run_env), sorted(new_env))
print("  published port:")
print("    LIVE  " + json.dumps(json.loads(__import__("subprocess").check_output(
    ["docker","inspect","'"$NAME"'","--format","{{json .HostConfig.PortBindings}}"]))))
print("    NEW   -p " + run[run.index("-p")+1])
'
    echo
    echo "  EXPECTED DIFFERENCES DEPEND ON WHAT IS ALREADY RUNNING:"
    echo "   * against the PRE-LOOPBACK container (the first run of this"
    echo "     script, 2026-09-20): exactly the -p host address, and"
    echo "     --enable-mm-embeds as NEW ONLY."
    echo "   * against a container this script already made: ALL THREE"
    echo "     IDENTICAL.  That is the right answer for an image-only"
    echo "     recreate such as task 53 D.3 -- the tag moves and the argv"
    echo "     does not, and this check cannot see the tag."
    echo "  Anything else is drift -- stop."
  else
    echo "(live container not present; skipping the diff self-check)"
  fi
  exit 0
fi

# =====================================================================
# PREFLIGHT -- refuse rather than recreate something different
# =====================================================================
have_img="$(docker image inspect "$IMAGE" --format '{{.Id}}' 2>/dev/null || true)"
[ -n "$have_img" ] || { echo "!! image $IMAGE not found" >&2; exit 2; }
if [ "$have_img" != "$IMAGE_ID_EXPECTED" ]; then
  echo "!! $IMAGE has moved." >&2
  echo "   expected $IMAGE_ID_EXPECTED" >&2
  echo "   found    $have_img" >&2
  echo "   A recreate onto a different build is not the authorised change." >&2
  echo "   Re-read docker inspect qwen38-flash and update this file first." >&2
  exit 3
fi
[ -d "$HF_BIND" ]   || { echo "!! HF bind missing: $HF_BIND" >&2; exit 4; }
[ -d "$SNAP_HOST" ] || { echo "!! snapshot missing: $SNAP_HOST" >&2; exit 5; }

# =====================================================================
# RECREATE
# =====================================================================
echo ">> removing $NAME"
docker rm -f "$NAME" >/dev/null 2>&1 || true
# If docker run itself fails, do not leave a Created container behind.
trap 'rc=$?; [ $rc -ne 0 ] && docker rm -f "$NAME" >/dev/null 2>&1; exit $rc' EXIT

echo ">> starting $NAME"
"${RUN[@]}"

# Fail loudly instead of printing a success line over a dead container.
sleep 8
STATE="$(docker inspect -f '{{.State.Status}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}}' "$NAME" 2>/dev/null || echo missing)"
case "$STATE" in
  running*) ;;
  *)
    echo "!! $NAME is not running ($STATE) - last log lines:"
    docker logs --tail 25 "$NAME" 2>&1 | sed 's/^/   /'
    exit 1
    ;;
esac
trap - EXIT

cat <<'EOT'
>> started.  First boot loads ~76 GiB of weights; expect ~8-13 min before
   "Application startup complete".   Follow:  docker logs -f qwen38-flash

>> VERIFY THE BINDING ONCE IT IS UP -- this is the whole point of the change:

     ss -ltn | grep 18300
       expect exactly:  LISTEN 0 4096 127.0.0.1:18300 0.0.0.0:*
       and NO 0.0.0.0:18300 and NO [::]:18300 line.

     docker inspect qwen38-flash \
       --format '{{json .HostConfig.PortBindings}}'
       expect: {"8000/tcp":[{"HostIp":"127.0.0.1","HostPort":"18300"}]}

>> AND VERIFY THE FLAG LANDED (if ENABLE_MM_EMBEDS=1):

     docker logs qwen38-flash 2>&1 | grep -m1 "non-default args"
       expect 'enable_mm_embeds': True in that dict.

>> AND VERIFY NOTHING ELSE MOVED:

     docker inspect qwen38-flash --format '{{json .Args}}'
     docker inspect qwen38-flash --format '{{json .Config.Env}}'
       diff these against the values written into this script.
EOT
