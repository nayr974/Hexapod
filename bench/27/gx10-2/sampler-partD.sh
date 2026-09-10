#!/usr/bin/env bash
# Task 26 Part D: the head's sampler, GPU cadence raised for the trace.
#
# WHY NOT REUSE bench/25/gx10-2/sampler.sh: it samples the GPU every 10 s. That
# was right for task 25, where the events were ten-minute screens and a 200-second
# weight load. Part D's events are SHORT -- TTS first chunk is ~550 ms and one
# synthesis of the fixed text is ~13.6 s wall -- so a 10 s GPU cadence gives one
# or two samples per run and cannot show the shape of anything.
#
# 2 s here: ~7 GPU samples per synthesis, which is enough to see a prefill spike
# or a decode plateau, and still 5x fewer nvidia-smi calls than 1 Hz.
#
# The 3 s timeout and the "record the failure, do not stall the row" behaviour
# are kept from task 25 deliberately. nvidia-smi blocks under exactly the memory
# pressure this exists to observe (task 24's finding), and the 1 Hz memory rows
# must keep flowing even when the GPU query does not return.
#
#   bench/26/gx10-2/sampler-partD.sh <outfile>
set -uo pipefail
OUT="${1:?usage: sampler-partD.sh <outfile>}"
echo -e "utc\tepoch\tmemfree_kb\tmemavail_kb\tcached_kb\tgpu_mem_mib\tgpu_util\tgpu_w\tgpu_c" > "$OUT"
i=0
while :; do
  read -r mf ma ca <<<"$(awk '/^MemFree:/{a=$2}/^MemAvailable:/{b=$2}/^Cached:/{c=$2}END{print a,b,c}' /proc/meminfo)"
  g_mem="-"; g_util="-"; g_w="-"; g_c="-"
  if [ $((i % 2)) -eq 0 ]; then
    if q=$(timeout 3 nvidia-smi --query-gpu=memory.used,utilization.gpu,power.draw,temperature.gpu --format=csv,noheader,nounits 2>/dev/null); then
      IFS=', ' read -r g_mem g_util g_w g_c <<<"$q"
    else
      g_mem="timeout"; g_util="timeout"; g_w="timeout"; g_c="timeout"
    fi
  fi
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)" "$(date +%s.%3N)" "$mf" "$ma" "$ca" "$g_mem" "$g_util" "$g_w" "$g_c" >> "$OUT"
  i=$((i+1))
  sleep 1
done
