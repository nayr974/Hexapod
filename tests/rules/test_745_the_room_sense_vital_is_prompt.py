"""BRIEF 745 (3): the room-sense vital is prompt, and says which stage is missing.

THE READ (gx10-1, 2026-12-02/03): room-sense counted a reading "bad" only once
`state.room_now` was 360 s old, and a vital went degraded only after three bad
soma ticks of 600 s (`BAD_TICKS`). So 23:52Z's frozen row (last written
23:52:01) read bad at the 00:02:07 and 00:12:08 ticks and went degraded at
00:22:08 (ledger 8353740), thirty minutes in; and in the first episode the
third bad tick (21:22:31) fell inside the rest hold (body.rest `quiet` true
20:52:29 to the self-wake at 21:24:30), parked, and no beat row followed.

Now the bound is the row's writer's own period times a stated multiple
(`perception.room.HEARTBEAT_S` 5 s x 12 = 60 s), the vital degrades on the
first bad reading, the brain arms a soma tick when the row crosses that bound,
and the reason names the missing stage from perception's own stage row.
"""

from __future__ import annotations

import datetime as dt

import pytest
from brain.mind_loop.loop import SOMA_JOB, MindConfig, MindLoop
from brain.store import Store

from mind import soma, vitals
from perception import room as perception_room
from perception import row_keys as pk

CAUSE = "AttributeError: 'str' object has no attribute 'get'"
NOW = 1_796_257_000.0


def _iso(t: float) -> str:
    return dt.datetime.fromtimestamp(t, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def _stages(mode: str, error: str | None = None) -> dict:
    return {pk.STAGES_MODE: mode, pk.STAGES_ERROR: error, pk.STAGES_ATTEMPTS: 2,
            pk.STAGES_STARTED_AT: _iso(NOW - 600), pk.STAGES_NAMES: []}


def test_the_bound_is_a_stated_multiple_of_the_writers_own_period():
    assert vitals.ROOM_WRITER_PERIOD_S == perception_room.HEARTBEAT_S == 5.0
    assert vitals.ROOM_STALE_PERIODS == 12
    assert vitals.ROOM_UNKNOWN_AFTER_S == 12 * perception_room.HEARTBEAT_S == 60.0
    assert vitals.PERCEPTION_STAGES_KEY == pk.STAGES_STATE_KEY


def test_a_row_past_the_bound_is_bad_and_one_inside_it_is_not():
    """RED before 745: 61 s read `ok` (the band was 360 s)."""
    full = _stages("full")
    inside = vitals.read_room_sense({"ts": _iso(NOW - 59)}, NOW - 5, NOW, stages=full)
    past = vitals.read_room_sense({"ts": _iso(NOW - 61)}, NOW - 5, NOW, stages=full)
    assert inside.status == "ok"
    assert past.status == "bad"
    assert "room stage" in past.reason and "written nothing" in past.reason


def test_the_reason_names_the_missing_stage_from_perceptions_own_row():
    """RED before 745: the reason was "the room daemon is dead" whatever ran."""
    reading = vitals.read_room_sense({"ts": _iso(NOW - 600)}, NOW - 5, NOW,
                                     stages=_stages("ingest", CAUSE))
    assert reading.status == "bad"
    assert "room stage is not running" in reading.reason
    assert "without its stages" in reading.reason and CAUSE in reading.reason


class _Store:
    def __init__(self, room_ts: float, stages: dict | None) -> None:
        self.state = {"room_now": {"json": {"ts": _iso(room_ts), "camera_ok": True}}}
        if stages is not None:
            self.state[pk.STAGES_STATE_KEY] = {"json": stages}
        self.ledger: list[dict] = []

    def get(self, table, key):
        return self.state.get(key) if table == "state" else None

    def set(self, table, key, value, *, writer: str) -> None:
        self.state[key] = value

    def query(self, table, where=None, order=None, limit=None):
        return [{"ts": _iso(NOW - 5)}] if table == "ledger" else []

    def append(self, table, value, *, writer: str) -> None:
        self.ledger.append(value)


def test_one_bad_reading_degrades_room_sense_and_the_beat_names_the_stage():
    """RED before 745: three bad ticks were needed (30 minutes at 600 s)."""
    store = _Store(NOW - 90, _stages("ingest", CAUSE))
    soma.tick(store, NOW - 600, probe=lambda: vitals.Reading("ok"))
    state = soma.tick(store, NOW, probe=lambda: vitals.Reading("ok"))
    row = state["vitals"]["room-sense"]
    assert row["status"] == "degraded"
    beat = next(b for b in state["beats"] if b["vital"] == "room-sense")
    assert beat["kind"] == "degraded"
    assert "room stage is not running" in beat["text"]


def test_room_sense_overdue_says_when_to_tick_early():
    store = _Store(NOW - 61, _stages("full"))
    assert soma.room_sense_overdue(store, NOW) is True
    soma.tick(store, NOW, probe=lambda: vitals.Reading("ok"))
    assert soma.room_sense_overdue(store, NOW + 1) is False, "already degraded"
    assert soma.room_sense_overdue(_Store(NOW - 10, None), NOW) is False


class _Scheduler:
    def __init__(self) -> None:
        self.armed: list[tuple[str, float]] = []

    def schedule_in(self, name, delay_s, **_kw):
        self.armed.append((name, delay_s))


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


@pytest.mark.asyncio
async def test_the_residents_spin_arms_soma_when_the_room_row_crosses_the_bound(store):
    """RED before 745: soma ran on its 600 s cadence only."""
    store.set("state", "room_now", {"json": {"ts": _iso(NOW - 75), "camera_ok": True,
                                             "people": 1, "unknowns": 0}},
              writer="test")
    loop = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True),
                    clock=lambda: NOW)
    sched = _Scheduler()
    loop._scheduler = sched
    await loop.tick_residents()
    assert (SOMA_JOB, 0.0) in sched.armed
    sched.armed.clear()
    await loop.tick_residents()
    assert sched.armed == [], "armed once per crossing, not every spin"
