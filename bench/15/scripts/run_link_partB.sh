#!/bin/bash
SC=/tmp/claude-1000/-home-ryan/16d3e02e-ad1b-49a1-b79a-f2b08c6f5b2e/scratchpad
OUT=/home/ryan/Repos/Hexapod/bench/15/partB/02-robot-link-ping.txt
{
echo "# Part B, the link half. Waiting for NetworkManager's next activation of enP7s7"
echo "# (the fe80 address is removed for the whole ~5 min backoff; see partA/09)."
echo "# waiter started $(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > $OUT
for i in $(seq 1 600); do
  A=$(ip -6 -br addr show enP7s7 2>/dev/null | awk '{print $3}')
  if [ -n "$A" ]; then
    echo "# enP7s7 address back at $(date -u +%Y-%m-%dT%H:%M:%SZ): $A" >> $OUT
    break
  fi
  sleep 1
done
echo >> $OUT
ssh -o BatchMode=yes -o ConnectTimeout=10 -i /home/ryan/.ssh/id_ed25519 \
    -o IdentitiesOnly=yes pollen@10.0.0.43 'bash -s' < $SC/pi_link_batch.sh >> $OUT 2>&1
echo "# batch exit=$? at $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> $OUT
