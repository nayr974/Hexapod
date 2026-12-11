"""BRIEF 795: every marked moment and every made thing is reachable by recall.

794 (`docs/results/794-store-health.md` section 6) found `recall_memory`'s
moments leg reading the newest 500 `memory` ledger rows and filtering for
`mark_moment` in Python. The tool's own `recall_memory` call rows fill that
window, so on 2026-12-04 it reached 91 of 4,191 marked moments, and the made
leg (the newest 500 `social` rows) reached 0 of 2. The legs now ask the store
for the event itself on the existing `ledger_source_event_id` index, and the
facts for their key range on `state.key`'s unique index, with no cap in the
old one's place (decision 352: recall that is in the reply, at once).

Each test was seen red on the pre-fix code (862f08336).
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
from collections import Counter
from typing import Any

import pytest
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig

#: More than the old window, so a row written before them lay outside it.
FILLER = 600


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def _tools() -> dict[str, Any]:
    #: No session scope, so the bench session may mark (the robot's own
    #: session is never used here).
    cfg = dataclasses.replace(ToolsConfig.from_env({}), memory_sessions=())
    return {tool.name: tool for tool in memory_tool.build(cfg)}


def _ctx(store: Store) -> ToolContext:
    return ToolContext(store=store, session_id="bench-795", run_id="run-795")


def _memory_source() -> str:
    return ToolsConfig.from_env({}).memory_ledger_source


def _mark(store: Store, moment: str) -> None:
    out = asyncio.run(_tools()["mark_moment"].executor(
        {"moment": moment, "rests_on": "guess"}, _ctx(store)))  # BRIEF 957
    assert out["ok"] is True, out


def _fill(store: Store, source: str, event: str, n: int = FILLER) -> None:
    """`n` rows of the same source that are not the leg's event: the tool's
    own `recall_memory` call rows, as on the robot."""
    for i in range(n):
        store.append("ledger", {"source": source, "json": {"event": event, "i": i}},
                     writer="test-795")


def _recall(store: Store, query: str, kind: str) -> dict[str, Any]:
    out = asyncio.run(_tools()["recall_memory"].executor(
        {"query": query, "kind": kind}, _ctx(store)))
    assert out["ok"] is True, out
    return out


def test_a_marked_moment_older_than_the_newest_500_rows_is_recalled(store):
    _mark(store, "Ryan got the gripper to close on the first try")
    _fill(store, _memory_source(), "recall_memory")
    out = _recall(store, "gripper", "moment")
    assert any("gripper to close" in line for line in out["memories"]), out


def test_a_made_thing_older_than_the_newest_500_rows_is_recalled(store):
    store.append("ledger", {"source": memory_tool.MADE_SOURCE, "json": {
        "event": memory_tool.MADE_EVENT, "goal_id": "g-795", "topic": "tide pools",
        "text": "A short piece on what lives in tide pools."}}, writer="test-795")
    _fill(store, memory_tool.MADE_SOURCE, "turn_marks")
    out = _recall(store, "g-795", "made")
    assert len(out["memories"]) == 1, out
    assert "what lives in tide pools" in out["memories"][0]


def test_two_different_moments_on_one_subject_come_back_as_two(store):
    _mark(store, "The kettle boiled dry while Ryan was on a call")
    _fill(store, _memory_source(), "recall_memory")
    _mark(store, "Ryan bought a new kettle with a whistle")
    out = _recall(store, "kettle", "moment")
    kettle = [line for line in out["memories"] if "kettle" in line]
    assert len(kettle) == 2, out
    assert any("boiled dry" in line for line in kettle)
    assert any("whistle" in line for line in kettle)


class _Spy:
    """A read connection that notes each statement it is given."""

    def __init__(self, conn: Any, seen: list[tuple[str, tuple[Any, ...]]]) -> None:
        self._conn, self._seen = conn, seen

    def execute(self, sql: str, params: Any = ()) -> Any:
        self._seen.append((sql, tuple(params)))
        return self._conn.execute(sql, params)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._conn, name)


def _seed(store: Store) -> None:
    """A store shaped like the robot's: the legs' rows among many others of
    the same sources and of other sources, and facts among other state keys."""
    source = _memory_source()
    for i in range(40):
        _mark(store, f"moment number {i} about the garden")
    _fill(store, source, "recall_memory", 300)
    _fill(store, memory_tool.MADE_SOURCE, "turn_marks", 300)
    _fill(store, "gateway", "body.pose", 300)
    store.append("ledger", {"source": memory_tool.MADE_SOURCE, "json": {
        "event": memory_tool.MADE_EVENT, "goal_id": "g-1", "topic": "garden",
        "text": "A note on the garden."}}, writer="test-795")
    for i in range(60):
        store.set("state", f"fact.ryan.pref.garden-{i}", {"json": {
            "who": "ryan", "kind": "pref", "fact": f"Ryan likes garden bed {i}"}},
            writer="test-795")
        store.set("state", f"curiosity.q{i}", {"json": {"question": f"q {i}"}},
                  writer="test-795")
        store.set("state", f"mind.thing.{i}", {"json": {"v": i}}, writer="test-795")


def test_the_legs_plans_use_the_index_on_a_seeded_store(store, monkeypatch):
    _seed(store)
    #: The day-stamped leg's day is the seeded fact's own, never a literal.
    day = str(store.get("state", "fact.ryan.pref.garden-0")["updated_at"])[:10]
    seen: list[tuple[str, tuple[Any, ...]]] = []
    reading = store.reading

    @contextlib.contextmanager
    def spying():
        with reading() as conn:
            yield _Spy(conn, seen)

    monkeypatch.setattr(store, "reading", spying)
    counts: Counter[str] = Counter()
    source = _memory_source()
    assert memory_tool._recall_moments(store, source, "garden", None, counts)
    assert memory_tool._recall_made(store, "garden", None, counts)
    assert memory_tool._recall_facts(store, "garden", None, None, counts)
    assert memory_tool._recall_facts(store, "garden", "ryan", None, counts)
    #: The day-stamped leg: the same three reads by the days asked.
    memory_tool._recall_day_stamped(store, source, day, day, counts)
    monkeypatch.undo()

    legs = [(sql, params) for sql, params in seen
            if sql.startswith("SELECT") and (' FROM "ledger"' in sql or ' FROM "state"' in sql)]
    assert len(legs) == 7, legs
    for sql, params in legs:
        plan = " | ".join(str(row[3]) for row in store.read_sql(
            "EXPLAIN QUERY PLAN " + sql, params))
        assert "LIMIT" not in sql, f"a cap in the old one's place: {sql}"
        if ' FROM "ledger"' in sql:
            assert "USING INDEX ledger_source_event_id (source=? AND <expr>=?)" in plan, (
                f"{sql}: {plan}")
            assert "TEMP B-TREE" not in plan, f"{sql} sorts: {plan}"
        else:
            #: BRIEF 940: the fact leg reads the STANDING facts, the key
            #: range on the status index (`memory.standing_facts_where`).
            assert ("SEARCH state USING INDEX sqlite_autoindex_state_1 (key>? AND key<?)"
                    in plan) or ("SEARCH state USING INDEX state_curiosity_status "
                                 "(<expr>=? AND key>? AND key<?)" in plan), f"{sql}: {plan}"
        assert "SCAN" not in plan, f"{sql} scans: {plan}"


def test_no_moment_or_made_is_dropped_by_a_count(store):
    """No new cap in the old one's place: every row of the event is read."""
    for i in range(3):
        _mark(store, f"tidepool visit {i}")
        _fill(store, _memory_source(), "recall_memory", 250)
    counts: Counter[str] = Counter()
    lines = memory_tool._recall_moments(store, _memory_source(), "tidepool", None, counts)
    assert counts["moment"] == 3 and len(lines) == 3, lines

