#!/usr/bin/env bash
#
# Task 24 Part D -- read-only boot watcher for rank 1 (gx10-1).
#
# Tails bench/24/gx10-1/rank1-docker.log (written by launch-rank1.sh) and
# prints, with a UTC timestamp, the FIRST occurrence of each boot phase, plus
# every distinct error-class line, plus a /health poll against the head. It
# touches nothing: no docker run/stop/rm, no writes outside its own stdout and
# a private mktemp dir.
#
# Patterns come from the recipe's own docs:
#   docs/DFLASH2-SPECULATIVE-DECODING.md:114-129  healthy runtime signatures,
#     the Eagle3 aux-layer line, the rejection-sampler warm-up, the JIT kernels
#     (_prepare_dflash_inputs_kernel, mhc_pre_big_fuse_with_norm_tilelang), and
#     the acceptance-ratio warning.
#   docs/DEPLOY-REPORT.md:100-108  the v7 boot receipt: attention backend, the
#     MARLIN NvFp4 MoE backend, the nccl version line, "Loading weights took",
#     "Available KV cache memory", "GPU KV cache size", "Maximum concurrency",
#     "init engine (profile, create kv cache, warmup model) took",
#     "Application startup complete".
#   bench/24/gx10-1/00-fabric-rdma-probe.txt:254-258  "NET/IB : Skipping
#     makeVDevice, NCCL_IB_MERGE_NICS=0" is the string that says the two HCAs
#     did NOT fuse, i.e. MERGE_NICS silently did nothing.
#
# Every stage of the pipeline is line-buffered so a phase shows up when it
# happens, not when a 4 KB block fills.
#
# Usage:  ./watch-rank1.sh [max-minutes]      (default 90; the brief's watchdog
#                                             patience is 60, so 90 is slack)
# Exits: 0 /health returned 200 - 4 the container is gone - 5 timed out
set -eu

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../env.sh disable=SC1091
. "$HERE/../env.sh" 1

NAME="vllm_glm53"
LOG="${WATCH_LOG:-$HERE/rank1-docker.log}"   # WATCH_LOG only for testing the patterns
HEALTH="http://${HEAD_IP}:${PORT}/health"
MAX_MIN="${1:-90}"
MAX_SEC=$(( MAX_MIN * 60 ))

now() { date -u +%Y-%m-%dT%H:%M:%SZ; }
say() { printf '%s  %-22s %s\n' "$(now)" "$1" "$2"; }

# ---------------------------------------------------------------- the phases
# key<TAB>label<TAB>ERE. Order matters only for which label a line is filed
# under when it could match two.
PHASES=(
"nccl_ver|NCCL version|vLLM is using nccl|NCCL version"
"nccl_ring|NCCL ring|Ring [0-9]+ :|Connected all rings|Connected all trees"
"nccl_net|NCCL net/IB|NET/IB : Using|Using network IB"
"backend_attn|attention backend|attention backend out of potential backends"
"backend_moe|MoE backend|NvFp4 MoE backend"
"eagle3|Eagle3 aux layers|Eagle3 auxiliary layers from config"
"load_done|WEIGHTS LOADED|Loading weights took"
"load_start|loading weights|Loading weights|Loading safetensors checkpoint shards"
"kv_avail|KV cache memory|Available KV cache memory"
"kv_size|KV pool size|GPU KV cache size|Maximum concurrency for"
"jit|JIT / compile|torch.compile|Compiling a graph|tilelang|_prepare_dflash_inputs_kernel|mhc_pre_big_fuse|Capturing CUDA graph|[Aa]utotun"
"specwarm|spec-decode warm-up|Warming up spec-decode rejection sampler"
"initengine|init engine|init engine \\(profile, create kv cache, warmup model\\) took|init engine"
"startup|APPLICATION STARTUP|Application startup complete"
)

ERR_RE='Traceback|ERROR|NCCL WARN|Skipping makeVDevice|NCCL_IB_MERGE_NICS=0|CUDA error|out of memory|RuntimeError|Aborted|terminate called'

# One filter for the tail: the union of every phase regex and the error regex.
ALL_RE="$ERR_RE"
for p in "${PHASES[@]}"; do
  ALL_RE="$ALL_RE|${p#*|*|}"
done

TMP="$(mktemp -d)"
HITS="$TMP/hits"
: > "$HITS"
TAIL_PID=""
GREP_PID=""
cleanup() {
  [ -n "$GREP_PID" ] && kill "$GREP_PID" 2>/dev/null || true
  [ -n "$TAIL_PID" ] && kill "$TAIL_PID" 2>/dev/null || true
  rm -rf "$TMP"
}
trap cleanup EXIT INT TERM

mkfifo "$TMP/f"
# stage 1: follow the log (retrying if it does not exist yet), line by line
tail -F -n +1 "$LOG" > "$TMP/f" 2>/dev/null &
TAIL_PID=$!
# stage 2: keep only the lines that matter, line-buffered
grep --line-buffered -E "$ALL_RE" < "$TMP/f" >> "$HITS" 2>/dev/null &
GREP_PID=$!

say "watching" "$LOG  (container $NAME, health $HEALTH, max ${MAX_MIN} min)"

declare -A SEEN_PHASE=()
declare -A SEEN_ERR=()
SEEN_LINES=0
SEEN_RUNNING=0
LAST_CODE=""
TICK=0
START=$(date -u +%s)

classify() {  # $1 = log line -> echoes "key|label" or ""
  local line="$1" p key label re
  for p in "${PHASES[@]}"; do
    key="${p%%|*}"; local rest="${p#*|}"; label="${rest%%|*}"; re="${rest#*|}"
    if printf '%s' "$line" | grep -qE "$re"; then printf '%s|%s' "$key" "$label"; return; fi
  done
  printf ''
}

while :; do
  TICK=$(( TICK + 1 ))

  # -- new log hits ---------------------------------------------------------
  TOTAL="$(wc -l < "$HITS" 2>/dev/null || echo 0)"
  if [ "$TOTAL" -gt "$SEEN_LINES" ]; then
    while IFS= read -r line; do
      if printf '%s' "$line" | grep -qE "$ERR_RE"; then
        # every DISTINCT error line, not just the first: a NCCL WARN that
        # repeats once is noise, one that changes is the story.
        keyed="$(printf '%s' "$line" | sed -E 's/^[0-9-]+ [0-9:,.]+ //; s/[0-9]+/N/g' | cut -c1-160)"
        if [ -z "${SEEN_ERR[$keyed]+x}" ]; then
          SEEN_ERR[$keyed]=1
          say "!! ERROR" "$line"
        fi
        continue
      fi
      c="$(classify "$line")"
      [ -z "$c" ] && continue
      key="${c%%|*}"; label="${c#*|}"
      if [ -z "${SEEN_PHASE[$key]+x}" ]; then
        SEEN_PHASE[$key]=1
        say "$label" "$line"
      fi
    done < <(sed -n "$((SEEN_LINES+1)),${TOTAL}p" "$HITS")
    SEEN_LINES="$TOTAL"
  fi

  # -- the container --------------------------------------------------------
  STATE="$(docker inspect -f '{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}} {{.State.StartedAt}}' "$NAME" 2>/dev/null || echo "absent - - -")"
  set -- $STATE
  ST="$1"; EC="$2"; OOM="$3"; STARTED="$4"
  if [ "$ST" = "running" ] && [ "$SEEN_RUNNING" = 0 ]; then
    SEEN_RUNNING=1
    say "container start" "$NAME running since $STARTED"
  fi
  if [ "$SEEN_RUNNING" = 1 ] && [ "$ST" != "running" ]; then
    say "CONTAINER GONE" "status=$ST exit=$EC oom_killed=$OOM -- log is $LOG"
    exit 4
  fi

  # -- /health every 20 s ---------------------------------------------------
  if [ $(( TICK % 20 )) = 0 ]; then
    CODE="$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$HEALTH" 2>/dev/null || true)"
    [ -n "$CODE" ] || CODE=000
    if [ "$CODE" = "200" ]; then
      say "HEALTH 200" "$HEALTH -- rank 0 is serving; boot complete"
      exit 0
    fi
    if [ "$CODE" != "$LAST_CODE" ] || [ $(( TICK % 300 )) = 0 ]; then
      say "health $CODE" "$HEALTH (not up yet; $(( ($(date -u +%s) - START) / 60 )) min elapsed)"
      LAST_CODE="$CODE"
    fi
  fi

  if [ $(( $(date -u +%s) - START )) -ge "$MAX_SEC" ]; then
    say "TIMED OUT" "after ${MAX_MIN} min with no /health 200; container status=$ST"
    exit 5
  fi
  sleep 1
done
