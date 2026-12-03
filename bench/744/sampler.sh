#!/bin/sh
# Brief 744 (704's): what ran beside the bench, once a second: MemAvailable, GPU util and
# SM clock, Tier B's running/waiting requests and generated-token counter.
OUT=$1
while [ ! -e "$2" ]; do
  kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
  g=$(nvidia-smi --query-gpu=utilization.gpu,clocks.sm,power.draw --format=csv,noheader,nounits 2>/dev/null | tr -d ' ')
  m=$(curl -s -m 1 http://192.168.88.3:8004/metrics | awk '/^vllm:num_requests_running/{r=$2}/^vllm:num_requests_waiting\{/{w=$2}/^vllm:generation_tokens_total/{t=$2}END{print r","w","t}')
  echo "$(date -u +%s.%N | cut -c1-14),$kb,$g,$m" >> "$OUT"
  sleep 1
done
