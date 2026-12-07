"""Brief 879: a line resting on something overheard knows it; his word
outranks what the robot inferred (decision 339, personality.md sections 4, 5).

The instance (gx10-1, read 12-07 18:1xZ): turns 54368-54370 (12-06 03:35Z),
"You want me to write the three? Mm-hmm. They were still gonna go down.",
source=voice, speaker null, n_present 0 -- said to someone out of frame (his
word, the amendment) -- resolved the Aeonglass question, grounded
preoccupation 1a24a609230 and reverie 1a2496ba9ff. 56001 told the
preoccupation back to him; 56002 "I didn't say that."; 56003's
note_curiosity(about_my_hearing) got "he already answered this: You want me
to write the three? ..." from the Aeonglass row's stored ANSWER.

Every turn and row here is seeded with the store's own stamp; no day is
derived, so no date literal and no clock arm is needed.
"""

from __future__ import annotations

import asyncio
import dataclasses
import importlib.util
import json
import pathlib
import time
from typing import Any

import pytest
from brain.store import Store

from mind import curiosity
from tests.rules.live_state import no_live_state_dir  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[2]
SESSION = "reachy"
WRITER = "test.879"
AEON = "curiosity.did-you-actually-put-the-aeonglass-down-tonight"
AEON_Q = "Did you actually put the Aeonglass down tonight?"
OVERHEARD_WORDS = "You want me to write the three? Mm-hmm. They were still gonna go down."
PREOC = "curiosity.preoccupation-po-1a24a609230"
REVERIE = "curiosity.reverie-1a2496ba9ff"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-879.db") as handle:
        yield handle


def turn(store: Any, text: str, *, source: str | None = "voice", run: str = "",
         role: str = "user", speaker: str | None = None) -> int:
    row: dict[str, Any] = {"session_id": SESSION, "role": role, "text": text,
                           "run_id": run or None}
    if source is not None:
        row["source"] = source
    if speaker is not None:
        row["speaker"] = speaker
    return int(store.append("turns", row, writer=WRITER))


def seed(store: Any, key: str, **row: Any) -> None:
    store.set("state", key, {"json": {"kind": "question", **row}}, writer=WRITER)


def state(store: Any, key: str) -> dict[str, Any]:
    got = store.get("state", key)
    return dict(got["json"]) if got else {}


def aeon_resolved(store: Any, tid: int) -> None:
    seed(store, AEON, question=AEON_Q, status="resolved", answer=OVERHEARD_WORDS,
         resolve_via="asked", resolved_source=f"turn:{tid}",
         resolved_why=f"he answered it in turn {tid}", resolved_at="2026-12-06T03:37:03.726Z")


# ------------------------------------------------------------------ (a)


def _note(store: Any, args: dict[str, Any], run: str | None) -> dict[str, Any]:
    from brain.tools import ToolContext
    from brain.tools import memory as memory_tool
    from brain.tools.config import ToolsConfig
    from brain.tools.registry import ToolRegistry

    reg = ToolRegistry([*memory_tool.build(dataclasses.replace(ToolsConfig.from_env({})))])
    res = asyncio.run(reg.execute("note_curiosity", json.dumps(args),
                                  ToolContext(store=store, session_id=SESSION, run_id=run)))
    return res.result


def test_the_56003_hearing_note_returns_no_stored_answer(store):
    tid = turn(store, OVERHEARD_WORDS)
    aeon_resolved(store, tid)
    turn(store, "I didn't say that.", run="r56002", speaker="speaker_1")
    # covered by the stored ANSWER's words before 879, as 56003's was
    got = _note(store, {"question": "What are the three things you were still gonna "
                                    "write down?",
                        "about_my_hearing": True, "why": "he said he didn't say that"},
                "r56002")
    assert got.get("status") != "answered", got
    assert "he already answered" not in json.dumps(got), got
    assert OVERHEARD_WORDS not in json.dumps(got), got


def test_a_question_sharing_words_only_with_an_old_answer_is_not_covered(store):
    tid = turn(store, OVERHEARD_WORDS)
    aeon_resolved(store, tid)
    new = "What are the three things you were still gonna write down?"
    assert not curiosity.covers(state(store, AEON), new)
    assert curiosity.answered(store, new) == ""


def test_a_question_sharing_its_words_with_an_old_question_still_is(store):
    tid = turn(store, OVERHEARD_WORDS)
    aeon_resolved(store, tid)
    again = "Did you put the Aeonglass down tonight?"
    assert curiosity.answered(store, again) == AEON
    got = _note(store, {"question": again}, None)
    assert got["status"] == "answered" and got["key"] == AEON
    assert AEON_Q in got["note"], "the note names the stored question it covers"


# ------------------------------------------------------------------ (b)


def _pool(*rows: tuple[str, str]) -> list[tuple[str, dict[str, Any], float]]:
    return [(k, {"question": q, "status": "open"}, 1.0) for k, q in rows]


def test_a_following_turn_of_his_that_does_not_bear_on_the_question_does_not_resolve_it():
    from brain.mind_loop import curiosity_answers as ca

    pool = _pool((AEON, AEON_Q))
    # the judgement picked it, as it did live, with no statement on THAT question
    for statements in ({}, {0: "he wants me to write the three"}):
        picked, refused, _kept = ca.hold_to_statement(OVERHEARD_WORDS, pool, 1, ([0], []),
                                                      statements)
        assert picked == ([], []), statements
        assert refused and refused[0]["key"] == AEON
    # and his turn that does bear on it, quoted, does
    his = "Yeah, I put the Aeonglass down at ten."
    picked, refused, kept = ca.hold_to_statement(
        his, pool, 1, ([0], []), {0: "the Aeonglass: yeah, he put it down at ten"})
    assert picked == ([0], []) and not refused and AEON in kept


def test_two_questions_asked_close_together_are_each_resolved_only_by_their_answer():
    from brain.mind_loop import curiosity_answers as ca

    where, wrote = "curiosity.where-is-the-aeonglass", "curiosity.did-you-write-three-down"
    pool = _pool((where, "Where is the Aeonglass now?"),
                 (wrote, "Did you write the three things down?"))
    first = "The Aeonglass is on the shelf."
    picked, refused, _ = ca.hold_to_statement(
        first, pool, 2, ([0, 1], []),
        {0: "the Aeonglass: on the shelf", 1: "the three things: the Aeonglass is on the shelf"})
    assert picked == ([0], []), "his first turn answers only where it is"
    assert [r["key"] for r in refused] == [wrote]
    second = "Yes, I wrote all three down."
    picked, refused, _ = ca.hold_to_statement(
        second, pool, 2, ([1], []), {1: "wrote the three things down: yes, all three"})
    assert picked == ([1], []) and not refused


def test_a_turn_marked_overheard_resolves_nothing(store):
    from brain.mind_loop import curiosity_answers as ca

    from mind import turn_marks

    seed(store, AEON, question=AEON_Q, status="open")
    turn(store, AEON_Q, source=None, role="assistant", run="r-before")
    tid = turn(store, "Yes, I put the Aeonglass down.", run="r-his")
    turn_marks.mark(store, tid, mark=turn_marks.MARK_OVERHEARD, why="his word", by="test")
    assert ca.his_turn(store, "r-his") is None
    judge = ca.AnswerJudge(store, None, hold=lambda: None, now=time.time, session_id=SESSION)
    ex = ca.Exchange(heard="Yes, I put the Aeonglass down.", said="", who="", run_id="r-his",
                     session_id=SESSION, turn_id=tid, asked=AEON_Q)
    row = judge.apply(ex, tid, ex.heard, _pool((AEON, AEON_Q)),
                      {"answered": [1], "settled": [], "denied": [],
                       "statements": [{"number": 1, "statement":
                                       "the Aeonglass: yes, he put it down"}]}, nvoiced=1)
    assert row["closed"] == [] and curiosity.is_open(state(store, AEON))


def test_beats_that_carry_the_overheard_mark_form_no_item_without_carrying_it(store):
    from mind import residents

    room = turn(store, "Three more plates to print for the shuffler.", source="overheard")
    his = turn(store, "I'm printing plates for the card shuffler.")
    now = time.time()
    key = residents.arm_curiosity(store, now=now, faculty="reverie", kind="arm",
                                  arm_id="reverie-879a", question="What are the plates for?",
                                  watch_terms=["plates"], refractory_s=60.0,
                                  beat_ids=[f"t{room}", f"t{his}"])
    assert state(store, key)[residents.OVERHEARD_BEATS_FIELD] == [f"t{room}"]
    # an unmarked beat with no speaker forms an item as today, unmarked
    key = residents.arm_curiosity(store, now=now, faculty="reverie", kind="arm",
                                  arm_id="reverie-879b", question="What is the shuffler for?",
                                  watch_terms=["shuffler"], refractory_s=60.0,
                                  beat_ids=[f"t{his}"])
    got = state(store, key)
    assert got["status"] == "open" and residents.OVERHEARD_BEATS_FIELD not in got


def test_the_residents_prompt_shows_what_is_known_of_each_beat(store):
    from mind import residents, turn_marks

    tid = turn(store, OVERHEARD_WORDS)
    mine = turn(store, "I'm going to put it down now.", speaker="speaker_1")
    for t, n in ((tid, 0), (mine, 1)):
        store.append("ledger", {"source": "gateway", "json": {
            "event": "turn_admitted", "turn_id": t, "n_present": n}}, writer=WRITER)
    turn_marks.mark(store, tid, mark=turn_marks.MARK_OVERHEARD, why="his word", by="test")
    text = residents.render_beats([residents.resolve(store, f"t{tid}"),
                                   residents.resolve(store, f"t{mine}")])
    first, second = text.splitlines()
    for words in (residents.BEAT_OVERHEARD, residents.BEAT_VOICE_UNMATCHED,
                  residents.BEAT_NOBODY_IN_VIEW):
        assert words in first, first
    assert residents.BEAT_VOICE_MATCHED in second and residents.BEAT_SOMEONE_IN_VIEW in second
    assert residents.BEAT_OVERHEARD not in second


# ------------------------------------------------------------ the denial


def test_his_denial_withdraws_the_item_and_leaves_every_grounds_turn_unmarked(store):
    """Planning's ruling (1): the item is withdrawn by a row naming his turn;
    no grounds turn is marked not his (only a row on his stated word marks
    one), and an item resting on the same turns stays as it was."""
    from brain.social import own_line

    from mind import turn_marks

    a, b, c = (turn(store, w) for w in ("You want me to write the three?", "Mm-hmm.",
                                        "They were still gonna go down."))
    seed(store, PREOC, question="What are the three things you were going to write down?",
         status="open", origin="preoccupation", beat_ids=[f"t{a}", f"t{b}", f"t{c}"])
    seed(store, REVERIE, question="Shall I take two and you take one?", status="open",
         origin="reverie", beat_ids=[f"t{a}", f"t{c}"])
    other = "curiosity.preoccupation-po-879-other"
    seed(store, other, question="Which three things go down first?", status="open",
         origin="preoccupation", beat_ids=[f"t{a}", f"t{c}"])
    for words, run, key in (("I didn't say that.", "r56002", PREOC),
                            ("Not interested.", "r56004", other)):
        told = turn(store, "Hey, you said three things were still going to get written "
                    "down.", source=None, role="assistant", run=f"{run}-line")
        denial = turn(store, words, run=run, speaker="speaker_1")
        row = {"said": "Hey, you said three things were still going to get written down. "
                       "What were they?", "turn_id": told, "curiosity": key,
               "origin": "agenda", "agenda_ref": "", "session_id": SESSION}
        store.set("state", own_line.STATE_KEY, {"json": row}, writer=WRITER)
        first = store.query("turns", where={"id": denial})[0]
        own_line._not_taken_up(store, dict(row), first, outcome=own_line.OUTCOME_DENIED,
                               run_id=run, by="words")
        got = state(store, key)
        assert got.get("retracted_by") and not curiosity.is_open(got), words
        led = [r["json"] for r in store.query("ledger", where={"source": "memory"})
               if r["json"].get("event") == turn_marks.EVENT_WITHDRAWN
               and r["json"].get("key") == key]
        assert [r["by"] for r in led] == [f"turn:{denial}"], words
        assert turn_marks.marks(store, (a, b, c, denial)) == {}, "no turn marked"
    assert curiosity.is_open(state(store, REVERIE)), "the reverie is not touched"
    assert store.query("turns", where={"id": a}), "nothing deleted"


# ------------------------------------------------------------ the data


def _tool():
    path = ROOT / "tools" / "catch_up_879_overheard_turns.py"
    spec = importlib.util.spec_from_file_location("catch_up_879", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_catch_up_marks_withdraws_and_unanswers_by_rows(store, tmp_path, capsys):
    from mind import turn_marks

    mod = _tool()
    # the live ids are the store's to write: the three turns are seeded and
    # the tool is pointed at their ids, as it is pointed at 54368-54370 live
    assert mod.TURNS == (54368, 54369, 54370)
    ids = tuple(turn(store, w) for w in ("You want me to write the three?", "Mm-hmm.",
                                          "They were still gonna go down."))
    mod.TURNS = ids
    a, b, c = (f"t{i}" for i in ids)
    aeon_resolved(store, ids[2])
    seed(store, PREOC, question="What are the three things you were going to write down?",
         status="resolved", origin="preoccupation", beat_ids=[a, b, c])
    seed(store, REVERIE, question="Shall I take two and you take one?", status="open",
         origin="reverie", beat_ids=[a, c])
    seed(store, "curiosity.loom-other", question="Is the shelf full?", status="open",
         beat_ids=[c, "m12"])
    store.set("state", "fact.ryan.told.aeon", {"json": {
        "who": "ryan", "fact": f'Asked "{AEON_Q}", he said: "{OVERHEARD_WORDS}"',
        "told_in": f"turn:{ids[2]}", "question": AEON_Q, "curiosity": AEON}}, writer=WRITER)
    before = store.query("ledger", order="id desc", limit=1)
    plan = mod.plan(store, now=time.time())
    assert [m["state"] for m in plan["marks"]] == [turn_marks.key_of(t) for t in mod.TURNS]
    assert [w["state"] for w in plan["withdraw"]] == [PREOC, REVERIE]
    assert [u["state"] for u in plan["unanswer"]] == [AEON]
    assert [f["state"] for f in plan["facts"]] == ["fact.ryan.told.aeon"]
    assert [s["state"] for s in plan["seen"]] == ["curiosity.loom-other"]
    assert store.query("ledger", order="id desc", limit=1) == before, "the plan wrote nothing"

    done = mod.apply(store, now=time.time())
    assert done["marks"] and done["withdraw"] == [PREOC, REVERIE]
    assert turn_marks.marks(store, mod.TURNS) == {t: turn_marks.MARK_OVERHEARD
                                                  for t in mod.TURNS}
    aeon = state(store, AEON)
    assert aeon["answer"] == "" and aeon["answer_was"] == OVERHEARD_WORDS
    assert not curiosity.answered_by_him(aeon) and "resolved_source" not in aeon
    assert state(store, "fact.ryan.told.aeon")["status"] == "retracted"
    assert curiosity.is_open(state(store, "curiosity.loom-other"))
    assert all(state(store, k).get("retracted_by") for k in (PREOC, REVERIE))
    again = mod.plan(store, now=time.time())
    assert not (again["marks"] or again["withdraw"] or again["unanswer"] or again["facts"])
