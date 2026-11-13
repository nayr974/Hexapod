"""Brief 472: the reach-out budget is checked by everything that spends it.

On robot-day 2026-11-12 `proactivity.reach_out` read `used` 4 of `cap` 3
(`bench/462/b_reach_out.out`): every raise in words spent the budget AFTER it
was spoken (`perform._mark_raised`, `goals.raised`) and nothing asked it
first, so the cap only hid the Self hint. Now the spend is the check, taken in
`perform._words` before the words run: at `used == cap` it refuses, writes a
`reach_out.refused` ledger row naming the caller, and the line is not spoken.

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

REFUSAL = "reach_out_spent"
EVENT_REFUSED = "reach_out.refused"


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
        "day": reach_out.robot_day(at), "used": used, "cap": reach_out.CAP}},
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
    return [r["json"] for r in store.query("ledger", {"source": reach_out.LEDGER_SOURCE})
            if (r.get("json") or {}).get("event") == EVENT_REFUSED]


#: Every caller that spends: the agenda's own spoken item, a goal, 449's
#: pursued curiosity, 456's night note, the subconscious surface's connect.
SPENDERS = ("becoming", goals.ORIGIN, pursuit.ORIGIN, correspond.ORIGIN,
            attention.CONNECT_ORIGIN)


@pytest.mark.parametrize("origin", SPENDERS)
def test_AT_THE_CAP_EACH_SPENDING_CALLER_IS_REFUSED_AND_SPEAKS_NOTHING(store, spoken, origin):
    _seed_used(store, reach_out.CAP, at=AFTERNOON)
    decision = _decision(store, origin, f"a want of {origin}", at=AFTERNOON)

    out = _perform(store, decision, at=AFTERNOON + 1.0)

    assert spoken == [], "the line was asked for past the cap"
    assert out["performed"] is False and out["reason"] == REFUSAL, out
    assert _used(store) == reach_out.CAP
    refused = _refusals(store)
    assert len(refused) == 1 and refused[0]["caller"] == origin, refused
    assert refused[0]["used"] == refused[0]["cap"] == reach_out.CAP
    assert refused[0]["agenda_ref"], refused


def test_UNDER_THE_CAP_A_SPOKEN_RAISE_SPENDS_ONE(store, spoken):
    _seed_used(store, reach_out.CAP - 1, at=AFTERNOON)
    out = _perform(store, _decision(store, "becoming", "the window", at=AFTERNOON),
                   at=AFTERNOON + 1.0)
    assert out["performed"] is True and len(spoken) == 1, out
    assert _used(store) == reach_out.CAP
    assert _refusals(store) == []


def test_TWO_RAISES_IN_FLIGHT_AT_ONCE_ONE_BELOW_THE_CAP_SPEAK_ONCE(store, spoken):
    """Both pass a check before either writes: the 11-12 shape, through perform."""
    _seed_used(store, reach_out.CAP - 1, at=AFTERNOON)
    first = _decision(store, "becoming", "the first", at=AFTERNOON)
    second = _decision(store, pursuit.ORIGIN, "the second", at=AFTERNOON)

    async def both():
        return await asyncio.gather(
            perform.perform(first, store=store, speech_enabled=True, now=AFTERNOON + 1.0),
            perform.perform(second, store=store, speech_enabled=True, now=AFTERNOON + 1.0))

    outs = asyncio.run(both())
    assert sorted(o["performed"] for o in outs) == [False, True], outs
    assert len(spoken) == 1
    assert _used(store) == reach_out.CAP


class _Contended:
    """The real store, whose budget read waits for a second reader (bounded)."""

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


def test_TWO_SPENDS_IN_THE_SAME_MOMENT_AT_CAP_LESS_ONE_LEAVE_USED_AT_CAP(store):
    _seed_used(store, reach_out.CAP - 1, at=AFTERNOON)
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
    assert sorted(bool((g or {}).get("spent")) for g in got) == [False, True], got
    assert _used(store) == reach_out.CAP
    assert len(_refusals(store)) == 1


def test_A_RAISE_THAT_SAYS_NOTHING_GIVES_ITS_SPEND_BACK(store, monkeypatch):
    """Regression guard for the moved spend (pre-fix spent nothing here too)."""
    async def silent(engine, store, **kw):
        return {"admitted": True, "reason": "stay_silent", "text": "", "run_id": "r"}

    monkeypatch.setattr(l4, "words", silent)
    _seed_used(store, reach_out.CAP - 1, at=AFTERNOON)
    out = _perform(store, _decision(store, "becoming", "unsaid", at=AFTERNOON),
                   at=AFTERNOON + 1.0)
    assert out["performed"] is False
    assert _used(store) == reach_out.CAP - 1


def test_THE_REFUSAL_ROW_IS_ON_THE_AGENDAS_OWN_SOURCE():
    assert reach_out.LEDGER_SOURCE == agenda.LEDGER_SOURCE
    assert reach_out.EVENT_REFUSED == EVENT_REFUSED
    assert perform.REFUSAL_REACH_OUT == REFUSAL and REFUSAL in perform.REFUSALS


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
