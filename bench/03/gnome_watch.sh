#!/usr/bin/env bash
# Task 03 Part B: is gnome-shell ever above 100 % CPU *instantaneously* while a
# run is in flight?  `ps aux` reports a LIFETIME average (Ryan's gnome-shell,
# PID 42271, carries a large one from the desktop session task 02 ran under),
# so this samples utime+stime from /proc/<pid>/stat over a 1 s window instead
# and prints percent-of-one-core, which is the same unit `top` uses.
# Usage: bash bench/03/gnome_watch.sh DURATION_S PERIOD_S OUT
set -u
DUR="${1:-16000}"; PER="${2:-60}"; OUT="${3:-bench/03/runs/gnome-shell-watch.txt}"
HZ=$(getconf CLK_TCK)
mkdir -p "$(dirname "$OUT")"
{ echo "# gnome-shell instantaneous CPU, 1 s /proc delta, percent of ONE core"
  echo "# CLK_TCK=$HZ  period=${PER}s  duration=${DUR}s  started $(date -Is)"
  echo "# columns: iso_timestamp pid comm pct_one_core cpu_idle_pct_whole_box"
} >> "$OUT"
END=$(( $(date +%s) + DUR ))
jif() { awk '{ n=split($0,f," "); print f[14]+f[15] }' "/proc/$1/stat" 2>/dev/null; }
idle_pair() { awk '/^cpu /{t=0; for(i=2;i<=NF;i++) t+=$i; print t, $5}' /proc/stat; }
while [ "$(date +%s)" -lt "$END" ]; do
  PIDS=$(pgrep -x gnome-shell | tr '\n' ' ')
  declare -A A=()
  for p in $PIDS; do A[$p]=$(jif "$p"); done
  read -r T0 I0 <<<"$(idle_pair)"
  sleep 1
  read -r T1 I1 <<<"$(idle_pair)"
  BOXIDLE=$(awk -v a="$I1" -v b="$I0" -v c="$T1" -v d="$T0" 'BEGIN{printf "%.1f", (c-d)>0?100*(a-b)/(c-d):-1}')
  ts=$(date -Is)
  for p in $PIDS; do
    n1=$(jif "$p"); n0=${A[$p]:-}
    [ -n "$n0" ] && [ -n "$n1" ] || continue
    pct=$(awk -v a="$n1" -v b="$n0" -v hz="$HZ" 'BEGIN{printf "%.1f", 100*(a-b)/hz}')
    who=$(ps -o user= -p "$p" | tr -d ' ')
    printf '%s %s %s %s %s\n' "$ts" "$p" "gnome-shell($who)" "$pct" "$BOXIDLE" >> "$OUT"
  done
  unset A
  sleep "$((PER-1))"
done
echo "# ended $(date -Is)" >> "$OUT"
