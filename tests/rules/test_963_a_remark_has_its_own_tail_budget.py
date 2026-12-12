"""BRIEF 963 (personality.md 3.6): A TURN THAT ANSWERS NOBODY HAS ITS OWN TAIL.

After 962b a remark's floor (the note ahead of the frame, the urge with its
point, the choice) took about 350 of the tail's 500 tokens, so its grounds and
what he knows of it rode only on a short item. A remark, its retry and an
afterthought (the `social` trigger) fit their tail to
`REMARK_TAIL_BUDGET_TOKENS` (800); his turns keep `TAIL_BUDGET_TOKENS` (500).
His onset still aborts a remark (decision 216).
"""

from __future__ import annotations

import pathlib
import re

from brain.context import blocks
from brain.context.assembly import SYSTEM_CONTEXT_SLOT, ContextAssembler
from brain.social import l4, submit
from brain.tools.registry import READ_ONLY_TURN_LINE
from brain.turn.engine import note_in_instruction_position

from mind import telling
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
NOW = 1_765_400_000.0
ROOM = "## Room model (live)\n" + " ".join(["desk lamp on"] * 37)
SELF = "## Self (live)\n" + " ".join(["calm and"] * 48)


def _tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


def _assembler() -> ContextAssembler:
    asm = ContextAssembler(PROMPTS, count_tokens=_tokens)
    asm.align()
    return asm


GROUNDS = ["I read (pollen-robotics.com, Tuesday): " + " ".join(
    ["they shipped the first units"] * 6)]
HE_KNOWS = telling.he_knows_lines({"kind": telling.NEVER_RAISED, "at": None,
                                   "own_prior": False, "revised": False}, origin="found")


def _remark_directive() -> tuple[str, str]:
    frame = l4.words_frame(subject="Pollen Robotics shipped 3,000 units of Reachy Mini.",
                           origin="found", why="gate", grounds=GROUNDS, he_knows=HE_KNOWS)
    turn = submit.remark_turn(system_context=frame)
    user, sc = note_in_instruction_position(turn)
    return user, READ_ONLY_TURN_LINE.format(names="remember, task") + "\n\n" + sc


def _fitted(ctx) -> str:
    (sc,) = [b.text for b in ctx.slots if b.name == SYSTEM_CONTEXT_SLOT]
    return sc


def test_a_remark_of_about_600_tokens_keeps_its_grounds_and_he_knows():
    user, sc = _remark_directive()
    assert 550 <= _tokens(sc) <= 700, _tokens(sc)
    at_500 = _assembler().build(user, now=NOW, system_context=sc, room=ROOM,
                                self_block=SELF)
    assert "grounds" in at_500.frame_dropped or "he_knows" in at_500.frame_dropped
    ctx = _assembler().build(user, now=NOW, system_context=sc, room=ROOM,
                             self_block=SELF, remark=True)
    fitted = _fitted(ctx)
    assert ctx.frame_dropped == ()
    assert l4.GROUNDS_FRAME.strip().split("\n")[0] in fitted
    assert all(line in fitted for line in HE_KNOWS)
    assert ctx.tail_tokens <= blocks.REMARK_TAIL_BUDGET_TOKENS


def test_a_social_frame_that_fits_whole_records_its_point_as_present():
    """963 addition: `item_present` on EVERY social request, true when the
    frame carries its point whether or not a cut ran (live after 962b it was
    null on the three frames that fit)."""
    frame = l4.words_frame(subject="Pollen Robotics shipped 3,000 units.", origin="found",
                           why="gate")
    user, sc = note_in_instruction_position(submit.remark_turn(system_context=frame))
    ctx = _assembler().build(user, now=NOW, system_context=sc, remark=True)
    assert ctx.frame_dropped == ()
    assert ctx.item_present is True
    assert ctx.choice_present is True


def test_a_social_frame_with_no_item_records_item_present_false_not_null():
    """963 addition: a frame with no item (`NO_WANT_FRAME`: no subject, or a
    key whose note did not resolve) fits whole and carries no point; its
    request reads false, never null (before: null, read as unknown)."""
    for kw in ({"subject": ""}, {"subject": "slug", "store_key": "k", "note": ""}):
        frame = l4.words_frame(**kw)
        user, sc = note_in_instruction_position(submit.remark_turn(system_context=frame))
        ctx = _assembler().build(user, now=NOW, system_context=sc, remark=True)
        assert ctx.choice_present is True
        assert ctx.item_present is False, kw
    #: a turn that is not a social frame still reads null.
    assert _assembler().build("hello", now=NOW).item_present is None


def test_his_turn_fits_at_500_byte_for_byte_as_before():
    words = " ".join(["I was thinking about the robot shipments"] * 80)
    asm = _assembler()
    ctx = asm.build(words, now=NOW, room=ROOM, self_block=SELF,
                    system_context="[you were interrupted]")
    assert ctx.tail_tokens <= blocks.TAIL_BUDGET_TOKENS == 500
    again = _assembler().build(words, now=NOW, room=ROOM, self_block=SELF,
                               system_context="[you were interrupted]", remark=False)
    assert again.messages == ctx.messages


def test_the_remark_budget_is_one_named_constant_read_in_one_place():
    assert blocks.REMARK_TAIL_BUDGET_TOKENS == 800
    src = (REPO / "brain/src/brain/context/assembly.py").read_text(encoding="utf-8")
    assert len(re.findall(r"REMARK_TAIL_BUDGET_TOKENS if remark\b", src)) == 1
    users = sorted(str(p.relative_to(REPO)) for p in (REPO / "brain/src").rglob("*.py")
                   if "REMARK_TAIL_BUDGET_TOKENS" in p.read_text(encoding="utf-8"))
    assert users == ["brain/src/brain/context/assembly.py",
                     "brain/src/brain/context/blocks.py"], users
    engine = (REPO / "brain/src/brain/turn/engine.py").read_text(encoding="utf-8")
    assert 'own_tail["remark"] = True' in engine
    assert "run.turn.trigger == SOCIAL_TRIGGER" in engine
