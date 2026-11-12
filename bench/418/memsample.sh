#!/bin/bash
# Brief 418: 1 Hz MemAvailable/MemFree, PSI memory, and the bench container's cgroup peak.
# systemd-run --user --unit=bench418-mem --collect -p WorkingDirectory=/home/ryan/bench-archive/418 \
#   /home/ryan/build/wt-418/bench/418/memsample.sh /home/ryan/bench-archive/418/out/mem.tsv
OUT="$1"
echo -e "utc\tMemAvailable_kB\tMemFree_kB\tpsi_some_avg10\tbench_cg_current\tbench_cg_peak" > "$OUT"
while true; do
  MA=$(awk '/^MemAvailable/{print $2}' /proc/meminfo); MF=$(awk '/^MemFree/{print $2}' /proc/meminfo)
  PSI=$(awk '/^some/{split($2,a,"="); print a[2]}' /proc/pressure/memory)
  CID=$(docker inspect -f '{{.Id}}' bench418-r2t2 2>/dev/null)
  CG=/sys/fs/cgroup/system.slice/docker-$CID.scope
  CUR=$( [ -n "$CID" ] && cat $CG/memory.current 2>/dev/null ); PK=$( [ -n "$CID" ] && cat $CG/memory.peak 2>/dev/null )
  echo -e "$(date -u +%FT%T.%3NZ)\t$MA\t$MF\t$PSI\t${CUR:-}\t${PK:-}" >> "$OUT"
  sleep 1
done
