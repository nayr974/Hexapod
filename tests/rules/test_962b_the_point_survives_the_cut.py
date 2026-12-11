"""BRIEF 962b: A SOCIAL FRAME'S POINT SURVIVES THE TAIL'S CUT.

962 (b0065afdf) kept the choice and cut the item: the engine moves the
remark's own note (`submit.DIRECTIVE`) ahead of the frame in the system
position (`engine.note_in_instruction_position`, a read-only line ahead of
that), so the frame's urge was not its first paragraph and went first as "the
rest". All six post-962 frames carried the note, the change-of-subject
sentence and the choice, and no "The point: ..." (rd175d343c2d0 22:59Z, want
"Pollen Robotics shipped 3,000 units of Reachy Mini...", said "who actually
owns your role now?").

The floor is what stands ahead of the frame, the urge with its point, and the
choice last; it is never cut, and a frame whose floor alone is over its room
goes whole. Droppable, least first: what recall knew, what he knows of it,
the standing rule, the change-of-subject sentence, the grounds last. A frame
with no point is never sent and its want is kept. Every budget here is taken
on the directive as the engine hands it to the assembler.
"""

from __future__ import annotations

import asyncio
import logging
import pathlib

import pytest
from brain.context.assembly import SYSTEM_CONTEXT_SLOT, ContextAssembler
from brain.social import l4, submit
from brain.store import Store
from brain.tools.registry import READ_ONLY_TURN_LINE
from brain.turn import rows as turn_rows
from brain.turn.engine import note_in_instruction_position

from mind import telling
from tests.rules.live_state import no_live_state_dir  # noqa: F401

from .test_social_l4 import _SubmitEngine, words_kwargs

PROMPTS = pathlib.Path(__file__).resolve().parents[2] / "prompts"
NOW = 1_765_400_000.0
WANT = ("Pollen Robotics shipped 3,000 units of Reachy Mini in its first month, "
        "and a second batch is due in the spring.")
#: A room and a self block at their ceilings (`ROOM_BUDGET_TOKENS` 150,
#: `SELF_BUDGET_TOKENS` 130), as a turn in a lit room carries them.
ROOM = "## Room model (live)\n" + " ".join(["desk lamp on"] * 37)
SELF = "## Self (live)\n" + " ".join(["calm and"] * 48)


def _tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


def _long(words: str, n: int) -> str:
    return " ".join([words] * n)


def _real(frame: str, directive: str = submit.DIRECTIVE) -> tuple[str, str]:
    """(user text, directive) as the engine hands them to the assembler: the
    remark's note moved ahead of the frame, the read-only line ahead of that."""
    turn = submit.remark_turn(system_context=frame, directive=directive)
    user, sc = note_in_instruction_position(turn)
    return user, READ_ONLY_TURN_LINE.format(names="remember, task") + "\n\n" + sc


def _fit(frame: str, directive: str = submit.DIRECTIVE, **kw):
    user, sc = _real(frame, directive)
    asm = ContextAssembler(PROMPTS, count_tokens=_tokens, **kw)
    asm.align()
    ctx = asm.build(user, now=NOW, system_context=sc, room=ROOM, self_block=SELF)
    (fitted,) = [b.text for b in ctx.slots if b.name == SYSTEM_CONTEXT_SLOT]
    return ctx, fitted, sc


GROUNDS = ["I read (pollen-robotics.com, Tuesday): " + _long("they shipped the first units", 8),
           "I read (a forum, Monday): " + _long("owners post their first builds", 8)]
KNOWS = ["he told me on Monday: " + _long("“the robot arrived today”", 5)]
HE_KNOWS = telling.he_knows_lines({"kind": telling.NEVER_RAISED, "at": None,
                                   "own_prior": False, "revised": False}, origin="found")


def _frame(**kw) -> str:
    """rd175d343c2d0's shape: its own research, a change of subject, a tell."""
    args = dict(subject=WANT, origin="found", why="gate", grounds=GROUNDS, knows=KNOWS,
                he_knows=HE_KNOWS, topic_turn=True)
    args.update(kw)
    return l4.words_frame(**args)


POINT = f"The point: “{WANT}”"


def test_the_2259_frame_keeps_its_point_and_its_choice():
    ctx, fitted, whole = _fit(_frame())
    assert _tokens(whole) > 500
    assert POINT in fitted, fitted
    assert fitted.endswith(l4.WORDS_FRAME)
    assert submit.DIRECTIVE in fitted
    assert ctx.item_present is True and ctx.choice_present is True


def test_the_droppables_go_least_first_and_the_grounds_last():
    ctx, fitted, _ = _fit(_frame())
    order = ["knows", "he_knows", "standing", "topic_turn", "grounds"]
    dropped = list(ctx.frame_dropped)
    assert dropped and dropped == order[:len(dropped)], dropped
    assert l4.FORM_FRAMES[l4.TELL_FORM].strip() in fitted, "the form is never dropped"
    whole = set(_real(_frame())[1].split("\n"))
    assert all(line in whole for line in fitted.split("\n")), "no line cut inside"


def test_a_frame_whose_floor_alone_is_over_its_room_goes_whole(caplog):
    frame = _frame()
    with caplog.at_level(logging.WARNING, logger="brain.context.blocks"):
        ctx, fitted, whole = _fit(frame, tail_budget=120)
    assert fitted == whole.strip()
    assert ctx.frame_dropped == ()
    assert any("floor" in r.getMessage() for r in caplog.records
               if r.levelno == logging.WARNING)


def test_the_retry_frame_keeps_its_point():
    retry = l4.RETRY_FRAME.format(reason="it was too long")
    ctx, fitted, _ = _fit(_frame() + retry)
    assert POINT in fitted
    assert fitted.endswith(l4.WORDS_FRAME + retry.rstrip())
    assert ctx.item_present is True


def test_the_afterthought_frame_keeps_its_point_behind_its_note():
    subject = "and the second batch is due in the spring"
    frame = l4.words_frame(subject=subject, origin=l4.AFTERTHOUGHT_ORIGIN)
    ctx, fitted, whole = _fit(frame, submit.AFTERTHOUGHT_DIRECTIVE, tail_budget=200)
    assert f"“{subject}”" in fitted
    assert fitted == whole.strip()
    assert ctx.item_present is True and ctx.choice_present is True


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-962b.db") as handle:
        yield handle


def _pointless(**_kw) -> str:
    return l4._choice_last(l4.WANT_FRAME.format(subject="", origin="found", why=""))


def test_a_frame_with_no_point_is_not_sent_and_its_want_is_kept(store, monkeypatch):
    monkeypatch.setattr(l4, "words_frame", _pointless)
    engine = _SubmitEngine(store, "Hello.")
    got = asyncio.run(l4.words(engine, store, **words_kwargs(store)))
    assert engine.turns == [], "nothing was submitted"
    assert got["reason"] == l4.REFUSED_NO_POINT
    assert got["outcome"] in l4.WANT_KEPT


def test_the_assembler_never_sends_a_frame_with_no_point():
    from brain.context import assembly

    with pytest.raises(assembly.FrameWithoutPoint):
        _fit(_pointless())


def test_the_turn_request_row_records_item_present_and_frame_dropped():
    def row(**kw):
        return turn_rows.build_turn_request_row(
            run_id="r", session_id="s", request_index=1, tier="a", messages=[], tools=[],
            max_tokens=1, temperature=None, stop=[], priority=0, thinking=False,
            thinking_budget=None, continue_final_message=False, directive=None,
            directive_is_ours=False, **kw)

    got = row(item_present=True, frame_dropped=("knows", "grounds"))
    assert got[turn_rows.TURN_REQUEST_ITEM_PRESENT] is True
    assert got[turn_rows.TURN_REQUEST_FRAME_DROPPED] == ["knows", "grounds"]
    assert row()[turn_rows.TURN_REQUEST_ITEM_PRESENT] is None
    assert row()[turn_rows.TURN_REQUEST_FRAME_DROPPED] == []
    assert {turn_rows.TURN_REQUEST_ITEM_PRESENT,
            turn_rows.TURN_REQUEST_FRAME_DROPPED} <= turn_rows.TURN_REQUEST_WRITES


def test_the_engine_carries_the_builds_item_and_cut_onto_the_row():
    import dataclasses
    import inspect

    from brain.turn import engine, turns

    names = {f.name for f in dataclasses.fields(turns.Run)}
    assert {"item_present", "frame_dropped"} <= names
    src = inspect.getsource(engine)
    assert 'run.item_present = getattr(built, "item_present", None)' in src
    assert "item_present=run.item_present" in src
    assert "frame_dropped=run.frame_dropped" in src
