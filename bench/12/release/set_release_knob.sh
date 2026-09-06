#!/usr/bin/env bash
# bench/12/release/set_release_knob.sh -- the companion to
# bench/11/partF/set_knob_and_restart.sh, which sets BRAIN_DECODE_PACING only.
# This sets ONE of the two other keys this pass is allowed to touch, with the
# same `sed -i` on its own anchor line (appended if absent), and it does NOT
# restart anything -- run set_knob_and_restart.sh after it for the restart.
#
#     bash bench/12/release/set_release_knob.sh BRAIN_FIRST_CLAUSE_RELEASE poll
#     bash bench/12/release/set_release_knob.sh BRAIN_DEEP_THINK_WALL_S 20
#     bash bench/12/release/set_release_knob.sh --unset BRAIN_DEEP_THINK_WALL_S
#
# It reads and writes the named anchor line and nothing else: no other line of
# ~/.config/hexapod/brain.env is read, printed, copied or changed, and the
# file's mode and owner are left alone. The only value it echoes is the knob's.
set -u
ENVF="$HOME/.config/hexapod/brain.env"

if [ "${1:-}" = "--unset" ]; then
  KEY="${2:?usage: --unset <KEY>}"; VAL=""; UNSET=1
else
  KEY="${1:?usage: set_release_knob.sh <KEY> <VALUE>}"; VAL="${2?usage: set_release_knob.sh <KEY> <VALUE>}"; UNSET=0
fi

case "$KEY" in
  BRAIN_FIRST_CLAUSE_RELEASE|BRAIN_DEEP_THINK_WALL_S) ;;
  *) echo "refusing a key this pass may not touch: $KEY" >&2; exit 2 ;;
esac

echo "# $KEY -> ${VAL:-(removed)}"
echo "\$ date -u -> $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo '$ before:'
grep -n "^$KEY=" "$ENVF" || echo "(key absent = the code default)"

if [ "$UNSET" = "1" ]; then
  sed -i "/^$KEY=/d" "$ENVF"
elif grep -q "^$KEY=" "$ENVF"; then
  sed -i "s/^$KEY=.*/$KEY=$VAL/" "$ENVF"
else
  printf '%s=%s\n' "$KEY" "$VAL" >> "$ENVF"
fi

echo '$ after:'
grep -n "^$KEY=" "$ENVF" || echo "(key absent = the code default)"
echo "\$ stat -c '%a %U' \$ENVF -> $(stat -c '%a %U' "$ENVF")"
echo "\$ wc -l \$ENVF -> $(wc -l < "$ENVF") lines"
