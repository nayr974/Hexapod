#!/usr/bin/env bash
# 434 window: arm E. Arms the restore guard BEFORE the stop (window_receipt.sh arm_guard's form:
# a transient --user timer, verified by reading list-timers), stops qwen38-flash, builds the arm-E
# checkpoint (bulk NVMe write, engine down), checks its dtypes and values, runs ONE bench container
# qwen38-flash-bench434 (live image, live argv except model path and port, 127.0.0.1), measures,
# stops and removes THAT container by name, starts qwen38-flash, waits for Tier A, and only then
# disarms the guard. The guard itself also stops the bench container by name before its start.
# Run detached: systemd-run --user --unit=b434-window --collect -p WorkingDirectory=$B /bin/bash $B/scripts/window.sh
set -u
B=/home/ryan/bench-archive/434; RAW=$B/raw; SC=$B/scripts; PY=$B/venv/bin/python
LIVE=$(ls -d /home/ryan/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/*)
RT=/home/ryan/.cache/qwen38-mia-runtime/e74e7af934c1-mtp0-d8/files
ENGINE=qwen38-flash; BENCH=qwen38-flash-bench434; PORT=18434; TIERA=18300
GUARD=b434-guard; GUARD_MIN=150
OUT=$B/out; CKPT=$OUT/ckpt; PLE=$OUT/ple_cache/bench434
TBL=$PLE/language_model.model.layers.1.ple.ple_embedding.ngram_embedding.packed_u8
LOG=$RAW/window.log; log() { echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }
STOPPED=0; FAILED=""

snap() {  # $1 label
  { echo "== $1 $(date -u +%FT%TZ)"; free -b; grep -E '^(MemAvailable|MemFree|Cached|AnonPages|Mapped|Shmem|Dirty|SwapFree):' /proc/meminfo
    nvidia-smi --query-gpu=memory.used,memory.total --format=csv 2>&1
    nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv 2>&1
    local id; id=$(docker inspect -f '{{.Id}}' "$BENCH" 2>/dev/null)
    if [ -n "$id" ]; then local cg=/sys/fs/cgroup/system.slice/docker-$id.scope
      echo "bench cgroup memory.current $(cat $cg/memory.current 2>/dev/null) peak $(cat $cg/memory.peak 2>/dev/null)"
      grep -E '^(anon|file|file_mapped|shmem) ' $cg/memory.stat 2>/dev/null; fi
    local bp; bp=$(systemctl --user show brain.service -p MainPID --value)
    echo "brain cgroup procs RSS kB: $(for p in $(cat /sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/brain.service/cgroup.procs); do awk '/^VmRSS/{print $2}' /proc/$p/status; done | paste -sd+ | bc) (main $bp)"; } >> "$RAW/mem-snapshots.txt" 2>&1
}

restore() {
  if [ "$(docker inspect -f '{{.State.Status}}' "$BENCH" 2>/dev/null)" != "" ]; then
    docker logs "$BENCH" > "$RAW/server-E.full.log" 2>&1
    docker stop -t 30 "$BENCH" >/dev/null 2>&1; log "bench docker stop rc=$?"
    docker rm "$BENCH" >/dev/null 2>&1; log "bench docker rm rc=$? (by name $BENCH)"
  fi
  [ "$STOPPED" = 1 ] || return 0
  log "docker start $ENGINE"; docker start "$ENGINE" >/dev/null 2>&1; local rc=$?
  START_UTC=$(date -u +%FT%TZ); log "ENGINE START rc=$rc at $START_UTC; StartedAt $(docker inspect $ENGINE --format '{{.State.StartedAt}}')"
  local c=000
  for i in $(seq 1 300); do
    c=$(curl -s -o /dev/null -w '%{http_code}' --max-time 4 http://127.0.0.1:$TIERA/v1/models)
    [ "$c" = 200 ] && break
    [ "$(docker inspect $ENGINE --format '{{.State.Status}}')" != running ] && { log "ENGINE NOT RUNNING during load"; break; }
    sleep 5
  done
  log "ENGINE UP: TierA /v1/models http $c"
  if [ "$c" = 200 ]; then systemctl --user stop "$GUARD.timer"; log "guard disarmed (clean finish)"; else log "guard LEFT ARMED"; fi
  snap "engine-up"
}

log "window open; engine $(docker inspect $ENGINE --format '{{.State.Status}} {{.State.StartedAt}}'); live snapshot $LIVE"
# preconditions, all read BEFORE the guard and the stop
M=$(grep -c ' MATCH$' $RAW/sha256-shards.txt 2>/dev/null); [ "$M" = 33 ] || { log "REFUSING: sha256 MATCH count '$M' != 33"; exit 2; }
[ -s $RAW/scan.json ] || { log "REFUSING: no scan.json"; exit 2; }
[ -e "$OUT" ] && { log "REFUSING: $OUT exists"; exit 2; }
docker inspect "$BENCH" >/dev/null 2>&1 && { log "REFUSING: a container named $BENCH already exists"; exit 2; }
ss -ltn | grep -q ":$PORT " && { log "REFUSING: port $PORT in use"; exit 2; }
AVAIL=$(df -B1 --output=avail / | tail -1 | tr -d ' '); [ "$AVAIL" -gt 152500000000 ] || { log "REFUSING: avail $AVAIL < output 102.5 GB + 50 GB"; exit 2; }
log "preconditions ok: 33 MATCH, scan.json, avail $AVAIL"

systemctl --user reset-failed "$GUARD.service" 2>/dev/null
systemd-run --user --on-active="${GUARD_MIN}min" --unit="$GUARD" --timer-property=AccuracySec=1s \
  /bin/sh -c "/usr/bin/docker stop -t 30 $BENCH; /usr/bin/docker start $ENGINE" >> "$LOG" 2>&1
T=$(systemctl --user list-timers "$GUARD.timer" --no-pager 2>/dev/null | sed -n 2p | tr -s ' ' | cut -d' ' -f1-4)
[ -n "$T" ] || { log "GUARD FAILED TO ARM -- not stopping the engine"; exit 1; }
log "GUARD ARMED ($GUARD.timer, ${GUARD_MIN} min), fires $T"
trap 'log "trap: EXIT"; restore' EXIT
docker stop -t 30 "$ENGINE" >/dev/null 2>&1; rc=$?; STOPPED=1
log "ENGINE DOWN: docker stop rc=$rc; state $(docker inspect $ENGINE --format '{{.State.Status}} {{.State.FinishedAt}}')"
sleep 10; snap "engine-stopped"

# (2) build
log "build start"; t0=$(date +%s)
$PY -I $SC/build.py $B/hf "$LIVE" $RAW/scan.json "$CKPT" > $RAW/build.json 2> $RAW/build.err; rc=$?
log "build.py rc=$rc in $(( $(date +%s) - t0 ))s"; [ $rc = 0 ] || { FAILED=build; exit 1; }
t0=$(date +%s); mkdir -p "$(dirname $PLE)"
$PY -I $RT/build_ple_packed_table.py "$CKPT" "$PLE" > $RAW/packed-table.log 2>&1; rc=$?
log "build_ple_packed_table.py (runtime's, sha256 $(sha256sum $RT/build_ple_packed_table.py | cut -c1-12)) rc=$rc in $(( $(date +%s) - t0 ))s"
[ $rc = 0 ] || { FAILED=packed; exit 1; }
$PY -I -c "import os,sys;fd=os.open(sys.argv[1],os.O_RDONLY);os.fdatasync(fd);os.close(fd)" "$TBL"
$PY -I $SC/dtypes.py "$CKPT" "$LIVE" "$PLE" > $RAW/dtypes-out.txt 2>&1; rc=$?
log "dtypes check rc=$rc: $(tail -1 $RAW/dtypes-out.txt)"; [ $rc = 0 ] || { FAILED=dtypes; exit 1; }
$PY -I $SC/verify.py $B/hf "$CKPT" "$TBL" > $RAW/verify.json 2>&1; rc=$?
log "value check rc=$rc: $(cat $RAW/verify.json)"; [ $rc = 0 ] || { FAILED=verify; exit 1; }
# cold start for the table: drop its (clean, synced) pages, and the FP8 shards', from the page cache
$PY -I -c "
import os,sys
for p in sys.argv[1:]:
    fd=os.open(p,os.O_RDONLY); os.posix_fadvise(fd,0,0,os.POSIX_FADV_DONTNEED); os.close(fd)" "$TBL" $CKPT/model-ngramfp8-*.safetensors
log "page cache: DONTNEED on the packed table and the FP8 shards"
snap "built"

# (3) the bench container
BRAIN_KB=$(for p in $(cat /sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/brain.service/cgroup.procs); do awk '/^VmRSS/{print $2}' /proc/$p/status; done | paste -sd+ | bc)
FLOOR=$(( BRAIN_KB * 1024 + 8 * 1024 * 1024 * 1024 )); log "brain RSS ${BRAIN_KB} kB; memory floor (MemAvailable) $FLOOR B = brain RSS + 8 GiB"
mapfile -t ARGV < <(docker inspect $ENGINE --format '{{json .Args}}' | $PY -I -c "
import json,sys
a=json.load(sys.stdin); assert a[0]=='serve' and a[1].startswith('local-inference-lab/'), a[:2]
a=a[1:]; a[0]='/bench434/ckpt'
i=a.index('--port'); a[i+1]='$PORT'; assert a[a.index('--host')+1]=='127.0.0.1'
print('\n'.join(a))")
mapfile -t ENVS < <(docker inspect $ENGINE --format '{{json .Config.Env}}' | $PY -I -c "
import json,sys,subprocess
live=json.load(sys.stdin); img=set(json.loads(subprocess.check_output(['docker','image','inspect','$(docker inspect $ENGINE --format '{{.Image}}')','--format','{{json .Config.Env}}'])))
for e in live:
    if e in img: continue
    k=e.split('=',1)[0]
    if k=='VLLM_PLE_PACKED_TABLE_DIR': e=k+'=/bench434/ple_cache/bench434'
    print('-e'); print(e)")
MOUNTS=()
while read -r src dst mode; do
  case "$dst" in /root/.cache/huggingface) MOUNTS+=(-v "$src:$dst:ro");; /root/.cache/vllm) MOUNTS+=(-v "$B/vllm-cache:$dst");; *) MOUNTS+=(-v "$src:$dst:ro");; esac
done < <(docker inspect $ENGINE --format '{{range .Mounts}}{{.Source}} {{.Destination}} {{.Mode}}{{println}}{{end}}' | sed '/^$/d')
mkdir -p $B/vllm-cache
IMG=$(docker inspect $ENGINE --format '{{.Image}}')
{ echo "image $IMG"; printf 'env key: %s\n' $(printf '%s\n' "${ENVS[@]}" | grep -v '^-e$' | cut -d= -f1); printf 'mount: %s\n' "${MOUNTS[@]}" | grep -v '^mount: -v$'; printf 'argv: %s\n' "${ARGV[@]}"; } > $RAW/bench-container.txt
log "docker run $BENCH (image ${IMG:7:12}, port $PORT, model /bench434/ckpt)"
t0=$(date +%s.%N)
docker run -d --name "$BENCH" --network host --ipc host --shm-size 67108864 \
  --ulimit memlock=-1:-1 --ulimit stack=67108864:67108864 --gpus all \
  --memory 103079215104 --memory-swap 103079215104 --cap-add SYS_NICE --cap-add SYS_PTRACE \
  --security-opt label=disable --log-opt max-size=100m --log-opt max-file=5 \
  "${ENVS[@]}" "${MOUNTS[@]}" -v "$OUT:/bench434:ro" "$IMG" "${ARGV[@]}" > $RAW/bench-container.id 2>> $LOG; rc=$?
log "docker run rc=$rc id $(cut -c1-12 $RAW/bench-container.id)"; [ $rc = 0 ] || { FAILED=run; exit 1; }
# memwatch: 2 s; MemAvailable under the floor -> stop the bench container by name (the arm fails with the numbers)
( echo -e "utc\tmem_available_b\tmem_free_b\tcached_b\tanon_b\tbench_cg_b"
  while [ "$(docker inspect -f '{{.State.Running}}' $BENCH 2>/dev/null)" = true ]; do
    ma=$(awk '/^MemAvailable:/{print $2*1024}' /proc/meminfo); mf=$(awk '/^MemFree:/{print $2*1024}' /proc/meminfo)
    ca=$(awk '/^Cached:/{print $2*1024}' /proc/meminfo); an=$(awk '/^AnonPages:/{print $2*1024}' /proc/meminfo)
    cg=$(cat /sys/fs/cgroup/system.slice/docker-$(cat $RAW/bench-container.id).scope/memory.current 2>/dev/null)
    echo -e "$(date -u +%FT%TZ)\t$ma\t$mf\t$ca\t$an\t$cg"
    if [ "${ma:-0}" -lt "$FLOOR" ]; then echo "MEMWATCH: MemAvailable $ma < floor $FLOOR -- docker stop $BENCH" >> $LOG; docker stop -t 10 $BENCH >/dev/null 2>&1; fi
    sleep 2
  done ) > $RAW/memwatch-E.tsv 2>&1 &
MW=$!
up=0
for i in $(seq 1 1200); do
  [ "$(docker inspect -f '{{.State.Running}}' $BENCH 2>/dev/null)" = true ] || break
  [ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 http://127.0.0.1:$PORT/health)" = 200 ] && { up=1; break; }
  sleep 2
done
LOAD=$(echo "$(date +%s.%N) - $t0" | bc)
if [ $up = 1 ]; then
  log "arm E: LOADED in ${LOAD}s"; snap "arm-E-afterload"
  timeout 900 /usr/bin/python3 -I $SC/client.py $PORT E $RAW 600 >> $LOG 2>&1; log "arm E: client rc=$?"
  snap "arm-E-afterruns"
else
  FAILED=load; log "arm E: DID NOT LOAD after ${LOAD}s (running: $(docker inspect -f '{{.State.Running}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}}' $BENCH 2>&1)); tail:"
  docker logs --tail 40 $BENCH >> $LOG 2>&1
fi
docker logs "$BENCH" > "$RAW/server-E.full.log" 2>&1
docker stop -t 30 "$BENCH" >/dev/null 2>&1; log "bench docker stop rc=$?"
kill $MW 2>/dev/null; wait $MW 2>/dev/null
docker rm "$BENCH" >/dev/null 2>&1; log "bench docker rm rc=$? (by name $BENCH)"
log "window end of arm (failed='${FAILED}')"
exit 0
