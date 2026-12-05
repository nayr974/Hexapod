"""BRIEF 826: a person row nobody named is retired after the setting's days.

personality.md section 5 (the people it knows), from Ryan's "shouldn't these
unnamed records expire?". On gx10-1 12-05, 1,351 of 1,375 person rows were
live and 1,283 of them were `anon:` strangers nothing ever retired.

`mind.people_expiry` is the nightly leg (`people_expiry`): an `anon:` or `tr:`
row with no label, no `merged_into` and no `retired_reason`, last seen (its
`last_seen`, else its `ts`, and never before its bank's own `last_seen`) more
than `people.unnamed_expire_days` (30) note days before the leg's day, gets
`retired_reason = expired_unnamed_<day>`, and one `people` ledger row carries
the night's count. A retired row is out of every reader that lists, counts or
matches people.

EVERY DAY HERE IS DERIVED FROM THE ROW IT SEEDS: the rows are stamped from the
clock the suite runs under (shifted by `make test-clock`), and the leg's day
is that row's note day (`mind.daynotes`, 04:00 to 04:00 local) plus 31.
"""

from __future__ import annotations

import datetime as _dt
import struct
import time
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ

from mind import becoming
from tests.rules.live_state import no_live_state_dir  # noqa: F401

DAY_S = 86400.0
WRITER = "perception.room"

#: `sqlite_stat1` for `entities` on gx10-1, read 12-05 (mode=ro), as 824 pins.
LIVE_STAT1 = (
    ("entities", "entities_kind_last_seen", "366400 183200 2"),
    ("entities", "entities_face_person", "366400 697"),
    ("entities", "entities_kind", "366400 183200"),
    ("entities", "sqlite_autoindex_entities_1", "366400 1"),
)


def _iso(ts: float) -> str:
    return _dt.datetime.fromtimestamp(ts, _dt.UTC).isoformat(timespec="milliseconds") \
        .replace("+00:00", "Z")


def _day_of(ts: float) -> _dt.date:
    """The robot's day (04:00 to 04:00 local) the stamp falls in."""
    local = _dt.datetime.fromtimestamp(ts, ZoneInfo(DEFAULT_TZ))
    return (local - _dt.timedelta(hours=4)).date()


def _bank(store: Store, key: str, seen: float, value: float = 0.25) -> None:
    store.set("face_prototypes", f"{key}#0", {
        "person_key": key, "prototype_index": 0,
        "embedding": struct.pack("<512f", *([value] * 512)),
        "first_seen": _iso(seen), "last_seen": _iso(seen)}, writer="perception.persons")


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _seed(store: Store) -> tuple[float, _dt.date]:
    """The night's table. Returns the old sighting and the leg's day, derived
    from it: the old rows' note day plus 31."""
    seen = time.time()
    leg_day = _day_of(seen) + _dt.timedelta(days=31)
    # Seen 31 days before the leg's day: retired.
    store.set("entities", "anon:0a0a0a", {"kind": "person", "face_person_id": "0a0a0a",
                                          "last_seen": _iso(seen)}, writer=WRITER)
    _bank(store, "anon:0a0a0a", seen)
    # A track row with no `last_seen` at all: its `ts` (now, the old day).
    store.set("entities", "tr:7c7c7c", {"kind": "person"}, writer=WRITER)
    # Seen 29 days before the leg's day: stays.
    recent = seen + 2 * DAY_S
    assert (leg_day - _day_of(recent)).days <= 29
    store.set("entities", "anon:2b2b2b", {"kind": "person", "face_person_id": "2b2b2b",
                                          "last_seen": _iso(recent)}, writer=WRITER)
    # Its row is old, but its face bank was seen inside the window: stays.
    store.set("entities", "anon:3c3c3c", {"kind": "person", "face_person_id": "3c3c3c",
                                          "last_seen": _iso(seen)}, writer=WRITER)
    _bank(store, "anon:3c3c3c", seen + 25 * DAY_S)
    # A named row and a merged row, as old as the oldest: never touched.
    store.set("entities", "id:Olga", {"kind": "person", "label": "Olga",
                                      "face_person_id": "4d4d4d", "enrolled_by": "console",
                                      "last_seen": _iso(seen)}, writer="brain.console")
    store.set("entities", "anon:4d4d4d", {"kind": "person", "face_person_id": "4d4d4d",
                                          "merged_into": "id:Olga", "last_seen": _iso(seen)},
              writer=WRITER)
    _bank(store, "anon:4d4d4d", seen, value=0.5)
    return seen, leg_day


def _row(store: Store, key: str) -> dict:
    row = store.get("entities", key)
    assert row is not None, key
    return row


# ================================================================ the leg


def test_a_stranger_seen_31_days_before_is_retired_and_29_days_before_is_not(store):
    from mind import people_expiry

    _seen, leg_day = _seed(store)
    out = people_expiry.nightly(store, None, leg_day)
    reason = f"expired_unnamed_{leg_day.isoformat()}"
    assert out["ok"] is True and out["retired"] == 2, out
    assert out["by_prefix"] == {"anon:": 1, "tr:": 1}
    assert _row(store, "anon:0a0a0a")["retired_reason"] == reason
    assert _row(store, "tr:7c7c7c")["retired_reason"] == reason
    assert _row(store, "anon:2b2b2b")["retired_reason"] is None
    assert _row(store, "anon:3c3c3c")["retired_reason"] is None, "its bank was seen"
    assert out["stay"] == {"anon:": 2, "tr:": 0}
    #: The retirement is the one column: no delete, the row and its bank stay.
    assert _row(store, "anon:0a0a0a")["face_person_id"] == "0a0a0a"
    assert store.query("face_prototypes", where={"person_key": "anon:0a0a0a"})
    #: One ledger row for the night, with the count.
    rows = store.query("ledger", where={"source": "people",
                                        "event": people_expiry.LEDGER_EVENT})
    assert len(rows) == 1 and rows[0]["json"]["retired"] == 2
    assert rows[0]["json"]["day"] == leg_day.isoformat()


def test_a_named_and_a_merged_row_are_untouched_whatever_their_age(store):
    from mind import people_expiry

    _seen, leg_day = _seed(store)
    before = {k: _row(store, k) for k in ("id:Olga", "anon:4d4d4d")}
    #: A year past the window, and at the setting's ceiling.
    people_expiry.nightly(store, None, leg_day + _dt.timedelta(days=365))
    for key, row in before.items():
        assert _row(store, key) == row, key


def test_the_leg_is_idempotent(store):
    from mind import people_expiry

    _seen, leg_day = _seed(store)
    people_expiry.nightly(store, None, leg_day)
    after_first = {r["key"]: r for r in store.query("entities", where={"kind": "person"})}
    again = people_expiry.nightly(store, None, leg_day)
    assert again["retired"] == 0
    assert {r["key"]: r for r in store.query("entities", where={"kind": "person"})} \
        == after_first
    rows = store.query("ledger", where={"source": "people",
                                        "event": people_expiry.LEDGER_EVENT})
    assert len(rows) == 1, "one ledger row for the night"


def test_the_days_are_a_console_setting_read_live(store):
    from brain.console import knobs

    from mind import people_expiry
    from perception import persons

    spec = knobs.CATALOGUE_BY_NAME["people.unnamed_expire_days"]
    assert spec.value == people_expiry.EXPIRE_DAYS == 30
    assert knobs.public({"key": spec.name, "value": 30})["live"] is True
    #: The floor is above the anonymous ledger's drop, so a row retires only
    #: once its pid cannot be matched again.
    assert spec.min == people_expiry.EXPIRE_DAYS_MIN > persons.TTL_DAYS
    assert people_expiry.expire_days(store) == 30
    _seen, leg_day = _seed(store)
    store.set("knobs", spec.name, {"value": 40}, writer="brain.console")
    assert people_expiry.expire_days(store) == 40
    assert people_expiry.nightly(store, None, leg_day)["retired"] == 0
    store.set("knobs", spec.name, {"value": 1}, writer="brain.console")
    assert people_expiry.expire_days(store) == people_expiry.EXPIRE_DAYS_MIN


def test_the_leg_is_a_registered_nightly_faculty():
    from mind import faculties

    live = {f.name: f for f in faculties.assemble()}
    assert "people_expiry" in live and live["people_expiry"].timeout_s == 60.0
    assert faculties.skipped() == {}


# ===================================================== every reader skips it


def _retired_table(store: Store) -> tuple[float, str]:
    """A named person in the room now, and a stranger retired as the leg
    retires one: no label, no pointer, the reason, and no `last_seen`."""
    now = time.time()
    store.set("entities", "id:Ryan", {"kind": "person", "label": "Ryan",
                                      "face_person_id": "a1a1a1", "last_seen": _iso(now)},
              writer="brain.console")
    _bank(store, "anon:a1a1a1", now)
    reason = f"expired_unnamed_{_day_of(now).isoformat()}"
    store.set("entities", "tr:e0e0e0", {"kind": "person"}, writer=WRITER)
    store.set("entities", "tr:e0e0e0", {"kind": "person", "retired_reason": reason},
              writer="mind.people_expiry")
    store.set("entities", "anon:e1e1e1", {"kind": "person", "face_person_id": "e1e1e1",
                                          "last_seen": _iso(now - 40 * DAY_S)}, writer=WRITER)
    store.set("entities", "anon:e1e1e1", {"kind": "person", "retired_reason": reason},
              writer="mind.people_expiry")
    _bank(store, "anon:e1e1e1", now - 40 * DAY_S, value=0.75)
    return now, reason


def test_the_gallery_does_not_load_a_retired_strangers_bank(store):
    from perception import gallery as gallery_mod

    _retired_table(store)
    gallery = gallery_mod.load_gallery(store.query)
    assert sorted(gallery.keys()) == ["id:Ryan"]
    assert "anon:e1e1e1" not in gallery.retired and "tr:e0e0e0" not in gallery.retired


def test_the_roster_does_not_see_a_retired_row(store):
    from brain.context import blocks

    now, _reason = _retired_table(store)
    rows = {r["key"]: r for r in store.query("entities", where={"kind": "person"})}
    assert blocks._roster_admits(rows["id:Ryan"], now=now, present_s=blocks.ROOM_PRESENT_S)
    #: No `last_seen` is "unstamped, not old" to the roster; retired is retired.
    assert not blocks._roster_admits(rows["tr:e0e0e0"], now=now,
                                     present_s=blocks.ROOM_PRESENT_S)


def test_the_digests_roster_does_not_see_a_retired_row(store):
    now, _reason = _retired_table(store)
    names = [r["name"] for r in becoming._corpus_roster(store, _day_of(now), DEFAULT_TZ)]
    assert names == ["Ryan"], names


def test_the_people_page_does_not_list_it(store):
    from brain.console import perception_views

    now, _reason = _retired_table(store)
    listed = [r["key"] for r in perception_views.people(store, now=now)]
    assert listed == ["id:Ryan"], listed


def test_the_people_count_does_not_count_it(store):
    from brain.console import overview_views

    now, _reason = _retired_table(store)
    body = overview_views.overview(store, now=now)
    assert body["remember"]["people_n"] == 1


# ======================================================== no resurrection


def test_a_retired_row_is_never_resurrected_and_a_returning_face_is_new(store):
    """Perception writes the `anon:<pid>` key (`persons_store.save`) and the
    room writes the row's sighting (`room._set_entity`), and neither can clear
    the retirement: `Store.set` writes only the columns it is given and
    `retired_reason` is not perception's to write. And the face is not that
    pid again: the anonymous ledger's loader does not restore a bank unseen for
    its 14 days, so a face back after the setting is a new pid."""
    from brain.store.acl import PERCEPTION, WriteRefused
    from perception.persons import AnonLedger
    from perception.persons_store import LedgerStore

    now, reason = _retired_table(store)
    store.set("entities", "anon:e1e1e1", {"kind": "person", "face_person_id": "e1e1e1"},
              writer="perception.persons")
    store.set("entities", "anon:e1e1e1", {"kind": "person", "last_seen": _iso(now),
                                          "confidence": 0.9, "source": "head"},
              writer=WRITER)
    assert _row(store, "anon:e1e1e1")["retired_reason"] == reason
    with pytest.raises(WriteRefused):
        PERCEPTION.check("set", {"table": "entities", "key": "anon:e1e1e1",
                                 "value": {"kind": "person", "retired_reason": None},
                                 "writer": WRITER})

    class Sink:
        def set(self, table, key, value, *, writer):
            store.set(table, key, value, writer=writer)

        def get(self, table, key):
            return store.get(table, key)

        def query(self, table, where=None, order=None, limit=None):
            return store.query(table, where, order, limit)

    ledger = AnonLedger()
    LedgerStore(Sink(), wall=lambda: now).load(ledger, 5.0)
    assert "e1e1e1" not in ledger.persons
    assert "a1a1a1" in ledger.persons


# ====================================================== the gallery's read


def _plan(store: Store, where: dict) -> str:
    info = store._table("entities")
    clauses, params, _matched, _k = store._where(info, where, None)
    sql = f"SELECT {info.select} FROM entities WHERE " + " AND ".join(clauses)
    return " | ".join(r[3] for r in store._conn.execute("EXPLAIN QUERY PLAN " + sql, params))


@pytest.mark.parametrize("stats", ["no_stat1", "live_stat1"])
def test_the_gallerys_retired_read_is_a_SEARCH_of_its_own_index(tmp_path, stats):
    from perception import gallery as gallery_mod

    with Store.open(tmp_path / "hexapod.db") as handle:
        now = time.time()
        for n in range(200):
            handle.set("entities", f"anon:{n:06x}", {"kind": "person",
                                                     "last_seen": _iso(now)}, writer=WRITER)
        handle.set("entities", "anon:0000ff", {"kind": "person", "merged_into": "id:Ryan"},
                   writer="brain.console")
        if stats == "live_stat1":
            conn = handle._conn
            conn.execute("ANALYZE")
            conn.execute("DELETE FROM sqlite_stat1")
            conn.executemany("INSERT INTO sqlite_stat1 (tbl, idx, stat) VALUES (?, ?, ?)",
                             LIVE_STAT1)
            conn.execute("ANALYZE sqlite_schema")
        plan = _plan(handle, gallery_mod.RETIRED_PERSON_WHERE)
        assert plan == ("SEARCH entities USING INDEX entities_person_merged "
                        "(kind=? AND merged_into>?)"), plan
