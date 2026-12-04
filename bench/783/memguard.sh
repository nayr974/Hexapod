#!/bin/sh
# Brief 783: stop the bench unit at once if MemAvailable < 20 GiB; log the low every 10 s.
LOG=$1; low=999999999; n=0
while true; do
  a=$(awk '/MemAvailable/{print $2}' /proc/meminfo)
  [ "$a" -lt "$low" ] && low=$a
  if [ "$a" -lt 20971520 ]; then
    echo "$(date -u +%FT%T.%3NZ) MemAvailable ${a} kB < 20 GiB: stopping tierb-qwen4-bench" >> "$LOG"
    /usr/bin/systemctl --user stop tierb-qwen4-bench.service
  fi
  n=$((n+1)); [ $((n % 10)) -eq 0 ] && echo "$(date -u +%FT%TZ) now ${a} low ${low} kB" >> "$LOG"
  sleep 1
done
