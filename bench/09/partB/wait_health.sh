#!/usr/bin/env bash
# wait_health.sh <port> <t0-epoch-seconds> <label> [max-seconds]
# 1 Hz poll of http://127.0.0.1:<port>/health, reporting seconds since <t0>.
P="$1"; T0="$2"; LABEL="$3"; MAX="${4:-900}"
for i in $(seq 1 "$MAX"); do
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 2 "http://127.0.0.1:$P/health" 2>/dev/null)
  if [ "$code" = "200" ]; then
    now=$(date +%s)
    echo "$LABEL: /health 200 on :$P at $(date -Is), t+$((now - T0)) s from t0"
    exit 0
  fi
  sleep 1
done
now=$(date +%s)
echo "$LABEL: /health on :$P NOT 200 after $MAX polls (t+$((now - T0)) s); last code=$code"
exit 1
