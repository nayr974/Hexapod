#!/bin/sh
# Stops bench662d-tts (by unit name) if MemAvailable < 30 GiB; exits when it is gone.
LOG=/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/662d/p5/memwatch.log
min=999999999
while systemctl --user is-active --quiet bench662d-tts || [ "$(systemctl --user is-active bench662d-tts)" = activating ]; do
  kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
  [ "$kb" -lt "$min" ] && min=$kb
  if [ "$kb" -lt 31457280 ]; then
    echo "$(date -u +%FT%TZ) MemAvailable ${kb} kB < 30 GiB: stopping bench662d-tts" >> $LOG
    systemctl --user stop bench662d-tts
    break
  fi
  sleep 1
done
echo "$(date -u +%FT%TZ) watcher exit; min MemAvailable ${min} kB" >> $LOG
