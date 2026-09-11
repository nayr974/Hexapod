#!/usr/bin/env bash
# Task 28 Part E: gx10-2's sampler for the TIMELY half of the walking layout.
#
# WHY NOT bench/26's sampler-partD.sh: that one records ONE GPU memory figure for
# the whole card, which was right when the card held one vLLM worker. This box now
# holds THREE residents -- Tier B (:8004), TTS (:8013), STT (:18801) -- and Part
# E's question is whether speech holds real time BESIDE Tier B's own calls. A
# single whole-card number cannot show contention between them, so this one breaks
# GPU memory out PER PROCESS and tags each by the engine it belongs to.
#
# What the hardware will and will not give, checked rather than assumed:
#   per-process: used_memory only. nvidia-smi reports no per-process utilisation
#                on this GB10, so there is no per-engine busy figure to be had.
#   whole-card : utilisation, power, temperature. Power is the only contention
#                signal that moves, so it is the one to read -- and task 25
#                established the baseline it must be read against:
#                   idle 0 % / 11.4 W · loaded 95 % / 39-48 W · prefill peak 78 W
#                95 % utilisation alone means nothing here; an idle TP rank pins
#                the meter. Power separates work from spin-wait.
#
# 2 s GPU cadence with ms timestamps, as task 26 Part D: TTS first chunk is
# ~550 ms and a synthesis is ~13.6 s, so 10 s would give one or two samples.
# The 3 s timeout and record-the-failure-do-not-stall-the-row behaviour are kept
# from task 25 -- nvidia-smi blocks under the memory pressure this exists to see.
#
#   bench/28/gx10-2/sampler-speech.sh <outfile>
set -uo pipefail
OUT="${1:?usage: sampler-speech.sh <outfile>}"
echo -e "utc\tepoch\tmemfree_kb\tmemavail_kb\tcached_kb\tgpu_util\tgpu_w\tgpu_c\ttierb_mib\ttts_mib\tstt_mib\tother_mib" > "$OUT"
i=0
while :; do
  read -r mf ma ca <<<"$(awk '/^MemFree:/{a=$2}/^MemAvailable:/{b=$2}/^Cached:/{c=$2}END{print a,b,c}' /proc/meminfo)"
  util="-"; pw="-"; tc="-"; tb="-"; tt="-"; st="-"; ot="-"
  if [ $((i % 2)) -eq 0 ]; then
    if q=$(timeout 3 nvidia-smi --query-gpu=utilization.gpu,power.draw,temperature.gpu --format=csv,noheader,nounits 2>/dev/null); then
      IFS=', ' read -r util pw tc <<<"$q"
    else util="timeout"; pw="timeout"; tc="timeout"; fi
    # per-process: tag by the binary, not by PID, so a restart does not lose the column
    if a=$(timeout 3 nvidia-smi --query-compute-apps=process_name,used_memory --format=csv,noheader,nounits 2>/dev/null); then
      tb=0; tt=0; st=0; ot=0
      while IFS=', ' read -r nm mem; do
        case "$nm" in
          *VLLM*|*vllm*)        tb=$((tb+mem)) ;;   # Tier B's vLLM engine
          *nemo-speech*)        st=$((st+mem)) ;;   # STT
          *python3*)            tt=$((tt+mem)) ;;   # TTS server
          *)                    ot=$((ot+mem)) ;;   # desktop and anything else
        esac
      done <<<"$a"
    fi
  fi
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)" "$(date +%s.%3N)" "$mf" "$ma" "$ca" \
    "$util" "$pw" "$tc" "$tb" "$tt" "$st" "$ot" >> "$OUT"
  i=$((i+1))
  sleep 1
done
