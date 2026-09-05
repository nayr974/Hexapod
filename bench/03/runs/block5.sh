#!/usr/bin/env bash
# task 03 Part C, block 5: r8-no-spec -- the r6/r7 load, byte for byte, against a
# Tier A with NO speculative decoding at all (serve.sh NO_SPEC=1 STEP=7, added for
# this run; SPEC_CONFIG cannot express "no speculator"). 600 s, snapshot at minute 9.
#
# Why: with MTP the last complete attention block of the prompt is never served from
# the prefix cache (task 01), which is ~1,600 of r6's 2,214 uncached tokens. This run
# separates the drafter's decode gain from its TTFT cost.
#
# Usage: bash bench/03/runs/block5.sh OLD_TIER_A_PID
# Tier B is NOT restarted and NOT touched: PID 1176880 throughout.
# Sequential, Tier A first (it is the only one restarted), then both are warmed with
# bench/01/warmup.py before the load starts.
set -u
cd /home/ryan/Repos/Hexapod || exit 1
OLDPID="${1:?usage: block5.sh OLD_TIER_A_PID}"
PY=/home/ryan/venvs/vllm/bin/python
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
LOGF=bench/03/logs/vllm-a-step7-nospec.log
echo "[$(date -Is)] BLOCK5 START (old tier-a pid $OLDPID)"

bash bench/03/restart_tier_a.sh "$OLDPID" nospec "$LOGF" NO_SPEC=1
rc=$?; [ $rc -eq 0 ] || { echo "ABORT: restart failed rc=$rc"; exit 1; }

mkdir -p bench/03/runs/r8-no-spec
$PY bench/01/warmup.py > bench/03/runs/r8-no-spec/warmup-a.txt 2>&1
echo "[$(date -Is)] warmup-a rc=$?"
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b $PY bench/01/warmup.py \
    > bench/03/runs/r8-no-spec/warmup-b.txt 2>&1
echo "[$(date -Is)] warmup-b rc=$?"

export LOGA="$LOGF"
TB="--tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b"
bash bench/03/run_part_b.sh r8-no-spec 600 540 --floor-deadline 30 $TB \
    --route ambient=a --route scene=a --align-prefix 1600 --interactive-tail-tokens 500
rc=$?; echo "[$(date -Is)] r8-no-spec rc=$rc"; [ $rc -eq 0 ] || { echo "ABORT after r8"; exit 1; }

echo "[$(date -Is)] BLOCK5 DONE"
