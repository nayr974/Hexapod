#!/bin/sh
# Brief 839: stop the bench engine unit at once if MemAvailable < 20 GiB
# (gx10-2's floor is 16 GiB; never pressure the live TTS/STT); log the low
# every 10 s. Stops by UNIT, never by pattern.
LOG=$1; low=999999999; n=0
while true; do
  a=$(awk '/MemAvailable/{print $2}' /proc/meminfo)
  [ "$a" -lt "$low" ] && low=$a
  if [ "$a" -lt 20971520 ]; then
    echo "$(date -u +%FT%T.%3NZ) MemAvailable ${a} kB < 20 GiB: stopping bench839-engine" >> "$LOG"
    /usr/bin/systemctl --user stop bench839-engine.service
  fi
  n=$((n+1)); [ $((n % 10)) -eq 0 ] && echo "$(date -u +%FT%TZ) now ${a} low ${low} kB" >> "$LOG"
  sleep 1
done
