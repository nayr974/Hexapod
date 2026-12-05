"""BRIEF 808 (section 9, the agenda): the collect reads the open curiosity
rows ONCE, and topics and pursuit are both handed that read.

After 807 the collect's two slow stages were `topics` and `pursuit`, each
reading every open curiosity row one row at a time (`curiosity.open_rows`,
the store's `key LIKE 'curiosity.%'` with the status filter): 1,074 and 1,011
rows, 13.0 s and 6.4 s of the collect's 25 s on a live-size seed beside one
busy thread (799c's method). Now `agenda.collect` holds one cache for the
collect (807's look cache, lifted to the collect), and the first faculty to
read the open rows reads them as ONE aggregate row (`curiosity.OPEN_ONE_READ`)
into it; the second is handed the same read. The answered pool both read
whole once either has a row to raise (`topics.answered_twin`) is held the
same way (`curiosity.RESOLVED_ONE_READ`). Nothing is capped: every open
row is in it. On gx10-1's own `sqlite_stat1` the read seeks
`state_curiosity_status` by its expression and the key range, where the
store's `LIKE` read scans the table.

807's one behaviour change (a case-exact key range where `LIKE` folded case)
is pinned at its source: the page and fact key writers lower-case their keys.

Live sizes, gx10-1 mode=ro 12-05: 3,924 curiosity rows (1,011 open, 838
resolved, 2,075 archived); `sqlite_stat1` for `state` as below.
"""

from __future__ import annotations

import contextlib
import threading
import time

import pytest
from brain.store import Store, read_clock

from mind import agenda, curiosity, interests, pages, people, pursuit, residents, topics

WRITER = "test-808"
LIVE_OPEN = 1011
LIVE_RESOLVED = 838
LIVE_ARCHIVED = 2075
#: gx10-1's sqlite_stat1 for state, read mode=ro 12-05 (unchanged since 807).
LIVE_STAT1 = (
    ("state", "state_resolved_at", "5109 1703"),
    ("state", "state_merged_into", "5109 2555"),
    ("state", "state_curiosity_status", "5109 639 1"),
    ("state", "sqlite_autoindex_state_1", "5109 1"),
)
WORDS = ("lamp hall bulb garden tomato bicycle chain guitar string kettle window "
         "shelf book river bridge coffee grinder printer cable desk chair").split()


def _text(i: int, n: int) -> str:
    return " ".join(WORDS[(i * 7 + j * 3) % len(WORDS)] for j in range(n))


@pytest.fixture(scope="module")
def live_store(tmp_path_factory):
    """The curiosity ledger at live size and shape (synthetic words): open
    rows of ~1 KB, a ninth of them asked-route questions about him, some
    worked (raisable topics)."""
    path = tmp_path_factory.mktemp("s808") / "hexapod-808.db"
    with Store.open(path) as store:
        iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3600))
        statuses = (["open"] * LIVE_OPEN + ["resolved"] * LIVE_RESOLVED
                    + ["archived"] * LIVE_ARCHIVED)
        for i, status in enumerate(statuses):
            row = {"question": f"what about the {_text(i, 4)} number {i}?",
                   "status": status, "kind": "question" if i % 9 == 0 else "thing",
                   "salience": 0.3 + (i % 7) / 10,
                   "created_at": iso, "topic": _text(i, 2), "origin": "loom",
                   "resolve_via": "asked" if i % 9 == 0 else "search",
                   "about": "person:ryan" if i % 9 == 0 else "",
                   "details": [{"text": _text(i + d, 18), "at": iso} for d in range(3)],
                   "work": [{"text": _text(i + d, 14), "at": iso, "kind": "detail"}
                            for d in range(i % 4)]}
            if status == "resolved":
                row.update(resolve_via="asked", resolved_at=iso,
                       question=f"did the zq{i} thing happen?")
            store.set("state", f"curiosity.loom-{i:05d}", {"json": row}, writer=WRITER)
        yield store


@contextlib.contextmanager
def _busy_thread():
    """799c's method: one busy Python thread beside the read."""
    stop = threading.Event()

    def spin() -> None:
        n = 0
        while not stop.is_set():
            n += 1

    t = threading.Thread(target=spin, daemon=True)
    t.start()
    try:
        yield
    finally:
        stop.set()
        t.join()


class _Stages:
    """A stage meter for `agenda.collect(stage=)`: seconds and rows read."""

    def __init__(self) -> None:
        self.seen: dict[str, dict[str, float]] = {}

    @contextlib.contextmanager
    def __call__(self, name: str):
        t0 = time.monotonic()
        with read_clock.counting() as tally:
            yield
        self.seen[name] = {"s": time.monotonic() - t0, "rows": tally.rows}


# ------------------------------------------------------------ the one read


def test_topics_and_pursuit_share_one_read_of_the_open_rows(live_store):
    """In one collect at live size, beside a busy thread, topics and pursuit
    together read the open curiosity rows as ONE row (and the answered pool,
    when a row of theirs needs it, as one more). RED on 807 (f4aa43a48):
    topics read 1,011 rows and pursuit 1,849 (the open rows, then the 838
    answered), 5.9 s between them on that run."""
    stages = _Stages()
    with _busy_thread():
        agenda.collect(live_store, now=time.time(), writers=(topics, pursuit),
                       stage=stages)
    got = {name: stages.seen[name] for name in ("topics", "pursuit")}
    assert got["topics"]["rows"] + got["pursuit"]["rows"] <= 16, got
    #: The seconds the two spent, beside the busy thread: 19 s before.
    assert got["topics"]["s"] + got["pursuit"]["s"] < 6.0, got


def test_the_one_read_is_every_open_row_the_many_row_read_was(live_store):
    """No cap: the one read hands back exactly the live rows, by key; and
    `open_rows` through a collect's cache is what it is without one."""
    assert curiosity.open_rows_one_read(live_store) == \
        residents.read_live_curiosities(live_store)
    assert len(curiosity.open_rows_one_read(live_store)) == LIVE_OPEN
    #: and the answered pool both read, likewise whole.
    assert curiosity.resolved_rows(live_store, cache={}) == \
        residents.read_resolved_curiosities(live_store)
    assert len(curiosity.resolved_rows(live_store, cache={})) == LIVE_RESOLVED
    cache: dict = {}
    assert curiosity.open_rows(live_store, cache=cache) == curiosity.open_rows(live_store)
    #: and the faculties answer the same through the cache as without it.
    now = time.time()
    plain = (topics.live(live_store, now), pursuit.asked_rows(live_store, now=now))
    token = agenda._COLLECT_CACHE.set({})
    try:
        held = (topics.live(live_store, now), pursuit.asked_rows(live_store, now=now))
    finally:
        agenda._COLLECT_CACHE.reset(token)
    assert held == plain
    assert len(plain[0]) > 0 and len(plain[1]) > 0


def test_each_caller_is_handed_rows_of_its_own(live_store):
    """A faculty that changes a row it was handed changes nothing the next
    caller in the collect is handed."""
    cache: dict = {}
    first = curiosity.open_rows(live_store, cache=cache)
    first[0][1]["status"] = "resolved"
    first[0][1]["question"] = "changed"
    again = dict(curiosity.open_rows(live_store, cache=cache))
    assert again[first[0][0]]["question"] != "changed"


def test_outside_a_collect_there_is_no_collect_cache(live_store):
    assert agenda.collect_cache() is None
    seen: list = []

    class _Peek:
        __name__ = "mind.peek"

        @staticmethod
        def agenda_items(store, *, now, tz):
            seen.append(agenda.collect_cache())
            return []

    agenda.collect(live_store, now=time.time(), writers=(_Peek, _Peek))
    assert isinstance(seen[0], dict) and seen[0] is seen[1]
    assert agenda.collect_cache() is None


def test_the_one_read_seeks_the_status_index_on_the_live_statistics(tmp_path):
    """Plan pin, 797b's method on gx10-1's own `sqlite_stat1`: the open-rows
    read is a SEARCH of `state_curiosity_status` by its expression and the
    key range, never a scan; its expression is the store's, character for
    character (0028's trap)."""
    from brain.store.store import _EXPR_COLUMNS

    assert curiosity.STATUS_EXPR == _EXPR_COLUMNS[("state", "curiosity_status")]
    with Store.open(tmp_path / "plan-808.db") as store:
        conn = store._conn
        conn.execute("ANALYZE")
        conn.execute("DELETE FROM sqlite_stat1 WHERE tbl = 'state'")
        conn.executemany("INSERT INTO sqlite_stat1 (tbl, idx, stat) VALUES (?, ?, ?)",
                         LIVE_STAT1)
        conn.execute("ANALYZE sqlite_schema")
        plans = [" | ".join(str(r[3]) for r in conn.execute("EXPLAIN QUERY PLAN " + sql,
                                                              params))
                 for sql, params in (curiosity.OPEN_ONE_READ, curiosity.RESOLVED_ONE_READ)]
    for plan in plans:
        assert "SEARCH state USING INDEX state_curiosity_status " \
            "(<expr>=? AND key>? AND key<?)" in plan, plan
        assert "SCAN" not in plan, plan


# --------------------------------------------- 807's change, at its source


def test_the_page_and_fact_key_writers_lower_case_their_keys(tmp_path):
    """807 reads pages and facts by a case-exact key range where `LIKE`
    folded case. That misses nothing only while every key is written lower
    case: page ids (`interests.new_id`, `pages.person_id`) and fact keys
    (`people.fact_key`, which `brain.tools.memory.fact_key` is), from names
    in any case. And a store written by them answers the range read and the
    `LIKE` read alike."""
    from brain.tools.memory import FACT_KINDS
    from brain.tools.memory import fact_key as tool_fact_key

    names = ("Hall Lamp", "RYAN", "Slay The Spire", "Ünïcode Café", "x-Ray 9")
    state: dict = {interests.ITEMS_MEMBER: []}
    keys = []
    for name in names:
        for pid in (interests.new_id(state, name), pages.person_id(name)):
            key = pages.page_key(pid)
            assert key == key.lower() and key.startswith(pages.STATE_PREFIX), key
            keys.append(key)
        for kind in FACT_KINDS:
            for key in (people.fact_key(name, kind, f"He Likes {name}"),
                        tool_fact_key(name, kind, f"He Likes {name}")):
                assert key == key.lower() and key.startswith(pages.FACT_PREFIX), key
                keys.append(key)
    with Store.open(tmp_path / "keys-808.db") as store:
        for key in keys:
            body = ({"id": key[len(pages.STATE_PREFIX):], "name": "n", "members": []}
                    if key.startswith(pages.STATE_PREFIX)
                    else {"fact": "f", "who": pages.fact_who(key)})
            store.set("state", key, {"json": body}, writer=WRITER)
        assert pages.pages_one_read(store) == pages.all_pages(store)
        assert pages.fact_rows_one_read(store) == pages._fact_rows(store)
        assert len(pages.fact_rows_one_read(store)) == len(
            {k for k in keys if k.startswith(pages.FACT_PREFIX)})
