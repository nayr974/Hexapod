#!/usr/bin/env bash
# Task 05 Part C, PICK A: CosyVoice 3 on vLLM-Omni, gx10-1 (GB10, sm_121, arm64).
#
#   ./serve.sh                          # serve on :8011, foreground
#   DETACH=1 ./serve.sh                 # background, log only, prints the pgid
#   DRY_RUN=1 ./serve.sh                # print the command and the rendered
#                                       # deploy config, start nothing
#   GPU_MEM_UTIL=0.12 ./serve.sh        # total device fraction, BOTH stages
#   FA3=1 ./serve.sh                    # do NOT set DIFFUSION_ATTENTION_BACKEND
#                                       # -- the deliberate no-override run
#   DIFF_ATTN=FLASH_ATTN ./serve.sh     # another DiffusionAttentionBackendEnum name
#   MAX_NUM_SEQS=4 ./serve.sh           # per-stage batch (packaged 8; see below)
#   CODEC_CHUNK_FRAMES=15 ./serve.sh    # steady-state streaming chunk
#   PORT=8011 LOG=bench/05/logs/x.log ./serve.sh
#
# Style and variable names follow bench/01/vllm/serve.sh (task 01 Part D) and
# bench/05/engines/fish_omni/serve.sh (the baseline on the same runtime).
#
# ---------------------------------------------------------------------------
# What this serves
#
# CosyVoice 3 (Fun-CosyVoice3-0.5B-2512) is a TWO-stage pipeline on vLLM-Omni:
#
#   stage 0  cosyvoice3_talker    text (+ cloned prompt) -> speech tokens
#                                 a 0.5B Qwen-family AR LM, 24 layers, dim 896
#   stage 1  cosyvoice3_code2wav  speech tokens -> 24 kHz waveform
#                                 a flow-matching DiT + HiFT vocoder
#
# and each stage's gpu_memory_utilization is a fraction of the WHOLE device.
# They add up. See cosyvoice3.gx10.yaml.
#
# vllm-omni 0.28.0 ships CosyVoice 3 natively -- nothing from the upstream
# FunAudioLLM/CosyVoice repo is installed, which is the whole reason this
# candidate is cheap on arm64 (that repo hard-pins torch==2.3.1 and pulls
# pynini, which has no aarch64 wheel at all):
#   vllm_omni/model_executor/models/cosyvoice3/          (talker + code2wav)
#   vllm_omni/diffusion/models/cosyvoice3_audio/         (the flow-matching DiT)
#   vllm_omni/entrypoints/openai/tts_adapters/cosyvoice3.py
#   vllm_omni/transformers_utils/configs/cosyvoice3.py   (the config; the HF
#                                                         repo's config.json is
#                                                         literally "{}")
#   vllm_omni/deploy/cosyvoice3.yaml                     (the recipe)
#
# The model repo carries NO config.json worth the name (2 bytes, "{}"), so
# vllm-omni resolves the pipeline from the model BASENAME:
# entrypoints/utils.py:212 `_try_resolve_omni_model_type` substring-matches
# deploy/*.yaml stems against "Fun-CosyVoice3-0.5B-2512" and picks
# `cosyvoice3`. No --hf-overrides is needed; --trust-remote-code is set in the
# stage config already (cosyvoice3.yaml:46,67) and is passed here too.
#
# ---------------------------------------------------------------------------
# THE fa3-fwd / sm_121 HAZARD -- predicted, tested, and it DID NOT FIRE
#
# vllm-omni 0.28.0 hard-depends on fa3-fwd==0.0.3. Its shipped aarch64
# extension (site-packages/fa3_fwd/_C.abi3.so) contains SASS for sm_80 and
# sm_90a ONLY and NO PTX at all -- so there is not even a JIT fallback. GB10
# is sm_121. Any call into fa3_fwd on this box fails at kernel launch with
# "no kernel image is available for execution on the device". That is the same
# failure class that stopped SGLang-Omni on the workstation
# (RRRobot cortex/engines/BUILD-tts.md:18).
#
# It is confined to the DIFFUSION attention path
# (vllm_omni/diffusion/attention/backends/utils/fa.py:78 and the ring kernels),
# which is exactly where CosyVoice 3's stage 1 lives:
# diffusion/models/cosyvoice3_audio/cosyvoice3_dit.py:18 imports
# `Attention as DiffusionAttention`. The baseline (Fish s2-pro, slow_ar + DAC)
# does not touch it; this engine does.
#
# fa.py:60-73 already tries to avoid it -- on Blackwell it prefers the CuTe
# FA4 package -- but FA4 comes from the optional [fa4] extra
# (flash-attn-4[cu13]==4.0.0b18) which is NOT installed, so the import falls
# through to the Hopper-only wheel the comment warns about.
#
# The escape hatch is in-tree and documented: diffusion/data.py:1984 reads
# DIFFUSION_ATTENTION_BACKEND and, when it is not "auto", forces
# AttentionSpec(backend=<value>); "sdpa" is
# DiffusionAttentionBackendEnum.TORCH_SDPA
# (diffusion/attention/backends/registry.py:59). Setting it is inside the
# brief's "documented standard CUDA configuration" and is not tuning.
#
# MEASURED, 2026-09-05, and the prediction did NOT come true. Booted with the
# variable unset, stage 1 logs:
#
#   INFO [platform.py:221] Defaulting to diffusion attention backend CUDNN_ATTN
#                          (Blackwell sm_121, cuDNN 92000)
#   INFO [selector.py:89]  Resolved diffusion attention backend 'CUDNN_ATTN'
#                          for role='self' via platform default
#
# and it synthesises correctly. There is a PLATFORM DEFAULT SELECTOR ahead of
# the fa.py FA4-then-FA3 fallback, and on sm_121 with cuDNN 9.20 it returns
# cuDNN attention; fa3_fwd is installed and simply never called.
#
# Worse for the hatch: setting the variable changes NOTHING on this pipeline.
# It is read only by build_attention_config() (diffusion/data.py:1984), which
# OmniDiffusionConfig.__post_init__ calls; the CosyVoice 3 TTS stage never
# constructs one, so the platform default wins with or without it. Booting
# with DIFFUSION_ATTENTION_BACKEND=sdpa resolved CUDNN_ATTN again, verbatim.
# And `sdpa` is not even the enum spelling -- it is
# DiffusionAttentionBackendEnum.TORCH_SDPA, which is what vllm-omni's own
# error messages tell users to set (backends/cudnn_attn.py:133,
# backends/flash_attn.py:394).
#
# It is still set BY DEFAULT here, to TORCH_SDPA: it is the documented in-tree
# switch, it costs nothing, and it makes the run reproducible on a box whose
# cuDNN might not be 9.20. FA3=1 unsets it. Neither changes the backend for
# this engine today; both are recorded in BUILD.md sec 5.
#
# Every RTF from this engine is labelled with the backend that was RESOLVED
# (CUDNN_ATTN), not with the value of this variable.
#
# ---------------------------------------------------------------------------
# The endpoint
#
# OpenAI-compatible POST /v1/audio/speech (vllm_omni/entrypoints/openai/
# api_server.py:1336), plus POST /v1/audio/voices for uploading a cloning
# reference and a websocket /v1/audio/speech/stream.
#
# CosyVoice 3 has NO built-in speaker. tts_adapters/cosyvoice3.py:22-40
# rejects a request without `ref_audio` ("CosyVoice3 requires 'ref_audio'")
# and without `ref_text` ("CosyVoice3 requires 'ref_text'").
#
# EMOTION IS NOT THE `instructions` FIELD. CosyVoice3Adapter.build() passes
# only `request.input` and `request.ref_text`; `instructions` is never read
# (serving_speech.py:2718-2757). The native instruct2 mechanism survives
# through `ref_text`: serving_speech.py:2738 skips its
# "You are a helpful assistant.<|endofprompt|>" wrapper when the caller's
# ref_text ALREADY contains "<|endofprompt|>", and the prompt-text tokens are
# concatenated in front of the target text (cosyvoice3.py:285).
#
# ref_text = "<instruct><|endofprompt|>" is upstream inference_instruct2's
# literal shape, but it TRUNCATES here: upstream also deletes
# llm_prompt_speech_token on that path and vllm-omni does not, so the prompt
# text stops describing the prompt speech and the utterance ends early (1.3-1.7 s
# where zero-shot gives 5.4-5.6 s -- measured, BUILD.md sec 7). The adapter
# therefore sends "<instruct><|endofprompt|><reference transcript>" by default.
# Inline native markers ([laughter],
# [breath], [sigh], <strong>...</strong>, ...) go in `input`; the full list is
# model_executor/models/cosyvoice3/tokenizer.py:53-100 and the config sets
# allowed_special = "all". bench/05/adapters/cosyvoice.py owns the mapping.
#
# ---------------------------------------------------------------------------
set -euo pipefail

DETACH="${DETACH:-0}"
DRY_RUN="${DRY_RUN:-0}"
FA3="${FA3:-0}"

# --- model (ungated, no HF token needed; revision pinned) -------------------
# FunAudioLLM/Fun-CosyVoice3-0.5B-2512: 9,747,516,745 B across 14 entries,
# apache-2.0 (HF cardData; the repo ships no LICENSE file). Two talkers are
# shipped -- llm.pt and llm.rl.pt, ~2.02 GB each -- plus flow.pt (1.33 GB), an
# fp32 ONNX flow estimator (1.33 GB), two copies of the 969 MB speech
# tokeniser, hift.pt (83 MB), campplus.onnx (28 MB) and the 988 MB
# CosyVoice-BlankEN/ Qwen text tokeniser + embedding. See BUILD.md for hashes.
MODEL="${MODEL:-FunAudioLLM/Fun-CosyVoice3-0.5B-2512}"
REVISION="${REVISION:-29e01c4e8d000f4bcd70751be16fa94bf3d85a18}"

# --- runtime ----------------------------------------------------------------
PORT="${PORT:-8011}"
HOST="${HOST:-127.0.0.1}"
VENV="${VENV:-/home/ryan/venvs/cosyvoice}"

# --- memory -----------------------------------------------------------------
# TOTAL device fraction across both stages. GB10 is a unified-memory part: the
# 121.63 GiB "GPU memory" is host memory, Tier A and Tier B already hold most
# of it, and vLLM refuses to start when the requested fraction exceeds what is
# FREE at that instant. The packaged config asks for 0.4 + 0.2 = 0.6 and
# assumes it owns the device. 0.10 (= 12.16 GiB) is the starting point the
# brief names; raise it only with the free memory recorded beside the change.
GPU_MEM_UTIL="${GPU_MEM_UTIL:-0.10}"

# The packaged file's own remedy for a GPU slower than an H100 (see the
# comment block reproduced in cosyvoice3.gx10.yaml): lower max_num_seqs to 4
# and/or lower codec_chunk_frames, BEFORE touching connector_get_sleep_s.
MAX_NUM_SEQS="${MAX_NUM_SEQS:-4}"
CODEC_CHUNK_FRAMES="${CODEC_CHUNK_FRAMES:-15}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOGDIR="$REPO_ROOT/bench/05/logs"
LOG="${LOG:-$LOGDIR/cosyvoice-gmu${GPU_MEM_UTIL}$([ "$FA3" = "1" ] && echo '-fa3' || echo '-sdpa').log}"
mkdir -p "$LOGDIR"

# --- the deploy config ------------------------------------------------------
# vLLM-Omni's per-stage knobs are NOT command-line flags; they come from a
# deploy YAML selected by `--deploy-config`. Without one, vllm-omni resolves
# vllm_omni/deploy/cosyvoice3.yaml, which asks for 0.6 of the device and
# cannot start here.
#
# cosyvoice3.gx10.yaml is the packaged file with the memory, batch and chunk
# numbers changed and nothing else. We render a copy with the current values
# substituted into the log directory, so the exact config every run used is on
# disk beside its log.
DEPLOY_SRC="${DEPLOY_SRC:-$HERE/cosyvoice3.gx10.yaml}"
DEPLOY="${DEPLOY:-$LOGDIR/cosyvoice-deploy-gmu${GPU_MEM_UTIL}-seqs${MAX_NUM_SEQS}-ccf${CODEC_CHUNK_FRAMES}.yaml}"

render_deploy() {
  # 2:1 split, the packaged 0.4:0.2 ratio, printed to 4 dp.
  local s0 s1
  s0="$(awk -v u="$GPU_MEM_UTIL" 'BEGIN{printf "%.4f", u*2.0/3.0}')"
  s1="$(awk -v u="$GPU_MEM_UTIL" 'BEGIN{printf "%.4f", u*1.0/3.0}')"
  awk -v s0="$s0" -v s1="$s1" -v seqs="$MAX_NUM_SEQS" -v ccf="$CODEC_CHUNK_FRAMES" '
    /^  - stage_id: 0$/ { stage=0 }
    /^  - stage_id: 1$/ { stage=1 }
    /^      codec_chunk_frames:/ {
      printf "      codec_chunk_frames: %s        # rendered by serve.sh\n", ccf
      next
    }
    /^    max_num_seqs:/ {
      printf "    max_num_seqs: %s        # rendered by serve.sh\n", seqs
      next
    }
    /^    gpu_memory_utilization:/ {
      printf "    gpu_memory_utilization: %s        # rendered by serve.sh\n",
             (stage==0 ? s0 : s1)
      next
    }
    { print }
  ' "$DEPLOY_SRC" > "$DEPLOY"
  echo "deploy   : $DEPLOY  (stage0 $s0 + stage1 $s1 = $GPU_MEM_UTIL, max_num_seqs $MAX_NUM_SEQS, codec_chunk_frames $CODEC_CHUNK_FRAMES)"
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
    echo "task 05 part C  PICK A  CosyVoice 3 on vLLM-Omni"
    echo "when     : $(date -Is)"
    echo "host     : $(hostname)  kernel $(uname -r)"
    echo "driver   : $(nvidia-smi --query-gpu=driver_version,name,compute_cap --format=csv,noheader 2>/dev/null || echo '?')"
    echo "venv     : $VENV"
    echo "versions : $("$VENV/bin/python" -c 'import vllm_omni,vllm,torch;print("vllm-omni",vllm_omni.__version__,"vllm",vllm.__version__,"torch",torch.__version__)' 2>/dev/null | tail -1)"
    echo "model    : $MODEL @ $REVISION"
    echo "endpoint : http://$HOST:$PORT/v1/audio/speech"
    echo "gmu      : $GPU_MEM_UTIL total across 2 stages  max_num_seqs=$MAX_NUM_SEQS  codec_chunk_frames=$CODEC_CHUNK_FRAMES"
    echo "diffattn : ${DIFFUSION_ATTENTION_BACKEND:-<unset - platform default>}  (the RESOLVED backend is in the stage-1 selector.py line below, and on sm_121 it is CUDNN_ATTN either way)"
    echo "free     : $(grep MemFree /proc/meminfo)"
    echo "--------------------------------------------------------------"
  } >> "$LOG"
}

# FlashInfer JIT-builds sm120-family kernels at first profile run and shells out
# to `ninja`/`nvcc` by bare name, so the venv bin MUST be on PATH -- the same
# failure task 01 recorded (bench/01/vllm/ladder.md step 1 attempt 3).
export PATH="$VENV/bin:/usr/local/cuda/bin:$PATH"

# The hazard guard. ON by default; FA3=1 removes it for the one deliberate
# failure run. See the long comment above.
if [ "$FA3" = "1" ]; then
  unset DIFFUSION_ATTENTION_BACKEND
else
  export DIFFUSION_ATTENTION_BACKEND="${DIFF_ATTN:-${DIFFUSION_ATTENTION_BACKEND:-TORCH_SDPA}}"
fi

render_deploy
banner

if [ "$DRY_RUN" = "1" ]; then
  { printf 'COMMAND: '
    printf 'DIFFUSION_ATTENTION_BACKEND=%q ' "${DIFFUSION_ATTENTION_BACKEND:-<unset>}"
    printf '%q ' "$VENV/bin/vllm-omni" "${ARGS[@]}"; echo; } | tee -a "$LOG"
  echo "--- rendered deploy config ---"; cat "$DEPLOY"
  exit 0
fi

[ -x "$VENV/bin/vllm-omni" ] || { echo "no vllm-omni in $VENV" >&2; exit 3; }

if [ "$DETACH" = "1" ]; then
  DETACH=0 setsid nohup "$0" >> "$LOG" 2>&1 &
  echo "detached: pgid $! -> $LOG"
  exit 0
fi

{ printf 'COMMAND: '
  printf 'DIFFUSION_ATTENTION_BACKEND=%q ' "${DIFFUSION_ATTENTION_BACKEND:-<unset>}"
  printf '%q ' "$VENV/bin/vllm-omni" "${ARGS[@]}"; echo; } | tee -a "$LOG"
exec "$VENV/bin/vllm-omni" "${ARGS[@]}" >> "$LOG" 2>&1
