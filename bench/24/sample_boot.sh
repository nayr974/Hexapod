#!/usr/bin/env bash
# Task 24 Part D: 1 Hz GPU + MemFree sampler through the pair boot.
# Writes one TSV row a second. Started before the launch, stopped by PID after.
#   bench/24/sample_boot.sh <outdir>
set -euo pipefail
OUT="${1:?usage: sample_boot.sh <outdir>}"
mkdir -p "$OUT"
echo -e "ts\tgpu_util_pct\tgpu_mem_used_mib\tpower_w\ttemp_c\tmemfree_kb\tcached_kb\tswapfree_kb" > "$OUT/boot-samples.tsv"
while :; do
  ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  # `nvidia-smi --query-gpu=memory.used` reads [N/A] on GB10 (task 01); the
  # per-process sum is what actually tracks, so take that instead.
  g=$(nvidia-smi --query-gpu=utilization.gpu,power.draw,temperature.gpu \
        --format=csv,noheader,nounits 2>/dev/null | tr -d ' ' || echo "NA,NA,NA")
  mem=$(nvidia-smi --query-compute-apps=used_memory --format=csv,noheader,nounits 2>/dev/null \
        | awk '{s+=$1} END{print s+0}')
  read -r mf ca sf < <(awk '/^MemFree:/{a=$2}/^Cached:/{b=$2}/^SwapFree:/{c=$2}END{print a,b,c}' /proc/meminfo)
  # EIGHT columns, eight specifiers. The first version had seven and the
  # header's eight, so swapfree_kb spilled onto a line of its own -- the same
  # class of instrument bug as task 19's `sort -u -k1,1`, and caught the same
  # way: by reading the first rows rather than trusting the script.
  printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
    "$ts" "$(echo "$g" | cut -d, -f1)" "$mem" "$(echo "$g" | cut -d, -f2)" \
    "$(echo "$g" | cut -d, -f3)" "$mf" "$ca" "$sf" >> "$OUT/boot-samples.tsv"
  sleep 1
done
