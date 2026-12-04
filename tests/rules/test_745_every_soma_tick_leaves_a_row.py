"""BRIEF 745 (planning's addition 2): every soma tick leaves one row.

The 20:52-21:41Z episode of 2026-12-02 made no room-sense beat, and the rows
could not say why: soma wrote `state.mind.soma` over itself and a ledger row
only for a beat, so the 21:32:31Z tick -- where a degrade parked in the rest
hold should have been felt -- left nothing to read. Its cause stands as NOT
FOUND. From now on each tick writes one `soma.tick` row (source `soma`) with
every vital's reading, its status, its bad and good counts and anything
parked, so the next missing beat can be answered from the rows.
"""

from __future__ import annotations

import datetime as dt

from brain import row_keys as bk
from mind import soma, vitals

NOW = 1_796_246_551.0  # 21:22:31Z


def _iso(t: float) -> str:
    return dt.datetime.fromtimestamp(t, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


class Store:
    def __init__(self, room_ts: float) -> None:
        self.state = {"room_now": {"json": {"ts": _iso(room_ts), "camera_ok": True}}}
        self.ledger: list[tuple[str, dict]] = []

    def get(self, table, key):
        return self.state.get(key) if table == "state" else None

    def set(self, table, key, value, *, writer: str) -> None:
        self.state[key] = value

    def query(self, table, where=None, order=None, limit=None):
        return [{"ts": _iso(NOW - 5)}] if table == "ledger" else []

    def append(self, table, value, *, writer: str) -> None:
        self.ledger.append((value["source"], value["json"]))


def _ticks(store: Store) -> list[dict]:
    return [j for src, j in store.ledger
            if src == soma.LEDGER_SOURCE and j.get("event") == soma.TICK_EVENT]


def test_the_row_is_declared_once():
    assert soma.TICK_EVENT == bk.SOMA_TICK_EVENT == "soma.tick"
    assert soma.TICK_VITALS == bk.SOMA_TICK_VITALS
    assert (soma.TICK_READING, soma.TICK_BAD, soma.TICK_GOOD) == (
        bk.SOMA_TICK_READING, bk.SOMA_TICK_BAD, bk.SOMA_TICK_GOOD)


def test_each_tick_writes_one_row_with_every_vitals_reading_and_bad_count():
    """RED before: a tick with no beat wrote no ledger row at all."""
    store = Store(NOW - 30.0)
    probe = lambda: vitals.Reading("ok")  # noqa: E731
    soma.tick(store, NOW - 600, probe=probe)
    soma.tick(store, NOW, probe=probe, hold=True)
    rows = _ticks(store)
    assert len(rows) == 2, "one row per tick, beat or no beat"
    last = rows[-1]
    assert last["quiet"] is True
    assert set(last[soma.TICK_VITALS]) == set(vitals.VITALS)
    room = last[soma.TICK_VITALS]["room-sense"]
    assert room[soma.TICK_READING] == "ok"
    assert room[soma.TICK_BAD] == 0 and room[soma.TICK_GOOD] == 2
    assert room["status"] == "ok" and room["pending"] is None


def test_a_degrade_parked_in_a_hold_is_on_the_row():
    """The 21:22:31Z shape: a bad reading during the rest hold parks a degrade,
    and the row says so -- the fact 21:32:31Z's missing beat needed."""
    store = Store(NOW - 1800.0)
    state = soma.tick(store, NOW, probe=lambda: vitals.Reading("ok"), hold=True)
    assert not [b for b in state["beats"] if b["vital"] == "room-sense"]
    room = _ticks(store)[-1][soma.TICK_VITALS]["room-sense"]
    assert room[soma.TICK_READING] == "bad" and room[soma.TICK_BAD] == 1
    assert room["status"] == "degraded" and room["pending"] == "degraded"
    assert "room stage" in room["reason"]
