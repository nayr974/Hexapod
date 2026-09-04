#!/usr/bin/env bash
# Task 01 Part D: Tier A vLLM launch ladder / final launcher for gx10-1 (GB10, sm_121).
#
#   STEP=1..7 ./serve.sh            # ladder step N, flags CUMULATIVE (1..N)
#   ./serve.sh                      # STEP defaults to 7 = the final configuration
#   DETACH=1 ./serve.sh             # background, log only, prints the PID
#   DRY_RUN=1 STEP=7 ./serve.sh     # print the command, run nothing
#
# RUNTIME=native is the default and the only path exercised on this box: Docker is
# unavailable here (ryan is not in the docker group and has no sudo). RUNTIME=docker
# is kept from the scoping note as documentation and is UNTESTED on gx10-1.
#
# Results, per-step evidence and every failure: ladder.md in this directory.

set -euo pipefail

STEP="${STEP:-7}"
RUNTIME="${RUNTIME:-native}"              # native | docker(UNTESTED here)
DETACH="${DETACH:-0}"
DRY_RUN="${DRY_RUN:-0}"

# --- model (scoping.md section 1; revision pinned, ungated, no HF token) -----
MODEL="${MODEL:-unsloth/Qwen3.8-27B-NVFP4}"
REVISION="${REVISION:-57926baca9a82b4d6906b43f2750d55315f5b10f}"
SERVED="${SERVED:-tier-a}"

# --- runtime ----------------------------------------------------------------
PORT="${PORT:-8000}"
HOST="${HOST:-127.0.0.1}"
VENV="${VENV:-/home/ryan/venvs/vllm}"     # uv venv, python 3.12, vllm==0.28.0
IMAGE="${IMAGE:-nvcr.io/nvidia/vllm:26.08-py3}"
HF_HOME_DIR="${HF_HOME_DIR:-$HOME/.cache/huggingface}"

# --gpu-memory-utilization CANNOT be left at the vLLM 0.28.0 default (0.92) on this
# box. Recorded failure, ladder.md step 1 attempt 2:
#   ValueError: Free memory on device cuda:0 (111.55/121.63 GiB) on startup is less
#   than desired GPU memory utilization (0.92, 111.9 GiB).
# GB10 is a unified-memory part: "GPU memory" is host memory, and ~10 GiB of the
# 121.63 GiB is always already in use, so any fraction above ~0.90 fails on arrival.
# 0.70 = 85.1 GiB: 23.4 GiB of weights + a KV pool far larger than 8 x 65536 tokens
# needs, leaving ~36 GiB for the host.
GPU_MEM_UTIL="${GPU_MEM_UTIL:-0.70}"

# The Qwen3.8 chat template opens every assistant turn with <think>; without the
# parser the whole reasoning block lands in message.content (scoping.md 1.6).
REASONING_PARSER="${REASONING_PARSER:-qwen3}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
LOGDIR="$REPO_ROOT/bench/01/logs"
LOG="${LOG:-$LOGDIR/vllm-step${STEP}.log}"
mkdir -p "$LOGDIR"

case "$STEP" in 1|2|3|4|5|6|7) ;; *) echo "STEP must be 1..7 (got '$STEP')" >&2; exit 2;; esac

BASE=(
  --host "$HOST"
  --port "$PORT"
  --served-model-name "$SERVED"
  --revision "$REVISION"
  --tensor-parallel-size 1
  # Not in the Part D list. Added because it is the only way to get
  # usage.prompt_tokens_details.cached_tokens, which the brief asks for as the
  # step-2 prefix-cache evidence; it defaults to False in vLLM 0.28.0 and the
  # field comes back null without it. Frontend-only, no engine cost.
  --enable-prompt-tokens-details
)
[ -n "$GPU_MEM_UTIL" ]     && BASE+=( --gpu-memory-utilization "$GPU_MEM_UTIL" )
[ -n "$REASONING_PARSER" ] && BASE+=( --reasoning-parser "$REASONING_PARSER" )

# Every flag below verified present in vllm 0.28.0 with `vllm serve --help=<flag>`
# on this box, 2026-09-04.
step_flags() {
  case "$1" in
    1) printf '%s\0' --max-model-len 65536 --max-num-seqs 8 ;;
    2) printf '%s\0' --enable-prefix-caching ;;
    3) printf '%s\0' --scheduling-policy priority ;;
    4) printf '%s\0' --speculative-config '{"method":"mtp","num_speculative_tokens":3}' ;;
    5) printf '%s\0' --kv-cache-dtype fp8 ;;
    6) printf '%s\0' --enable-auto-tool-choice --tool-call-parser qwen3_coder ;;
    7) printf '%s\0' --limit-mm-per-prompt '{"image":4}' ;;
  esac
}

ARGS=("${BASE[@]}")
for s in $(seq 1 "$STEP"); do
  while IFS= read -r -d '' f; do ARGS+=("$f"); done < <(step_flags "$s")
done

# VLLM_USE_DEEP_GEMM is deliberately NOT set: nothing failed without it (ladder.md).
ENVS=()
[ -n "${VLLM_USE_DEEP_GEMM:-}" ] && ENVS+=( "VLLM_USE_DEEP_GEMM=$VLLM_USE_DEEP_GEMM" )

banner() {
  {
    echo "=============================================================="
    echo "task 01 part D  step $STEP  runtime=$RUNTIME"
    echo "when     : $(date -Is)"
    echo "host     : $(hostname)  kernel $(uname -r)"
    echo "driver   : $(nvidia-smi --query-gpu=driver_version,name,compute_cap --format=csv,noheader 2>/dev/null || echo '?')"
    echo "model    : $MODEL @ $REVISION"
    echo "endpoint : http://$HOST:$PORT   served-model-name: $SERVED"
    [ ${#ENVS[@]} -gt 0 ] && echo "env      : ${ENVS[*]}"
    echo "--------------------------------------------------------------"
  } >> "$LOG"
}

run_native() {
  [ -x "$VENV/bin/vllm" ] || { echo "no vllm in $VENV (see scoping.md 2.3 bootstrap)" >&2; exit 3; }
  # FlashInfer JIT-builds the sm120-family CUTLASS NVFP4 GEMM at first profile run and
  # shells out to `ninja` and `nvcc` by bare name. `ninja` ships in the venv's bin, so
  # the venv bin MUST be on PATH; calling $VENV/bin/vllm alone is not enough.
  # Recorded failure, ladder.md step 1 attempt 3:
  #   FileNotFoundError: [Errno 2] No such file or directory: 'ninja'
  #   ... in gen_gemm_sm120_module_cutlass_fp4().build_and_load()
  export PATH="$VENV/bin:/usr/local/cuda/bin:$PATH"
  local nargs=( "$VENV/bin/vllm" serve "$MODEL" "${ARGS[@]}" )
  { printf 'COMMAND: '; [ ${#ENVS[@]} -gt 0 ] && printf 'env %s ' "${ENVS[*]}"; printf '%q ' "${nargs[@]}"; echo; } | tee -a "$LOG"
  [ "$DRY_RUN" = "1" ] && return 0
  if [ ${#ENVS[@]} -gt 0 ]; then exec env "${ENVS[@]}" "${nargs[@]}" >> "$LOG" 2>&1
  else exec "${nargs[@]}" >> "$LOG" 2>&1; fi
}

# UNTESTED on gx10-1: Docker is not usable by this user here. Kept from scoping.md
# section 2.1 so the container cross-check can be done once the docker group is fixed.
run_docker() {
  local dargs=( docker run --rm --name "vllm-step${STEP}" --gpus all --ipc=host --shm-size=16g
                -p "${PORT}:${PORT}" -v "${HF_HOME_DIR}:/root/.cache/huggingface" )
  local e; for e in "${ENVS[@]:-}"; do [ -n "$e" ] && dargs+=( -e "$e" ); done
  dargs+=( "$IMAGE" vllm serve "$MODEL" "${ARGS[@]}" )
  printf '%q ' "${dargs[@]}" | tee -a "$LOG"; echo | tee -a "$LOG"
  [ "$DRY_RUN" = "1" ] && return 0
  exec "${dargs[@]}" >> "$LOG" 2>&1
}

banner
if [ "$DETACH" = "1" ] && [ "$DRY_RUN" != "1" ]; then
  DETACH=0 setsid nohup "$0" >> "$LOG" 2>&1 &
  echo "detached: pgid $! -> $LOG"
  exit 0
fi
case "$RUNTIME" in
  native) run_native ;;
  docker) run_docker ;;
  *) echo "RUNTIME must be native or docker (got '$RUNTIME')" >&2; exit 2 ;;
esac
