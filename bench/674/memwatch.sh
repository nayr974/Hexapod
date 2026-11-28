#!/bin/sh
# Brief 674 guard: stops bench662d-tts (by unit name only) if MemAvailable < 30 GiB.
# Logs the minimum MemAvailable seen; exits when the unit is gone.
LOG=$1
min=999999999
while systemctl --user is-active --quiet bench662d-tts || [ "$(systemctl --user is-active bench662d-tts)" = activating ]; do
  kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
  [ "$kb" -lt "$min" ] && min=$kb
  if [ "$kb" -lt 31457280 ]; then
    echo "$(date -u +%FT%TZ) MemAvailable ${kb} kB < 30 GiB: stopping bench662d-tts" >> "$LOG"
    systemctl --user stop bench662d-tts
    break
  fi
  sleep 1
done
echo "$(date -u +%FT%TZ) watcher exit; min MemAvailable ${min} kB" >> "$LOG"
