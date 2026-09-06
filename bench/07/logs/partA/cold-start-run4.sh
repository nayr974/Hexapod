#!/usr/bin/env bash
# Task 07, follow-up pass to Part A: THE SAME COLD START AS RUN 3, after the
# three units were enabled and their stdout/stderr moved out of the bench tree
# into ~/.local/state/hexapod/log/.
#
# Derived from cold-start-run3.sh with four differences and no others:
#   a. it writes 41-* instead of 11-*, so run 3's record is untouched
#   b. each stop is timed individually (run 3 timed only the starts)
#   c. it checks the three new log files are being written, and that nothing
#      new appears under bench/
#   d. it records MainPIDs and /health at the end
# Everything about the measurement is the same: one `systemctl --user start`
# for all three units, ordering left to After= and the units' own /health
# ExecStartPre barriers, 1 Hz /health polling by wait_health.sh from a single
# t0, and bench/05/engines/fish_omni/memsample.sh sampling MemFree beside it.
set -u
R=/home/ryan/Repos/Hexapod
P=$R/bench/07/logs/partA
OUT=$P/41-cold-start-run4.txt
TSV=$P/41-memfree-run4.tsv
LOGD=/home/ryan/.local/state/hexapod/log
rec() { bash "$P/rec.sh" "$OUT" "$@"; }
: > "$OUT"
cat >> "$OUT" <<'HDR'
# Task 07, follow-up to Part A: COLD START RUN 4 -- units ENABLED, logging moved
# to ~/.local/state/hexapod/log/. Same chain, same method as run 3
# (11-cold-start-run3-with-fadvise.txt), which is the number to compare against:
#   run 3   tier-a t+178 s, tier-b t+274 s, tts t+310 s, total 310 s, NRestarts 0
HDR

rec date -Ins
rec bash -c "systemctl --user is-enabled tier-a-vllm tier-b-vllm tts-qwen3-vc; true"
rec bash -c "systemctl --user show tier-a-vllm tier-b-vllm tts-qwen3-vc -p Id -p MainPID -p ActiveState"

echo "===== STOP IN REVERSE, EACH TIMED =====" >> "$OUT"
for u in tts-qwen3-vc tier-b-vllm tier-a-vllm; do
  t=$(date +%s)
  rec systemctl --user stop "$u"
  d=$(( $(date +%s) - t ))
  { echo "STOP $u took ${d} s"; grep -E 'MemFree|MemAvailable' /proc/meminfo; } | tee -a "$OUT"
  echo | tee -a "$OUT"
done
rec bash -c "systemctl --user is-active tier-a-vllm tier-b-vllm tts-qwen3-vc; true"
rec bash -c "ss -ltnp | grep -E ':8000|:8004|:8013' || echo 'ports free'"
rec bash -c "sg docker -c '/usr/bin/docker ps --format \"{{.Names}} {{.Image}}\"' | grep -q qwen3-tts-vc && echo 'CONTAINER STILL UP' || echo 'no qwen3-tts-vc container'"
rec free -h
rec bash -c "grep -E 'MemTotal|MemFree|MemAvailable|Cached:|SwapFree' /proc/meminfo"
rec nvidia-smi --query-compute-apps=pid,used_memory --format=csv

bash "$R/bench/05/engines/fish_omni/memsample.sh" "$TSV" &
MS=$!
echo "memsample.sh pid $MS -> $TSV" | tee -a "$OUT"

echo "===== THE COLD START, RUN 4 =====" >> "$OUT"
T0=$(date +%s)
rec date -Ins
echo "t0 epoch = $T0" | tee -a "$OUT"
rec bash -c "systemctl --user start tier-a-vllm tier-b-vllm tts-qwen3-vc >>$P/41-systemctl-start.txt 2>&1 &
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

echo "===== WHERE IT LOGGED =====" >> "$OUT"
rec bash -c "ls -la $LOGD"
rec bash -c "for f in tier-a-vllm tier-b-vllm tts-qwen3-vc; do echo \"--- \$f.log: \$(wc -l < $LOGD/\$f.log) lines, \$(stat -c %s $LOGD/\$f.log) bytes, mtime \$(stat -c %y $LOGD/\$f.log) ---\"; tail -3 $LOGD/\$f.log; done"
rec bash -c "cd $R && git status --short bench/ ; echo '[end of git status bench/ output]'"
rec bash -c "cd $R && git status --short bench/01 bench/02 bench/03 bench/04 bench/05 bench/06; echo '[end of git status bench/01-06 output]'"

echo "===== FINAL STATE =====" >> "$OUT"
rec bash -c "systemctl --user show tier-a-vllm tier-b-vllm tts-qwen3-vc -p Id -p MainPID -p ActiveState -p NRestarts -p UnitFileState -p ExecMainStartTimestamp"
rec bash -c "for p in 8000 8004 8013; do printf '%s ' \$p; curl -s -o /dev/null -w '%{http_code}\n' -m 5 http://127.0.0.1:\$p/health; done"
rec free -h
rec bash -c "grep -E 'MemTotal|MemFree|MemAvailable|Cached:|SwapTotal|SwapFree' /proc/meminfo"
rec nvidia-smi --query-compute-apps=pid,used_memory --format=csv
rec date -Ins
touch "$P/.run4-done"
