#!/usr/bin/env bash
# Task 10 Part A.3: what the prefix warm adds to cold start.
#
# Starts a dev brain on a free port with its own store, polls /health at 20 Hz
# from a single t0 (the instant before exec), and reports the time to the first
# 200 and the time to `status: ok` -- which, with the warm on, is the first
# probe after the synthetic turn returned. Three runs each way.
#
#   bash bench/10/partA/warm_cold_start.sh 3 > bench/10/partA/03-prefix-warm.raw.txt
#
# Never touches brain.service: its own port (8095), its own store, the voice
# gateway off (18800 belongs to the running unit) and no store socket.
set -u
export PATH="$HOME/.local/bin:$PATH"
RUNS="${1:-3}"
PORT="${PORT:-8095}"
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$REPO"
TMP="$(mktemp -d)"

run_once() {  # $1: BRAIN_PREFIX_WARM value
  local warm="$1" log="$TMP/brain-$1-$2.log"
  rm -f "$TMP/dev.sqlite"*
  local t0 t_200 t_ok now
  t0=$(date +%s.%N)
  BRAIN_PORT="$PORT" BRAIN_HOST=127.0.0.1 BRAIN_STORE_PATH="$TMP/dev.sqlite" \
    BRAIN_PROMPTS_ROOT=prompts BRAIN_STORE_SOCKET= BRAIN_VOICE_ENABLED=0 \
    BRAIN_PREFIX_WARM="$warm" uv run brain > "$log" 2>&1 &
  local pid=$!
  t_200=""; t_ok=""
  while :; do
    now=$(date +%s.%N)
    if [ -n "$(awk -v a="$now" -v b="$t0" 'BEGIN{print (a-b>60)?1:""}')" ]; then break; fi
    body=$(curl -s -m 2 "http://127.0.0.1:$PORT/health" 2>/dev/null || true)
    if [ -n "$body" ]; then
      [ -z "$t_200" ] && t_200=$(date +%s.%N)
      case "$body" in *'"status": "ok"'*|*'"status":"ok"'*) t_ok=$(date +%s.%N); break;; esac
    fi
    sleep 0.05
  done
  kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null
  local warm_ms
  warm_ms=$(grep -o 'prefix warm [0-9]* ms' "$log" | grep -o '[0-9]*' | head -1)
  awk -v t0="$t0" -v a="${t_200:-0}" -v b="${t_ok:-0}" -v w="${warm_ms:-}" -v mode="$warm" \
      'BEGIN{printf "BRAIN_PREFIX_WARM=%s  first 200 %7.3f s  status:ok %7.3f s  warm turn %s ms\n",
             mode, a-t0, b-t0, (w==""?"-":w)}'
}

echo "# task 10 Part A.3, gx10-1, $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "# uv run brain on 127.0.0.1:$PORT, own store, voice off; /health polled at 20 Hz from t0"
echo
for i in $(seq 1 "$RUNS"); do run_once 1 "$i"; done
echo
for i in $(seq 1 "$RUNS"); do run_once 0 "$i"; done
rm -rf "$TMP"
