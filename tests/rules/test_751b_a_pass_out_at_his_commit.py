"""Brief 751b: the slim pass still out at his commit names the run's lookups.

Live 12-04 (gx10-1, session 'reachy'): 128 slim passes (`late_context_partial`,
none failed) and one `late_context` row with a `partial` lookup (02:02Z). In
28 of 41 of his turns with a pass, the pass was still out when the commit
came: `adopt` had already run, so what it named started with no run, was in
no row, and was dropped by his next commit. Five such web searches are in
brain.log with no row (04:51:36, 07:02:22, 07:02:24, 07:03:53, 15:44:56Z).

The shape is r1f260befe3b3 (07:03Z): first partial 48.77, "Okay, apparently
it is" (its pass named nothing), then "Okay, apparently it is polyvinyl
alcohol" stood 0.6 s, the pass's call 51.630 to 52.781; VAD speech end
51.602, the second pass's final "Okay, apparently it is polyvinyl alcohol."
at 51.760, the run 51.767; its judgement named nothing; the pass's search
"polyvinyl alcohol disposal in water" answered at 53.054 and was written
nowhere. Tier B and the tools are faked; each test was seen RED on 0fd6b50ee.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from brain.turn import late_context as lc

SESSION = "bench-751b"
FIRST = "Okay, apparently it is"
LAST = "Okay, apparently it is polyvinyl alcohol"
FINAL = "Okay, apparently it is polyvinyl alcohol."
QUERY = "polyvinyl alcohol disposal in water"
EMPTY = {"web_query": "", "memory_query": ""}
BODY = {"ok": True, "count": 1,
        "text": "PVA dissolves in water and is broken down by bacteria. (source: x.example)"}


def _slim(web: str = "") -> dict[str, Any]:
    return {"web_query": web, "memory_query": "", "react": {"act": "none", "emotion": ""}}


class Gateway:
    """The slim passes answer `slims` in order, each held until `release`;
    the commit's judgement answers `judge` at once."""

    def __init__(self, slims: list[dict[str, Any]], judge: dict[str, Any] | None = None):
        self.slims, self.judge = list(slims), judge or EMPTY
        self.out: list[asyncio.Event] = []
        self.names: list[str] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.names.append(req.schema_name)
        if req.schema_name != "late_context_partial":
            return self.judge
        gate = asyncio.Event()
        self.out.append(gate)
        answer = self.slims.pop(0)
        await gate.wait()
        return answer


@dataclass
class Tools:
    calls: list[tuple[str, str]] = field(default_factory=list)

    async def __call__(self, name: str, arguments_json: str) -> Any:
        self.calls.append((name, json.loads(arguments_json)["query"]))
        return BODY if name == "web_search" else {"ok": True, "hits": []}


@dataclass
class Turn:
    text: str


@dataclass
class Run:
    run_id: str
    turn: Turn
    session_id: str = SESSION


async def _settle() -> None:
    for _ in range(10):
        await asyncio.sleep(0)


async def _to_commit(late: lc.LateContext, gw: Gateway, tools: Tools) -> Run:
    """His two partials as they came; the commit lands while the second
    partial's pass is out."""
    late.partial(SESSION, FIRST, execute=tools)
    await asyncio.sleep(lc.PARTIAL_STABLE_S + 0.05)
    await _settle()
    gw.out[0].set()  # "Okay, apparently it is": nothing named
    await _settle()
    late.partial(SESSION, LAST, execute=tools)
    await asyncio.sleep(lc.PARTIAL_STABLE_S + 0.05)
    await _settle()
    assert len(gw.out) == 2, "the pass on his last partial is out"
    run = Run("r1f260befe3b3", Turn(FINAL))
    assert late.start(run, execute=tools)
    await _settle()
    return run


def test_a_pass_out_at_his_commit_is_the_runs_and_is_written():
    async def go() -> None:
        gw, tools = Gateway([_slim(), _slim(web=QUERY)]), Tools()
        late = lc.LateContext(gw)
        run = await _to_commit(late, gw, tools)
        gw.out[1].set()
        await _settle()
        assert tools.calls == [("web_search", QUERY)]
        [lookup] = late.holding.of_run(run.run_id)
        assert lookup.origin == lc.PARTIAL and lookup.ready, lookup
        assert not [x for x in late.holding.of_session(SESSION) if not x.run_id], \
            "nothing left with no run"
        late.reply_done(run)
        row = late.row(run)
        assert row is not None
        assert [(x["source"], x["origin"]) for x in row["lookups"]] == [("web", "partial")]
        assert late.counters["partial_adopted"] == 1

    asyncio.run(go())


def test_a_pass_out_at_his_commit_does_not_name_what_the_judgement_named():
    async def go() -> None:
        gw = Gateway([_slim(), _slim(web=QUERY)],
                     judge={"web_query": QUERY, "memory_query": ""})
        tools = Tools()
        late = lc.LateContext(gw)
        run = await _to_commit(late, gw, tools)
        gw.out[1].set()
        await _settle()
        assert tools.calls == [("web_search", QUERY)], "once"
        assert [x.origin for x in late.holding.of_run(run.run_id)] == ["judged"]

    asyncio.run(go())


def test_a_pass_out_at_his_commit_whose_words_did_not_survive_starts_nothing():
    async def go() -> None:
        gw = Gateway([_slim(), _slim(web=QUERY)])
        tools = Tools()
        late = lc.LateContext(gw)
        late.partial(SESSION, FIRST, execute=tools)
        await asyncio.sleep(lc.PARTIAL_STABLE_S + 0.05)
        await _settle()
        gw.out[0].set()
        await _settle()
        late.partial(SESSION, LAST, execute=tools)
        await asyncio.sleep(lc.PARTIAL_STABLE_S + 0.05)
        await _settle()
        assert late.start(Run("r2", Turn("Okay, apparently it is not that.")),
                          execute=tools)
        await _settle()
        gw.out[1].set()
        await _settle()
        assert tools.calls == []
        assert late.holding.of_session(SESSION) == []

    asyncio.run(go())
