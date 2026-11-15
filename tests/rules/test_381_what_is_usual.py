"""BRIEF 381: what is usual, so that the unusual is known.

Decision 148 and gx10-2's read: nothing in Hexapod scored an event against what
is usual. RRRobot's `activity_novelty.py` kept an activity ledger over the
gist's `doing`: confirmed by two observations, novel by a 3-of-3 vote with
`activity.novel` and a curiosity mint capped at 8 events and 4 mints a day,
and `activity.returning` when an activity unseen for 14 days with 3 prior
sightings came back. `mind/seen_activity.py` is the port, over SEV's
`room_now.doing`, and it feeds 380's `scene_change` trigger with its reason.

Every `room_now.doing` here is produced by the REAL fold
(`perception.sev.SevStage.fold`) over the sustained state its describe path
writes; every instant is derived from a row this file seeds, never a date
literal.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from mind.common import DEFAULT_TZ, append_ledger, epoch, iso, local_date, read_state

from mind import curiosity, faculties
from mind import seen_activity as sa

DAY_S = 86400.0


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-381.db") as handle:
        yield handle


def seeded_noon(store) -> float:
    """Local noon of the day a seeded row was stamped, so nothing crosses midnight."""
    append_ledger(store, il.LEDGER_SOURCE, {"event": "bench.381.seed"}, writer="test")
    got = store.query("ledger", order="id desc", limit=1)
    ts = epoch(got[0].get("ts"))
    assert ts is not None
    local = _dt.datetime.fromtimestamp(float(ts), ZoneInfo(DEFAULT_TZ))
    return local.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


def doing(text: str, at: float, name: str | None = "Ryan") -> dict[str, Any]:
    """`room_now.doing` as perception publishes it: SEV's sustained state set
    the way its describe path sets it, read back through the REAL `fold`."""
    from perception.sev import SevStage

    stage = SevStage(faces=None, client=object(), start=False,
                     yield_to_speech=False, pause_enabled=False)
    stage._wall = lambda: at + 1.0  # type: ignore[method-assign]
    actor = ({"name": name, "confidence": 0.9, "source": "room_now"} if name
             else {"name": None, "confidence": 0.0, "source": "ambiguous"})
    stage.doing = {"text": text, "ts": iso(at), "wall": at, "actor": actor,
                   "trigger": "lowmotion", "confirmed": True, "confirm_via": "persistence"}
    folded = stage.fold()
    assert folded is not None
    return folded


def observe(store, text: str, at: float, **kw: Any) -> dict[str, Any]:
    """One distinct describe of `text` at `at`, observed one second later."""
    return sa.tick(store, at + 1.0, room={"doing": doing(text, at, **kw)})


def sight(store, text: str, at: float) -> dict[str, Any]:
    """Two describes 30 s apart: one confirmed sighting. Returns the confirm."""
    first = observe(store, text, at)
    assert first["reason"] == "pending", first
    return observe(store, text, at + 30.0)


def rows(store, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": sa.LEDGER_SOURCE},
                                           order="id asc")
            if r["json"].get("event") == event]


#: Nine doings with no content word or stem in common, so each is new.
DISTINCT = ("juggling oranges", "painting watercolour", "knitting scarf",
            "tuning guitar", "folding laundry", "sharpening pencils",
            "repotting fern", "polishing boots", "assembling bookshelf")


def test_two_gists_confirm_one_does_not(store):
    """WHAT REDS THIS (pre-381): there is no ledger -- `mind.seen_activity`
    does not exist -- so nothing confirms anything."""
    noon = seeded_noon(store)
    one = observe(store, "Juggling three oranges.", noon)
    assert one["reason"] == "pending" and one["count"] == 1
    #: The SAME describe read again is not a second observation.
    again = sa.tick(store, noon + 5.0, room={"doing": doing("Juggling three oranges.", noon)})
    assert again["reason"] == "same_doing"
    assert sa.known(read_state(store, sa.LEDGER_STATE) or {},
                    read_state(store, sa.DAY_STATE) or {}) == {}
    two = observe(store, "Juggling three oranges!", noon + 30.0)
    assert two["reason"] == sa.NOVEL and two["count"] == 2
    have = sa.known({}, read_state(store, sa.DAY_STATE) or {})
    assert have["juggling three oranges"]["count"] == 2
    #: A pending phrase not seen again inside the TTL starts over at one.
    late = observe(store, "Peeling a potato.", noon + 100.0)
    assert late["reason"] == "pending"
    stale = observe(store, "Peeling a potato.", noon + 100.0 + sa.PENDING_TTL_S + 1.0)
    assert stale["reason"] == "pending" and stale["count"] == 1


def test_the_first_sighting_is_novel_and_the_second_is_not(store):
    noon = seeded_noon(store)
    first = sight(store, "Painting a watercolour of the window.", noon)
    assert first["reason"] == sa.NOVEL and first["surfaced"] is True
    second = sight(store, "Painting a watercolour of the window.", noon + 600.0)
    assert second["reason"] == sa.ROUTINE
    #: A near wording of a known doing is that doing, never a new one.
    near = sight(store, "Painting the watercolour.", noon + 1200.0)
    assert near["reason"] == sa.ROUTINE and near["phrase"] == first["phrase"]
    #: A wording no exact or alias match catches is put to the vote and
    #: VETOED by a later vote: unknown is never novel.
    inflected = sight(store, "Paints watercolours.", noon + 1800.0)
    assert inflected["reason"] == sa.VETOED and inflected["as"] == first["phrase"]
    assert len(rows(store, sa.EVENT_NOVEL)) == 1


def test_the_pressure_holds_a_burst(store):
    """BRIEF 484 (5): the caps (8 events, 4 mints a day) are pressure. A burst
    of two-sighting novelties two minutes apart surfaces about as many as the
    cap did and mints about as many, then the pressure holds the rest."""
    noon = seeded_noon(store)
    burst = [*DISTINCT, "whittling spoon", "darning socks", "icing cupcakes",
             "oiling hinges"]
    got = [sight(store, text, noon + i * 120.0) for i, text in enumerate(burst)]
    surfaced = [g for g in got if g.get("surfaced") is True]
    held = [g for g in got if g.get("surfaced") is False]
    assert 7 <= len(surfaced) <= 9, len(surfaced)
    assert held and all(g["held_by"] == sa.EVENT_BAR for g in held), held
    minted = [k for k, row in curiosity.open_rows(store)
              if str(row.get("origin")) == sa.MINT_ORIGIN]
    assert 4 <= len(minted) <= 5, len(minted)
    #: Held, the ledger still learns: every one confirmed is known.
    have = sa.known({}, read_state(store, sa.DAY_STATE) or {})
    assert len(have) >= len(surfaced) + len(held) - 1
    today = read_state(store, sa.DAY_STATE)["today"]
    assert today[sa.HELD] == len(held) and today["minted"] == len(minted)


def _ledger_with(store, phrase: str, *, count: int, last_seen: float) -> None:
    from mind.rhythm import cell_key

    cell = cell_key(last_seen)
    store.set("state", sa.LEDGER_STATE, {"json": {
        "v": sa.STATE_VERSION, "folded_days": [local_date(last_seen)], "last_fold": "",
        "activities": {sa.entry_key(phrase, cell): {
            "phrase": phrase, "cell": cell, "count": count,
            "first_seen": last_seen - DAY_S, "last_seen": last_seen, "who": {}}}}},
        writer=sa.WRITER)


@pytest.mark.parametrize(("prior", "expected"), [(3, sa.RETURNING), (2, sa.ROUTINE)])
def test_a_15_day_gap_is_returning_with_3_sightings_and_not_with_2(store, prior, expected):
    noon = seeded_noon(store)
    _ledger_with(store, "tuning guitar", count=prior, last_seen=noon - 15 * DAY_S)
    got = sight(store, "Tuning a guitar.", noon)
    assert got["reason"] == expected
    returning = rows(store, sa.EVENT_RETURNING)
    assert len(returning) == (1 if expected == sa.RETURNING else 0)
    if returning:
        assert returning[0]["prior_count"] == 3 and returning[0]["gap_days"] >= 15.0


def test_a_13_day_gap_with_3_sightings_is_not_returning(store):
    noon = seeded_noon(store)
    _ledger_with(store, "tuning guitar", count=3, last_seen=noon - 13 * DAY_S)
    assert sight(store, "Tuning a guitar.", noon)["reason"] == sa.ROUTINE


def test_the_trigger_receives_the_reason(store):
    """WHAT REDS THIS (pre-381): `Readings` has no `activity_raise`, and the
    scene arming carries no reason."""
    noon = seeded_noon(store)
    sight(store, "Knitting a red scarf.", noon)
    now = noon + 32.0
    readings = il.take_readings(store, now)
    assert readings.activity_raise is not None
    assert readings.activity_raise.reason == sa.EVENT_NOVEL
    cursor, changed = il.arm(readings, {}, now=now)
    assert changed
    arming = cursor["armed"][il.TRIGGER_SCENE]
    assert arming["reason"] == sa.EVENT_NOVEL
    assert "knitting" in arming["text"].lower()
    trigger = il.choose_trigger(readings, cursor, now=now)
    assert trigger is not None and trigger.kind == il.TRIGGER_SCENE
    assert trigger.cursor["reason"] == sa.EVENT_NOVEL
    assert "never seen" in trigger.why
    lines = il.scene_lines(trigger.cursor, now=now)
    assert "not seen here before" in lines and "REACT" in lines
    #: Seen once: the same row does not arm twice.
    spent = {**cursor, "armed": {}}
    again, _ = il.arm(il.take_readings(store, now + 5.0), spent, now=now + 5.0)
    assert il.TRIGGER_SCENE not in again["armed"]
    #: A returning row's reason reaches the pass as a remark, in its words.
    _ledger_with(store, "tuning guitar", count=3, last_seen=noon - 15 * DAY_S)
    sight(store, "Tuning a guitar.", noon + 300.0)
    later = noon + 332.0
    back, _ = il.arm(il.take_readings(store, later), again, now=later)
    armed = back["armed"][il.TRIGGER_SCENE]
    assert armed["reason"] == sa.EVENT_RETURNING and "15 days" in armed["text"]
    assert "back after a long while" in il.scene_lines(armed, now=later)
    #: A row past the freshness bound is seen and arms nothing.
    sight(store, "Folding the laundry.", noon + 900.0)
    stale = noon + 931.0 + il.ACTIVITY_FRESH_S + 1.0
    old, _ = il.arm(il.take_readings(store, stale), {**back, "armed": {}}, now=stale)
    assert il.TRIGGER_SCENE not in old["armed"]


@pytest.mark.asyncio
async def test_the_rows_exist(store):
    noon = seeded_noon(store)
    box = [noon]
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: box[0])
    #: THROUGH THE WIRING: rhythm's minute job observes `room_now.doing`.
    for at in (noon, noon + 30.0):
        store.set("state", "room_now", {"json": {"doing": doing("Repotting the fern.", at)}},
                  writer="perception.room")
        box[0] = at + 1.0
        await loop.tick_rhythm()
    novel = rows(store, sa.EVENT_NOVEL)
    assert len(novel) == 1
    row = novel[0]
    assert row["phrase"] == "repotting fern" and row["who"] == "Ryan"
    assert row["cell"] and row["key"] == sa.entry_key(row["phrase"], row["cell"])
    assert row["votes"] == 3 and row["pressure"] == 0.0 and row["minted"]
    #: NEVER THE ROBOT'S OWN: not `activity.*`, and not under `social`.
    assert not row["event"].startswith("activity.")
    assert not [r for r in store.query("ledger", where={"source": "social"})
                if str(r["json"].get("event", "")).startswith("seen_activity")]
    #: The scene arming row names the reason.
    faculty = il.InnerLife(loop)
    loop.inner_life = faculty
    box[0] = noon + 33.0
    await faculty.run()
    armed_rows = [r["json"] for r in store.query("ledger", where={"source": il.LEDGER_SOURCE})
                  if r["json"].get("event") == il.ARMED_EVENT]
    assert [a["reason"] for a in armed_rows] == [sa.EVENT_NOVEL]
    health = loop.health()["activity"]
    assert set(health) == set(sa.HEALTH_FIELDS)
    assert health["phrases"] == 1 and health["sightings"] == 2
    assert health["today"][sa.NOVEL] == 1 and health["today"]["minted"] == 1
    #: The robot's own activities keep their own key.
    assert "activities" in loop.health()


def test_the_state_round_trips(store, tmp_path):
    noon = seeded_noon(store)
    sight(store, "Polishing a pair of boots.", noon)
    sight(store, "Polishing a pair of boots.", noon + 600.0)
    day = read_state(store, sa.DAY_STATE)
    before = sa.known(read_state(store, sa.LEDGER_STATE) or {}, day)
    assert before["polishing pair boots"]["count"] == 4
    #: The nightly fold, the morning after, moves the day into the ledger.
    target = _dt.date.fromisoformat(local_date(noon))
    out = sa.nightly(store, None, target, now=noon + DAY_S)
    assert out["folded"] == [local_date(noon)]
    #: A RESTART: the store re-opened from its file, every module re-read.
    store.close()
    with Store.open(tmp_path / "bench-381.db") as reopened:
        ledger = read_state(reopened, sa.LEDGER_STATE)
        assert ledger["folded_days"] == [local_date(noon)]
        after = sa.known(ledger, read_state(reopened, sa.DAY_STATE))
        assert after == before
        #: The next day's tick sees the fold, drops the moved bucket, and the
        #: second day's first sighting is ROUTINE against the ledger.
        got = sight(reopened, "Polishing boots.", noon + DAY_S)
        assert got["reason"] == sa.ROUTINE
        day2 = read_state(reopened, sa.DAY_STATE)
        assert local_date(noon) not in day2["days"]
        total = sa.known(read_state(reopened, sa.LEDGER_STATE), day2)
        assert total["polishing pair boots"]["count"] == 6
        #: A second fold of the same day folds nothing: nothing counted twice.
        assert sa.nightly(reopened, None, target, now=noon + DAY_S)["folded"] == []


def test_the_fold_is_a_registered_nightly_faculty():
    live = {f.name: f for f in faculties.assemble()}
    assert "seen_activity_fold" in live
    assert live["seen_activity_fold"].order == faculties.ORDER["seen_activity_fold"]
    assert "seen_activity" in faculties.ENGINE_MODULES
