#!/usr/bin/env bash
# Task 10 Part A.3, the other half: what the warm costs when Tier A's prefix
# cache does NOT already hold this prefix.
#
# On this box brain.service is running the same prompts/, so Tier A's cache
# holds that prefix and a dev brain's warm turn hits it (cached 14112 on the
# first request of a fresh process). To measure a genuinely cold prefix
# without evicting the running brain's, each run gets its own prompts root:
# prompts/ copied with a unique marker line appended to AGENTS.md, so the text
# -- and therefore every block of it -- is one Tier A has never seen.
#
#   bash bench/10/partA/warm_cold_cache.sh 2
set -u
export PATH="$HOME/.local/bin:$PATH"
RUNS="${1:-2}"
PORT="${PORT:-8095}"
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$REPO"
TMP="$(mktemp -d)"

echo "# task 10 Part A.3 (cold prefix cache), gx10-1, $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "# one unique prompts root per run; /health polled at 20 Hz from t0"
echo
for i in $(seq 1 "$RUNS"); do
  root="$TMP/prompts-$i"
  cp -r prompts "$root"
  printf '\n<!-- cold-cache marker %s-%s: unique text, so this prefix is not in Tier A cache -->\n' \
      "$(date +%s%N)" "$i" >> "$root/AGENTS.md"
  rm -f "$TMP/dev.sqlite"*
  log="$TMP/brain-cold-$i.log"
  t0=$(date +%s.%N)
  BRAIN_PORT="$PORT" BRAIN_HOST=127.0.0.1 BRAIN_STORE_PATH="$TMP/dev.sqlite" \
    BRAIN_PROMPTS_ROOT="$root" BRAIN_STORE_SOCKET= BRAIN_VOICE_ENABLED=0 \
    BRAIN_PREFIX_WARM=1 uv run brain > "$log" 2>&1 &
  pid=$!
  t_ok=""
  while :; do
    now=$(date +%s.%N)
    [ -n "$(awk -v a="$now" -v b="$t0" 'BEGIN{print (a-b>120)?1:""}')" ] && break
    body=$(curl -s -m 2 "http://127.0.0.1:$PORT/health" 2>/dev/null || true)
    case "$body" in *'"status": "ok"'*|*'"status":"ok"'*) t_ok=$(date +%s.%N); break;; esac
    sleep 0.05
  done
  kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null
  line=$(grep -o 'prefix warm .*' "$log" | head -1)
  awk -v t0="$t0" -v b="${t_ok:-0}" -v l="$line" 'BEGIN{printf "cold prefix  status:ok %7.3f s  %s\n", b-t0, l}'
done
rm -rf "$TMP"
