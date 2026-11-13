"""Brief 472: the reach-out budget is checked by everything that spends it.

On robot-day 2026-11-12 `proactivity.reach_out` read `used` 4 of `cap` 3
(`bench/462/b_reach_out.out`): every raise in words spent the budget AFTER it
was spoken (`perform._mark_raised`, `goals.raised`) and nothing asked it
first. 472 made the spend a check taken in `perform._words` before the words
run, refusing at the cap; BRIEF 477 (decision 187) removed the refusal: the
spend still happens there, before the words, for every spending caller, and
counts the line; whether it is spoken is the gate's (`said`), never a count.

Also in this landing: the night note's text (what the robot means to say)
names the things and never a row id; the rows are cited on the state row.

Every day here is derived from the clock (`_local`), never a date literal.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import re
import threading
import time

import pytest
from brain.social import l4, perform, rows
from brain.store import Store
from mind.common import DEFAULT_TZ

from mind import agenda, attention, correspond, goals, pursuit, reach_out

#: The refusal 472 added and 477 removed: no row and no reason carries it now.
REFUSAL = "reach_out_spent"
EVENT_REFUSED = "reach_out.refused"
#: More lines than 472's cap ever allowed.
MANY = 5


def _local(hour: int, minute: int = 0, *, days: int = 0) -> float:
    from zoneinfo import ZoneInfo

    zone = ZoneInfo(DEFAULT_TZ)
    today = _dt.datetime.fromtimestamp(time.time(), zone).date() + _dt.timedelta(days=days)
    return _dt.datetime.combine(today, _dt.time(hour, minute), zone).timestamp()


AFTERNOON = _local(14)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture()
def spoken(monkeypatch):
    """`l4.words` replaced by a run that SPEAKS; the list holds each call."""
    calls: list[dict] = []

    async def words(engine, store, **kw):
        calls.append(kw)
        await asyncio.sleep(0)
        return {"admitted": True, "reason": "", "text": "A line of its own.",
                "run_id": f"run-472-{len(calls)}"}

    monkeypatch.setattr(l4, "words", words)
    return calls


def _seed_used(store, used: int, *, at: float) -> None:
    store.set("state", reach_out.STATE, {"json": {
        "day": reach_out.robot_day(at), "used": used}},
        writer=reach_out.WRITER)


def _used(store) -> int:
    return int(store.get("state", reach_out.STATE)["json"]["used"])


def _decision(store, origin: str, subject: str, *, at: float) -> dict:
    item = agenda.Item(subject=subject, origin=origin, target=None, why=origin)
    state = agenda.load(store, now=at)
    agenda.add(state, item, now=at)
    assert agenda.save(store, state)
    return {"act": True, "rung": rows.RUNG_WORDS, "agenda_id": item.ident(),
            "origin": origin, "subject": subject, "why": origin}


def _perform(store, decision: dict, *, at: float) -> dict:
    return asyncio.run(perform.perform(decision, store=store, speech_enabled=True, now=at))


def _refusals(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", {"source": "social"})
            if (r.get("json") or {}).get("event") == EVENT_REFUSED]


#: Every caller that spends: the agenda's own spoken item, a goal, 449's
#: pursued curiosity, 456's night note, the subconscious surface's connect.
SPENDERS = ("becoming", goals.ORIGIN, pursuit.ORIGIN, correspond.ORIGIN,
            attention.CONNECT_ORIGIN)


@pytest.mark.parametrize("origin", SPENDERS)
def test_PAST_472S_CAP_EACH_SPENDING_CALLER_SPEAKS_AND_COUNTS(store, spoken, origin):
    """477: what 472 refused at the cap is now spoken and counted."""
    _seed_used(store, MANY, at=AFTERNOON)
    decision = _decision(store, origin, f"a want of {origin}", at=AFTERNOON)

    out = _perform(store, decision, at=AFTERNOON + 1.0)

    assert len(spoken) == 1, "the line was not asked for"
    assert out["performed"] is True and out["reason"] != REFUSAL, out
    assert _used(store) == MANY + 1
    assert _refusals(store) == []
    line = store.get("state", reach_out.STATE)["json"]["lines"][-1]
    assert line["caller"] == origin and line["ref"], line


def test_A_SPOKEN_RAISE_COUNTS_ONE(store, spoken):
    _seed_used(store, 2, at=AFTERNOON)
    out = _perform(store, _decision(store, "becoming", "the window", at=AFTERNOON),
                   at=AFTERNOON + 1.0)
    assert out["performed"] is True and len(spoken) == 1, out
    assert _used(store) == 3
    assert _refusals(store) == []


def test_TWO_RAISES_IN_FLIGHT_AT_ONCE_BOTH_SPEAK_AND_BOTH_COUNT(store, spoken):
    """477: no refusal by count; the lock keeps both counted (no lost update)."""
    _seed_used(store, 2, at=AFTERNOON)
    first = _decision(store, "becoming", "the first", at=AFTERNOON)
    second = _decision(store, pursuit.ORIGIN, "the second", at=AFTERNOON)

    async def both():
        return await asyncio.gather(
            perform.perform(first, store=store, speech_enabled=True, now=AFTERNOON + 1.0),
            perform.perform(second, store=store, speech_enabled=True, now=AFTERNOON + 1.0))

    outs = asyncio.run(both())
    assert [o["performed"] for o in outs] == [True, True], outs
    assert len(spoken) == 2
    assert _used(store) == 4


class _Contended:
    """The real store, whose row read waits for a second reader (bounded)."""

    def __init__(self, inner: Store) -> None:
        self.inner = inner
        self.barrier = threading.Barrier(2)

    def get(self, table, key):
        if key == reach_out.STATE:
            try:
                self.barrier.wait(timeout=0.5)
            except threading.BrokenBarrierError:
                pass
        return self.inner.get(table, key)

    def set(self, table, key, value, *, writer):
        return self.inner.set(table, key, value, writer=writer)

    def append(self, table, value, *, writer):
        return self.inner.append(table, value, writer=writer)


def test_TWO_SPENDS_IN_THE_SAME_MOMENT_ARE_BOTH_COUNTED_UNDER_THE_LOCK(store):
    _seed_used(store, 2, at=AFTERNOON)
    contended = _Contended(store)
    got: list = []

    def one(caller: str) -> None:
        got.append(reach_out.spend(contended, now=AFTERNOON + 1.0, caller=caller))

    threads = [threading.Thread(target=one, args=(c,)) for c in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5.0)
    assert len(got) == 2
    assert [bool((g or {}).get("spent")) for g in got] == [True, True], got
    assert _used(store) == 4
    assert len(store.get("state", reach_out.STATE)["json"]["lines"]) == 2
    assert _refusals(store) == []


def test_A_RAISE_THAT_SAYS_NOTHING_GIVES_ITS_SPEND_BACK(store, monkeypatch):
    """Regression guard for the moved spend; 477: its line leaves no pressure."""
    async def silent(engine, store, **kw):
        return {"admitted": True, "reason": "stay_silent", "text": "", "run_id": "r"}

    monkeypatch.setattr(l4, "words", silent)
    _seed_used(store, 2, at=AFTERNOON)
    out = _perform(store, _decision(store, "becoming", "unsaid", at=AFTERNOON),
                   at=AFTERNOON + 1.0)
    assert out["performed"] is False
    assert _used(store) == 2
    held = store.get("state", reach_out.STATE)["json"]
    assert held.get("lines", []) == []
    assert reach_out.pressure(held, now=AFTERNOON + 2.0) == 0.0


def test_NO_REFUSAL_BY_COUNT_IS_LEFT():
    assert not hasattr(reach_out, "EVENT_REFUSED")
    assert not hasattr(perform, "REFUSAL_REACH_OUT") and REFUSAL not in perform.REFUSALS


# ------------------------------------------- the night note names no row id

ROW_ID = re.compile(r"\bRows?\b|\b\d{4,}\b")


def test_THE_NIGHT_NOTE_TEXT_CARRIES_NO_ROW_ID_and_the_state_row_cites_them():
    gathered = {"resolved": [{"id": 6057179, "n": 1, "key": "curiosity.a"}],
                "stories": [{"id": 6057180, "n": 3}]}
    text = correspond.render(gathered)
    assert text, "a night with things has a note"
    assert "6057179" not in text and "6057180" not in text, text
    assert not ROW_ID.search(text), text
    assert "3 stories" in text, text
    assert correspond.rows_of(gathered) == [6057179, 6057180]
