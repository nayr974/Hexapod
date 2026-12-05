"""BRIEF 805: a tick steps few rows.

Live 12-05 (799c's census, read-only on gx10-1) the moment's read-ahead
(`social.moment.hold_tick_reads` -> `ReadAhead._prefetch`) stepped about
5,190 rows and 4.6 MB every prefetch -- each tick and again at his partial's
react -- and froze every answer twice. sqlite3 hands the GIL back on every
row it steps, so beside busy threads each row costs milliseconds.

Now the prefetch KEEPS what no hook marked changed, reads a keyed set's
marked keys as ONE row and merges them in, reads anything else whole as one
row (`Store.query_one_row`), and freezes once. These tests count the rows
stepped through a store double (`Counting`) that wraps a real `Store` on
tmp_path, and hold the moment's own calls (`hold_tick_reads`), so a held call
that drifts from its reader's spelling is a different call here too.

Every value derives from a row this file seeds; nothing reads a day.
"""

from __future__ import annotations

import collections
from typing import Any

import pytest
from brain.social import moment as moment_mod
from brain.store import Store
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead

from mind import people, residents

WRITER = "test-805"
#: gx10-1's sqlite_stat1, read mode=ro at 08:21:03Z 12-05.
LIVE_STAT1 = (
    ("entities", "entities_face_person", "366400 697"),
    ("entities", "entities_kind", "366400 183200"),
    ("entities", "entities_kind_last_seen", "366400 183200 2"),
    ("entities", "sqlite_autoindex_entities_1", "366400 1"),
    ("knobs", "sqlite_autoindex_knobs_1", "36 1"),
    ("ledger", "ledger_source_event_id", "8700755 334645 27622 1"),
    ("ledger", "ledger_source_id", "8700755 334645 1"),
    ("ledger", "ledger_source_ts", "8700755 334645 1"),
    ("state", "sqlite_autoindex_state_1", "5109 1"),
    ("state", "state_curiosity_status", "5109 639 1"),
    ("state", "state_merged_into", "5109 2555"),
    ("state", "state_resolved_at", "5109 1703"),
    ("turns", "turns_proposal", "52627 2632"),
    ("turns", "turns_run", "52627 5"),
    ("turns", "turns_session_id", "52627 1350 1"),
    ("turns", "turns_session_seq", "52627 1350 1"),
    ("turns", "turns_speech", "52627 1350 957"),
    ("turns", "turns_ts", "52627 1"),
)

LIVE = residents.curiosity_where(status=residents.LIVE_STATUSES)
RESOLVED = residents.curiosity_where(status=residents.RESOLVED_STATUSES)
MERGED = residents.curiosity_where(carrying="merged_into")
OBJECTS = {"kind": moment_mod.VIEW_SEED_KIND}
OBJECTS_ORDER = "last_seen desc"
OBJECTS_LIMIT = moment_mod.VIEW_SEED_SCAN + 1


class Counting:
    """A store double over a real `Store`: every read passes through and the
    rows it STEPPED are counted by table (`query`'s rows, a `get`'s one,
    `read_sql`'s rows under "sql", `query_one_row`'s ONE)."""

    def __init__(self, store: Store) -> None:
        self._inner = store
        self.rows: collections.Counter[str] = collections.Counter()
        self.one_rows: list[tuple[str, tuple[str, ...] | None]] = []

    def reset(self) -> None:
        self.rows.clear()
        self.one_rows.clear()

    def get(self, table: str, key: str) -> Any:
        self.rows[table] += 1
        return self._inner.get(table, key)

    def query(self, table: str, where: Any = None, order: Any = None,
              limit: Any = None) -> Any:
        got = self._inner.query(table, where=where, order=order, limit=limit)
        self.rows[table] += len(got)
        return got

    def query_one_row(self, table: str, where: Any = None, order: Any = None,
                      limit: Any = None, *, keys: Any = None) -> Any:
        self.rows[table] += 1
        self.one_rows.append((table, None if keys is None else tuple(keys)))
        return self._inner.query_one_row(table, where, order, limit, keys=keys)

    def read_sql(self, sql: str, params: Any = ()) -> Any:
        got = self._inner.read_sql(sql, params)
        self.rows["sql"] += len(got)
        return got

    def append(self, table: str, value: Any, *, writer: str) -> int:
        return self._inner.append(table, value, writer=writer)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-805.db") as handle:
        yield handle


def _seed(store: Store) -> None:
    """Curiosities live, settled, stamped and merged; people; objects with
    exact floats (a REAL must come back exactly)."""
    for i in range(12):
        status = ("open", "pursuing", "resolved", "archived")[i % 4]
        body: dict[str, Any] = {"question": f"why {i}", "status": status,
                                "weight": 1 / (i + 3)}
        if status == "resolved":
            body["resolved_at"] = f"2026-11-{10 + i:02d}T04:00:00Z"
        if i % 5 == 0:
            body["merged_into"] = f"curiosity.q{i + 1:02d}"
        store.set("state", f"curiosity.q{i:02d}", {"json": body}, writer=WRITER)
    store.set("state", "mind.people", {"json": {"people": {}}}, writer=WRITER)
    for i in range(5):
        store.set("entities", f"id:P{i}", {"kind": "person", "label": f"P{i}"},
                  writer=WRITER)
    for i in range(8):
        store.set("entities", f"obj:{i}", {
            "kind": "object", "label": f"thing{i % 3}", "x": 1764900000.123456 + i,
            "confidence": 1 / (i + 7), "last_seen": f"2026-12-05T0{i}:00:00.000Z"},
            writer=WRITER)


def _ahead(store: Store) -> tuple[ReadAhead, Counting]:
    double = Counting(store)
    ahead = ReadAhead(double, name="read-ahead-805")
    moment_mod.hold_tick_reads(ahead)
    return ahead, double


def _served(ahead: ReadAhead, method: str, *args: Any, **kwargs: Any) -> Any:
    """One read inside `serving()` (this thread, no loop), which must be
    answered from the prefetch: `live` does not move."""
    live = ahead.live
    with ahead.serving():
        got = getattr(ahead, method)(*args, **kwargs)
    assert ahead.live == live, f"{method} {args} {kwargs} was read live"
    return got


def _people(ahead: Any) -> Any:
    return ahead.query(people.RECORD_TABLE, where=people.RECORD_WHERE, order=None,
                       limit=None)


def _objects(ahead: Any) -> Any:
    return ahead.query("entities", where=OBJECTS, order=OBJECTS_ORDER, limit=OBJECTS_LIMIT)


# ------------------------------------------------------ 1. no change, no rows


def test_a_tick_after_no_change_steps_no_entity_or_curiosity_rows(store) -> None:
    """RED before 805: every prefetch read every held set again (5,190 rows
    live). After it, a prefetch with nothing written steps no `entities` or
    `state` row, nor after a write to a `state` key outside every held set
    (the body's pose row, five a second live)."""
    _seed(store)
    ahead, double = _ahead(store)
    ahead.prefetch()
    assert double.rows["entities"] and double.rows["state"], double.rows
    double.reset()
    ahead.prefetch()
    assert double.rows["entities"] == 0 and double.rows["state"] == 0, double.rows
    store.set("state", "body_pose", {"json": {"yaw": 0.25}}, writer=WRITER)
    double.reset()
    ahead.prefetch()
    assert double.rows["entities"] == 0, double.rows
    assert double.rows["state"] == 0, double.rows
    described = ahead.describe()
    assert described["prefetches"] == 3 and described["reused"], described


# --------------------------------------------- 2. a change is in the next tick


def test_a_changed_row_is_in_the_next_ticks_read(store) -> None:
    """A curiosity settled is gone from the live set and in the settled set
    of the very next prefetch, read by its key alone (one row)."""
    _seed(store)
    ahead, double = _ahead(store)
    ahead.prefetch()
    key = "curiosity.q00"
    row = store.get("state", key)
    store.set("state", key, {"json": {**row["json"], "status": "resolved",
                                      "resolved_at": "2026-12-01T04:00:00Z"}},
              writer=WRITER)
    double.reset()
    ahead.prefetch()
    for where in (LIVE, RESOLVED, MERGED):
        got = _served(ahead, "query", "state", where=where, order="key", limit=None)
        assert got == store.query("state", where=where, order="key"), where
    assert key not in [r["key"] for r in _served(ahead, "query", "state", where=LIVE,
                                                  order="key", limit=None)]
    narrowed = [k for t, k in double.one_rows if t == "state" and k is not None]
    assert narrowed and all(k == (key,) for k in narrowed), double.one_rows
    assert double.rows["state"] <= len(narrowed) + 1, double.rows


def test_two_different_changes_are_both_seen(store) -> None:
    """A person renamed, a new object seen last and a curiosity re-asked, all
    between two prefetches: the next tick's people scan, object read and
    curiosity set each carry their own change, equal to a read now."""
    _seed(store)
    ahead, double = _ahead(store)
    ahead.prefetch()
    store.set("entities", "id:P2", {"label": "Mara"}, writer=WRITER)
    store.set("entities", "obj:new", {"kind": "object", "label": "loom", "x": 0.1,
                                      "last_seen": "2026-12-05T09:30:00.000Z"},
              writer=WRITER)
    store.set("state", "curiosity.q01", {"json": {"question": "why the hum",
                                                  "status": "open"}}, writer=WRITER)
    double.reset()
    ahead.prefetch()
    got_people = _served(ahead, "query", people.RECORD_TABLE, where=people.RECORD_WHERE,
                         order=None, limit=None)
    assert got_people == _people(store)
    assert any(r["label"] == "Mara" for r in got_people)
    got_objects = _served(ahead, "query", "entities", where=OBJECTS, order=OBJECTS_ORDER,
                          limit=OBJECTS_LIMIT)
    assert got_objects == _objects(store) and got_objects[0]["key"] == "obj:new"
    got_live = _served(ahead, "query", "state", where=LIVE, order="key", limit=None)
    assert got_live == store.query("state", where=LIVE, order="key")
    assert {"question": "why the hum", "status": "open"} in [r["json"] for r in got_live]
    assert double.rows["entities"] <= 2 and double.rows["state"] <= 4, double.rows


def test_a_set_cut_at_its_limit_is_read_whole_when_it_may_need_a_row(store) -> None:
    """A held set cut at its limit: a row moved inside it is merged; its last
    row moved out (a row it never held may now belong) is read whole; both
    equal a read now."""
    _seed(store)
    double = Counting(store)
    ahead = ReadAhead(double, name="read-ahead-805-limit")
    call = {"where": OBJECTS, "order": OBJECTS_ORDER, "limit": 3}
    ahead.hold("t805.cut", "query", "entities", **call)
    ahead.prefetch()
    store.set("entities", "obj:2", {"last_seen": "2026-12-05T23:00:00.000Z"},
              writer=WRITER)
    ahead.prefetch()
    assert _served(ahead, "query", "entities", **call) == store.query("entities", **call)
    assert ahead.delta == 1, ahead.describe()
    top = store.query("entities", **call)
    store.set("entities", top[0]["key"], {"last_seen": "2026-12-04T00:00:00.000Z"},
              writer=WRITER)
    whole = ahead.whole
    ahead.prefetch()
    assert _served(ahead, "query", "entities", **call) == store.query("entities", **call)
    assert ahead.whole == whole + 1, ahead.describe()


# ------------------------------------------------------- 3. frozen once


def test_the_frozen_copy_is_made_once(store, monkeypatch) -> None:
    """RED before 805: each answer was frozen twice (`_frozen` and a spare).
    Now once per read, and not at all when the answer is kept."""
    _seed(store)
    ahead = ReadAhead(Counting(store), name="read-ahead-805-frozen")
    ahead.hold("t805.live", "query", "state", where=LIVE, order="key", limit=None)
    made: list[int] = []
    depth = [0]
    real = ra._frozen

    def counted(value: Any, snap: Any = None) -> Any:
        if depth[0] == 0:
            made.append(id(value))
        depth[0] += 1
        try:
            return real(value, snap)
        finally:
            depth[0] -= 1

    monkeypatch.setattr(ra, "_frozen", counted)
    ahead.prefetch()
    assert len(made) == 1, made
    made.clear()
    ahead.prefetch()
    assert made == [], made


# ------------------------------------------- 4. a write no hook sees


def test_a_write_no_hook_sees_reaches_a_kept_answer_by_the_backstop(
        store, tmp_path, monkeypatch) -> None:
    """A write neither a hook nor `data_version` shows (modelled: another
    connection's commit, on a store double that cannot read
    `data_version`) is kept out until the backstop reads the call whole,
    then it is seen."""
    _seed(store)
    double = Counting(store)
    double.data_version = None  # this double cannot say
    ahead = ReadAhead(double, name="read-ahead-805-backstop")
    ahead.hold("t805.live", "query", "state", where=LIVE, order="key", limit=None)
    ahead.prefetch()
    with Store.open(tmp_path / "bench-805.db") as other:
        other.set("state", "curiosity.zz", {"json": {"question": "q", "status": "open"}},
                  writer=WRITER)
    ahead.prefetch()
    got = _served(ahead, "query", "state", where=LIVE, order="key", limit=None)
    assert "curiosity.zz" not in [r["key"] for r in got]
    monkeypatch.setattr(ra, "FULL_EVERY_S", 0.0)
    ahead.prefetch()
    got = _served(ahead, "query", "state", where=LIVE, order="key", limit=None)
    assert got == store.query("state", where=LIVE, order="key")
    assert ahead.backstop == 1, ahead.describe()


# ------------------------------------- 5. the same values, and the plans


@pytest.mark.parametrize("table, where, order, limit", [
    ("state", LIVE, "key", None),
    ("state", RESOLVED, "key", None),
    ("state", MERGED, "key", None),
    ("state", residents.curiosity_where(carrying="resolved_at"), "key", None),
    ("entities", people.RECORD_WHERE, None, None),
    ("entities", OBJECTS, OBJECTS_ORDER, OBJECTS_LIMIT),
    ("knobs", {}, "key asc", 1000),
], ids=["live", "resolved", "merged", "stamped", "people", "objects", "knobs"])
def test_one_row_is_the_same_rows_as_query(store, table, where, order, limit) -> None:
    """`query_one_row` hands back exactly `query`'s rows, floats to the last
    bit (a REAL through `json_array` would lose two digits)."""
    _seed(store)
    want = store.query(table, where=where, order=order, limit=limit)
    got, size = store.query_one_row(table, where, order, limit)
    assert repr(got) == repr(want)
    assert size > 0


def _stat1(store: Store) -> None:
    conn = store._conn
    conn.execute("ANALYZE")
    conn.execute("DELETE FROM sqlite_stat1")
    conn.executemany("INSERT INTO sqlite_stat1 (tbl, idx, stat) VALUES (?, ?, ?)", LIVE_STAT1)
    conn.execute("ANALYZE sqlite_schema")
    conn.commit()


def _sent(store: Store, read: Any, marker: str = "json_group_array") -> list[str]:
    seen: list[str] = []
    with store.reading() as reader:
        pass
    reader.set_trace_callback(lambda sql: seen.append(sql)
                              if marker in sql and "EXPLAIN" not in sql else None)
    try:
        read()
    finally:
        reader.set_trace_callback(None)
    return seen


def _plan(store: Store, sql: str) -> list[str]:
    return [r[3] for r in store._conn.execute("EXPLAIN QUERY PLAN " + sql)]


WHOLE = [
    ("entities", OBJECTS, OBJECTS_ORDER, OBJECTS_LIMIT),
    ("entities", people.RECORD_WHERE, None, None),
    ("state", LIVE, "key", None),
    ("state", RESOLVED, "key", None),
    ("state", MERGED, "key", None),
    ("state", residents.curiosity_where(carrying="resolved_at"), "key", None),
    ("knobs", {}, "key asc", 1000),
]


@pytest.mark.parametrize("table, where, order, limit", WHOLE,
                         ids=["objects", "people", "live", "resolved", "merged", "stamped",
                              "knobs"])
def test_a_whole_read_plans_as_the_query_it_replaces(store, table, where, order,
                                                     limit) -> None:
    """A set read whole as one row is `query`'s own statement inside the
    aggregate: planned against gx10-1's own `sqlite_stat1` (797b's method)
    it is the same plan, step for step, and sorts nothing more."""
    _seed(store)
    _stat1(store)
    plain = _sent(store, lambda: store.query(table, where=where, order=order, limit=limit),
                  marker=f'FROM "{table}"')
    one = _sent(store, lambda: store.query_one_row(table, where, order, limit))
    assert len(plain) == 1 and len(one) == 1, (plain, one)
    want, got = _plan(store, plain[0]), _plan(store, one[0])
    assert [g for g in got if g in want] == want, (want, got)
    assert sum("TEMP B-TREE" in g for g in got) == sum("TEMP B-TREE" in w for w in want), got
    assert all(g in want or g.startswith(("CO-ROUTINE", "SCAN (subquery"))
               for g in got), (want, got)


@pytest.mark.parametrize("table, where", [
    ("entities", OBJECTS),
    ("entities", people.RECORD_WHERE),
    ("state", LIVE),
    ("state", RESOLVED),
    ("state", MERGED),
    ("state", residents.curiosity_where(carrying="resolved_at")),
], ids=["objects", "people", "live", "resolved", "merged", "stamped"])
def test_a_marked_keys_read_seeks_the_key_index(store, table, where) -> None:
    """The NEW statement, a held set's marked keys under its own `where`:
    planned against gx10-1's own `sqlite_stat1` it SEARCHes an index by the
    key (the key's unique index, or the status index's `(status, key)`),
    never a scan, and sorts nothing."""
    _seed(store)
    _stat1(store)
    keys = ("obj:1", "id:P1") if table == "entities" else ("curiosity.q01", "curiosity.q02")
    sent = _sent(store, lambda: store.query_one_row(table, where, keys=keys))
    assert len(sent) == 1, sent
    steps = [p for p in _plan(store, sent[0]) if f" {table} " in f" {p} "]
    assert steps and all(p.startswith(f"SEARCH {table} USING INDEX ") and "key=?)" in p
                         for p in steps), steps
    assert not any("TEMP B-TREE" in p for p in _plan(store, sent[0])), steps


# ------------------------------------------------ 6. the counter, live


def test_the_social_health_block_carries_the_rows_and_bytes_per_prefetch(store) -> None:
    """`/health.social` is `MomentTask.describe()`: its `read_ahead` block
    says the last prefetch's rows stepped and bytes read and the mean per
    prefetch since boot, which is how the live brain reports them."""
    _seed(store)
    wall = 1764900000.0
    ahead = ReadAhead(store, name="read-ahead-805-health")
    moment = moment_mod.Moment(ahead, clock=lambda: 1000.0, wall=lambda: wall)
    gate = moment_mod.Gate(ahead, moment, clock=lambda: 1000.0, wall=lambda: wall, rng=None)
    task = moment_mod.MomentTask(ahead, moment, gate=gate, clock=lambda: 1000.0)
    ahead.prefetch()
    first = task.describe()["read_ahead"]
    assert first["prefetches"] == 1 and first["rows_last"] > 0 and first["bytes_last"] > 0
    ahead.prefetch()
    second = task.describe()["read_ahead"]
    assert second["prefetches"] == 2 and second["bytes_last"] < first["bytes_last"], second
    assert second["rows_per_prefetch"] <= first["rows_last"], second
    plain = moment_mod.MomentTask(store, moment_mod.Moment(store, clock=lambda: 1000.0,
                                                           wall=lambda: wall),
                                  clock=lambda: 1000.0)
    assert plain.describe()["read_ahead"] is None


# ------------------- 7. another connection's commit, by `data_version`


def test_a_commit_from_another_connection_is_seen_in_the_next_ticks_read(
        store, tmp_path) -> None:
    """RED before 805's data_version arm: a commit from a second, separate
    sqlite connection to the same file fires no hook here, so a kept set
    stayed stale until the 30 s backstop. The writing connection's
    `PRAGMA data_version` moves on it, and the next prefetch reads the held
    sets again."""
    import sqlite3

    _seed(store)
    ahead = ReadAhead(Counting(store), name="read-ahead-805-foreign")
    ahead.hold("t805.live", "query", "state", where=LIVE, order="key", limit=None)
    ahead.hold("t805.people", "query", "entities", where=people.RECORD_WHERE,
               order=None, limit=None)
    ahead.prefetch()
    other = sqlite3.connect(tmp_path / "bench-805.db")
    try:
        other.execute(
            "INSERT INTO state (key, ts, updated_at, writer, json) VALUES (?, ?, ?, ?, ?)",
            ("curiosity.zz", "2026-12-05T08:00:00.000Z", "2026-12-05T08:00:00.000Z",
             WRITER, '{"question": "q", "status": "open"}'))
        other.commit()
    finally:
        other.close()
    ahead.prefetch()
    got = _served(ahead, "query", "state", where=LIVE, order="key", limit=None)
    assert got == store.query("state", where=LIVE, order="key")
    assert "curiosity.zz" in [r["key"] for r in got]
    assert ahead.describe()["foreign"] == 1 and ahead.backstop == 0, ahead.describe()


def test_the_brains_own_write_moves_no_data_version_and_reads_only_its_keys(
        store) -> None:
    """A write through the brain's own store is the writing connection's own
    commit: `data_version` does not move, and the next prefetch reads only
    the marked key (one delta row), never the held set whole."""
    _seed(store)
    double = Counting(store)
    ahead = ReadAhead(double, name="read-ahead-805-own")
    ahead.hold("t805.live", "query", "state", where=LIVE, order="key", limit=None)
    ahead.prefetch()
    before = store.data_version()
    store.set("state", "curiosity.q01", {"json": {"question": "why now",
                                                  "status": "open"}}, writer=WRITER)
    assert store.data_version() == before
    whole = ahead.whole
    double.reset()
    ahead.prefetch()
    assert ahead.whole == whole and ahead.delta == 1, ahead.describe()
    assert double.one_rows == [("state", ("curiosity.q01",))], double.one_rows
    assert ahead.describe()["foreign"] == 0
    assert _served(ahead, "query", "state", where=LIVE, order="key", limit=None) == \
        store.query("state", where=LIVE, order="key")
