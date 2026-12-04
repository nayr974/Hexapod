#!/bin/bash
# Samples the store's WAL size (stat only, no open) every 2 s for N samples; prints "utc wal_bytes db_bytes io_some_avg10".
N=${1:-900}
for i in $(seq 1 "$N"); do
  printf "%s %s %s %s\n" "$(date -u +%FT%T.%3NZ)" "$(stat -c %s /home/ryan/.local/share/hexapod/hexapod.db-wal)" "$(stat -c %s /home/ryan/.local/share/hexapod/hexapod.db)" "$(awk '/^some/{print $2}' /proc/pressure/io)"
  sleep 2
done
