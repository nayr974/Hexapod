#!/usr/bin/env bash
# Part B idle baseline sampler for task 01 (gx10-1, DGX Spark / GB10).
#
# Usage: bash sample.sh [DURATION_SECONDS] [OUTPUT_CSV]
#   DURATION_SECONDS  total wall time to sample, default 900 (15 min)
#   OUTPUT_CSV        appended to, header written only if file is new/empty,
#                     default /home/ryan/Repos/Hexapod/bench/01/idle/idle.csv
#
# One row every 10 s. No sudo, no installs, reads only sysfs + nvidia-smi.
# Telemetry that does NOT exist on this box (see nodes.txt): fan RPM, any
# input/board power node, /sys/class/power_supply (empty), lm-sensors.
# nvidia-smi memory.used reports [N/A] on GB10 (unified memory), recorded as NA.

set -u

DURATION="${1:-900}"
OUT="${2:-/home/ryan/Repos/Hexapod/bench/01/idle/idle.csv}"
INTERVAL=10

mkdir -p "$(dirname "$OUT")"

if [ ! -s "$OUT" ]; then
  printf '%s\n' \
"iso_timestamp,gpu_power_w,gpu_temp_c,gpu_sm_mhz,gpu_util_pct,gpu_mem_used_mib,tz0_mc,tz1_mc,tz2_mc,tz3_mc,tz4_mc,tz5_mc,tz6_mc,nvme_temp_mc,wifi_temp_mc,load1,cpu_busy_pct" \
    >> "$OUT"
fi

# --- /proc/stat helpers: total and idle jiffies of the aggregate "cpu" line ---
read_cpu() {
  # echoes "<total> <idle+iowait>"
  awk '/^cpu /{
        total=0
        for (i=2; i<=NF; i++) total += $i
        idle = $5 + $6
        print total, idle
        exit
      }' /proc/stat
}

# strip whitespace, map empty/[N/A]/[Not Supported] to NA
clean() {
  local v
  v="$(printf '%s' "$1" | tr -d '[:space:]')"
  case "$v" in
    ''|'[N/A]'|'[NotSupported]'|'N/A') printf 'NA' ;;
    *) printf '%s' "$v" ;;
  esac
}

read_node() {
  local f="$1"
  if [ -r "$f" ]; then
    clean "$(cat "$f" 2>/dev/null)"
  else
    printf 'NA'
  fi
}

START=$(date +%s)
END=$(( START + DURATION ))

# prime the CPU counters so the first sample's cpu_busy_pct covers a real
# interval rather than uptime-since-boot
prev=$(read_cpu)
prev_total=${prev%% *}
prev_idle=${prev##* }

while :; do
  now=$(date +%s)
  [ "$now" -ge "$END" ] && break

  loop_start=$now
  sleep "$INTERVAL"

  ts=$(date -Is)

  # --- GPU: one nvidia-smi call for all five fields ---
  gpu_line=$(nvidia-smi \
      --query-gpu=power.draw,temperature.gpu,clocks.sm,utilization.gpu,memory.used \
      --format=csv,noheader,nounits 2>/dev/null | head -1)
  IFS=',' read -r g_pw g_tmp g_sm g_util g_mem <<< "$gpu_line"
  g_pw=$(clean "${g_pw:-}");   g_tmp=$(clean "${g_tmp:-}")
  g_sm=$(clean "${g_sm:-}");   g_util=$(clean "${g_util:-}")
  g_mem=$(clean "${g_mem:-}")

  # --- thermal zones 0..6 (acpitz), millidegrees C ---
  tz=""
  for i in 0 1 2 3 4 5 6; do
    tz="${tz}$(read_node "/sys/class/thermal/thermal_zone${i}/temp"),"
  done

  nvme=$(read_node /sys/class/hwmon/hwmon1/temp1_input)   # nvme
  wifi=$(read_node /sys/class/hwmon/hwmon2/temp1_input)   # mt7925_phy0

  load1=$(awk '{print $1}' /proc/loadavg)

  # --- CPU busy over the interval just elapsed ---
  cur=$(read_cpu)
  cur_total=${cur%% *}
  cur_idle=${cur##* }
  d_total=$(( cur_total - prev_total ))
  d_idle=$(( cur_idle - prev_idle ))
  if [ "$d_total" -gt 0 ]; then
    cpu_busy=$(awk -v dt="$d_total" -v di="$d_idle" \
                 'BEGIN{printf "%.2f", (dt-di)*100.0/dt}')
  else
    cpu_busy=NA
  fi
  prev_total=$cur_total
  prev_idle=$cur_idle

  printf '%s,%s,%s,%s,%s,%s,%s%s,%s,%s,%s\n' \
    "$ts" "$g_pw" "$g_tmp" "$g_sm" "$g_util" "$g_mem" \
    "$tz" "$nvme" "$wifi" "$load1" "$cpu_busy" >> "$OUT"

  # keep the cadence honest if a sample took a while
  drift=$(( $(date +%s) - loop_start - INTERVAL ))
  [ "$drift" -gt 0 ] && true
done

echo "sample.sh: done, $(( $(date +%s) - START ))s elapsed, output $OUT"
