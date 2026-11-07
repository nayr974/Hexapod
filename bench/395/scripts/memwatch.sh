#!/bin/bash
# Memory watch for brief 395 stage (i), gx10-2. Samples /proc/meminfo every
# 1 s (the brief asks for 2 s or better) to bench/395/memwatch.tsv. If
# MemAvailable drops below 20 GiB (planning ruling after the 21:20Z incident) it kills ONE container, by its exact name,
# bench395-gemma4 (the only one this task creates), and logs that line.
# Exits when the flag file is removed.
OUT=/home/ryan/build/wt-395/bench/395/memwatch.tsv
FLAG=/home/ryan/build/wt-395/bench/395/.memwatch-on
NAME=bench395-gemma4
FLOOR_KB=20971520
[ -s "$OUT" ] || printf 'utc\tmem_available_kb\tmem_free_kb\tcached_kb\taction\n' > "$OUT"
while [ -e "$FLAG" ]; do
  read -r avail free cached < <(awk '/^MemAvailable:/{a=$2}/^MemFree:/{f=$2}/^Cached:/{c=$2}END{print a, f, c}' /proc/meminfo)
  act=""
  if [ "$avail" -lt "$FLOOR_KB" ]; then
    if docker ps -q --filter "name=^/${NAME}\$" | grep -q .; then
      docker kill "$NAME" >/dev/null 2>&1
      act="KILLED $NAME below floor"
    fi
  fi
  printf '%s\t%s\t%s\t%s\t%s\n' "$(date -u +%FT%T.%3NZ)" "$avail" "$free" "$cached" "$act" >> "$OUT"
  sleep 1
done
