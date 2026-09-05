#!/usr/bin/env bash
# Task 06 Part A: Fish Audio s2-pro on vLLM-Omni's fp16-codec recipe, gx10-1.
#
# THIS IS A COPY OF bench/05/engines/fish_omni/serve.sh. Three things differ,
# and nothing else in the file was touched:
#   1. DEPLOY_SRC  -> bench/06/engines/fish_fp16/fish_qwen3_omni.gx10-fp16.yaml
#                     (task 05's gx10 recipe + the brief's seven `extra:` keys)
#   2. LOGDIR      -> bench/06/logs/   (was bench/05/logs/)
#   3. this header
# The port is still 8010, the model, revision, venv, memory split (11:4) and
# every environment knob are task 05's. The configuration this task runs is
#
#   GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096 DETACH=1 \
#   LOG=bench/06/logs/fish-fp16-gmu0.145-ctx4096.log ./serve.sh
#
# i.e. exactly task 05's serving configuration with the fp16-codec `extra:`
# block added. Below is task 05's original header, unchanged.
#
# ---------------------------------------------------------------------------
# Task 05 Part C candidate 2: Fish Audio s2-pro on vLLM-Omni, gx10-1 (GB10, sm_121).
#
#   ./serve.sh                        # serve on :8010, foreground
#   DETACH=1 ./serve.sh               # background, log only, prints the pgid
#   DRY_RUN=1 ./serve.sh              # print the command and the rendered
#                                     # deploy config, start nothing
#   GPU_MEM_UTIL=0.20 ./serve.sh      # total device fraction for BOTH stages
#   MAX_MODEL_LEN=4096 ./serve.sh     # context for both stages, see below
#   KV_BYTES=2147483648 ./serve.sh    # the RRRobot "Fish KV pin", see below
#   LOG=bench/05/logs/x.log ./serve.sh
#
# THE CONFIGURATION THAT SERVES ON THIS BOX, beside Tier A at 0.45 and Tier B at
# 0.20 (five earlier attempts and why each failed: BUILD.md §4 and §6):
#
#   GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096 DETACH=1 \
#   LOG=bench/05/logs/fish-omni-gmu0.145-ctx4096.log ./serve.sh
#
# and, before it, `python3 drop_pagecache.py` -- see keep_memfree.sh. vLLM-Omni
# starts its two stages SEQUENTIALLY and stage 1's CUDA context creation dies
# with `CUDA error: out of memory` when MemFree is low, however much
# MemAvailable says: measured OOM at MemFree 3.2 and 8.5 GiB, started at 18.0.
#
# Style and variable names follow bench/01/vllm/serve.sh (task 01 Part D).
#
# ---------------------------------------------------------------------------
# What this serves
#
# vLLM-Omni is a SEPARATE package from vLLM that adds omni (audio/video/
# diffusion) pipelines on top of it. vllm-omni 0.28.0 does NOT declare vllm as
# a dependency (checked: its METADATA has no `Requires-Dist: vllm`); it expects
# a vLLM of the MATCHING version number already in the environment. So this
# engine lives in its own venv, /home/ryan/venvs/vllm-omni, holding
# vllm-omni 0.28.0 + vllm 0.28.0 + torch 2.13.0+cu130 -- the same torch as
# /home/ryan/venvs/vllm, and NOTHING is installed into that venv.
#
# vllm-omni 0.28.0 ships Fish Speech s2-pro support natively:
#   vllm_omni/model_executor/models/fish_speech/         (slow AR + DAC decoder)
#   vllm_omni/attention/fish_kvcache_{attn,triton,backend}.py
#   vllm_omni/entrypoints/openai/tts_adapters/fish_speech.py
#   vllm_omni/deploy/fish_qwen3_omni.yaml                (the recipe)
# RRRobot's fish-s2 backend (cortex/engines/fish-s2/run-fish-s2.sh) needed a
# third-party Docker image (Genesis1231/fish-audio-s2-vllm-rtx) to bolt the DAC
# codec onto vllm-omni 0.22; at 0.28.0 that is upstream and no image is needed.
#
# The pipeline is TWO stages, each a separate engine process on device 0:
#   stage 0  fish_speech_slow_ar   text -> semantic tokens   (~8 GiB weights)
#   stage 1  dac_decoder           semantic tokens -> audio  (~2 GiB weights)
# and each stage's gpu_memory_utilization is a fraction of the WHOLE device.
# They add up. See fish_qwen3_omni.gx10.yaml.
#
# ---------------------------------------------------------------------------
# The endpoint
#
# OpenAI-compatible POST /v1/audio/speech (vllm_omni/entrypoints/openai/
# api_server.py:1335), plus POST /v1/audio/voices for uploading a cloning
# reference (api_server.py:1521) and a websocket /v1/audio/speech/stream.
# s2-pro has NO built-in speaker: every request must carry either an uploaded
# `voice` or an inline `ref_audio` + `ref_text` (the adapter's validate()
# rejects ref_audio without ref_text -- tts_adapters/fish_speech.py:37).
# bench/05/adapters/fish_omni.py uploads Ryan's clip (bench/05/ref/voice.wav +
# voice.txt, PROVENANCE.md) under RRRobot's own speaker name "sohee" and consent
# string (cortex/engines/fish-s2/run-fish-s2.sh:104,106). THIS SCRIPT UPLOADS
# NOTHING -- the voice store lives in the server process, so whatever talks to
# the server owns the upload.
#
# Emotion/style is INLINE [tags] in the input text -- free-form, e.g.
# "[whispers] ..." / "[super happy] ..." -- not the `instructions` field.
# (RRRobot cortex/engines/streaming_tts.py:152-165 is the tag table it uses.)
#
# ---------------------------------------------------------------------------
set -euo pipefail

DETACH="${DETACH:-0}"
DRY_RUN="${DRY_RUN:-0}"

# --- model (ungated, no HF token on this box; revision pinned) --------------
# fishaudio/s2-pro: 11.01 GB of files, model_type fish_qwen3_omni,
# licence "fish-audio-research-license" (LICENSE.md in the repo) --
# NON-COMMERCIAL. The repo carries extra_gated_fields in its card metadata but
# the API reports gated=False and the download needs no token; it worked
# unauthenticated (download.log).
MODEL="${MODEL:-fishaudio/s2-pro}"
REVISION="${REVISION:-1de9996b6be38b745688de084d87a5633f714e4e}"

# --- runtime ----------------------------------------------------------------
PORT="${PORT:-8010}"
HOST="${HOST:-127.0.0.1}"
VENV="${VENV:-/home/ryan/venvs/vllm-omni}"

# --- memory -----------------------------------------------------------------
# TOTAL device fraction across both stages. GB10 is a unified-memory part: the
# 121.63 GiB "GPU memory" is host memory, Tier A (0.50) and Tier B (0.20)
# already hold 0.70 of it, and vLLM refuses to start when the requested
# fraction exceeds what is FREE at that instant. 0.15 is the brief's starting
# point; measured free at first launch was 30.37 GiB = 0.249 of total.
#
# Split between the stages in the ratio of their weights (~8 GiB : ~2 GiB),
# i.e. stage 0 gets 11/15 of it and stage 1 gets 4/15, so that changing
# GPU_MEM_UTIL alone keeps the split sane.
GPU_MEM_UTIL="${GPU_MEM_UTIL:-0.145}"

# The RRRobot "Fish KV pin". run-fish-s2.sh:27-39 pins Fish's KV pool to a
# fixed 2 GiB with --kv-cache-memory-bytes because on THAT box (WSL2, no NVML
# per-process memory) vLLM-Omni's KV profiler fell back to
# available_kv = util*TOTAL - (model + activation + non_torch), where
# `non_torch` absorbed whatever else was on the GPU, making Fish's footprint
# depend on BOOT ORDER: 0 KV and a crash-loop when it booted second, 23 GiB of
# KV and a starved 27B when it booted first.
#
# CLAUDE.md: nothing from RRRobot is inherited without a re-test here, and this
# box is native Linux with a working NVML, so the fallback may not fire at all.
# UNSET by default -- try without it first, record what the profiler does, and
# only then pin. Set KV_BYTES to a byte count to add it to BOTH stages as
# `engine_extras.kv_cache_memory_bytes` (vllm_omni/worker/base.py:110 short-
# circuits the profiler on it; `--kv-cache-memory-bytes` is also a plain vLLM
# 0.28.0 flag, verified with `vllm serve --help=all`).
KV_BYTES="${KV_BYTES:-}"

# Context length for BOTH stages. The packaged recipe uses 16384 (and, because
# enable_chunked_prefill is false, vLLM requires max_num_batched_tokens to
# match it). 16384 tokens of Fish KV is 2.25 GiB, which is most of what stage 0
# has left after its 10.86 GiB of weights.
#
# MAX_MODEL_LEN shrinks both, and it is not a tuning experiment: the SAME
# packaged file already ships a smaller-context variant of this recipe for
# another platform (`platforms.xpu` uses 2048), and RRRobot runs Fish at 4096
# for exactly this reason -- "short TTS clauses; smaller ctx also shrinks the
# profiling activation" (cortex/engines/fish-s2/run-fish-s2.sh:36). The robot's
# spoken clauses are tens of tokens; 16384 buys nothing here and costs the
# memory that stage 1 needs to exist.
#
# Unset by default so a run with GPU_MEM_UTIL alone is the packaged recipe.
MAX_MODEL_LEN="${MAX_MODEL_LEN:-}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOGDIR="$REPO_ROOT/bench/06/logs"
LOG="${LOG:-$LOGDIR/fish-fp16-gmu${GPU_MEM_UTIL}.log}"
mkdir -p "$LOGDIR"

# --- the deploy config ------------------------------------------------------
# vLLM-Omni's per-stage knobs are NOT command-line flags; they come from a
# deploy YAML, selected by `--deploy-config` (an OrchestratorArgs field,
# vllm_omni/engine/arg_utils.py:516). Without one, vllm-omni resolves
# vllm_omni/deploy/<model_type>.yaml -- for s2-pro that is
# fish_qwen3_omni.yaml, which asks for 0.6 + 0.1 = 0.70 of the device and
# cannot start here.
#
# fish_qwen3_omni.gx10.yaml is that file with the two gpu_memory_utilization
# values changed and nothing else. We render a copy with GPU_MEM_UTIL (and
# KV_BYTES, if set) substituted, into the log directory, so the exact config
# every run used is on disk beside its log.
DEPLOY_SRC="${DEPLOY_SRC:-$HERE/fish_qwen3_omni.gx10-fp16.yaml}"
DEPLOY="${DEPLOY:-$LOGDIR/fish-fp16-deploy-gmu${GPU_MEM_UTIL}${MAX_MODEL_LEN:+-ctx${MAX_MODEL_LEN}}${KV_BYTES:+-kv${KV_BYTES}}.yaml}"

render_deploy() {
  # 11:4 split, printed to 4 dp so the yaml stays readable.
  local s0 s1
  s0="$(awk -v u="$GPU_MEM_UTIL" 'BEGIN{printf "%.4f", u*11.0/15.0}')"
  s1="$(awk -v u="$GPU_MEM_UTIL" 'BEGIN{printf "%.4f", u*4.0/15.0}')"
  awk -v s0="$s0" -v s1="$s1" -v kv="$KV_BYTES" -v mml="$MAX_MODEL_LEN" '
    /^  - stage_id: 0$/ { stage=0 }
    /^  - stage_id: 1$/ { stage=1 }
    /^    gpu_memory_utilization:/ {
      printf "    gpu_memory_utilization: %s        # rendered by serve.sh\n",
             (stage==0 ? s0 : s1)
      if (kv != "") {
        print  "    engine_extras:"
        printf "      kv_cache_memory_bytes: %s\n", kv
      }
      next
    }
    mml != "" && /^    max_model_len:/        { printf "    max_model_len: %s\n", mml; next }
    mml != "" && /^    max_num_batched_tokens:/ { printf "    max_num_batched_tokens: %s\n", mml; next }
    { print }
  ' "$DEPLOY_SRC" > "$DEPLOY"
  echo "deploy   : $DEPLOY  (stage0 $s0 + stage1 $s1 = $GPU_MEM_UTIL${MAX_MODEL_LEN:+, ctx $MAX_MODEL_LEN}${KV_BYTES:+, kv pinned to $KV_BYTES B})"
}

ARGS=(
  serve "$MODEL"
  --omni
  --revision "$REVISION"
  --host "$HOST"
  --port "$PORT"
  --deploy-config "$DEPLOY"
  --trust-remote-code
)

banner() {
  {
    echo "=============================================================="
    echo "task 06 part A  fish s2-pro on vLLM-Omni, fp16-codec extra: block"
    echo "when     : $(date -Is)"
    echo "host     : $(hostname)  kernel $(uname -r)"
    echo "driver   : $(nvidia-smi --query-gpu=driver_version,name,compute_cap --format=csv,noheader 2>/dev/null || echo '?')"
    echo "venv     : $VENV"
    echo "versions : $("$VENV/bin/python" -c 'import vllm_omni,vllm,torch;print("vllm-omni",vllm_omni.__version__,"vllm",vllm.__version__,"torch",torch.__version__)' 2>/dev/null | tail -1)"
    echo "model    : $MODEL @ $REVISION"
    echo "endpoint : http://$HOST:$PORT/v1/audio/speech"
    echo "gmu      : $GPU_MEM_UTIL total across 2 stages${KV_BYTES:+  kv_cache_memory_bytes=$KV_BYTES}"
    echo "free     : $(grep MemFree /proc/meminfo)"
    echo "--------------------------------------------------------------"
  } >> "$LOG"
}

# FlashInfer JIT-builds sm120-family kernels at first profile run and shells out
# to `ninja`/`nvcc` by bare name, so the venv bin MUST be on PATH -- the same
# failure task 01 recorded (bench/01/vllm/ladder.md step 1 attempt 3).
export PATH="$VENV/bin:/usr/local/cuda/bin:$PATH"

render_deploy
banner

if [ "$DRY_RUN" = "1" ]; then
  { printf 'COMMAND: '; printf '%q ' "$VENV/bin/vllm-omni" "${ARGS[@]}"; echo; } | tee -a "$LOG"
  echo "--- rendered deploy config ---"; cat "$DEPLOY"
  exit 0
fi

[ -x "$VENV/bin/vllm-omni" ] || { echo "no vllm-omni in $VENV" >&2; exit 3; }

if [ "$DETACH" = "1" ]; then
  DETACH=0 setsid nohup "$0" >> "$LOG" 2>&1 &
  echo "detached: pgid $! -> $LOG"
  exit 0
fi

{ printf 'COMMAND: '; printf '%q ' "$VENV/bin/vllm-omni" "${ARGS[@]}"; echo; } | tee -a "$LOG"
exec "$VENV/bin/vllm-omni" "${ARGS[@]}" >> "$LOG" 2>&1
