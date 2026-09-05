#!/usr/bin/env bash
# Part C/D GPU sampler for task 02 (gx10-1, DGX Spark / GB10).
# Copy of bench/01/gpu_sample.sh with the interval at 1 s. Task 01's 10 s
# cadence aliased against the ambient stream's 10.0 s period and read power,
# utilisation, temperature and SM clock low
# (docs/results/01-gx10-baseline-and-tier-a.md, Part E). Every gpu.csv in
# task 02 is 1 Hz.
#
# Run it alongside loadgen.py so power, clocks and throttling line up with the
# request timeline in requests.jsonl.
#
# Usage: bash gpu_sample.sh [DURATION_SECONDS] [OUTPUT_CSV]
#   $1 DURATION_SECONDS  total wall time to sample, default 1800 (30 min)
#   $2 OUTPUT_CSV        appended to; the header is written only when the file
#                        is new or empty. Default ./gpu.csv
#
# One row every 1 s. Same schema and same columns as task 01's, including the
# throttle-reason bitmask, load1 and MemAvailable. No sudo, no installs; reads
# only nvidia-smi and /proc.
#
# Size: measured on this box, a row is 81-82 bytes and the header is 130, so
# 3600 rows is ~285 KiB. run_part_d.sh runs the sampler for duration+60 s, so
# a 60-minute run's file holds 3660 rows and comes out at ~291 KiB. See
# bench/02/README.md.
#
# Known on this box (see bench/01/idle/nodes.txt): memory.used and clocks.mem
# report [N/A] on GB10 because memory is unified, and there is no fan-RPM or
# board-power node. Those columns are recorded as NA rather than dropped, so
# the schema stays the same if a later driver starts reporting them.

set -u

DURATION="${1:-1800}"
OUT="${2:-./gpu.csv}"
INTERVAL=1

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

START_F=$(date +%s.%N)
START=${START_F%%.*}
END=$(( START + DURATION ))

echo "gpu_sample.sh: ${DURATION}s at ${INTERVAL}s intervals -> $OUT"

k=0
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

  # Keep the cadence honest at 1 Hz: sleep to the next absolute tick, in
  # fractional seconds, so a slow nvidia-smi (0.2-0.5 s here) does not turn
  # into drift or a dropped sample. Never sleep past the end of the run.
  k=$(( k + 1 ))
  next_f=$(awk -v s="$START_F" -v i="$INTERVAL" -v k="$k" \
      'BEGIN{printf "%.3f", s + k * i}')
  [ "${next_f%%.*}" -ge "$END" ] && break
  sleep_for=$(awk -v a="$next_f" -v b="$(date +%s.%N)" \
      'BEGIN{d=a-b; if (d<0) d=0; printf "%.3f", d}')
  awk -v d="$sleep_for" 'BEGIN{exit !(d+0 > 0)}' && sleep "$sleep_for"
done

echo "gpu_sample.sh: done, $(( $(date +%s) - START ))s elapsed, output $OUT"
