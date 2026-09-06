#!/usr/bin/env bash
# Task 07 Part A, step 3b: cold start of the whole chain with the network down.
#
# This runs DETACHED on purpose. Taking the box's only live interface down cuts
# this session's own link to the outside, so the disconnect, the cold start, the
# measurement and the restore all have to happen inside one local script that
# needs no round trip. A watchdog restores the network unconditionally if the
# body of the script dies or overruns.
#
# It starts all three units with ONE `systemctl --user start` and lets the
# units' own After= / ExecStartPre barriers order them, which is what the brief
# asks to be tested.
set -u
R=/home/ryan/Repos/Hexapod
P=$R/bench/07/logs/partA
OUT=$P/09-cold-start-network-down.txt
DONE=$P/.cold-start-done
rm -f "$DONE"
rec() { bash "$P/rec.sh" "$OUT" "$@"; }

restore_net() {
  {
    echo "===== RESTORING THE NETWORK ====="
    echo "--- $(date -Ins) ---"
  } >> "$OUT"
  rec nmcli radio wifi on
  rec nmcli device connect wlP9s9
  for i in $(seq 1 60); do
    ip -4 addr show wlP9s9 | grep -q 'inet ' && break
    sleep 1
  done
  rec nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device status
  rec bash -c "hostname -I"
  rec bash -c "ping -c 3 -W 2 1.1.1.1 2>&1 | tail -3"
  rec bash -c "getent hosts huggingface.co || echo '(no DNS answer)'"
}

# Watchdog: whatever happens below, the network comes back.
( sleep 1000; [ -f "$DONE" ] || { echo "===== WATCHDOG: body did not finish, restoring network =====" >> "$OUT"; restore_net; } ) &
WD=$!

: > "$OUT"
cat >> "$OUT" <<'HDR'
# Task 07 Part A, step 3b: COLD START OF THE CHAIN WITH THE NETWORK DOWN.
#
# All three units are stopped (08-stop-reverse.txt), the ports are free and the
# GPU holds nothing but the desktop. One `systemctl --user start` is given all
# three unit names; the ordering is left entirely to After= and to the units'
# own /health ExecStartPre barriers.
#
# Interfaces on this box (00-box-before.txt): wlP9s9 (wifi, connected,
# 10.0.0.44, the only live link) and enP7s7 (ethernet, state `unavailable` --
# no carrier, nothing plugged in). There is no sudo on this box; every nmcli
# call below is unprivileged and its verbatim result is recorded either way.
HDR

rec date -Ins
rec free -h
rec bash -c "grep -E 'MemFree|MemAvailable|Cached:|SwapFree' /proc/meminfo"
rec bash -c "ss -ltnp | grep -E ':8000|:8004|:8013' || echo 'ports 8000, 8004, 8013 free'"
rec nvidia-smi --query-compute-apps=pid,used_memory --format=csv

echo "===== TAKING THE NETWORK DOWN =====" >> "$OUT"
rec nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device status
rec nmcli radio
rec nmcli device disconnect enP7s7
rec nmcli device disconnect wlP9s9
rec nmcli radio wifi off
rec nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device status
rec nmcli radio
rec bash -c "ip -4 addr show | grep -E '^[0-9]+:|inet '"
rec bash -c "hostname -I; echo '(end of addresses)'"
rec bash -c "ping -c 2 -W 2 1.1.1.1 2>&1 | tail -3"
rec bash -c "getent hosts huggingface.co || echo '(no DNS answer -- resolution is down)'"

echo "===== THE COLD START =====" >> "$OUT"
T0=$(date +%s)
rec date -Ins
echo "t0 epoch = $T0  (the single start command below)" | tee -a "$OUT"
rec bash -c "systemctl --user start tier-a-vllm tier-b-vllm tts-qwen3-vc >>$P/09-systemctl-start.txt 2>&1 &
             echo \"one start command issued for all three units, backgrounded as pid \$!\""
bash "$P/rec.sh" "$OUT" bash "$P/wait_health.sh" 8000 "$T0" tier-a 480
bash "$P/rec.sh" "$OUT" bash "$P/wait_health.sh" 8004 "$T0" tier-b 300
bash "$P/rec.sh" "$OUT" bash "$P/wait_health.sh" 8013 "$T0" tts 200
T3=$(date +%s)
echo "TOTAL from the single start command to the last /health 200: $((T3 - T0)) s" | tee -a "$OUT"
rec date -Ins

# The network comes back as soon as the timing is taken; everything after this
# is state capture and does not need the box offline.
restore_net

echo "===== STATE WITH ALL THREE UP =====" >> "$OUT"
rec bash -c "systemctl --user is-active tier-a-vllm tier-b-vllm tts-qwen3-vc; true"
rec bash -c "systemctl --user show tier-a-vllm tier-b-vllm tts-qwen3-vc -p Names -p MainPID -p ActiveState -p SubState -p NRestarts -p ExecMainStartTimestamp"
rec bash -c "ss -ltnp | grep -E ':8000|:8004|:8013'"
rec bash -c "for p in 8000 8004 8013; do printf '%s ' \$p; curl -s -o /dev/null -w '%{http_code}\n' -m 5 http://127.0.0.1:\$p/health; done"
rec free -h
rec bash -c "grep -E 'MemTotal|MemFree|MemAvailable|Cached:|SwapTotal|SwapFree' /proc/meminfo"
rec nvidia-smi
rec nvidia-smi --query-compute-apps=pid,used_memory --format=csv
rec bash -c "sg docker -c 'docker ps --format \"{{.Names}} {{.Status}} {{.Image}} {{.Ports}}\"'"
rec bash -c "journalctl --user -u tier-a-vllm -u tier-b-vllm -u tts-qwen3-vc --since '-15 min' --no-pager | tail -60"
rec bash -c "grep -nE 'Available KV cache memory|GPU KV cache size|init engine' $R/bench/01/logs/vllm-systemd.log | tail -4"
rec bash -c "grep -nE 'Available KV cache memory|GPU KV cache size|init engine' $R/bench/02/logs/vllm-b-systemd.log | tail -4"
rec date -Ins

kill "$WD" 2>/dev/null
touch "$DONE"
