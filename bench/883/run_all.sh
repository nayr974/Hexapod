#!/bin/bash
# 883: the one arm under guard_run.py (tools/benchguard.py); a REFUSED start waits
# 120 s and tries again, a stopped run is rerun from the start under a new tag. 8 h bound.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
export BENCH_OUT=/home/ryan/build/bench883/runs CLIPS=/home/ryan/bench-archive/883/clips B883=/home/ryan/build/bench883
END=$(( $(date +%s) + 8*3600 ))
n=1
while [ "$(date +%s)" -lt "$END" ]; do
  tag=c$n
  echo "$(date -u +%FT%TZ) try $tag"
  python3 -I "$HERE/guard_run.py" "hexapod-883-$tag" "$BENCH_OUT/$tag" -- "$HERE/run.sh" "$tag"
  rc=$?
  echo "$(date -u +%FT%TZ) $tag rc=$rc"
  [ $rc -eq 0 ] && { echo "DONE $tag"; exit 0; }
  [ $rc -eq 3 ] && n=$((n+1))
  [ $rc -ne 3 ] && [ -d "$BENCH_OUT/$tag" ] && { echo "FAILED $tag (ran, rc $rc)"; exit 4; }
  sleep 120
done
exit 5
