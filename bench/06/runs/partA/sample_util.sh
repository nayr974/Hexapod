#!/usr/bin/env bash
# nvidia-smi utilisation sampler, task 05 fish-util shape.
#   ./sample_util.sh <out.csv> [-l 1 | --loop-ms 200]
out="$1"; shift
echo "iso,util_gpu_pct,power_w,sm_mhz" > "$out"
nvidia-smi --query-gpu=utilization.gpu,power.draw,clocks.sm \
  --format=csv,noheader,nounits "$@" |
while IFS= read -r line; do
  printf '%s,%s\n' "$(date -Is)" "$line" >> "$out"
done
