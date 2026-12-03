"""Brief 750: the follower's note (the design's T1 row, sections 3.1 to 3.5).

`docs/research/the-thread-note-design-2026-12-02.md`. The faults it answers
(section 1): 12-02 18:02Z "What did you say?" answered with the day before's
cucumber exchange, its own open question (oranges) held nowhere. Tier B is
faked: the pass's reply is a fixed note, the embedder 725's subject table.
Each test was seen RED on d49fc9185 (no `brain.social.thread_note`, no
`thread` slot, no `thread` in the judgement's schema).
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import PROMPTS
from tests.rules.test_725_a_question_he_has_answered_is_closed import _question, _vector

SESSION = "reachy"
WRITER = "test.750"
THREAD_SLOT = "thread"
ORANGE = "What is an orange to you, really?"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-750.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _thaw():
    from brain.social import thread_note

    thread_note._FROZEN.clear()
    yield
    thread_note._FROZEN.clear()


def _turn(store, role: str, text: str, *, source: str | None = "voice",
          run: str = "", speaker: str = "speaker_1") -> int:
    row: dict[str, Any] = {"session_id": SESSION, "role": role, "text": text,
                           "run_id": run or None}
    if role == "user":
        row.update(source=source, speaker=speaker)
    else:
        row.update(speech_outcome="spoken")
    return int(store.append("turns", row, writer=WRITER))


class Gateway:
    """Tier B faked: `note(req)` is the pass's `thread`; the judgement answers
    nothing. Every request is kept."""

    def __init__(self, note) -> None:
        self.note = note
        self.requests: list[Any] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        if req.schema_name == "thread_note":
            return self.note(req)
        reply: dict[str, Any] = {"answered": [], "settled": [], "statements": [],
                                 "denied": []}
        if "thread" in req.schema.get("properties", {}):
            reply["thread"] = self.note(req)
        return reply

    async def embed(self, texts, **_kw) -> list[list[float]]:
        return [_vector(t) for t in texts]


def _follower(store, gw):
    from brain.social.thread_note import Follower

    return Follower(store, gw, hold=lambda: None, now=time.time, session_id=SESSION)


def _assembler(store) -> ContextAssembler:
    return ContextAssembler(PROMPTS, count_tokens=lambda t: len(t.split()),
                            live=LiveBlockSource(store), history=HistorySource(store))


def _slot(ctx, name: str = THREAD_SLOT) -> str:
    return next((b.text for b in ctx.slots if b.name == name), "")


def _asked_note(cite: int):
    return lambda _req: {"on": "oranges", "open": [
        {"kind": "asked", "cite": cite, "what": ORANGE}],
        "speakers": ["speaker_1"], "to_me": "yes", "role": "in"}


# ---- "What did you say?" holds its own question ---------------------------

def test_what_did_you_say_after_its_unanswered_question_is_built_with_the_question(store):
    """12-02 18:02Z: its question about oranges went unanswered; his "What did
    you say?" is built with the note holding that question, when it was asked,
    just above his words. RED before 750: no thread slot."""
    _turn(store, "user", "I'm back.", run="r1")
    asked = _turn(store, "assistant", f"Welcome back. {ORANGE}", run="r1")
    asyncio.run(_follower(store, Gateway(_asked_note(asked))).write(SESSION))
    _turn(store, "user", "What did you say?", run="r2")

    ctx = _assembler(store).build("What did you say?", session_id=SESSION)

    names = list(ctx.slot_names)
    assert THREAD_SLOT in names, names
    assert names.index(THREAD_SLOT) < names.index("user"), names
    note = _slot(ctx)
    assert ORANGE in note and "I asked him" in note and "not answered" in note, note
    assert "just now" in note, note
    from brain.context.blocks import approx_tokens

    assert approx_tokens(note) <= 60, note


# ---- no cite, no item -------------------------------------------------------

def test_an_open_item_with_no_cite_or_a_cite_it_was_not_shown_is_dropped(store):
    his = _turn(store, "user", "I'll tell you about the dentist later.", run="r1")
    asked = _turn(store, "assistant", f"Sure. {ORANGE}", run="r1")

    def note(_req):
        return {"on": "the dentist", "open": [
            {"kind": "asked", "what": "a question with no cite"},
            {"kind": "asked", "cite": asked + 500, "what": "a turn never shown"},
            {"kind": "asked", "cite": his, "what": "his turn is not its question"},
            {"kind": "owed_by_him", "cite": his, "what": "the dentist"}],
            "speakers": ["speaker_1"], "to_me": "yes", "role": "in"}

    written = asyncio.run(_follower(store, Gateway(note)).write(SESSION))
    assert written is not None
    assert [(i["kind"], i["cite"]) for i in written["open"]] == [("owed_by_him", his)]
    from brain.social import thread_note

    assert thread_note.read(store)["open"] == written["open"]


# ---- the same text for a speculation and its commit -----------------------

def test_the_note_is_frozen_at_his_onset_for_the_speculation_and_its_commit(store):
    """A note that lands between his pause and his commit (the previous
    exchange's judgement asked again) does not change his reply's text."""
    from brain.social import thread_note

    _turn(store, "user", "I'm back.", run="r1")
    asked = _turn(store, "assistant", f"Welcome back. {ORANGE}", run="r1")
    follower = _follower(store, Gateway(_asked_note(asked)))
    asyncio.run(follower.write(SESSION))
    follower.on_onset()  # his onset

    live = LiveBlockSource(store)
    at_pause = live.take_ahead(SESSION, user_text="What did", pending="What did").thread
    later = {**thread_note.read(store), "on": "cucumbers", "open": []}
    thread_note.write(store, later)
    at_commit = live.take_ahead(SESSION, user_text="What did you say?",
                                pending="What did you say?").thread

    assert at_pause and at_pause == at_commit, (at_pause, at_commit)
    assert ORANGE in at_commit
    follower.exchange_done(SESSION)  # his reply is done: the freeze is spent
    assert "cucumbers" in live.take_ahead(SESSION).thread


# ---- the talk's end drops it ----------------------------------------------

def test_the_talks_end_drops_the_note(store):
    from brain.social import own_line, thread_note

    _turn(store, "user", "I'm back.", run="r1")
    asked = _turn(store, "assistant", f"Welcome back. {ORANGE}", run="r1")
    follower = _follower(store, Gateway(_asked_note(asked)))
    note = asyncio.run(follower.write(SESSION))
    assert thread_note.block(store, SESSION)
    end = note["at"] + 1.0
    import datetime as dt

    time.sleep(0.01)  # the edge's row is stamped after the note, as live

    store.append("ledger", {"source": own_line.ENDED_SOURCE, "json": {
        "event": own_line.ENDED_EVENT, "trigger": own_line.ENDED_TRIGGER,
        "at": dt.datetime.fromtimestamp(end, dt.UTC).isoformat()}}, writer=WRITER)

    assert thread_note.block(store, SESSION) == ""
    assert thread_note.read(store) is None, "the row is dropped"
    _turn(store, "user", "Hello again.", run="r2")
    fold = follower.prepare(SESSION)
    assert fold is None or fold.previous is None


# ---- an overheard utterance updates it, never as told ---------------------

def test_an_overheard_utterance_updates_the_note_and_is_never_worded_as_told(store):
    from brain.social import thread_note

    _turn(store, "user", "I'm back.", run="r1")
    asked = _turn(store, "assistant", f"Welcome back. {ORANGE}", run="r1")
    follower = _follower(store, Gateway(_asked_note(asked)))
    asyncio.run(follower.write(SESSION))
    heard = _turn(store, "user", "Yeah I'll call the dentist back on Friday.",
                  source="overheard", speaker="speaker_1")

    def overheard_note(req):
        assert "(not to the robot)" in req.messages[-1]["content"]
        return {"on": "the dentist on Friday", "open": [
            {"kind": "owed_by_him", "cite": heard, "what": "calling the dentist"}],
            "speakers": ["speaker_1"], "to_me": "yes", "role": "beside"}

    follower.gateway = Gateway(overheard_note)

    async def run() -> None:
        assert follower.overheard(session_id=SESSION, turn_id=heard)
        await follower.task

    asyncio.run(run())
    note = thread_note.read(store)
    assert note["on"] == "the dentist on Friday" and note["upto"] == heard
    assert note["to_me"] == "no", "an overheard line is never to the robot"
    text = thread_note.block(store, SESSION)
    assert "Overheard, not said to me" in text, text
    for told in ("told", "he said", "asked me", "On: the dentist"):
        assert told not in text, (told, text)


# ---- one call, not two ------------------------------------------------------

def _judge(store, gw):
    from brain.mind_loop.curiosity_answers import AnswerJudge

    judge = AnswerJudge(store, gw, hold=lambda: None, now=time.time, session_id=SESSION)
    judge.follower = _follower(store, gw)
    return judge


def _exchange(store, judge, heard: str, said: str, run: str):
    from brain.mind_loop.curiosity_answers import PASS_EXCHANGE, Exchange

    turn_id = _turn(store, "user", heard, run=run)
    _turn(store, "assistant", said, run=run)
    return asyncio.run(judge.judge(Exchange(heard=heard, said=said, who="Ryan", run_id=run,
                                            session_id=SESSION, turn_id=turn_id),
                                   pass_name=PASS_EXCHANGE))


def test_the_note_rides_the_after_exchange_judgement_where_it_runs(store):
    from brain.social import thread_note

    _question(store, "What are you doing with that mic?")
    asked = _turn(store, "assistant", "What are you doing with that mic?", run="r0")
    gw = Gateway(_asked_note(asked))
    _exchange(store, _judge(store, gw), "Karaoke.", "Nice, karaoke!", "r1")
    assert len(gw.requests) == 1, [r.schema_name for r in gw.requests]
    assert gw.requests[0].schema_name == "curiosity_answer"
    assert "thread" in gw.requests[0].schema["required"]
    assert thread_note.read(store)["by"] == thread_note.BY_JUDGEMENT


def test_where_no_judgement_runs_the_followers_own_call_writes_it(store):
    from brain.social import thread_note

    asked = _turn(store, "assistant", f"Hi. {ORANGE}", run="r0")
    gw = Gateway(_asked_note(asked))
    _exchange(store, _judge(store, gw), "Hmm.", "Take your time.", "r1")
    assert [r.schema_name for r in gw.requests] == ["thread_note"]
    assert thread_note.read(store)["by"] == thread_note.BY_FOLLOWER
