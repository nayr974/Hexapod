#!/usr/bin/env bash
# Task 19 window logger, run on gx10-2.
#
#   window_log.sh <outdir> <start ISO8601 UTC> <end ISO8601 UTC>
#
# Waits until <start>, then samples at 1 Hz until <end>:
#   gpu.tsv    utilisation, power, temperature, SM clock
#   procs.tsv  per-process GPU memory (which engine holds what)
#   mem.tsv    MemFree / MemAvailable / Cached -- MemFree is the one that matters
#              on a GB10 (task 04), and it is what the page-cache rule watches
# and records the three engines' log growth across the window by byte offset,
# so the extract is exactly the window and nothing before it. `append:` never
# truncates these logs (the units say so), which is what makes offsets safe.
set -u
OUT="$1"; START="$2"; END="$3"
LOGDIR=/home/ryan/.local/state/hexapod/log
mkdir -p "$OUT"

s=$(date -u -d "$START" +%s); e=$(date -u -d "$END" +%s)
now=$(date -u +%s)
[ "$now" -lt "$s" ] && sleep $((s - now))

# byte offsets at window start
for u in tier-b-vllm tts-qwen3-vc stt-nemo-speech; do
  stat -c %s "$LOGDIR/$u.log" 2>/dev/null || echo 0
done > "$OUT/.offsets"

printf 'utc\tutil_gpu_pct\tutil_mem_pct\tpower_w\ttemp_c\tsm_mhz\n' > "$OUT/gpu.tsv"
printf 'utc\tpid\tused_mib\n' > "$OUT/procs.tsv"
printf 'utc\tmemfree_kb\tmemavail_kb\tcached_kb\n' > "$OUT/mem.tsv"

while [ "$(date -u +%s)" -lt "$e" ]; do
  t=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  nvidia-smi --query-gpu=utilization.gpu,utilization.memory,power.draw,temperature.gpu,clocks.current.sm \
    --format=csv,noheader,nounits 2>/dev/null \
    | sed "s/^/$t\t/; s/, /\t/g" >> "$OUT/gpu.tsv"
  nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader,nounits 2>/dev/null \
    | sed "s/^/$t\t/; s/, /\t/g" >> "$OUT/procs.tsv"
  awk -v t="$t" '/^MemFree:/{f=$2}/^MemAvailable:/{a=$2}/^Cached:/{c=$2}
       END{printf "%s\t%s\t%s\t%s\n", t, f, a, c}' /proc/meminfo >> "$OUT/mem.tsv"
  sleep 1
done

# the engines' request lines for exactly this window
i=1
for u in tier-b-vllm tts-qwen3-vc stt-nemo-speech; do
  off=$(sed -n "${i}p" "$OUT/.offsets"); i=$((i+1))
  tail -c "+$((off + 1))" "$LOGDIR/$u.log" > "$OUT/$u.window.log" 2>/dev/null || : > "$OUT/$u.window.log"
done
rm -f "$OUT/.offsets"

{
  echo "# task 19 window on gx10-2"
  echo "window : $START .. $END (logging bounds; the brief's measured window sits inside)"
  echo "host   : $(hostname)   bind: 10.0.0.46 (Wi-Fi wlP9s9; enP7s7 has no carrier)"
  echo "samples: $(( $(wc -l < "$OUT/gpu.tsv") - 1 )) at 1 Hz"
  echo
  echo "## requests seen, by peer"
  for u in tier-b-vllm tts-qwen3-vc stt-nemo-speech; do
    # `grep -c` PRINTS 0 and EXITS 1 when nothing matches, so a `|| echo 0`
    # here appends a second zero to grep's own and the line reads "0\n0".
    # Window 1's first summary did exactly that. `|| true` swallows the exit
    # status without adding output.
    n44=$(grep -c "10\.0\.0\.44" "$OUT/$u.window.log" 2>/dev/null || true)
    tot=$(grep -c . "$OUT/$u.window.log" 2>/dev/null || true)
    printf "  %-16s %5s lines, %5s naming gx10-1 (10.0.0.44)\n" "$u:" "${tot:-0}" "${n44:-0}"
  done
  echo
  echo "## GPU over the window"
  awk -F'\t' 'NR>1{u+=$2;n++; if($2>mu)mu=$2; p+=$4; if($4>mp)mp=$4; if($5>mt)mt=$5}
    END{if(n)printf "  util.gpu  mean %.1f%%  peak %d%%\n  power     mean %.1f W  peak %.1f W\n  temp peak %d C\n", u/n, mu, p/n, mp, mt}' "$OUT/gpu.tsv"
  echo
  echo "## MemFree over the window (GB10: CUDA follows MemFree, not MemAvailable)"
  awk -F'\t' 'NR>1{if(min==""||$2<min)min=$2; if($2>max)max=$2; s+=$2;n++}
    END{if(n)printf "  min %.2f GiB  mean %.2f GiB  max %.2f GiB\n", min/1048576, s/n/1048576, max/1048576}' "$OUT/mem.tsv"
} > "$OUT/SUMMARY.md"
