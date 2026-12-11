"""BRIEF 962: A SOCIAL FRAME'S CHOICE SURVIVES THE TAIL'S CUT.

921's rider (8cac802db) put the frame's choice instruction (`l4.WORDS_FRAME`:
`SAY:`, `STAY_SILENT`, `INSTEAD:`) at the frame's END, and `blocks.fit_tail`
cut a protected block over the 500-token tail budget by WORDS FROM ITS END.
Live from 12-10 ~17:17Z 39 of 54 social frames lost the choice: run
r7e1e4d9e97d9 (17:26Z) ended mid-sentence "...I say as my impression (“it
looked like you…", the model wrote a plain line, and 897's hold withheld it as
`unchosen`.

(a) Over the budget, the frame's droppable lines go WHOLE first and the
choice is the frame's last line in every case; (b) if even the urge and the
choice do not fit, those two are sent and the size is logged at WARNING, and
the `turn_request` row records `choice_present`; (c) the same for every other
frame whose closing instruction the reply is checked on: the busy clause's
`FIRST:` line, the afterthought's frame, the retry's, and an inner-voice
delivery's `STAY_SILENT` directive.
"""

from __future__ import annotations

import logging
import pathlib

from brain.context.assembly import SYSTEM_CONTEXT_SLOT, ContextAssembler
from brain.context.blocks import TAIL_BUDGET_TOKENS
from brain.mind_loop import deliver
from brain.social import l4, submit
from brain.turn import rows as turn_rows

from mind import telling
from tests.rules.live_state import no_live_state_dir  # noqa: F401

PROMPTS = pathlib.Path(__file__).resolve().parents[2] / "prompts"
NOW = 1_765_400_000.0


def _tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


def _assembler(**kw) -> ContextAssembler:
    asm = ContextAssembler(PROMPTS, count_tokens=_tokens, **kw)
    asm.align()
    return asm


def _fitted(frame: str, **kw):
    ctx = _assembler(**kw).build(submit.DIRECTIVE, now=NOW, system_context=frame)
    (sc,) = [b.text for b in ctx.slots if b.name == SYSTEM_CONTEXT_SLOT]
    return ctx, sc


def _long(words: str, n: int) -> str:
    return " ".join([words] * n)


#: r7e1e4d9e97d9's shape: a tell of its own research, with long grounds (the
#: camera's account among them), what recall knew, what he knows of it (never
#: raised, no view of its own), the standing rule, the tell form, the choice.
GROUNDS = [
    "the camera's account, it looked like: " + _long("he was sorting cables at the desk", 9),
    "I read (wikipedia, Tuesday): " + _long("octopus arms carry their own neurons", 9),
    "my guess, not confirmed: " + _long("he would like to hear about it soon", 8),
]
KNOWS = ["he told me on Monday: " + _long("“I like strange animals”", 6),
         "I read (a blog, Sunday): " + _long("the arms taste what they touch", 6)]
HE_KNOWS = telling.he_knows_lines({"kind": telling.NEVER_RAISED, "at": None,
                                   "own_prior": False, "revised": False}, origin="found")


def _frame(**kw) -> str:
    args = dict(subject="octopus arms taste what they touch", origin="found",
                why="gate", grounds=GROUNDS, knows=KNOWS, he_knows=HE_KNOWS)
    args.update(kw)
    return l4.words_frame(**args)


def _whole_lines_of(fitted: str, frame: str) -> None:
    assert "…" not in fitted, fitted[-200:]
    whole = set(frame.strip().split("\n"))
    cut = [line for line in fitted.split("\n") if line not in whole]
    assert not cut, cut


def test_a_frame_over_the_tail_budget_still_ends_with_its_choice_and_holds_no_cut_line():
    frame = _frame()
    assert _tokens(frame) > TAIL_BUDGET_TOKENS
    ctx, sc = _fitted(frame)
    assert sc.endswith(l4.WORDS_FRAME), sc[-300:]
    _whole_lines_of(sc, frame)
    assert ctx.tail_tokens <= TAIL_BUDGET_TOKENS
    assert "The point: “octopus arms taste what they touch”" in sc


def test_the_1726_frame_keeps_its_choice_and_drops_the_droppable_lines_first():
    """r7e1e4d9e97d9 (12-10 17:26Z): its frame was cut inside the standing
    rule. The droppable lines go whole first (what recall knew, then what he
    knows of it, the standing rule, the grounds), so the tell form, which is
    not droppable, still rides and the choice is the last line."""
    frame = _frame()
    ctx, sc = _fitted(frame)
    assert sc.rstrip().splitlines()[-1] == l4.WORDS_FRAME.splitlines()[-1]
    assert l4.FORM_FRAMES[l4.TELL_FORM].strip() in sc
    assert l4.KNOWS_FRAME.strip().split("\n")[0] not in sc
    _whole_lines_of(sc, frame)
    assert ctx.choice_present is True


def test_the_busy_clauses_first_line_rides_whole_with_the_choice_last():
    frame = _frame(busy="He is typing at the desk, the camera's account (2 min ago).")
    ctx, sc = _fitted(frame)
    ask = l4.BUSY_FRAME.strip().split("\n")[-1]
    assert ask in sc.split("\n"), sc
    assert "Right now:" in sc
    assert sc.endswith(l4.WORDS_FRAME)
    _whole_lines_of(sc, frame)


def test_the_retry_frame_keeps_its_choice_after_the_frames():
    retry = l4.RETRY_FRAME.format(reason="it was too long")
    frame = _frame() + retry
    ctx, sc = _fitted(frame)
    assert sc.endswith(l4.WORDS_FRAME + retry.rstrip()), sc[-300:]
    _whole_lines_of(sc, frame)
    assert ctx.choice_present is True


def test_an_afterthought_frame_is_never_cut_inside(caplog):
    """Its `STAY_SILENT` ask is in its first paragraph and its subject last:
    nothing of it is droppable, so over the budget it rides whole, said."""
    frame = l4.words_frame(subject=_long("and the arms taste what they touch", 70),
                           origin=l4.AFTERTHOUGHT_ORIGIN)
    with caplog.at_level(logging.WARNING, logger="brain.context.blocks"):
        ctx, sc = _fitted(frame)
    assert sc == frame.strip()
    assert any("floor" in r.getMessage() for r in caplog.records)
    assert ctx.choice_present is True


def test_an_inner_voice_delivery_keeps_its_stay_silent_directive_whole():
    block = deliver.RENDER_HEADER + "\n" + _long("I keep thinking about the arms", 70)
    frame = f"{block}\n\n{deliver.DIRECTIVES['ask']}"
    ctx, sc = _fitted(frame)
    assert sc.endswith(deliver.DIRECTIVES["ask"]), sc[-300:]
    assert "…" not in sc
    assert ctx.choice_present is True


def test_a_budget_that_cannot_hold_the_urge_and_choice_sends_those_two_and_warns(caplog):
    frame = _frame(busy="He is typing at the desk, the camera's account (2 min ago).")
    with caplog.at_level(logging.WARNING, logger="brain.context.blocks"):
        ctx, sc = _fitted(frame, tail_budget=60)
    urge = "\n".join(frame.strip().split("\n")[:l4.URGE_LINES])
    assert sc == urge + "\n\n" + l4.WORDS_FRAME, sc
    warned = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any("floor" in m and str(len(sc)) in m for m in warned), warned
    assert ctx.choice_present is True


def test_a_directive_with_no_choice_reads_none_and_his_turn_is_unchanged():
    ctx = _assembler().build("hello", now=NOW, system_context="[you were interrupted]")
    assert ctx.choice_present is None


def test_the_turn_request_row_records_choice_present():
    def row(**kw):
        return turn_rows.build_turn_request_row(
            run_id="r", session_id="s", request_index=1, tier="a", messages=[], tools=[],
            max_tokens=1, temperature=None, stop=[], priority=0, thinking=False,
            thinking_budget=None, continue_final_message=False, directive=None,
            directive_is_ours=False, **kw)

    assert row(choice_present=False)[turn_rows.TURN_REQUEST_CHOICE_PRESENT] is False
    assert row(choice_present=True)[turn_rows.TURN_REQUEST_CHOICE_PRESENT] is True
    assert row()[turn_rows.TURN_REQUEST_CHOICE_PRESENT] is None
    assert turn_rows.TURN_REQUEST_CHOICE_PRESENT in turn_rows.TURN_REQUEST_WRITES


def test_the_engine_carries_the_builds_choice_onto_the_run():
    """The engine's build site copies `choice_present` onto the run, which
    the `turn_request` row reads (`engine._record_request`)."""
    import inspect

    from brain.turn import engine, turns

    assert "choice_present" in {f.name for f in __import__("dataclasses").fields(turns.Run)}
    src = inspect.getsource(engine)
    assert 'run.choice_present = getattr(built, "choice_present", None)' in src
    assert "choice_present=run.choice_present" in src
