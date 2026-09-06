#!/usr/bin/env bash
# bench/11/partF/set_knob_and_restart.sh -- task 10's addendum script with the
# fourth decode-pacing mode added (`first_clause_hold`, task 11 Part F) and the
# waits extended for the slice-2 start (the recall embedder loads at start and
# the prefix is warmed before /health answers).
#
#     bash bench/11/partF/set_knob_and_restart.sh <off|paced|paced_first_clause|first_clause_hold> \
#         > bench/11/partF/runs/<arm>/restart.txt 2>&1
#
# It touches exactly one key of ~/.config/hexapod/brain.env: the line beginning
# `BRAIN_DECODE_PACING=` is rewritten in place with `sed -i` on that anchor
# alone (appended if absent). No other line is read, written, printed or
# copied, and the file's mode and owner are left as they are. Nothing here
# prints a secret: the only value it echoes is the pacing knob's own.
#
# Only `brain.service` is restarted. The four engine units are never touched.
set -u
MODE="${1:?usage: set_knob_and_restart.sh <off|paced|paced_first_clause|first_clause_hold>}"
ENVF="$HOME/.config/hexapod/brain.env"

case "$MODE" in
  off|paced|paced_first_clause|first_clause_hold) ;;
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

LOG="$HOME/.local/state/hexapod/log/brain.log"
LOGLINES=$(wc -l < "$LOG" 2>/dev/null || echo 0)
echo "brain.log had $LOGLINES lines before the restart"

echo '$ systemctl --user restart brain'
systemctl --user restart brain
T0=$(date +%s)
echo "restart issued at $(date -u +%Y-%m-%dT%H:%M:%SZ)"

HEALTH=""
for _ in $(seq 1 240); do
  HEALTH=$(curl -s -m 2 localhost:18792/health || true)
  [ -n "$HEALTH" ] && break
  sleep 1
done
echo "health after $(( $(date +%s) - T0 ))s: $HEALTH"

# The prefix warm runs inside start(); /health answering at all means it has
# already run, but assert the flag rather than assume it.
WARM=$(printf '%s' "$HEALTH" | python3 -c 'import json,sys; h=json.load(sys.stdin); w=h.get("prefix_warm") or {}; print(f"ran={w.get(\"ran\")} ok={w.get(\"ok\")} prompt={w.get(\"prompt_tokens\")} cached={w.get(\"cached_tokens\")} ms={w.get(\"ms\")} prefix_tokens={h.get(\"prefix_tokens\")} prefix_block={h.get(\"prefix_block\")}")' 2>/dev/null || echo "(unparseable)")
echo "prefix warm: $WARM"

SOCKS=0
for _ in $(seq 1 180); do
  SOCKS=$(ss -tn | grep -cE "10.0.0.42:(18792|18800) " || true)
  [ "$SOCKS" -ge 2 ] && break
  sleep 1
done
echo "robot sockets ESTAB: $SOCKS after $(( $(date +%s) - T0 ))s"
ss -tn | grep -E "18792|18800"
echo
echo '$ systemctl --user show brain -p MainPID -p NRestarts -p ActiveEnterTimestamp -p ActiveState'
systemctl --user show brain -p MainPID -p NRestarts -p ActiveEnterTimestamp -p ActiveState
echo
echo "\$ tail -n +$((LOGLINES + 1)) brain.log  -- this start's own lines:"
tail -n +$((LOGLINES + 1)) "$LOG"
