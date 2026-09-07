#!/usr/bin/env bash
# bench/19/partC/abab/tier_sample.sh -- Tier A's AND Tier B's queue depth, 1 Hz.
#
#     bash tier_sample.sh <seconds> <out.csv> <tier-a /metrics url> <tier-b /metrics url>
#
# `bench/12/partE/metrics_sample.sh` polls one engine and its address is
# written into the script (`http://127.0.0.1:8000/metrics`). Task 19 Part C
# needs two, and Tier B's address is THE ARM'S: loopback on the local arm,
# 10.0.0.46 on the remote one. `run_arm.sh` resolves both through
# `deploy/wait-engine.sh --print-url`, so this takes them as arguments and
# resolves nothing itself.
#
# Part B polled the same two at 5 s into a text file
# (bench/19/partB/vllm_metrics_remote.txt, `TIERA ... | TIERB ...`); this is
# that sampler at the brief's 1 Hz and as a CSV, so `extras.py` can read it
# without a parser. `a_ms` / `b_ms` are curl's own `time_total` for the poll,
# which on the remote arm is a free reading of the Wi-Fi hop's round trip
# beside every sample.
#
# It only GETs the two /metrics endpoints. It starts, stops and touches
# nothing, and it is stopped by the PID `run_arm.sh` wrote down -- never by
# pattern. A column is NA when that engine did not answer, which on the remote
# arm is the honest record of a timeout and not a zero.
set -u

SECS="${1:?usage: tier_sample.sh <seconds> <out.csv> <tier-a metrics url> <tier-b metrics url>}"
OUT="${2:?usage: tier_sample.sh <seconds> <out.csv> <tier-a metrics url> <tier-b metrics url>}"
A_URL="${3:-http://127.0.0.1:8000/metrics}"
B_URL="${4:-http://127.0.0.1:8004/metrics}"

mkdir -p "$(dirname "$OUT")"
if [ ! -s "$OUT" ]; then
  echo "iso_timestamp,a_running,a_waiting,a_ms,b_running,b_waiting,b_ms" > "$OUT"
fi

# The two response bodies land beside the CSV, not in /tmp, and go at the end.
TMP_A="$(dirname "$OUT")/.tier_sample.$$.a"
TMP_B="$(dirname "$OUT")/.tier_sample.$$.b"
cleanup () { rm -f "$TMP_A" "$TMP_B"; }
trap cleanup EXIT INT TERM

echo "tier_sample.sh: ${SECS}s at 1 s -> $OUT"
echo "tier_sample.sh: tier A $A_URL"
echo "tier_sample.sh: tier B $B_URL"

# vLLM's own gauges. `exit` after the first match because a multi-engine build
# labels one line per engine; task 19's engines are single-engine (engine="0").
field () {  # $1 = metrics text, $2 = metric name
  printf '%s\n' "$1" | awk -v m="$2" 'index($1, m "{") == 1 {print $2; exit}'
}

END=$(( $(date +%s) + SECS ))
while [ "$(date +%s)" -lt "$END" ]; do
  ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)

  if a_ms=$(curl -s -m 2 -o "$TMP_A" -w '%{time_total}' "$A_URL" 2>/dev/null); then
    a_txt=$(cat "$TMP_A" 2>/dev/null || true)
  else
    a_ms=NA; a_txt=""
  fi
  a_run=$(field "$a_txt" "vllm:num_requests_running")
  a_wait=$(field "$a_txt" "vllm:num_requests_waiting")

  if b_ms=$(curl -s -m 2 -o "$TMP_B" -w '%{time_total}' "$B_URL" 2>/dev/null); then
    b_txt=$(cat "$TMP_B" 2>/dev/null || true)
  else
    b_ms=NA; b_txt=""
  fi
  b_run=$(field "$b_txt" "vllm:num_requests_running")
  b_wait=$(field "$b_txt" "vllm:num_requests_waiting")

  echo "$ts,${a_run:-NA},${a_wait:-NA},${a_ms:-NA},${b_run:-NA},${b_wait:-NA},${b_ms:-NA}" >> "$OUT"
  sleep 1
done

echo "tier_sample.sh: done, output $OUT"
