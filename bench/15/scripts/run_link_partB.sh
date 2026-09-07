#!/bin/bash
# bench/15/scripts/run_link_partB.sh -- task 15 Part B, the head-link half.
#
#     bash bench/15/scripts/run_link_partB.sh
#
# Runs on the GX10. Waits (up to 600 s) for NetworkManager to re-add enP7s7's
# IPv6 link-local address -- at the time this ran, the link had no static
# address and NM cycled it -- then ships pi_link_batch.sh to the robot over
# ssh and appends its output to partB/02. No network state is modified.
# Env: SC (dir holding pi_link_batch.sh, default: this script's dir),
#      REPO (repo root, default: derived from this script's path),
#      SSH_KEY (default ~/.ssh/id_ed25519), ROBOT (default pollen@10.0.0.43).
SC=${SC:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}
REPO=${REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)}
SSH_KEY=${SSH_KEY:-$HOME/.ssh/id_ed25519}
ROBOT=${ROBOT:-pollen@10.0.0.43}
OUT=$REPO/bench/15/partB/02-robot-link-ping.txt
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
ssh -o BatchMode=yes -o ConnectTimeout=10 -i "$SSH_KEY" \
    -o IdentitiesOnly=yes "$ROBOT" 'bash -s' < $SC/pi_link_batch.sh >> $OUT 2>&1
echo "# batch exit=$? at $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> $OUT
