#!/usr/bin/env bash
# Part E GPU sampler for task 01 (gx10-1, DGX Spark / GB10).
# Run alongside loadgen.py so power, clocks and throttling line up with the
# request timeline in requests.jsonl.
#
# Usage: bash gpu_sample.sh [DURATION_SECONDS] [OUTPUT_CSV]
#   $1 DURATION_SECONDS  total wall time to sample, default 1800 (30 min)
#   $2 OUTPUT_CSV        appended to; the header is written only when the file
#                        is new or empty. Default ./gpu.csv
#
# One row every 10 s. No sudo, no installs; reads only nvidia-smi, /proc.
# Known on this box (see bench/01/idle/nodes.txt): memory.used and clocks.mem
# report [N/A] on GB10 because memory is unified, and there is no fan-RPM or
# board-power node. Those columns are recorded as NA rather than dropped, so
# the schema stays the same if a later driver starts reporting them.

set -u

DURATION="${1:-1800}"
OUT="${2:-./gpu.csv}"
INTERVAL=10

mkdir -p "$(dirname "$OUT")"

if [ ! -s "$OUT" ]; then
  printf '%s\n' \
"iso_timestamp,gpu_power_w,gpu_temp_c,gpu_sm_mhz,gpu_mem_mhz,gpu_util_pct,gpu_mem_used_mib,throttle_reasons,load1,mem_available_kb" \
    >> "$OUT"
fi

# strip whitespace, map empty / [N/A] / [Not Supported] to NA
clean() {
  local v
  v="$(printf '%s' "$1" | tr -d '[:space:]')"
  case "$v" in
    ''|'[N/A]'|'[NotSupported]'|'N/A') printf 'NA' ;;
    *) printf '%s' "$v" ;;
  esac
}

START=$(date +%s)
END=$(( START + DURATION ))

echo "gpu_sample.sh: ${DURATION}s at ${INTERVAL}s intervals -> $OUT"

while :; do
  now=$(date +%s)
  [ "$now" -ge "$END" ] && break

  ts=$(date -Is)

  # one nvidia-smi call for all seven GPU fields
  gpu_line=$(nvidia-smi \
      --query-gpu=power.draw,temperature.gpu,clocks.sm,clocks.mem,utilization.gpu,memory.used,clocks_throttle_reasons.active \
      --format=csv,noheader,nounits 2>/dev/null | head -1)
  IFS=',' read -r g_pw g_tmp g_sm g_mem_clk g_util g_mem g_thr <<< "$gpu_line"
  g_pw=$(clean "${g_pw:-}");       g_tmp=$(clean "${g_tmp:-}")
  g_sm=$(clean "${g_sm:-}");       g_mem_clk=$(clean "${g_mem_clk:-}")
  g_util=$(clean "${g_util:-}");   g_mem=$(clean "${g_mem:-}")
  g_thr=$(clean "${g_thr:-}")

  load1=$(awk '{print $1}' /proc/loadavg)
  memavail=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
  memavail=$(clean "${memavail:-}")

  printf '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n' \
    "$ts" "$g_pw" "$g_tmp" "$g_sm" "$g_mem_clk" "$g_util" "$g_mem" \
    "$g_thr" "$load1" "$memavail" >> "$OUT"

  # keep the cadence honest even if nvidia-smi took a moment, and do not
  # sleep past the end of the run
  next=$(( now + INTERVAL ))
  [ "$next" -ge "$END" ] && break
  sleep_for=$(( next - $(date +%s) ))
  [ "$sleep_for" -gt 0 ] && sleep "$sleep_for"
done

echo "gpu_sample.sh: done, $(( $(date +%s) - START ))s elapsed, output $OUT"
