#!/usr/bin/env bash
# Task 02 Part E helper. Box state + Tier A /metrics snapshot, appended to a file.
#   ./snap.sh <label> <pre|post>
# Writes bench/02/battery/snap-<label>-<phase>.txt and echoes the box-state header.
set -euo pipefail
L="${1:?label}"; P="${2:?pre|post}"
# see restart-a.sh: pgrep -f would also match this shell's own command line
APID="$(ps -eo pid=,args= | awk -v self="$$" '$2 ~ /^\/home\/ryan\/venvs\/vllm\/bin\/python$/ && $0 ~ /unsloth\/Qwen3.8-27B-NVFP4/ && $1 != self { print $1; exit }')"
D="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
O="$D/snap-$L-$P.txt"
{
  echo "=== $L / $P ==="
  echo "when      : $(date -Is)"
  echo "uptime    : $(uptime)"
  echo "loadavg   : $(cat /proc/loadavg)"
  echo "tier-a pid: $APID"
  echo "tier-a up : $(ps -o lstart= -p "$APID" 2>/dev/null | xargs) / elapsed $(ps -o etime= -p "$APID" 2>/dev/null | xargs)"
  echo "free -h   :"; free -h | sed 's/^/  /'
  echo "top cpu   :"; ps -eo pcpu,pid,comm --sort=-pcpu | head -6 | sed 's/^/  /'
  echo "gpu       : $(nvidia-smi --query-gpu=power.draw,temperature.gpu,clocks.sm,utilization.gpu --format=csv,noheader 2>/dev/null || echo '?')"
  echo "--- /metrics (tier-a) ---"
  curl -s http://127.0.0.1:8000/metrics \
    | grep -E '^vllm:(spec_decode_num_(drafts|draft_tokens|accepted_tokens)_total|spec_decode_num_accepted_tokens_per_pos_total|prefix_cache_(queries|hits)_total|num_requests_running|generation_tokens_total|prompt_tokens_total)' \
    | sed 's/^/  /'
} | tee "$O"
