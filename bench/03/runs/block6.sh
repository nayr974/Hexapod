#!/usr/bin/env bash
# task 03 Part C, block 6: r9-dflash2 -- the r6/r7/r8 load, byte for byte, against a
# Tier A on serve.sh STEP=8, the DFlash2 drafter task 02 Part E measured and the
# configuration deploy/tier-a-vllm.service currently carries. 600 s, snapshot at
# minute 9.
#
# Why: r6/r7 are MTP n=3 and r8 is no speculator; this is the third point on the
# same axis, so the speculator's TTFT cost and decode gain can be read off one
# table with the prompt and the layout held fixed.
#
# Usage: bash bench/03/runs/block6.sh OLD_TIER_A_PID
# Tier B is NOT restarted and NOT touched: PID 1176880 throughout.
# Sequential, Tier A first (it is the only one restarted), then both are warmed with
# bench/01/warmup.py before the load starts.
set -u
cd /home/ryan/Repos/Hexapod || exit 1
OLDPID="${1:?usage: block6.sh OLD_TIER_A_PID}"
PY=/home/ryan/venvs/vllm/bin/python
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
LOGF=bench/03/logs/vllm-a-step8.log
echo "[$(date -Is)] BLOCK6 START (old tier-a pid $OLDPID)"

STEP=8 bash bench/03/restart_tier_a.sh "$OLDPID" dflash2 "$LOGF"
rc=$?; [ $rc -eq 0 ] || { echo "ABORT: restart failed rc=$rc"; exit 1; }

mkdir -p bench/03/runs/r9-dflash2
$PY bench/01/warmup.py > bench/03/runs/r9-dflash2/warmup-a.txt 2>&1
echo "[$(date -Is)] warmup-a rc=$?"
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b $PY bench/01/warmup.py \
    > bench/03/runs/r9-dflash2/warmup-b.txt 2>&1
echo "[$(date -Is)] warmup-b rc=$?"

export LOGA="$LOGF"
TB="--tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b"
bash bench/03/run_part_b.sh r9-dflash2 600 540 --floor-deadline 30 $TB \
    --route ambient=a --route scene=a --align-prefix 1600 --interactive-tail-tokens 500
rc=$?; echo "[$(date -Is)] r9-dflash2 rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r9"; exit 1; }

echo "[$(date -Is)] BLOCK6 DONE"
