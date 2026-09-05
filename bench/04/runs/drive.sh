#!/usr/bin/env bash
# Part C driver: pre-pass checks -> run_pass.sh -> post-pass error count.
# Usage: drive.sh <engine> <outdir-name> [extra stream_feed args...]
# Env passed through to run_pass.sh (PY, MANIFEST, engine env vars).
set -u
REPO=/home/ryan/Repos/Hexapod
OUT="$REPO/bench/04/runs/$2"
ENGINE="$1"; shift 2
mkdir -p "$OUT"
PRE="$OUT/pre-pass.txt"
{
  echo "=== pre-pass $(date -Is) ==="
  echo "-- free -h --"; free -h
  echo "-- /health --"
  for p in 8000 8004; do
    echo "  :$p -> $(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:$p/health)"
  done
  echo "-- tier pids --"
  ps -p 2167803,1176880 -o pid,etime --no-headers
  echo "-- nvidia-smi compute-apps --"
  nvidia-smi --query-compute-apps=pid,used_memory --format=csv
  echo "-- env --"
  echo "PY=${PY:-python3}"
  env | grep -E '^(PARAKEET|NEMO_SPEECH|SHERPA)_' | sort
} > "$PRE" 2>&1
A=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8000/health)
B=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8004/health)
if [ "$A" != 200 ] || [ "$B" != 200 ]; then
  echo "ABORT: health A=$A B=$B" | tee -a "$PRE"; exit 9
fi
T0=$(date +%s)
bash "$REPO/bench/04/run_pass.sh" "$ENGINE" "$OUT" "$@"
RC=$?
T1=$(date +%s)
{
  echo "=== post-pass $(date -Is) ==="
  echo "wall_s=$((T1-T0))  rc=$RC"
  python3 - "$OUT/utterances.jsonl" <<'PY'
import json,sys,os
p=sys.argv[1]
if not os.path.exists(p):
    print("no utterances.jsonl"); raise SystemExit
n=err=to=0; ids=[]
for line in open(p):
    line=line.strip()
    if not line: continue
    r=json.loads(line); n+=1
    if r.get("error"): err+=1; ids.append((r.get("id"), str(r.get("error"))[:160]))
    if r.get("timed_out"): to+=1
print("utterances=%d errors=%d timed_out=%d err_pct=%.2f%%" % (n,err,to,100.0*err/max(n,1)))
for i,e in ids[:20]: print("  ERR %s: %s" % (i,e))
PY
} > "$OUT/post-pass.txt" 2>&1
cat "$OUT/post-pass.txt"
exit $RC
