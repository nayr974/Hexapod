"""`go_quiet`: his telling it to be quiet, in any wording. BRIEF 886.

Decision 190's "be quiet" half, on 882's pattern (`tools/mute.py`). The gate
reads "be quiet" as a phrase list (`mind.route.DISMISSAL_CANDIDATE_RE`, read by
`social/addressing.py:dismissal_candidate_in` in
`GateStack._dismissal_confirmed`): a candidate there is put to the decision
engine, and every answer but `not_dismissal` closes the conversation and
withdraws his bids (253, 271). A transcript one word off ("Be quite.") is no
candidate, so nothing was read. This tool is the model's route to the SAME
path:

* `his_words` must occur in his turn's text as transcribed
  (`ToolContext.his_text`, `mute.words_in_turn`); else refused, nothing done;
* OFFERED only on a reply to a voice or web turn of his (an empty `his_text`
  -- a robot-started run, an inner-life pass, a read-only turn -- is refused
  at execution; the list stays the prompt's head, decision 70);
* refused where the phrase list already read this run (`GateStack` answers
  `phrase`): its path, and the engine's word on it, stand;
* otherwise `GateStack.note_quiet_tool` writes the `social.dismissal` row
  (`route: tool`) and takes the dismissal's own close
  (`addressing.step_dismissed` -> `_addressing_apply`): back to overhearing,
  his bids withdrawn for `addressing.WITHDRAW_S`), and stamps the told-silent
  damper (`route_effects.stamp_told_silent`); the tool rules his turn's
  silence (`ToolContext.rule_silence` -> `Turn.silence_ruled`), as the phrase.

No phrase is added anywhere; there is no timer.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import Any

from .mute import words_in_turn
from .registry import Tool

log = logging.getLogger(__name__)

FAMILY = "quiet"
NAME = "go_quiet"

DESCRIPTION = (
    "Go quiet because he has just told you to, in any wording (\"be quiet\", \"hush now\", "
    "or a mishearing of one): you stop the conversation and leave him be. `his_words` is "
    "his words that tell you, copied exactly from his turn. Only when he tells you so on "
    "this turn: never your own idea, and not when he talks about quiet (\"it's quiet in "
    "here\") or tells someone else. He starts talking to you again by name."
)

PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {"his_words": {
        "type": "string",
        "description": "his words that tell you to be quiet, exactly as his turn reads"}},
    "required": ["his_words"],
    "additionalProperties": False,
}

#: The result notes the model reads back.
QUIET = ("You have gone quiet: the conversation is closed and you leave him be. Answer with "
         "one short word at most, such as \"Okay.\", or nothing.")
ALREADY = ("His words were already acted on as telling you to be quiet, or weighed and "
           "found not to. Answer with one short word at most, or nothing.")
NOT_HIS_TURN = ("not called: you go quiet this way only when he tells you to on his own "
                "turn. Nothing changed.")
NOT_HIS_WORDS = ("not called: those words are not in his turn as heard. Nothing changed. "
                 "Quote his own words that tell you to be quiet, or do not call it.")
UNAVAILABLE = "quiet unavailable (no gate)"


def build(gates: Any | Callable[[], Any]) -> list[Tool]:
    """The `quiet` family: one tool, over the live `GateStack` (or a callable
    returning it, for `brain/app.py`'s late binding)."""

    def stack() -> Any:
        return gates() if callable(gates) else gates

    async def _quiet(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        args = dict(arguments or {})
        extra = sorted(set(args) - {"his_words"})
        if extra:
            return {"ok": False, "error": f"unknown argument(s): {', '.join(extra)}"}
        his_words = args.get("his_words")
        if not isinstance(his_words, str) or not his_words.strip():
            return {"ok": False, "error": "his_words is required: his words that tell you"}
        his_text = tuple(getattr(ctx, "his_text", ()) or ())
        if not his_text:
            log.info("quiet tool: refused on run %s (not a reply to his turn)",
                     getattr(ctx, "run_id", "?"))
            return {"ok": False, "refused": True, "status": "not_his_turn",
                    "error": NOT_HIS_TURN}
        if not words_in_turn(his_words, his_text):
            log.info("quiet tool: refused on run %s (his_words not in his turn)",
                     getattr(ctx, "run_id", "?"))
            return {"ok": False, "refused": True, "status": "not_his_words",
                    "error": NOT_HIS_WORDS}
        gate = stack()
        if gate is None:
            return {"ok": False, "error": UNAVAILABLE}
        from ..turn.gates import QUIET_TOOL_CLOSED, QUIET_TOOL_PHRASE

        answer = gate.note_quiet_tool(getattr(ctx, "run_id", None),
                                      who=getattr(ctx, "speaker", None),
                                      text=his_text[0])
        if answer == QUIET_TOOL_PHRASE:
            return {"ok": False, "refused": True, "status": "phrase", "error": ALREADY}
        if answer != QUIET_TOOL_CLOSED:
            return {"ok": False, "error": UNAVAILABLE}
        #: Planning's ruling: his turn's silence is ruled as the phrase rules
        #: it (`GateStack._addressing`, `SILENCE_BE_QUIET`).
        rule = getattr(ctx, "rule_silence", None)
        if callable(rule):
            from ..turn.turns import SILENCE_BE_QUIET

            rule(SILENCE_BE_QUIET)
        return {"ok": True, "status": "quiet", "note": QUIET}

    return [Tool(name=NAME, description=DESCRIPTION, parameters=PARAMETERS,
                 executor=_quiet, family=FAMILY)]


__all__ = ["ALREADY", "DESCRIPTION", "FAMILY", "NAME", "NOT_HIS_TURN", "NOT_HIS_WORDS",
           "PARAMETERS", "QUIET", "build"]
