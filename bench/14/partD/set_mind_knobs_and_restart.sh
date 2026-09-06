#!/usr/bin/env bash
# bench/14/partD/set_mind_knobs_and_restart.sh -- task 14 Part D's arm switch.
#
#     bash bench/14/partD/set_mind_knobs_and_restart.sh <loop 0|1> <yield 0|1> \
#         > bench/14/partD/<arm>/00-restart.txt 2>&1
#
# `bench/14/partE/set_history_and_restart.sh`'s anchor-line mechanism with the
# two mind knobs in place of the two history ones. It touches exactly two keys
# of ~/.config/hexapod/brain.env: the line beginning `BRAIN_MIND_LOOP=` and the
# line beginning `BRAIN_MIND_YIELD=`, each rewritten in place with `sed -i` on
# that anchor alone and appended if absent. No other line of that 600-mode file
# is read, written, printed or copied, and its mode and owner are left alone.
# The only values this echoes are the two mind knobs' own.
#
# Only `brain.service` is restarted. The four engine units are never touched.
#
# BEFORE RUNNING THIS, CHECK NOBODY ELSE IS MEASURING. Task 14 Part E is a
# history measurement that restarts the same unit and edits the same env file
# on its own anchors; two arms in flight at once produce two sets of numbers
# and no way to tell which restart either belongs to. `systemctl --user show
# brain -p NRestarts -p ActiveEnterTimestamp` before and after every arm is
# printed here for exactly that reason.
set -u
LOOP="${1:?usage: set_mind_knobs_and_restart.sh <loop 0|1> <yield 0|1>}"
YIELD="${2:?usage: set_mind_knobs_and_restart.sh <loop 0|1> <yield 0|1>}"
ENVF="$HOME/.config/hexapod/brain.env"

case "$LOOP" in 0|1) ;; *) echo "refusing BRAIN_MIND_LOOP=$LOOP" >&2; exit 2 ;; esac
case "$YIELD" in 0|1) ;; *) echo "refusing BRAIN_MIND_YIELD=$YIELD" >&2; exit 2 ;; esac

echo "# BRAIN_MIND_LOOP -> $LOOP, BRAIN_MIND_YIELD -> $YIELD, and the restart that loads them"
echo "\$ date -u -> $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo
echo '$ before (anchor greps only):'
grep "^BRAIN_MIND_LOOP=" "$ENVF" || echo "(BRAIN_MIND_LOOP absent = code default 1)"
grep "^BRAIN_MIND_YIELD=" "$ENVF" || echo "(BRAIN_MIND_YIELD absent = code default 1)"
echo "\$ wc -l \$ENVF -> $(wc -l < "$ENVF") lines"

set_key() {  # $1 key, $2 value
  if grep -q "^$1=" "$ENVF"; then
    sed -i "s/^$1=.*/$1=$2/" "$ENVF"
  else
    printf '%s=%s\n' "$1" "$2" >> "$ENVF"
  fi
}
set_key BRAIN_MIND_LOOP "$LOOP"
set_key BRAIN_MIND_YIELD "$YIELD"

echo '$ after (anchor greps only):'
grep "^BRAIN_MIND_LOOP=" "$ENVF"
grep "^BRAIN_MIND_YIELD=" "$ENVF"
echo "\$ stat -c '%a %U' \$ENVF -> $(stat -c '%a %U' "$ENVF")"
echo "\$ wc -l \$ENVF -> $(wc -l < "$ENVF") lines"
echo

echo '$ systemctl --user show brain (before the restart)'
systemctl --user show brain -p MainPID -p NRestarts -p ActiveEnterTimestamp -p ActiveState

LOG="$HOME/.local/state/hexapod/log/brain.log"
LOGLINES=$(wc -l < "$LOG" 2>/dev/null || echo 0)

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
echo "health answered after $(( $(date +%s) - T0 ))s"
printf '%s' "$HEALTH" | python3 -c '
import json, sys
h = json.load(sys.stdin)
m = h.get("mind") or {}
print("status:", h.get("status"), " schema_version:", h.get("schema_version"))
print("mind.enabled:", m.get("enabled"), " appraiser:", json.dumps(m.get("appraiser"), sort_keys=True))
print("mind.hold:", json.dumps(m.get("hold"), sort_keys=True))
print("mind.last_tick:", json.dumps(m.get("last_tick"), sort_keys=True))
print("mind.counters:", json.dumps(m.get("counters"), sort_keys=True))
print("gates:", json.dumps(h.get("gates"), sort_keys=True))
print("decode_pacing:", json.dumps(h.get("decode_pacing"), sort_keys=True))
' 2>/dev/null || echo "(unparseable health)"

# The prefix warm can still be running when /health first answers.
for _ in $(seq 1 120); do
  S=$(curl -s -m 2 localhost:18792/health | python3 -c 'import json,sys; print(json.load(sys.stdin).get("status"))' 2>/dev/null || echo "")
  [ "$S" = "ok" ] && break
  sleep 1
done
echo "status ok after $(( $(date +%s) - T0 ))s"

echo
echo '$ systemctl --user show brain (after)'
systemctl --user show brain -p MainPID -p NRestarts -p ActiveEnterTimestamp -p ActiveState
echo '$ the four engine units, which are never restarted here:'
for u in tier-a-vllm tier-b-vllm tts-qwen3-vc stt-nemo-speech; do
  echo "  $u: $(systemctl --user show $u -p ActiveState -p MainPID -p ActiveEnterTimestamp --value | tr '\n' ' ')"
done
echo
echo "\$ tail -n +$((LOGLINES + 1)) brain.log -- this start's own lines:"
tail -n +$((LOGLINES + 1)) "$LOG"
