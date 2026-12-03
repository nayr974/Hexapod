#!/bin/sh
# Brief 744 guard: stops the named bench unit (and its --rm container, by the same
# name) if MemAvailable < 24 GiB. Logs the minimum; exits when the unit is gone.
U=$1; LOG=$2
min=999999999
sleep 2
while systemctl --user is-active --quiet "$U" || [ "$(systemctl --user is-active "$U")" = activating ]; do
  kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
  [ "$kb" -lt "$min" ] && min=$kb
  if [ "$kb" -lt 25165824 ]; then
    echo "$(date -u +%FT%TZ) MemAvailable ${kb} kB < 24 GiB: stopping $U" >> "$LOG"
    systemctl --user stop "$U"
    sg docker -c "docker stop -t 10 $U"
    break
  fi
  sleep 1
done
echo "$(date -u +%FT%TZ) $U watcher exit; min MemAvailable ${min} kB" >> "$LOG"
