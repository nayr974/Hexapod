#!/bin/sh
# Brief 704b step 2: the 16 GiB floor. Every 10 s reads MemAvailable; two reads
# in a row under 16 GiB stop the bench container BY NAME ($1) and exit.
NAME=$1
FLOOR=$((16 * 1048576))
low=0
while :; do
  kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
  if [ "$kb" -lt "$FLOOR" ]; then low=$((low + 1)); else low=0; fi
  echo "$(date -u +%FT%TZ) MemAvailable_kB=$kb low=$low"
  if [ "$low" -ge 2 ]; then
    echo "$(date -u +%FT%TZ) floor: stopping $NAME"
    docker stop -t 10 "$NAME"
    exit 0
  fi
  sleep 10
done
