"""BRIEF 621b: a pass has the time for its 16, and the goals it has do the 24.

`personality.md` sections 4 and 6; decisions 216, 219, 230. Four arms:

1. Sixteen research searches at the search host's gap (the real `web_search`
   through a `HostPacer` on a fake clock, worst-case jitter, the live p90
   latency) plus seventeen model requests at the live p90 fit inside the
   research pass's timeout. RED on 2d8b6e75: 498 s of work against 300 s.
2. A research pass under way is cancelled at once by a reply coming, however
   long its own timeout is (decision 216; 600's nested scope). A REGRESSION
   GUARD: green on 2d8b6e75 too, since raising the bound must not change it.
3. With gx10-1's live count of goals wanting a step (25 of 26 active, read
   2026-11-25 03:43Z), a simulated day takes about 24 steps. A GUARD of the
   arithmetic: green on 2d8b6e75, because each goal's own 12 h hold lets it
   step twice a day, 25 x 2 = 50, and the shared one-hour pressure is what
   holds the day at 24.
4. A goal whose step found nothing still rests by its own pressure while the
   others step (621's rest, at the live count).

EVERY INSTANT IS DERIVED FROM A SEEDED ROW OR A FAKE CLOCK (no date literal,
no real sleep in the timing arm). No network.
"""

from __future__ import annotations

import asyncio
import dataclasses
from types import SimpleNamespace

import pytest
from brain.mind_loop import inner_life
from brain.scheduler.hold import SpeechHold
from brain.store import Store
from brain.tools import ToolContext, web
from brain.tools.config import ToolsConfig
from brain.turn import engine as engine_mod
from mind.common import append_ledger, epoch, iso

from mind import goals

#: gx10-1, read-only, 2026-11-25 03:43Z: active goals of the nightly pass
#: whose own gates pass with their stamps aside (`goals._own_due_goal`).
LIVE_WANTING = 25
#: The same read's p90s, written here too so the arm reads them on a tree
#: that predates their constants (RED there on the timeout, not on a name).
SEARCH_P90_S = 2.8
MODEL_P90_S = 19.6
DAY_S = 86_400.0
TICK_S = 60.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-621b.db") as handle:
        yield handle


# ======================================== (1) sixteen lookups fit the timeout


class _Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    async def sleep(self, s: float) -> None:
        self.t += max(0.0, float(s))
        await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_sixteen_lookups_at_the_gap_fit_inside_the_pass_timeout():
    """The real `web_search`, deferrable (inside a pass's scope), through a
    yahoo pacer on a fake clock with the jitter at its worst; each search
    takes the live p90 latency, and each of the run's seventeen requests the
    live p90 model time. RED on 2d8b6e75: 498 s against 300 s."""
    from brain.gateway import deferrable

    clock = _Clock()
    pacer = web.HostPacer(clock=clock, sleep=clock.sleep, rng=lambda: 1.0)
    latency = getattr(inner_life, "PASS_SEARCH_S", SEARCH_P90_S)
    model = getattr(inner_life, "PASS_MODEL_S", MODEL_P90_S)

    def yahoo(query, *, max_results, timeout_s, route=None, page=1):
        clock.t += latency
        return [{"title": "t", "body": "b", "href": f"https://e/{query}"}]

    cfg = dataclasses.replace(ToolsConfig.from_env({}))
    tools = {t.name: t for t in web.build(cfg, search=yahoo, pacer=pacer,
                                          routes=web.SearchRoutes(("yahoo",)))}
    calls = engine_mod.MAX_PASS_TOOL_ITERATIONS
    assert calls == 16
    with deferrable.deferrable("bench 621b pass"):
        for n in range(calls):
            clock.t += model
            got = await tools["web_search"].executor({"query": f"q{n}"}, ToolContext())
            assert got["ok"] is True, got
    clock.t += model  # the tools-free request that concludes (610)
    assert clock.t > 16 * (web.HOST_GAPS["search.yahoo.com"] + latency)
    assert clock.t <= inner_life.PASS_TIMEOUT_RESEARCH_S, (
        f"16 lookups take {clock.t:.1f} s and the pass has "
        f"{inner_life.PASS_TIMEOUT_RESEARCH_S:g} s")
    #: And back to back, the pacer's gap binding every search (no model time
    #: between them to cover it), it still fits.
    clock2 = _Clock()
    pacer2 = web.HostPacer(clock=clock2, sleep=clock2.sleep, rng=lambda: 1.0)

    def yahoo2(query, *, max_results, timeout_s, route=None, page=1):
        clock2.t += latency
        return [{"title": "t", "body": "b", "href": f"https://e/{query}"}]

    tools2 = {t.name: t for t in web.build(cfg, search=yahoo2, pacer=pacer2,
                                           routes=web.SearchRoutes(("yahoo",)))}
    with deferrable.deferrable("bench 621b pass"):
        for n in range(calls):
            await tools2["web_search"].executor({"query": f"q{n}"}, ToolContext())
    worst = clock2.t + (calls + 1) * model
    assert worst <= inner_life.PASS_TIMEOUT_RESEARCH_S, worst


# ============================ (2) a reply cancels a research pass under way


@pytest.mark.asyncio
async def test_a_reply_cancels_a_research_pass_under_way(store):
    """A RESEARCH pass (its timeout now 600 s) is streaming when a reply
    becomes certain: its drive is aborted at once, nothing is applied or
    written while the reply is coming, and it runs again after its last
    audio. The cancel does not wait on the pass's own bound."""
    import httpx

    from tests.rules.test_600_what_a_voice_turn_still_waits_behind import (
        RUN,
        _pass_rows,
        _PassEngine,
        _until,
    )
    from tests.rules.test_ambient_abort import _mock_gateway

    append_ledger(store, "route", {"event": "bench.621b.seed"}, writer="test")
    now = float(epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"]))
    hold = SpeechHold()
    gates: list[asyncio.Event] = []

    class _Stream(httpx.AsyncByteStream):
        def __init__(self, gate: asyncio.Event) -> None:
            self.gate = gate

        async def __aiter__(self):
            await self.gate.wait()
            body = '{"choices": [{"index": 0, "delta": {"content": "Nothing to add."}}]}'
            yield f"data: {body}\n\n".encode()
            yield b"data: [DONE]\n\n"

    def handler(_request):
        gate = asyncio.Event()
        gates.append(gate)
        return httpx.Response(200, stream=_Stream(gate),
                              headers={"content-type": "text/event-stream"})

    gw = _mock_gateway(handler)
    gw.ambient_hold = hold
    engine = _PassEngine(store, gw)
    mind = SimpleNamespace(store=store, now=lambda: now, gateway=gw, _hold=hold,
                           engine=engine, asleep=lambda: False,
                           config=SimpleNamespace(session_id="bench-621b", eyes=False,
                                                  tz="UTC"))
    faculty = inner_life.InnerLife(mind)
    assert faculty._budget(True)[1] == inner_life.PASS_TIMEOUT_RESEARCH_S
    try:
        task = asyncio.ensure_future(faculty._pass(inner_life.quiet_trigger(0.9), now=now,
                                                   research=True))
        assert await _until(lambda: len(gates) == 1 and bool(gw.ambient_in_flight()))
        assert hold.reply_coming(RUN)
        assert gw.abort_deferrable(reason=f"reply coming ({RUN})"), \
            "the research pass's drive ran on through the reply"
        assert await _until(lambda: engine.tasks[0].done())
        assert not task.done(), "the aborted pass was taken as a pass"
        assert engine.submitted == ["r-pass-1"]
        assert _pass_rows(store) == [], "the aborted pass wrote its row"
        hold.reply_over(RUN, "last audio")
        assert await _until(lambda: len(gates) == 2)
        gates[1].set()
        got = await asyncio.wait_for(task, 10.0)
    finally:
        for gate in gates:
            gate.set()
        await gw.aclose()
    assert got["run_id"] == "r-pass-2" and got["state"] == "FINAL"
    assert got["research"] is True


# ================================= (3) the live goal count takes about 24 a day


def _seeded_now(store) -> float:
    append_ledger(store, "route", {"event": "bench.621b.day"}, writer="test")
    return float(epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"]))


def _live_goals(now: float, n: int) -> dict:
    state = goals.empty_state()
    for k in range(n):
        g = goals.mint(state, title=f"Understand subject number {k} of his", now=now,
                       next_step=f"Read about subject number {k}")
        assert g is not None
    return state


def _day(state: dict, start: float, *, fruitless: str = "") -> list[str]:
    """A mull a minute for a day; each due goal is stepped as
    `record_daily_step` stamps it, or, for `fruitless`, as a lookup that
    found nothing stamps it (`goals._lookup_onto`)."""
    stepped = []
    t = start
    while t < start + DAY_S:
        goal = goals.daily_step_goal(state, t)
        if goal is not None:
            live = goals.find(state, goal["id"])
            if str(goal["id"]) == fruitless:
                live[getattr(goals, "FRUITLESS_AT_FIELD", "fruitless_at")] = iso(t)
            else:
                live[goals.STEP_AT_FIELD] = iso(t)
                live["last_progressed"] = iso(t)
            stepped.append(str(goal["id"]))
        t += TICK_S
    return stepped


def test_with_the_live_goal_count_a_day_takes_about_24_steps(store):
    """25 goals wanting a step: about 24 steps, no goal more than twice."""
    now = _seeded_now(store)
    stepped = _day(_live_goals(now, LIVE_WANTING), now)
    assert 22 <= len(stepped) <= 25, len(stepped)
    assert max(stepped.count(g) for g in set(stepped)) <= 2


def test_a_fruitless_goal_still_rests_at_the_live_count(store):
    """The goal whose every step finds nothing is taken once, then rests by
    its own pressure while the others take the day's steps."""
    now = _seeded_now(store)
    state = _live_goals(now, LIVE_WANTING)
    first = goals.daily_step_goal(state, now)
    assert first is not None
    stepped = _day(state, now, fruitless=str(first["id"]))
    assert stepped.count(str(first["id"])) <= 2, stepped.count(str(first["id"]))
    assert stepped[1] != stepped[0], "the fruitless goal took the next turn"
    assert 22 <= len(stepped) <= 25, len(stepped)
