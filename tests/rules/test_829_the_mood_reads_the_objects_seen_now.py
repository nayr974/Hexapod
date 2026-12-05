"""BRIEF 829: the mood's objects are the ones seen inside its window.

personality.md section 5 (the felt state). `mind.mood._entity_objects` read
`entities` with `kind = 'object' LIMIT 200` and no order, which is the 200
OLDEST object rows; it then kept the ones seen inside `ROOM_NOW_FRESH_S`. On
gx10-1 12-05 there were 374,892 object rows and the first 200 were last seen
in September, so the read returned none on every tick and rule 52 (novelty in
the room) never had a thing to react to.

The fixture is that shape at small scale: 300 object rows last seen a year
before the tick, then three seen inside the window (all past the 200th row)
and one seen just outside it. The plan is pinned on the read the function
actually sends, on a store with no `sqlite_stat1` (the tree never runs
`ANALYZE`) and on the live `sqlite_stat1` rows of `entities` (gx10-1 12-05,
mode=ro).

No wall clock: every stamp is relative to the test's own `AT`, which is
passed to the function as its `now`.
"""

from __future__ import annotations

import datetime as _dt

import pytest
from brain.store import Store

from mind import mood
from tests.rules.live_state import no_live_state_dir  # noqa: F401

AT = 1_790_000_000.0
WINDOW = mood.ROOM_NOW_FRESH_S
OLD_ROWS = 300
#: The three seen inside the window, by row position (all past the 200th),
#: with how long before `AT` each was last seen.
FRESH = {301: ("cup", 300.0), 302: ("guitar", 10.0), 303: ("model_rocket", 60.0)}
#: Seen just outside the window: read by the seek's margin, refused by it.
STALE_AT = 304
STALE_AGO = WINDOW + 0.5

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
    if position in FRESH:
        label, ago = FRESH[position]
        return f"obj:{label}:{position}", {"kind": "object", "label": label,
                                           "last_seen": _iso(AT - ago)}
    if position == STALE_AT:
        return f"obj:lamp:{position}", {"kind": "object", "label": "lamp",
                                        "last_seen": _iso(AT - STALE_AGO)}
    label = ("chair", "desk", "keyboard", "mouse", "shelf")[position % 5]
    return f"obj:{label}:{position}", {"kind": "object", "label": label,
                                       "last_seen": _iso(AT - 365 * 86400.0 + position)}


def _fill(handle: Store) -> None:
    for position in range(1, STALE_AT + 1):
        key, payload = _row_at(position)
        handle.set("entities", key, payload, writer="perception")
    #: A person seen now: not an object, never in the answer.
    handle.set("entities", "id:Ryan", {"kind": "person", "label": "Ryan",
                                       "last_seen": _iso(AT - 5.0)}, writer="perception")


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    with Store.open(tmp_path_factory.mktemp("829") / "hexapod.db") as handle:
        _fill(handle)
        yield handle


class _Recorder:
    """The store, recording each `query` call's arguments."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.calls: list[tuple[str, dict | None, str | None, int | None]] = []

    def query(self, table, where=None, order=None, limit=None):
        self.calls.append((table, where, order, limit))
        return self.store.query(table, where=where, order=order, limit=limit)


def test_the_fixture_is_the_live_shape(store):
    """The control: the fresh rows are past the 200th, so the old read's rows
    (the oldest 200) hold none of them."""
    rows = store.query("entities", where={"kind": "object"})
    assert len(rows) == OLD_ROWS + len(FRESH) + 1
    oldest = store.query("entities", where={"kind": "object"}, limit=200)
    assert all(AT - mood.epoch(r["last_seen"]) > WINDOW for r in oldest)


def test_the_three_fresh_objects_are_read_newest_first(store):
    assert mood._entity_objects(store, AT) == ("guitar", "model_rocket", "cup")


def test_the_read_is_bounded_by_the_window_and_no_row_limit(store):
    """The read sends a lower bound on `last_seen` at the window's start, newest
    first, and no limit decides what it returns."""
    recorder = _Recorder(store)
    mood._entity_objects(recorder, AT)
    [(table, where, order, limit)] = recorder.calls
    assert table == "entities" and limit is None
    assert where["kind"] == "object"
    since = mood.epoch(where["last_seen"][">="])
    assert AT - WINDOW - 5.0 <= since <= AT - WINDOW
    assert order == "last_seen desc"


def test_a_class_seen_twice_is_one_class_and_the_window_is_the_rule(tmp_path):
    """Two rows of one class are one entry at the newer one's place; a row seen
    just outside the window, which the seek's margin reads, is refused."""
    with Store.open(tmp_path / "hexapod.db") as handle:
        for key, label, ago in (("obj:cup:1", "cup", 30.0), ("obj:bottle:2", "bottle", 20.0),
                                ("obj:cup:3", "cup", 10.0),
                                ("obj:lamp:4", "lamp", WINDOW + 0.5)):
            handle.set("entities", key, {"kind": "object", "label": label,
                                         "last_seen": _iso(AT - ago)}, writer="perception")
        assert mood._entity_objects(handle, AT) == ("cup", "bottle")


def test_the_room_hands_the_mood_its_objects(store):
    """Through `read_inputs`: a fresh room with the camera up carries them."""
    store.set("state", "room_now", {"json": {
        "ts": _iso(AT - 2.0), "camera_ok": True, "people": 0, "unknowns": 0,
        "names": []}}, writer="perception")
    assert mood.read_inputs(store, AT).objects == ("guitar", "model_rocket", "cup")


def _plan(store: Store, where: dict, order: str | None) -> str:
    """The plan of `Store.query("entities", where=where, order=order)` as the
    store builds it: its own clauses, bound parameters and `ORDER BY`."""
    info = store._table("entities")
    clauses, params, _matched, _k = store._where(info, where, None)
    sql = f"SELECT {info.select} FROM entities WHERE " + " AND ".join(clauses)
    if order:
        sql += " ORDER BY " + store._order(info, order, False)
    return " | ".join(r[3] for r in store._conn.execute("EXPLAIN QUERY PLAN " + sql, params))


@pytest.mark.parametrize("stats", ["no_stat1", "live_stat1"])
def test_the_read_is_a_SEARCH_of_kind_and_last_seen(tmp_path, stats):
    """The plan of the read the function sends, with no sort of its rows."""
    with Store.open(tmp_path / "hexapod.db") as handle:
        _fill(handle)
        if stats == "live_stat1":
            conn = handle._conn
            conn.execute("ANALYZE")
            conn.execute("DELETE FROM sqlite_stat1")
            conn.executemany("INSERT INTO sqlite_stat1 (tbl, idx, stat) VALUES (?, ?, ?)",
                             LIVE_STAT1)
            conn.execute("ANALYZE sqlite_schema")
            assert conn.execute("SELECT count(*) FROM sqlite_stat1").fetchone()[0] == 4
        recorder = _Recorder(handle)
        mood._entity_objects(recorder, AT)
        [(_table, where, order, _limit)] = recorder.calls
        plan = _plan(handle, where, order)
        assert plan == ("SEARCH entities USING INDEX entities_kind_last_seen "
                        "(kind=? AND last_seen>?)"), plan


def test_an_empty_baseline_is_none_yet_the_first_tick_seeds_the_second_fires():
    """Planning's ruling: `last_objects == []` with `object_seen_at == {}` (the
    live mood row before 829, from the read that was always empty) is no
    baseline yet. The first tick records the set and fires nothing; on the
    second a charged class that enters fires as rule 52 says."""
    charges = {"coffee_can": 0.58, "desk": 0.49, "guitar": 0.43}
    state = mood.fresh_state(AT, alone=False)
    state["last_objects"] = []
    state["object_seen_at"] = {}
    first = mood.MoodInputs(present=(), objects=("coffee_can", "desk"),
                            charge=lambda k: charges.get(k, 0.0))
    assert mood.object_appraisal(state, first, AT, vb=0.28, ab=0.42) is None
    assert state["last_objects"] == ["coffee_can", "desk"]
    assert state["object_seen_at"] == {}
    second = mood.MoodInputs(present=(), objects=("guitar", "coffee_can", "desk"),
                             charge=lambda k: charges.get(k, 0.0))
    fired = mood.object_appraisal(state, second, AT + 60.0, vb=0.28, ab=0.42)
    assert fired is not None and (fired.nuance, fired.source) == ("guitar", "object"), fired
    assert fired.tag == "happy"
    assert state["object_seen_at"] == {"guitar": AT + 60.0}
