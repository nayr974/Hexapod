#!/usr/bin/env bash
# task 03 Part B, block 2: r2, r3, r4, r5. No restart, both servers already warm.
set -u
cd /home/ryan/Repos/Hexapod || exit 1
TB="--tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b"
echo "[$(date -Is)] BLOCK2 START"

bash bench/03/run_part_b.sh r2-decimated 1800 1740 --floor-deadline 30 $TB \
    --ambient-period 30 --scene-period 60
rc=$?; echo "[$(date -Is)] r2-decimated rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r2"; exit 1; }

bash bench/03/run_part_b.sh r3-short-replies 1800 1740 --floor-deadline 30 $TB \
    --ambient-max-tokens 24 --scene-max-tokens 40
rc=$?; echo "[$(date -Is)] r3-short-replies rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r3"; exit 1; }

bash bench/03/run_part_b.sh r4-aligned 1800 1740 --floor-deadline 30 $TB \
    --align-prefix 1600
rc=$?; echo "[$(date -Is)] r4-aligned rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r4"; exit 1; }

bash bench/03/run_part_b.sh r5-aligned-tail-500 1800 1740 --floor-deadline 30 $TB \
    --align-prefix 1600 --interactive-tail-tokens 500
rc=$?; echo "[$(date -Is)] r5-aligned-tail-500 rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r5"; exit 1; }

echo "[$(date -Is)] BLOCK2 DONE"
