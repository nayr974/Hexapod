#!/bin/bash
set -u
D=/home/ryan/bench-archive/292; L=$HOME/.local/state/hexapod/log
: > $D/boots.txt
for f in $L/brain.log $L/brain.log.1 $L/brain.log.*.gz; do
  b=$(basename "$f"); case "$f" in *.gz) CAT="zcat";; *) CAT="cat";; esac
  $CAT "$f" | LC_ALL=C grep -a -F 'brain.app: store: ' | LC_ALL=C awk -v B="$b" '{print B" "substr($0,1,19)}' >> $D/boots.txt
done
sort -k2 $D/boots.txt -o $D/boots.txt
echo "boot lines (marker 'brain.app: store: '), total=$(wc -l < $D/boots.txt):"; cat $D/boots.txt
