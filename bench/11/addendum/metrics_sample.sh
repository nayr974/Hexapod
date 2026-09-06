#!/usr/bin/env bash
# bench/11/addendum/metrics_sample.sh -- Tier A's queue depth, 1 Hz, for one arm.
#
#     bash bench/11/addendum/metrics_sample.sh <seconds> <out.csv>   # stop by PID
#
# The addendum's item 1 aborts request 1 mid-decode on every turn of the
# `first_clause_hold` arm. `bench/11/addendum/abort_probe.py` showed three
# aborts leaving nothing running on a tiny prompt; this is the same check run
# continuously against the robot's real traffic, so "running and waiting came
# back to 0 after every turn" is read off a series rather than asserted.
#
# It only GETs http://127.0.0.1:8000/metrics. It starts, stops and touches
# nothing.
set -u
SECS="${1:?usage: metrics_sample.sh <seconds> <out.csv>}"
OUT="${2:?usage: metrics_sample.sh <seconds> <out.csv>}"
echo "iso_timestamp,running,waiting" > "$OUT"
END=$(( $(date +%s) + SECS ))
while [ "$(date +%s)" -lt "$END" ]; do
  M=$(curl -s -m 2 http://127.0.0.1:8000/metrics || true)
  R=$(printf '%s\n' "$M" | awk '/^vllm:num_requests_running/ {print $2; exit}')
  W=$(printf '%s\n' "$M" | awk '/^vllm:num_requests_waiting/ {print $2; exit}')
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ),${R:-NA},${W:-NA}" >> "$OUT"
  sleep 1
done
