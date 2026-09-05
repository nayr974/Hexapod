#!/usr/bin/env bash
# 1 Hz MemFree/MemAvailable sampler. Task 04's CUDA finding is about MemFree,
# not MemAvailable, and vLLM-Omni starts its two stages sequentially, so the
# number that decides whether stage 1 can create its CUDA context is MemFree at
# the moment stage 0 finished. Nothing else on this box records that.
#   ./memsample.sh out.tsv &   ; kill %1
out="${1:-/dev/stdout}"
echo -e "iso\tMemFree_kB\tMemAvailable_kB\tSwapFree_kB" > "$out"
while :; do
  printf '%s\t%s\t%s\t%s\n' "$(date -Is)" \
    "$(awk '/^MemFree:/{print $2}' /proc/meminfo)" \
    "$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)" \
    "$(awk '/^SwapFree:/{print $2}' /proc/meminfo)" >> "$out"
  sleep 1
done
