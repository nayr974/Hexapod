#!/usr/bin/env bash
# =====================================================================
# Task 50 Part H -- start the GPU-less vLLM RENDER server ON gx10-2.
# Written on gx10-1, 2026-09-19.  NOT RUN BY ITS AUTHOR.
#
# WHAT THIS IS.  Task 50 measured a colliding clip describe costing a voice
# turn up to 2.788 s even when the HTTP request is forcefully aborted, because
# the residual work is the vLLM API-server process's own single-worker
# mm_processor.apply() (renderers/base.py:763 on a ThreadPoolExecutor(
# max_workers=1) at renderers/base.py:90, hardcoded, no knob).  The fix is to
# move that preprocessing off gx10-1 entirely: a `vllm launch render` server
# here on gx10-2 returns token_ids plus pre-processed multimodal features, and
# the engine on gx10-1 consumes them at /inference/v1/generate.
#
# *** RUN THIS ON gx10-2 (192.168.200.2) ONLY.  NEVER ON gx10-1. ***
# gx10-1 runs the live engine `qwen38-flash`.  Starting a second vLLM process
# there is the thing this whole task exists to avoid.
#
# PORTS.
#   render server, gx10-2        18310   <- this script publishes it
#   NEVER 18300                          <- gx10-1's LIVE ENGINE.  Giving the
#                                           render server 18300 would either
#                                           fail to bind or shadow the engine.
#   NEVER 18800                          <- gx10-1's brain.
#   already listening on gx10-2:  192.168.200.2 -> 8004, 8013, 18801
#                                 loopback      -> 8013, 11000
#                                 plus 22 and 3389
#   18310 is clear of every one of those.
#   payload fetch (gx10-1 side)  18805, bound to 192.168.200.1 ONLY, never
#                                0.0.0.0.  That server is gx10-1's business and
#                                is not started by this script.
#
# THE PAYLOAD, fetched from gx10-1 and verified against
# bench/50/gx10-1/render-xfer-MANIFEST.sha256 (`sha256sum -c`) BEFORE use:
#   config/   ten model config files, cp -L dereferenced, no weights.  This is
#             what MODEL_DIR below must point at.
#   clips/    twelve mp4s -- six scenes x {8 frames, 5 frames}, max_edge 960,
#             2.0 fps, muxed ON gx10-1 by task 50's own clip builder.  NEVER
#             re-encode them here; the bytes are the measurement.
#   bodies/   twelve request bodies, one per mp4, base64 already embedded.
#             POST each byte-for-byte to
#             /v1/chat/completions/render on this server.
#
# NO IMAGE TRANSFER.  gx10-2 already holds the same vLLM build:
# vllm/_version.py == 0.1.dev20073+g8e685d198 on both boxes, with the render
# code at identical line numbers.  Only the model's config files and the bench
# clips cross the wire -- see render-xfer-MANIFEST.sha256.
#
# ---------------------------------------------------------------------
# WHAT THIS SCRIPT DELIBERATELY DOES **NOT** USE, so a reviewer can confirm
# the absence by reading this block instead of searching:
#   --privileged        absent.  Nothing here needs it.
#   --network host      absent.  Default bridge + one -p publish.
#   --gpus / --runtime=nvidia / NVIDIA_VISIBLE_DEVICES
#                       absent.  See the --gpus note below: this process loads
#                       no weights and allocates no KV cache, so it must not
#                       appear in the GPU process set at all.  If it does,
#                       something is wrong and you should stop.
#   --ipc=host          absent.  The live engine uses it; the render server
#                       does not, because mm_processor_cache_type stays `lru`
#                       (no shared-memory segment -- see below).
#   --shm-size          absent, same reason.  Default /dev/shm is enough.
#   host mounts         exactly ONE, the config directory, read-only.  No /hf
#                       cache mount, no weights, no repo, no socket.
#   --cap-add, --device, --pid, --userns
#                       absent.
# ---------------------------------------------------------------------
#
# EVERY FLAG'S SOURCE IS NAMED.  The authority is `docker inspect qwen38-flash`
# -- the LIVE container on gx10-1, read on 2026-09-19 -- and NOT
# qwen3.8-Flash-DGX/scripts/serve.sh, whose defaults differ from the live
# invocation.  Where a value could not be confirmed from the live container it
# says so in its own comment.
# =====================================================================
set -euo pipefail

# ---- things you must set / confirm on gx10-2 ------------------------------
# IMAGE: NOT CONFIRMED FROM gx10-1.  The live container's Config.Image is
# "qwen38-flash-dgx", but whether gx10-2 tags the same build identically was
# not read from here.  Confirm with `docker images | grep -i qwen` on gx10-2
# and set this to whatever tag holds vllm 0.1.dev20073+g8e685d198.
IMAGE="${IMAGE:-qwen38-flash-dgx}"

# MODEL_DIR: the PLAIN DIRECTORY holding the ten config files from the payload.
# IT MUST NOT BE AN HF CACHE LAYOUT.  gx10-1's snapshot directory is entirely
# symlinks into ../../blobs/, so a cache-shaped copy would resolve to nothing
# on gx10-2; the payload was copied with `cp -L` into a flat directory for
# exactly this reason.  Point this at that directory.
MODEL_DIR="${MODEL_DIR:-/var/tmp/t50-render/config}"

NAME="${NAME:-t50-render}"
HOST_PORT=18310          # see PORTS above.  NEVER 18300.
BIND_ADDR=192.168.200.2  # gx10-2's link address.  The published port is
                         # bound to THIS ONLY -- never 0.0.0.0, which is
                         # what a bare "-p 18310:8000" would do.

[ -d "$MODEL_DIR" ] || { echo "no MODEL_DIR: $MODEL_DIR" >&2; exit 2; }
[ -f "$MODEL_DIR/config.json" ] || { echo "no config.json in $MODEL_DIR" >&2; exit 2; }

# DRY_RUN=1 prints the docker argv this script assembles and starts nothing.
# It exists because the first version of this file was pushed unrun: four
# comment lines carried backticks nested inside the `# ...` substitution
# idiom, the inner backtick closed the substitution early, and docker was
# handed the image name "launchserve:latest".  `bash -n` passes on that --
# it is valid substitution -- so syntax checking cannot catch it and only
# assembling the argv can.  The author runs DRY_RUN=1 before every push.
if [ "${DRY_RUN:-0}" = "1" ]; then
  DOCKER=(echo "DRY-RUN argv:" docker)
else
  DOCKER=(docker)
fi

"${DOCKER[@]}" run -d --name "$NAME" \
  --restart no \
  \
  `# --- NO --gpus, ON PURPOSE. -------------------------------------------` \
  `# The render server loads no weights: run_launch_fastapi() builds only a` \
  `# model_config and clears quantization (entrypoints/cli/launch.py:141-144),` \
  `# it allocates no KV cache (envs.VLLM_CPU_KVCACHE_SPACE = 0 at` \
  `# entrypoints/cli/launch.py:148), and mm_ipc_gpu_memory_gb defaults to 0` \
  `# (config/multimodal.py:253).  If this container shows up in nvidia-smi's` \
  `# process list, STOP -- the flag set is wrong.` \
  \
  `# --- ONE mount, read-only, the config directory and nothing else. ------` \
  -v "$MODEL_DIR":/model:ro \
  \
  `# --- the published port.  Source: PORTS block above. -------------------` \
  `# Container 8000 matches the live engine's internal port (docker inspect` \
  `# qwen38-flash -> ExposedPorts {"8000/tcp"}), but the HOST port is 18310,` \
  `# NOT the engine's 18300.  The engine's host port must never be reused.` \
  `#` \
  `# BOUND TO THE LINK ADDRESS, NOT 0.0.0.0.  A bare -p HOST:CONTAINER` \
  `# publishes on every interface, which would expose this server on` \
  `# gx10-2's house-LAN addresses (10.0.0.45 / 10.0.0.46).  It has no API` \
  `# key, accepts arbitrary bodies and decodes attacker-supplied mp4s, so` \
  `# the only interface it may appear on is the point-to-point link to` \
  `# gx10-1.  BIND_ADDR is gx10-2's own link address; change it only if the` \
  `# link is re-addressed, never to 0.0.0.0.` \
  -p "${BIND_ADDR}:${HOST_PORT}":8000 \
  \
  `# --- deterministic platform selection. ---------------------------------` \
  `# Source: vllm/platforms/__init__.py:223-227 -- an explicit CPU target is` \
  `# taken first and short-circuits plugin probing.  Without it, resolution` \
  `# falls through every builtin plugin and, on a box with no activated one,` \
  `# lands on vllm.platforms.interface.UnspecifiedPlatform (:266), which` \
  `# happens to work for rendering.  Setting it makes that an intention` \
  `# rather than an accident.  NOT present in the live engine's Env -- the` \
  `# engine wants the CUDA platform; this is a render-only addition.` \
  -e VLLM_TARGET_DEVICE=cpu \
  \
  `# --- offline, exactly as the live engine runs. -------------------------` \
  `# Source: docker inspect qwen38-flash -> Config.Env HF_HUB_OFFLINE=1.` \
  -e HF_HUB_OFFLINE=1 \
  \
  `# --- HF_HOME.  READ THE HAZARD NOTE BELOW BEFORE CHANGING THIS. --------` \
  `# Source: docker inspect qwen38-flash -> Config.Env HF_HOME=/hf (its /hf` \
  `# is the rw bind of /var/tmp/hf-qwen28).  Here the model is a plain` \
  `# directory, so HF_HOME is only a scratch root.  transformers /` \
  `# huggingface_hub may still want to WRITE next to what it reads -- a .lock` \
  `# file, or a ".no_exist" marker for a config file the repo does not have.` \
  `# With a read-only HF_HOME that surfaces as an OSError/PermissionError on` \
  `# startup.  THE FIX IF IT TRIPS: give HF_HOME a WRITABLE tmpfs of its own` \
  `# and keep the config mounted separately read-only -- i.e. add` \
  `#     --tmpfs /hfhome:rw,size=64m   -e HF_HOME=/hfhome` \
  `# NEVER "fix" it by making gx10-1's engine cache writable to anything, and` \
  `# never by mounting /var/tmp/hf-qwen28 here at all.` \
  -e HF_HOME=/tmp/hfhome \
  --tmpfs /tmp/hfhome:rw,size=64m \
  \
  `# --- entrypoint override. ----------------------------------------------` \
  `# Source: docker inspect qwen38-flash -> Config.Entrypoint ["vllm","serve"].` \
  `# "launch" is a sibling subcommand of "serve" (entrypoints/cli/launch.py:73,` \
  `# LaunchSubcommand.name = "launch"), and "render" is its sub-subcommand` \
  `# (RenderSubcommand.name = "render", launch.py:66).  So the entrypoint has` \
  `# to drop back to the bare "vllm" binary and the args supply the rest.` \
  --entrypoint vllm \
  "$IMAGE" \
  launch render \
  \
  `# --- the model, as a plain directory (see MODEL_DIR above). -------------` \
  /model \
  \
  `# --- served model name.  MUST MATCH THE ENGINE. -------------------------` \
  `# Source: docker inspect qwen38-flash -> Cmd --served-model-name` \
  `#         qwen3.8-flash-next.  A mismatch is a 404 from the render side:` \
  `#         ServingRender.render_chat_request calls self._check_model(request)` \
  `#         first (entrypoints/scale_out/render/serving.py:73) and returns its` \
  `#         ErrorResponse before any preprocessing happens.` \
  --served-model-name qwen3.8-flash-next \
  \
  `# --- bind inside the container. ----------------------------------------` \
  `# Source: docker inspect qwen38-flash -> Cmd --host 0.0.0.0 --port 8000.` \
  `# 0.0.0.0 here is INSIDE the container's own bridge namespace; the host` \
  `# exposure is the -p above and nothing wider.` \
  --host 0.0.0.0 \
  --port 8000 \
  \
  `# --- max model len.  MUST MATCH THE ENGINE EXACTLY. ---------------------` \
  `# Source: docker inspect qwen38-flash -> Cmd --max-model-len 131072.` \
  `# The render server uses it directly: get_max_tokens(self.model_config.` \
  `# max_model_len, ...) at entrypoints/scale_out/render/serving.py:105-107` \
  `# computes the max_tokens it hands back in the GenerateRequest.  A` \
  `# different value here silently produces a different sampling_params than` \
  `# the engine would have produced for the same request.` \
  --max-model-len 131072 \
  \
  `# --- THE THREE PARSER FLAGS.  MUST MATCH THE ENGINE EXACTLY. ------------` \
  `# Source: docker inspect qwen38-flash -> Cmd, verbatim and in this order:` \
  `#   --enable-auto-tool-choice  --tool-call-parser qwen3_coder` \
  `#   --reasoning-parser qwen3` \
  `# Why they belong on a server that does no generation: --enable-auto-tool-` \
  `# choice is what lets a request's "tools" through instead of being rejected,` \
  `# and tools are rendered INTO the prompt by the chat template -- so with it` \
  `# missing, a tool-carrying request either errors or renders to DIFFERENT` \
  `# token_ids than the engine would have produced, with nothing in the reply` \
  `# to say so.  The two parser names must match because the engine and the` \
  `# render server have to agree on one request grammar.` \
  `# HONEST LIMIT: only --enable-auto-tool-choice is argued above to change` \
  `# token_ids.  --tool-call-parser / --reasoning-parser govern RESPONSE` \
  `# parsing; they are carried because divergence between the two servers is` \
  `# not worth the saving, not because a read proved they alter the prompt.` \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder \
  --reasoning-parser qwen3 \
  \
  `# --- multimodal processor cache: OFF. -----------------------------------` \
  `# Source: the render endpoint asks for a cache-skipping render --` \
  `# self.online_renderer.render_chat(request, skip_mm_cache=True) at` \
  `# entrypoints/scale_out/render/serving.py:83 (and :165 for completions).` \
  `# So the sender-side cache is NEVER POPULATED on this server, and its` \
  `# default of 4 GiB (config/multimodal.py:152, mm_processor_cache_gb=4) is` \
  `# 4 GiB of ceiling reserved for a cache that cannot fill.  0 removes it.` \
  `# NOT in the live engine's Cmd -- the engine runs the 4 GiB default, and` \
  `# should keep it.` \
  --mm-processor-cache-gb 0 \
  \
  `# --- mm_processor_cache_type: LEFT AT ITS DEFAULT, ON PURPOSE. ----------` \
  `# There is deliberately NO --mm-processor-cache-type flag here.  The` \
  `# default is "lru" (config/multimodal.py:161), a mirrored in-process LRU.` \
  `# *** DO NOT SET IT TO "shm". ***  The shm type is a shared-memory FIFO` \
  `# (same line's docstring), which requires the sender and the receiver to` \
  `# share a /dev/shm -- i.e. to be on the SAME HOST.  Setting it would pin` \
  `# this render server to the engine's box and destroy the only reason it` \
  `# exists.  The live engine does not set it either.` \
  \
  `# --- flags from the engine that are deliberately NOT carried ------------` \
  `# (all confirmed present in docker inspect qwen38-flash -> Cmd/Env, all` \
  `#  meaningless without weights or a scheduler):` \
  `#   --load-format safetensors, --gpu-memory-utilization 0.70,` \
  `#   --max-num-seqs 8, --max-num-batched-tokens 8192,` \
  `#   --enable-prefix-caching, --enable-chunked-prefill,` \
  `#   --kv-cache-dtype auto, --scheduling-policy priority,` \
  `#   --enable-prompt-tokens-details, --no-enable-flashinfer-autotune,` \
  `#   -cc.cudagraph_mode=PIECEWISE and -cc.splitting_ops=[...]` \
  `#   Env: VLLM_PLE_MMAP*, VLLM_FP8_HYBRID, VLLM_FP8_PAD_M4, VLLM_QSA_*,` \
  `#        VLLM_MTP_DRAFT_VOCAB, VLLM_USE_FLASHINFER_SAMPLER,` \
  `#        VLLM_USE_DEEP_GEMM, VLLM_ALLOW_LONG_MAX_MODEL_LEN` \
  `# REASONING, NOT A READ: run_launch_fastapi sets model_config.quantization` \
  `# = None (launch.py:141-144) so quantisation env cannot matter, and the` \
  `# rest are weight-load / kernel / scheduler knobs on a server that does` \
  `# neither.  This was argued from the code, not measured.  If startup` \
  `# complains about one of them, add it back rather than guessing.` \
  ;

echo "started $NAME on gx10-2; render endpoint:"
echo "  POST http://192.168.200.2:${HOST_PORT}/v1/chat/completions/render"
echo "  (route: vllm/entrypoints/scale_out/render/api_router.py:26)"
echo
echo "send the TWELVE payload bodies UNCHANGED, one POST each:"
echo "  bodies/scene-<1..6>-f8.json   8-frame clips"
echo "  bodies/scene-<1..6>-f5.json   5-frame clips"
echo "each already carries its clip base64; there is nothing to substitute."
echo "shape of record: bench/50/gx10-1/render-body-TEMPLATE.json"
