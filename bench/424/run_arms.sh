#!/usr/bin/env bash
# 424: the engine window. Arms a restart guard (transient --user timer that runs
# `docker start qwen38-flash`) BEFORE `docker stop`, runs arm B then arm C, each a
# llama-server on 127.0.0.1:18424, stops each by its PID, then starts the engine
# and waits for Tier A, and only then disarms the guard. Never rm, never recreate.
set -u
B=/home/ryan/bench-archive/424
RAW=$B/raw
BIN=$B/llama.cpp/build/bin/llama-server
PORT=18424
GUARD=b424-guard
GUARD_MIN=75
LOG=$RAW/window.log
log() { echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }
GIB8=$((8*1024*1024*1024))

memwatch() {  # $1 server pid, $2 arm
  local p=$1 a=$2 f=$RAW/memwatch-$2.tsv
  echo -e "utc\tmem_available_b\tmem_free_b\tcached_b\tswap_free_b\tsrv_vmrss_kb\tsrv_rssanon_kb\tsrv_rssfile_kb" > "$f"
  while kill -0 "$p" 2>/dev/null; do
    local ma mf ca sf r ra rf
    ma=$(awk '/^MemAvailable:/{print $2*1024}' /proc/meminfo); mf=$(awk '/^MemFree:/{print $2*1024}' /proc/meminfo)
    ca=$(awk '/^Cached:/{print $2*1024}' /proc/meminfo); sf=$(awk '/^SwapFree:/{print $2*1024}' /proc/meminfo)
    r=$(awk '/^VmRSS:/{print $2}' /proc/$p/status 2>/dev/null); ra=$(awk '/^RssAnon:/{print $2}' /proc/$p/status 2>/dev/null)
    rf=$(awk '/^RssFile:/{print $2}' /proc/$p/status 2>/dev/null)
    echo -e "$(date -u +%FT%TZ)\t$ma\t$mf\t$ca\t$sf\t$r\t$ra\t$rf" >> "$f"
    if [ "${ma:-0}" -lt "$GIB8" ]; then log "MEMWATCH $a: MemAvailable $ma < 8 GiB -- kill $p"; kill "$p"; fi
    sleep 2
  done
}

snap() {  # $1 label, $2 pid
  { echo "== $1 $(date -u +%FT%TZ)"; free -b; grep -E '^(MemAvailable|Cached|AnonPages|Mapped|Shmem):' /proc/meminfo
    [ -n "${2:-}" ] && grep -E '^(VmRSS|RssAnon|RssFile|RssShmem|VmSwap):' /proc/$2/status
    nvidia-smi --query-gpu=memory.used,memory.total --format=csv 2>&1
    nvidia-smi --query-compute-apps=pid,used_memory --format=csv 2>&1; } >> "$RAW/mem-snapshots.txt"
}

run_arm() {  # $1 arm, $2 dir
  local a=$1 d=$2 t0 sp mw up=0
  log "arm $a: start $BIN -m $d/Qwen3.8-Flash-Next-UD-IQ4_XS-00001-of-00004.gguf"
  snap "arm-$a-before" ""
  t0=$(date +%s.%N)
  "$BIN" -m "$d/Qwen3.8-Flash-Next-UD-IQ4_XS-00001-of-00004.gguf" --host 127.0.0.1 --port $PORT \
    -c 24576 -ngl 999 -lm mmap --fit off -np 1 --metrics --no-webui > "$RAW/server-$a.log" 2>&1 &
  sp=$!; log "arm $a: server pid $sp"
  memwatch "$sp" "$a" & mw=$!
  for i in $(seq 1 900); do
    kill -0 "$sp" 2>/dev/null || break
    [ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 http://127.0.0.1:$PORT/health)" = 200 ] && { up=1; break; }
    sleep 1
  done
  local load; load=$(echo "$(date +%s.%N) - $t0" | bc)
  if [ $up = 1 ]; then
    log "arm $a: LOADED in ${load}s"; snap "arm-$a-afterload" "$sp"
    timeout 700 /usr/bin/python3 -I "$B/scripts/client.py" $PORT "$a" "$RAW" 600 >> "$LOG" 2>&1; log "arm $a: client rc=$?"
    snap "arm-$a-afterruns" "$sp"
  else
    log "arm $a: DID NOT LOAD after ${load}s (server alive: $(kill -0 $sp 2>/dev/null && echo yes || echo no)); tail of its log:"
    tail -15 "$RAW/server-$a.log" >> "$LOG"
  fi
  kill "$sp" 2>/dev/null
  for i in $(seq 1 60); do kill -0 "$sp" 2>/dev/null || break; sleep 1; done
  kill -0 "$sp" 2>/dev/null && { log "arm $a: SIGKILL $sp"; kill -9 "$sp"; }
  wait "$sp" 2>/dev/null; log "arm $a: server $sp exited rc=$?"
  kill "$mw" 2>/dev/null; wait "$mw" 2>/dev/null
  sleep 5; snap "arm-$a-afterstop" ""
}

log "window open; engine $(docker inspect qwen38-flash --format '{{.State.Status}} {{.State.StartedAt}}')"
systemctl --user reset-failed "$GUARD.service" 2>/dev/null
systemd-run --user --on-active="${GUARD_MIN}min" --unit="$GUARD" --timer-property=AccuracySec=1s \
  /usr/bin/docker start qwen38-flash >> "$LOG" 2>&1
T=$(systemctl --user list-timers "$GUARD.timer" --no-pager 2>/dev/null | sed -n 2p | tr -s ' ' | cut -d' ' -f1-4)
if [ -z "$T" ]; then log "GUARD FAILED TO ARM -- not stopping the engine"; exit 1; fi
log "GUARD ARMED ($GUARD.timer, ${GUARD_MIN} min), fires $T"
docker stop -t 30 qwen38-flash >/dev/null 2>&1; rc=$?
log "ENGINE DOWN: docker stop rc=$rc; state $(docker inspect qwen38-flash --format '{{.State.Status}} {{.State.FinishedAt}}')"
sleep 10; snap "engine-stopped" ""
run_arm B "$B/hf/armB"
run_arm C "$B/hf/armC"
log "docker start qwen38-flash"; docker start qwen38-flash >/dev/null 2>&1; log "docker start rc=$?; StartedAt $(docker inspect qwen38-flash --format '{{.State.StartedAt}}')"
for i in $(seq 1 240); do
  c=$(curl -s -o /dev/null -w '%{http_code}' --max-time 4 http://127.0.0.1:18300/v1/models)
  [ "$c" = 200 ] && break
  [ "$(docker inspect qwen38-flash --format '{{.State.Status}}')" != running ] && { log "ENGINE NOT RUNNING during load"; break; }
  sleep 5
done
log "ENGINE UP: TierA /v1/models http $c"
if [ "$c" = 200 ]; then systemctl --user stop "$GUARD.timer"; log "guard disarmed (clean finish)"; else log "guard LEFT ARMED"; fi
snap "engine-up" ""
log "window closed"
