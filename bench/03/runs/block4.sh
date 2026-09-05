#!/usr/bin/env bash
# task 03 Part C, block 4: r7-batched-8192 -- the r6 command line, byte for byte,
# against a Tier A restarted with --max-num-batched-tokens 8192
# (MAX_NUM_BATCHED_TOKENS=8192 GPU_MEM_UTIL=0.50 STEP=7, new PID 1882112, ready in
# 384 s at 2026-09-05T02:43:13Z; restart record in
# bench/03/logs/tier-a-restart-batched8192.txt, engine log
# bench/03/logs/vllm-a-step7-batched8192.log).
# Both servers warmed with bench/01/warmup.py immediately after the restart
# (runs/r7-batched-8192/warmup-a.txt, warmup-b.txt, both rc=0). Tier B was NOT
# restarted: still PID 1176880 from 2026-09-04T22:00:35Z.
# The loadgen flags are copied verbatim from block3.sh's r6 line; only the run name
# and the Tier A engine configuration differ.
set -u
cd /home/ryan/Repos/Hexapod || exit 1
TB="--tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b"
# Tier A is on a new log file now, so the driver's after-the-fact error grep is
# pointed at it (LOGA is env-overridable; the default stays Part B's).
export LOGA=bench/03/logs/vllm-a-step7-batched8192.log
echo "[$(date -Is)] BLOCK4 START"

bash bench/03/run_part_b.sh r7-batched-8192 1800 1740 --floor-deadline 30 $TB \
    --route ambient=a --route scene=a --align-prefix 1600 --interactive-tail-tokens 500
rc=$?; echo "[$(date -Is)] r7-batched-8192 rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r7"; exit 1; }

echo "[$(date -Is)] BLOCK4 DONE"
