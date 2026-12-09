"""`not_for_me`: the reply's own reading that the line was not for it. BRIEF 904 (a).

personality.md 3.2 (openness), 843c's doubt. Twice in the 12-08 20:00Z call the
reply said so itself ("Sounds like a meeting starting. I'll hold off.") and
nothing changed at the gate: the conversation stayed open and the next line of
the meeting was answered too. This tool is that judgement, counted:

* nothing is spoken: the engine ends the turn at the call (`RunEngine`'s tool
  loop reads `SILENCE_NOT_FOR_ME` on the turn and asks for no further pass);
* the conversation closes `doubt` (`GateStack.note_not_for_me` ->
  `addressing.step_not_for_me`): overhearing again, and its name, an arrival or
  his direct line opens it as now;
* his turn's row is marked overheard (`Store.mark_overheard`), so nothing is
  built on it;
* OFFERED only on a reply to a VOICE turn of his: the list is the prompt's head
  for every run (decision 70), so the offer is held at execution -- an empty
  `his_text` (a robot-started run, an inner-life pass, a read-only turn) or a
  typed `web` turn is refused;
* no `his_words`: it acts on its own reading, not on his words.

No phrase is added anywhere; there is no timer.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import Any

from .registry import Tool

log = logging.getLogger(__name__)

FAMILY = "not_for_me"
NAME = "not_for_me"

DESCRIPTION = (
    "The line you were just handed was not said to you: the room is talking among "
    "themselves, on a call or in a meeting, and you overheard it. Call this INSTEAD of "
    "answering: nothing is said, you stop listening in, and your name or his line to you "
    "opens the conversation again. When you would say aloud that you will hold off, stay "
    "out of it or be quiet (\"Sounds like a meeting starting. I'll hold off.\"), call this "
    "and do not say it. Never on a line said to you, even an odd or off-topic one, and "
    "never when he asks you something.")

PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}

#: The result note the model reads back (the engine asks for no more words).
CLOSED = "Not for you: nothing is said, and you are overhearing again."
NOT_HIS_TURN = ("not called: only a line heard on the microphone can be read as not "
                "for you. Nothing changed.")
UNAVAILABLE = "not_for_me unavailable (no gate)"
#: The only turn source it acts on.
VOICE = "voice"


def build(gates: Any | Callable[[], Any]) -> list[Tool]:
    """The `not_for_me` family: one tool, over the live `GateStack` (or a
    callable returning it, for `brain/app.py`'s late binding)."""

    def stack() -> Any:
        return gates() if callable(gates) else gates

    async def _not_for_me(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        extra = sorted(set(dict(arguments or {})))
        if extra:
            return {"ok": False, "error": f"unknown argument(s): {', '.join(extra)}"}
        his_text = tuple(getattr(ctx, "his_text", ()) or ())
        if not his_text or getattr(ctx, "turn_source", None) != VOICE:
            log.info("not_for_me: refused on run %s (not a reply to a voice turn)",
                     getattr(ctx, "run_id", "?"))
            return {"ok": False, "refused": True, "status": "not_his_turn",
                    "error": NOT_HIS_TURN}
        gate = stack()
        if gate is None:
            return {"ok": False, "error": UNAVAILABLE}
        from ..turn.gates import NOT_FOR_ME_CLOSED

        answer = gate.note_not_for_me(getattr(ctx, "run_id", None),
                                      who=getattr(ctx, "speaker", None))
        if answer != NOT_FOR_ME_CLOSED:
            return {"ok": False, "error": UNAVAILABLE}
        rule = getattr(ctx, "rule_silence", None)
        if callable(rule):
            from ..turn.turns import SILENCE_NOT_FOR_ME

            rule(SILENCE_NOT_FOR_ME)
        return {"ok": True, "status": "not_for_me", "note": CLOSED}

    return [Tool(name=NAME, description=DESCRIPTION, parameters=PARAMETERS,
                 executor=_not_for_me, family=FAMILY)]


__all__ = ["CLOSED", "DESCRIPTION", "FAMILY", "NAME", "NOT_HIS_TURN", "PARAMETERS",
           "UNAVAILABLE", "build"]
