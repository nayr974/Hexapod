"""BRIEF 456: the night leaves a note.

**EVERY DAY HERE IS DERIVED FROM THE ROW THE TEST SEEDS.** The seed is his
`person.leave`; the night, the return and each noon are computed from that
row's own stamp in the robot's zone. No date literal.

**THE ROWS ARE THE WRITERS' SHAPES.** A resolution is `inner_life.resolved` on
`route` with `key` and `source`; a step is `goals.EVENT_STEP` on
`goals.LEDGER_SOURCE`; a pass is `mind.inner_life` on `route` with `effects`
counts. Each seeded row carries `at`, which goals' and the inner life's pass
rows do in production; the production resolution row is stamped by the store's
own `ts` column, which `correspond._at` reads when `at` is absent, and a test
cannot seed that column (the store sets it).

The four arms are the brief's: two resolutions and one step yield one night
item citing three rows and an empty night yields none; the item's shelf is
12:00 local of the return day; an IDEA minted in an absence outlives six hours
and one minted in a visit does not; the Self line renders on the first visit
and not after the raise.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.context import self_block
from brain.context.blocks import SELF_EXTRA_KEYS
from brain.mind_loop.inner_life import IDEA_SHELF_LIFE_S
from brain.mind_loop.inner_life import LEDGER_EVENT as PASS_EVENT
from brain.mind_loop.inner_life import LEDGER_SOURCE as PASS_SOURCE
from brain.store import Store

from mind import agenda, briefing, correspond, faculties, goals, intentions, residents
from mind.common import DEFAULT_TZ, iso, local_dt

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
    assert correspond.STEP_EVENTS == ((goals.LEDGER_SOURCE, goals.EVENT_STEP),)
    assert correspond.PASS_EVENT == (PASS_SOURCE, PASS_EVENT)
    assert correspond.BRIEFING_EVENT[0] == briefing.LEDGER_SOURCE
    assert correspond.IDEA_SHELF_S == IDEA_SHELF_LIFE_S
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
    for row_id in ids:
        assert str(row_id) in text, text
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


def test_THE_SHELF_ENDS_AT_NOON_LOCAL_OF_THE_DAY_HE_RETURNS(store):
    left, night, _ids = a_night(store)

    def shelf_end(now: float) -> float:
        (item,) = night_items(store, now)
        return float(item["created_ts"]) + float(item["shelf_life_s"])

    #: Minted at 03:40: the next local noon.
    assert shelf_end(night) == pytest.approx(at_local(left, days=1, hour=12), abs=0.2)
    #: He does not come back that morning: the noon rolls a day before it is
    #: reached, and the item is the SAME item (one row, its first stamp).
    late = at_local(left, days=1, hour=11, minute=30)
    agenda.collect(store, now=late, writers=(correspond,), tz=DEFAULT_TZ)
    assert shelf_end(late) == pytest.approx(at_local(left, days=2, hour=12), abs=0.2)
    assert night_items(store, late)[0]["created_ts"] == pytest.approx(night, abs=0.01)
    #: He returns at 08:00 the day after: 12:00 of THAT day, fixed.
    back = at_local(left, days=2, hour=8)
    sighting(store, correspond.EV_ENTER, back)
    agenda.collect(store, now=back + 600.0, writers=(correspond,), tz=DEFAULT_TZ)
    noon = at_local(left, days=2, hour=12)
    assert shelf_end(back + 600.0) == pytest.approx(noon, abs=0.2)
    #: Past that noon the sweep drops it and the writer offers nothing more.
    agenda.collect(store, now=noon + 60.0, writers=(correspond,), tz=DEFAULT_TZ)
    assert night_items(store, noon + 60.0) == []
    assert correspond.agenda_items(store, now=noon + 60.0) == []


# ------------------------------------------------- (3): an idea in an absence


def test_AN_IDEA_MINTED_IN_AN_ABSENCE_OUTLIVES_SIX_HOURS_and_one_in_a_visit_does_not(store):
    """The RULE (`correspond.absence_shelf_s`), driven through `agenda.sweep`.

    No production writer mints an IDEA's agenda item since brief 369, so the
    item here is the deliberation origin's, carrying the shelf the rule gives.
    """
    left = left_at(store)
    minted = left + 3 * 3600.0
    back = at_local(left, days=1, hour=8)
    assert back - minted > IDEA_SHELF_LIFE_S

    def alive(shelf_s: float, *, at: float) -> bool:
        state = agenda.empty_state()
        agenda.add(state, agenda.Item(subject="an idea", origin="deliberation",
                                      shelf_life_s=shelf_s), now=minted)
        agenda.sweep(state, now=at)
        return bool(state["items"])

    #: Still away seven hours on: not spent.
    seven = minted + 7 * 3600.0
    assert alive(correspond.absence_shelf_s(store, minted_at=minted, now=seven), at=seven)
    #: He returns: it lives to his return plus six hours and no longer.
    sighting(store, correspond.EV_ENTER, back)
    shelf = correspond.absence_shelf_s(store, minted_at=minted, now=back + 60.0)
    assert shelf == pytest.approx((back - minted) + IDEA_SHELF_LIFE_S)
    assert alive(shelf, at=back + IDEA_SHELF_LIFE_S - 60.0)
    assert not alive(shelf, at=back + IDEA_SHELF_LIFE_S + 60.0)
    #: Minted IN the visit: six hours from its minting, as before.
    in_visit = back + 1800.0
    assert correspond.absence_shelf_s(store, minted_at=in_visit,
                                      now=in_visit + 60.0) == IDEA_SHELF_LIFE_S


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
    past = at_local(left, days=1, hour=12, minute=5)
    #: Before any sweep: the item is still listed and its shelf is spent.
    assert self_lines(store, now=past, visit_since=back, before=left) == []


def test_NO_SELF_LINE_AFTER_AN_EMPTY_NIGHT(store):
    left = left_at(store)
    night = at_local(left, days=1, hour=3, minute=40)
    correspond.compose(store, now=night)
    back = at_local(left, days=1, hour=8)
    assert self_lines(store, now=back + 120.0, visit_since=back, before=left) == []
