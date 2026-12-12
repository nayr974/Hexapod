"""The robot's name, written once (brief 971, decision 416).

Ryan, 2026-12-12: "after the taste work - before the vision model test - we
are going to rename the robot to Runa". It was called Reachy until then, and
it still answers to that name: `brain.turn.gates.DEFAULT_WAKE_NAMES` carries
both, behind the `BRAIN_WAKE_NAMES` knob, so he can drop the old one live.

**THE ONLY COPY.** Every list that names the robot -- the wake names, the
mishearings, the address and filler words, the reply gate's prompt, the
history's speaker label -- derives from the two constants below. The mind is
the bottom layer (it imports nothing from the brain), so the constants live
here and `brain.turn.fixups` re-exports them; `tests/rules/
test_971_the_robot_is_named_runa.py` refuses a robot-name literal anywhere
else in `brain/`, `mind/`, `prompts/` and `console/`, beside the list of what
stays (the session ids `reachy` and `reachy-iv`, the subject key `reachy`,
the Reachy Mini SDK and daemon, the briefing's user agent).

The seven mishearings are the STT's of the spoken "Reachy" (Ryan,
2026-09-18: "All of the examples were common transcription errors of the
spoken 'Reachy'"), so they keep rewriting to the FORMER name. No mishearing
of "Runa" is seeded in code: "rune" and "ruin" are words he uses, and the
console's own fix-ups (`state.stt_substitutions`) are his.
"""

from __future__ import annotations

import re

#: The robot's name since 2026-12-12.
CANONICAL_NAME = "Runa"
#: Its name until then; it still answers to it.
FORMER_NAME = "Reachy"
#: The day it was renamed (the store tool's rows and the prompts say it).
RENAMED_ON = "2026-12-12"

#: Both names, the current one first.
NAMES: tuple[str, ...] = (CANONICAL_NAME, FORMER_NAME)
#: The same, lower case: what a word list holds.
NAMES_LOWER: tuple[str, ...] = tuple(n.lower() for n in NAMES)
#: The same as a regex alternation (word boundaries are the caller's).
NAMES_ALT = "|".join(re.escape(n) for n in NAMES_LOWER)

#: `RRRobot/cortex/config/stt_substitutions.json`'s seven mishearings of the
#: spoken former name, in that file's order. `brain.turn.fixups.FIXUPS` maps
#: each to `FORMER_NAME`; nothing else types them.
MISHEARD_AS_FORMER: tuple[str, ...] = (
    "Richie",
    "Ritchie",
    "Reachie",
    "Rachine",
    "Ricci",
    "Reggie",
    "Richia",
)
#: The mishearing the wake knob carries as a canonical wake name, as it has
#: since task 11 (the others are the seeded aliases).
WAKE_MISHEARING = "Reggie"


__all__ = [
    "CANONICAL_NAME",
    "FORMER_NAME",
    "MISHEARD_AS_FORMER",
    "NAMES",
    "NAMES_ALT",
    "NAMES_LOWER",
    "RENAMED_ON",
    "WAKE_MISHEARING",
]
