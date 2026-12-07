"""`mute_microphone`: his asking it to mute, in any wording. BRIEF 882.

Decision 190 ("mute yourself" turns on the real microphone mute). 501 reads a
short phrase list at the gate (`social/addressing.py:MUTE_REQUEST_PHRASES`),
so a transcript one word off -- "Mute to yourself or a button." (12-07,
20:03:00Z) -- was not a request, and the reply, told nothing about muting,
said it has no mute. This tool is the model's route to the SAME path:

* `his_words` must occur in his turn's text as transcribed
  (`ToolContext.his_text`), compared case-folded on word bounds; else the call
  is refused and nothing mutes;
* the request is held by the gate (`GateStack.note_mute_tool`) under the
  run's id, exactly as 501's phrase request is, so the mute goes on when this
  reply's acknowledgement has drained (`note_speaker_drained` ->
  `Brain._voice_mute` -> `MuteSwitch.mute_by_voice`), and 511's take-back,
  502's fold and 503's drop apply unchanged; the row's cause carries
  `route: tool` and `his_words`;
* OFFERED only on a reply to a voice or web turn of his: the list is the
  prompt's head for every run (decision 70), so the offer is held at
  execution -- an empty `his_text` (any run the robot started, an inner-life
  pass, a read-only turn) is refused, and a read-only turn's tail names it
  (`registry.refused_on_read_only`, it is not `read_only`);
* not offered when 501's phrase path already fired on the run: the gate
  answers `phrase` and the call adds nothing.

No phrase is added anywhere; there is no timer.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping
from typing import Any

from .registry import Tool

log = logging.getLogger(__name__)

FAMILY = "mute"
NAME = "mute_microphone"

DESCRIPTION = (
    "Mute your own microphone because he has just asked you to, in any wording (\"mute "
    "yourself\", \"turn your mic off\", or a mishearing of one). `his_words` is his words "
    "that ask it, copied exactly from his turn. The microphone mutes as soon as you finish "
    "speaking, so say one short acknowledgement such as \"Muting my microphone.\" Only when "
    "he asks it of you on this turn: never your own idea, and not when he talks about muting "
    "something or someone else. He unmutes it from the console or with two knocks on your head."
)

PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {"his_words": {
        "type": "string",
        "description": "his words that ask you to mute, exactly as his turn reads"}},
    "required": ["his_words"],
    "additionalProperties": False,
}

#: The result notes the model reads back.
MUTING = ("The microphone mutes as soon as you finish speaking. Answer with one short "
          "acknowledgement of a few words, such as \"Muting my microphone.\"")
ALREADY = ("His request is already being acted on: the microphone mutes as soon as you "
           "finish speaking. Answer with one short acknowledgement.")
NOT_HIS_TURN = ("not called: the microphone is muted only when he asks for it on his own "
                "turn. Nothing was muted.")
NOT_HIS_WORDS = ("not called: those words are not in his turn as heard. Nothing was muted. "
                 "Quote his own words that ask for the mute, or do not call it.")
UNAVAILABLE = "mute unavailable (no gate)"


def _normal(text: str) -> str:
    """Case-folded words, one space apart and padded, for a word-bounded
    containment test that ignores punctuation and curly apostrophes."""
    words = re.findall(r"[\w']+", (text or "").casefold().replace("’", "'"))
    return f" {' '.join(words)} " if words else ""


def words_in_turn(his_words: str, his_text: tuple[str, ...]) -> bool:
    """Do `his_words` occur in one of his turn's transcribed texts?"""
    needle = _normal(his_words)
    return bool(needle) and any(needle in _normal(t) for t in his_text or ())


def build(gates: Any | Callable[[], Any]) -> list[Tool]:
    """The `mute` family: one tool, over the live `GateStack` (or a callable
    returning it, for `brain/app.py`'s late binding)."""

    def stack() -> Any:
        return gates() if callable(gates) else gates

    async def _mute(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        args = dict(arguments or {})
        extra = sorted(set(args) - {"his_words"})
        if extra:
            return {"ok": False, "error": f"unknown argument(s): {', '.join(extra)}"}
        his_words = args.get("his_words")
        if not isinstance(his_words, str) or not his_words.strip():
            return {"ok": False, "error": "his_words is required: his words that ask it"}
        his_text = tuple(getattr(ctx, "his_text", ()) or ())
        if not his_text:
            log.info("mute tool: refused on run %s (not a reply to his turn)",
                     getattr(ctx, "run_id", "?"))
            return {"ok": False, "refused": True, "status": "not_his_turn",
                    "error": NOT_HIS_TURN}
        if not words_in_turn(his_words, his_text):
            log.info("mute tool: refused on run %s (his_words not in his turn)",
                     getattr(ctx, "run_id", "?"))
            return {"ok": False, "refused": True, "status": "not_his_words",
                    "error": NOT_HIS_WORDS}
        gate = stack()
        if gate is None:
            return {"ok": False, "error": UNAVAILABLE}
        from ..turn.gates import MUTE_TOOL_OWED, MUTE_TOOL_PHRASE

        answer = gate.note_mute_tool(
            getattr(ctx, "run_id", None), who=getattr(ctx, "speaker", None),
            his_words=his_words.strip(), chars=len(his_text[0]))
        if answer == MUTE_TOOL_PHRASE:
            return {"ok": False, "refused": True, "status": "phrase", "error": ALREADY}
        if answer != MUTE_TOOL_OWED:
            return {"ok": False, "error": UNAVAILABLE}
        return {"ok": True, "status": "muting", "note": MUTING}

    return [Tool(name=NAME, description=DESCRIPTION, parameters=PARAMETERS,
                 executor=_mute, family=FAMILY)]


__all__ = ["ALREADY", "DESCRIPTION", "FAMILY", "MUTING", "NAME", "NOT_HIS_TURN",
           "NOT_HIS_WORDS", "PARAMETERS", "build", "words_in_turn"]
