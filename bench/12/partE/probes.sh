#!/usr/bin/env bash
# bench/12/partE/probes.sh -- the acceptance check the ten fed turns cannot
# guarantee: task 12's Acceptance asks for "at least the camera and memory
# tools exercised live", and whether a tool is called at all is the *model's*
# choice, not the harness's.
#
#     bash bench/12/partE/probes.sh <arm-dir> <label> [camera|memory|both]
#
# This is `bench/11/addendum/probes.sh` repurposed for slice 3. Its structure
# is unchanged -- one `one_turn.py` per probe, output tee'd into the arm -- and
# exactly one thing about it is different, deliberately: the addendum ran its
# item-2 probe on session `reachy`, the session the Pi is registered on, so the
# Pi's driven observer would see it. **These run on `parte-probe`, which the Pi
# is not on**, because this session's hard rule is that nothing reaches the
# robot beyond `mic_feed`'s ten turns and the camera tool's own frame GET. The
# evidence wanted here is a `tool_calls` row, and that is written by the engine
# whichever session the turn is on.
#
# The invites are the REPHRASED ones. The first attempt is the arm's own
# utterance (`prompts/parte-camera.wav`, `prompts/parte-memory.wav`); this is
# the one rephrase Part E allows when the first pass produced no call, and both
# attempts are recorded.
#
# `one_turn.py` reads BRAIN_TOKEN out of ~/.config/hexapod/brain.env and never
# prints it (it prints `&token=<masked>`).
set -u
ARM="${1:?usage: probes.sh <arm-dir> <label> [camera|memory|both]}"
LABEL="${2:?usage: probes.sh <arm-dir> <label> [camera|memory|both]}"
WHICH="${3:-both}"
UV="${UV:-$HOME/.local/bin/uv}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"

echo "# probes for $LABEL, $(date -u +%Y-%m-%dT%H:%M:%SZ)  (which=$WHICH)"

if [ "$WHICH" = "camera" ] || [ "$WHICH" = "both" ]; then
  echo
  echo "## camera, rephrased: 'Take a look around and tell me what's in front of you.'"
  "$UV" run --project "$REPO" python "$HERE/one_turn.py" \
      --text "Take a look around and tell me what's in front of you right now." \
      --session parte-probe --label "camera-retry-$LABEL" \
      2>&1 | tee "$ARM/probe-camera-retry.txt"
fi

if [ "$WHICH" = "memory" ] || [ "$WHICH" = "both" ]; then
  echo
  echo "## memory, rephrased: 'Please store this so you don't forget it.'"
  "$UV" run --project "$REPO" python "$HERE/one_turn.py" \
      --text "Please store this so you don't forget it: the spare key is in the blue tin on the kitchen shelf." \
      --session parte-probe --label "memory-retry-$LABEL" \
      2>&1 | tee "$ARM/probe-memory-retry.txt"
fi
