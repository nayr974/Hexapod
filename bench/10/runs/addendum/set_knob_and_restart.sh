#!/usr/bin/env bash
# bench/10/runs/addendum/set_knob_and_restart.sh -- move BRAIN_DECODE_PACING and
# restart the brain, recording the restart the way each arm's `restart.txt` needs.
#
#     bash bench/10/runs/addendum/set_knob_and_restart.sh <off|paced|paced_first_clause> \
#         > <arm>/restart.txt 2>&1
#
# It touches exactly one key of ~/.config/hexapod/brain.env: the line beginning
# `BRAIN_DECODE_PACING=` is rewritten in place with `sed -n`/`sed -i` on that
# anchor alone (appended if absent).  No other line is read, written, printed or
# copied, and the file's mode and owner are left as they are.  Nothing here
# prints a secret: the only value it echoes is the pacing knob's own.
#
# Then it waits for /health to answer 200 and for BOTH of the robot's sockets
# (18792 body, 18800 voice) to be ESTAB again, because a restart drops them and
# a measurement started before they are back is measuring a robot that is not
# attached.
set -u
MODE="${1:?usage: set_knob_and_restart.sh <off|paced|paced_first_clause>}"
ENVF="$HOME/.config/hexapod/brain.env"

case "$MODE" in
  off|paced|paced_first_clause) ;;
  *) echo "refusing an unknown mode: $MODE" >&2; exit 2 ;;
esac

echo "# BRAIN_DECODE_PACING -> $MODE, and the restart that loads it"
echo "\$ date -u -> $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo
echo '$ before:'
grep "^BRAIN_DECODE_PACING=" "$ENVF" || echo "(key absent = default off)"

if grep -q "^BRAIN_DECODE_PACING=" "$ENVF"; then
  sed -i "s/^BRAIN_DECODE_PACING=.*/BRAIN_DECODE_PACING=$MODE/" "$ENVF"
else
  printf 'BRAIN_DECODE_PACING=%s\n' "$MODE" >> "$ENVF"
fi

echo '$ after:'
grep "^BRAIN_DECODE_PACING=" "$ENVF"
echo "\$ stat -c '%a %U' \$ENVF -> $(stat -c '%a %U' "$ENVF")"
echo "\$ wc -l \$ENVF -> $(wc -l < "$ENVF") lines (unchanged unless the key was appended)"
echo

echo '$ systemctl --user restart brain'
systemctl --user restart brain
T0=$(date +%s)
echo "restart issued at $(date -u +%Y-%m-%dT%H:%M:%SZ)"

HEALTH=""
for _ in $(seq 1 120); do
  HEALTH=$(curl -s -m 2 localhost:18792/health || true)
  [ -n "$HEALTH" ] && break
  sleep 1
done
echo "health after $(( $(date +%s) - T0 ))s: ${HEALTH:0:200}"

SOCKS=0
for _ in $(seq 1 180); do
  SOCKS=$(ss -tn | grep -cE "10.0.0.42:(18792|18800) " || true)
  [ "$SOCKS" -ge 2 ] && break
  sleep 1
done
echo "robot sockets ESTAB: $SOCKS after $(( $(date +%s) - T0 ))s"
ss -tn | grep -E "18792|18800"
echo
echo '$ systemctl --user show brain -p MainPID -p NRestarts -p ActiveEnterTimestamp'
systemctl --user show brain -p MainPID -p NRestarts -p ActiveEnterTimestamp
echo
# The unit sends stdout and stderr to a file, not the journal
# (`deploy/brain.service`, "WHERE THIS UNIT LOGS"), so the brain's own lines --
# including the one that says which decode-pacing mode it loaded -- are there.
echo '$ tail ~/.local/state/hexapod/log/brain.log (the mode it loaded, the warm, the robot):'
grep -E "decode_pacing=|prefix warm|robot .* connected|voice: socket open" \
  "$HOME/.local/state/hexapod/log/brain.log" | tail -6 || true
echo
echo '$ systemctl --user status brain (journal side):'
journalctl --user -u brain --since "@$T0" -o short-iso --no-pager | tail -5 || true
