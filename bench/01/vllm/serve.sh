#!/usr/bin/env bash
# Task 01 Part D: Tier A vLLM launch ladder / final launcher for gx10-1 (GB10, sm_121).
#
#   STEP=1..8 ./serve.sh            # ladder step N, flags CUMULATIVE (1..N)
#   ./serve.sh                      # STEP defaults to 7 = task 01's final configuration
#   STEP=8 ./serve.sh               # + DFlash2 drafter = what task 02 Part E left running
#   DETACH=1 ./serve.sh             # background, log only, prints the PID
#   DRY_RUN=1 STEP=7 ./serve.sh     # print the command, run nothing
#   SPEC_CONFIG='{"method":"mtp","num_speculative_tokens":5}' ./serve.sh
#                                   # step 4's --speculative-config, overridden (task 02 Part E)
#   MAX_NUM_BATCHED_TOKENS=8192 ./serve.sh
#                                   # + --max-num-batched-tokens, EVERY step (task 03 Part C)
#   NO_SPEC=1 STEP=7 ./serve.sh     # step 4's --speculative-config DROPPED entirely,
#                                   # i.e. no speculative decoding (task 03 Part C, r8)
#
# RUNTIME=native is the default and is what every recorded measurement used.
# RUNTIME=docker was UNTESTED documentation from task 01 (ryan was not in the docker
# group then). Task 02 Part G put ryan in the group, found that Docker 29.2.1 reads
# the NVIDIA CDI spec natively, and EXERCISED the docker branch for the first time.
# Every change it needed is marked "Part G" below and recorded in
# bench/02/docker/cross-check.md.
#
#   RUNTIME=docker STEP=7 GPU_MEM_UTIL=0.50 DETACH=1 LOG=... ./serve.sh
#   DROP_FLAGS='--kv-cache-dtype' RUNTIME=docker ./serve.sh   # older engine inside
#
# NOTE: every docker command on gx10-1 must be run from a shell that has the
# docker group. Sessions that predate `usermod -aG docker ryan` do not, and must
# wrap the invocation: sg docker -c "RUNTIME=docker ... ./serve.sh".
#
# Results, per-step evidence and every failure: ladder.md in this directory.

set -euo pipefail

STEP="${STEP:-7}"
RUNTIME="${RUNTIME:-native}"              # native | docker (docker exercised in task 02 Part G)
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

# Task 02 Part E (num_speculative_tokens A/B and the DFlash2 trial) needs to vary
# step 4's --speculative-config without editing the ladder. SPEC_CONFIG overrides
# the JSON blob step 4 passes; unset it and step 4 is exactly what task 01 ran.
# Used only by step 4, so it has no effect at STEP<4.
# The default is kept in its own variable on purpose: an inline
#   "${SPEC_CONFIG:-{\"method\"...:3}}"
# is mis-parsed by bash -- the `}` that ends the JSON also ends the expansion,
# so the trailing `}` is appended literally and an override comes out as
# `...:5}}`, invalid JSON. Caught by DRY_RUN before any server was started.
SPEC_CONFIG_DEFAULT='{"method":"mtp","num_speculative_tokens":3}'

# --- step 8: DFlash2 drafter (task 02 Part E) --------------------------------
# Part E measured MTP widths 2/3/4/5 and DFlash2 with the forum's frozen battery
# (bench/02/battery/RUNS.md). On the prose mean -- the rule the brief set, since
# the robot's turns are prose -- DFlash2 and MTP n=2 TIE: 16.822 (3 runs) vs
# 16.833 (2 runs), 0.011 apart against a +/-0.13 noise floor. Both beat the incumbent
# n=3 (16.62) by ~0.2. The tie was broken on prose EN, where DFlash2 leads
# 18.37 vs 17.75 (+0.62); it LOSES prose DE 15.30 vs 15.90 (-0.60), both about
# 4x the noise floor, with prose FR a tie. DFlash2 buys English prose and sells
# German prose. IF HEXAPOD'S TURNS ARE GERMAN, REVERSE THIS: use STEP=7 with
# SPEC_CONFIG='{"method":"mtp","num_speculative_tokens":2}'.
#
# Beyond prose nothing is close, which is why the tie-break went this way:
# overall-excl-math 25.6-25.9 vs 18.6-19.6, code EN 39.9-40.2 vs 20.7-22.9,
# reasoning FR 42.6-43.2 vs 21.8-25.2.
#
# It is a step 8 rather than an edit to step 4 because the brief asked for the
# ladder to stay reproducible: STEP<=7 is EXACTLY what task 01 ran, byte for byte.
#
# Step 8 has no --speculative-config flag of its own. It REPLACES step 4's, by
# changing the default that step 4 substitutes -- two --speculative-config flags
# on one command line would leave the winner to argparse's last-wins rule, which
# is not something a ladder should depend on. An explicit SPEC_CONFIG in the
# environment still overrides both.
#
# Costs of step 8, measured, so the choice can be reversed knowingly:
#   - time to ready: 527 s the FIRST time (it torch.compiles the 3.6 GB draft head
#     into ~/.cache/vllm/torch_compile_cache/.../dflash_head), then 229 s, which is
#     the same as MTP's 228 s. Measured both, Part E. Not an ongoing cost.
#   - the drafter is text-only: "Draft model DFlash2Qwen3ForCausalLM does not
#     support external multimodal embeddings" -- image requests still serve, they
#     just get no speculation
#   - needs the draft repo on disk (3.6 GB, hf download, revision pinned below)
#   - QUALITY IS UNMEASURED HERE. tuned-recipes.md 5.10 records two thread users
#     reverting from DFlash2/DSpark to MTP on instruction-following grounds, and
#     both drafters diverging from the autoregressive ground truth on 10/10
#     prompts. Part E measured speed only. Revert with STEP=7 if that bites.
DFLASH2_REVISION="${DFLASH2_REVISION:-50307d4c4cde6860d4eee73e2547cd786fe8e8a4}"
if [ "$STEP" -ge 8 ]; then
  SPEC_CONFIG_DEFAULT='{"method":"dflash","model":"z-lab/Qwen3.8-27B-DFlash2","revision":"'"$DFLASH2_REVISION"'","num_speculative_tokens":7}'
fi

SPEC_CONFIG="${SPEC_CONFIG:-$SPEC_CONFIG_DEFAULT}"

# --- NO_SPEC (task 03 Part C, r8-no-spec) ------------------------------------
# NO_SPEC=1 drops step 4's --speculative-config ENTIRELY, so the engine runs with no
# speculative decoding at all. SPEC_CONFIG cannot express that: vLLM 0.28.0 has no
# "method":"none", and an empty value is a parse error.
#
#   NO_SPEC=1 STEP=7 ./serve.sh     # step 7 minus the speculator
#
# Why it exists: every speculative run in tasks 01-02 is also a run whose last
# complete attention block is never served from the prefix cache (task 01), and
# task 03 Part C needs the speculator's TTFT cost separated from its decode gain.
#
# Unset (0) by default, exactly like MAX_NUM_BATCHED_TOKENS below, so STEP 1..8 stay
# BYTE-IDENTICAL to task 01's ladder on a dry run -- verified in
# bench/03/logs/serve-dryrun-nospec/ against bench/03/logs/serve-dryrun-after/.
#
# It applies at STEP>=4 only (below that step 4 never fires) and it also suppresses
# step 8's DFlash2 config, since step 8's whole effect is the SPEC_CONFIG_DEFAULT
# swap above: NO_SPEC=1 STEP=8 is step 8 with no drafter, i.e. the same command line
# as NO_SPEC=1 STEP=7. DROP_FLAGS='--speculative-config' does the same thing
# subtractively; NO_SPEC is kept as the named knob because it reads at the call site
# and because DROP_FLAGS' look-ahead rule is a Part G mechanism for a foreign engine.
NO_SPEC="${NO_SPEC:-0}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
LOGDIR="$REPO_ROOT/bench/01/logs"
LOG="${LOG:-$LOGDIR/vllm-step${STEP}.log}"
mkdir -p "$LOGDIR"

case "$STEP" in 1|2|3|4|5|6|7|8) ;; *) echo "STEP must be 1..8 (got '$STEP')" >&2; exit 2;; esac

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
    4) [ "$NO_SPEC" = "1" ] || printf '%s\0' --speculative-config "$SPEC_CONFIG" ;;   # default = {"method":"mtp","num_speculative_tokens":3}; override with SPEC_CONFIG, remove with NO_SPEC=1
    5) printf '%s\0' --kv-cache-dtype fp8 ;;
    6) printf '%s\0' --enable-auto-tool-choice --tool-call-parser qwen3_coder ;;
    7) printf '%s\0' --limit-mm-per-prompt '{"image":4}' ;;
    # Step 8 adds no flag: its entire effect is the SPEC_CONFIG_DEFAULT swap above,
    # which step 4 then emits as the single --speculative-config. Listed here so
    # the ladder reads completely.
    8) : ;;
  esac
}

ARGS=("${BASE[@]}")
for s in $(seq 1 "$STEP"); do
  while IFS= read -r -d '' f; do ARGS+=("$f"); done < <(step_flags "$s")
done

# --- MAX_NUM_BATCHED_TOKENS (task 03 Part C) ---------------------------------
# Every speculative run in tasks 01 and 02 logged that max_num_scheduled_tokens was
# clamped to 2048 by the speculative config, with vLLM itself suggesting a larger
# --max-num-batched-tokens. Task 03 Part C A/Bs 8192 on top of the r6 configuration
# (r7-batched-8192) and records the KV pool change and the interactive TTFT delta:
#   MAX_NUM_BATCHED_TOKENS=8192 STEP=7 ./serve.sh
#
# Unset by default, exactly as SPEC_CONFIG is inert below STEP 4, so STEP 1..8 stay
# BYTE-IDENTICAL to task 01's ladder on a dry run. Verified both ways in
# bench/03/logs/serve-dryrun-before/ vs serve-dryrun-after/.
#
# It is deliberately NOT a ladder step: it applies to EVERY step, and to both the
# native and the docker branch, because it is a knob to be A/B'd on top of whatever
# step is being served, not a rung task 01 measured. Appended here, BEFORE the
# DROP_FLAGS filter, so an older engine that rejects it can have it dropped like any
# other flag, and so both run_native and run_docker pick it up from "${ARGS[@]}".
#
# The brace pitfall recorded for SPEC_CONFIG above does not bite here only because
# the value is a bare integer: `${MAX_NUM_BATCHED_TOKENS:-}` has no `}` inside the
# expansion. Never give this a default that contains one.
MAX_NUM_BATCHED_TOKENS="${MAX_NUM_BATCHED_TOKENS:-}"
[ -n "$MAX_NUM_BATCHED_TOKENS" ] && ARGS+=( --max-num-batched-tokens "$MAX_NUM_BATCHED_TOKENS" )

# --- DROP_FLAGS (task 02 Part G) ---------------------------------------------
# Space-separated list of long options to REMOVE from the assembled command line,
# together with the value that follows them if they take one. Empty by default, so
# it has no effect on any native run and the ladder stays byte-identical.
#
# Written for Part G: the NGC container ships an OLDER vLLM than the venv, and the
# brief asks for the flags it rejects to be dropped ONE AT A TIME with each error
# recorded verbatim. Editing the ladder for that would have broken reproducibility;
# a subtractive env var does not.
#
# "takes a value" is decided by looking ahead: the next token is treated as the
# value unless it starts with `--`. True for every flag this ladder emits
# (`--enable-prefix-caching` is followed by `--scheduling-policy`;
# `--limit-mm-per-prompt` is followed by `{"image":4}`).
DROP_FLAGS="${DROP_FLAGS:-}"
if [ -n "$DROP_FLAGS" ]; then
  FILTERED=(); i=0
  while [ $i -lt ${#ARGS[@]} ]; do
    a="${ARGS[$i]}"; drop=0
    for d in $DROP_FLAGS; do [ "$a" = "$d" ] && drop=1; done
    if [ $drop -eq 1 ]; then
      i=$((i+1))
      # skip the value too, if there is one
      if [ $i -lt ${#ARGS[@]} ] && [ "${ARGS[$i]:0:2}" != "--" ]; then i=$((i+1)); fi
    else
      FILTERED+=("$a"); i=$((i+1))
    fi
  done
  ARGS=("${FILTERED[@]}")
fi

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

# --- RUNTIME=docker (task 02 Part G) -----------------------------------------
# First exercised 2026-09-04. Five changes from task 01's untested version, each
# forced by something measured on this box; all recorded in
# bench/02/docker/cross-check.md.
#
# 1. `--device nvidia.com/gpu=all` INSTEAD OF `--gpus all`.
#    gx10-1 has no `nvidia` OCI runtime registered and no /etc/docker/daemon.json;
#    what it has is a CDI spec at /var/run/cdi/nvidia.yaml, which Docker >= 28.3.0
#    reads natively. `--gpus all` also happens to work here (Docker 29.2.1 satisfies
#    it from the same CDI spec -- bench/02/docker/gpu-check.txt step 4b), but
#    --device names the mechanism that is actually present rather than relying on a
#    fallback, and it is what works on a box where only CDI is configured.
#
# 2. `--network host` INSTEAD OF `-p PORT:PORT`.
#    The server binds $HOST, which is 127.0.0.1. Inside a bridge-network container
#    that is the CONTAINER's loopback, and a published port never reaches it -- the
#    mapping would connect to nothing. Host networking makes 127.0.0.1:$PORT inside
#    and outside the same socket, so the battery, warmup.py and /health all address
#    the container exactly as they address the native server. Nothing else about the
#    measurement then differs between the two runtimes.
#
# 3. The HF cache is bind-mounted and HF_HUB_OFFLINE=1 is set.
#    The Tier A checkpoint (23.4 GB) and the DFlash2 head are already in
#    ~/.cache/huggingface. Without the mount the container re-downloads them; with
#    the mount but without HF_HUB_OFFLINE it still contacts the hub to revalidate.
#    HF_HOME is set explicitly rather than relying on the container user's $HOME.
#
# 4. `--user $(id -u):$(id -g)` and `HOME=/tmp`.
#    The image runs as root. With the cache mounted read-write, a root process would
#    leave root-owned files inside ryan's ~/.cache/huggingface that this session
#    could not clean up. Running as ryan makes that impossible. The group is taken
#    from the passwd entry (`id -g "$(id -un)"`), NOT from `id -g`: under
#    `sg docker -c ...` the effective gid is the docker group (988), and files would
#    come out group-docker. $HOME must then be a
#    directory the container user can write, because vLLM puts its torch.compile
#    cache under $HOME/.cache/vllm; /tmp is 1777 inside the container and the cache
#    is deliberately NOT shared with the native runs, so neither engine can warm or
#    poison the other's compiled artefacts.
#
# 5. `--ipc=host`, and no `--shm-size`.
#    vLLM's engine-core processes talk over shared memory; the default 64 MB /dev/shm
#    is the classic cause of a silent hang at start-up. `--ipc=host` supersedes
#    --shm-size, so passing both is noise.
#
# `--rm` is kept: the container is a measurement, not state. Its log is this
# script's $LOG, because DETACH re-execs the whole script under nohup rather than
# using `docker run -d` -- that keeps the log in the same file layout as a native
# run, so bench/02/logs/ is uniform.
run_docker() {
  command -v docker >/dev/null 2>&1 || { echo "no docker on PATH" >&2; exit 3; }
  docker info >/dev/null 2>&1 || {
    echo "docker socket not usable by uid $(id -u); re-run under: sg docker -c \"...\"" >&2; exit 3; }
  local name="${CONTAINER_NAME:-vllm-a-step${STEP}}"
  local dargs=( docker run --rm --name "$name"
                --device nvidia.com/gpu=all
                --network host
                --ipc=host
                --user "$(id -u):$(id -g "$(id -un)")"
                -e HOME=/tmp
                -e HF_HOME=/hf
                -e HF_HUB_OFFLINE=1
                -v "${HF_HOME_DIR}:/hf" )
  local e; for e in "${ENVS[@]:-}"; do [ -n "$e" ] && dargs+=( -e "$e" ); done
  dargs+=( "$IMAGE" vllm serve "$MODEL" "${ARGS[@]}" )
  { printf 'COMMAND: '; printf '%q ' "${dargs[@]}"; echo; } | tee -a "$LOG"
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
