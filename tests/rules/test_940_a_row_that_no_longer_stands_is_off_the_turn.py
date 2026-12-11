"""BRIEF 940 (decision 393, Ryan: "make sure that the refused, refuted or
expired items anywhere in the database do not get returned or slow down the
search or recall for active turns"): a row that no longer stands is never
returned by anything the turn reads, and the turn's reads do not walk it.
The record stays for the off-turn readers; nothing is deleted.

Each arm seeds a dead row beside a standing one (or ten thousand dead rows)
on a real store in `tmp_path`; each was seen RED on 496565d4f on its own
assertion.
"""

from __future__ import annotations

import json
import time
from collections import Counter

import pytest
from brain.context import warm_memory as wm
from brain.store import Store
from brain.tools import memory

from mind import common, goals, pages, residents
from tests.rules.live_state import no_live_state_dir  # noqa: F401

WRITER = "test-940"
DEAD = 10_000
#: gx10-1's sqlite_stat1 for state (test_808's, read mode=ro 12-05).
LIVE_STAT1 = (
    ("state", "state_resolved_at", "5109 1703"),
    ("state", "state_merged_into", "5109 2555"),
    ("state", "state_curiosity_status", "5109 639 1"),
    ("state", "sqlite_autoindex_state_1", "5109 1"),
)


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-940.db") as handle:
        yield handle


def _day() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def _fact(store, key: str, text: str, **extra) -> None:
    store.set("state", key, {"json": {"who": "ryan", "fact": text, "at": _day(), **extra}},
              writer=WRITER)


def _bulk_dead_facts(store, n: int) -> None:
    """`n` retracted `fact.*` rows in one transaction (the store's own row
    shape; `set` row by row is minutes)."""
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    rows = [(f"fact.ryan.pref.dead-{i:05d}", now, now, WRITER,
             json.dumps({"who": "ryan", "fact": f"Ryan drinks tea number {i}",
                         "status": "retracted", "at": _day()}))
            for i in range(n)]
    with store._conn:
        store._conn.executemany(
            "INSERT INTO state (key, ts, updated_at, writer, json) VALUES (?, ?, ?, ?, ?)",
            rows)


class Counting:
    """The store, counting the rows its `query` calls hand back."""

    def __init__(self, store) -> None:
        self.store = store
        self.rows = 0
        self.wheres: list[dict] = []

    def query(self, table, where=None, order=None, limit=None):
        got = self.store.query(table, where, order, limit)
        self.rows += len(got)
        self.wheres.append(dict(where or {}))
        return got

    def __getattr__(self, name):
        return getattr(self.store, name)


# ------------------------------------------------------- recall_memory's facts


def test_the_fact_leg_reads_only_the_standing_facts(store):
    """`_recall_facts` read every `fact.*` row and dropped the withdrawn in
    Python: its rows grew with every retraction. Now ten thousand retracted
    rows add nothing to what it reads, and the standing fact is answered."""
    _fact(store, "fact.ryan.pref.coffee", "Ryan drinks coffee every morning")
    _fact(store, "fact.ryan.pref.coffee-old", "Ryan drinks coffee with sugar",
          status="superseded")
    small = Counting(store)
    lines = memory._recall_facts(small, "coffee", None, None, Counter())
    assert any("every morning" in line for line in lines)
    assert not any("sugar" in line for line in lines)
    _bulk_dead_facts(store, DEAD)
    big = Counting(store)
    memory._recall_facts(big, "coffee tea", None, None, Counter())
    assert big.rows == small.rows == 1, (small.rows, big.rows)


def test_the_standing_fact_read_seeks_the_status_index_on_the_live_statistics(tmp_path):
    """Plan pin (808's method on gx10-1's `sqlite_stat1`): the standing-fact
    read is a SEARCH of `state_curiosity_status` by its expression and the
    key range, never a scan, its expression the store's verbatim."""
    from brain.store.store import _EXPR_COLUMNS

    assert _EXPR_COLUMNS[("state", "row_status")] == _EXPR_COLUMNS[("state", "curiosity_status")]
    where = memory.standing_facts_where("fact.")
    with Store.open(tmp_path / "plan-940.db") as handle:
        conn = handle._conn
        conn.execute("ANALYZE")
        conn.execute("DELETE FROM sqlite_stat1 WHERE tbl = 'state'")
        conn.executemany("INSERT INTO sqlite_stat1 (tbl, idx, stat) VALUES (?, ?, ?)",
                         LIVE_STAT1)
        conn.execute("ANALYZE sqlite_schema")
        info = handle._table("state")
        clauses, params, _m, _k = handle._where(info, where, None)
        sql = "SELECT * FROM state WHERE " + " AND ".join(clauses)
        plan = " | ".join(str(r[3]) for r in conn.execute("EXPLAIN QUERY PLAN " + sql, params))
    assert "SEARCH state USING INDEX state_curiosity_status " \
        "(<expr>=? AND key>? AND key<?)" in plan, plan


# ---------------------------------------------------------- the warm memory


def test_a_dead_fact_and_a_closed_ask_are_out_of_the_warm_search_set(store):
    """The warm memory loaded every fact (and every ask) into the matrix a
    turn's search multiplies, embedded and kept their vectors, and skipped
    the withdrawn only after ranking. Now a fact that no longer stands and
    an ask dropped or merged away are no items at all."""
    _fact(store, "fact.ryan.pref.coffee", "Ryan drinks coffee every morning")
    _fact(store, "fact.ryan.pref.tea", "Ryan drinks tea", status="retracted")
    _fact(store, "fact.ryan.plan.trip", "Ryan is away this week", valid_until="2000-01-01")
    store.set("state", wm.ASKED_STATE, {"json": {"items": [
        {"id": "a1", "state": "open", "subject": "the lamp", "what": "fix the hall lamp"},
        {"id": "a2", "state": "dropped", "subject": "the kettle", "what": "a new kettle"},
        {"id": "a3", "state": "merged", "subject": "the lamp", "what": "the lamp again"},
    ]}}, writer=WRITER)
    warm = wm.WarmMemory(store)
    warm.load()
    held = set(warm._items)
    assert (wm.FACT, "fact.ryan.pref.coffee") in held
    assert (wm.FACT, "fact.ryan.pref.tea") not in held
    assert (wm.FACT, "fact.ryan.plan.trip") not in held
    assert (wm.ASKED, "a1") in held
    assert (wm.ASKED, "a2") not in held and (wm.ASKED, "a3") not in held
    lines = warm.search("tea kettle coffee lamp")
    assert not any("tea" in line.split("·")[-1] for line in lines)
    assert not any("kettle" in line for line in lines)


def test_ten_thousand_dead_facts_add_nothing_to_the_warm_matrix(store):
    _fact(store, "fact.ryan.pref.coffee", "Ryan drinks coffee every morning")
    warm = wm.WarmMemory(store)
    warm.load()
    before = len(warm._items)
    _bulk_dead_facts(store, DEAD)
    warm.load()
    assert len(warm._items) == before
    assert not warm.unembedded(limit=DEAD + 10) or all(
        k[0] != wm.FACT or k[1] == "fact.ryan.pref.coffee"
        for k, _w in warm.unembedded(limit=DEAD + 10))


def test_a_fact_retracted_after_load_leaves_the_warm_set_on_refresh(store):
    _fact(store, "fact.ryan.pref.tea", "Ryan drinks tea")
    warm = wm.WarmMemory(store)
    warm.load()
    assert (wm.FACT, "fact.ryan.pref.tea") in warm._items
    _fact(store, "fact.ryan.pref.tea", "Ryan drinks tea", status="retracted")
    warm._dirty.add("fact.ryan.pref.tea")
    warm.refresh()
    assert (wm.FACT, "fact.ryan.pref.tea") not in warm._items


# ------------------------------------------------- a page read and the agenda


def _curiosity(store, key: str, question: str, **extra) -> None:
    store.set("state", key, {"json": {"question": question, "status": "open", **extra}},
              writer=WRITER)


def test_a_retracted_question_is_no_page_line_and_no_note(store):
    """`note_for_key` returned a retired question's words; a page read
    (`member_text`, `recall_page_rows`) listed it as "a question of mine"."""
    _curiosity(store, "curiosity.lamp", "why does the lamp flicker?")
    _curiosity(store, "curiosity.kettle", "is the kettle new?", status="archived",
               archived_why="retracted", retracted_by=7, retracted_why="he said no")
    assert residents.note_for_key(store, "curiosity.lamp")
    assert residents.note_for_key(store, "curiosity.kettle") == ""
    page = pages.empty_page("lamp")
    page["members"] = [
        {"ref": "curiosity.lamp", "kind": pages.K_CURIOSITY, "text": "lamp?"},
        {"ref": "curiosity.kettle", "kind": pages.K_CURIOSITY, "text": "is the kettle new?"},
    ]
    lines, _counts, _cut = memory.recall_page_rows(store, page, since=None, budget=4000)
    assert any("lamp flicker" in line for line in lines)
    assert not any("kettle" in line for line in lines), lines


def test_a_retracted_finding_is_no_page_line_even_by_its_snapshot(store):
    state = goals.empty_state()
    state["goals"] = [{"id": "g1", "title": "the lamp", "status": "active", "findings": [
        {"n": 1, "text": "the bulb is a 60 W"},
        {"n": 2, "text": "the switch is loose", "retracted_by": 9},
    ]}]
    assert common.write_state(store, goals.STATE, state, writer=WRITER)
    live, dead = goals.finding_key("g1", 1), goals.finding_key("g1", 2)
    assert "60 W" in goals.finding_note(store, live)
    assert goals.finding_note(store, dead) == ""
    _when, text = pages.member_text(store, {"ref": dead, "kind": pages.K_FINDING,
                                            "text": "the switch is loose"})
    assert text == ""


def test_an_agenda_row_on_a_withdrawn_fact_has_no_words(store):
    from brain.context import invited

    _fact(store, "fact.ryan.pref.tea", "Ryan drinks tea", status="retracted")
    _fact(store, "fact.ryan.pref.coffee", "Ryan drinks coffee")
    assert invited.item_text(store, {"store_key": "fact.ryan.pref.coffee"})[0]
    assert invited.item_text(store, {"store_key": "fact.ryan.pref.tea"})[0] == ""


def test_every_page_is_read_by_its_key_range_not_a_scan(store):
    page = pages.empty_page("lamp")
    page["name"] = "lamp"
    store.set("state", pages.STATE_PREFIX + "lamp", {"json": page}, writer=WRITER)
    counting = Counting(store)
    got = pages.all_pages(counting)
    assert [p["id"] for p in got] == ["lamp"]
    assert all("like" not in (w.get("key") or {}) for w in counting.wheres), counting.wheres
    #: The plan of the read it actually sent: a SEARCH of the key's index,
    #: never the whole-table SCAN the case-folding `LIKE` plans as.
    info = store._table("state")
    for where in counting.wheres:
        clauses, params, _m, _k = store._where(info, where, None)
        sql = "SELECT * FROM state WHERE " + " AND ".join(clauses) + " ORDER BY key"
        plan = " | ".join(str(r[3]) for r in store.read_sql("EXPLAIN QUERY PLAN " + sql,
                                                              params))
        assert "SEARCH state USING INDEX sqlite_autoindex_state_1 (key>? AND key<?)" \
            in plan, plan
        assert "SCAN" not in plan, plan


# ------------------------------------------------------- the record is kept


def test_the_off_turn_readers_still_see_the_record(store):
    """Nothing is deleted: the retracted fact, the retired question and the
    retracted finding are all still read by the off-turn routes (the key
    range the night and the console read, the curiosity ledger by status,
    the goals row)."""
    _fact(store, "fact.ryan.pref.tea", "Ryan drinks tea", status="retracted")
    _curiosity(store, "curiosity.kettle", "is the kettle new?", status="archived",
               archived_why="retracted", retracted_by=7)
    state = goals.empty_state()
    state["goals"] = [{"id": "g1", "title": "t", "status": "active",
                       "findings": [{"n": 2, "text": "loose", "retracted_by": 9}]}]
    common.write_state(store, goals.STATE, state, writer=WRITER)
    every = store.query("state", memory.key_range("fact."))
    assert [r["json"]["status"] for r in every] == ["retracted"]
    assert store.get("state", "curiosity.kettle")["json"]["question"] == "is the kettle new?"
    assert [k for k, _row in residents.read_curiosities(store, status=("archived",))] \
        == ["curiosity.kettle"]
    assert goals.load(store)["goals"][0]["findings"][0]["text"] == "loose"
