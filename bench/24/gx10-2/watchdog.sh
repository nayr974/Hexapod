#!/usr/bin/env bash
# Task 24 attempt 3: the abort, rewritten on WALL CLOCK after attempt 2.
#
# WHY THIS IS A REWRITE AND NOT A TWEAK. Attempt 2's watchdog held its trip
# condition for twelve minutes and never fired. It counted loop ITERATIONS and
# assumed one iteration was one second -- but the starvation it exists to catch
# is exactly what stops a process being scheduled. The sampler beside it,
# intending 1 Hz, logged 06:25:12, 06:25:18, 06:30:33, 06:37:03. A tick-counting
# watchdog needing 180 consecutive ticks managed a handful in twenty-five
# minutes, and the power button was the abort again.
#
# So: remember WHEN the bad condition first became true and fire on elapsed
# wall-clock seconds. On attempt 2's trace this fires at 06:28:06 having ticked
# perhaps five times.
#
# WHY STALENESS AND NOT MEMORY ALONE (planning session's ruling, attempt 3).
# Dropping the KV pin to 3.0 GiB returns ~1.1 GiB, so a HEALTHY boot may now sit
# at ~1.8 GiB free -- under the 2 GiB line, permanently. A memory-only trip would
# abort a boot that is working. The honest signal for a wedge is that the engine
# has stopped SAYING anything: attempt 2's last log line was 06:25:05 and nothing
# followed for twenty-five minutes, while attempt 2's healthy phase wrote lines
# continuously. So the trip is now:
#
#     MemFree < 2 GiB  AND  the rank log has not been written for 180 s
#
# It measures progress rather than pressure. On attempt 1 and attempt 2 it fires;
# on a boot that is still writing it cannot fire at all, whatever the memory does.
# `stat` on a local file needs no daemon and no GPU tool, so it keeps working
# when everything else is starving -- the property attempt 2's watchdog lacked.
#
# WHY NO GPU CONDITION. Two reasons, one measured.
#   1. `nvidia-smi` blocks under the same memory pressure, so the GPU term
#      cannot be read exactly when it matters -- the guard depended on the thing
#      it was guarding against.
#   2. It is not needed. Measured on attempt 2's own 952 samples:
#        healthy boot (launch -> 06:25:05): longest continuous MemFree<2GiB = 65 s
#        wedged        (06:25:06 onward)  : 717 s and still going when sampling died
#      180 s sits 2.8x above the worst healthy run and well inside the wedge.
#      The GPU term was carrying the false-positive risk that the 65 s figure
#      now rules out on its own.
#
# The loop allocates as little as possible and calls no GPU tool, so it keeps
# ticking when everything else is starving. That is the whole point.
#
#   bench/24/gx10-2/watchdog.sh <container-name> <outdir>
set -uo pipefail

NAME="${1:?usage: watchdog.sh <container-name> <outdir> <logfile>}"
OUT="${2:?usage: watchdog.sh <container-name> <outdir> <logfile>}"
RLOG="${3:?usage: watchdog.sh <container-name> <outdir> <logfile>}"
mkdir -p "$OUT"
MEMFREE_KB=2097152      # 2 GiB
HOLD=180                # WALL-CLOCK seconds, not ticks
LOG="$OUT/watchdog.log"
CID=""
first_bad=0

say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >> "$LOG"; }
say "armed (wall clock): name=$NAME log=$RLOG trip=MemFree<2GiB AND log stale >${HOLD}s"

while :; do
  now=$(date +%s)
  mf=$(awk '/^MemFree:/{print $2; exit}' /proc/meminfo)

  if [ -z "$CID" ]; then
    CID=$(sg docker -c "docker ps -q --filter name=^${NAME}$" 2>/dev/null | head -1)
    [ -n "$CID" ] && say "container appeared: id=$CID"
  fi

  # log age: 0 if the file is missing, so a missing log never trips on its own
  lm=$(stat -c %Y "$RLOG" 2>/dev/null || echo "$now")
  age=$((now - lm))

  if [ "${mf:-0}" -lt "$MEMFREE_KB" ] && [ "$age" -ge "$HOLD" ] && [ -n "$CID" ]; then
    if [ "$first_bad" -eq 0 ]; then first_bad=$now; fi
    if true; then
      say "TRIPPED: MemFree ${mf} kB below 2 GiB AND rank log silent for ${age}s"
      say "capturing docker logs BEFORE stopping anything"
      sg docker -c "docker logs $CID" > "$OUT/rank0-at-trip.log" 2>&1 || true
      say "captured $(grep -c '' "$OUT/rank0-at-trip.log" 2>/dev/null || echo 0) lines"
      cp /proc/meminfo "$OUT/meminfo-at-trip.txt" 2>/dev/null || true
      say "stopping container $CID by id"
      sg docker -c "docker stop -t 30 $CID" >>"$LOG" 2>&1 || true
      say "stopped -- gx10-1 should stop its rank too"
      : > "$OUT/FIRED"
      exit 10
    fi
  fi

  # a heartbeat every 60 s, so silence in this log means the watchdog died and
  # not that all was well
  if [ $((now % 60)) -lt 1 ]; then
    say "ok: MemFree=${mf} kB, log age ${age}s, cid=${CID:-none}"
  fi
  sleep 1
done
