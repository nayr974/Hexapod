#!/usr/bin/env bash
# Task 07 Part A, step 3d: the cold start a third time, with a 1 Hz MemFree sampler
# beside it, to put a number on the CUDA-context OOM that killed the TTS
# container's first attempt in run 1 (09-cold-start-network-down.txt).
# Sampler: bench/05/engines/fish_omni/memsample.sh, unmodified.
set -u
R=/home/ryan/Repos/Hexapod
P=$R/bench/07/logs/partA
OUT=$P/11-cold-start-run3-with-fadvise.txt
TSV=$P/11-memfree-run3.tsv
rec() { bash "$P/rec.sh" "$OUT" "$@"; }
: > "$OUT"
cat >> "$OUT" <<'HDR'
# Task 07 Part A, step 3d: COLD START, RUN 3 -- THE SAME CHAIN WITH THE FADVISE
# ExecStartPre IN PLACE, 1 Hz MemFree sampler beside it.
#
# Units are identical to run 2 except for edit 2 to tts-qwen3-vc.service:
# one `-`-prefixed ExecStartPre, last in the chain, running
# deploy/drop-pagecache.py (posix_fadvise DONTNEED over the HF checkpoints).
# What this run has to show: tts NRestarts=0, i.e. no CUDA-context OOM, and a
# cold-start total in the same range as runs 1 and 2.
HDR

rec date -Ins
echo "===== STOP IN REVERSE =====" >> "$OUT"
rec systemctl --user stop tts-qwen3-vc
rec systemctl --user stop tier-b-vllm
rec systemctl --user stop tier-a-vllm
rec bash -c "systemctl --user is-active tier-a-vllm tier-b-vllm tts-qwen3-vc; true"
rec bash -c "ss -ltnp | grep -E ':8000|:8004|:8013' || echo 'ports free'"
rec free -h
rec bash -c "grep -E 'MemFree|MemAvailable|Cached:|SwapFree' /proc/meminfo"

bash "$R/bench/05/engines/fish_omni/memsample.sh" "$TSV" &
MS=$!
echo "memsample.sh pid $MS -> $TSV" | tee -a "$OUT"

echo "===== THE COLD START, RUN 2 =====" >> "$OUT"
T0=$(date +%s)
rec date -Ins
echo "t0 epoch = $T0" | tee -a "$OUT"
rec bash -c "systemctl --user start tier-a-vllm tier-b-vllm tts-qwen3-vc >>$P/11-systemctl-start.txt 2>&1 &
             echo \"one start command issued for all three units\""
bash "$P/rec.sh" "$OUT" bash "$P/wait_health.sh" 8000 "$T0" tier-a 480
TA=$(date +%s)
bash "$P/rec.sh" "$OUT" bash "$P/wait_health.sh" 8004 "$T0" tier-b 300
TB=$(date +%s)
bash "$P/rec.sh" "$OUT" bash "$P/wait_health.sh" 8013 "$T0" tts 240
T3=$(date +%s)
{
  echo "PER-ENGINE, from the single start command:"
  echo "  tier-a  /health 200 at t+$((TA - T0)) s"
  echo "  tier-b  /health 200 at t+$((TB - T0)) s"
  echo "  tts     /health 200 at t+$((T3 - T0)) s"
  echo "TOTAL: $((T3 - T0)) s"
} | tee -a "$OUT"
sleep 5
kill "$MS" 2>/dev/null
rec bash -c "systemctl --user show tts-qwen3-vc -p NRestarts -p MainPID -p ActiveState"
rec bash -c "for p in 8000 8004 8013; do printf '%s ' \$p; curl -s -o /dev/null -w '%{http_code}\n' -m 5 http://127.0.0.1:\$p/health; done"
rec free -h
rec bash -c "grep -E 'MemTotal|MemFree|MemAvailable|Cached:|SwapTotal|SwapFree' /proc/meminfo"
rec nvidia-smi --query-compute-apps=pid,used_memory --format=csv
rec date -Ins
touch "$P/.run3-done"
