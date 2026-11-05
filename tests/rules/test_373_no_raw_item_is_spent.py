"""BRIEF 373: no raw item is spent, whenever it was written.

THE CAUSE, read-only off the live store on 2026-11-05: three `agenda.raised`
rows of origin `reverie` (ledger ids 4804028, 4807425, 4809130) landed after
369 went live at 18:47:55Z. Their `agenda.created` rows are 4523159, 4523378
and 4523758, 2026-11-04 12:11-13:31Z, on reverie's two-day shelf, and no
`agenda.created` of origin loom, reverie or inner_life follows 18:47:55Z. So
(a): items written BEFORE 369 persisted in `state.mind.agenda` and `due`
spent them; no path writes them now.

Pinned here, each arm seen to fail on c06d7018:

* the three live-shaped refs, seeded from the real rows' fields and their own
  created-to-raised gaps, are never due and never a candidate;
* a pre-369 loom, reverie or inner_life item is kept in state, marked
  `superseded: topic` with ONE lifecycle row, and its text joins its topic
  (a re-derivation is `rederived`, not work);
* a `topic` item on the same subject is due as before, and intention, goal,
  relief and deliberation items are untouched;
* `collect` and `offer` refuse a raw-origin item, and the writer tuple
  (311/324's pin) holds no raw origin;
* `/health.mind.agenda` counts `superseded`.
"""

from __future__ import annotations

import datetime as _dt
import time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from mind.candidates import ref_for

from mind import agenda, residents, topics

TZ = "America/Vancouver"
DAY = 86400.0
HIS = ("voice", "web")


def _noon(at: float) -> float:
    zone = ZoneInfo(TZ)
    day = _dt.datetime.fromtimestamp(at, zone).date()
    return _dt.datetime.combine(day, _dt.time(12, 0), tzinfo=zone).timestamp()


NOW = _noon(time.time())

#: THE THREE LIVE ROWS, as `state.mind.agenda` holds them and as the ledger
#: dated them: (arm id, topic_key, the item's own created_ts, the at of its
#: post-369 `agenda.raised`). Only the GAPS are used; every time below is NOW
#: plus the row's own offset from the last raise.
LIVE = (
    ("reverie-1a1a678fc3c", "6592758405683f2b", 1793794317.148, 1793915856.091),
    ("reverie-1a1a68fdf9f", "466495a4363a9088", 1793796117.294, 1793914292.196),
    ("reverie-1a1a6bda661", "209b4a44f8f0d315", 1793799117.664, 1793915229.142),
)
LIVE_REFS = {"af590fad3f9cf54c", "ff4aedf6c517ffec", "be65995687133868"}
SHIFT = NOW - max(r[3] for r in LIVE)

QUESTIONS = {
    "reverie-1a1a678fc3c": "Whether the kettle's click and the fridge hum share a key.",
    "reverie-1a1a68fdf9f": "Why the evening light through the blinds lands in stripes.",
    "reverie-1a1a6bda661": "What the record shelf would sound like played in order.",
}


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def _arm(store, arm_id: str, question: str, *, at: float, faculty: str = "reverie") -> str:
    return residents.arm_curiosity(
        store, now=at, faculty=faculty, kind=faculty, arm_id=arm_id, question=question,
        watch_terms=["kettle"], refractory_s=600.0, expires_in_s=5 * DAY)


def _raw_item(origin: str, key: str, *, topic_key: str = "") -> agenda.Item:
    """An item as loom's builder wrote it before 369 (`loom.agenda_items`)."""
    return agenda.Item(subject=key.replace(".", " ").replace("-", " "),
                       origin=origin, best_moment=agenda.MOMENT_ATTENTIVE,
                       why=origin, store_key=key, topic_key=topic_key)


def _seed(store, rows: list[dict[str, Any]]) -> None:
    """A state row as a pre-369 build left it, written past `load`."""
    state = agenda.empty_state()
    state["items"] = rows
    agenda.save(store, state)


def _stored(store) -> list[dict[str, Any]]:
    return list((store.get("state", agenda.STATE) or {}).get("json", {}).get("items") or ())


def _ledger(store, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": "social"},
                                          order="id asc")
            if (r.get("json") or {}).get("event") == event]


def _load(store, at: float) -> dict[str, Any]:
    """`load` on the clock of the seeded rows. The pre-373 `load` took no
    clock, and calling it bare there is what lets an arm fail on the defect
    (the item is due) rather than on the signature."""
    try:
        return agenda.load(store, now=at)
    except TypeError:
        return agenda.load(store)


def _due(store, at: float, present: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    return agenda.due(_load(store, at), now=at,
                      moment=agenda.MOMENT_ATTENTIVE, present=present, tz=TZ)


def _seed_live(store) -> list[tuple[str, float]]:
    rows, raises = [], []
    for arm_id, topic_key, created, raised in LIVE:
        key = _arm(store, arm_id, QUESTIONS[arm_id], at=created + SHIFT)
        item = _raw_item("reverie", key, topic_key=topic_key)
        row = item.as_row(now=created + SHIFT)
        row.pop(agenda.FAMILY_FIELD, None)
        rows.append(row)
        raises.append((row["id"], raised + SHIFT))
    _seed(store, rows)
    return raises


# --------------------------------------------- the three live-shaped refs


def test_the_THREE_LIVE_reverie_refs_are_never_due_and_each_is_superseded_ONCE(store):
    raises = _seed_live(store)
    assert {ref_for(ident) for ident, _at in raises} == LIVE_REFS
    assert {ident for ident, _at in raises} == {
        f"reverie:-:curiosity reverie {arm.split('-')[1]}" for arm, *_ in LIVE}
    for ident, at in raises:
        assert [r["id"] for r in _due(store, at)] == [], ident
        row = next(r for r in _load(store, at)["items"] if r["id"] == ident)
        assert agenda.to_candidate(row, now=at) is None
    # still in state, every one, and marked
    kept = {r["id"]: r for r in _stored(store)}
    assert set(kept) == {ident for ident, _at in raises}
    assert {r[agenda.SUPERSEDED_FIELD] for r in kept.values()} == {topics.ORIGIN}
    # ONE lifecycle row each, though `load` ran six times
    rows = _ledger(store, agenda.EVENT_SUPERSEDED)
    assert sorted(r["agenda_ref"] for r in rows) == sorted(LIVE_REFS)
    assert {r["origin"] for r in rows} == {"reverie"}
    # the arm's own words re-derive its own topic: `rederived`, not work
    for r in kept.values():
        assert r[agenda.SUPERSEDED_TOPIC_FIELD] == r["store_key"]
        assert r[agenda.SUPERSEDED_WORK_FIELD] == topics.STATE_REDERIVED
        topic = residents._raw(store, r["store_key"])
        assert topics.work_count(topic) == 0
        assert int(topic[topics.REDERIVED_FIELD]) == 1


# ---------------------------------------- one origin at a time, and its join


@pytest.mark.parametrize("origin", ("loom", "reverie", "inner_life"))
def test_a_PRE_369_raw_item_yields_no_candidate_one_superseded_row_and_stays(store, origin):
    seeded = NOW - 3600.0
    topic = _arm(store, f"{origin}-373", "Whether the kettle's click and the fridge "
                 "hum share a key.", at=seeded - 60.0,
                 faculty="loom" if origin == "inner_life" else origin)
    if origin == "inner_life":
        # an IDEA's item: no key, its subject is the idea's own line
        item = agenda.Item(subject="whether the kettle click and fridge hum share a key",
                           origin=origin, best_moment=agenda.MOMENT_ATTENTIVE)
    else:
        item = _raw_item(origin, topic)
    _seed(store, [item.as_row(now=seeded)])
    assert _due(store, NOW) == []
    row = _stored(store)[0]
    assert row["id"] == item.ident()
    assert agenda.to_candidate(row, now=NOW) is None
    assert row[agenda.SUPERSEDED_FIELD] == topics.ORIGIN
    assert row[agenda.SUPERSEDED_TOPIC_FIELD] == topic
    assert row[agenda.SUPERSEDED_WORK_FIELD] == topics.STATE_REDERIVED
    assert [r["agenda_ref"] for r in _ledger(store, agenda.EVENT_SUPERSEDED)] == [
        ref_for(item.ident())]
    assert agenda.collect(store, now=NOW + 600.0, writers=(), tz=TZ,
                          his_sources=HIS)["items"] == 1
    assert len(_ledger(store, agenda.EVENT_SUPERSEDED)) == 1


def test_a_join_that_ADDS_something_is_work_on_the_topic_it_was_merged_into(store):
    seeded = NOW - 3600.0
    held = _arm(store, "loom-373h", "Whether the kettle click and fridge hum share a key.",
                at=seeded - 120.0, faculty="loom")
    dup = _arm(store, "reverie-373d", "The kettle click, the fridge hum, and the "
               "radiator ticking all settle into one chord at night.", at=seeded - 60.0)
    raw = residents._raw(store, dup)
    raw[topics.MERGED_INTO_FIELD] = held
    residents._write(store, dup, raw)
    _seed(store, [_raw_item("reverie", dup).as_row(now=seeded)])
    row = _load(store, NOW)["items"][0]
    assert row[agenda.SUPERSEDED_TOPIC_FIELD] == held
    assert row[agenda.SUPERSEDED_WORK_FIELD] == topics.STATE_WORK
    assert topics.work_count(residents._raw(store, held)) == 1


# ------------------------------------------------- the states kept apart


def test_a_TOPIC_item_on_the_same_subject_is_due_and_OTHER_origins_are_unchanged(store):
    seeded = NOW - 3600.0
    key = _arm(store, "reverie-373t", "Whether the kettle's click and the fridge hum "
               "share a key.", at=seeded - 60.0)
    for n, text in enumerate(("The kettle clicks near B flat.",
                              "The fridge compressor hums close to 120 hertz.")):
        assert topics.note_work(store, key, text, kind=topics.KIND_DETAIL,
                                now=seeded + n, pass_id=f"p{n}") == topics.STATE_WORK
    others = [agenda.Item(subject=f"a {o} want", origin=o,
                          best_moment=agenda.MOMENT_ATTENTIVE)
              for o in ("intention", "goal", "relief", "deliberation")]
    _seed(store, [_raw_item("reverie", key).as_row(now=seeded),
                  *(i.as_row(now=seeded) for i in others)])
    agenda.collect(store, now=seeded + 60.0, writers=(topics,), tz=TZ, his_sources=HIS)
    due = {r["origin"] for r in _due(store, seeded + 120.0)}
    assert due == {topics.ORIGIN, "intention", "goal", "relief", "deliberation"}
    by_origin = {r["origin"]: r for r in _stored(store)}
    assert by_origin["reverie"][agenda.SUPERSEDED_FIELD] == topics.ORIGIN
    for origin in (topics.ORIGIN, "intention", "goal", "relief", "deliberation"):
        assert agenda.SUPERSEDED_FIELD not in by_origin[origin], origin


# ----------------------------------------------- the writers cannot reopen it


class _RawWriter:
    """A writer that offers what loom's builder still builds."""

    def __init__(self, item: agenda.Item) -> None:
        self.item = item

    def agenda_items(self, store, *, now, tz):
        return [self.item]


def test_COLLECT_and_OFFER_refuse_a_raw_origin_item(store):
    key = _arm(store, "loom-373w", "Whether the kettle's click and the fridge hum "
               "share a key.", at=NOW - 60.0, faculty="loom")
    row = agenda.collect(store, now=NOW, writers=(_RawWriter(_raw_item("loom", key)),),
                         tz=TZ, his_sources=HIS)
    assert row["added"] == 0 and row["items"] == 0
    assert _stored(store) == []
    ref, created = agenda.offer(store, _raw_item("reverie", key), now=NOW)
    assert (ref, created) == (None, False)
    assert _stored(store) == []
    assert _ledger(store, agenda.EVENT_CREATED) == []


# ------------------------------------------------------------ (3) health


def test_HEALTH_counts_the_superseded_items(store):
    raises = _seed_live(store)
    at = max(a for _i, a in raises)
    got = agenda.health(store, now=at, tz=TZ)
    assert set(got) == set(agenda.HEALTH_KEYS)
    assert got["superseded"] == 3 and got["items"] == 3
    mind = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, tz=TZ), clock=lambda: at)
    assert mind.health()["agenda"] == got
