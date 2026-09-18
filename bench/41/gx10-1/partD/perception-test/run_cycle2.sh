#!/usr/bin/env bash
# Cycle 2 of the perception test: a second off/on pair, so the A/B/C sequence
# becomes on,off,on,off,on and the effect can be told from time drift.
# Phase E waits 150 s after the restart before benching, because phase C began
# 23 s after perception's start and may have measured its TensorRT warm-up.
set -u
BASE=/home/ryan/Repos/Hexapod/bench/41/gx10-1/partD/perception-test
BENCH=/home/ryan/Repos/Hexapod/bench/41/gx10-1/partD/arm1/decode_bench_arm1.py
ARMSRC="task 41 Part D perception test cycle 2: same running container as arm 1 (b382dd599e4a), engine not restarted or re-flagged"
LOG=$BASE/driver-cycle2.log
mkdir -p "$BASE/phaseD-perception-off" "$BASE/phaseE-perception-on"

ts() { date -u +%Y-%m-%dT%H:%M:%SZ; }
say() { echo "[$(ts)] $*" >> "$LOG"; echo "[$(ts)] $*"; }

restore_perception() {
  rc=$?
  say "TRAP: ensuring perception is running (exit $rc)"
  systemctl --user start perception >>"$LOG" 2>&1
  systemctl --user is-active perception >>"$LOG" 2>&1
}
trap restore_perception EXIT INT TERM

gpu_idle() {
  local out=$1
  timeout 13 nvidia-smi --query-gpu=utilization.gpu,power.draw,clocks.sm \
        --format=csv,noheader -l 1 > "$out" 2>&1 || true
  head -12 "$out" > "$out.tmp" && mv "$out.tmp" "$out"
  nvidia-smi --query-compute-apps=pid,used_memory --format=csv >> "$out" 2>&1
  cat "$out" >> "$LOG"
}

phase() {
  local dir=$BASE/$1 label=$2
  say "PHASE $label: bench starting"
  python3 "$BENCH" --runs 3 --out-dir "$dir" --arm mtp-off --arm-source "$ARMSRC" \
      > "$dir/decode-bench.out" 2>&1
  say "PHASE $label: bench exit $?"
  grep -A4 "^workload   clean" "$dir/decode-bench.out" >> "$LOG"
}

say "==== cycle 2 begins; perception: $(systemctl --user is-active perception)"

say "STOPPING PERCEPTION NOW (cycle 2)"
systemctl --user stop perception >>"$LOG" 2>&1
say "perception is now: $(systemctl --user is-active perception)"
gpu_idle "$BASE/phaseD-perception-off/gpu-idle.txt"
phase phaseD-perception-off D

say "STARTING PERCEPTION AGAIN (cycle 2)"
systemctl --user start perception >>"$LOG" 2>&1
say "perception is now: $(systemctl --user is-active perception)"
say "settling 150 s before phase E so the TensorRT warm-up is not what is measured"
timeout 150 tail -f /dev/null || true
say "settled; perception: $(systemctl --user is-active perception)"
gpu_idle "$BASE/phaseE-perception-on/gpu-idle.txt"
PIDE=$(nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader | awk -F, '$2+0 < 5000 && $2+0 > 500 {print $1}' | tail -1)
if [ -n "${PIDE:-}" ] && [ -d "/proc/$PIDE" ]; then
  hz=$(getconf CLK_TCK)
  a=$(awk '{print $14+$15}' "/proc/$PIDE/stat")
  timeout 10 tail -f /dev/null || true
  b=$(awk '{print $14+$15}' "/proc/$PIDE/stat")
  echo "pid=$PIDE delta=$((b-a)) ticks over 10 s -> $(awk -v d=$((b-a)) -v hz="$hz" 'BEGIN{printf "%.1f", d/hz*10}')% of one core" \
     > "$BASE/phaseE-perception-on/perception-cpu.txt"
  cat "$BASE/phaseE-perception-on/perception-cpu.txt" >> "$LOG"
fi
phase phaseE-perception-on E

say "==== cycle 2 done; perception: $(systemctl --user is-active perception)"
