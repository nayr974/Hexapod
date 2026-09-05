#!/usr/bin/env bash
# Task 05 Part C, PICK B: Qwen3-TTS on vLLM-Omni.
#
#   bench/05/engines/qwen3_tts/serve.sh
#
# Build notes, versions, memory, every failure verbatim: BUILD.md beside this
# file. Scoping: bench/05/scoping.md §5.4 (PICK B) and §2.5 (the FA3 hazard).
#
# Environment variables (all optional, defaults in brackets):
#
#   PORT=8012            [8012]  the port to serve on. 8000/8004 are Tier A and
#                                Tier B and must not be touched; 8010 is Fish
#                                and 8011 is CosyVoice, owned by other agents.
#   GPU_MEM_UTIL=0.10    [0.10]  per-stage gpu_memory_utilization. The shipped
#                                qwen3_tts.yaml asks 0.3 + 0.3 = 0.6 of the box
#                                (~73 GiB of 121.6) and cannot be used as-is
#                                beside two vLLM servers. This value is applied
#                                to BOTH stages, so the sum is 2 x GPU_MEM_UTIL.
#                                Weights are only 4.23 GiB (talker) + 0.65 GiB
#                                (12 Hz codec tokenizer), so 0.10 + 0.10 =
#                                ~24 GiB is already generous.
#   STAGE1_MEM=          [=GPU_MEM_UTIL]  override stage 1 alone.
#   LOG=<path>           [logs/serve-<port>-<stamp>.log]  server log.
#   DETACH=1             [0]     background the server with setsid+nohup, print
#                                the PID, and return. 0 runs in the foreground.
#   DRY_RUN=1            [0]     print the exact command and the resolved
#                                environment, launch nothing, exit 0.
#   ADAPTIVE=1           [0]     turn on codec_chunk_adaptive (see below).
#   FA3=1                [0]     do NOT set DIFFUSION_ATTENTION_BACKEND=sdpa
#                                (see below).
#   MODEL / REVISION             the HF repo and pinned SHA; defaults below.
#   READY_TIMEOUT=600    [600]   seconds to wait for /health when DETACH=1.
#
# ---------------------------------------------------------------------------
# DIFFUSION_ATTENTION_BACKEND=sdpa is set BY DEFAULT, and FA3=1 turns it off.
#
# vLLM-Omni 0.28.0 hard-depends on fa3-fwd==0.0.3, whose shipped aarch64
# _C.abi3.so contains sm_80 and sm_90a SASS and NO PTX (scoping §2.5, verified
# with cuobjdump on this box). GB10 is sm_121, so any call into it fails at
# launch with "no kernel image is available for execution on the device", and
# there is not even a JIT fallback. vllm_omni/diffusion/attention/backends/
# utils/fa.py:60-78 detects Blackwell, tries the optional FA4 extra, and on
# failure falls straight through to the Hopper-only fa3_fwd import.
# DIFFUSION_ATTENTION_BACKEND is read at vllm_omni/diffusion/data.py:1984-1994
# and forces the backend; TORCH_SDPA is registered as "sdpa"
# (diffusion/attention/backends/registry.py:59-60). It is an in-tree documented
# switch, so it is inside the brief's "documented standard CUDA configuration".
#
# NOTE for Qwen3-TTS specifically: the hazard may not even reach this model.
# Nothing under vllm_omni/model_executor/models/qwen3_tts/ imports
# vllm_omni.diffusion (grep: no hits), and the model card describes a
# "lightweight non-DiT architecture" that "completely bypasses ... traditional
# LM+DiT schemes". Boot once with FA3=1 to put that on the record, then use the
# default. BUILD.md carries the outcome.
# ---------------------------------------------------------------------------
# ADAPTIVE=1 rewrites the shipped deploy YAML.
#
# The shipped vllm_omni/deploy/qwen3_tts.yaml sets
# initial_codec_chunk_frames: 1 on a 12 Hz codec, i.e. a first audio chunk of
# ~83 ms, then codec_chunk_frames: 25 (~2.08 s) in steady state. That default
# is the headline measurement and is what runs with ADAPTIVE unset.
#
# ADAPTIVE=1 copies that YAML, uncomments codec_chunk_adaptive: true (plus
# codec_chunk_min_frames: 2) and serves with --deploy-config <copy>. The YAML's
# own comment: "Chunk 0 uses dynamic IC; chunk 1+ sizes from live buffer-depth
# feedback. Self-tunes across hardware (NPU/NVIDIA) and load conditions."
# It takes precedence over the fixed codec_chunk_ramp AND overrides
# initial_codec_chunk_frames including the per-request API field -- so with
# ADAPTIVE=1 the harness's per-request initial_codec_chunk_frames knob is
# silently inert. Record the two as separate rows, never as one number.
# ---------------------------------------------------------------------------
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${VENV:-/home/ryan/venvs/qwen3-tts}"
PY="$VENV/bin/python"
VLLM="$VENV/bin/vllm"

MODEL="${MODEL:-Qwen/Qwen3-TTS-12Hz-1.7B-Base}"
REVISION="${REVISION:-fd4b254389122332181a7c3db7f27e918eec64e3}"
# The 12 Hz speech tokeniser is a SEPARATE repo and must be in the HF cache:
#   Qwen/Qwen3-TTS-Tokenizer-12Hz @ 7dd38ad4e9bad454aae9cd937d0cd577604fe229
PORT="${PORT:-8012}"
GPU_MEM_UTIL="${GPU_MEM_UTIL:-0.10}"
STAGE1_MEM="${STAGE1_MEM:-$GPU_MEM_UTIL}"
DETACH="${DETACH:-0}"
DRY_RUN="${DRY_RUN:-0}"
ADAPTIVE="${ADAPTIVE:-0}"
FA3="${FA3:-0}"
READY_TIMEOUT="${READY_TIMEOUT:-600}"

STAMP="$(date +%Y%m%dT%H%M%S)"
mkdir -p "$HERE/logs"
LOG="${LOG:-$HERE/logs/serve-$PORT-$STAMP.log}"

# -- the deploy config -------------------------------------------------------
DEPLOY_ARGS=()
if [ "$ADAPTIVE" = "1" ]; then
    # find_spec, NOT `import vllm_omni`: importing the package prints INFO
    # patch lines on stdout, which land inside the captured path.
    SHIPPED="$("$PY" -c 'import importlib.util,os;print(os.path.join(os.path.dirname(importlib.util.find_spec("vllm_omni").origin),"deploy","qwen3_tts.yaml"))' 2>/dev/null | tail -1)"
    [ -f "$SHIPPED" ] || { echo "serve.sh: shipped deploy YAML not found: '$SHIPPED'" >&2; exit 1; }
    ADAPTIVE_YAML="$HERE/logs/qwen3_tts-adaptive-$STAMP.yaml"
    SRC="$SHIPPED" DST="$ADAPTIVE_YAML" "$PY" - <<'PY'
import os, re, sys
src, dst = os.environ["SRC"], os.environ["DST"]
text = open(src).read()
# Uncomment the two opt-in adaptive keys, keeping the shipped indentation.
n = 0
out = []
for line in text.splitlines(True):
    m = re.match(r"^(\s*)#\s*(codec_chunk_adaptive:\s*true|codec_chunk_min_frames:\s*2)\s*$", line)
    if m:
        out.append("%s%s\n" % (m.group(1), m.group(2)))
        n += 1
    else:
        out.append(line)
if n != 2:
    sys.exit("ADAPTIVE: expected to uncomment 2 keys in %s, uncommented %d -- "
             "the shipped YAML changed; fix serve.sh rather than guessing" % (src, n))
open(dst, "w").write("".join(out))
print("adaptive deploy config: %s (from %s)" % (dst, src))
PY
    [ $? -eq 0 ] || { echo "serve.sh: ADAPTIVE rewrite failed" >&2; exit 1; }
    DEPLOY_ARGS=(--deploy-config "$ADAPTIVE_YAML")
fi

# -- the environment ---------------------------------------------------------
ENVV=()
if [ "$FA3" = "1" ]; then
    :   # deliberately unset: boot stock, to record the fa3-fwd outcome
else
    ENVV+=("DIFFUSION_ATTENTION_BACKEND=sdpa")
fi
ENVV+=("VLLM_LOGGING_LEVEL=${VLLM_LOGGING_LEVEL:-INFO}")

STAGE_OVERRIDES="$(printf '{"0":{"gpu_memory_utilization":%s},"1":{"gpu_memory_utilization":%s}}' \
                   "$GPU_MEM_UTIL" "$STAGE1_MEM")"

# `bench/05/adapters/qwen3_tts.py` sends the cloning reference as
# `ref_audio: "file:///.../bench/05/ref/voice.wav"` -- a file:// URI, so that a
# ~465 KB base64 blob does not ride on every request and the server's own
# content cache can hold the decoded clip. vLLM refuses to open a local path
# unless it is told which directory is allowed:
#   {"error":{"message":"Speech generation failed: Cannot load local files
#    without `--allowed-local-media-path`.","type":"BadRequestError",...}}
# So the reference directory, and only that, is allowed. Added by the Part C
# pass agent 2026-09-05; see docs/results/05-tts-bakeoff.md Part C.
REF_DIR="${REF_DIR:-$(cd "$HERE/../../ref" && pwd)}"

CMD=("$VLLM" serve "$MODEL"
     --revision "$REVISION"
     --omni
     --host 127.0.0.1
     --port "$PORT"
     --trust-remote-code
     --allowed-local-media-path "$REF_DIR"
     "${DEPLOY_ARGS[@]}"
     --stage-overrides "$STAGE_OVERRIDES")

echo "# qwen3_tts serve.sh  $(date -Is)"
echo "# venv       : $VENV"
echo "# model      : $MODEL @ $REVISION"
echo "# port       : $PORT"
echo "# gmu        : stage0=$GPU_MEM_UTIL stage1=$STAGE1_MEM (sum $(awk "BEGIN{print $GPU_MEM_UTIL+$STAGE1_MEM}"))"
echo "# adaptive   : $ADAPTIVE   fa3(no-sdpa): $FA3"
echo "# log        : $LOG"
echo "# ref dir    : $REF_DIR  (--allowed-local-media-path)"
echo "# env        : ${ENVV[*]}"
printf '# cmd        :'; printf ' %q' "${CMD[@]}"; echo
echo "# MemFree    : $(awk '/MemFree/{print $2" kB"}' /proc/meminfo)"

if [ "$DRY_RUN" = "1" ]; then
    echo "# DRY_RUN=1: nothing launched"
    exit 0
fi

if [ "$DETACH" = "1" ]; then
    env "${ENVV[@]}" setsid nohup "${CMD[@]}" >"$LOG" 2>&1 &
    PID=$!
    echo "$PID" > "$HERE/logs/serve-$PORT.pid"
    echo "# pid        : $PID"
    T0=$(date +%s)
    while :; do
        if ! kill -0 "$PID" 2>/dev/null; then
            echo "# server exited before becoming ready after $(( $(date +%s) - T0 ))s; see $LOG" >&2
            exit 1
        fi
        if curl -sf --max-time 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
            echo "# ready in $(( $(date +%s) - T0 ))s"
            exit 0
        fi
        if [ $(( $(date +%s) - T0 )) -ge "$READY_TIMEOUT" ]; then
            echo "# not ready after ${READY_TIMEOUT}s; server still alive as $PID; see $LOG" >&2
            exit 2
        fi
        sleep 2
    done
else
    exec env "${ENVV[@]}" "${CMD[@]}" 2>&1 | tee "$LOG"
fi
