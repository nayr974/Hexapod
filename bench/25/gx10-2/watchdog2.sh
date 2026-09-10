#!/usr/bin/env bash
# Task 25 rank 0 watchdog, TWO-PHASE. Replaces bench/25/gx10-2/watchdog.sh.
#
# WHY THIS IS A REWRITE. On 2026-09-10 the two-term form inherited from task 24
# was wrong on BOTH boxes, in opposite directions:
#   - gx10-1's fired at 16:27:18Z and killed a HEALTHY rank 1 mid-benchmark.
#     MemFree was 16 MB under the 2 GiB floor and its log had been quiet 244 s --
#     because a HEADLESS WORKER DOES NOT LOG WHILE SERVING. Silence is the
#     healthy state there. Task 24 calibrated 180 s on BOOT, where a worker logs
#     continuously through shard load; nobody re-derived it for serving.
#   - mine could not fire on a real stall, because a hung engine emits an
#     shm_broadcast line every 60 s and staleness never accumulates.
# Same category error, opposite outcomes, and neither term was measuring work.
#
# THE FLOOR WAS ALSO WRONG, measured on this box's own 1 Hz sampler:
#   serving window (614 rows): 100.0% below the 2 GiB floor, max MemFree 1.68 GiB
#   longest continuous stretch below the floor while perfectly healthy: 1001 s
# 2 GiB came from GLM in task 24. THIS configuration's normal operating point is
# 1.2-1.7 GiB free. A floor inside the normal range is a permanent "true" that
# hands the entire decision to the other term.
#
# WHAT IS SAFE, also measured here:
#   BOOT window (246 rows): head log max gap 42 s, mean 1.6 s. So during boot the
#   head really does talk continuously and a 600 s silence IS a genuine stall.
#   Longest below-floor stretch during boot: 151 s, well under 600.
# So the two-term form is sound for BOOT ON THE HEAD, and only there.
#
# HENCE TWO PHASES, and never both at once:
#   phase BOOT    : MemFree < 2 GiB AND log stale > 600 s     (task 24's form)
#   phase SERVING : "Avg generation throughput: 0.0 tokens/s" with Running > 0,
#                   sustained 120 s wall clock, regardless of memory or log age
# The switch is readiness. THIS IS THE PART THAT MATTERS: the boot form must
# DISARM at readiness. An idle head stops emitting throughput lines entirely --
# task 24 attempt 3 has a SIX HOUR silent stretch for exactly that reason -- and
# with MemFree permanently under the floor, leaving the boot form armed would
# kill a healthy idle pair after 600 s.
#
# The serving term reads a line only the HEAD emits, so the worker cannot
# self-diagnose: rank 1 runs with no serving watchdog at all.
#
#   watchdog2.sh <container-name> <outdir> <logfile>
set -uo pipefail
NAME="${1:?usage: watchdog2.sh <container> <outdir> <logfile>}"
OUT="${2:?}"; RLOG="${3:?}"
mkdir -p "$OUT"
MEMFREE_KB=2097152      # boot phase only
BOOT_HOLD=600
SERVE_HOLD=120
LOG="$OUT/watchdog2.log"
CID=""; phase=BOOT; first_bad=0; first_zero=0

say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >> "$LOG"; }
say "armed phase=BOOT: trip = MemFree<2GiB AND log stale >${BOOT_HOLD}s"
say "will switch to phase=SERVING on 'Application startup complete', then trip on 0.0 tok/s with Running>0 for ${SERVE_HOLD}s"

trip() {
  # never stop a container that is not the one we were armed for
  live=$(docker ps -q --filter "name=^${NAME}$" 2>/dev/null | head -1)
  if [ -n "$live" ] && [ "$live" != "$CID" ]; then
    say "REFUSING TO FIRE: name ${NAME} now resolves to $live, not the armed $CID."
    say "A newer container has taken the name; this watchdog is stale. Exiting."
    exit 0
  fi
  say "TRIPPED ($1)"
  say "capturing docker logs BEFORE stopping anything"
  docker logs "$CID" > "$OUT/rank0-at-trip.log" 2>&1 || true
  cp /proc/meminfo "$OUT/meminfo-at-trip.txt" 2>/dev/null || true
  nvidia-smi --query-gpu=utilization.gpu,power.draw --format=csv,noheader > "$OUT/gpu-at-trip.txt" 2>&1 || true
  say "captured $(grep -c '' "$OUT/rank0-at-trip.log" 2>/dev/null || echo 0) lines; stopping $CID by id"
  docker stop -t 30 "$CID" >>"$LOG" 2>&1 || true
  : > "$OUT/FIRED"
  exit 10
}

# TASK 26 ADDITION: exit when the subject is gone.
#
# On 2026-09-10 an attempt-1 watchdog outlived its own container and nearly shot
# attempt 2. Sequence: armed on the NAME, cached id adfa56f61b21; that container
# died at 19:07:50 and its log stopped; attempt 2 started at 19:13:35 with the
# SAME NAME and a NEW id; at 19:17:51 the stale watchdog tripped on 600 s of log
# silence + MemFree under 2 GiB (which was attempt 2 loading weights) and ran
# `docker stop` -- on the cached DEAD id, so it failed harmlessly with "No such
# container", 15 s before attempt 2 finished booting.
#
# It survived on the accident that it cached the id at arm time. Resolving by
# NAME at trip time would have found the LIVE pair and stopped it mid-boot.
# Container names are reused across attempts; ids are not. So:
#   * once a container has been seen, if it STOPS EXISTING this watchdog exits.
#     Its subject is gone; it has nothing left to protect and can only do harm.
#   * the id is verified against the name at trip time before anything is stopped.
# The real fix is still procedural -- stop the previous attempt's instrumentation
# by PID before arming the next -- but a watchdog should not depend on that.
while :; do
  now=$(date +%s)
  [ -z "$CID" ] && CID=$(docker ps -q --filter "name=^${NAME}$" 2>/dev/null | head -1)

  if [ -n "$CID" ] && ! docker inspect "$CID" >/dev/null 2>&1; then
    say "subject container $CID no longer exists -- exiting rather than outliving it"
    exit 0
  fi

  if [ "$phase" = BOOT ] && [ -f "$RLOG" ] && grep -q 'Application startup complete' "$RLOG" 2>/dev/null; then
    phase=SERVING; first_bad=0
    say "phase -> SERVING (readiness seen). Boot term DISARMED; an idle head is silent and must not trip it."
  fi

  if [ "$phase" = BOOT ]; then
    mf=$(awk '/^MemFree:/{print $2; exit}' /proc/meminfo)
    lm=$(stat -c %Y "$RLOG" 2>/dev/null || echo "$now"); age=$((now - lm))
    if [ "${mf:-0}" -lt "$MEMFREE_KB" ] && [ "$age" -ge "$BOOT_HOLD" ] && [ -n "$CID" ]; then
      trip "boot: MemFree ${mf} kB < 2 GiB AND log silent ${age}s"
    fi
  else
    # last throughput line the head emitted; only the head emits this
    last=$(grep -o 'Avg generation throughput: [0-9.]* tokens/s, Running: [0-9]* reqs' "$RLOG" 2>/dev/null | tail -1)
    tok=$(printf '%s' "$last" | sed -nE 's/.*throughput: ([0-9.]+) tokens.*/\1/p')
    run=$(printf '%s' "$last" | sed -nE 's/.*Running: ([0-9]+) reqs.*/\1/p')
    if [ "${tok:-1}" = "0.0" ] && [ "${run:-0}" -gt 0 ] 2>/dev/null; then
      [ "$first_zero" -eq 0 ] && { first_zero=$now; say "serving: 0.0 tok/s with Running=${run} -- holding, will trip at ${SERVE_HOLD}s"; }
      held=$((now - first_zero))
      [ "$held" -ge "$SERVE_HOLD" ] && [ -n "$CID" ] && trip "serving: 0.0 tok/s with Running=${run} for ${held}s"
    else
      [ "$first_zero" -ne 0 ] && say "serving: throughput recovered (${tok:-?} tok/s), cleared"
      first_zero=0
    fi
  fi

  if [ $((now % 60)) -lt 1 ]; then
    say "ok phase=$phase: MemFree=$(awk '/^MemFree:/{print $2; exit}' /proc/meminfo) kB, cid=${CID:-none}"
  fi
  sleep 1
done
