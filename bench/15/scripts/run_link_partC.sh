#!/bin/bash
SC=/tmp/claude-1000/-home-ryan/16d3e02e-ad1b-49a1-b79a-f2b08c6f5b2e/scratchpad
R=/home/ryan/Repos/Hexapod
OUT=$R/bench/15/partC/06-link-both-ways.txt
cd $R
{
echo "# Part C over the head link, plus the Part B TCP/HTTP retry."
echo "# The link only has addresses for ~3 min in every 8 (NetworkManager's DHCP"
echo "# backoff, see bench/15/link.md), so this waits for an activation, lets the"
echo "# addresses settle 8 s, checks that the other session is not mid-arm, and only"
echo "# then fires. The batch is ~25 s, shorter than the 45 s between NM's retries."
echo "# waiter started $(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > $OUT

for w in 1 2 3 4 5 6; do
  # wait for the address to be absent first (so we catch the *start* of a window)
  for i in $(seq 1 300); do
    [ -z "$(ip -6 -br addr show enP7s7 2>/dev/null | awk '{print $3}')" ] && break
    sleep 2
  done
  for i in $(seq 1 400); do
    A=$(ip -6 -br addr show enP7s7 2>/dev/null | awk '{print $3}')
    [ -n "$A" ] && break
    sleep 1
  done
  echo "# window $w: enP7s7 address back at $(date -u +%Y-%m-%dT%H:%M:%SZ): $A" >> $OUT
  sleep 8
  V=$(uv run python $SC/interf.py 2>&1 | tail -1)
  echo "# window $w interference gate $(date -u +%Y-%m-%dT%H:%M:%SZ): $V" >> $OUT
  [ "$V" = "CLEAR" ] && break
  echo "# window $w skipped, another session was mid-arm" >> $OUT
done

echo "# starting the batch at $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> $OUT
echo >> $OUT
ssh -o BatchMode=yes -o ConnectTimeout=10 -i /home/ryan/.ssh/id_ed25519 \
    -o IdentitiesOnly=yes pollen@10.0.0.43 'bash -s' < $SC/pi_link_c_batch.sh >> $OUT 2>&1
echo >> $OUT
bash $SC/gx10_link_pull.sh >> $OUT 2>&1
{
echo
echo "# batch finished $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "\$ ip -6 -br addr show enP7s7"; ip -6 -br addr show enP7s7
echo "\$ interference re-check"; uv run python $SC/interf.py 2>&1 | tail -2
} >> $OUT
