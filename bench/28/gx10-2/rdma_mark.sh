#!/usr/bin/env bash
# Task 28 Part E: mark the fabric counters at a cell boundary.
#
# This is the ONE per-path attribution signal available. nvidia-smi gives no
# per-process utilisation on GB10, so a whole-card meter cannot say whether a
# busy card was Tier B or TTS. But Tier B's traffic is a distinct PATH --
# brain -> gx10-2:8004 -> back -- so counter deltas attribute bytes to it
# directly instead of inferring contention.
#
# Called at every cell start and stop with the cell's label. Appends; never
# truncates, so a missed call shows as a missing label rather than lost data.
#
#   bench/28/gx10-2/rdma_mark.sh <outfile> <label>
set -uo pipefail
OUT="${1:?usage: rdma_mark.sh <outfile> <label>}"
LBL="${2:?}"
[ -s "$OUT" ] || echo -e "utc\tepoch\tlabel\thca\txmit_data\trcv_data\txmit_pkts\trcv_pkts" > "$OUT"
now_utc=$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ); now_ep=$(date +%s.%3N)
for d in rocep1s0f0 roceP2p1s0f0; do
  c=/sys/class/infiniband/$d/ports/1/counters
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$now_utc" "$now_ep" "$LBL" "$d" \
    "$(cat $c/port_xmit_data 2>/dev/null || echo -)" \
    "$(cat $c/port_rcv_data 2>/dev/null || echo -)" \
    "$(cat $c/port_xmit_packets 2>/dev/null || echo -)" \
    "$(cat $c/port_rcv_packets 2>/dev/null || echo -)" >> "$OUT"
done
echo "marked $LBL at $now_utc"
