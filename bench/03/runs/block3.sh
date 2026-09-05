#!/usr/bin/env bash
# task 03 Part B, block 3: r4 and r5 at 10 minutes (the planning session's
# 2026-09-05 change: r0-r5 are 600 s; r0-r3 had already started at 1800 s and
# were kept), then r6 at 30 minutes. No restart; both servers warm since r0.
# r6 = r1's flags (r1 is the best of r1-r3 by interactive TTFT p50 with floor
# p95 <= 1.0 s: 3.523 s vs r2 4.694 s and r3 4.404 s) plus the tail and the
# alignment.
set -u
cd /home/ryan/Repos/Hexapod || exit 1
TB="--tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b"
echo "[$(date -Is)] BLOCK3 START"

bash bench/03/run_part_b.sh r4-aligned 600 540 --floor-deadline 30 $TB --align-prefix 1600
rc=$?; echo "[$(date -Is)] r4-aligned rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r4"; exit 1; }

bash bench/03/run_part_b.sh r5-aligned-tail-500 600 540 --floor-deadline 30 $TB \
    --align-prefix 1600 --interactive-tail-tokens 500
rc=$?; echo "[$(date -Is)] r5-aligned-tail-500 rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r5"; exit 1; }

bash bench/03/run_part_b.sh r6-combined 1800 1740 --floor-deadline 30 $TB \
    --route ambient=a --route scene=a --align-prefix 1600 --interactive-tail-tokens 500
rc=$?; echo "[$(date -Is)] r6-combined rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r6"; exit 1; }

echo "[$(date -Is)] BLOCK3 DONE"
