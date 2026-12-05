"""BRIEF 798b (7): the rule owed to 797, for `ledger` and `turns` as they stand.

Planning: "any brief that adds an index or runs ANALYZE carries a plan test
on the live statistics for every read of that table ordered by a column other
than its filter." 797 added `ledger(source, id)` and `turns(session_id, id)`
and ran ANALYZE; one read (`_tool_loop_row`, `source = ? AND ts >= ? ORDER BY
id`) then walked every gateway row from the oldest: 13 s on the loop (797b).

THE LIST IS EVERY SUCH READ. Found by an AST scan of every `*/src` tree for
`.query("ledger" | "turns", ..., order=...)` whose order is not among its
where keys (128 call sites at 38d63721c), the dynamic `where`s read at their
sites; they reduce to the shapes below, each naming its sites. A read is
asked through the real `Store.query`, its SQL taken by the connection's trace,
and its plan read with EXPLAIN QUERY PLAN on a store whose `sqlite_stat1` is
gx10-1's own (read mode=ro 03:28Z 12-05), so the planner chooses as it does
there. Each shape's plan is pinned: the index and the condition it seeks on.
A new index, an ANALYZE or a changed read that moves a plan fails here, and
the change says which plan it wants.

Not a store this test opens on any box; the store is tmp_path's.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from typing import Any

import pytest
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

WRITER = "test-798b-plans"
#: gx10-1's sqlite_stat1 for `ledger` and `turns`, read mode=ro 03:28:40Z 12-05:
#:   sqlite3 "file:$HOME/.local/share/hexapod/hexapod.db?mode=ro" \
#:     "select tbl, idx, stat from sqlite_stat1 where tbl in ('ledger','turns')"
LIVE_STAT1 = (
    ("ledger", "ledger_source_event_id", "8700755 334645 27622 1"),
    ("ledger", "ledger_source_id", "8700755 334645 1"),
    ("ledger", "ledger_source_ts", "8700755 334645 1"),
    ("turns", "turns_proposal", "52627 2632"),
    ("turns", "turns_run", "52627 5"),
    ("turns", "turns_session_id", "52627 1350 1"),
    ("turns", "turns_session_seq", "52627 1350 1"),
    ("turns", "turns_speech", "52627 1350 957"),
    ("turns", "turns_ts", "52627 1"),
)

SESSION = "bench-798b-plans"


@dataclasses.dataclass(frozen=True)
class Read:
    """One read shape: its sites, the call, and the plan it is pinned to."""

    sites: tuple[str, ...]
    table: str
    #: `(newest ts, newest id) -> where`.
    where: Callable[[str, int], dict[str, Any]]
    order: str
    limit: int | None
    #: Every fragment the plan must carry, and none it must not.
    plan: tuple[str, ...]


def _l(source: str = "gateway", event: Any = None, **more: Any) -> Callable[[str, int], dict]:
    def where(ts: str, top: int) -> dict[str, Any]:
        out: dict[str, Any] = {"source": source}
        if event is not None:
            out["event"] = event
        for key, val in more.items():
            out[key] = val(ts, top) if callable(val) else val
        return out
    return where


def _t(**more: Any) -> Callable[[str, int], dict]:
    def where(ts: str, top: int) -> dict[str, Any]:
        return {k: (v(ts, top) if callable(v) else v) for k, v in more.items()}
    return where


SINCE = lambda ts, top: {">=": ts}  # noqa: E731
AFTER = lambda ts, top: {">": ts}  # noqa: E731
BELOW = lambda ts, top: {"<": top}  # noqa: E731
FROM = lambda ts, top: {">=": max(1, top - 5)}  # noqa: E731
ABOVE = lambda ts, top: {">": max(0, top - 5)}  # noqa: E731

#: The source's event index, sought on both and read newest first.
EVENT_DESC = "USING INDEX ledger_source_event_id (source=? AND <expr>=?)"
EVENT_ID = "USING INDEX ledger_source_event_id (source=? AND <expr>=? AND id<?)"
SOURCE_ID = "USING INDEX ledger_source_id (source=?)"
SESSION_ID = "USING INDEX turns_session_id (session_id=?)"
RUN = "USING INDEX turns_run (run_id=?)"

READS: tuple[Read, ...] = (
    # ------------------------------------------------------------- ledger
    Read(("console/ledger_views.py event_rows", "console/series_views.py _event_rows",
          "mind_loop/presence.py _his_last_leave (first page)",
          "mind/becoming.py _object_rows (first page)", "mind/correspond.py _rows",
          "mind/music.py albums_played (first page)",
          "turn/engine.py _store_prompt_text",
          "and 25 literal sites: source = ? AND event = ? ORDER BY id DESC"),
         "ledger", _l(event="tool_loop"), "id desc", 50, (EVENT_DESC,)),
    Read(("mind_loop/presence.py _his_last_leave (a later page)",
          "mind/becoming.py, mind/correspond.py, mind/music.py (a later page)"),
         "ledger", _l(event="tool_loop", id=BELOW), "id desc", 50, (EVENT_ID,)),
    Read(("3 literal sites: source = ? AND event = ? ORDER BY id",),
         "ledger", _l(event="tool_loop"), "id", 50, (EVENT_DESC,)),
    #: The three `event IN (...)` reads (console/domain_views.py
    #: _run_events_by_run, turn/gates.py seed_look_back, mind/pages.py
    #: sourced_curiosities) were planned as `ledger_source_id (source=?)`: a
    #: walk of the source by id. Each is now one seek per event (798b).
    Read(("console/domain_views.py _run_events_by_run (per event)",
          "turn/gates.py seed_look_back (per event)", "mind/pages.py sourced_curiosities"),
         "ledger", _l(event="tool_loop"), "id desc", 500, (EVENT_DESC,)),
    Read(("22 literal sites: source = ? ORDER BY id DESC",
          "and 1 ORDER BY id ASC"),
         "ledger", _l(), "id desc", 50, (SOURCE_ID,)),
    Read(("console/yardstick.py _ledger", "mind/rhythm.py _presence_samples"),
         "ledger", _l(event="tool_loop", ts=SINCE), "id", None, (EVENT_DESC,)),
    Read(("social/own_line.py ended_after",),
         "ledger", _l(event="tool_loop", ts=AFTER), "id asc", None, (EVENT_DESC,)),
    Read(("context/history.py _tool_loop_row (797b)",),
         "ledger", _l(ts=SINCE), "ts asc, id asc", 512,
         ("USING INDEX ledger_source_ts (source=? AND ts>?)",)),
    Read(("context/history.py heard_during", "context/history.py cut_points",
          "context/history.py _gateway_id_floor's window"),
         "ledger", _l(event="tool_loop", id=FROM), "id asc", 200,
         ("USING INDEX ledger_source_event_id (source=? AND <expr>=? AND id>?)",)),
    # -------------------------------------------------------------- turns
    Read(("11 literal sites: session_id = ? ORDER BY id DESC",
          "social/thread_note.py talk", "turn/engine.py _late_lines",
          "tools/memory.py _reply_before (by id)"),
         "turns", _t(session_id=SESSION), "id desc", 6, (SESSION_ID,)),
    Read(("turn/engine.py _late_lines (before his turn)",
          "social/thread_note.py talk (upto)"),
         "turns", _t(session_id=SESSION, id=BELOW), "id desc", 6,
         ("USING INDEX turns_session_id (session_id=? AND id<?)",)),
    Read(("tools/memory.py _reply_before (by seq)",
          "turn/engine.py _epoch_and_seq_for_speaker", "the session's turn_seq desc reads"),
         "turns", _t(session_id=SESSION), "turn_seq desc", 4,
         ("USING INDEX turns_session_seq (session_id=?)",)),
    Read(("5+4+2 literal sites: run_id = ? AND role = ? ORDER BY id [ASC|DESC]",
          "2 literal sites: run_id = ? ORDER BY id", "mind/cooling.py raised_line (by run)"),
         "turns", _t(run_id="r-798b-1", role="assistant"), "id desc", 1, (RUN,)),
    Read(("3+1 literal sites: role, session_id, source ORDER BY id DESC",
          "2 literal sites: role, session_id ORDER BY id DESC",
          "mind/residents.py heard (a session)", "console/series_views.py _reply_rows"),
         "turns", _t(role="user", session_id=SESSION, source=["voice", "web"]),
         "id desc", 50, (SESSION_ID,)),
    Read(("mind/people.py answered_relation", "mind/people.py stated_relation"),
         "turns", _t(role="user", session_id=SESSION, text={"like": "%lamp%"}),
         "id desc", 200, (SESSION_ID,)),
    Read(("social/own_line.py _after (by ts)",),
         "turns", _t(session_id=SESSION, ts=AFTER), "id desc", 50, (SESSION_ID,)),
    Read(("mind_loop/curiosity_answers.py sweep_turns", "mind/taste.py begin"),
         "turns", _t(session_id=SESSION, role="user", source=["voice", "web"], id=ABOVE,
                     ts=SINCE), "id asc", None,
         ("USING INDEX turns_session_id (session_id=? AND id>?)",)),
    Read(("mind/selfhood.py mine_his_views", "mind/cooling.py raised_line (no session)"),
         "turns", _t(role="user", source=["voice", "web"], id=ABOVE), "id", 2000,
         ("USING INTEGER PRIMARY KEY (rowid>?)",)),
    Read(("1 literal site: source_proposal_run = ?, role ORDER BY id DESC",),
         "turns", _t(source_proposal_run="r-798b-1", role="assistant"), "id desc", 1,
         ("USING INDEX turns_proposal (source_proposal_run=?)",)),
)

#: Plan fragments that are a walk on a table this size, whatever else it says.
NEVER = ("SCAN ledger", "SCAN turns", "USE TEMP B-TREE")


def seeded(store: Store) -> None:
    """Rows in both tables, then gx10-1's statistics in place of these."""
    for i in range(80):
        store.append("ledger", {"source": "gateway", "json": {
            "event": "body.pose" if i % 4 else "tool_loop", "n": i}}, writer=WRITER)
    for i in range(40):
        role = "user" if i % 2 == 0 else "assistant"
        store.append("turns", {"session_id": SESSION, "turn_seq": i + 1, "role": role,
                               "text": f"line {i}", "source": "voice" if role == "user"
                               else None, "run_id": f"r-798b-{i // 2}"}, writer=WRITER)
    conn = store._conn
    conn.execute("ANALYZE")
    conn.execute("DELETE FROM sqlite_stat1 WHERE tbl IN ('ledger', 'turns')")
    conn.executemany("INSERT INTO sqlite_stat1 (tbl, idx, stat) VALUES (?, ?, ?)", LIVE_STAT1)
    conn.execute("ANALYZE sqlite_schema")  # reload the statistics just written
    conn.commit()


def plan_of(store: Store, read: Read) -> str:
    """The read's one SELECT through `Store.query`, and its plan."""
    table = read.table
    newest = store.query(table, order="id desc", limit=1)[0]
    where = read.where(str(newest["ts"]), int(newest["id"]))
    seen: list[str] = []
    with store.reading() as reader:
        pass
    conns = (store._conn, reader)

    def trace(sql: str) -> None:
        if sql.lstrip().upper().startswith("SELECT") and f'"{table}"' in sql:
            seen.append(sql)

    for conn in conns:
        conn.set_trace_callback(trace)
    try:
        store.query(table, where=where, order=read.order, limit=read.limit)
    finally:
        for conn in conns:
            conn.set_trace_callback(None)
    assert len(seen) == 1, seen
    with store.reading() as conn:
        rows = conn.execute("EXPLAIN QUERY PLAN " + seen[0]).fetchall()
    return " | ".join(str(r[3]) for r in rows)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    with Store.open(tmp_path_factory.mktemp("plans") / "s.db") as handle:
        seeded(handle)
        yield handle


@pytest.mark.parametrize("read", READS, ids=[r.sites[0] for r in READS])
def test_798b_every_read_ordered_off_its_filter_keeps_its_plan(store, read) -> None:
    plan = plan_of(store, read)
    for fragment in read.plan:
        assert fragment in plan, f"{read.sites}: the plan moved: {plan}"
    for fragment in NEVER:
        assert fragment not in plan, f"{read.sites}: a walk: {plan}"


def test_798b_an_event_list_is_a_walk_on_the_live_statistics(store) -> None:
    """Why no `ledger` read lists events: on the live statistics `source = ?
    AND event IN (...) ORDER BY id` takes `ledger_source_id` and filters the
    source's every row by its event."""
    walk = Read(("an event list",), "ledger", _l(event=["tool_loop", "body.pose"]),
                "id desc", 50, ())
    assert SOURCE_ID in plan_of(store, walk)


def test_798b_the_statistics_are_the_live_ones(store) -> None:
    got = {tuple(r) for r in store._conn.execute(
        "SELECT tbl, idx, stat FROM sqlite_stat1 WHERE tbl IN ('ledger', 'turns')")}
    assert got == set(LIVE_STAT1)


def _plans_of_call(store: Store, call: Callable[[], Any]) -> list[str]:
    """Every `ledger` SELECT `call` makes, with its plan."""
    seen: list[str] = []
    with store.reading() as reader:
        pass
    conns = (store._conn, reader)

    def trace(sql: str) -> None:
        if sql.lstrip().upper().startswith("SELECT") and '"ledger"' in sql:
            seen.append(sql)

    for conn in conns:
        conn.set_trace_callback(trace)
    try:
        call()
    finally:
        for conn in conns:
            conn.set_trace_callback(None)
    with store.reading() as conn:
        return [" | ".join(str(r[3]) for r in conn.execute("EXPLAIN QUERY PLAN " + sql))
                for sql in seen]


def test_798b_the_event_list_reads_seek_each_event(store) -> None:
    """RED on 38d63721c: `_run_events_by_run` (the console's runs page) and
    `sourced_curiosities` listed their events and walked the source by id."""
    from brain.console import domain_views

    from mind import pages

    for call in (lambda: domain_views._run_events_by_run(store, ["r-798b-1"]),
                 lambda: pages.sourced_curiosities(store)):
        plans = _plans_of_call(store, call)
        assert plans, "the read made no ledger SELECT: no subject"
        for plan in plans:
            assert "ledger_source_event_id" in plan, f"a walk of the source: {plan}"
