#!/bin/bash
# Streaming per-MINUTE census of the storm signature across every brain log.
# No large intermediate: one awk pass per file, output is minute buckets only.
set -u
D=/home/ryan/bench-archive/292
L=$HOME/.local/state/hexapod/log
: > $D/minutes.csv
echo "file,minute,socket_lost,session_disc,remote_lost" >> $D/minutes.csv
for f in $L/brain.log $L/brain.log.1 $L/brain.log.*.gz; do
  b=$(basename "$f")
  case "$f" in *.gz) CAT="zcat";; *) CAT="cat";; esac
  $CAT "$f" | LC_ALL=C grep -a -E 'Socket connection lost|Session unexpectedly disconnected|Connection to remote host was lost' \
  | LC_ALL=C awk -v B="$b" '
    { m = substr($0,1,16) }                      # "2026-10-28 03:31" -- positional, not a string compare
    /Socket connection lost/        { a[m]++ }
    /Session unexpectedly disconnected/ { s[m]++ }
    /Connection to remote host was lost/ { r[m]++ }
    END { for (k in a) seen[k]=1; for (k in s) seen[k]=1; for (k in r) seen[k]=1;
          for (k in seen) printf "%s,%s,%d,%d,%d\n", B, k, a[k], s[k], r[k] }' >> $D/minutes.csv
done
echo "minutes.csv rows=$(wc -l < $D/minutes.csv) bytes=$(stat -c %s $D/minutes.csv)"
