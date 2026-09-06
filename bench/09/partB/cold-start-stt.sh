#!/usr/bin/env bash
# Task 09 Part B: cold start of stt-nemo-speech.service, measured the way task
# 07 Part A measured the three engine units -- one `systemctl --user start`,
# 1 Hz /health polling by wait_health.sh from a single t0, MemFree sampled at
# 1 Hz beside it by bench/05/engines/fish_omni/memsample.sh, MemFree and the
# per-process GPU table recorded before and after.
#
# The three engine units stay UP throughout: this is the fourth unit joining a
# live chain, not a chain cold start.
set -u
R=/home/ryan/Repos/Hexapod
P=$R/bench/09/partB
OUT=$P/20-cold-start-stt.txt
TSV=$P/20-memfree-stt.tsv
LOGD=/home/ryan/.local/state/hexapod/log
rec() { bash "$P/rec.sh" "$OUT" "$@"; }
: > "$OUT"
cat >> "$OUT" <<'HDR'
# Task 09 Part B: COLD START of stt-nemo-speech.service.
# First start this unit has ever had from systemd. Tier A, Tier B and the TTS
# container are up and are not touched. Compare with the hand-started smoke in
# 10-smoke-serve.txt (same binary, same flags but batching, no barrier, no
# check-models, no unit).
HDR

rec date -Ins
rec bash -c "systemctl --user is-active tier-a-vllm tier-b-vllm tts-qwen3-vc; true"
rec bash -c "systemctl --user show stt-nemo-speech -p Id -p ActiveState -p UnitFileState -p NRestarts"
rec bash -c "ss -ltn | grep -E ':18801' || echo 'port 18801 free'"
rec free -h
rec bash -c "grep -E 'MemTotal|MemFree|MemAvailable|Cached:|SwapFree' /proc/meminfo"
rec nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv

bash "$R/bench/05/engines/fish_omni/memsample.sh" "$TSV" &
MS=$!
echo "memsample.sh pid $MS -> $TSV" | tee -a "$OUT"

echo "===== THE COLD START =====" >> "$OUT"
T0=$(date +%s)
rec date -Ins
echo "t0 epoch = $T0" | tee -a "$OUT"
rec bash -c "systemctl --user start stt-nemo-speech >>$P/20-systemctl-start.txt 2>&1 &
             echo 'start command issued'"
bash "$P/rec.sh" "$OUT" bash "$P/wait_health.sh" 18801 "$T0" stt 300
T1=$(date +%s)
echo "STT /health 200 at t+$((T1 - T0)) s from the start command" | tee -a "$OUT"
sleep 5
kill "$MS" 2>/dev/null

echo "===== AFTER =====" >> "$OUT"
rec bash -c "systemctl --user show stt-nemo-speech -p Id -p MainPID -p ActiveState -p SubState -p NRestarts -p UnitFileState -p ExecMainStartTimestamp"
rec bash -c "curl -s -m 5 http://127.0.0.1:18801/health; echo; curl -s -m 5 http://127.0.0.1:18801/ready; echo; curl -s -m 5 http://127.0.0.1:18801/v1/models; echo"
rec bash -c "ss -ltnp | grep 18801 || echo 'NOT LISTENING'"
rec free -h
rec bash -c "grep -E 'MemTotal|MemFree|MemAvailable|Cached:|SwapFree' /proc/meminfo"
rec nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
rec bash -c "echo '--- MemFree around the start, 1 Hz ---'; cat $TSV | awk -F'\t' 'NR==1{print;next}{printf \"%s\t%.2f GiB\t%.2f GiB\n\", \$1, \$2/1048576, \$3/1048576}'"
rec bash -c "ls -la $LOGD"
rec bash -c "echo '--- stt-nemo-speech.log ---'; cat $LOGD/stt-nemo-speech.log"
rec bash -c "cd $R && git status --short bench/01 bench/02 bench/03 bench/04 bench/05 bench/06 bench/07 bench/08; echo '[end]'"
rec date -Ins
