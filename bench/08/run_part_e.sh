#!/usr/bin/env bash
# Task 08 Part E on gx10-1: twenty text turns over body protocol v1 against
# the running brain, under the task 03 r6 ambient load, with the 1 Hz sampler.
#
#   bash bench/08/run_part_e.sh <brain-port> <outdir> [--dry]
#
#   <brain-port>  the port `uv run brain` is serving /robot on
#   <outdir>      everything this run produces
#   --dry         print every command instead of running it, touch nothing
#
# What it does, in order:
#   1. box-before.txt              what the box reports before the run
#   2. bench/02/gpu_sample.sh      1 Hz GPU/power/load sampler -> gpu.csv
#   3. bench/08/loadgen_ambient.py the r6 ambient load WITHOUT its own
#                                  interactive stream (--no-interactive):
#                                  bench/08/conformance_client.py is the
#                                  interactive turn in this run
#   4. sleep SETTLE (30 s)         let the ambient load reach steady state
#   5. bench/08/conformance_client.py  20 turns x 30 s, abort at turn 7,
#                                  queued send at turn 13
#   6. stop the load, wait for the sampler
#   7. box-after.txt, pass-summary.txt
#
# Timing: 30 s settle + 20 turns x 30 s = 600 s of turns, so the load runs
# LOAD_DURATION=780 s and the sampler SAMPLE_DURATION=900 s; both outlast the
# client with slack. Nothing here restarts an engine or touches the tiers'
# configuration.
#
# The reference is task 03 r8: interactive TTFT p50 1.013 s at 898 uncached
# tokens under this same ambient load (docs/results/03-layout-and-prefix-
# levers.md, "The four engine points, side by side").
#
# Prerequisites, checked but not started by this script:
#   * the brain is up and serving /robot on <brain-port> (`uv run brain`)
#   * Tier A on 127.0.0.1:8000 and Tier B on 127.0.0.1:8004
# It never starts, stops or reconfigures an engine or the brain.

set -uo pipefail

usage() {
  echo "usage: bash bench/08/run_part_e.sh <brain-port> <outdir> [--dry]" >&2
  exit 2
}

[ $# -ge 2 ] || usage
BRAIN_PORT="$1"; shift
OUTDIR="$1"; shift
DRY=0
for a in "$@"; do
  case "$a" in
    --dry|--dry-run) DRY=1 ;;
    *) usage ;;
  esac
done

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export PATH="$HOME/.local/bin:$PATH"

# ---- knobs ---------------------------------------------------------------
TURNS="${TURNS:-20}"
PERIOD="${PERIOD:-30}"
ABORT_AT="${ABORT_AT:-7}"
QUEUED_SEND_AT="${QUEUED_SEND_AT:-13}"
SETTLE="${SETTLE:-30}"
LOAD_DURATION="${LOAD_DURATION:-780}"
SAMPLE_DURATION="${SAMPLE_DURATION:-900}"
TIER_A_BASE="${TIER_A_BASE:-http://127.0.0.1:8000/v1}"
TIER_B_BASE="${TIER_B_BASE:-http://127.0.0.1:8004/v1}"
TIER_A_MODEL="${TIER_A_MODEL:-tier-a}"
TIER_B_MODEL="${TIER_B_MODEL:-tier-b}"
SCHEMA="$REPO/docs/contracts/body-protocol-v1.schema.json"

run() {   # echo under --dry, execute otherwise
  if [ "$DRY" = "1" ]; then echo "DRY  $*"; else "$@"; fi
}
runbg() { # same, for the two background jobs; sets BGPID
  if [ "$DRY" = "1" ]; then echo "DRY& $*"; BGPID=0; return 0; fi
  "$@" & BGPID=$!
}
say() { echo "[part-e] $*"; }

# ---- 0. layout -----------------------------------------------------------
say "repo        $REPO"
say "brain       ws://127.0.0.1:${BRAIN_PORT}/robot?session=reachy"
say "outdir      $OUTDIR"
say "plan        settle ${SETTLE}s, ${TURNS} turns x ${PERIOD}s "\
"(abort at ${ABORT_AT}, queued send at ${QUEUED_SEND_AT})"
say "load        ${LOAD_DURATION}s ambient (interactive stream OFF), "\
"sampler ${SAMPLE_DURATION}s"
[ "$DRY" = "1" ] && say "--dry: nothing below is executed"

run mkdir -p "$OUTDIR" "$OUTDIR/load" "$OUTDIR/conformance"

# ---- 0b. pre-flight: the three servers must already be up ---------------
preflight() {
  local bad=0
  for hp in "127.0.0.1:${BRAIN_PORT}" "127.0.0.1:8000" "127.0.0.1:8004"; do
    if ss -ltn 2>/dev/null | grep -qE "[[:space:]]${hp}[[:space:]]"; then
      say "pre-flight OK   $hp"
    else
      say "pre-flight FAIL $hp is not listening"
      bad=1
    fi
  done
  [ "$bad" = "0" ] || {
    say "start the brain (uv run brain) and both tiers, then rerun"
    exit 3
  }
}
if [ "$DRY" = "1" ]; then
  echo "DRY  preflight: 127.0.0.1:${BRAIN_PORT}, 127.0.0.1:8000, 127.0.0.1:8004"
else
  preflight
fi

# ---- 1. box before -------------------------------------------------------
box_snapshot() {   # $1 = output file
  {
    echo "# taken $(date -Is) on $(uname -n)"
    echo "## uname -a";           uname -a
    echo "## uptime";             uptime
    echo "## nvidia-smi";         nvidia-smi 2>&1 | head -20
    echo "## free -g";            free -g
    echo "## /proc/loadavg";      cat /proc/loadavg
    echo "## listening ports (8000, 8004, brain)"
    ss -ltnp 2>/dev/null | grep -E ":(8000|8004|${BRAIN_PORT})\b" || echo "(none)"
    echo "## engine + brain processes"
    ps -eo pid,etime,rss,comm,args --sort=-rss 2>/dev/null \
      | grep -E "vllm|sglang|uv run brain|python .*brain" \
      | grep -v grep || echo "(none)"
    echo "## versions"
    python3 -V 2>&1
    (cd "$REPO" && uv run python -c \
      "import websockets,jsonschema,importlib.metadata as m;\
print('websockets', websockets.__version__);\
print('jsonschema', m.version('jsonschema'));\
print('httpx', m.version('httpx'))" 2>&1)
  } > "$1" 2>&1
}
if [ "$DRY" = "1" ]; then
  echo "DRY  box_snapshot $OUTDIR/box-before.txt"
else
  say "1/7 box-before.txt"
  box_snapshot "$OUTDIR/box-before.txt"
fi

# ---- 2. the 1 Hz sampler -------------------------------------------------
say "2/7 sampler: bench/02/gpu_sample.sh ${SAMPLE_DURATION}s -> $OUTDIR/gpu.csv"
runbg bash "$REPO/bench/02/gpu_sample.sh" "$SAMPLE_DURATION" "$OUTDIR/gpu.csv"
SAMPLER_PID=$BGPID

# ---- 3. the ambient load (r6 flags, interactive stream off) --------------
say "3/7 load: bench/08/loadgen_ambient.py ${LOAD_DURATION}s"
runbg env -C "$REPO" uv run python bench/08/loadgen_ambient.py \
  --model "$TIER_A_MODEL" \
  --base-url "$TIER_A_BASE" \
  --tier-b-base-url "$TIER_B_BASE" \
  --tier-b-model "$TIER_B_MODEL" \
  --route ambient=a --route scene=a --route floor=b \
  --priority-mode send \
  --interactive-tail-tokens 500 --align-prefix 1600 \
  --no-interactive \
  --duration "$LOAD_DURATION" \
  --out "$OUTDIR/load"
LOAD_PID=$BGPID

# ---- 4. settle -----------------------------------------------------------
say "4/7 settle ${SETTLE}s"
run sleep "$SETTLE"
if [ "$DRY" != "1" ] && ! kill -0 "$LOAD_PID" 2>/dev/null; then
  say "WARNING: the ambient load exited during the settle window."
  say "         The turns below run WITHOUT the r6 ambient load, so the"
  say "         numbers are not comparable to r8. See $OUTDIR/load/."
  LOAD_DIED_EARLY=1
fi

# ---- 5. the conformance client ------------------------------------------
say "5/7 conformance client: ${TURNS} turns"
run env -C "$REPO" uv run python bench/08/conformance_client.py \
  --port "$BRAIN_PORT" --session reachy \
  --schema "$SCHEMA" \
  --turns "$TURNS" --period "$PERIOD" \
  --abort-at "$ABORT_AT" --queued-send-at "$QUEUED_SEND_AT" \
  --out "$OUTDIR/conformance"
CLIENT_RC=$?
say "conformance client exit $CLIENT_RC (0 = every assertion passed)"

# ---- 6. stop the load, wait for the sampler ------------------------------
say "6/7 stopping the load"
if [ "$DRY" = "1" ]; then
  echo "DRY  kill -INT \$LOAD_PID; wait \$LOAD_PID   # loadgen writes its summary on SIGINT"
  echo "DRY  wait \$SAMPLER_PID"
else
  kill -INT "$LOAD_PID" 2>/dev/null
  wait "$LOAD_PID" 2>/dev/null; LOAD_RC=$?
  say "loadgen exit ${LOAD_RC}"
  wait "$SAMPLER_PID" 2>/dev/null
  say "sampler done"
fi

# ---- 7. box after and the pass summary -----------------------------------
if [ "$DRY" = "1" ]; then
  echo "DRY  box_snapshot $OUTDIR/box-after.txt"
  echo "DRY  write $OUTDIR/pass-summary.txt"
  say "--dry complete; nothing ran"
  exit 0
fi
say "7/7 box-after.txt and pass-summary.txt"
box_snapshot "$OUTDIR/box-after.txt"

{
  echo "task 08 Part E -- pass summary"
  echo "=============================="
  echo "run          $(date -Is) on $(uname -n)"
  echo "brain        ws://127.0.0.1:${BRAIN_PORT}/robot?session=reachy"
  echo "outdir       $OUTDIR"
  echo "plan         ${TURNS} turns x ${PERIOD}s, abort at ${ABORT_AT}, "\
"queued send at ${QUEUED_SEND_AT}, ${SETTLE}s settle"
  echo "load         bench/08/loadgen_ambient.py, r6 flags, "\
"--no-interactive, ${LOAD_DURATION}s"
  echo "sampler      bench/02/gpu_sample.sh 1 Hz, ${SAMPLE_DURATION}s"
  echo "client exit  $CLIENT_RC   (0 = every assertion passed)"
  echo "loadgen exit ${LOAD_RC:-?}"
  if [ "${LOAD_DIED_EARLY:-0}" = "1" ]; then
    echo "WARNING      the ambient load exited during the settle window;"
    echo "             these turns did NOT run under the r6 load"
  fi
  echo
  echo "-- conformance client ---------------------------------------------"
  sed -n '/-- converge push/,$p' "$OUTDIR/conformance/summary.txt" \
    2>/dev/null || echo "(no summary.txt: the client did not finish)"
  echo
  echo "-- ambient load ----------------------------------------------------"
  sed -n '1,60p' "$OUTDIR/load/summary.txt" 2>/dev/null \
    || echo "(no load summary.txt)"
  echo
  echo "-- gpu.csv ---------------------------------------------------------"
  if [ -s "$OUTDIR/gpu.csv" ]; then
    echo "rows: $(( $(wc -l < "$OUTDIR/gpu.csv") - 1 ))"
    awk -F, 'NR>1 && $2!="NA" {n++; s+=$2; if($2>m) m=$2}
             END {if(n) printf "gpu_power_w mean %.1f max %.1f over %d rows\n", s/n, m, n}' \
        "$OUTDIR/gpu.csv"
  else
    echo "(no gpu.csv)"
  fi
  echo
  echo "-- the r8 reference ------------------------------------------------"
  echo "task 03 r8-no-spec, the same ambient load, the loadgen's own"
  echo "interactive stream: TTFT p50 1.013 s, p95 1.570 s, uncached p50 898"
  echo "tokens (docs/results/03-layout-and-prefix-levers.md)."
  echo "The uncached-token p50 for THIS run comes from the brain's runs table,"
  echo "not from this script; see bench/08/README.md."
} > "$OUTDIR/pass-summary.txt"

cat "$OUTDIR/pass-summary.txt"
say "done: $OUTDIR"
exit "$CLIENT_RC"
