"""BRIEF 843c: DOUBT -- several of his lines in a row that do not fit the
conversation, with nothing direct for them, close it.

personality.md 3.2, decision 368 (Ryan: "what about a more cautious read,
if multiple replies seemingly don't fit the conversation AND there's no
direct evidence"). 843b admits every line of his inside an open
conversation unless there is evidence against it; one line that does not
fit never closes a conversation, and that stays. What 843c adds is a
pressure, not a count: each of his lines that the question floor can judge
and reads as not fitting the robot's line before it (`subject`: off its
subject by 506's matcher, whether it asked or not) adds one to the
conversation's doubt; a line that fits (`spoke`, `question`), or any
DIRECT evidence -- its name or a near-miss of it, his gaze on it, 801's
unmute, his answer to a question it asked -- clears it; and quiet eases it
as the reply window runs out (`eased`). At the level the conversation
closes (`addressing.step_voice`, why `doubt`) and stays closed to
everything but a direct opener.

THE LEVEL is the console setting `hearing.doubt_lines`: the number of
unfitting lines in a row, with nothing direct and no long pause between
them, that closes a conversation. Read from its `knobs` row at each line
the gate weighs (`level`), so a write is live with no applier; the default
lives here and was chosen by `bench/843/replay_his_lines.py`.
"""
from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from typing import Any

log = logging.getLogger("brain.social.doubt")

DOUBT_LINES_KNOB = "hearing.doubt_lines"
#: The default level, chosen by the replays (`bench/843/replay_his_lines.py
#: --levels 2,3,4,5`, his 745 real exchange lines of 11-29 to 12-06 and the
#: game hour's 387): the smallest level that closed none of his real
#: conversations wrongly, on the strict clock and the live gate's alike.
#: Level 2 closed 13 of them, level 3 one ("It's a card inside the spire.",
#: 12-01 02:03:10Z, after two other lines off the robot's subject), 4 and 5
#: none. On the game hour doubt moves nothing at any level: the floor finds
#: no line of the robot's to judge against (364 of 387 `no_question`).
DOUBT_LINES = 4
#: One unfitting line never closes a conversation (843c), so the floor is 2.
DOUBT_LINES_MIN = 2
DOUBT_LINES_MAX = 12
DOUBT_LINES_DESCRIPTION = (
    "How many of his lines in a row that do not fit the conversation, with nothing "
    "direct for them (its name, his gaze, the unmute, his answer to its question), "
    "close an open conversation. One never does.")
#: A line's weight: one unfitting line adds one.
LINE = 1.0
#: The close is at the level, a line's half short of it: a run of unfitting
#: lines with the ordinary gaps of talk counts as whole lines, while a long
#: pause between two of them sheds most of one (`eased`).
HALF_LINE = 0.5

#: What moved the doubt, on the gate row (`detail.addressing.doubt_moved`).
MOVED_UNFITTING = "unfitting"
MOVED_FITS = "fits"
MOVED_EASED = "eased"
MOVED_NAME = "name"
MOVED_NEAR_MISS = "near-miss"
MOVED_GAZE = "gaze"
MOVED_UNMUTE = "unmute"
MOVED_QUESTION = "question"
#: BRIEF 904 (b): evidence against, by weight (below), and (a) its own word.
MOVED_ABORTED = "aborted"
MOVED_UNMATCHED = "unmatched"
MOVED_NOT_FOR_ME = "not_for_me"

#: BRIEF 904 (b): EVIDENCE AGAINST ADDS TO THE DOUBT, AS WEIGHTS AND NOT A
#: COUNT (planning rejected "six aborts in a row"). In lines, like `LINE`,
#: eased by the same quiet (`eased`), closed at the same level (`at_level`).
#:
#: SIZED BY `bench/904/replay_openness.py` over the 140 open conversations
#: of 12-01 20:15Z to 12-08 20:20Z on the live store, anchored on the live
#: gate (fidelity: 0 mismatches), with a cut reply still renewing (843b;
#: 904's "a cut no longer renews" closed the 12-03 22:12 two-voice talk at
#: 223 s, where he talked over 36 of its 42 replies, and was dropped).
#:
#: `ABORTED` -- a reply to his line was aborted before any of its audio
#: because talk went on over it (his next fragment merged over it, a barge,
#: the body's abort, a voice pre-empt). 0.35: with nothing else a run of
#: NINE (3.15) stays under the default close (3.5); his one-voice talk of
#: 12-06 03:01 holds a run of at least five (a count of 5 would have closed
#: it). In the 12-08 20:00 call 43 runs died so in its first 20 minutes.
ABORTED = 0.35
#: `UNMATCHED` -- his line came from a voice matched to nobody the camera has
#: in view (`unmatched`): nobody in view, or one person in view and a voice
#: the diarizer did not bind to a person. 0.10, a tenth of an unfitting line,
#: and small ON PURPOSE: his own one-voice talk of 12-06 03:01 is unbound too
#: (177 of its 217 lines a `speaker_N` tag with one or none in view), so the
#: weight can only tip a talk the aborts already weigh on. Replayed, 0.35
#: aborted with 0.10 unmatched closed the call at 81 s by doubt and left
#: 12-06 03:01 open; 0.25 unmatched closed 12-06 at 782 s, 0.5 at 37 s.
#: With two or more in view an unbound voice can be the other person's and
#: weighs nothing. An unmatched line that merely follows the robot's line
#: (`spoke`, or the floor's fit) does not clear the doubt; direct evidence
#: does.
UNMATCHED = 0.10


def level(store: Any) -> float:
    """The setting now, from its `knobs` row inside its bounds; the default
    with no store, no row or an unreadable one. Store work: call it off the
    loop. Never raises."""
    if store is None:
        return float(DOUBT_LINES)
    try:
        row = store.get("knobs", DOUBT_LINES_KNOB)
        value = row.get("value") if isinstance(row, Mapping) else None
        if value is None:
            return float(DOUBT_LINES)
        number = float(value)
        if not math.isfinite(number):
            return float(DOUBT_LINES)
        return float(min(DOUBT_LINES_MAX, max(DOUBT_LINES_MIN, number)))
    except Exception:  # noqa: BLE001 - a failed read weighs with the default
        log.warning("addressing: the doubt level could not be read", exc_info=True)
        return float(DOUBT_LINES)


def eased(doubt: float, since: float | None, now: float, window_s: float) -> float:
    """`doubt` after the quiet since it last moved: it eases to nothing over
    one reply window (`window_s`), as the window itself runs out. Pure."""
    if doubt <= 0.0 or since is None:
        return max(0.0, doubt)
    quiet = max(0.0, now - since)
    return max(0.0, doubt * (1.0 - quiet / max(window_s, 1e-9)))


def at_level(doubt: float, lines: float) -> bool:
    """Has the doubt reached the level (`HALF_LINE` short of it)? Pure."""
    return doubt >= max(float(DOUBT_LINES_MIN), float(lines)) - HALF_LINE


def unmatched(speaker: str | None, n_present: int | None) -> bool:
    """BRIEF 904 (b): is this line's voice matched to nobody the camera has
    in view? Nobody in view (`n_present` 0), or one in view and a voice not
    bound to a person (a diarizer tag `speaker_N`, or none). A room count
    unknown cannot tell, and two or more in view may be the other's. Pure."""
    if n_present is None:
        return False
    if n_present <= 0:
        return True
    who = (speaker or "").strip().lower()
    return n_present == 1 and not who.startswith(PERSON_PREFIX)


#: A voice bound to a person (`id:Ryan`), as the binder keys it.
PERSON_PREFIX = "id:"


def added(doubt: float, since: float | None, now: float, window_s: float,
          weight: float) -> float:
    """`doubt` eased by the quiet since it last moved, plus `weight`. Pure."""
    return eased(doubt, since, now, window_s) + float(weight)


def fit_of(floor_open: bool, floor_why: str | None) -> bool | None:
    """The question floor's reading of a line, as fit: True for a line that
    fits the robot's line before it (`spoke`, `question`: on its subject,
    or too short to judge after it), False for one off its subject
    (`subject`), None where the floor could not judge it against that line
    (`answered`, `window`, `no_question`, `other_speaker`, ...). Pure."""
    from .question_floor import WHY_QUESTION, WHY_SPOKE, WHY_SUBJECT

    if floor_open and floor_why in (WHY_SPOKE, WHY_QUESTION):
        return True
    if floor_why == WHY_SUBJECT:
        return False
    return None


__all__ = [
    "ABORTED", "MOVED_ABORTED", "MOVED_NOT_FOR_ME", "MOVED_UNMATCHED", "PERSON_PREFIX",
    "UNMATCHED", "added", "unmatched",
    "DOUBT_LINES", "DOUBT_LINES_DESCRIPTION", "DOUBT_LINES_KNOB", "DOUBT_LINES_MAX",
    "DOUBT_LINES_MIN", "HALF_LINE", "LINE", "MOVED_EASED", "MOVED_FITS", "MOVED_GAZE",
    "MOVED_NAME", "MOVED_NEAR_MISS", "MOVED_QUESTION", "MOVED_UNFITTING", "MOVED_UNMUTE",
    "at_level", "eased", "fit_of", "level",
]
