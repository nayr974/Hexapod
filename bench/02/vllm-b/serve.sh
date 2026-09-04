#!/usr/bin/env bash
# Task 02 Part B: Tier B vLLM launch ladder / final launcher for gx10-1 (GB10, sm_121).
#
#   STEP=1..7 ./serve.sh            # ladder step N, flags CUMULATIVE (1..N)
#   ./serve.sh                      # STEP defaults to 7 = the final configuration
#   DETACH=1 ./serve.sh             # background, log only, prints the pgid
#   DRY_RUN=1 STEP=7 ./serve.sh     # print the command, run nothing
#   GPU_MEM_UTIL=0.20 STEP=1 ./serve.sh
#
# Same shape as bench/01/vllm/serve.sh (task 01 Part D), same variables, same
# venv, same engine (vLLM 0.28.0). Differences from Tier A's copy, all deliberate:
#
#   * port 8004 and --served-model-name tier-b        (REWRITE-PLAN.md section 3)
#   * --max-model-len 16384 --max-num-seqs 8          (task 02 brief, Part B)
#   * GPU_MEM_UTIL starts at 0.15, not 0.70: Tier A holds ~60.8 GiB and vLLM
#     checks the fraction against the 121.63 GiB TOTAL, not against what is free.
#   * no RUNTIME=docker branch. Task 01's is untested documentation and Part G of
#     this brief owns the container question; a second untested path would not help.
#   * no --speculative-config, no --kv-cache-dtype fp8. Neither is in Part B's
#     ladder. The MTP head exists in this checkpoint (scoping.md 1.4) if wanted.
#
# Results, per-step evidence and every failure: ladder.md in this directory.
# What was chosen and why, before anything was downloaded: scoping.md.

set -euo pipefail

STEP="${STEP:-7}"
DETACH="${DETACH:-0}"
DRY_RUN="${DRY_RUN:-0}"

# --- model (scoping.md section 0/1.3; revision pinned, ungated, no HF token) ---
# BF16 from the model authors. Neither Qwen nor unsloth publishes an NVFP4 or FP8
# build at this size (scoping.md 1.3), and the brief allows BF16 at ~8 GB.
MODEL="${MODEL:-Qwen/Qwen3.5-4B}"
REVISION="${REVISION:-851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a}"
SERVED="${SERVED:-tier-b}"

# --- runtime ------------------------------------------------------------------
PORT="${PORT:-8004}"
HOST="${HOST:-127.0.0.1}"
VENV="${VENV:-/home/ryan/venvs/vllm}"     # uv venv, python 3.12.14, vllm==0.28.0
                                          # shared with Tier A: same architecture
                                          # class, same engine, no second venv needed.

# --gpu-memory-utilization is a fraction of the 121.63 GiB TOTAL on this
# unified-memory part, and vLLM refuses to start if free < fraction x total.
# With Tier A at 0.50 (60.81 GiB desired, ~25.6 GiB actually consumed) Part A
# left 50 GiB available, so the usable ceiling here is roughly 0.40.
# 0.15 = 18.24 GiB: 9.32 GB of BF16 weights plus a KV pool comfortably larger
# than the 8 x 16384 = 131,072 tokens --max-num-seqs 8 --max-model-len 16384 needs.
# ladder.md records the number that actually worked.
GPU_MEM_UTIL="${GPU_MEM_UTIL:-0.15}"

# Named by the model card's own vLLM block (scoping.md 1.6) and by the vLLM
# recipe: the Qwen3.5 chat template opens every assistant turn with <think>, so
# without the parser the whole reasoning block lands in message.content.
REASONING_PARSER="${REASONING_PARSER:-qwen3}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
LOGDIR="$REPO_ROOT/bench/02/logs"
LOG="${LOG:-$LOGDIR/vllm-b-step${STEP}.log}"
mkdir -p "$LOGDIR"

case "$STEP" in 1|2|3|4|5|6|7) ;; *) echo "STEP must be 1..7 (got '$STEP')" >&2; exit 2;; esac

BASE=(
  --host "$HOST"
  --port "$PORT"
  --served-model-name "$SERVED"
  --revision "$REVISION"
  --tensor-parallel-size 1
  # Same reason as task 01: usage.prompt_tokens_details.cached_tokens is null
  # without it in vLLM 0.28.0, and step 2's prefix-cache evidence is that field.
  # Frontend-only, no engine cost.
  --enable-prompt-tokens-details
)
[ -n "$GPU_MEM_UTIL" ]     && BASE+=( --gpu-memory-utilization "$GPU_MEM_UTIL" )
[ -n "$REASONING_PARSER" ] && BASE+=( --reasoning-parser "$REASONING_PARSER" )

# The ladder follows the brief's Part B list exactly. Steps 5 and 6 are
# VERIFICATIONS, not flags: the JSON verdict and the floor-classifier latency are
# properties of the step-4 server. They are kept as empty steps so that STEP=N
# here means the same N the brief and ladder.md use.
# Every flag below verified present in vllm 0.28.0 on this box with
# `vllm serve --help=<flag>`, 2026-09-04.
step_flags() {
  case "$1" in
    1) printf '%s\0' --max-model-len 16384 --max-num-seqs 8 ;;
    2) printf '%s\0' --enable-prefix-caching ;;
    3) printf '%s\0' --scheduling-policy priority ;;
    4) printf '%s\0' --limit-mm-per-prompt '{"image":4}' ;;
    5) ;;   # JSON verdict: verification only, no flag (see ladder.md step 5)
    6) ;;   # floor-classifier idle latency: verification only, no flag
    7) printf '%s\0' --enable-auto-tool-choice --tool-call-parser qwen3_coder ;;
  esac
}

ARGS=("${BASE[@]}")
for s in $(seq 1 "$STEP"); do
  while IFS= read -r -d '' f; do ARGS+=("$f"); done < <(step_flags "$s")
done

# VLLM_USE_DEEP_GEMM is deliberately NOT set: task 01 proved it unnecessary for
# qwen3_5_text on this box (bench/01/vllm/ladder.md, "DeepGEMM").
ENVS=()
[ -n "${VLLM_USE_DEEP_GEMM:-}" ] && ENVS+=( "VLLM_USE_DEEP_GEMM=$VLLM_USE_DEEP_GEMM" )

banner() {
  {
    echo "=============================================================="
    echo "task 02 part B  step $STEP  (Tier B)"
    echo "when     : $(date -Is)"
    echo "host     : $(hostname)  kernel $(uname -r)"
    echo "driver   : $(nvidia-smi --query-gpu=driver_version,name,compute_cap --format=csv,noheader 2>/dev/null || echo '?')"
    echo "model    : $MODEL @ $REVISION"
    echo "endpoint : http://$HOST:$PORT   served-model-name: $SERVED"
    echo "free -h  : $(free -h | awk '/^Mem:/{print "total "$2"  used "$3"  avail "$7}')"
    [ ${#ENVS[@]} -gt 0 ] && echo "env      : ${ENVS[*]}"
    echo "--------------------------------------------------------------"
  } >> "$LOG"
}

run_native() {
  [ -x "$VENV/bin/vllm" ] || { echo "no vllm in $VENV (see bench/01/vllm/scoping.md 2.3)" >&2; exit 3; }
  # $VENV/bin MUST be on PATH: FlashInfer's JIT shells out to `ninja` and `nvcc`
  # by bare name, and ninja lives in the venv's bin. Task 01 failure 3.
  # A BF16 model should not trigger the NVFP4 CUTLASS build, but the cost of
  # keeping this is zero and the cost of rediscovering it is 5 minutes.
  export PATH="$VENV/bin:/usr/local/cuda/bin:$PATH"
  local nargs=( "$VENV/bin/vllm" serve "$MODEL" "${ARGS[@]}" )
  { printf 'COMMAND: '; [ ${#ENVS[@]} -gt 0 ] && printf 'env %s ' "${ENVS[*]}"; printf '%q ' "${nargs[@]}"; echo; } | tee -a "$LOG"
  [ "$DRY_RUN" = "1" ] && return 0
  if [ ${#ENVS[@]} -gt 0 ]; then exec env "${ENVS[@]}" "${nargs[@]}" >> "$LOG" 2>&1
  else exec "${nargs[@]}" >> "$LOG" 2>&1; fi
}

banner
if [ "$DETACH" = "1" ] && [ "$DRY_RUN" != "1" ]; then
  DETACH=0 setsid nohup "$0" >> "$LOG" 2>&1 &
  echo "detached: pgid $! -> $LOG"
  echo "the real server PID is the '(APIServer pid=N)' line in that log; record it."
  exit 0
fi
run_native
