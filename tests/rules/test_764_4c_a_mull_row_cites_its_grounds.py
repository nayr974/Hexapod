"""BRIEF 764 (4c): the mull's own row cites its grounds.

`mind.inner_life.mull` rows carried no cites (gx10-1, read-only: none of the
day's rows has the key), so a later read could not see what a mull stood on.
Now the row carries `cites` the way 738's `pass_cites` does for a curiosity:
the pass's run, each tool call it made, and -- for a pass about a
conversation that ended -- the turns it was shown (`kind: "shown"`).

Real `Store` under tmp_path, the real `RunEngine` with one read-only tool over
a scripted gateway; no model is called.
"""

from __future__ import annotations

import time

import pytest
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.tools import Tool, ToolRegistry
from brain.turn import ManualClock, RunEngine

from tests.rules.test_465_an_inner_life_pass_thinks_it_does_not_answer import assembler


class _Scripted:
    def __init__(self, *passes) -> None:
        self.passes = [list(p) for p in passes]
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        index = min(len(self.requests) - 1, len(self.passes) - 1)
        return self._run(self.passes[index])

    async def _run(self, deltas):
        for d in deltas:
            yield d
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        pass


def _registry() -> ToolRegistry:
    async def recall_memory(args, ctx):
        return {"found": 1, "memories": ["the charger's green light"]}

    return ToolRegistry([Tool(
        name="recall_memory", description="search memory",
        parameters={"type": "object", "properties": {"query": {"type": "string"}},
                    "additionalProperties": False},
        executor=recall_memory, timeout_s=5.0, family="memory", read_only=True)])


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-764.db") as s:
        yield s


def _mind(store, gw):
    asm = assembler(store)
    asm.align(lambda t: int(round(len(t.split()) / 0.75)))
    engine = RunEngine(store=store, gateway=gw, assembler=asm, tools=_registry(),
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0)
    return MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True), clock=time.time)


def _mull_rows(store) -> list[dict]:
    rows = store.query("ledger", where={"source": il.LEDGER_SOURCE}, order="id")
    return [r["json"] for r in rows
            if isinstance(r.get("json"), dict) and r["json"].get("event") == il.MULL_EVENT]


@pytest.mark.asyncio
async def test_a_mull_row_cites_its_run_and_its_tool_calls(store):
    gw = _Scripted(
        [ToolCallDelta(id="", name="recall_memory",
                       arguments_json='{"query": "the green light"}')],
        [TextDelta(text="NOTE the light is the charger\nTHOUGHT It is the charger.\n")])
    got = await il.InnerLife(_mind(store, gw)).mull("act")
    assert got.get("run_id")
    (row,) = _mull_rows(store)
    cites = row.get("cites")
    assert cites, "the mull's row cites nothing"
    assert cites[0] == {"table": "run", "id": str(got["run_id"]), "kind": got["trigger"]}
    calls = [c for c in cites if c.get("kind") == "tool_call"]
    assert len(calls) == 1 and calls[0]["table"] == "ledger"
    (call_row,) = store.query("ledger", where={"id": calls[0]["id"]}, limit=1)
    assert call_row["json"]["run_id"] == got["run_id"]


def test_an_ended_pass_also_cites_the_turns_it_was_shown(store, monkeypatch):
    monkeypatch.setattr(il, "shown_turns", lambda store, *, now, session_id="reachy": [7, 9])
    cites = il.mull_cites(store, "r1", il.TRIGGER_ENDED, now=1000.0)
    assert cites[0] == {"table": "run", "id": "r1", "kind": il.TRIGGER_ENDED}
    assert cites[-2:] == [{"table": "turns", "id": 7, "kind": "shown"},
                          {"table": "turns", "id": 9, "kind": "shown"}]
    other = il.mull_cites(store, "r1", "quiet_pressure", now=1000.0)
    assert not [c for c in other if c["kind"] == "shown"]


def test_a_mull_that_ran_no_pass_cites_nothing(store):
    assert il.mull_cites(store, None, "quiet_pressure", now=1000.0) == []
