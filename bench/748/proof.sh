#!/bin/sh
# Brief 748: the proof at the landing. usage: sh bench/748/proof.sh before|after
# (before the voice restart, then after it, from the same checkout). Refuses while
# he has spoken in the last 10 minutes. Raw: bench/748/raw/<phase>.json. See
# voice748.py's header for what each phase measures.
set -e
cd "$(dirname "$0")/../.."
git fetch -q origin review/744 2>/dev/null || true
exec python3 -I bench/748/voice748.py "$1"
