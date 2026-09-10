#!/usr/bin/env bash
#
# Task 25: BOOT-PHASE-ONLY watchdog for gx10-1 rank 1. DISARMED at readiness.
# It killed a healthy worker at 16:27:18Z on 2026-09-10 when left armed in serving:
# a headless worker is SILENT while working (245 s gap measured), so staleness is
# not a health signal in serving. See E3-watchdog-postmortem.txt. WALL CLOCK,
#
# ---------------------------------------------------------------------------
# WHY IT WAS REWRITTEN. Attempt 2's trigger was "MemFree < 2 GiB *and*
# utilization.gpu == 0, for N consecutive 1 Hz ticks". Three things were wrong
# with that, and attempt 2 demonstrated all three.
#
# 1. The GPU term disarms it. Attempt 1's livelock had the GPU parked at
#    12.7 W and 0 % util for 26 minutes while the box drowned in reclaim
#    (07-sampler-table.md), so "util == 0" looked like part of the signature.
#    Attempt 2 ended the other way round. Rank 1 on this box loaded, compiled,
#    went idle-ready at 06:25:02Z and stayed healthy for 25 more minutes; the
#    HEAD -- rank 0 on gx10-2 -- died WITH THE GPU BUSY, and the last line its
#    watchdog ever wrote is, verbatim,
#      06:25:01Z streak reset at 3s (MemFree=1880084kB gpu=9%)
#    (bench/24/gx10-2/attempt2/watchdog.log). MemFree 1.79 GiB, comfortably
#    under the floor -- and the GPU term threw the streak away because the GPU
#    was 9 % busy. The head wedged seconds later with nothing armed. So
#    utilization.gpu is still read and still written to watchdog.csv (it is
#    evidence, and it is nearly free), but it is NO LONGER PART OF THE
#    TRIGGER.
#
# 2. Counting ticks under-counts time. The failure being watched for is the
#    box not scheduling userspace. In attempt 1 this box's 1 Hz mem loop
#    produced 41.9 % of its seconds and the GPU loop 38.0 %, with one 15 m
#    12 s gap -- a `cat /proc/meminfo` could not be scheduled for a quarter of
#    an hour. gx10-2 in attempt 2 is the same story from the other side: its
#    1 Hz sampler's last four rows are 06:25:12Z, 06:25:18Z, 06:30:33Z,
#    06:37:03Z (bench/24/gx10-2/attempt2/sampler-30s.txt) -- two ticks in
#    twelve minutes, where a 180-tick counter wanted 180. A loop that counts
#    its own iterations is measuring how often it was scheduled, not how long
#    the box has been ill, and it is starved of exactly the thing it counts at
#    exactly the moment it matters. EVERYTHING HERE IS TIMESTAMPS. Nothing in
#    this file counts ticks for anything; a loop descheduled for fifteen
#    minutes evaluates the whole fifteen minutes on its next tick.
#
# 3. Memory alone is not enough either. A low-MemFree-only trigger would fire
#    on a perfectly healthy rank: attempt 2 spent minutes at 0.66-1.9 GiB free
#    during the shard read and the TileLang window with the engine fine, and
#    the planning session's ruling is that the 3.0 GiB KV pin is expected to
#    sit near a ~1.8 GiB floor. So the second term is the symptom that
#    actually distinguishes the wedge: THE RANK STOPS TALKING. In attempt 1
#    the container wrote `flashinfer.jit: [Autotuner]: Autotuning process
#    starts ...` at 05:16:39Z and never wrote another line, for the 26 minutes
#    until the power button.
#
# ---------------------------------------------------------------------------
# THE TRIGGER, exactly. At each 1 Hz tick, all wall clock:
#   * read MemFree from /proc/meminfo;
#   * read utilization.gpu -- LOGGED ONLY, never tested;
#   * read the mtime of bench/24/gx10-1/rank1-docker.log (`stat -c %Y`) and
#     compute LOG_AGE = now - mtime: how long since rank 1 last said anything.
#     That file is appended to by the `docker logs -f` started by
#     launch-rank1.sh:286, so its mtime is the container's last word;
#   * FIRE when, in the same tick, BOTH
#       (a) MemFree < 2 GiB, and
#       (b) LOG_AGE > 180 s,
#     and the run is armed (see the gate). Both are evaluated from timestamps
#     and a single reading; there is no streak and no counter.
#   * an unreadable MemFree -> no fire this tick (an unknown is never
#     evidence of anything);
#   * an unreadable/absent log mtime -> no fire this tick;
#   * LOW_SINCE -- the wall-clock time MemFree first went below the floor,
#     cleared when it comes back above, held across unknown reads -- is still
#     tracked and still written to every watchdog.csv row FOR THE RECORD. It
#     is not the trigger any more.
#
# THE ARMING GATE, so a pre-launch or idle box cannot trip it: fire only if
# `docker inspect vllm_glm53` succeeds on this tick OR the log's mtime has
# been seen to ADVANCE at least once since this watchdog started. The second
# half matters twice over: rank1-docker.log is APPENDED across attempts, so a
# stale leftover from attempt 2 must not count as a live rank (it never grew,
# so it does not arm); and a box deep in reclaim can easily fail to fork a
# `docker inspect`, which must not be what stops a real fire once the log has
# been seen live.
#
# WHY 180 s. In attempt 2 both boxes' watchdogs reached 59 of 60 seconds
# during the legitimate CPU-side TileLang/warm-up window (this box at
# 06:21:48Z, MemFree 0.9-1.9 GiB, engine perfectly healthy --
# 09-attempt2-sampler-table.md), which is why 60 was widened to 180 mid-run.
# 180 s is also far inside attempt 1's 26-minute wedge: on attempt 1's data
# this fires at ~05:19:40Z, three minutes after the autotuner line, with
# MemFree at 0.7-1.1 GiB -- 23 minutes before Ryan reached the power button.
#
# KNOWN RESIDUAL RISK, stated plainly: a rank that has legitimately finished
# and gone quiet while ALSO sitting below 2 GiB MemFree satisfies both terms.
# In attempt 2 rank 1 idled at 2.43-3.06 GiB free, above the floor, and a
# smaller KV pin leaves more free rather than less -- but if attempt 3 idles
# under 2 GiB after its last log line, this will fire on a healthy rank. The
# same is true if the `docker logs -f` writer (rank1-logs.pid) dies while the
# container lives: the log goes stale though the rank is fine. Watch the first
# csv rows after rank 1 goes idle-ready; the STOP file is one `touch` away.
#
# ON FIRE it: writes watchdog.FIRED (time, MemFree, log mtime and age,
# LOW_SINCE and elapsed, last 5 CSV rows); captures `docker logs vllm_glm53`
# to rank1-docker.watchdog-<UTC>.log BEFORE stopping anything
# (docs/DEPLOY-REPORT.md:90, and attempt 1's lesson); `docker stop -t 20` the
# container by the id in rank1-container-id.txt, falling back to the name;
# kills the three recorded sampler PIDs -- by PID, after `ps -o comm= -p` says
# the PID is still the docker/nvidia-smi/bash it was, never by pattern
# (CLAUDE.md: `pkill -f` has twice killed the wrong thing on this box) -- and
# exits 0.
#
# IT CANNOT MESSAGE gx10-2. A sub-process has no cross-session channel. The
# ORCHESTRATOR watches for bench/24/gx10-1/watchdog.FIRED appearing and is the
# one that messages the gx10-2 worker to stop rank 0. A rank left
# rendezvousing with a dying peer is the failure this file exists to stop
# propagating.
#
# It does not launch, does not run `docker run`, does not touch systemd, does
# not sudo, and writes only under bench/24/gx10-1/.
#
# Stopping it: `kill <pid from watchdog.pid>`, or `touch watchdog.STOP` (it
# exits 0 within a tick and leaves watchdog.STOPPED). Per the brief it is
# stopped once /health answers.
#
# Usage:
#   bash watchdog.sh              # the real thing, 1 Hz, forever
#   bash watchdog.sh --selftest   # fake inputs, fake clock, NO docker at all
#
# Selftest environment (only read when --selftest is given):
#   WATCHDOG_FAKE_MEMFREE_KB  space-separated kB values, `VALUExN` repeats,
#                             `unknown` or `-` = a failed read; last value
#                             repeats forever.
#   WATCHDOG_FAKE_UTIL        same, for utilization.gpu (logged, not tested).
#   WATCHDOG_FAKE_LOG_AGE_S   same, for the log's age in seconds at that tick;
#                             `unknown` = no log file / unreadable mtime. The
#                             fake mtime is derived as now - age, so an age
#                             that stays constant while the fake clock runs is
#                             a log that is being written (it arms), and an
#                             age that grows with the clock is a log that has
#                             stopped (it does not).
#   WATCHDOG_FAKE_CONTAINER   1 = pretend `docker inspect vllm_glm53` works.
#   WATCHDOG_FAKE_NOW_START   epoch seconds the fake clock starts at.
#   WATCHDOG_FAKE_TICK_S      seconds the fake clock advances per tick, so
#                             180 s can be crossed in a handful of ticks --
#                             that is the point: wall clock, not ticks.
#   WATCHDOG_MAX_TICKS        stop after N ticks (exit 0), for the tests.
#   WATCHDOG_OUT_DIR          where to write csv/pid/FIRED/STOPPED.
#
# Exits: 0 always (fired, stopped, or selftest done). It must never take the
#        run down with it.
set -u
export TZ=UTC                              # every timestamp in here is UTC

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME="${WATCHDOG_CONTAINER_NAME:-vllm_ds4flash}"   # task 25: override until bench/25/env.dspark fixes it

# ---------------------------------------------------------------- constants
MEMFREE_FLOOR_KB=$(( 2 * 1024 * 1024 ))   # 2 GiB, in kB, as /proc/meminfo reports
LOG_STALE_SECONDS=600                     # BOOT PHASE ONLY. Measured on rank 1's attempt-4 boot: max gap 93 s, mean 4.3 s, zero gaps over 180 s. 600 s is a 6.5x margin over the measured worst case. 180 s (task 24's value) was only 1.9x and is NOT safe even at boot.
STOP_TIMEOUT=20                           # docker stop -t
READ_TIMEOUT=3                            # `timeout 3` on nvidia-smi and docker inspect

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
RANKLOG="$OUT/rank1-docker.log"

TICK_SECONDS=1
MAX_TICKS=0
FAKE_NOW_START=0
FAKE_TICK_S=1
if [ "$SELFTEST" = 1 ]; then
  TICK_SECONDS=0.02
  MAX_TICKS="${WATCHDOG_MAX_TICKS:-0}"
  FAKE_NOW_START="${WATCHDOG_FAKE_NOW_START:-1788850800}"   # 2026-09-08T07:00:00Z
  FAKE_TICK_S="${WATCHDOG_FAKE_TICK_S:-30}"
fi

# ------------------------------------------------------------------- clocks
# The printf builtin is preferred over `date` deliberately: it forks nothing,
# and the state this watches for is a box that cannot fork. Falls back to
# `date` if the shell is too old for %()T (DGX OS 24.04 ships bash 5.2).
HAVE_PRINTF_TIME=1
printf -v _probe '%(%s)T' -1 2>/dev/null || HAVE_PRINTF_TIME=0
case "${_probe:-}" in ""|*[!0-9]*) HAVE_PRINTF_TIME=0 ;; esac

epoch_now() {                        # -> epoch seconds on stdout
  if [ "$HAVE_PRINTF_TIME" = 1 ]; then printf '%(%s)T' -1
  else date -u +%s 2>/dev/null; fi
}
iso_of() {                           # iso_of <varname> <epoch>
  if [ "$HAVE_PRINTF_TIME" = 1 ]; then
    printf -v "$1" '%(%Y-%m-%dT%H:%M:%SZ)T' "$2"
  else
    printf -v "$1" '%s' "$(date -u -d "@$2" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)"
  fi
}
stamp_of() {                         # stamp_of <varname> <epoch> -> 20260908T064500Z
  if [ "$HAVE_PRINTF_TIME" = 1 ]; then
    printf -v "$1" '%(%Y%m%dT%H%M%SZ)T' "$2"
  else
    printf -v "$1" '%s' "$(date -u -d "@$2" +%Y%m%dT%H%M%SZ 2>/dev/null)"
  fi
}

# set_now: sets NOW (epoch) and NOW_ISO. In selftest the clock is fake and
# advances FAKE_TICK_S per tick, so 180 s is crossed in a few ticks -- which
# is exactly the property under test: elapsed time, not tick count.
set_now() {
  if [ "$SELFTEST" = 1 ]; then
    NOW=$(( FAKE_NOW_START + (TICK - 1) * FAKE_TICK_S ))
  else
    NOW="$(epoch_now)"
    case "$NOW" in ""|*[!0-9]*) NOW="$LAST_NOW" ;; esac   # never a wrong number
  fi
  LAST_NOW="$NOW"
  iso_of NOW_ISO "$NOW"
}

# --------------------------------------------------------- fake input tapes
# `1000000x30 unknownx5 1000000` -> 30 of 1000000, 5 unknown, then 1000000
# forever. Used only by --selftest.
FAKE_MEM=()
FAKE_UTIL=()
FAKE_LOGAGE=()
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
  while IFS= read -r _l; do FAKE_MEM+=("$_l");    done < <(expand_seq "${WATCHDOG_FAKE_MEMFREE_KB:-unknown}")
  while IFS= read -r _l; do FAKE_UTIL+=("$_l");   done < <(expand_seq "${WATCHDOG_FAKE_UTIL:-unknown}")
  while IFS= read -r _l; do FAKE_LOGAGE+=("$_l"); done < <(expand_seq "${WATCHDOG_FAKE_LOG_AGE_S:-unknown}")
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
# These set globals rather than returning through $( ) so the hot path forks
# nothing for MemFree. "" always means "could not read", never a wrong number,
# and none of them exits non-zero into the loop.
read_memfree() {                     # -> MEM ("" = unreadable)
  MEM=""
  local k v _rest
  if [ "$SELFTEST" = 1 ]; then
    MEM="$(fake_at FAKE_MEM "$TICK")"
  else
    while read -r k v _rest; do
      if [ "$k" = "MemFree:" ]; then MEM="$v"; break; fi
    done < /proc/meminfo 2>/dev/null
  fi
  is_uint "$MEM" || MEM=""
}

read_util() {                        # -> UTIL ("" = unreadable). LOGGED ONLY.
  UTIL=""
  if [ "$SELFTEST" = 1 ]; then
    UTIL="$(fake_at FAKE_UTIL "$TICK")"
  else
    UTIL="$(timeout "$READ_TIMEOUT" nvidia-smi \
              --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>/dev/null \
            | head -n 1 | tr -d ' \t\r')"
  fi
  is_uint "$UTIL" || UTIL=""
}

# -> LOG_MTIME (epoch, "" = no readable log), LOG_AGE (seconds, "" = unknown).
# Also raises LOG_GREW the first time the mtime is seen to advance: that, or a
# live `docker inspect`, is what arms the fire. Must be called after set_now.
read_log_age() {
  LOG_MTIME=""; LOG_AGE=""
  local a m
  if [ "$SELFTEST" = 1 ]; then
    a="$(fake_at FAKE_LOGAGE "$TICK")"
    if is_uint "$a"; then LOG_MTIME=$(( NOW - a )); LOG_AGE="$a"; fi
  else
    m="$(stat -c %Y "$RANKLOG" 2>/dev/null)"
    if is_uint "$m"; then
      LOG_MTIME="$m"
      LOG_AGE=$(( NOW - m ))
      [ "$LOG_AGE" -lt 0 ] && LOG_AGE=0        # clock skew, never a negative age
    fi
  fi
  if [ -n "$LOG_MTIME" ]; then
    if [ -n "$LAST_LOG_MTIME" ] && [ "$LOG_MTIME" -gt "$LAST_LOG_MTIME" ]; then
      LOG_GREW=1
    fi
    LAST_LOG_MTIME="$LOG_MTIME"
  fi
}

container_present() {                # part of the arming gate, never the trigger
  if [ "$SELFTEST" = 1 ]; then
    [ "${WATCHDOG_FAKE_CONTAINER:-0}" = "1" ]
    return $?
  fi
  timeout "$READ_TIMEOUT" docker inspect "$NAME" >/dev/null 2>&1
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
  local ts cid rc log logiso
  cid="$(container_id)"
  stamp_of ts "$NOW"
  log="$OUT/rank1-docker.watchdog-$ts.log"
  logiso=""; [ -n "$LOG_MTIME" ] && iso_of logiso "$LOG_MTIME"

  {
    echo "watchdog FIRED $NOW_ISO"
    echo
    echo "reason: BOTH, in this tick, on the wall clock --"
    echo "  (a) MemFree ${MEM} kB < ${MEMFREE_FLOOR_KB} kB (2 GiB)"
    echo "  (b) $(basename "$RANKLOG") last written ${logiso:-unknown} -> ${LOG_AGE} s ago,"
    echo "      more than the ${LOG_STALE_SECONDS} s of silence that says rank 1 has stopped"
    echo "utilization.gpu at this tick: ${UTIL:-unknown} % -- RECORDED, NOT PART OF THE TRIGGER"
    echo "  (attempt 2: the head died with the GPU busy)"
    echo
    echo "MemFree has been below the floor since: ${LOW_ISO:-not below the floor} (elapsed ${ELAPSED} s)"
    echo "now:   $NOW_ISO (epoch $NOW)"
    echo "armed by: container_present=$CONTAINER, log_seen_growing=$LOG_GREW"
    echo "tick: $TICK   (informational only -- nothing here counts ticks)"
    echo "container: $NAME   id: $cid"
    echo
    echo "last 5 rows of $(basename "$CSV"):"
    tail -n 5 "$CSV" 2>/dev/null | sed 's/^/  /'
    echo
    echo "actions:"
  } > "$FIREDFILE"

  echo "$NOW_ISO FIRED: MemFree ${MEM}kB < ${MEMFREE_FLOOR_KB}kB AND rank log silent ${LOG_AGE}s > ${LOG_STALE_SECONDS}s; acting"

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

  echo "$NOW_ISO watchdog exiting 0; $FIREDFILE written"
  exit 0
}

stop_requested() {
  local iso="${NOW_ISO:-}"
  if [ -z "$iso" ]; then TICK=1; set_now; iso="$NOW_ISO"; fi
  {
    echo "watchdog STOPPED $iso"
    echo "reason: $STOPFILE exists"
    echo "ticks: $TICK   MemFree low since: ${LOW_ISO:-none} (elapsed ${ELAPSED:-0}s)"
    echo "last rank-log age: ${LOG_AGE:-unknown} s   armed: container=${CONTAINER:-0} log_grew=${LOG_GREW:-0}"
  } > "$STOPPEDFILE"
  echo "$iso watchdog.STOP seen; exiting 0"
  exit 0
}

# ------------------------------------------------------------------ the loop
mkdir -p "$OUT" 2>/dev/null
echo $$ > "$PIDFILE"

# watchdog.csv already holds attempt 2's run (four columns: utc,memfree,util,
# streak) and 09-attempt2-sampler-table.md cites it. Never append attempt-3
# rows to it and never rename it: if the file on disk is not this version's
# csv, leave it alone and write to watchdog.attempt3.csv instead.
CSV_HEADER="utc,epoch,memfree_kb,util_pct,log_mtime_epoch,log_age_s,container,log_grew,state,low_since_utc,low_since_epoch,low_elapsed_s"
if [ -s "$CSV" ]; then
  _hdr=""; read -r _hdr < "$CSV" 2>/dev/null
  if [ "$_hdr" != "$CSV_HEADER" ]; then
    CSV="$OUT/watchdog.attempt3.csv"
    echo "NOTE: $OUT/watchdog.csv is an earlier attempt's file (different columns); it is left untouched and this run writes $CSV"
  fi
fi
[ -s "$CSV" ] || echo "$CSV_HEADER" >> "$CSV"

TICK=0
LOW_SINCE=""        # epoch MemFree first went below the floor; "" = not low. RECORD ONLY.
LOW_ISO=""
ELAPSED=0
LAST_NOW=0
NOW_ISO=""
LOG_MTIME=""
LOG_AGE=""
LAST_LOG_MTIME=""
LOG_GREW=0
CONTAINER=0

TICK=1; set_now; TICK=0
echo "$NOW_ISO watchdog.sh pid $$ up: tick=${TICK_SECONDS}s, fires when MemFree<${MEMFREE_FLOOR_KB}kB AND $(basename "$RANKLOG") unwritten for >${LOG_STALE_SECONDS}s, both on the WALL CLOCK (GPU util logged, not triggered on); csv=$CSV pid=$PIDFILE stop=touch $STOPFILE selftest=$SELFTEST"

while : ; do
  [ -f "$STOPFILE" ] && stop_requested
  TICK=$(( TICK + 1 ))

  set_now
  read_memfree
  read_util
  read_log_age
  if container_present; then CONTAINER=1; else CONTAINER=0; fi

  # -------------------------------------------------------- the trigger logic
  # Wall clock only. Two terms, both read this tick; no streaks, no counters.
  #   MEM_LOW  : MemFree read, and below the floor.
  #   LOG_DEAD : log mtime read, and older than LOG_STALE_SECONDS.
  #   ARMED    : the container answers now, or this log has been seen to grow
  #              since we started (a stale leftover log never arms; a box too
  #              busy to fork `docker inspect` still fires).
  MEM_LOW=0
  [ -n "$MEM" ] && [ "$MEM" -lt "$MEMFREE_FLOOR_KB" ] && MEM_LOW=1
  LOG_DEAD=0
  [ -n "$LOG_AGE" ] && [ "$LOG_AGE" -gt "$LOG_STALE_SECONDS" ] && LOG_DEAD=1
  ARMED=0
  { [ "$CONTAINER" = 1 ] || [ "$LOG_GREW" = 1 ]; } && ARMED=1

  # LOW_SINCE: kept for the record in the csv, no longer the trigger.
  # low -> stamp it if unstamped; high -> clear it; unknown -> hold it.
  if [ -z "$MEM" ]; then
    STATE="unknown-hold"
  elif [ "$MEM_LOW" = 1 ]; then
    if [ -z "$LOW_SINCE" ]; then LOW_SINCE="$NOW"; STATE="low-armed"; else STATE="low-holding"; fi
  else
    if [ -n "$LOW_SINCE" ]; then STATE="high-cleared"; else STATE="high"; fi
    LOW_SINCE=""
  fi
  if [ -n "$LOW_SINCE" ]; then
    ELAPSED=$(( NOW - LOW_SINCE ))
    if [ "$ELAPSED" -lt 0 ]; then LOW_SINCE="$NOW"; ELAPSED=0; STATE="low-restamped"; fi
    iso_of LOW_ISO "$LOW_SINCE"
  else
    ELAPSED=0; LOW_ISO=""
  fi
  [ "$MEM_LOW" = 1 ] && [ "$LOG_DEAD" = 1 ] && [ "$ARMED" = 0 ] && STATE="$STATE/not-armed"

  printf '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n' \
    "$NOW_ISO" "$NOW" "${MEM:-unknown}" "${UTIL:-unknown}" \
    "${LOG_MTIME:--}" "${LOG_AGE:-unknown}" "$CONTAINER" "$LOG_GREW" \
    "$STATE" "${LOW_ISO:--}" "${LOW_SINCE:--}" "$ELAPSED" >> "$CSV"

  if [ "$MEM_LOW" = 1 ] && [ "$LOG_DEAD" = 1 ] && [ "$ARMED" = 1 ]; then
    fire
  fi

  if [ "$MAX_TICKS" -gt 0 ] && [ "$TICK" -ge "$MAX_TICKS" ]; then
    echo "$NOW_ISO selftest tick limit $MAX_TICKS reached; mem_low=$MEM_LOW log_dead=$LOG_DEAD armed=$ARMED low_since=${LOW_ISO:-none}; exiting 0"
    exit 0
  fi

  sleep "$TICK_SECONDS"
done
