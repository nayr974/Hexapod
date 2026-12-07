#!/bin/bash
# 881: arm A then arm B, each under guard_run.py; a REFUSED start waits 120 s and
# tries again, a stopped arm is rerun from the start under a new tag. Bounded at 8 h.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
export BENCH_OUT=/home/ryan/build/bench881/runs CLIPS=/home/ryan/bench-archive/881/clips B881=/home/ryan/build/bench881
END=$(( $(date +%s) + 8*3600 ))
for arm in a b; do
  n=1
  while [ "$(date +%s)" -lt "$END" ]; do
    tag=$arm$n
    echo "$(date -u +%FT%TZ) try $tag"
    python3 -I "$HERE/guard_run.py" "hexapod-881-$tag" "$BENCH_OUT/$tag" -- "$HERE/run_$arm.sh" "$tag"
    rc=$?
    echo "$(date -u +%FT%TZ) $tag rc=$rc"
    [ $rc -eq 0 ] && { echo "$arm DONE $tag"; break; }
    [ $rc -eq 3 ] && n=$((n+1))
    [ $rc -ne 3 ] && [ -d "$BENCH_OUT/$tag" ] && { echo "$arm FAILED $tag (ran, rc $rc)"; exit 4; }
    sleep 120
  done
done
