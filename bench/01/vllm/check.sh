#!/usr/bin/env bash
# Companion to serve.sh: wait for /health, report memory, do one 8-token chat
# completion, dump the counters that Part D and Part E care about.
# Safe to run repeatedly; it never writes to the model cache.
#
#   ./check.sh                 # defaults: port 8000, final step (7)
#   STEP=4 ./check.sh          # read the step-4 log for the memory lines
#   LOG=.../vllm-final.log ./check.sh
#
# Deeper per-step verification lives in probe.py (prefix, mtp, perf, tools,
# vision, bigctx). This script is only the liveness + memory check.

set -uo pipefail

PORT="${PORT:-8000}"
HOST="${HOST:-127.0.0.1}"
STEP="${STEP:-7}"
TIMEOUT="${TIMEOUT:-900}"
SERVED="${SERVED:-tier-a}"
BASE="http://${HOST}:${PORT}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
LOG="${LOG:-$REPO_ROOT/bench/01/logs/vllm-step${STEP}.log}"

echo "== waiting for ${BASE}/health (timeout ${TIMEOUT}s) =="
start=$(date +%s)
until curl -sf "${BASE}/health" >/dev/null 2>&1; do
  el=$(( $(date +%s) - start ))
  if [ "$el" -ge "$TIMEOUT" ]; then
    echo "FAIL: /health did not come up within ${TIMEOUT}s"
    [ -f "$LOG" ] && { echo "--- last 40 lines of $LOG ---"; tail -40 "$LOG"; }
    exit 1
  fi
  printf '\r  ... %ds' "$el"; sleep 5
done
echo; echo "healthy after $(( $(date +%s) - start ))s at $(date -Is)"

echo
echo "== host memory (the only real number on this box) =="
free -h
echo
echo "NOTE: GB10 is a unified-memory part. Verified on gx10-1 2026-09-04:"
echo "  nvidia-smi --query-gpu=memory.used,memory.total  ->  [N/A], [N/A]"
echo "Use free -h and vLLM's own accounting below. Power/temp still work:"
nvidia-smi --query-gpu=power.draw,temperature.gpu,clocks.sm --format=csv 2>/dev/null || true

echo
echo "== vLLM's own accounting, from ${LOG} =="
if [ -f "$LOG" ]; then
  grep -a -E 'Available KV cache memory|GPU KV cache size|Maximum concurrency|Actual usage is|init engine|attention block size' "$LOG" | tail -8 \
    || echo "  (no memory lines yet)"
else
  echo "  (log not found: $LOG)"
fi

echo
echo "== kernel selection (sm_121 evidence) =="
[ -f "$LOG" ] && grep -a -E 'LinearKernel|attention backend|resolved query dtypes|GDN|DeepGEMM' "$LOG" | tail -8

echo
echo "== models endpoint =="
curl -s "${BASE}/v1/models" | head -c 600; echo

echo
echo "== one 8-token chat completion =="
echo "(after a restart the FIRST request pays a Triton JIT spike: ~21 s vs ~0.9 s warm)"
REQ='{"model":"'"$SERVED"'","messages":[{"role":"user","content":"Say hello in five words."}],"max_tokens":8,"temperature":0.7,"top_p":0.8,"presence_penalty":1.5,"chat_template_kwargs":{"enable_thinking":false}}'
t0=$(date +%s.%N)
RESP=$(curl -s -X POST "${BASE}/v1/chat/completions" -H 'Content-Type: application/json' -d "$REQ")
t1=$(date +%s.%N)
echo "wall: $(awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.3f s", b-a}')"
echo "$RESP" | python3 -c '
import json,sys
try: d=json.load(sys.stdin)
except Exception as e: print("  (unparseable response: %s)"%e); raise SystemExit(1)
if "error" in d: print("  ERROR:", d["error"]); raise SystemExit(1)
c=d["choices"][0]["message"]
print("  content         :", repr(c.get("content"))[:200])
if c.get("reasoning_content"): print("  reasoning_content:", repr(c["reasoning_content"])[:120])
u=d.get("usage") or {}
print("  usage           :", json.dumps(u))
' || echo "$RESP"

echo
echo "== prefix-cache and spec-decode counters =="
echo "(prefix cache only engages above ~3.2k-token prompts: 1600-token blocks)"
curl -s "${BASE}/metrics" | grep -aE '^vllm:(spec_decode_num_(accepted|draft)|prefix_cache_(queries|hits))' | grep -v _created || \
  echo "  (no counters yet; they appear once traffic has run)"
