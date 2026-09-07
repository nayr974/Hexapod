#!/bin/bash
# sample enP7s7 NM state + IPv6 LL address presence + reachability of the robot every 5 s
PEER='fe80::cc0:6cb1:816e:f2e5%enP7s7'
echo "# enP7s7 NM cycle watch, 5 s samples, started $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "# columns: utc | nmcli-state | enP7s7 fe80 addr | ping1 result"
for i in $(seq 1 96); do
  T=$(date -u +%H:%M:%SZ)
  ST=$(nmcli -g GENERAL.STATE dev show enP7s7 2>/dev/null | tr -d '\n')
  A=$(ip -6 -br addr show enP7s7 2>/dev/null | awk '{print $3}')
  [ -z "$A" ] && A="(none)"
  P=$(ping -c 1 -W 1 "$PEER" 2>&1 | grep -oE 'time=[0-9.]+ ms' || echo "UNREACHABLE")
  echo "$T | $ST | $A | $P"
  sleep 5
done
echo "# done $(date -u +%Y-%m-%dT%H:%M:%SZ)"
