#!/usr/bin/env bash
# wait_health.sh <host> <port> <t0-epoch-seconds> <label> [max-seconds]
# gx10-2 variant of bench/09/partB/wait_health.sh. The only change is that the
# host is a parameter: on this box the engines bind the LAN address
# (${HEXAPOD_BIND_ADDR}, 10.0.0.46 today), not 127.0.0.1, so the original
# script's hardcoded loopback would never see them. 1 Hz poll, same as task 09.
H="$1"; P="$2"; T0="$3"; LABEL="$4"; MAX="${5:-900}"
for i in $(seq 1 "$MAX"); do
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 2 "http://$H:$P/health" 2>/dev/null)
  if [ "$code" = "200" ]; then
    now=$(date +%s)
    echo "$LABEL: /health 200 on $H:$P at $(date -Is), t+$((now - T0)) s from t0"
    exit 0
  fi
  sleep 1
done
now=$(date +%s)
echo "$LABEL: /health on $H:$P NOT 200 after $MAX polls (t+$((now - T0)) s); last code=$code"
exit 1
