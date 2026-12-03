"""Brief 751: lookups from a stable partial (the follower design's F2, 3.6).

Today the early judgement starts at his commit (+670 ms after speech ends,
done at +1,177 ms; 743) and the reply's request is out at +701 ms, so what it
finds is folded in late or re-issued. Now a slim Tier B pass on a partial
that is stable (unchanged `PARTIAL_STABLE_S`, or at a clause end) names the
lookups and they run while he speaks. Plus brief 756's interface: the slim
pass's `react`, handed on as a `Reaction`. Tier B and the tools are faked.
Each test was seen RED on dfd078807 (no `LateContext.partial`).
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from brain.turn import late_context as lc

SESSION = "bench-751"
GUARD_BODY = {"ok": True, "count": 1,
              "text": "Toronto tomorrow: 4 C, light snow. (source: weather.example)"}


class Gateway:
    """Tier B faked: the slim pass answers `slim`, the commit's judgement
    `judge`; every request is kept."""

    def __init__(self, slim: dict[str, Any], judge: dict[str, Any] | None = None) -> None:
        self.slim, self.judge = slim, judge or {"web_query": "", "memory_query": ""}
        self.requests: list[Any] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        return self.slim if req.schema_name == "late_context_partial" else self.judge


@dataclass
class Tools:
    """The registry's `web_search` and `recall_memory`, faked; `gate` holds
    each call open until set."""

    calls: list[tuple[str, str]] = field(default_factory=list)
    gate: asyncio.Event | None = None

    async def __call__(self, name: str, arguments_json: str) -> Any:
        self.calls.append((name, json.loads(arguments_json)["query"]))
        if self.gate is not None:
            await self.gate.wait()
        return GUARD_BODY if name == "web_search" else {"ok": True, "hits": []}


@dataclass
class Turn:
    text: str


@dataclass
class Run:
    run_id: str
    turn: Turn
    session_id: str = SESSION


def _slim(web: str = "", memory: str = "", act: str = "none",
          emotion: str = "") -> dict[str, Any]:
    return {"web_query": web, "memory_query": memory,
            "react": {"act": act, "emotion": emotion}}


async def _settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


# ---- F2: running before his commit -----------------------------------------

def test_a_lookup_named_from_a_partial_is_running_before_his_commit():
    async def run() -> None:
        tools = Tools(gate=asyncio.Event())
        late = lc.LateContext(Gateway(_slim(web="weather Toronto tomorrow")))
        assert late.partial(SESSION, "What's the weather in Toronto tomorrow,",
                            execute=tools)
        await _settle()
        assert tools.calls == [("web_search", "weather Toronto tomorrow")]
        [lookup] = late.holding.of_session(SESSION)
        assert lookup.in_flight and lookup.origin == lc.PARTIAL and not lookup.run_id
        tools.gate.set()

    asyncio.run(run())


def test_a_partial_is_stable_only_once_it_stands_unchanged():
    async def run() -> None:
        gw = Gateway(_slim(web="weather Toronto"))
        late = lc.LateContext(gw)
        tools = Tools()
        assert not late.partial(SESSION, "what is the weather", execute=tools)
        await asyncio.sleep(lc.PARTIAL_STABLE_S / 2)
        late.partial(SESSION, "what is the weather in", execute=tools)
        await asyncio.sleep(lc.PARTIAL_STABLE_S / 2 + 0.05)
        assert gw.requests == [], "it changed: not stable yet"
        await asyncio.sleep(lc.PARTIAL_STABLE_S / 2 + 0.05)
        await _settle()
        assert [r.schema_name for r in gw.requests] == ["late_context_partial"]

    asyncio.run(run())


# ---- F2: words that did not survive ----------------------------------------

def test_a_lookup_whose_words_did_not_survive_is_dropped_and_issued_again_at_commit():
    async def run() -> None:
        tools = Tools(gate=asyncio.Event())
        gw = Gateway(_slim(web="weather Toronto tomorrow"),
                     judge={"web_query": "weather Ottawa tomorrow", "memory_query": ""})
        late = lc.LateContext(gw)
        late.partial(SESSION, "What's the weather in Toronto,", execute=tools)
        await _settle()
        [early] = late.holding.of_session(SESSION)

        assert late.start(Run("r1", Turn("What's the weather in Ottawa tomorrow?")),
                          execute=tools)
        await _settle()
        assert early.state == lc.DROPPED and early.reason == "words did not survive"
        assert [r.schema_name for r in gw.requests] == ["late_context_partial",
                                                       "late_context"]
        assert ("web_search", "weather Ottawa tomorrow") in tools.calls
        tools.gate.set()

    asyncio.run(run())


def test_a_lookup_whose_words_survived_is_the_runs_and_is_not_named_twice():
    async def run() -> None:
        tools = Tools()
        gw = Gateway(_slim(web="weather Toronto tomorrow"),
                     judge={"web_query": "weather Toronto tomorrow", "memory_query": ""})
        late = lc.LateContext(gw)
        late.partial(SESSION, "What's the weather in Toronto tomorrow,", execute=tools)
        await _settle()
        run_ = Run("r1", Turn("What's the weather in Toronto tomorrow?"))
        late.start(run_, execute=tools)
        await _settle()
        [lookup] = late.holding.of_run("r1")
        assert lookup.origin == lc.PARTIAL
        assert tools.calls == [("web_search", "weather Toronto tomorrow")], "once"
        tail = late.tail_for(run_)
        assert "light snow" in tail, tail

    asyncio.run(run())


# ---- F2: his onset does not cancel his own turn's lookup -------------------

def test_his_onset_does_not_cancel_his_own_turns_lookup():
    async def run() -> None:
        tools = Tools(gate=asyncio.Event())
        late = lc.LateContext(Gateway(_slim(web="weather Toronto tomorrow")))
        late.partial(SESSION, "What's the weather in Toronto tomorrow,", execute=tools)
        await _settle()
        [lookup] = late.holding.of_session(SESSION)
        late.on_onset()  # he pauses, and goes on
        await _settle()
        assert lookup.in_flight and lookup.state == lc.PENDING
        tools.gate.set()
        await _settle()
        assert lookup.ready

    asyncio.run(run())


# ---- web text stays fenced --------------------------------------------------

def test_a_partials_web_text_is_the_guards():
    async def run() -> None:
        tools = Tools()
        late = lc.LateContext(Gateway(_slim(web="weather Toronto tomorrow")))
        late.partial(SESSION, "What's the weather in Toronto tomorrow,", execute=tools)
        await _settle()
        [lookup] = late.holding.of_session(SESSION)
        assert lookup.text == lc.LateContext._web_text(lookup.query, GUARD_BODY)
        from brain.tools.web import guard_search_text

        assert guard_search_text(lookup.query, GUARD_BODY["text"]).splitlines()[0] \
            in lookup.text

    asyncio.run(run())


# ---- 756's interface: `react` ------------------------------------------------

def test_the_slim_pass_hands_a_wordless_act_on_and_none_is_nothing():
    async def run() -> None:
        got: list[lc.Reaction] = []
        late = lc.LateContext(Gateway(_slim(act="tilt", emotion="curious")))
        late.reacted = got.append
        late.partial(SESSION, "So I found a weird bug today,", execute=Tools())
        await _settle()
        assert [(r.act, r.emotion, r.utterance) for r in got] == [("tilt", "curious", 1)]
        assert got[0].partial == "So I found a weird bug today,"

        quiet: list[lc.Reaction] = []
        late2 = lc.LateContext(Gateway(_slim(act="none", emotion="happy")))
        late2.reacted = quiet.append
        late2.partial(SESSION, "So I found a weird bug today,", execute=Tools())
        await _settle()
        assert quiet == []

    asyncio.run(run())
    assert lc.validate_react({"act": "nod", "emotion": "happy"}) is None
    assert lc.validate_react({"act": "look", "emotion": "smug"}) is None
    assert lc.validate_react({"act": "antenna", "emotion": "excited"}) == ("antenna",
                                                                           "excited")
    assert lc.slim_schema()["properties"]["react"]["properties"]["act"]["enum"][0] == "none"
