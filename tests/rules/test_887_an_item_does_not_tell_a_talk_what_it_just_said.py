"""BRIEF 887: an agenda item does not tell a talk what the talk just said.

12-08 01:56-02:03Z (design 3.4; decision 331 answer 8). (a) An item whose
only grounds are turns of the talk in progress is not submitted while that
talk is open; (b) an item whose point the robot's own reply has met closes
then, not at the end of its 300 s, and a teaser it voiced closes on his
answer by 879's asked-aloud rule; (c) an item whose line points at a thing
it holds carries that thing with its grounds or is not submitted. Each test
reads red on 2a2d7f4a9 but the control (`test_an_item_from_an_earlier_talk_
with_new_grounds_is_still_told`), which guards that nothing more is held.

The day is the store's own clock: every time is derived from the turns the
test seeds (`store.append` stamps them now).
"""

from __future__ import annotations

import asyncio
import math
import time
from typing import Any

import pytest
from brain.store import Store
from mind.common import epoch

from mind import agenda, attention, curiosity, talk_items

from .test_638_an_answer_he_gives_resolves_it import stated
from .test_725_a_question_he_has_answered_is_closed import _numbered

SESSION = "reachy"
WRITER = "test.887"
RYAN = "id:Ryan"
MOMENT = agenda.MOMENT_PAUSE_AFTER_SPEECH


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _turn(store, role: str, text: str, *, run_id: str = "", outcome: str | None = "spoken",
          source: str | None = "voice") -> tuple[int, float]:
    payload: dict[str, Any] = {"session_id": SESSION, "role": role, "text": text,
                               "run_id": run_id or f"r-{role}-{time.monotonic_ns()}",
                               "speaker": "Ryan" if role == "user" else None}
    if role == "user" and source:
        payload["source"] = source
    if role == "assistant" and outcome:
        payload["speech_outcome"] = outcome
    ident = int(store.append("turns", payload, writer=WRITER))
    row = store.query("turns", where={"id": ident}, limit=1)[0]
    return ident, float(epoch(row["ts"]))


def _ended(store, at: float) -> None:
    """509's edge: the talk before `at` ended."""
    store.append("ledger", {"source": talk_items.ENDED_SOURCE, "json": {
        "event": talk_items.ENDED_EVENT, "trigger": talk_items.ENDED_TRIGGER,
        "at": round(at, 3)}}, writer=WRITER)


def _connect(store, thought: str, *, event: Any, met: Any, at: float,
             knows: list[dict[str, Any]] | None = None) -> str:
    item = attention.connect_item(thought, strength=7, event_row=event, met_row=met,
                                  target=RYAN, name=thought)
    ref, created = agenda.offer(store, item, now=at)
    assert ref and created
    if knows:
        state = agenda.load(store, now=at)
        rows = []
        for got in state["items"]:
            row = dict(got)
            if row["id"] == item.ident():
                row["knows"] = knows
            rows.append(row)
        state["items"] = rows
        assert agenda.save(store, state)
    return item.ident()


def _due(store, now: float) -> list[str]:
    state = agenda.load(store, now=now)
    return [r["id"] for r in agenda.due(state, now=now, moment=MOMENT, present=[RYAN])]


def _refusal(store, ident: str, now: float) -> str:
    state = agenda.load(store, now=now)
    row = next(r for r in state["items"] if r["id"] == ident)
    return agenda.due_refusal(state, row, now=now, moment=MOMENT, present=[RYAN])


# ---- (a) the talk in progress ---------------------------------------------

def test_the_three_connect_items_are_not_submitted_inside_the_talk_they_came_from(store):
    """01:57:20, 01:58:29, 01:59:20 (12-08): three connects on his turns in
    this talk against goal #128 (`g5a6e`), each due inside its 300 s and
    each raised. The talk began after 509's last edge; no edge since. RED
    before 887: all three were due."""
    from brain.social import own_line

    assert (talk_items.ENDED_SOURCE, talk_items.ENDED_EVENT, talk_items.ENDED_TRIGGER,
            talk_items.ENDED_SCAN) == (own_line.ENDED_SOURCE, own_line.ENDED_EVENT,
                                       own_line.ENDED_TRIGGER, own_line.ENDED_SCAN)
    t1, at = _turn(store, "user", "No, I said Owlbot.")
    _ended(store, at - 600.0)
    t2, _ = _turn(store, "user", "What is it?")
    t3, _ = _turn(store, "user", "Yeah.")
    made = [_connect(store, "he corrects me on the name while eating cereal",
                     event=f"t{t1}", met="g5a6e", at=at + 5.0),
            _connect(store, "he asks what it is, waiting for the name",
                     event=f"t{t2}", met="g5a6e", at=at + 6.0),
            _connect(store, "he asks what's up after I started a sentence",
                     event=f"t{t3}", met="g5a6e", at=at + 7.0)]
    due = _due(store, at + 30.0)
    assert not set(made) & set(due), due
    for ident in made:
        assert _refusal(store, ident, at + 30.0) == talk_items.DUE_IN_TALK


def test_two_items_on_one_subject_only_the_one_grounded_in_a_found_row_is_submitted(store):
    """One subject, two items: one grounded in this talk's turn alone, one in
    a found row (and the same turn). Only the second goes to the decider.
    RED before 887: both were due."""
    turn, at = _turn(store, "user", "Have you come up with anything that's totally new?")
    _ended(store, at - 600.0)
    talk_only = _connect(store, "he wants a new name from me", event=f"t{turn}",
                         met="g5a6e", at=at + 3.0)
    found = _connect(store, "a new name for him: Runa, Old Norse for a secret",
                     event="9000001", met=f"t{turn}", at=at + 4.0, knows=[{
                         "standing": "found", "text": "Runa: Old Norse, a rune, a secret "
                         "or a whisper", "at": at - 3600.0, "ref": "ledger:9000001"}])
    due = _due(store, at + 30.0)
    assert found in due and talk_only not in due, due


def test_an_item_from_an_earlier_talk_with_new_grounds_is_still_told(store):
    """The control (never red: it guards that (a) holds back nothing more): an
    item resting on a turn of an EARLIER talk, with a found row beside it, is
    told in this one."""
    earlier, at = _turn(store, "user", "Do you carry a lot of secrets?")
    _ended(store, at + 60.0)
    ident = _connect(store, "he asked about secrets; Runa means one",
                     event="9000002", met=f"t{earlier}", at=at + 70.0, knows=[{
                         "standing": "found", "text": "Runa: a secret or a whisper",
                         "at": at, "ref": "ledger:9000002"}])
    assert ident in _due(store, at + 120.0)


# ---- (b) met, and closed then ----------------------------------------------

def test_an_item_fulfilled_at_015853_is_not_told_at_020113(store):
    """"he asks what it is, waiting for the name" (made 01:58:29 from his
    "What is it?") was met by the robot's replies, the last "Okay, out with
    it: Enya-B." (01:58:53); 02:01:13 its shelf still ran (to 02:03:29) and
    it drove "Hey -- got a second?". Here a talk edge falls between, so (a)
    alone would let it through. RED before 887: it was due at 02:01:13."""
    asked, at = _turn(store, "user", "What is it?")
    _ended(store, at - 600.0)
    _turn(store, "assistant", "The name. I've been chewing on it all day.")
    _turn(store, "user", "You're killing me with the anticipation.")
    _turn(store, "assistant", "Okay, out with it: Enya-B.")
    ident = _connect(store, "he asks what it is, waiting for the name",
                     event=f"t{asked}", met="g5a6e", at=at + 6.0)
    _ended(store, at + 100.0)
    assert ident not in _due(store, at + 170.0)
    state = agenda.load(store, now=at + 171.0)
    assert ident not in [r["id"] for r in state["items"]], "closed, not kept to its shelf"
    rows = store.query("ledger", where={"source": "social",
                                        "event": talk_items.EVENT_FULFILLED})
    assert rows and str(rows[0]["json"]["by"]).startswith("turn:")


# ---- (b) the teaser, by 879's asked-aloud rule -------------------------------

TEASER = "I've got a name I like. Want to hear it?"


def _vector(text: str) -> list[float]:
    low = str(text).lower()
    vec = [0.0] * 384
    vec[0 if ("name i like" in low or "one i actually like" in low) else 383] = 1.0
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec]


class Gateway:
    """Tier B and the embedder, faked: the judgement answers the questions
    shown as asked him aloud, and nothing else."""

    def __init__(self) -> None:
        self.requests: list[Any] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        from brain.mind_loop.curiosity_answers import ASKED_ALOUD

        self.requests.append(req)
        return stated(req, {"answered": [n for n, text, q in _numbered(req)
                                         if q and ASKED_ALOUD in text], "settled": []})

    async def embed(self, texts, **_kw) -> list[list[float]]:
        return [_vector(t) for t in texts]


def test_the_teaser_closes_on_his_yeah_and_is_not_asked_again(store):
    """12-06 21:38Z the teaser was noted; 12-08 01:58:40 and 02:01:22 the robot
    told it again as "I've been sitting on it all day and I've got one I
    actually like." -- a line with no question and no frame, so it was booked
    to nothing, his answer closed nothing, and the teaser stayed open. RED
    before 887."""
    from brain.mind_loop.curiosity_answers import PASS_EXCHANGE, AnswerJudge, Exchange

    key = "curiosity.i-ve-got-a-name-i-like-want-to-hear-it"
    store.set("state", key, {"json": {
        "question": TEASER, "status": "open", "kind": "question", "salience": 0.99,
        "first_seen": "2026-12-06T21:38:42.118Z", "last_touched_ts": time.time(),
        "origin": "live"}}, writer=WRITER)
    item = agenda.Item(subject=key, origin="curiosity", target=RYAN,
                       best_moment=agenda.MOMENT_ANY, why="curiosity", store_key=key,
                       family=key)
    _line, at = _turn(store, "assistant",
                      "I've been sitting on it all day and I've got one I actually like.",
                      run_id="r-line")
    agenda.offer(store, item, now=at)
    heard, _ = _turn(store, "user", "Yeah.", run_id="r-his")
    _turn(store, "assistant", "Okay, out with it: Enya-B.", run_id="r-his")
    judge = AnswerJudge(store, Gateway(), hold=lambda: None, now=time.time,
                        session_id=SESSION)
    asyncio.run(judge.judge(Exchange(heard="Yeah.", said="Okay, out with it: Enya-B.",
                                     who="Ryan", run_id="r-his", session_id=SESSION,
                                     turn_id=heard), pass_name=PASS_EXCHANGE))
    row = store.get("state", key)["json"]
    assert not curiosity.is_open(row), row
    assert item.ident() not in _due(store, at + 30.0)


# ---- (c) what it points at -------------------------------------------------

def test_an_item_pointing_at_the_name_it_holds_without_carrying_it_is_not_submitted(store):
    """02:01:59 "he agrees to hear the name I've been saving": its only ground
    is his "Yeah."; the name is in no ground. Here from an earlier talk, so
    (a) does not hold it. RED before 887: it was due."""
    yeah, at = _turn(store, "user", "Yeah.")
    _ended(store, at + 60.0)
    ident = _connect(store, "he agrees to hear the name I've been saving",
                     event="9000003", met=f"t{yeah}", at=at + 70.0)
    assert ident not in _due(store, at + 120.0)
    assert _refusal(store, ident, at + 120.0) == talk_items.DUE_UNCARRIED
