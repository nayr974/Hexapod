#!/usr/bin/env bash
# Task 25 rank 0: 1 Hz boot sampler. Writes a TSV that survives the box.
# Deliberately calls no GPU tool in the hot path -- nvidia-smi blocks under the
# memory pressure this exists to observe (task 24's finding), so GPU is sampled
# on a slower cadence and its absence is recorded rather than allowed to stall
# the row.
#   bench/25/gx10-2/sampler.sh <outfile>
set -uo pipefail
OUT="${1:?usage: sampler.sh <outfile>}"
echo -e "utc\tepoch\tmemfree_kb\tmemavail_kb\tcached_kb\tswapfree_kb\tgpu_mem_mib\tgpu_util\tgpu_w" > "$OUT"
i=0
while :; do
  now=$(date +%s)
  read -r mf ma ca sf <<<"$(awk '/^MemFree:/{a=$2}/^MemAvailable:/{b=$2}/^Cached:/{c=$2}/^SwapFree:/{d=$2}END{print a,b,c,d}' /proc/meminfo)"
  g_mem="-"; g_util="-"; g_w="-"
  if [ $((i % 10)) -eq 0 ]; then
    if q=$(timeout 3 nvidia-smi --query-gpu=memory.used,utilization.gpu,power.draw --format=csv,noheader,nounits 2>/dev/null); then
      IFS=', ' read -r g_mem g_util g_w <<<"$q"
    else
      g_mem="timeout"; g_util="timeout"; g_w="timeout"
    fi
  fi
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$now" "$mf" "$ma" "$ca" "$sf" "$g_mem" "$g_util" "$g_w" >> "$OUT"
  i=$((i+1))
  sleep 1
done
