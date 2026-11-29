"""BRIEF 556: asked "what's up?" after a bid, the robot says what it wanted.

Decision 204 (Ryan, 2026-11-18): "The robot still doesn't seem to ever have a
reason for a bid when I ask it. Most recent example, it flashed it's eyes. I
asked "What's up?" It answered "Not much, I'm just sitting here.""

STEP 0 (gx10-1, read-only): the act was `social.act` 6676588, a rung 2
composed bid (glance, the `curious` eyes, the tick) on an arrival opening,
3.4 s before his turn, caused by a curiosity whose `why` was a cut-off
third-person sentence; `last_bid` kept it and his run took it up. The Self
block's `Just now:` line named a "little gesture", quoted the label, and told
the model it "had nothing in mind to tell the person here, and if asked you may
say exactly that" -- and it said "Not much". The line was 93 of the Self
block's 130 tokens. Two other emitters of the robot's own acts
(`Answerer.scene_glance`, `Answerer.music_start`) never kept their act at all.

THE EMITTERS, one arm each, through the REAL gate, `perform`, `Answerer`,
assembler and take-up hook on a real `Store` under tmp_path:

* `initiate` for a curiosity (the instance's shape);
* `initiate` for a wordless candidate (no cause of its own: its honest plain
  cause is the opening it was made at);
* `scene_glance` (a look at what he did);
* `music_start` (the eyes at a track start).

For each: the act then his "what's up?" puts the line on the turn, and a later
turn carries none. Every instant is derived from a row this file seeds or from
the store's own stamp (no date literal).
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from brain.context import assembly
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource
from brain.social import last_bid, rows
from brain.social import moment as moment_mod

from mind import residents
from tests.rules.live_state import no_live_state_dir  # noqa: F401

from .test_355_the_bids_want_reaches_the_conversation import _his_turn, _Loop, _reply
from .test_367_a_bid_knows_what_caused_it import WHO, _candidate, rig
from .test_context import PROMPTS, stub_tokens
from .test_social_l4 import SESSION

#: The instance's curiosity, as a question of the robot's own.
QUESTION = ("What word did Ryan actually say on the Wingspan night that my record "
            "flattened into \"Wingsman\"?")
ARRIVAL = {"event": rows.OPENING, "kind": rows.OPENING_ARRIVAL, "who": WHO}
AMBIENT = {"event": rows.OPENING, "kind": rows.OPENING_AMBIENT_GATE, "who": None}
SEEN = "takes off headphones and places them on the desk"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    from brain.store import Store

    return Store.open(tmp_path / "hexapod.db")


@pytest.fixture(autouse=True)
def _window_at_default(monkeypatch):
    monkeypatch.delenv(last_bid.WINDOW_ENV, raising=False)


def _curiosity(store) -> tuple[str, float]:
    """A curiosity whose row carries a LABEL (`about`) beside its question, as
    the live rows did ("ryan" beside the Wingspan question)."""
    t = time.time()
    key = residents.arm_curiosity(store, now=t, faculty="brain.mind_loop.inner_life",
                                  kind="loom", arm_id="loom-1a1e2d78b6f",
                                  question=QUESTION, watch_terms=["ryan"],
                                  refractory_s=600.0, about="ryan")
    row = residents._raw(store, key)
    assert row is not None and row.get("question") == QUESTION
    return key, float(row["last_touched_ts"])


# ----------------------------------------------------------- the four acts


def _act_curiosity(store) -> Any:
    key, t0 = _curiosity(store)
    r = rig(store, at=t0)
    decision = r.decide(_candidate(store, key, now=t0), opening=ARRIVAL)
    assert decision is not None and decision["act"] is True, r.task.dropped
    assert r.perform(decision)["performed"] is True
    return r


def _act_wordless(store) -> Any:
    r = rig(store, at=time.time())
    (emotion,) = [c for c in moment_mod.wordless_candidates(AMBIENT, emotion="curious")
                  if c.lowest_rung == rows.RUNG_EMOTION]
    decision = r.decide(emotion, opening=AMBIENT)
    assert decision is not None and decision["act"] is True, r.task.dropped
    assert r.perform(decision)["performed"] is True
    return r


def _act_scene(store) -> Any:
    r = rig(store, at=time.time())
    row = r.answerer.scene_glance({"ledger_id": 6316384, "text": SEEN}, who=WHO)
    assert row is not None and row["delivered"] is True
    return r


def _act_music(store) -> Any:
    r = rig(store, at=time.time())
    row = r.answerer.music_start({"title": "So What", "artist": "Miles Davis"},
                                 who=WHO, ledger_id=5)
    assert row is not None and row["delivered"] is True
    return r


#: The line each emitter's act puts on his turn, whole.
TRUE = " If asked what's up or why, that is your true answer."
EXPECTED: dict[str, str] = {
    "curiosity": ("You looked over at Ryan, flashed your eyes and made a little sound "
                  f"a moment ago because this was on your mind: “{QUESTION}”. It "
                  "happened just as Ryan came into view. You had nothing more to "
                  "tell than that." + TRUE),
    "wordless": ("You flashed your eyes a moment ago because you heard talk in the "
                 "room; there was nothing more behind it." + TRUE),
    "scene": ("You looked over at Ryan a moment ago because of what you had just "
              f"seen: “{SEEN}”. You had nothing more to tell than that." + TRUE),
    "music": ("You flashed your eyes at Ryan a moment ago because a new track had "
              "come on: So What by Miles Davis. You had nothing more to tell than "
              "that." + TRUE),
}
ACTS = {"curiosity": _act_curiosity, "wordless": _act_wordless,
        "scene": _act_scene, "music": _act_music}


def _assembler(store) -> ContextAssembler:
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                           live=LiveBlockSource(store, count_tokens=stub_tokens),
                           history=HistorySource(store))
    asm.align(stub_tokens)
    return asm


def _watch(store) -> last_bid.TakeUpWatch:
    watch = last_bid.TakeUpWatch(store, session_id=SESSION)
    watch.bind_loop(_Loop())
    watch.register()
    return watch


@pytest.mark.parametrize("emitter", sorted(ACTS))
def test_the_act_then_his_whats_up_puts_the_cause_line_on_the_turn(store, emitter):
    """WHAT REDS THIS (pre-556): no `bid_cause` slot; the curiosity's and the
    wordless act's line sat in the Self block saying it had nothing to tell;
    the scene glance and the track start kept no row at all."""
    ACTS[emitter](store)
    _watch(store)
    asm = _assembler(store)
    turn_at = _his_turn(store, "What's up?", run_id="r-556-1")
    built = asm.build("What's up?", now=turn_at, speaker="speaker_1",
                      session_id=SESSION)

    names = [b.name for b in built.slots]
    assert assembly.BID_CAUSE_SLOT in names, names
    slot = built.slots[names.index(assembly.BID_CAUSE_SLOT)]
    assert slot.text == EXPECTED[emitter]
    #: Protected, and the slot just above his words.
    assert slot.protected is True
    assert names[names.index(assembly.BID_CAUSE_SLOT) + 1] == "user"
    tail = built.messages[-1]["content"]
    assert EXPECTED[emitter] in tail
    assert tail.index(EXPECTED[emitter]) < tail.index("What's up?")
    #: Said once: never also in the Self block, and never the old script.
    assert "Just now" not in tail
    assert "you may say exactly that" not in tail
    #: Recorded as the turn carried it.
    assert built.bid_cause is not None and built.bid_cause["text"] == EXPECTED[emitter]
    kept = last_bid.read(store)
    assert built.bid_cause["at"] == kept["ts"] and built.bid_cause["state"] == kept["state"]


@pytest.mark.parametrize("emitter", sorted(ACTS))
def test_the_line_is_absent_on_a_later_turn(store, emitter):
    """Spent once, by 355's take-up at his turn's terminal reply."""
    ACTS[emitter](store)
    watch = _watch(store)
    asm = _assembler(store)
    turn_at = _his_turn(store, "What's up?", run_id="r-556-1")
    first = asm.build("What's up?", now=turn_at, session_id=SESSION)
    assert EXPECTED[emitter] in first.messages[-1]["content"]
    _reply(store, "I was wondering about that.", run_id="r-556-1")
    assert watch.taken_up == 1 and last_bid.read(store)["taken_up"] is True

    _his_turn(store, "oh right", run_id="r-556-2")
    second = asm.build("oh right", now=turn_at + 5.0, session_id=SESSION)
    assert assembly.BID_CAUSE_SLOT not in [b.name for b in second.slots]
    assert EXPECTED[emitter] not in second.messages[-1]["content"]
    assert second.bid_cause is None


def test_an_act_with_no_cause_says_its_honest_plain_cause_never_nothing():
    """`reason` for every shape a want-less act can be kept in: a producer with
    no words gives its true kind, an opening is said as the fact it was, and an
    act with nothing at all recorded behind it says exactly that."""
    base = {"delivered": True, "rung": rows.RUNG_EMOTION, "who": None,
            "state": last_bid.STATE_NONE, "parts": ["emotion"]}

    def said(cause: dict[str, Any]) -> str:
        return last_bid.reason(base | {"cause": cause})

    assert said({"kind": "wordless", "why": "", "opening": rows.OPENING_AMBIENT_GATE}) == (
        "because you heard talk in the room; there was nothing more behind it.")
    assert said({"kind": "rhythm", "why": "", "opening": None}) == (
        "because the room felt out of its usual rhythm. You had nothing more to "
        "tell than that.")
    assert said({"kind": "wordless", "why": "", "opening": None}) == (
        "on an idle impulse, with nothing behind it.")
    for kind in rows.OPENING_KINDS:
        got = said({"kind": "wordless", "why": "", "opening": kind})
        assert got.startswith("because ") and "{" not in got, (kind, got)
    #: The line is never empty for a delivered own act inside the window.
    row = base | {"at": 1000.0, "cause": {"kind": "wordless", "why": "", "opening": None}}
    assert last_bid.line(row, now=1001.0) == (
        "You flashed your eyes a moment ago on an idle impulse, with nothing behind "
        "it." + TRUE)


def test_a_curiosity_is_said_in_its_own_question_not_its_label(store):
    """Step 0: 7 of the 13 curiosity causes read "ryan" or a slug."""
    _act_curiosity(store)
    kept = last_bid.read(store)
    assert kept["cause"]["why"] == "ryan"
    assert kept["words"] == QUESTION
    assert "“ryan”" not in last_bid.line(kept, now=float(kept["at"]) + 2.0)


def test_an_answer_to_his_look_does_not_replace_a_bid_he_has_not_heard(store):
    """Step 0: 2 of 19 own acts his turn followed were replaced by an answer
    glance. Once his turn has taken the bid up, an answer is kept again."""
    r = _act_curiosity(store)
    kept = last_bid.read(store)
    #: Past the per-who cooldown the act set, well inside the window.
    r.advance(rows.ACT_COOLDOWN_S + 60.0)
    assert r.answerer.answer({"event": rows.OPENING, "kind": rows.OPENING_ATTENTIVE,
                              "who": WHO}) is not None
    assert last_bid.read(store) == kept
    _his_turn(store, "What's up?", run_id="r-556-a")
    assert last_bid.take_up_run(store, "r-556-a", session_id=SESSION) is True
    r.advance(rows.ACT_COOLDOWN_S + 60.0)
    assert r.answerer.answer({"event": rows.OPENING, "kind": rows.OPENING_ATTENTIVE,
                              "who": WHO}) is not None
    assert last_bid.read(store)["state"] == last_bid.STATE_ANSWER


def test_the_self_blocks_cap_no_longer_decides_whether_the_line_is_carried(store):
    """Step 0: the line was 93 of the Self block's 130 tokens. A long mood
    line and a full Self block leave the slot whole."""
    _act_curiosity(store)
    store.set("state", "mind.mood", {"json": {
        "mood_line": "Mood: " + " ".join(["very"] * 60) + " focused",
        "stance": {"line": "Stance: " + " ".join(["sparse"] * 40)}}},
        writer="mind.mood")
    asm = _assembler(store)
    turn_at = _his_turn(store, "What's up?", run_id="r-556-cap")
    built = asm.build("What's up?", now=turn_at, session_id=SESSION)
    assert EXPECTED["curiosity"] in built.messages[-1]["content"]


def test_the_turn_request_row_records_the_line_it_carried(store):
    """Through the REAL engine (463's harness): the request row of his turn
    names the line its prompt carried, and the next one records None."""
    from brain.turn.rows import TURN_REQUEST_BID_CAUSE, TURN_REQUEST_WRITES

    from .test_463_what_the_subconscious_notices_reaches_the_reply import (
        SESSION as BENCH,
    )
    from .test_463_what_the_subconscious_notices_reaches_the_reply import (
        engine_for,
        one_reply,
        requests,
    )

    _act_curiosity(store)
    kept = last_bid.read(store)
    watch = last_bid.TakeUpWatch(store, session_id=BENCH)
    watch.bind_loop(_Loop())
    watch.register()
    import asyncio

    engine, _gw = engine_for(store, _assembler(store))
    run_id = asyncio.run(one_reply(engine, "What's up?"))
    (row,) = [r for r in requests(store) if r["run_id"] == run_id]
    assert set(row) == TURN_REQUEST_WRITES
    assert row[TURN_REQUEST_BID_CAUSE] == {"at": kept["ts"], "state": "cause",
                                           "text": EXPECTED["curiosity"]}
    assert last_bid.read(store)["taken_up"] is True
    run_id = asyncio.run(one_reply(engine, "oh right"))
    (row,) = [r for r in requests(store) if r["run_id"] == run_id]
    assert row[TURN_REQUEST_BID_CAUSE] is None


def test_an_inner_life_pass_never_carries_the_line(store):
    _act_curiosity(store)
    asm = _assembler(store)
    built = asm.build("a pass", now=time.time(), session_id=SESSION + "-iv",
                      inner_life=True, system_context="frame")
    assert assembly.BID_CAUSE_SLOT not in [b.name for b in built.slots]
    assert built.bid_cause is None


def test_the_line_is_paid_for_by_widening_the_budget_not_by_the_other_slots(store):
    """506's rule: under a full tail the room and the Self block keep exactly
    what they keep without the line; the line is paid for by its own size."""
    _act_curiosity(store)
    kept = last_bid.read(store)
    asm = _assembler(store)
    long_turn = "What's up? " + " ".join(["and"] * 368)
    at = float(kept["at"])
    with_line = asm.build(long_turn, now=at + 5.0, session_id=SESSION)
    without = asm.build(long_turn, now=at + last_bid.window_s() + 5.0,
                        session_id=SESSION)
    assert assembly.BID_CAUSE_SLOT in [b.name for b in with_line.slots]
    assert assembly.BID_CAUSE_SLOT not in [b.name for b in without.slots]
    assert with_line.truncated, "the tail must be full for this arm to mean anything"

    def kept_text(built, name):
        return next((b.text for b in built.slots if b.name == name), "")

    assert kept_text(with_line, "room") == kept_text(without, "room")
    assert kept_text(with_line, "self") == kept_text(without, "self")
    assert kept_text(with_line, "user") == kept_text(without, "user")
