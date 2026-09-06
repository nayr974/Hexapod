#!/usr/bin/env bash
# Task 07 Part A, step 4: `systemctl --user restart tier-a-vllm` with Tier B and
# the TTS engine live, and what happens to them.
set -u
R=/home/ryan/Repos/Hexapod
P=$R/bench/07/logs/partA
OUT=$P/12-restart-tier-a.txt
rec() { bash "$P/rec.sh" "$OUT" "$@"; }
: > "$OUT"
cat >> "$OUT" <<'HDR'
# Task 07 Part A, step 4: RESTART TIER A UNDER A LIVE TIER B AND TTS.
#
# The questions, from the brief and from task 02's prediction:
#   1. do Tier B and the TTS engine keep answering /health throughout?
#   2. does either log an error?
#   3. does Tier B's KV pool change? It cannot: vLLM sizes the pool once, at
#      profile time, and Tier B is not being restarted -- so it holds a pool
#      sized against the OLD Tier A. Task 02 called this the stale-pool risk.
#   4. does Requires= take the TTS engine down with Tier A? It should not:
#      tts-qwen3-vc.service has Requires=tier-b-vllm.service, and
#      tier-b-vllm.service ships its Requires=tier-a-vllm.service COMMENTED OUT.
#   5. how long does Tier A take to come back, and what pool does it get now
#      that Tier B (~22 GiB) and the TTS container (~5.6 GiB) are resident at
#      its profile time?
HDR

rec date -Ins
echo "===== BEFORE =====" >> "$OUT"
rec bash -c "systemctl --user show tier-a-vllm tier-b-vllm tts-qwen3-vc -p Names -p MainPID -p ActiveState -p SubState -p NRestarts"
rec bash -c "for p in 8000 8004 8013; do printf '%s ' \$p; curl -s -o /dev/null -w '%{http_code}\n' -m 5 http://127.0.0.1:\$p/health; done"
rec bash -c "grep -nE 'Available KV cache memory|GPU KV cache size|Maximum concurrency' $R/bench/02/logs/vllm-b-systemd.log | tail -4"
rec bash -c "grep -nE 'Available KV cache memory|GPU KV cache size|Maximum concurrency' $R/bench/01/logs/vllm-systemd.log | tail -4"
rec bash -c "wc -l $R/bench/02/logs/vllm-b-systemd.log"
B_LINES=$(wc -l < "$R/bench/02/logs/vllm-b-systemd.log")
rec free -h
rec nvidia-smi --query-compute-apps=pid,used_memory --format=csv

echo "===== THE RESTART =====" >> "$OUT"
T0=$(date +%s)
rec date -Ins
echo "t0 epoch = $T0" | tee -a "$OUT"
( systemctl --user restart tier-a-vllm; echo "restart command returned at $(date -Is), t+$(( $(date +%s) - T0 )) s" >> "$OUT" ) &
RP=$!

# 2 Hz watch of Tier B and TTS while Tier A is down and coming back.
echo "--- Tier B (:8004) and TTS (:8013) /health during the restart, 2 s cadence ---" >> "$OUT"
{
  printf '%-26s %6s %6s %6s\n' "iso" ":8000" ":8004" ":8013"
  for i in $(seq 1 160); do
    a=$(curl -s -o /dev/null -w '%{http_code}' -m 2 http://127.0.0.1:8000/health)
    b=$(curl -s -o /dev/null -w '%{http_code}' -m 2 http://127.0.0.1:8004/health)
    t=$(curl -s -o /dev/null -w '%{http_code}' -m 2 http://127.0.0.1:8013/health)
    printf '%-26s %6s %6s %6s\n' "$(date -Is)" "$a" "$b" "$t"
    [ "$a" = "200" ] && break
    sleep 2
  done
} | tee -a "$OUT"
TA=$(date +%s)
echo "tier-a /health 200 again at t+$((TA - T0)) s from the restart command" | tee -a "$OUT"
wait "$RP" 2>/dev/null

echo "===== AFTER =====" >> "$OUT"
rec bash -c "systemctl --user show tier-a-vllm tier-b-vllm tts-qwen3-vc -p Names -p MainPID -p ActiveState -p SubState -p NRestarts -p ExecMainStartTimestamp"
rec bash -c "for p in 8000 8004 8013; do printf '%s ' \$p; curl -s -o /dev/null -w '%{http_code}\n' -m 5 http://127.0.0.1:\$p/health; done"
echo "--- Tier B's server log: anything appended since the restart began? ---" >> "$OUT"
rec bash -c "tail -n +$((B_LINES + 1)) $R/bench/02/logs/vllm-b-systemd.log | head -40; echo '(end)'"
rec bash -c "grep -nE 'Available KV cache memory|GPU KV cache size|Maximum concurrency' $R/bench/02/logs/vllm-b-systemd.log | tail -4"
rec bash -c "grep -nE 'Available KV cache memory|GPU KV cache size|Maximum concurrency' $R/bench/01/logs/vllm-systemd.log | tail -4"
rec bash -c "journalctl --user -u tier-b-vllm -u tts-qwen3-vc --since '-12 min' --no-pager | grep -viE 'switched to group|returned to group' | tail -30"
rec bash -c "grep -icE 'error|traceback|out of memory|cuda error' $R/bench/02/logs/vllm-b-systemd.log; echo '(count of error-ish lines in the whole Tier B log)'"
rec bash -c "for p in 8004 8013; do printf 'completion/tts probe on :%s -> ' \$p; done; echo"
rec bash -c "curl -s -m 30 http://127.0.0.1:8004/v1/chat/completions -H 'Content-Type: application/json' -d '{\"model\":\"tier-b\",\"messages\":[{\"role\":\"user\",\"content\":\"Say hi\"}],\"max_tokens\":8,\"temperature\":0.0}' | head -c 400; echo"
rec free -h
rec bash -c "grep -E 'MemTotal|MemFree|MemAvailable|Cached:|SwapFree' /proc/meminfo"
rec nvidia-smi --query-compute-apps=pid,used_memory --format=csv
rec date -Ins
touch "$P/.restart-done"
