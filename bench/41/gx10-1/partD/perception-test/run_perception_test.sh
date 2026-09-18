#!/usr/bin/env bash
# Task 41 Part D, perception test: does stopping perception return the decode
# rate to results 28's 24.9 tok/s?  Instrument is arm 1's script, unmodified and
# not copied -- it is invoked in place from ../arm1/.
#
# THE NON-NEGOTIABLE: perception must be running when this script exits, whatever
# happens.  The trap below runs on EXIT, INT, TERM and ERR.
set -u
BASE=/home/ryan/Repos/Hexapod/bench/41/gx10-1/partD/perception-test
BENCH=/home/ryan/Repos/Hexapod/bench/41/gx10-1/partD/arm1/decode_bench_arm1.py
ARMSRC="task 41 Part D perception test: same running container as arm 1 (b382dd599e4a, qwen38-flash, started 2026-09-11T15:53:54Z, restarts=0), engine not restarted or re-flagged"
LOG=$BASE/driver.log

ts() { date -u +%Y-%m-%dT%H:%M:%SZ; }
say() { echo "[$(ts)] $*" | tee -a "$LOG"; }

restore_perception() {
  rc=$?
  say "TRAP: ensuring perception is running (exit code $rc)"
  systemctl --user start perception >>"$LOG" 2>&1
  for i in 1 2 3 4 5 6 7 8 9 10; do
    st=$(systemctl --user is-active perception 2>&1)
    if [ "$st" = "active" ]; then say "TRAP: perception is $st"; break; fi
    say "TRAP: perception is $st, waiting"
    timeout 2 tail -f /dev/null || true
  done
  systemctl --user is-active perception | tee -a "$LOG"
}
trap restore_perception EXIT INT TERM

gpu_idle() {   # 12 samples, ~1 s apart, engine idle
  local out=$1
  say "GPU idle sample -> $out"
  timeout 13 nvidia-smi --query-gpu=utilization.gpu,power.draw,clocks.sm \
        --format=csv,noheader -l 1 > "$out" 2>&1 || true
  head -12 "$out" > "$out.tmp" && mv "$out.tmp" "$out"
  nvidia-smi --query-compute-apps=pid,used_memory --format=csv >> "$out" 2>&1
  cat "$out" | tee -a "$LOG"
}

perc_cpu() {   # % of one core over a 10 s window, from /proc/<pid>/stat deltas
  local out=$1 pid=$2
  if [ ! -d "/proc/$pid" ]; then say "perception pid $pid not present, no cpu sample"; return; fi
  local a b hz
  hz=$(getconf CLK_TCK)
  a=$(awk '{print $14+$15}' "/proc/$pid/stat")
  timeout 10 tail -f /dev/null || true
  b=$(awk '{print $14+$15}' "/proc/$pid/stat" 2>/dev/null || echo "$a")
  echo "pid=$pid utime+stime delta=$((b-a)) ticks over 10 s, CLK_TCK=$hz -> $(awk -v d=$((b-a)) -v hz="$hz" 'BEGIN{printf "%.1f", d/hz*10}')% of one core" | tee -a "$out" | tee -a "$LOG"
}

phase() {      # $1 = dir, $2 = label
  local dir=$BASE/$1 label=$2
  say "PHASE $label: bench starting, out-dir $dir"
  python3 "$BENCH" --runs 3 --out-dir "$dir" --arm mtp-off --arm-source "$ARMSRC" \
      > "$dir/decode-bench.out" 2>&1
  say "PHASE $label: bench exit $?"
  tail -8 "$dir/decode-bench.out" | tee -a "$LOG"
}

say "==== perception test begins; perception state now: $(systemctl --user is-active perception)"
PPID_GPU=$(nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader | awk -F, '$2+0 < 5000 && $2+0 > 500 {print $1}' | tail -1)
say "perception gpu pid candidate: $PPID_GPU (cgroup: $(tr '\n' ' ' < /sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/perception.service/cgroup.procs))"

# ---- Phase A: perception running -------------------------------------------
gpu_idle "$BASE/phaseA-perception-on/gpu-idle.txt"
perc_cpu "$BASE/phaseA-perception-on/perception-cpu.txt" "$PPID_GPU"
phase phaseA-perception-on A

# ---- Stop perception --------------------------------------------------------
say "STOPPING PERCEPTION NOW"
systemctl --user stop perception >>"$LOG" 2>&1
say "perception is now: $(systemctl --user is-active perception)"
systemctl --user status perception --no-pager 2>&1 | head -12 | tee -a "$LOG"
nvidia-smi --query-compute-apps=pid,used_memory --format=csv 2>&1 | tee -a "$LOG"
date -u +%Y-%m-%dT%H:%M:%SZ > "$BASE/perception-stopped-at.txt"

gpu_idle "$BASE/phaseB-perception-off/gpu-idle.txt"
phase phaseB-perception-off B

# ---- Start perception again -------------------------------------------------
say "STARTING PERCEPTION AGAIN"
systemctl --user start perception >>"$LOG" 2>&1
date -u +%Y-%m-%dT%H:%M:%SZ > "$BASE/perception-started-at.txt"
say "perception is now: $(systemctl --user is-active perception)"
systemctl --user status perception --no-pager 2>&1 | head -12 | tee -a "$LOG"
PPID2=$(nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader | awk -F, '$2+0 < 5000 && $2+0 > 500 {print $1}' | tail -1)
say "perception gpu pid after restart: $PPID2"

gpu_idle "$BASE/phaseC-perception-back/gpu-idle.txt"
perc_cpu "$BASE/phaseC-perception-back/perception-cpu.txt" "$PPID2"
phase phaseC-perception-back C

say "==== perception test done; perception: $(systemctl --user is-active perception)"
