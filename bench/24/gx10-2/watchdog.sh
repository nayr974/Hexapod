#!/usr/bin/env bash
# Task 24 attempt 2: the abort that should have fired at 05:14Z on attempt 1.
#
# Attempt 1 wedged inside FlashInfer autotuning with MemFree at 0.8 GiB and the
# GPU at 0% for twenty-two minutes, and the only thing that ended it was Ryan
# holding the power button. This exists so that never happens again.
#
# THE CONDITION IS A CONJUNCTION, HELD FOR 60 SECONDS, and both halves matter:
#   - MemFree under 2 GiB alone is NORMAL here during shard load. Attempt 1's
#     sampler caught it at 0.67 GiB at 05:12:07 while the GPU was still working.
#   - GPU at 0% alone is NORMAL between phases; the longest legitimate idle gap
#     in attempt 1's log was 12 s, between kernel_warmup and the autotuner.
# Only both together mean the driver is refusing allocations and nothing will
# progress.
#
# 60 s -> 180 s, 2026-09-08 06:23Z, mid-attempt-2, on the planning session's
# ruling. The 60 s was mine and it was calibrated on bad evidence: attempt 1's
# longest OBSERVED healthy idle gap was 12 s, but attempt 1 starved before
# TileLang finished, so 12 s was a floor and not a maximum. Attempt 2's
# healthy boot produced a 59-SECOND gap -- MemFree 1.05-1.69 GiB with the GPU
# at 0% while TileLang compiled kernels on the CPU -- and the watchdog reset
# at 59 of 60. One more tick and it would have killed a good boot.
#
# 180 s still catches the real thing with an order of magnitude to spare:
# attempt 1's wedge lasted TWENTY-TWO MINUTES. The asymmetry is what decides
# it -- a late abort costs two extra minutes, a false abort costs the bench,
# because two failures is the recipe's own limit.
#
# On fire: write the reason, capture docker logs to a file BEFORE stopping
# anything (attempt 1's TTS lesson -- a container removed is a log gone), stop
# the container BY ID, and tell the other worker so it stops its rank too.
#
#   bench/24/gx10-2/watchdog.sh <container-id> <outdir>
set -uo pipefail

# Takes the container NAME, because the watchdog must be armed BEFORE the rank
# launches and the id does not exist until then. It resolves the name to the
# real id as soon as the container appears and stops THAT id, so the "stop by
# id, never by pattern" rule still holds at the moment it matters.
NAME="${1:?usage: watchdog.sh <container-name> <outdir>}"
OUT="${2:?usage: watchdog.sh <container-name> <outdir>}"
mkdir -p "$OUT"
CID=""
MEMFREE_KB=2097152      # 2 GiB
HOLD=180                # consecutive seconds
LOG="$OUT/watchdog.log"

say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$LOG"; }
say "watchdog armed: name=$NAME trip=MemFree<2GiB AND gpu==0% for ${HOLD}s"

streak=0
while :; do
  # resolve the name to an id once the container exists, and hold that id
  if [ -z "$CID" ]; then
    CID=$(sg docker -c "docker ps -q --filter name=^${NAME}$" 2>/dev/null | head -1)
    [ -n "$CID" ] && say "container appeared: id=$CID"
  fi

  mf=$(awk '/^MemFree:/{print $2}' /proc/meminfo)
  gu=$(nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>/dev/null | tr -d ' ')
  [ -z "$gu" ] && gu=-1          # unreadable: do NOT count toward the streak
  if [ "$mf" -lt "$MEMFREE_KB" ] && [ "$gu" = "0" ]; then
    streak=$((streak+1))
  else
    if [ "$streak" -gt 0 ]; then say "streak reset at ${streak}s (MemFree=${mf}kB gpu=${gu}%)"; fi
    streak=0
  fi

  # Do not trip before the container exists: an idle GPU and low MemFree before
  # launch is just the box sitting there, not a dead boot.
  if [ "$streak" -ge "$HOLD" ] && [ -n "$CID" ]; then
    say "TRIPPED: MemFree=${mf} kB (<2 GiB) and gpu=0% for ${streak}s -- the boot is dead"
    say "capturing docker logs BEFORE stopping anything"
    sg docker -c "docker logs $CID" > "$OUT/rank0-docker-at-trip.log" 2>&1 || true
    say "captured $(grep -c '' "$OUT/rank0-docker-at-trip.log" 2>/dev/null || echo 0) lines"
    cp /proc/meminfo "$OUT/meminfo-at-trip.txt" 2>/dev/null || true
    nvidia-smi > "$OUT/nvidia-smi-at-trip.txt" 2>&1 || true
    say "stopping container $CID by id"
    sg docker -c "docker stop -t 30 $CID" >>"$LOG" 2>&1 || true
    say "stopped; tell gx10-1 to stop its rank"
    exit 10
  fi
  sleep 1
done
