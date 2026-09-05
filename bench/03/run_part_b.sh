#!/usr/bin/env bash
# Task 03 Part B run driver. Copy of bench/02/run_part_d.sh with five changes:
#   * paths point at bench/03 (loadgen.py, runs/, the Tier A log);
#   * the warm-up is opt-in (WARM=1), because task 03 Part B warms both servers
#     once before r0 and after any restart, not before every run;
#   * box state (uptime, ps aux --sort=-%cpu | head -5, top -bn1 | head -12,
#     plus gnome-shell alone at 1 s so the number is instantaneous) is captured
#     into <outdir>/box-before.txt and <outdir>/box-after.txt;
#   * the snapshot file is snapshot-min<SNAP/60>.txt -- minute 29 of a 30-minute
#     run, minute 9 of a 10-minute one;
#   * LOGA/LOGB are env-overridable (added for Part C, where Tier A is restarted
#     onto a different log file); unset, they default to Part B's two logs, so a
#     Part B invocation behaves exactly as every Part B run did.
# Everything else -- health gate, detached 1 Hz sampler at duration+60, detached
# loadgen with nohup, run-meta.txt, the after-the-fact server-log grep -- is
# task 02's, unchanged.
#
# Usage: bash bench/03/run_part_b.sh NAME DURATION SNAP_AFTER_S [loadgen args...]
#   WARM=1 bash bench/03/run_part_b.sh r0-control 1800 1740 --floor-deadline 30
set -u
R=/home/ryan/Repos/Hexapod
PY=/home/ryan/venvs/vllm/bin/python
NAME="$1"; DUR="$2"; SNAP="$3"; shift 3
OUT="$R/bench/03/runs/$NAME"
mkdir -p "$OUT"
cd "$R" || exit 1

say() { echo "[$(date -Is)] $*"; }

box() {  # $1 = output file, $2 = label
  {
    echo "=== box state $2 for $NAME ==="
    echo "=== date -Is ==="; date -Is
    echo "=== uptime ==="; uptime
    echo "=== ps aux --sort=-%cpu | head -5   (%CPU is a LIFETIME AVERAGE) ==="
    ps aux --sort=-%cpu | head -5
    echo "=== top -bn1 | head -12   (instantaneous) ==="
    top -bn1 | head -12
    echo "=== gnome-shell alone, top -bn2 -d 1 (2nd sample = instantaneous) ==="
    GS=$(pgrep -x gnome-shell | paste -sd, -)
    if [ -n "${GS:-}" ]; then top -bn2 -d 1 -p "$GS" | tail -6; else echo "(no gnome-shell process)"; fi
    echo "=== gnome-shell, /proc utime+stime delta over 1 s, % of ONE core ==="
    bash -c 'HZ=$(getconf CLK_TCK); for q in $(pgrep -x gnome-shell); do a=$(awk "{print \$14+\$15}" /proc/$q/stat); sleep 1; b=$(awk "{print \$14+\$15}" /proc/$q/stat); awk -v a=$a -v b=$b -v hz=$HZ -v q=$q -v u="$(ps -o user= -p $q | tr -d " ")" "BEGIN{printf \"pid %s (%s) %.1f %% of one core\n\", q, u, 100*(b-a)/hz}"; done'

  } > "$1" 2>&1
}

for p in 8000 8004; do
  c=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$p/health")
  say "health $p = $c"
  [ "$c" = "200" ] || { say "ABORT: port $p not healthy"; exit 2; }
done

if [ "${WARM:-0}" = "1" ]; then
  say "warmup tier-a"
  $PY bench/01/warmup.py > "$OUT/warmup-a.txt" 2>&1; say "warmup-a rc=$?"
  say "warmup tier-b"
  VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b $PY bench/01/warmup.py > "$OUT/warmup-b.txt" 2>&1; say "warmup-b rc=$?"
else
  say "warmup skipped (WARM=0); both servers already warm, no restart since"
fi

box "$OUT/box-before.txt" BEFORE
say "box-before.txt written"

# The two engine logs the after-the-fact error grep reads. Overridable from the
# environment for Part C, where Tier A is restarted onto a different log file
# (r7 batched-8192, r8 no-spec, r9 DFlash2); the defaults are Part B's, so an
# invocation that sets neither behaves exactly as every Part B run did.
LOGA="${LOGA:-bench/03/logs/vllm-a-step7.log}"
LOGB="${LOGB:-bench/02/logs/vllm-b-restored.log}"
wc -l "$LOGA" "$LOGB" > "$OUT/server-log-lines-before.txt"
LA=$(awk 'NR==1{print $1}' "$OUT/server-log-lines-before.txt")
LB=$(awk 'NR==2{print $1}' "$OUT/server-log-lines-before.txt")

say "starting gpu_sample.sh $((DUR+60)) -> $OUT/gpu.csv"
nohup bash bench/02/gpu_sample.sh $((DUR+60)) "$OUT/gpu.csv" > "$OUT/gpu_sample.log" 2>&1 &
GPID=$!
sleep 1

START_ISO=$(date -Is)
say "starting loadgen (duration $DUR) args: $*"
nohup $PY bench/03/loadgen.py --model tier-a --priority-mode send \
    --duration "$DUR" --out "$OUT" "$@" > "$OUT/loadgen.log" 2>&1 &
LPID=$!
echo "run=$NAME loadgen_pid=$LPID gpu_sample_pid=$GPID driver_start=$START_ISO duration=$DUR extra_args=$*" \
    | tee "$OUT/run-meta.txt"

(
  sleep "$SNAP"
  {
    echo "=== snapshot at minute $((SNAP/60)) of $NAME ==="
    echo "=== date -Is ==="; date -Is
    echo "=== free -h ==="; free -h
    echo "=== nvidia-smi ==="; nvidia-smi
    echo "=== tier-a /metrics (prefix_cache|spec_decode|preempt|num_requests) ==="
    curl -s http://127.0.0.1:8000/metrics | grep -E 'prefix_cache|spec_decode|preempt|num_requests'
    echo "=== tier-b /metrics (prefix_cache|spec_decode|preempt|num_requests) ==="
    curl -s http://127.0.0.1:8004/metrics | grep -E 'prefix_cache|spec_decode|preempt|num_requests'
  } > "$OUT/snapshot-min$((SNAP/60)).txt" 2>&1
  echo "[$(date -Is)] snapshot written"
) &

wait "$LPID"; RC=$?
say "loadgen exited rc=$RC"
wait "$GPID" 2>/dev/null
say "gpu_sample exited"

box "$OUT/box-after.txt" AFTER
say "box-after.txt written"

{
  echo "# server log growth and error grep for $NAME"
  echo "# before: $LOGA=$LA lines, $LOGB=$LB lines"
  echo "# after:  $(wc -l < "$LOGA") / $(wc -l < "$LOGB")"
  for pair in "$LOGA:$LA:tier-a" "$LOGB:$LB:tier-b"; do
    f=${pair%%:*}; rest=${pair#*:}; n=${rest%%:*}; tag=${rest#*:}
    echo
    echo "== $tag ($f), lines $((n+1))..$(wc -l < "$f") =="
    echo "\$ tail -n +$((n+1)) $f | grep -inE 'error|traceback|out of memory|oom|cuda error|abort|exception|restart|preempt'"
    tail -n +$((n+1)) "$f" | grep -inE 'error|traceback|out of memory|oom|cuda error|abort|exception|restart|preempt' || echo "(no matches)"
  done
} > "$OUT/server-log-watch.txt" 2>&1

echo "END_ISO=$(date -Is) loadgen_rc=$RC" >> "$OUT/run-meta.txt"
say "done $NAME rc=$RC"
exit "$RC"
