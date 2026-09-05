#!/usr/bin/env bash
# task 03 Part B, block 1: r0, r1, then the contention probe (between r1 and r2).
set -u
cd /home/ryan/Repos/Hexapod || exit 1
V=/home/ryan/venvs/vllm/bin/python
TB="--tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b"
echo "[$(date -Is)] BLOCK1 START"

WARM=1 bash bench/03/run_part_b.sh r0-control 1800 1740 --floor-deadline 30
rc=$?; echo "[$(date -Is)] r0-control rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r0"; exit 1; }

bash bench/03/run_part_b.sh r1-floor-only-b 1800 1740 --floor-deadline 30 $TB \
    --route ambient=a --route scene=a
rc=$?; echo "[$(date -Is)] r1-floor-only-b rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r1"; exit 1; }

echo "[$(date -Is)] contention probe (between r1 and r2), bg=floor"
$V bench/03/contention_probe.py --n 5 --period 30 --settle 60 --bg floor \
    --out bench/03/runs/contention-probe.txt
echo "[$(date -Is)] probe rc=$?"
echo "[$(date -Is)] BLOCK1 DONE"
