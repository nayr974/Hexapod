#!/usr/bin/env bash
# bench/11/addendum/probes.sh -- the two live checks the ten fed turns cannot
# guarantee, run inside an arm's window with that arm's knob and brain.
#
#     bash bench/11/addendum/probes.sh <arm-dir> <arm-label>
#
# 1. ITEM 2, on the robot's own session. Part F's structural-silence miss was
#    the utterance "Went to sleep." -- the second half of a VAD split, which
#    does not happen on every run of the ten. This submits that exact text on
#    session `reachy`, which is the session the Pi is registered on, so the
#    Pi's driven observer sees the run exactly as it saw Part F's and its
#    `turn_marks` row is the evidence for "no audio". This is the same class of
#    action as `bench/10/mic_feed.py --drive-speak 0`: one turn over the
#    brain's own WebSocket on the robot's session, which the Pi may speak.
#    Nothing else is sent to the robot.
#
# 2. ITEM 3, on a probe session the Pi is not on (`addendum-probe`). Two turns
#    are submitted back to back on the same session so the second arrives while
#    the first is still streaming and is queued. Its promoted `runs.gate` is
#    the check. Neither turn reaches the Pi.
#
# `one_turn.py` reads BRAIN_TOKEN out of ~/.config/hexapod/brain.env and never
# prints it (it prints `&token=<masked>`).
set -u
ARM="${1:?usage: probes.sh <arm-dir> <arm-label>}"
LABEL="${2:?usage: probes.sh <arm-dir> <arm-label>}"
UV="${UV:-$HOME/.local/bin/uv}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"

echo "# probes for $LABEL, $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo
echo "## item 2: 'Went to sleep.' on session reachy (the Pi is watching)"
"$UV" run --project "$REPO" python "$REPO/bench/11/partF/one_turn.py" \
    --text "Went to sleep." --session reachy --label "item2-$LABEL" \
    2>&1 | tee "$ARM/probe-item2.txt"

echo
echo "## item 3: two turns back to back on session addendum-probe (the Pi is not)"
"$UV" run --project "$REPO" python "$REPO/bench/11/partF/one_turn.py" \
    --text "Tell me, in a few sentences, what you remember about the kitchen light and why it matters." \
    --session addendum-probe --label "item3-first-$LABEL" \
    > "$ARM/probe-item3-first.txt" 2>&1 &
FIRST=$!
sleep 2
"$UV" run --project "$REPO" python "$REPO/bench/11/partF/one_turn.py" \
    --text "And what about the hallway?" \
    --session addendum-probe --label "item3-second-$LABEL" \
    > "$ARM/probe-item3-second.txt" 2>&1 &
SECOND=$!
wait "$FIRST" || echo "(first probe exited non-zero)"
wait "$SECOND" || echo "(second probe exited non-zero)"
cat "$ARM/probe-item3-first.txt"
echo
cat "$ARM/probe-item3-second.txt"
