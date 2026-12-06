#!/bin/bash
# Samples the bench copy's own netns OutNoRoutes from start, through serve, to serve+12 min.
onr() { P=$(docker inspect tierb-bench-844 --format '{{.State.Pid}}' 2>/dev/null) || return; awk '/^Ip:/{if(!h){split($0,k);h=1}else{split($0,v);for(i in k)if(k[i]=="OutNoRoutes")print v[i]}}' /proc/$P/net/snmp; }
served=""
for i in $(seq 1 120); do
  echo "$(date -u +%TZ) OutNoRoutes $(onr)"
  if [ -z "$served" ] && docker logs tierb-bench-844 2>&1 | grep -q 'Application startup complete'; then served=$(date -u +%s); echo "SERVED $(date -u +%TZ)"; fi
  [ -n "$served" ] && [ $(( $(date -u +%s) - served )) -ge 720 ] && break
  docker inspect tierb-bench-844 >/dev/null 2>&1 || { echo "BENCH GONE"; break; }
  sleep 15
done
d=$(mktemp -d); docker cp tierb-bench-844:/root/.config/vllm/usage_stats.json "$d/u.json" 2>/dev/null && echo "usage file rows $(wc -l < $d/u.json)" || echo "usage file ABSENT"; rm -rf "$d"
docker logs tierb-bench-844 2>&1 | grep -ciE 'usage|connect|unreachable|resolv' | sed 's/^/log lines naming usage|connect|unreachable|resolv: /'
