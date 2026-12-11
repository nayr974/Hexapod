"""BRIEF 941 (a), decision 393: THE ROSTER reads standing people only.

`assembly.scan_entities`' person read took the newest `PERSON_SCAN` (12)
person rows whatever they were, and gx10-1 holds 53 standing people beside
1,329 merged or retired (940's census, 12-11): a burst of retirements newer
than a standing person filled the LIMIT and pushed the live person off the
roster. The read now carries `retired_mark` (`coalesce(merged_into, '') ||
coalesce(retired_reason, '')`, `brain.store.store._EXPR_COLUMNS`) = '' and
SEARCHes migration 0034's `entities_person_standing (kind, mark, last_seen)`,
so a merged or retired row never sits inside the LIMIT and the read walks no
dead row. Nothing is deleted: the gallery's retired read is unchanged.
"""

from __future__ import annotations

import pathlib

from brain.context.assembly import PERSON_SCAN, scan_entities
from brain.store import Store

from tests.rules.test_393_the_roster_read_is_a_range_read import _entity_reads

WRITER = "perception.room"


def _person(store, key: str, at: str, **extra) -> None:
    store.set("entities", key, {"kind": "person", "label": None, "last_seen": at, **extra},
              writer=WRITER)


def _seed(store, dead: int = PERSON_SCAN) -> None:
    _person(store, "id:ryan", "2026-12-10T10:00:00.000Z", label="Ryan")
    for i in range(dead):
        extra = ({"merged_into": "id:ryan"} if i % 2 else
                 {"retired_reason": "expired"})
        _person(store, f"anon:dead{i:02d}", f"2026-12-10T11:{i:02d}:00.000Z", **extra)


def test_twelve_dead_rows_newer_than_a_standing_person_leave_him_on_the_roster(
        tmp_path: pathlib.Path) -> None:
    """RED before 941 (a): the twelve newest person rows were the dead ones."""
    with Store.open(tmp_path / "roster-941a.db") as store:
        _seed(store)
        persons = [r for r in scan_entities(store) if r["kind"] == "person"]
        assert [r["key"] for r in persons] == ["id:ryan"]


def test_the_person_read_walks_no_dead_row(tmp_path: pathlib.Path) -> None:
    """The plan is a SEARCH of the standing index with no sort, and the read
    hands back no dead row however many there are."""
    with Store.open(tmp_path / "roster-plan-941a.db") as store:
        _seed(store, dead=200)
        seen = _entity_reads(store, lambda: scan_entities(store))
        person_sql = [s for s in seen if "'person'" in s]
        assert person_sql, seen
        plan = [r[3] for r in store._conn.execute("EXPLAIN QUERY PLAN " + person_sql[0])]
        assert any("entities_person_standing" in step for step in plan), plan
        assert not any("TEMP B-TREE" in step for step in plan), plan
        dead = store.query("entities", where={"kind": "person",
                                              "merged_into": {">": ""}})
        assert len(dead) == 100, "the dead rows were not kept"
