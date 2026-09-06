#!/usr/bin/env bash
# bench/14/partE2/set_history_and_restart.sh -- task 14 Part E.2's arm switch.
#
#     bash bench/14/partE2/set_history_and_restart.sh <on|off> <max_blocks> \
#         <spend_down|per_turn> > bench/14/partE2/<arm>/00-restart.txt 2>&1
#
# `bench/14/partE/set_history_and_restart.sh` with the layout knob added. It
# touches exactly three keys of ~/.config/hexapod/brain.env: the lines
# beginning `BRAIN_HISTORY=`, `BRAIN_HISTORY_MAX_BLOCKS=` and
# `BRAIN_HISTORY_LAYOUT=`, each rewritten in place with `sed -i` on that anchor
# alone and appended if absent. No other line of that 600-mode file is read,
# written, printed or copied, and its mode and owner are left as they are. The
# only values this echoes are those three knobs' own.
#
# Only `brain.service` is restarted, and only after `uv run python -c "import
# brain.app"` succeeds -- two other sessions are editing this tree while this
# runs. The four engine units are never touched.
set -u
ON="${1:?usage: set_history_and_restart.sh <on|off> <max_blocks> <layout>}"
BLOCKS="${2:?}"
LAYOUT="${3:?}"
ENVF="$HOME/.config/hexapod/brain.env"
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"

case "$ON" in on) HIST=1 ;; off) HIST=0 ;; *) echo "refusing: $ON" >&2; exit 2 ;; esac
case "$BLOCKS" in ''|*[!0-9]*) echo "refusing a non-numeric ceiling: $BLOCKS" >&2; exit 2 ;; esac
[ "$BLOCKS" -ge 1 ] || { echo "refusing a ceiling below 1: $BLOCKS" >&2; exit 2; }
case "$LAYOUT" in spend_down|per_turn) ;; *) echo "refusing layout: $LAYOUT" >&2; exit 2 ;; esac

echo "# BRAIN_HISTORY -> $HIST, BRAIN_HISTORY_MAX_BLOCKS -> $BLOCKS, BRAIN_HISTORY_LAYOUT -> $LAYOUT"
echo "\$ date -u -> $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo

echo '$ the import guard, which is why this restart is safe to make:'
cd "$ROOT"
if ! uv run python -c "import brain.app"; then
  echo "REFUSING THE RESTART: brain.app does not import" >&2
  exit 3
fi
echo "  uv run python -c 'import brain.app' -> ok"
echo

echo '$ before (anchor greps only):'
grep "^BRAIN_HISTORY=" "$ENVF" || echo "(BRAIN_HISTORY absent = default on)"
grep "^BRAIN_HISTORY_MAX_BLOCKS=" "$ENVF" || echo "(BRAIN_HISTORY_MAX_BLOCKS absent = code default)"
grep "^BRAIN_HISTORY_LAYOUT=" "$ENVF" || echo "(BRAIN_HISTORY_LAYOUT absent = code default)"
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
set_key BRAIN_HISTORY_LAYOUT "$LAYOUT"

echo '$ after (anchor greps only):'
grep -E "^BRAIN_HISTORY" "$ENVF"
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
print("history_summary:", json.dumps(h.get("history_summary"), sort_keys=True))
print("gates:", json.dumps(h.get("gates"), sort_keys=True))
print("decode_pacing:", json.dumps(h.get("decode_pacing"), sort_keys=True))
print("tools:", (h.get("tools") or {}).get("count"), (h.get("tools") or {}).get("names"))
' 2>/dev/null || echo "(unparseable health)"

for _ in $(seq 1 180); do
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
