"""Brief 440: a question he answers closes.

438's finding 2: in 565 curiosities ever, "asked Ryan" closed 2, both by the
nightly pass reading the day's digest. A raise of a curiosity by its key that
he answered within the minute left the row open, and the inner life's RESOLVE
took any sentence as its source.

Every instant here is derived from the row the test seeded: `turns.ts` is
stamped by the store, so a raise is placed before the clock and the turn's own
stamp is read back; no date literal.
"""

from __future__ import annotations

import json
import logging
import time

import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop import route_effects
from brain.social import perform
from brain.store import Store
from mind.common import epoch

from mind import agenda, cooling, curiosity

SESSION = "reachy"
QUESTION = "What is he recording into it, and does he want anyone to know?"
ANSWER = "The microphone's there for work meetings."
#: BRIEF 879 (b): a turn-sourced RESOLVE carries the statement quoting his answer.
STATED = " | what he is recording: the microphone's there for work meetings"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _question(store, *, at: float) -> str:
    key = route_effects.note_curiosity(store, QUESTION, now=at, why="inner_life idea",
                                       rests_on="guess")
    assert key is not None
    return key


def _raw(store, key):
    return store.get("state", key)["json"]


def _his_turn(store, text: str = ANSWER) -> dict:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": "voice", "text": text}, writer="test")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _raise(store, key: str, *, at: float) -> agenda.Item:
    """The keyed curiosity item, raised IN WORDS through perform's own mark."""
    item = agenda.Item(subject=key, origin="topic", best_moment=agenda.MOMENT_ANY,
                       why="topic", store_key=key, topic_key=cooling.topic_key(QUESTION))
    state = agenda.load(store, now=at)
    agenda.add(state, item, now=at)
    assert agenda.save(store, state)
    assert perform._mark_raised(store, {"agenda_id": item.ident(), "origin": "topic"},
                                at=at, session_id=SESSION)
    #: BRIEF 725 (C2): the raise's own line, which ASKED this question; a row
    #: is closed only by an answer to what its line asked.
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": QUESTION,
                           "speech_outcome": "spoken"}, writer="test")
    return item


def _collect_row(store):
    rows = [r["json"] for r in store.query("ledger", where={"source": agenda.LEDGER_SOURCE},
                                           order="id asc")]
    rows = [json.loads(r) if isinstance(r, str) else r for r in rows]
    return [r for r in rows if r.get("event") == "agenda_collect"][-1]


def test_A_RAISE_OF_A_CURIOSITY_ANSWERED_20_S_LATER_RESOLVES_IT_asked_with_the_turn(store):
    raised = time.time() - 20.0
    key = _question(store, at=raised - 600.0)
    _raise(store, key, at=raised)
    turn = _his_turn(store)
    gap = epoch(turn["ts"]) - raised
    assert 15.0 <= gap <= 30.0, gap

    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)

    row = _raw(store, key)
    assert row["status"] == "resolved", row
    assert row["answer"] == ANSWER
    assert row["resolve_via"] == "asked"
    assert row["resolved_source"] == f"turn:{turn['id']}"
    assert row["resolved_frivolous"] is False


def test_THE_SAME_RAISE_WITH_NO_REPLY_LEAVES_IT_OPEN_and_its_check_named_it(store):
    raised = time.time() - 20.0
    key = _question(store, at=raised - 600.0)
    _raise(store, key, at=raised)
    #: the wiring: the response check the raise armed names the curiosity
    pending = agenda.load(store).get(cooling.PENDING_KEY) or []
    assert [p.get("curiosity") for p in pending] == [key], pending

    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)

    row = _raw(store, key)
    assert row["status"] == "open", row
    assert "resolved_source" not in row
    assert _collect_row(store)["answered"] == 0


def test_A_REPLY_PAST_THE_MINUTE_ANSWERS_THE_RAISE_BUT_DOES_NOT_CLOSE_THE_QUESTION(store):
    raised = time.time() - 90.0
    key = _question(store, at=raised - 600.0)
    _raise(store, key, at=raised)
    turn = _his_turn(store, "mm, go on")
    assert epoch(turn["ts"]) - raised > cooling.ASKED_WINDOW_S

    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)

    assert _raw(store, key)["status"] == "open"
    row = _collect_row(store)
    assert row["answered"] == 1, row


def _apply(store, line: str, *, now: float):
    _r, effects, _p, _t = il.deliver.parse_output(line, effect_re=il.deliver.INNER_LIFE_RE)
    return il.apply_effects(store, effects, now=now)


def test_A_RESOLVE_CITING_HIS_TURN_CLOSES_THE_ROW_NOT_FRIVOLOUS(store):
    turn = _his_turn(store)
    at = epoch(turn["ts"])
    key = _question(store, at=at - 600.0)

    counts = _apply(store, f"RESOLVE {key} | turn {turn['id']}{STATED}", now=at + 120.0)

    assert counts["RESOLVE"] == 1 and counts["dropped"] == 0, counts
    row = _raw(store, key)
    assert row["status"] == "resolved", row
    assert row["resolved_frivolous"] is False
    assert row["resolve_via"] == "asked"
    assert row["resolved_source"] == f"turn:{turn['id']}"
    assert row["answer"] == ANSWER


def test_A_RESOLVE_WITH_A_BARE_SENTENCE_AS_SOURCE_IS_REFUSED_AND_LOGGED(store, caplog):
    turn = _his_turn(store)
    at = epoch(turn["ts"])
    key = _question(store, at=at - 600.0)

    with caplog.at_level(logging.INFO, logger=il.log.name):
        counts = _apply(store, f"RESOLVE {key} | he told me it is for work meetings",
                        now=at + 120.0)

    assert counts["RESOLVE"] == 0 and counts["drops"] == {"resolve_source_refused": 1}, counts
    assert _raw(store, key)["status"] == "open"
    resolved = [r for r in store.query("ledger", where={"source": il.LEDGER_SOURCE})
                if '"inner_life.resolved"' in json.dumps(r.get("json"))]
    assert resolved == []
    assert any("refused" in m and key in m for m in caplog.messages), caplog.messages


def test_THE_NIGHTLY_INTEGRATE_PATHS_ROWS_ARE_BYTE_EQUAL_TO_THE_DEFAULTS(store, tmp_path,
                                                                     monkeypatch):
    """`resolve`'s new `via`/`source` default to "". BRIEF 449 (4): the nightly
    caller now passes `via="nightly"` and no source, and its row is byte-equal
    to an explicit call with those -- `resolve_via: nightly`, no
    `resolved_source`, the frivolous rule as before."""
    import datetime as _dt

    from mind import becoming

    seeded = time.time()
    curiosity.add(store, "why does the freezer cycle twice a night", now=seeded,
                  resolve_via="ask him or watch")
    key = next(k for k, _r in curiosity.read_curiosities(store))
    born = epoch(_raw(store, key)["created_at"])
    day = _dt.datetime.fromtimestamp(born, _dt.UTC).date()
    monkeypatch.setattr(becoming, "call_json", lambda *a, **k: (
        {"resolve": [{"id": key, "answer": "the defrost timer"}]}, ""))

    curiosity.nightly(store, None, day, tz="UTC")
    nightly_row = _raw(store, key)
    now = becoming.ref_epoch(day, tz="UTC")

    with Store.open(tmp_path / "other.db") as other:
        curiosity.add(other, "why does the freezer cycle twice a night", now=seeded,
                      resolve_via="ask him or watch")
        curiosity.resolve(other, key, "the defrost timer", now=now, via="nightly",
                          source=None)
        curiosity.decay_curiosities(other, now)
        explicit = _raw(other, key)

    assert json.dumps(nightly_row, sort_keys=True) == json.dumps(explicit, sort_keys=True)
    assert nightly_row["resolve_via"] == "nightly"
    assert "resolved_source" not in nightly_row
    assert nightly_row["resolved_frivolous"] is True


def test_THE_ENDED_PASS_IS_SHOWN_THE_QUESTIONS_BY_KEY_AND_HIS_TURNS_BY_ID(store):
    turn = _his_turn(store)
    at = epoch(turn["ts"])
    key = _question(store, at=at - 600.0)

    block = il.open_questions_block(store)
    assert block.startswith(il.QUESTIONS_HEAD) and f"- {key}: {QUESTION}" in block

    import datetime as _dt
    lines = il.deliver.conversation_lines(store, now=at + 60.0, tz=_dt.UTC, anchor=at,
                                          turn_ids=True)
    assert any(text.startswith(f"[turn {turn['id']}] ") for _s, _w, text in lines), lines
    plain = il.deliver.conversation_lines(store, now=at + 60.0, tz=_dt.UTC, anchor=at)
    assert all("[turn " not in text for _s, _w, text in plain), plain
