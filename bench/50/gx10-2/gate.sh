#!/usr/bin/env bash
# Is Ryan's live speech path still intact? Run before, during and after anything
# this task starts. Non-invasive: no request is sent to any engine.
#
# WHY GPU MEMORY IS THE HEADLINE: the render server is supposed to be GPU-LESS.
# If it takes GPU memory it is competing with the live speech path on a box with
# 121.6 GB unified memory shared between CPU and GPU. `other_mib` rising is the
# first sign, and it is a stop condition, not a note.
set -u
B="${1:-}"                         # optional baseline file to compare against
now=$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)
declare -A PID=( [tts-qwen3-vc]=0 [tier-b-vllm]=0 [stt-nemo-speech]=0 )
out=""
for u in tts-qwen3-vc tier-b-vllm stt-nemo-speech; do
  st=$(systemctl --user is-active "$u".service 2>/dev/null)
  p=$(systemctl --user show "$u".service -p MainPID --value 2>/dev/null)
  out+="$u=$st:$p "
done
# per-process GPU MiB, and anything NEW holding GPU memory
gpu=$(nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader 2>/dev/null \
      | awk -F', *' '{gsub(/ MiB/,"",$2); printf "%s:%s ", $1, $2}')
echo "$now GATE $out gpu[ $gpu]"
if [ -n "$B" ] && [ -f "$B" ]; then
  ob=$(awk '{print $3,$4,$5}' "$B"); nb=$(echo "$out" | awk '{print $1,$2,$3}')
  [ "$ob" = "$nb" ] || echo "  *** UNIT STATE OR PID CHANGED vs baseline: was [$ob] now [$nb] ***"
  obg=$(sed -n 's/.*gpu\[ \(.*\)\]/\1/p' "$B")
  [ "$obg" = "$gpu" ] && echo "  gpu processes unchanged" || echo "  *** GPU PROCESS SET CHANGED: was [$obg] now [$gpu] ***"
fi
