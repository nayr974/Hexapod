#!/bin/bash
# 395 memory watch on gx10-1: 1 s samples to ~/bench-archive/395/memwatch.tsv.
# A sample with MemAvailable under 20 GiB kills ONE container by exact name,
# bench395-gemma4 (the only one this task creates). Runs while the flag exists.
D=/home/ryan/bench-archive/395; OUT=$D/memwatch.tsv; FLAG=$D/.gemma-memwatch-on
NAME=bench395-gemma4; FLOOR_KB=20971520
[ -s "$OUT" ] || printf 'utc\tmem_available_kb\tmem_free_kb\tcached_kb\taction\n' > "$OUT"
while [ -e "$FLAG" ]; do
  read -r avail free cached < <(awk '/^MemAvailable:/{a=$2}/^MemFree:/{f=$2}/^Cached:/{c=$2}END{print a, f, c}' /proc/meminfo)
  act=""
  if [ "$avail" -lt "$FLOOR_KB" ]; then
    if docker ps -q --filter "name=^/${NAME}\$" | grep -q .; then
      docker kill "$NAME" >/dev/null 2>&1; act="KILLED $NAME below floor"
      echo "$(date -u +%FT%T.%3NZ) memwatch KILLED $NAME (MemAvailable ${avail} kB)" >> $D/window.log
    fi
  fi
  printf '%s\t%s\t%s\t%s\t%s\n' "$(date -u +%FT%T.%3NZ)" "$avail" "$free" "$cached" "$act" >> "$OUT"
  sleep 1
done
