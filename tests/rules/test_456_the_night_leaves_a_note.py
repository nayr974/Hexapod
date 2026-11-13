"""BRIEF 456: the night leaves a note.

**EVERY DAY HERE IS DERIVED FROM THE ROW THE TEST SEEDS.** The seed is his
`person.leave`; the night, the return and each shelf end are computed from
that row's own stamp in the robot's zone. No date literal.

**THE ROWS ARE THE WRITERS' SHAPES.** A resolution is `inner_life.resolved` on
`route` with `key` and `source`; a step is `goals.EVENT_STEP` on
`goals.LEDGER_SOURCE`; a pass is `mind.inner_life` on `route` with `effects`
counts. Each seeded row carries `at`, which goals' and the inner life's pass
rows do in production; the production resolution row is stamped by the store's
own `ts` column, which `correspond._at` reads when `at` is absent, and a test
cannot seed that column (the store sets it).

The arms are the brief's as RULED (2026-11-12): two resolutions and one step
yield one night item citing three rows and an empty night yields none; the
item's shelf ends SIX HOURS AFTER HIS FIRST VISIT following the night (not a
clock's noon); the Self line renders on the first visit and not after the
raise. Step (3) -- an IDEA outliving six hours in an absence -- was DROPPED by
the ruling, and its arm with it. The interest and daily-step sources (450,
451) are read by their own rows' shapes.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.context import self_block
from brain.context.blocks import SELF_EXTRA_KEYS
from brain.mind_loop.inner_life import LEDGER_EVENT as PASS_EVENT
from brain.mind_loop.inner_life import LEDGER_SOURCE as PASS_SOURCE
from brain.store import Store
from brain.store import store as store_mod
from mind.common import DEFAULT_TZ, iso, local_dt

from mind import (
    agenda,
    briefing,
    correspond,
    faculties,
    goals,
    intentions,
    interests,
    residents,
)

TZ = ZoneInfo(DEFAULT_TZ)
KEY = "id:Ryan"
#: An instant, not a day: the leave is seeded FROM it and every other time in
#: this file is derived from the seeded leave (`test_motive_gains.BASE_WALL`).
BASE_WALL = 1_760_000_000.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def at_local(ts: float, *, days: int, hour: int, minute: int = 0) -> float:
    """`hour:minute` local, `days` after the local day `ts` falls on."""
    day = local_dt(ts, DEFAULT_TZ).date() + _dt.timedelta(days=days)
    return _dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp()


def sighting(store: Any, event: str, at: float) -> int:
    return int(store.append("ledger", {"source": correspond.PERCEPTION_SOURCE, "json": {
        "event": event, "at": iso(at), "key": KEY, "identity": "Ryan", "pid": "p456",
    }}, writer="perception.room"))


def left_at(store: Any) -> float:
    """Seed his leave at 22:00 local of `BASE_WALL`'s day; return its stamp."""
    left = at_local(BASE_WALL, days=0, hour=22)
    sighting(store, correspond.EV_LEAVE, left)
    return left


def resolved(store: Any, at: float, key: str, *, source: str = "url:example") -> int:
    return int(store.append("ledger", {"source": PASS_SOURCE, "json": {
        "event": "inner_life.resolved", "key": key, "source": source, "at": at,
    }}, writer="mind.inner_life"))


def stepped(store: Any, at: float) -> int:
    return int(store.append("ledger", {"source": goals.LEDGER_SOURCE, "json": {
        "event": goals.EVENT_STEP, "at": round(at, 3), "goal": "g1", "step": 1,
        "planned": 3, "by": "idle", "chars": 40, "topic_work": False,
    }}, writer=goals.WRITER))


def night_items(store: Any, now: float) -> list[dict[str, Any]]:
    return [r for r in agenda.load(store, now=now).get("items") or ()
            if r.get("origin") == correspond.ORIGIN]


def a_night(store: Any) -> tuple[float, float, list[int]]:
    """Leave, two resolutions and one step, the 03:40 pass. `(left, night, ids)`."""
    left = left_at(store)
    ids = [resolved(store, left + 1800.0, "curiosity.a"),
           resolved(store, left + 3600.0, "curiosity.b"),
           stepped(store, left + 5400.0)]
    night = at_local(left, days=1, hour=3, minute=40)
    out = correspond.compose(store, now=night)
    assert out["ok"], out
    return left, night, ids


# ------------------------------------------------------------ the constants


def test_THE_DUPLICATED_NAMES_ARE_HELD_EQUAL_and_the_slot_has_a_module():
    assert correspond.PERSON == intentions.MINT_PERSON
    assert (correspond.EV_ENTER, correspond.EV_LEAVE) == (intentions.EV_ENTER,
                                                          intentions.EV_LEAVE)
    #: BRIEF 451, landed: the enrichment step and the daily step, by goals' own names.
    assert correspond.STEP_EVENTS == ((goals.LEDGER_SOURCE, goals.EVENT_STEP),
                                      (goals.LEDGER_SOURCE, goals.EVENT_DAILY_STEP))
    assert correspond.RESOLVED_EVENTS == ((PASS_SOURCE, "inner_life.resolved"),)
    assert correspond.PASS_EVENT == (PASS_SOURCE, PASS_EVENT)
    #: BRIEF 450, landed: its pass row and the counts that say what changed.
    assert correspond.INTEREST_EVENTS == ((interests.LEDGER_SOURCE, interests.PASS_EVENT),)
    assert correspond.INTEREST_COUNTS == (interests.ADDED, interests.REINFORCED,
                                          interests.REVIVED, interests.FADED)
    assert correspond.BRIEFING_EVENT[0] == briefing.LEDGER_SOURCE
    #: The raise reads the words through the one resolver's bound.
    assert correspond.NOTE_CHARS == residents.NOTE_CHARS
    assert correspond.VISIT_SHELF_S == 6 * 3600.0
    #: THE RULING DROPPED STEP (3): no absence rule and no noon remain.
    assert not hasattr(correspond, "absence_shelf_s")
    assert not hasattr(correspond, "noon_after")
    assert agenda.VALUE_BY_ORIGIN[correspond.ORIGIN] == agenda.VALUE_BY_ORIGIN["ritual"] == 9.0
    assert correspond.ORIGIN in agenda.ORIGINS
    assert correspond.ORIGIN not in agenda.RAW_ORIGINS
    assert correspond.STORE_KEY in SELF_EXTRA_KEYS
    assert "correspond" in faculties.ENGINE_MODULES
    registered = {f.name: f for f in faculties.assemble(modules=("correspond",))}
    assert registered["correspond"].order == faculties.ORDER["correspond"] == 70


# ---------------------------------------------------- (1) and (2): the item


def test_TWO_RESOLUTIONS_AND_ONE_STEP_yield_ONE_night_item_citing_THREE_rows(store):
    left, night, ids = a_night(store)

    items = night_items(store, night)
    assert len(items) == 1, items
    item = items[0]
    assert item["id"] == correspond.IDENT
    assert item["value"] == 9.0
    assert item["store_key"] == correspond.STORE_KEY

    note = correspond.note(store)
    assert note["rows"] == sorted(ids) and note["things"] == 3
    assert note["counts"]["resolved"] == 2 and note["counts"]["steps"] == 1
    assert note["since"] == round(left, 3)
    text = note["text"]
    #: BRIEF 472: the rows are cited on the state row (`rows`, above), never in
    #: the text, which is what the robot says.
    assert "Rows" not in text and "Row " not in text, text
    assert 1 <= text.count(".") <= correspond.SENTENCES_MAX, text
    #: The raise's words are THIS row's, through the one resolver.
    assert residents.note_for_key(store, item["store_key"]) == text


def test_A_RESOLUTION_WITH_NO_SOURCE_and_a_row_BEFORE_HE_LEFT_are_not_the_nights(store):
    left = left_at(store)
    resolved(store, left - 600.0, "curiosity.before")
    resolved(store, left + 600.0, "curiosity.unsourced", source="")
    night = at_local(left, days=1, hour=3, minute=40)
    out = correspond.compose(store, now=night)
    assert out["things"] == 0 and out["item"] is False, out


def test_AN_EMPTY_NIGHT_yields_NO_item(store):
    left = left_at(store)
    night = at_local(left, days=1, hour=3, minute=40)
    out = correspond.compose(store, now=night)
    assert out["ok"] and out["things"] == 0 and out["item"] is False, out
    assert night_items(store, night) == []
    assert correspond.note(store)["text"] == ""
    assert correspond.agenda_items(store, now=night + 600.0) == []


def test_THE_SHELF_ENDS_SIX_HOURS_AFTER_HIS_FIRST_VISIT_not_at_a_clocks_noon(store):
    left, night, _ids = a_night(store)
    six = correspond.VISIT_SHELF_S

    def end(now: float) -> float:
        (item,) = night_items(store, now)
        return float(item["created_ts"]) + float(item["shelf_life_s"])

    #: Minted at 03:40 while he is away: six hours past the mint.
    assert end(night) == pytest.approx(night + six, abs=0.2)
    #: Still away past local noon and past the six hours: each collect
    #: re-offers it unspent, and it is the SAME item (one row, its first stamp).
    noon = at_local(left, days=1, hour=12)
    for now in (night + 3 * 3600.0, noon + 600.0, night + six + 3600.0):
        agenda.collect(store, now=now, writers=(correspond,), tz=DEFAULT_TZ)
        assert end(now) == pytest.approx(now + six, abs=0.2)
        assert night_items(store, now)[0]["created_ts"] == pytest.approx(night, abs=0.01)
    #: He comes back at 15:00 -- AFTER noon, which a clock's noon would have
    #: expired the note at: six hours from his entry, fixed.
    back = at_local(left, days=1, hour=15)
    sighting(store, correspond.EV_ENTER, back)
    agenda.collect(store, now=back + 600.0, writers=(correspond,), tz=DEFAULT_TZ)
    assert end(back + 600.0) == pytest.approx(back + six, abs=0.2)
    agenda.collect(store, now=back + six - 600.0, writers=(correspond,), tz=DEFAULT_TZ)
    assert end(back + six - 600.0) == pytest.approx(back + six, abs=0.2)
    #: Past that the sweep drops it and the writer offers nothing more.
    agenda.collect(store, now=back + six + 60.0, writers=(correspond,), tz=DEFAULT_TZ)
    assert night_items(store, back + six + 60.0) == []
    assert correspond.agenda_items(store, now=back + six + 60.0) == []


def test_A_VISIT_UNDER_WAY_AT_THE_PASS_counts_from_the_note(store):
    """He came in before 03:40 and is still here: six hours from the note."""
    left = left_at(store)
    resolved(store, left + 1800.0, "curiosity.a")
    sighting(store, correspond.EV_ENTER, left + 3600.0)
    night = at_local(left, days=1, hour=3, minute=40)
    correspond.compose(store, now=night)
    (item,) = night_items(store, night)
    assert float(item["created_ts"]) + float(item["shelf_life_s"]) == pytest.approx(
        night + correspond.VISIT_SHELF_S, abs=0.2)


def test_AN_INTEREST_PASS_AND_A_DAILY_STEP_are_the_nights(store, monkeypatch):
    """450's `interests.pass` row is stamped by the store's own `ts` (its `at`
    is the target date's noon, before he left); 451's `goals.step` is a step."""
    left = left_at(store)
    wall = [left + 7200.0]
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(wall[0]))
    noon_before = at_local(left, days=0, hour=12)
    passed = int(store.append("ledger", {"source": interests.LEDGER_SOURCE, "json": {
        "event": interests.PASS_EVENT, "at": noon_before, "ts": iso(noon_before),
        "added": 1, "reinforced": 2, "revived": 0, "faded": 1, "seen": 5,
    }}, writer=interests.WRITER))
    daily = int(store.append("ledger", {"source": goals.LEDGER_SOURCE, "json": {
        "event": goals.EVENT_DAILY_STEP, "at": round(left + 5400.0, 3), "goal": "g2",
    }}, writer=goals.WRITER))
    night = at_local(left, days=1, hour=3, minute=40)
    correspond.compose(store, now=night)
    note = correspond.note(store)
    assert note["counts"]["interests"] == 4 and note["counts"]["steps"] == 1, note
    assert note["rows"] == sorted([passed, daily])
    assert "changed 4 interests" in note["text"] and "took 1 step" in note["text"]


# ------------------------------------------------------- (4): the Self line


def self_lines(store: Any, *, now: float, visit_since: float, before: float) -> list[str]:
    state = {
        correspond.STORE_KEY: correspond.note(store),
        agenda.STATE: agenda.load(store, now=now),
        "mind.people": {"people": {"ryan": {"visit_since_ts": visit_since,
                                            "before_visit_ts": before}}},
        "room_now": {"ts": iso(now), "roster": [{"key": KEY, "identity": "Ryan"}]},
    }
    return [line for line in self_block.compose(state, now=now, tz=DEFAULT_TZ)
            if line.startswith("Overnight:")]


def test_THE_SELF_LINE_RENDERS_ON_THE_FIRST_VISIT_and_not_after_the_raise(store):
    left, _night, _ids = a_night(store)
    back = at_local(left, days=1, hour=8)
    sighting(store, correspond.EV_ENTER, back)
    now = back + 120.0

    assert self_lines(store, now=now, visit_since=back, before=left) == [
        "Overnight: 3 things; the note is on my agenda."]
    #: A LATER visit of the day is not the first: the sighting before it is
    #: after the note.
    second = back + 3 * 3600.0
    assert self_lines(store, now=second + 60.0, visit_since=second,
                      before=back + 1800.0) == []
    #: Raised: gone, on the same first visit.
    state = agenda.load(store, now=now)
    agenda.mark_raised(state, correspond.IDENT, now=now, tz=DEFAULT_TZ)
    assert agenda.save(store, state)
    assert self_lines(store, now=now + 30.0, visit_since=back, before=left) == []


def test_THE_SELF_LINE_IS_GONE_ONCE_THE_NOTE_EXPIRED(store):
    left, _night, _ids = a_night(store)
    back = at_local(left, days=1, hour=8)
    sighting(store, correspond.EV_ENTER, back)
    past = back + correspond.VISIT_SHELF_S + 300.0
    #: Before any sweep: the item is still listed and its shelf is spent.
    assert self_lines(store, now=past, visit_since=back, before=left) == []


def test_NO_SELF_LINE_AFTER_AN_EMPTY_NIGHT(store):
    left = left_at(store)
    night = at_local(left, days=1, hour=3, minute=40)
    correspond.compose(store, now=night)
    back = at_local(left, days=1, hour=8)
    assert self_lines(store, now=back + 120.0, visit_since=back, before=left) == []
