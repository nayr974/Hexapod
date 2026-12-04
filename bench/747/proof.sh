#!/bin/sh
# Brief 747: the proof at the landing. usage: sh bench/747/proof.sh before|after
# (before the voice restart, then after it). Refuses while he has spoken in the
# last 10 minutes. Raw: bench/747/raw/<phase>.json. See proof.py's header.
set -e
cd "$(dirname "$0")/../.."
exec python3 -I bench/747/proof.py "$1"
