#!/usr/bin/env bash
# bench/14/partF/health_sample.sh -- /health every N seconds into one JSONL file.
#
#     bash bench/14/partF/health_sample.sh <out.jsonl> <duration-s> [interval-s] &
#     echo $! > <dir>/health.pid.txt          # and stop it by THAT pid, only
#
# One line per sample: the whole /health object with a `sample_ts` added, so the
# mind counters, the hold counters, the history block and the job state can all
# be read back per 30 s tick without a second sampler. Read-only: it is a GET.
set -u
OUT="${1:?usage: health_sample.sh <out.jsonl> <duration-s> [interval-s]}"
DUR="${2:?}"
INT="${3:-30}"
TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT
END=$(( $(date +%s) + DUR ))
: > "$OUT"
while [ "$(date +%s)" -lt "$END" ]; do
  ts=$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)
  curl -s -m 8 localhost:18792/health > "$TMP" || echo '{}' > "$TMP"
  SAMPLE_TS="$ts" SAMPLE_IN="$TMP" SAMPLE_OUT="$OUT" python3 -c '
import json, os
raw = open(os.environ["SAMPLE_IN"]).read()
try:
    d = json.loads(raw)
except Exception:
    d = {"parse_error": raw[:200]}
d["sample_ts"] = os.environ["SAMPLE_TS"]
with open(os.environ["SAMPLE_OUT"], "a") as fh:
    fh.write(json.dumps(d, separators=(",", ":")) + "\n")
' || true
  sleep "$INT"
done
