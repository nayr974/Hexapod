#!/usr/bin/env bash
#
# Task 24 Part D -- the attempt-2 livelock watchdog for gx10-1 (rank 1).
#
# What it is watching for, in one sentence: attempt 1 did not crash, it
# starved. bench/24/gx10-1/07-sampler-table.md has the shape of it -- at
# 05:16:19Z the engine printed `flashinfer.jit: [Autotuner]: Autotuning
# process starts ...` and never printed again; MemFree went 3.58 GiB ->
# 1.12 GiB -> 0.66 GiB while utilization.gpu sat at 0 % and the GPU drew
# 12 W for the next 26 minutes, 16 GiB of swap untouched, until Ryan held
# the power button. The 1 Hz samplers themselves stopped being scheduled
# (the mem loop produced 41.9 % of its seconds, the GPU loop 38.0 %), so
# this script is written to survive being descheduled and to survive a
# read that fails: no `set -e`, every read guarded, unknown readings hold
# the streak instead of destroying it (see UNKNOWN_HOLDS_STREAK below).
#
# The trigger (the brief's, verbatim): MemFree < 2 GiB **and**
# utilization.gpu == 0 in the same tick, 60 consecutive ticks at 1 Hz.
# Either condition alone false-positives -- MemFree alone during the
# 184 s weight load, util 0 alone for whole minutes of legitimate CPU-side
# setup -- which is why it is the conjunction, and why it is 60 of them.
#
# When it fires it: writes watchdog.FIRED (time, reason, last 5 CSV rows),
# captures `docker logs vllm_glm53` to rank1-docker.watchdog-<UTC>.log
# BEFORE stopping anything (docs/DEPLOY-REPORT.md:90, and tonight's
# lesson), `docker stop -t 20` the container by the id in
# rank1-container-id.txt (falling back to the name), kills the three
# recorded sampler PIDs -- by PID, after `ps -o comm= -p` says the PID is
# still the docker/nvidia-smi/bash it was, never by pattern (CLAUDE.md:
# `pkill -f` has twice killed the wrong thing on this box) -- and exits 0.
#
# IT CANNOT MESSAGE gx10-2. A sub-process has no cross-session channel.
# The ORCHESTRATOR watches for bench/24/gx10-1/watchdog.FIRED appearing and
# is the one that messages the gx10-2 worker to stop its rank. A rank left
# rendezvousing with a dying peer is the failure this whole file exists to
# avoid propagating.
#
# It does not launch, does not run `docker run`, does not touch systemd,
# does not sudo, and writes only under bench/24/gx10-1/.
#
# Stopping it: `kill <pid from watchdog.pid>`, or `touch watchdog.STOP`
# (it exits 0 within a tick and leaves watchdog.STOPPED). Per the brief it
# is stopped once /health answers.
#
# Usage:
#   bash watchdog.sh              # the real thing, 1 Hz, forever
#   bash watchdog.sh --selftest   # fake inputs, 0.05 s tick, NO docker at all
#
# Selftest environment (only read when --selftest is given):
#   WATCHDOG_FAKE_MEMFREE_KB  space-separated kB values, `VALUExN` repeats,
#                             `unknown` or `-` = a failed read; last value
#                             repeats forever.
#   WATCHDOG_FAKE_UTIL        same, for utilization.gpu.
#   WATCHDOG_FAKE_CONTAINER   1 = pretend `docker inspect vllm_glm53` works.
#   WATCHDOG_MAX_TICKS        stop after N ticks (exit 0), for the tests.
#   WATCHDOG_OUT_DIR          where to write csv/pid/FIRED/STOPPED.
#
# Exits: 0 always (fired, stopped, or selftest done). It must never take
#        the run down with it.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME="vllm_glm53"

# ---------------------------------------------------------------- constants
MEMFREE_FLOOR_KB=$(( 2 * 1024 * 1024 ))   # 2 GiB, in kB, as /proc/meminfo reports
TRIGGER_TICKS=180                         # consecutive bad ticks before firing; 60 -> 180 at 06:23Z on the planning session's word (gx10-2's came within one tick of a false fire during TileLang CPU compiles, MemFree 1.05-1.69 GiB, GPU 0 % for 59 s)
STOP_TIMEOUT=20                           # docker stop -t
READ_TIMEOUT=3                            # `timeout 3` on nvidia-smi and docker inspect

# An unknown reading (nvidia-smi timed out, /proc/meminfo unreadable, or no
# container yet) is NOT a bad tick and NOT a good one: it holds the streak
# where it is. Set to 0 to make an unknown reset the streak instead.
# Holding is deliberate: under the exact livelock this watches for, the box
# stops scheduling readers, so a reset-on-unknown watchdog would be disarmed
# by the symptom it is meant to catch. It cannot cause a false fire -- firing
# still needs 60 ticks that both read successfully and both read bad.
UNKNOWN_HOLDS_STREAK=1

SELFTEST=0
case "${1:-}" in
  --selftest) SELFTEST=1 ;;
  "")         SELFTEST=0 ;;
  *) echo "usage: $(basename "$0") [--selftest]" >&2; exit 0 ;;
esac

OUT="${WATCHDOG_OUT_DIR:-$HERE}"
CSV="$OUT/watchdog.csv"
PIDFILE="$OUT/watchdog.pid"
STOPFILE="$OUT/watchdog.STOP"
FIREDFILE="$OUT/watchdog.FIRED"
STOPPEDFILE="$OUT/watchdog.STOPPED"
CIDFILE="$OUT/rank1-container-id.txt"

TICK_SECONDS=1
MAX_TICKS=0
if [ "$SELFTEST" = 1 ]; then
  TICK_SECONDS=0.05
  MAX_TICKS="${WATCHDOG_MAX_TICKS:-0}"
fi

now()   { date -u +%Y-%m-%dT%H:%M:%SZ; }
stamp() { date -u +%Y%m%dT%H%M%SZ; }

# --------------------------------------------------------- fake input tapes
# `1000000x30 unknownx5 1000000` -> 30 of 1000000, 5 unknown, then 1000000
# forever. Used only by --selftest.
FAKE_MEM=()
FAKE_UTIL=()
expand_seq() {                      # expand_seq "<spec>" -> one value per line
  local tok v n
  for tok in $1; do
    v="$tok"; n=1
    case "$tok" in
      *x*) case "${tok##*x}" in
             ""|*[!0-9]*) : ;;
             *) v="${tok%x*}"; n="${tok##*x}" ;;
           esac ;;
    esac
    while [ "$n" -gt 0 ]; do printf '%s\n' "$v"; n=$(( n - 1 )); done
  done
}
if [ "$SELFTEST" = 1 ]; then
  while IFS= read -r _l; do FAKE_MEM+=("$_l");  done < <(expand_seq "${WATCHDOG_FAKE_MEMFREE_KB:-unknown}")
  while IFS= read -r _l; do FAKE_UTIL+=("$_l"); done < <(expand_seq "${WATCHDOG_FAKE_UTIL:-unknown}")
fi
fake_at() {                          # fake_at <name> <tick>; last value repeats
  local -n _arr="$1"                 # (bash 4.3+, which DGX OS 24.04 has)
  local i=$(( $2 - 1 )) n=${#_arr[@]}
  [ "$n" -eq 0 ] && { printf ''; return 0; }
  [ "$i" -ge "$n" ] && i=$(( n - 1 ))
  printf '%s' "${_arr[$i]}"
}
is_uint() { case "${1:-}" in ""|*[!0-9]*) return 1 ;; *) return 0 ;; esac; }

# ------------------------------------------------------------- the readings
# Every one of these returns "" for "could not read", never a wrong number,
# and never a non-zero exit that could take the loop down.
read_memfree_kb() {
  local v
  if [ "$SELFTEST" = 1 ]; then
    v="$(fake_at FAKE_MEM "$TICK")"
  else
    v="$(awk '/^MemFree:/ {print $2; exit}' /proc/meminfo 2>/dev/null)"
  fi
  is_uint "$v" && printf '%s' "$v" || printf ''
}

read_util_pct() {
  local v
  if [ "$SELFTEST" = 1 ]; then
    v="$(fake_at FAKE_UTIL "$TICK")"
  else
    v="$(timeout "$READ_TIMEOUT" nvidia-smi \
           --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>/dev/null \
         | head -n 1 | tr -d ' \t\r')"
  fi
  is_uint "$v" && printf '%s' "$v" || printf ''
}

container_present() {
  if [ "$SELFTEST" = 1 ]; then
    [ "${WATCHDOG_FAKE_CONTAINER:-0}" = "1" ]
    return $?
  fi
  timeout "$READ_TIMEOUT" docker inspect "$NAME" >/dev/null 2>&1
}

# -------------------------------------------------------- the trigger logic
# classify_tick <memfree_kb|""> <util|""> -> "bad" | "good" | "unknown"
#   unknown : either reading failed, or there is no container to starve yet
#             (the pre-launch idle box is 0 % GPU with 110 GiB free, which
#             would otherwise look like a hang forever).
#   bad     : both read, MemFree < 2 GiB AND util == 0. The conjunction.
#   good    : both read, and at least one of them says the box is alive.
classify_tick() {
  local mem="$1" util="$2"
  if ! container_present; then printf 'unknown'; return 0; fi
  if [ -z "$mem" ] || [ -z "$util" ]; then printf 'unknown'; return 0; fi
  if [ "$mem" -lt "$MEMFREE_FLOOR_KB" ] && [ "$util" -eq 0 ]; then
    printf 'bad'
  else
    printf 'good'
  fi
}

# update_streak <class> ; STREAK is the global
update_streak() {
  case "$1" in
    bad)     STREAK=$(( STREAK + 1 )) ;;
    good)    STREAK=0 ;;
    unknown) [ "$UNKNOWN_HOLDS_STREAK" = "1" ] || STREAK=0 ;;
  esac
}

# ------------------------------------------------------------- the actions
container_id() {                     # last id recorded by launch-rank1.sh
  local id=""
  if [ -f "$CIDFILE" ]; then
    id="$(awk 'NF>=3 {v=$3} END{print v}' "$CIDFILE" 2>/dev/null)"
  fi
  [ -n "$id" ] && printf '%s' "$id" || printf '%s' "$NAME"
}

kill_recorded_pids() {               # by PID, after ps says it is what we think
  local f p comm
  for f in rank1-logs.pid rank1-gpu.pid rank1-mem.pid; do
    [ -f "$OUT/$f" ] || { echo "  $f: absent"; continue; }
    p="$(tr -dc '0-9' < "$OUT/$f" 2>/dev/null)"
    if ! is_uint "$p" || [ "$p" -le 1 ]; then echo "  $f: no usable pid"; continue; fi
    if ! kill -0 "$p" 2>/dev/null; then echo "  $f: pid $p not running"; continue; fi
    comm="$(ps -o comm= -p "$p" 2>/dev/null | tr -d ' ')"
    case "$comm" in
      docker|nvidia-smi|bash) : ;;
      *) echo "  $f: pid $p is '${comm:-<gone>}', NOT docker/nvidia-smi/bash -- refusing to kill"; continue ;;
    esac
    if [ "$SELFTEST" = 1 ]; then
      echo "  [selftest] would run: kill $p   ($f, comm=$comm)"
    else
      kill "$p" 2>/dev/null
      echo "  $f: killed pid $p (comm=$comm), kill exit $?"
    fi
  done
}

fire() {
  local t ts cid rc log
  t="$(now)"; ts="$(stamp)"; cid="$(container_id)"
  log="$OUT/rank1-docker.watchdog-$ts.log"

  {
    echo "watchdog FIRED $t"
    echo
    echo "reason: MemFree < ${MEMFREE_FLOOR_KB} kB (2 GiB) AND utilization.gpu == 0"
    echo "        for ${TRIGGER_TICKS} consecutive 1 Hz ticks -- the attempt-1"
    echo "        livelock signature (07-sampler-table.md: autotuner starts,"
    echo "        MemFree collapses, GPU idles at 12 W, nothing ever returns)."
    echo "streak: $STREAK   tick: $TICK   container: $NAME  id: $cid"
    echo
    echo "last 5 rows of $(basename "$CSV"):"
    tail -n 5 "$CSV" 2>/dev/null | sed 's/^/  /'
    echo
    echo "actions:"
  } > "$FIREDFILE"

  echo "$(now) FIRED after $STREAK consecutive bad ticks; acting"

  # 1. the log FIRST, before anything is stopped.
  if [ "$SELFTEST" = 1 ]; then
    echo "  [selftest] would run: docker logs $NAME > $log 2>&1"
    echo "  [selftest] would run: docker logs $NAME > $log 2>&1" >> "$FIREDFILE"
  else
    docker logs "$NAME" > "$log" 2>&1
    rc=$?
    echo "  docker logs -> $log ($(wc -c < "$log" 2>/dev/null || echo 0) bytes), exit $rc" \
      | tee -a "$FIREDFILE"
  fi

  # 2. then stop it, by id.
  if [ "$SELFTEST" = 1 ]; then
    echo "  [selftest] would run: docker stop -t $STOP_TIMEOUT $cid"
    echo "  [selftest] would run: docker stop -t $STOP_TIMEOUT $cid" >> "$FIREDFILE"
  else
    docker stop -t "$STOP_TIMEOUT" "$cid" >/dev/null 2>&1
    rc=$?
    echo "  docker stop -t $STOP_TIMEOUT $cid -> exit $rc" | tee -a "$FIREDFILE"
    if [ "$rc" -ne 0 ] && [ "$cid" != "$NAME" ]; then
      docker stop -t "$STOP_TIMEOUT" "$NAME" >/dev/null 2>&1
      echo "  docker stop -t $STOP_TIMEOUT $NAME (by name, fallback) -> exit $?" | tee -a "$FIREDFILE"
    fi
  fi

  # 3. the samplers, by recorded PID.
  kill_recorded_pids | tee -a "$FIREDFILE"

  {
    echo
    echo "NOT DONE BY THIS SCRIPT: gx10-2 has not been told. This process has no"
    echo "cross-session channel. The orchestrator watches for this file and"
    echo "messages the gx10-2 worker to stop rank 0."
  } >> "$FIREDFILE"

  echo "$(now) watchdog exiting 0; $FIREDFILE written"
  exit 0
}

stop_requested() {
  {
    echo "watchdog STOPPED $(now)"
    echo "reason: $STOPFILE exists"
    echo "ticks: $TICK   streak at exit: $STREAK"
  } > "$STOPPEDFILE"
  echo "$(now) watchdog.STOP seen; exiting 0"
  exit 0
}

# ------------------------------------------------------------------ the loop
mkdir -p "$OUT" 2>/dev/null
echo $$ > "$PIDFILE"
[ -s "$CSV" ] || echo "utc,memfree_kb,util_pct,streak" >> "$CSV"

echo "$(now) watchdog.sh pid $$ up: 1 tick=${TICK_SECONDS}s, fires when MemFree<${MEMFREE_FLOOR_KB}kB AND util==0 for ${TRIGGER_TICKS} ticks; csv=$CSV pid=$PIDFILE stop=touch $STOPFILE selftest=$SELFTEST"

TICK=0
STREAK=0
while : ; do
  [ -f "$STOPFILE" ] && stop_requested
  TICK=$(( TICK + 1 ))

  MEM="$(read_memfree_kb)"
  UTIL="$(read_util_pct)"
  CLASS="$(classify_tick "$MEM" "$UTIL")"
  update_streak "$CLASS"

  echo "$(now),${MEM:-unknown},${UTIL:-unknown},$STREAK" >> "$CSV"

  [ "$STREAK" -ge "$TRIGGER_TICKS" ] && fire

  if [ "$MAX_TICKS" -gt 0 ] && [ "$TICK" -ge "$MAX_TICKS" ]; then
    echo "$(now) selftest tick limit $MAX_TICKS reached; final streak $STREAK; exiting 0"
    exit 0
  fi

  sleep "$TICK_SECONDS"
done
