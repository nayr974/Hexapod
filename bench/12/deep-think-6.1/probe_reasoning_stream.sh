#!/usr/bin/env bash
# Task 12, deep_think 6.1 additions. Two small direct requests to Tier A,
# read-only, no brain involved. Records the SSE field name that carries
# thinking tokens and the cadence of those chunks, and whether vLLM's
# `thinking_token_budget` is honoured by this build's qwen3 reasoning parser.
set -euo pipefail
BASE=${BASE:-http://127.0.0.1:8000}
OUT=${OUT:-$(dirname "$0")}
say() { printf '\n===== %s =====\n' "$*"; }

probe() {  # $1 = label, $2 = json body
  say "$1  $(date -u +%FT%T.%3NZ)"
  echo "$2" | python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin), indent=1))'
  curl -s -N -m 120 -H 'Content-Type: application/json' \
       -d "$2" "$BASE/v1/chat/completions" \
    | python3 -c '
import json, sys, time
t0 = time.monotonic()
first = {}
n = {"reasoning_content": 0, "reasoning": 0, "content": 0}
chars = {"reasoning_content": 0, "reasoning": 0, "content": 0}
stamps = []
finish = None
usage = None
for line in sys.stdin:
    line = line.strip()
    if not line.startswith("data:"):
        continue
    payload = line[5:].strip()
    if payload == "[DONE]":
        break
    obj = json.loads(payload)
    if obj.get("usage"):
        usage = obj["usage"]
    for ch in obj.get("choices") or ():
        d = ch.get("delta") or {}
        if ch.get("finish_reason"):
            finish = ch["finish_reason"]
        for k in ("reasoning_content", "reasoning", "content"):
            v = d.get(k)
            if v:
                dt = time.monotonic() - t0
                n[k] += 1
                chars[k] += len(v)
                first.setdefault(k, (dt, v[:60]))
                if k != "content" and len(stamps) < 400:
                    stamps.append(dt)
print("first chunk per field (s since request, first 60 chars):")
for k, (dt, v) in first.items():
    print(f"  {k:18s} t={dt:6.3f}s  {v!r}")
print("chunk counts:", n)
print("chars:", chars)
if len(stamps) > 2:
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    gaps_s = sorted(gaps)
    print(f"thinking chunks: {len(stamps)}  span {stamps[0]:.3f}..{stamps[-1]:.3f}s")
    print(f"inter-chunk gap: min {gaps_s[0]*1000:.1f} ms  p50 {gaps_s[len(gaps_s)//2]*1000:.1f} ms"
          f"  max {gaps_s[-1]*1000:.1f} ms  mean {sum(gaps)/len(gaps)*1000:.1f} ms")
    print(f"cadence: {len(stamps)/(stamps[-1]-stamps[0]):.2f} thinking chunks/s")
print("finish_reason:", finish)
print("usage:", usage)
'
}

Q='Answer briefly: is a wooden bridge or a steel bridge better for a small stream, and why?'

probe "1: enable_thinking, no budget" "$(python3 - "$Q" <<'PY'
import json, sys
print(json.dumps({
  "model": "tier-a",
  "messages": [{"role": "user", "content": sys.argv[1]}],
  "max_tokens": 80,
  "stream": True,
  "stream_options": {"include_usage": True},
  "chat_template_kwargs": {"enable_thinking": True},
}))
PY
)"

probe "2: enable_thinking + thinking_token_budget=32" "$(python3 - "$Q" <<'PY'
import json, sys
print(json.dumps({
  "model": "tier-a",
  "messages": [{"role": "user", "content": sys.argv[1]}],
  "max_tokens": 260,
  "stream": True,
  "stream_options": {"include_usage": True},
  "chat_template_kwargs": {"enable_thinking": True},
  "thinking_token_budget": 32,
}))
PY
)"
