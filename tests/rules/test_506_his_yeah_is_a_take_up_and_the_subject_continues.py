"""BRIEF 506: his "yeah" after the robot speaks up is a take-up, and the
subject continues.

`personality.md` section 7 (the agenda, unprompted speech and the turn after
it). Decision 191 (Ryan: "When I replied yeah it should have counted as
engaging and the subject continue"). THE HOOK STAYS: nothing here touches how
a finding is worded or when the robot speaks up.

STEP 0 (gx10-1, read-only, 2026-11-16 20:11-20:12Z): the reply to "Yeah."
(turn 28147, run r0e255b8bf936) was built on a history whose last lines were
four OVERHEARD lyric lines under his label (28141-28144, "When you try your
best but you don't succeed" ...), the `[spoke first, unprompted]` marker and
the hook (28146); the finding itself was in NO part of the prompt -- the
tell's directive is that turn's alone, and 355's `Just now` line, which
carries the want, is 117 tokens and the Self block's 130-token cap drops it
whole (the user message was 894 chars against the ~1 400 it carries with the
line). So the model answered the lyrics.

THE WIRING UNDER TEST: `perform._words` -> `own_line.record` (the line, the
finding WHOLE by `goals.finding_substance`) -> `LiveBlockSource.own_line` ->
`ContextAssembler.build`'s `own_line` tail slot, just above his words;
`own_line.carried` (he changed the subject: a turn of his with a subject that
`subject.match_words` does not join to the line's; the conversation ended:
a gap of `addressing.AMBIENT_GAP_MIN_S`); `last_bid.TakeUpWatch.take_up` ->
`own_line.take_up_run` -> `reach_out.answered` (477); `subject.lines_of`'s
assent (500).

DOUBLES ONLY: a real `Store` under tmp_path, the words job's engine double.
Every instant derives from a row this file seeds. Every arm but the two marked
PIN was SEEN TO FAIL on the pre-506 tree (3f382c257).
"""

from __future__ import annotations

import pytest
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource
from brain.social import last_bid, rows
from brain.store import Store
from mind.common import epoch

from mind import goals, reach_out, subject
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import PROMPTS
from tests.rules.test_492_a_goal_step_is_carried_out import SOURCE, seeded_wall
from tests.rules.test_499_what_it_found_reaches_him import (
    FOUND,
    SAID,
    SESSION,
    _decision,
    _found,
    _goal,
    _tell,
)

#: The step-0 lyric lines, overheard before the hook.
LYRICS = ("When you try your best but you don't succeed",
          "When you get what you want, but not what you need.")
OWN_LINE_SLOT = "own_line"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-506.db") as handle:
        yield handle


def _his(store, text: str, *, run: str, source: str = "voice") -> int:
    store.append("turns", {"session_id": SESSION, "role": "user", "text": text,
                           "source": source, "speaker": "speaker_1",
                           "run_id": run if source != "overheard" else None},
                 writer="brain.turn")
    return int(store.query("turns", order="id desc", limit=1)[0]["id"])


def _robot(store, text: str, *, run: str) -> None:
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": text,
                           "run_id": run}, writer="brain.turn")


def _told(store) -> float:
    """The step-0 shape: lyrics overheard, then the finding told unprompted.
    Returns the wall the tell was performed at."""
    wall = seeded_wall(store)
    goal = _goal(store, wall)
    _found(store, wall, goal)
    for line in LYRICS:
        _his(store, line, run="", source="overheard")
    decision = _decision(store, wall)
    _tell(store, wall, decision)
    return wall


def _assembler(store) -> ContextAssembler:
    return ContextAssembler(PROMPTS, count_tokens=lambda t: len(t.split()),
                            live=LiveBlockSource(store), history=HistorySource(store))


def _slot(ctx, name: str = OWN_LINE_SLOT) -> str:
    return next((b.text for b in ctx.slots if b.name == name), "")


# --------------------------------------- (1) the subject continues


def test_the_reply_to_yeah_after_a_told_hook_is_built_with_the_finding_and_the_line(store):
    """His "Yeah." right after the told hook: the turn is built with the
    robot's own line as what is being answered, just above his words, and the
    finding WHOLE behind it with its source. RED on pre-506 code: the tail
    held neither the finding nor the line (step 0's prompt)."""
    _told(store)
    _his(store, "Yeah.", run="r-yeah")

    ctx = _assembler(store).build("Yeah.", session_id=SESSION)

    names = list(ctx.slot_names)
    assert OWN_LINE_SLOT in names, names
    assert names.index(OWN_LINE_SLOT) == names.index("user") - 1, names
    carried = _slot(ctx)
    assert SAID in carried, carried
    assert FOUND in carried and SOURCE in carried, carried
    assert OWN_LINE_SLOT not in ctx.truncated, ctx.truncated
    tail = ctx.messages[-1]["content"]
    assert tail.index(FOUND) < tail.index("Yeah."), tail


def test_the_carry_rides_the_tail_and_the_warmed_prefix_is_untouched(store):
    """The line is carried BELOW the alignment boundary: the system message is
    byte-identical with and without it, so a turn after a tell pays no
    re-seal."""
    _told(store)
    _his(store, "Yeah.", run="r-yeah")
    assembler = _assembler(store)
    carried = assembler.build("Yeah.", session_id=SESSION)
    assert _slot(carried), "the line is not carried"
    store.set("state", "social.own_line", {"json": {}}, writer="test.506")

    bare = assembler.build("Yeah.", session_id=SESSION)

    assert not _slot(bare)
    assert bare.messages[0]["content"] == carried.messages[0]["content"]
    assert carried.prefix_tokens == bare.prefix_tokens


def test_it_holds_through_go_on_and_why_with_no_timer(store):
    """"Go on" and "why?" after the robot's continuation keep the line and the
    finding in the turn: it holds until he changes the subject, not for one
    turn."""
    _told(store)
    _his(store, "Yeah.", run="r-yeah")
    _robot(store, "It's about the master tape.", run="r-yeah")
    _his(store, "Why?", run="r-why")

    ctx = _assembler(store).build("Why?", session_id=SESSION)

    assert FOUND in _slot(ctx), ctx.slot_names


def test_a_turn_on_another_subject_no_longer_carries_it(store):
    """He moves on ("What should I cook for dinner tonight, any ideas?"): that
    turn, and the "Yeah." after it, are built without the line."""
    _told(store)
    _his(store, "What should I cook for dinner tonight, any ideas?", run="r-cook")
    assembler = _assembler(store)

    moved = assembler.build("What should I cook for dinner tonight, any ideas?",
                            session_id=SESSION)
    _robot(store, "Pasta with whatever is in the fridge.", run="r-cook")
    _his(store, "Yeah.", run="r-yeah")
    after = assembler.build("Yeah.", session_id=SESSION)

    assert not _slot(moved), moved.slot_names
    assert not _slot(after), after.slot_names


def test_a_turn_on_the_finding_keeps_it(store):
    """"What's behind the sticker, Reachy?" is on the line's subject."""
    _told(store)
    _his(store, "What is behind the matte sleeves static thing, Reachy?", run="r-ask")

    ctx = _assembler(store).build("What is behind the matte sleeves static thing, Reachy?",
                                  session_id=SESSION)

    assert FOUND in _slot(ctx)


def test_the_conversation_ending_ends_it(store):
    """A turn of his after the conversation's own gap (no turn for
    `AMBIENT_GAP_MIN_S`) is a new conversation and is built without it."""
    from brain.social import addressing, own_line

    _told(store)
    row = own_line.read(store)
    assert row, "no line kept"
    store.set("state", own_line.STATE_KEY,
              {"json": {**row, "at": row["at"] - addressing.AMBIENT_GAP_MIN_S - 1.0}},
              writer="test.506")
    _his(store, "Yeah.", run="r-yeah")

    ctx = _assembler(store).build("Yeah.", session_id=SESSION)

    assert not _slot(ctx)


def test_the_robots_own_next_unprompted_turn_is_not_built_with_it(store):
    """Only a turn of HIS is read against the line: the robot's own next
    unprompted turn (`source='social'`) is not."""
    _told(store)
    _his(store, "(nothing was said to you -- you are choosing to speak first.)",
         run="r-next", source="social")

    ctx = _assembler(store).build("(nothing was said to you)", session_id=SESSION)

    assert not _slot(ctx)


def test_the_told_lines_wording_path_is_untouched(store):
    """PIN: the tell is worded as 499 words it -- the words job handed the
    finding's note, the told row carrying what was said."""
    _told(store)
    (told,) = [r["json"] for r in store.query("ledger", order="id")
               if (r.get("json") or {}).get("event") == goals.EVENT_TOLD]
    assert told["said"] == SAID


# --------------------------------------- (2) a short assent is a take-up


def test_a_short_assent_takes_up_the_line_for_477_when_a_glance_has_replaced_the_bid(store):
    """The tell, then a glance answering his look (a delivered rung-1 act,
    which replaces `state.social.last_bid`), then his "Yeah." and its reply:
    the told line's reach-out pressure is stamped answered at his turn, and
    the take-up is recorded. RED on pre-506 code: the take-up read only the
    last bid, which was the glance's, so the line stayed unanswered."""
    _told(store)
    glance = {"event": rows.ACT, "delivered": True, "rung": 1, "kind": "emotion",
              "who": "id:Ryan", "cause": {"kind": "answer", "why": "looked"}}
    row_at = float(epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"]))
    assert last_bid.record(store, glance, at=row_at + 1.0) is not None
    turn = _his(store, "Yeah.", run="r-yeah")
    _robot(store, "It's about the master tape.", run="r-yeah")

    watch = last_bid.TakeUpWatch(store, session_id=SESSION)
    watch.take_up("r-yeah")

    (line,) = store.get("state", reach_out.STATE)["json"]["lines"]
    (his,) = store.query("turns", where={"id": turn})
    his_at = float(epoch(his["ts"]))
    assert line.get("answered_at") == pytest.approx(his_at, abs=0.01), line
    from brain.social import own_line

    kept = own_line.read(store)
    assert kept and kept.get("taken_up_at") == pytest.approx(his_at, abs=0.01), kept
    ups = [r["json"] for r in store.query("ledger", order="id")
           if (r.get("json") or {}).get("event") == own_line.EVENT_TAKEN_UP]
    assert len(ups) == 1 and ups[0]["assent"] is True, ups


def test_a_turn_on_another_subject_is_not_the_lines_take_up(store):
    """His first turn after the line moves on: no take-up of the line."""
    from brain.social import own_line

    _told(store)
    _his(store, "What should I cook for dinner tonight, any ideas?", run="r-cook")
    _robot(store, "Pasta.", run="r-cook")

    assert own_line.take_up_run(store, "r-cook", session_id=SESSION) is False
    assert not (own_line.read(store) or {}).get("taken_up_at")


def _turn(at: float, role: str, text: str, source: str | None = None) -> dict:
    return {"at": at, "role": role, "text": text,
            "source": source if source else ("voice" if role == "user" else None)}


def test_a_short_assent_carries_the_line_so_its_answer_is_not_a_second_raise():
    """500's record: the robot's answer to his "Yeah." is a reply on the
    subject he took up, not the robot raising it again, so an offer on the
    subject pays only the told line's (taken-up) part. RED on pre-506 code:
    the answer's `his_before` was "Yeah."'s (no words) and it counted as a
    second fresh raise."""
    hook = "I just figured out what's behind that Original Master Recording sticker."
    answer = "The Original Master Recording sticker means a lacquer cut from the tape."
    turns = [_turn(0.0, "assistant", hook), _turn(3.0, "user", "Yeah."),
             _turn(6.0, "assistant", answer)]

    lines = subject.lines_of(turns)
    pressure, _ = subject.pressure_on(lines, subject.words("the master recording sticker"),
                                      now=10.0)

    assert lines[0]["answered_at"] == 3.0, "PIN: his first turn takes the line up"
    assert lines[1]["his_before"] == subject.words(hook), lines[1]
    assert pressure < subject.W_SUBJECT * 1.01, pressure


def test_what_counts_as_a_short_assent():
    for text in ("Yeah.", "mm-hm", "Go on.", "why?", "What?", "Yeah, Reachy.", "Okay"):
        assert subject.assents(text), text
    for text in ("No.", "Not now.", "Stop.", "", "What should I cook for dinner?"):
        assert not subject.assents(text), text
