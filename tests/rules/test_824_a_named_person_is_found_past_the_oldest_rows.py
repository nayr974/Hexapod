"""BRIEF 824: a named person is found wherever their row is in `entities`.

personality.md section 5 (the people it knows). Every reader of a person's
name off `entities` read `kind = 'person'` with a LIMIT and no order (or
`id asc`), which is the OLDEST rows. On gx10-1 12-05 there were 1,375 person
rows (1,283 `anon:` strangers, 90 `tr:` rows, two named): id:Ryan at row 102,
id:Siddhang at row 998. `roster_keys_for("Siddhang")` read the first 500 and
returned [], and the face gallery (the 500 oldest, `id asc`) never held his
row, so his pid and his bank were never his.

The fixture is that table's shape: 1,375 person rows, the two named rows at
102 and 998, a `tr:` row labelled with his name past them, the rest nameless.
The plan is pinned twice: on a store with no `sqlite_stat1` (the tree never
runs `ANALYZE`) and on the live `sqlite_stat1` rows of `entities`, read from
gx10-1 12-05 (which carry no row for the new index until an `ANALYZE`).
"""

from __future__ import annotations

import datetime as _dt
import struct
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ

from mind import becoming, people
from perception import gallery as gallery_mod
from tests.rules.live_state import no_live_state_dir  # noqa: F401

PERSON_ROWS = 1375
RYAN_AT = 102
SIDDHANG_AT = 998
#: A `tr:` row someone labelled with his name, past both named rows.
TRACK_AT = 1200
#: His bank's anonymous row, retired into his named row, past the 500th.
SIDDHANG_BANK_AT = 640

#: The one sighting the day tests read, and the stamp every other row carries
#: (a year before it). The day is derived from this row, not typed.
SEEN_TS = 1_790_000_000.0
OLD_TS = SEEN_TS - 365 * 86400.0

#: `sqlite_stat1` for `entities` on gx10-1, read 12-05 (mode=ro).
LIVE_STAT1 = (
    ("entities", "entities_kind_last_seen", "366400 183200 2"),
    ("entities", "entities_face_person", "366400 697"),
    ("entities", "entities_kind", "366400 183200"),
    ("entities", "sqlite_autoindex_entities_1", "366400 1"),
)


def _iso(ts: float) -> str:
    return _dt.datetime.fromtimestamp(ts, _dt.UTC).isoformat(timespec="milliseconds") \
        .replace("+00:00", "Z")


def _row_at(position: int) -> tuple[str, dict]:
    """The row written at `position` (1-based, so it is that `id`)."""
    payload: dict = {"kind": "person", "last_seen": _iso(OLD_TS)}
    if position == RYAN_AT:
        return "id:Ryan", {**payload, "label": "Ryan", "face_person_id": "a1a1a1"}
    if position == SIDDHANG_AT:
        return "id:Siddhang", {**payload, "label": "Siddhang", "face_person_id": "5d5d5d",
                               "last_seen": _iso(SEEN_TS)}
    if position == SIDDHANG_BANK_AT:
        return "anon:5d5d5d", {**payload, "face_person_id": "5d5d5d",
                               "merged_into": "id:Siddhang"}
    if position == TRACK_AT:
        return "tr:t998", {**payload, "label": "Siddhang"}
    if position % 15 == 0:
        return f"tr:t{position}", payload
    return f"anon:{position:06x}", {**payload, "face_person_id": f"{position:06x}"}


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("824") / "hexapod.db"
    with Store.open(path) as handle:
        for position in range(1, PERSON_ROWS + 1):
            key, payload = _row_at(position)
            handle.set("entities", key, payload, writer="perception")
        #: One prototype in each named person's bank, under the anonymous key
        #: the bank never moves off (migration 0012).
        for pid, value in (("a1a1a1", 0.25), ("5d5d5d", 0.5)):
            handle.set("face_prototypes", f"anon:{pid}#0", {
                "person_key": f"anon:{pid}", "prototype_index": 0,
                "embedding": struct.pack("<512f", *([value] * 512))}, writer="perception")
        yield handle


def _plan(store: Store, where: dict) -> str:
    """The plan of `Store.query("entities", where=where)` as the store builds it:
    its own `WHERE` clauses and bound parameters, so the `kind` is a bound
    value exactly as the store sends it."""
    info = store._table("entities")
    clauses, params, _matched, _k = store._where(info, where, None)
    sql = f"SELECT {info.select} FROM entities WHERE " + " AND ".join(clauses)
    return " | ".join(r[3] for r in store._conn.execute("EXPLAIN QUERY PLAN " + sql, params))


def test_the_fixture_is_the_live_shape(store):
    """The control: the named rows are where gx10-1's are, by id."""
    rows = store.query("entities", where={"kind": "person"})
    assert len(rows) == PERSON_ROWS
    by_key = {r["key"]: r["id"] for r in rows}
    assert by_key["id:Ryan"] == RYAN_AT and by_key["id:Siddhang"] == SIDDHANG_AT
    #: And an unordered read with the old limit really does stop short of him.
    assert "id:Siddhang" not in {r["key"] for r in
                                 store.query("entities", where={"kind": "person"}, limit=500)}


def test_a_named_row_at_998_of_1375_is_found(store):
    assert people.roster_keys_for(store, "Siddhang") == ["id:Siddhang"]
    assert people.roster_key_for(store, "siddhang") == ("id:Siddhang", "")
    #: And the old one still is.
    assert people.roster_keys_for(store, "Ryan") == ["id:Ryan"]


def test_the_named_read_returns_the_named_rows_and_no_track_or_stranger(store):
    """Only the labelled person rows with a non-`tr:` key: the `tr:` row that
    carries his name is not returned, and no nameless stranger is."""
    keys = [r["key"] for r in people.named_person_rows(store)]
    assert keys == ["id:Ryan", "id:Siddhang"]


@pytest.mark.parametrize("stats", ["no_stat1", "live_stat1"])
def test_the_named_read_is_a_SEARCH_of_the_partial_index(tmp_path, stats):
    """The plan, on a store as the tree leaves it and on gx10-1's statistics."""
    with Store.open(tmp_path / "hexapod.db") as handle:
        for position in range(1, 200):
            key, payload = _row_at(position)
            handle.set("entities", key, payload, writer="perception")
        handle.set("entities", "obj:cup", {"kind": "object", "label": "cup"}, writer="t")
        if stats == "live_stat1":
            conn = handle._conn
            conn.execute("ANALYZE")
            conn.execute("DELETE FROM sqlite_stat1")
            conn.executemany("INSERT INTO sqlite_stat1 (tbl, idx, stat) VALUES (?, ?, ?)",
                             LIVE_STAT1)
            conn.execute("ANALYZE sqlite_schema")
            assert conn.execute("SELECT count(*) FROM sqlite_stat1").fetchone()[0] == 4
        for where in (people.NAMED_PERSON_WHERE, gallery_mod.NAMED_PERSON_WHERE):
            plan = _plan(handle, where)
            assert plan == ("SEARCH entities USING INDEX entities_person_label "
                            "(kind=? AND label>?)"), plan
        #: The retired read and the day read are SEARCHes of the kind too.
        retired = _plan(handle, gallery_mod.RETIRED_PERSON_WHERE)
        assert retired.startswith("SEARCH entities USING INDEX"), retired
        day = {"kind": "person", "last_seen": {">=": _iso(SEEN_TS)[:10]}}
        assert _plan(handle, day).startswith(
            "SEARCH entities USING INDEX entities_kind_last_seen (kind=? AND last_seen>?)")


def test_the_face_gallery_holds_the_row_at_998(store):
    """The face join: his pid is his, and his retired bank row points at him."""
    gallery = gallery_mod.load_gallery(store.query)
    assert gallery.pid_for("Siddhang") == "5d5d5d"
    assert gallery.pid_for("Ryan") == "a1a1a1"
    assert gallery.retired.get("anon:5d5d5d") == "id:Siddhang"
    assert gallery.provenance["named_rows"] == 2
    assert sorted(gallery.keys()) == ["id:Ryan", "id:Siddhang"]


def _day_of(ts: float) -> _dt.date:
    """The robot's day (04:00 to 04:00 local) the stamp falls in."""
    local = _dt.datetime.fromtimestamp(ts, ZoneInfo(DEFAULT_TZ))
    return (local - _dt.timedelta(hours=4)).date()


def test_the_name_readers_find_the_row_at_998(store):
    """`display_name`, the digest's spellings and its who-was-around."""
    assert people.display_name(store, "siddhang") == "Siddhang"
    assert becoming.person_labels(store).get("siddhang") == "Siddhang"
    day = _day_of(SEEN_TS)
    assert "siddhang" in people.seen_on(store, day)
    assert "Siddhang" in becoming._corpus_present(store, day, DEFAULT_TZ)["names"]
    assert "Siddhang" in becoming._note_around(store, day, DEFAULT_TZ)
