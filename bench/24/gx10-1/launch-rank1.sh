#!/usr/bin/env bash
#
# Task 24 Part D -- launch GLM-5.3-Flash TP2 rank 1 (gx10-1, the worker) .
#
# This is the wrapper the orchestrator runs on gx10-1. It is the recipe's
# launch-glm53-vllm-tp2-dflash2.sh @ 050081d with (a) our fabric and paths
# substituted, exactly as derived in bench/24/gx10-1/derived-launch-rank1.txt,
# and (b) the four things this box's rules and the brief add:
#
#   1. the environment comes from bench/24/env.sh (one file, both boxes),
#      never from constants re-typed here;
#   2. the ModelOpt guard is evaluated with `uv run python`, never the host's
#      python3 (the launcher's line 39 calls the system interpreter, which
#      this box forbids);
#   3. `docker logs` of any pre-existing container is SAVED before `docker
#      rm -f` (tonight's lesson; the launcher's line 60 removes it blind);
#   4. a `docker logs -f` to a file and a 1 Hz GPU/MemFree sampler start with
#      the container, so a hang leaves a log and a power trace.
#
# Every vLLM flag the recipe ships is kept verbatim and in its order. No
# --rm; -d --restart no; --network host; --headless; --node-rank 1.
#
# Usage:  ./launch-rank1.sh [--dry-run]
#   --dry-run  runs every check, prints the docker run command, and changes
#              nothing at all: no mkdir, no docker rm, no docker run, and no
#              file written under bench/24/gx10-1/.
#
# Exits: 0 launched (or dry-run clean) - 2 usage - 3 a pre-flight check failed
#        - 5 the checkpoint is a ModelOpt build (the launcher's own refusal)
set -eu

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

DRY=0
case "${1:-}" in
  --dry-run) DRY=1 ;;
  "")        DRY=0 ;;
  *) echo "usage: $(basename "$0") [--dry-run]" >&2; exit 2 ;;
esac

# ---------------------------------------------------------------- environment
# rank 1. env.sh is the single source of truth for the fabric and the paths;
# it also `unset`s NCCL_IB_GID_INDEX, which is checked for below.
# shellcheck source=../env.sh disable=SC1091
. "$HERE/../env.sh" 1

NAME="vllm_glm53"                                  # launcher line 25
MODEL_PATH="/models/glm-5.3-flash-nvfp4"           # launcher line 32
DRAFT_PATH="/models/dflash2-draft"                 # launcher line 86
PATCH_HOST_PATH="${PATCH_HOST_PATH:-$HOME/patches/sparse_attn_indexer_kpool.py}"
PATCH_CTR_PATH="/usr/local/lib/python3.12/dist-packages/vllm/model_executor/layers/sparse_attn_indexer_kpool.py"

now_utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }
stamp()   { date -u +%Y%m%dT%H%M%SZ; }

# ------------------------------------------------------------- pre-flight
PROBLEMS=()
bad() { PROBLEMS+=("$1"); }

# 0. the rank really is 1, on the addresses env.sh promises.
[ "${NODE_RANK}"    = "1" ]             || bad "env.sh gave NODE_RANK=${NODE_RANK}, expected 1"
[ "${VLLM_HOST_IP}" = "192.168.200.1" ] || bad "VLLM_HOST_IP=${VLLM_HOST_IP}, expected 192.168.200.1 (gx10-1 on the fabric)"
[ "${HEAD_IP}"      = "192.168.200.2" ] || bad "HEAD_IP=${HEAD_IP}, expected 192.168.200.2 (gx10-2, the head)"
[ "${MPORT}"        = "29521" ]         || bad "MPORT=${MPORT}, expected 29521"
[ "${HEADLESS}"     = "--headless" ]    || bad "HEADLESS='${HEADLESS}', expected --headless for rank 1"
# The GID-index pin must be absent, not merely empty: task 17's drift finding,
# and this pair does not share a GID table (env.sh:43-70).
[ -z "${NCCL_IB_GID_INDEX+set}" ]       || bad "NCCL_IB_GID_INDEX is set (=${NCCL_IB_GID_INDEX:-}); it must be unset"

# 1. the checkpoint, the template the launcher serves, the drafter, the patch.
[ -f "$MODEL_HOST_PATH/config.json" ] \
  || bad "missing $MODEL_HOST_PATH/config.json (the checkpoint)"
[ -f "$MODEL_HOST_PATH/chat_template_mm.jinja" ] \
  || bad "missing $MODEL_HOST_PATH/chat_template_mm.jinja (--chat-template points inside the model mount)"
[ -d "$DRAFTER_HOST_PATH" ] && [ -f "$DRAFTER_HOST_PATH/config.json" ] \
  || bad "missing or empty drafter dir $DRAFTER_HOST_PATH"
[ -f "$PATCH_HOST_PATH" ] \
  || bad "missing $PATCH_HOST_PATH (the SM121 top-k fix; without it decode dies past ~24K context)"

# 2. the image is already local. No pull here: the digest was recorded in Part B.
if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  bad "image $IMAGE is not present locally (docker image inspect failed)"
fi

# 3. every HCA named in NCCL_IB_HCA is Up, and its netdev's MTU is 9000.
if ! command -v ibdev2netdev >/dev/null 2>&1; then
  bad "ibdev2netdev not found; cannot verify the RDMA devices"
else
  IB_MAP="$(ibdev2netdev 2>/dev/null || true)"
  IFS=',' read -r -a _hcas <<< "$NCCL_IB_HCA"
  for _hca in "${_hcas[@]}"; do
    _line="$(printf '%s\n' "$IB_MAP" | grep -E "^${_hca} port " || true)"
    if [ -z "$_line" ]; then
      bad "RDMA device $_hca (from NCCL_IB_HCA) does not appear in ibdev2netdev"
      continue
    fi
    case "$_line" in
      *"(Up)"*) : ;;
      *) bad "RDMA device $_hca is not Up: $_line" ;;
    esac
    _net="$(printf '%s' "$_line" | awk '{print $5}')"
    _mtu="$(cat "/sys/class/net/$_net/mtu" 2>/dev/null || echo "?")"
    if [ "$_mtu" != "9000" ]; then
      bad "fabric NIC $_net (behind $_hca) has MTU $_mtu, expected 9000"
    fi
  done
fi

if [ "${#PROBLEMS[@]}" -gt 0 ]; then
  echo "REFUSING TO LAUNCH -- $(now_utc) -- ${#PROBLEMS[@]} pre-flight problem(s):" >&2
  for p in "${PROBLEMS[@]}"; do echo "  - $p" >&2; done
  exit 3
fi

# ------------------------------------------------- the launcher's ModelOpt guard
# launch-glm53-vllm-tp2-dflash2.sh:38-46, evaluated by hand because line 39
# calls the HOST's python3 and this box never uses the system interpreter.
# ALLOW_MODELOPT is deliberately NOT honoured here: the brief makes the
# checkpoint switch, and any override of this guard, Ryan's call and not the
# worker's (bench/24/env.sh:83-87).
QUANT="$(uv run --no-project python -c '
import json, sys
try:
    with open(sys.argv[1]) as f:
        print(json.load(f).get("quantization_config", {}).get("quant_method", ""))
except Exception:
    print("")
' "$MODEL_HOST_PATH/config.json" 2>/dev/null || echo "")"
QUANT_JQ=""
if command -v jq >/dev/null 2>&1; then
  QUANT_JQ="$(jq -r '.quantization_config.quant_method // ""' "$MODEL_HOST_PATH/config.json" 2>/dev/null || echo "")"
  if [ -n "$QUANT_JQ" ] && [ "$QUANT_JQ" != "$QUANT" ]; then
    echo "REFUSING TO LAUNCH: uv python read quant_method='$QUANT' but jq read '$QUANT_JQ'" >&2
    exit 3
  fi
fi
if [ "$QUANT" = "modelopt" ]; then
  cat >&2 <<GUARD
REFUSING: $MODEL_HOST_PATH is a ModelOpt build (quant_method=modelopt).
  ModelOpt NVFP4 emits intermittent corrupted token IDs (vLLM #54150).
  Use RedHatAI/GLM-5.3-Flash-NVFP4, or set ALLOW_MODELOPT=1 to override.

The launcher's own paragraph, launch-glm53-vllm-tp2-dflash2.sh:34-37:

  Guard: fail loudly if the resolved checkpoint is a ModelOpt build, unless
  the operator opted in. This is the mismatch that shipped for weeks -- the
  corruption is nearly invisible in English prose and only bites inside
  tool-call blocks, so it will not announce itself at boot.

Per docs/tasks/24-glm-pair-bench.md, the checkpoint is Ryan's choice and so is
any override. This wrapper does not honour ALLOW_MODELOPT. Stop and report.
GUARD
  exit 5
fi

# ------------------------------------------------------------- the command
# HEXAPOD: attempt 2 (2026-09-08): --kv-cache-memory 6442450944 -> 4445864591 (4.14 GiB), the ladder's 3-of-3 value;
# HEXAPOD: attempt 3 (~07:15Z): -> 3221225472 (3.0 GiB), the recipe's documented shipping pin (DFLASH2 doc:133), a 1.1 GiB gift to the head which starved at 0.67 GiB free in attempt 2.
#   docs/GB10-KV-MEMORY-LADDER.md:10-13 (4.14 GiB WORKS 3/3; 5.5 and 6.5 GiB died, NVRM OOM), docs/tasks/24 "Attempt 2".
CMD=(
  docker run --gpus all -d
  --name "$NAME" --restart no
  --network host --ipc host --shm-size 32g
  --ulimit memlock=-1:-1 --cap-add IPC_LOCK
  --device /dev/infiniband:/dev/infiniband
  -v "$MODEL_HOST_PATH:$MODEL_PATH:ro"
  -v "$CACHE_HOST_PATH:/cache"
  -e "VLLM_HOST_IP=$VLLM_HOST_IP"
  -e HF_HOME=/cache/huggingface
  -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1
  -e VLLM_ENGINE_READY_TIMEOUT_S=3600
  -e PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
  -e TORCH_CUDA_ARCH_LIST=12.1a -e FLASHINFER_CUDA_ARCH_LIST=12.1a
  -e FLASHINFER_DISABLE_VERSION_CHECK=1
  -e "NCCL_NET=$NCCL_NET" -e "NCCL_IB_DISABLE=$NCCL_IB_DISABLE"
  -e "NCCL_IB_HCA=$NCCL_IB_HCA"
  -e "NCCL_IB_ROCE_VERSION_NUM=$NCCL_IB_ROCE_VERSION_NUM" -e "NCCL_IB_ADDR_FAMILY=$NCCL_IB_ADDR_FAMILY"
  -e "NCCL_IB_ADDR_RANGE=$NCCL_IB_ADDR_RANGE"
  -e "NCCL_SOCKET_IFNAME=$NCCL_SOCKET_IFNAME" -e "GLOO_SOCKET_IFNAME=$GLOO_SOCKET_IFNAME"
  -e "TP_SOCKET_IFNAME=$TP_SOCKET_IFNAME" -e "MN_IF_NAME=$MN_IF_NAME"
  -e "NCCL_NVLS_ENABLE=$NCCL_NVLS_ENABLE" -e "NCCL_CROSS_NIC=$NCCL_CROSS_NIC" -e "NCCL_IB_MERGE_NICS=$NCCL_IB_MERGE_NICS"
  -e "NCCL_CUMEM_ENABLE=$NCCL_CUMEM_ENABLE" -e "NCCL_IGNORE_CPU_AFFINITY=$NCCL_IGNORE_CPU_AFFINITY" -e "NCCL_DEBUG=$NCCL_DEBUG"
  -e "TORCH_NCCL_ASYNC_ERROR_HANDLING=$TORCH_NCCL_ASYNC_ERROR_HANDLING"
  -v "$PATCH_HOST_PATH:$PATCH_CTR_PATH:ro"
  -v "$DRAFTER_HOST_PATH:$DRAFT_PATH:ro"
  "$IMAGE"
    "$MODEL_PATH"
    --served-model-name glm-5.3-flash
    --host 0.0.0.0 --port "$PORT"
    --trust-remote-code
    --tensor-parallel-size 2
    --gpu-memory-utilization 0.85
    --max-model-len 262144
    --max-num-seqs 6 --block-size 2304 --moe-backend marlin
    --speculative-config '{"method":"dflash","model":"/models/dflash2-draft","num_speculative_tokens":7}'
    --kv-cache-dtype fp8_e4m3 --kv-cache-memory 3221225472
    --enforce-eager --max-num-batched-tokens 8192
    --tool-call-parser glm47 --enable-auto-tool-choice
    --reasoning-parser glm45
    --default-chat-template-kwargs '{"enable_thinking":false}'
    --chat-template "$MODEL_PATH/chat_template_mm.jinja"
    --distributed-executor-backend mp
    --nnodes 2 --node-rank "$NODE_RANK"
    --master-addr "$HEAD_IP" --master-port "$MPORT"
    "$HEADLESS"
)

# Render the array back to a shell-exact, re-runnable command, one argument per
# line. What is printed is what is executed: both come from CMD.
shq() {
  case "$1" in
    ''|*[!A-Za-z0-9_@%+=:,./-]*) printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")" ;;
    *) printf '%s' "$1" ;;
  esac
}
render_cmd() {
  # A newline before every flag, and before the image and the positional model
  # path, so the result reads like the launcher and diffs against
  # derived-launch-rank1.txt -- while still being exactly re-runnable.
  local line="" a q
  for a in "$@"; do
    q="$(shq "$a")"
    if [ -z "$line" ]; then line="$q"; continue; fi
    case "$a" in
      -*) printf '%s \\\n' "$line"; line="  $q" ;;
      *)  if [ "$a" = "$IMAGE" ] || [ "$a" = "$MODEL_PATH" ]; then
            printf '%s \\\n' "$line"; line="  $q"
          else
            line="$line $q"
          fi ;;
    esac
  done
  printf '%s\n' "$line"
}

# ------------------------------------------------------------------- dry run
if [ "$DRY" = 1 ]; then
  echo "== launch-rank1.sh --dry-run == $(now_utc) =="
  echo "all pre-flight checks passed; quant_method='$QUANT' (jq agrees: '${QUANT_JQ:-n/a}') -- the ModelOpt guard does not fire"
  if [ -d "$CACHE_HOST_PATH" ]; then
    echo "cache dir $CACHE_HOST_PATH exists (a real run would mkdir -p it; dry run does not)"
  else
    echo "cache dir $CACHE_HOST_PATH does NOT exist (a real run would mkdir -p it; dry run does not)"
  fi
  if docker inspect "$NAME" >/dev/null 2>&1; then
    echo "container '$NAME' EXISTS: a real run would save its docker logs to rank1-docker.<UTC>.prev.log, then docker rm -f"
  else
    echo "no container named '$NAME' exists; nothing to save or remove"
  fi
  echo "would run:"
  echo
  render_cmd "${CMD[@]}"
  echo
  echo "then: docker logs -f $NAME >> $HERE/rank1-docker.log 2>&1 &   (pid -> rank1-logs.pid)"
  echo "      nvidia-smi --query-gpu=... --format=csv -l 1 >> $HERE/rank1-gpu.csv &  (pid -> rank1-gpu.pid)"
  echo "      MemFree/MemAvailable 1 Hz loop >> $HERE/rank1-mem.csv &               (pid -> rank1-mem.pid)"
  echo "dry run: nothing was created, removed, started or written."
  exit 0
fi

# ------------------------------------------------------------------ for real
mkdir -p "$CACHE_HOST_PATH"                        # launcher line 59

# The brief's rule, and the launcher's missing step: never rm -f a container
# without its log (launcher line 60 does exactly that).
if docker inspect "$NAME" >/dev/null 2>&1; then
  PREV="$HERE/rank1-docker.$(stamp).prev.log"
  echo "$(now_utc) container '$NAME' already exists; saving its log to $PREV before removal"
  docker logs "$NAME" > "$PREV" 2>&1 || true
  docker rm -f "$NAME" >/dev/null
  echo "$(now_utc) removed the old '$NAME' ($(wc -c < "$PREV") bytes of log kept)"
fi

T_LAUNCH="$(now_utc)"
{
  echo "# ==== $T_LAUNCH  gx10-1 rank 1  (launch-rank1.sh) ===="
  echo "# env: bench/24/env.sh 1 ; image $IMAGE"
  render_cmd "${CMD[@]}"
  echo
} >> "$HERE/rank1-launch-command.txt"

CID="$("${CMD[@]}")"
echo "$T_LAUNCH $NAME $CID" >> "$HERE/rank1-container-id.txt"

# The log, from the first line, immediately.
docker logs -f "$NAME" >> "$HERE/rank1-docker.log" 2>&1 &
LOGS_PID=$!
echo "$LOGS_PID" > "$HERE/rank1-logs.pid"

# The 1 Hz GPU sampler. memory.used/memory.total/clocks.mem read [N/A] on GB10
# (unified memory, checked on this box 2026-09-08), so they are not asked for;
# power, utilisation, temperature and the SM clock all report.
nvidia-smi \
  --query-gpu=timestamp,power.draw,power.draw.instant,utilization.gpu,utilization.memory,temperature.gpu,clocks.sm \
  --format=csv -l 1 >> "$HERE/rank1-gpu.csv" 2>&1 &
GPU_PID=$!
echo "$GPU_PID" > "$HERE/rank1-gpu.pid"

# GPU memory is host memory here, so the pool shows up in /proc/meminfo.
[ -s "$HERE/rank1-mem.csv" ] || echo "timestamp, MemFree [kB], MemAvailable [kB], SwapFree [kB]" >> "$HERE/rank1-mem.csv"
(
  while :; do
    awk -v t="$(date -u +%Y/%m/%d\ %H:%M:%S)" \
      '/^MemFree:/{f=$2} /^MemAvailable:/{a=$2} /^SwapFree:/{s=$2} END{printf "%s, %s, %s, %s\n", t, f, a, s}' \
      /proc/meminfo >> "$HERE/rank1-mem.csv"
    sleep 1
  done
) &
MEM_PID=$!
echo "$MEM_PID" > "$HERE/rank1-mem.pid"

echo "$T_LAUNCH rank1 launched: name=$NAME id=${CID:0:12} rank=$NODE_RANK host=$VLLM_HOST_IP master=$HEAD_IP:$MPORT image=$IMAGE logs_pid=$LOGS_PID gpu_pid=$GPU_PID mem_pid=$MEM_PID log=$HERE/rank1-docker.log"

# The launcher's own liveness check (lines 105-109), but AFTER the log follower
# is running, so a rank that dies in the first two seconds still leaves a log.
sleep 2
if ! docker ps --format '{{.Names}} {{.Status}}' | grep -q "^$NAME "; then
  echo "$(now_utc) WARNING: $NAME is NOT running 2 s after launch." >&2
  docker inspect -f 'status={{.State.Status}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}}' "$NAME" >&2 || true
  echo "its log is $HERE/rank1-docker.log -- capture it before any teardown (./teardown-rank1.sh does that)" >&2
  exit 1
fi
echo "$(now_utc) $NAME is running; watch it with: ./watch-rank1.sh"
