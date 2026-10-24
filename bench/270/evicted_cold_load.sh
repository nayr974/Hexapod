#!/usr/bin/env bash
# Brief 270: one engine cold load after the PLE table is evicted.
#
# PRECONDITION, already satisfied by the caller and NOT re-done here: the
# restore guard `hexapod-tier-a-restore` is armed (90 min, starts the engine
# unconditionally) and was VERIFIED by reading its timer. This script stops the
# engine; if it dies at any point the guard brings the engine back.
#
# The eviction is `posix_fadvise(DONTNEED)` over ONE named file. It deletes
# nothing, writes nothing to the file, and never touches the weights.
set -u
WT=/home/ryan/b270/wt
T=/home/ryan/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4/language_model.model.layers.1.ple.ple_embedding.ngram_embedding.packed_u8
OUT=/home/ryan/bench-archive/270
mkdir -p "$OUT"
REC="$OUT/1hz.tsv"
say(){ printf '%s %s\n' "$(date -u +%FT%T.%3NZ)" "$*"; }
mc(){ python3 "$WT/bench/270/ple_cache_state.py" mincore "$T" | awk '/resident/{print}'; }

say "######## 270 BEGIN  (guard armed, fires 04:41:36Z)"
say "argv capture (read-only):"
python3 "$WT/deploy/model-performance-d9d10/live_plan.py" capture 2>&1 | tail -3 | sed 's/^/    /'

say "mincore BEFORE the stop:"; mc | sed 's/^/    /'
say "free BEFORE: $(free -m | awk 'NR==2{print "used "$3" buff/cache "$6" avail "$7}')"

say "######## STOPPING the engine by name, docker stop -t 30 (never docker rm)"
docker stop -t 30 qwen38-flash >/dev/null 2>&1; src=$?
say "docker stop rc=$src  state now: $(docker inspect qwen38-flash --format '{{.State.Status}}')"
[ "$src" -eq 0 ] || { say "STOP FAILED -- the guard will restore; aborting the measurement"; exit 1; }

say "mincore AFTER the stop, BEFORE the eviction:"; mc | sed 's/^/    /'
say "######## EVICTING the table (one file, posix_fadvise DONTNEED)"
python3 "$WT/bench/270/ple_cache_state.py" evict "$T" --commit 2>&1 | sed 's/^/    /'
say "free AFTER evict: $(free -m | awk 'NR==2{print "used "$3" buff/cache "$6" avail "$7}')"

say "######## STARTING the engine by the route every boot uses"
docker start qwen38-flash >/dev/null 2>&1; rc=$?
STARTED=$(docker inspect qwen38-flash --format '{{.State.StartedAt}}')
say "docker start rc=$rc  StartedAt=$STARTED"
[ "$rc" -eq 0 ] || { say "START FAILED -- the guard will restore"; exit 1; }

printf 'iso\tused_mb\tbuffcache_mb\tavail_mb\n' > "$REC"
say "1 Hz record -> $REC ; waiting for the serve line, ceiling 1800s"
CEIL=$(( $(date -u +%s) + 1800 ))
SERVE=""
while :; do
  printf '%s\t%s\n' "$(date -u +%FT%T.%3NZ)" \
    "$(free -m | awk 'NR==2{print $3"\t"$6"\t"$7}')" >> "$REC"
  SERVE=$(docker logs -t --since "$STARTED" qwen38-flash 2>&1 \
          | grep -F 'Application startup complete.' | tail -1 | awk '{print $1}')
  [ -n "$SERVE" ] && break
  if [ "$(date -u +%s)" -ge "$CEIL" ]; then
    say "CEILING 1800s PASSED with no serve line -- NOT a measurement; guard still armed"
    exit 3
  fi
  sleep 1
done

say "######## SERVE LINE $SERVE"
say "mincore AT SERVE:"; mc | sed 's/^/    /'
LOAD=$(python3 - "$STARTED" "$SERVE" <<'P'
import sys,datetime as dt
f=lambda s: dt.datetime.fromisoformat(s.replace('Z','+00:00'))
print(f"{(f(sys.argv[2])-f(sys.argv[1])).total_seconds():.3f}")
P
)
say "LOAD TIME (serve line minus container start, 265's definition): ${LOAD} s"
say "  265's worst of 42: 584.464 s     the barrier bound: 877.2 s"
say "######## MODEL CHECK: up is a real completion on qwen3.8-flash-next"
MODELS=$(curl -s -m 20 http://127.0.0.1:18300/v1/models | head -c 300)
say "  /v1/models: $MODELS"
case "$MODELS" in *qwen3.8-flash-next*) say "  CONFIRMED UP on qwen3.8-flash-next"
  systemctl --user stop hexapod-tier-a-restore.timer 2>/dev/null
  say "  guard DISARMED on a confirmed-up finish" ;;
  *) say "  NOT CONFIRMED -- GUARD LEFT ARMED on purpose" ;;
esac
say "free AT SERVE: $(free -m | awk 'NR==2{print "used "$3" buff/cache "$6" avail "$7}')"
say "######## 270 END"
