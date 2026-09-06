#!/usr/bin/env bash
# bench/14/partE/set_history_and_restart.sh -- task 14 Part E's arm switch.
#
#     bash bench/14/partE/set_history_and_restart.sh <on|off> <max_blocks> \
#         > bench/14/partE/<arm>/restart.txt 2>&1
#
# `bench/11/partF/set_knob_and_restart.sh`'s anchor-line mechanism, extended to
# the two history knobs. It touches exactly two keys of
# ~/.config/hexapod/brain.env: the line beginning `BRAIN_HISTORY=` and the line
# beginning `BRAIN_HISTORY_MAX_BLOCKS=`, each rewritten in place with `sed -i`
# on that anchor alone and appended if absent. No other line of that 600-mode
# file is read, written, printed or copied, and its mode and owner are left as
# they are. The only values this echoes are the two history knobs' own.
#
# Only `brain.service` is restarted. The four engine units are never touched.
# `schema_version` is read from /health at every restart and printed, because
# another session may land migration 0007 in the tree between two arms and a
# restart would apply it.
set -u
ON="${1:?usage: set_history_and_restart.sh <on|off> <max_blocks>}"
BLOCKS="${2:?usage: set_history_and_restart.sh <on|off> <max_blocks>}"
ENVF="$HOME/.config/hexapod/brain.env"

case "$ON" in on) HIST=1 ;; off) HIST=0 ;; *) echo "refusing: $ON" >&2; exit 2 ;; esac
case "$BLOCKS" in ''|*[!0-9]*) echo "refusing a non-numeric ceiling: $BLOCKS" >&2; exit 2 ;; esac
[ "$BLOCKS" -ge 1 ] || { echo "refusing a ceiling below 1: $BLOCKS" >&2; exit 2; }

echo "# BRAIN_HISTORY -> $HIST, BRAIN_HISTORY_MAX_BLOCKS -> $BLOCKS, and the restart that loads them"
echo "\$ date -u -> $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo
echo '$ before (anchor greps only):'
grep "^BRAIN_HISTORY=" "$ENVF" || echo "(BRAIN_HISTORY absent = default on)"
grep "^BRAIN_HISTORY_MAX_BLOCKS=" "$ENVF" || echo "(BRAIN_HISTORY_MAX_BLOCKS absent = code default)"
echo "\$ wc -l \$ENVF -> $(wc -l < "$ENVF") lines"

set_key() {  # $1 key, $2 value
  if grep -q "^$1=" "$ENVF"; then
    sed -i "s/^$1=.*/$1=$2/" "$ENVF"
  else
    printf '%s=%s\n' "$1" "$2" >> "$ENVF"
  fi
}
set_key BRAIN_HISTORY "$HIST"
set_key BRAIN_HISTORY_MAX_BLOCKS "$BLOCKS"

echo '$ after (anchor greps only):'
grep "^BRAIN_HISTORY=" "$ENVF"
grep "^BRAIN_HISTORY_MAX_BLOCKS=" "$ENVF"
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
w = h.get("prefix_warm") or {}
hi = {k: v for k, v in (h.get("history") or {}).items() if k != "others"}
print("status:", h.get("status"), " schema_version:", h.get("schema_version"))
print("prefix_tokens:", h.get("prefix_tokens"), " prefix_block:", (h.get("prefix_block") or {}).get("tokens"))
print("prefix_warm:", json.dumps(w, sort_keys=True))
print("history (primary):", json.dumps(hi, sort_keys=True))
print("history others:", json.dumps((h.get("history") or {}).get("others"), sort_keys=True))
print("history_reseed:", json.dumps(h.get("history_reseed"), sort_keys=True))
print("gates:", json.dumps(h.get("gates"), sort_keys=True))
print("decode_pacing:", json.dumps(h.get("decode_pacing"), sort_keys=True))
print("tools:", (h.get("tools") or {}).get("count"), (h.get("tools") or {}).get("names"))
' 2>/dev/null || echo "(unparseable health)"

# The warm can still be running when /health first answers; wait for status ok.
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
