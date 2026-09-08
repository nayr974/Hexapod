#!/usr/bin/env bash
#
# Task 24 Part E.1 -- the recipe's smoke request, verbatim, against our head.
#
# README.md:106-109, with `<head>` resolved to gx10-2 on the fabric
# (192.168.200.2:8000, from bench/24/env.sh). Read-only: one POST to
# /v1/chat/completions, nothing on this box is touched.
#
# /health is polled first, never /v1/models -- /v1/models returns 200 from
# config alone with a dead engine behind it (README.md:99, :314).
#
# Usage:  ./smoke.sh
set -eu

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../env.sh disable=SC1091
. "$HERE/../env.sh" 1
URL="${BENCH_URL:-http://${HEAD_IP}:${PORT}}"   # BENCH_URL only for testing the harness offline

now() { date -u +%Y-%m-%dT%H:%M:%SZ; }

echo "$(now) smoke test against $URL"
HCODE="$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$URL/health" 2>/dev/null || true)"
echo "$(now) GET $URL/health -> ${HCODE:-000}"
if [ "${HCODE:-000}" != "200" ]; then
  echo "the head is not serving yet; not sending the smoke request" >&2
  exit 1
fi

REQ='{"model":"glm-5.3-flash","messages":[{"role":"user","content":"2+2=?"}],
       "max_tokens":40,"chat_template_kwargs":{"enable_thinking":false}}'

echo "$(now) POST $URL/v1/chat/completions"
echo "  -d '$REQ'"
echo

T0="$(date -u +%s.%N)"
RESP="$(curl -s "$URL/v1/chat/completions" -H 'Content-Type: application/json' -d "$REQ")"
T1="$(date -u +%s.%N)"

echo "--- response ---"
if command -v jq >/dev/null 2>&1; then printf '%s\n' "$RESP" | jq . 2>/dev/null || printf '%s\n' "$RESP"
else printf '%s\n' "$RESP"; fi
echo "--- end ---"
echo

uv run --no-project python -c '
import json, sys
resp, t0, t1 = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
wall = t1 - t0
try:
    d = json.loads(resp)
    msg = d["choices"][0]["message"]
    u = d.get("usage", {})
    print("content     : %r" % (msg.get("content") or "")[:400])
    if msg.get("reasoning_content"):
        print("reasoning   : %r" % msg["reasoning_content"][:200])
    print("finish      : %s" % d["choices"][0].get("finish_reason"))
    print("prompt tok  : %s" % u.get("prompt_tokens"))
    print("output tok  : %s" % u.get("completion_tokens"))
    ct = u.get("completion_tokens") or 0
    print("wall        : %.3f s" % wall)
    if ct:
        print("tokens/s    : %.2f (output tokens / wall, includes TTFT)" % (ct / wall))
except Exception as e:
    print("could not parse the response as JSON: %s" % e)
    print("wall        : %.3f s" % wall)
' "$RESP" "$T0" "$T1"
echo "$(now) done"
