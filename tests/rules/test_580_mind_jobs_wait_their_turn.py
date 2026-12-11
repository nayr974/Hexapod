"""BRIEF 580: the mind jobs that time out at a quarter past.

11-22 01:15Z: `mind_presence` x3, `mind_rhythm`, `mind_residents` and
`mind_taste` timed out inside one minute (and the same shape on 11-20 and
11-21). THE CAUSE, from the code: `MindLoop.tick_taste` held the mind loop's
one lock (`MindLoop._lock`) across the whole verdict scan in a worker thread,
so across every Tier A verdict call of it, and every other mind job takes that
lock first; on a quarter hour with Tier A busy with Ryan's turns, the scan ran
long and the others queued on the lock to their own caps. The scheduler's cap
measured queue time as the job's own (`Scheduler._run_capped` slept
`wall_cap_s` once), and a cancelled scan's thread ran on and wrote its cursor
after the job was recorded as timed out.

Every arm runs on real seconds, small ones, over the REAL `ModelGateway` and
an `httpx.MockTransport` engine that serves ONE request at a time (nothing is
sent anywhere). Each was seen to fail on the pre-580 code.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re

import httpx
import pytest
from brain.decision import questions as q
from brain.gateway import GatewayConfig, JsonRequest, ModelGateway, TierConfig
from brain.mind_loop.loop import TASTE_JOB, MindConfig, MindLoop
from brain.scheduler import JobLedger, JobsFile, JobSpec, RealTime, Scheduler
from brain.scheduler.hold import SpeechHold, until_released
from brain.scheduler.ledger import TIMEOUT_EXIT_CODE
from brain.store import Store

from mind import taste

TZ = "America/Vancouver"
#: One engine request, in seconds of real time.
CALL_S = 0.15
#: The caps the arms give their jobs: over one call, under six in a row.
CAP_S = 0.5
SESSION = MindConfig().session_id

pytestmark = pytest.mark.asyncio


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "t580.db") as handle:
        yield handle


class OneAtATime:
    """A scripted engine that serves one request at a time, `CALL_S` each."""

    def __init__(self, call_s: float = CALL_S) -> None:
        self.call_s = call_s
        self.served = 0
        self.lock = asyncio.Lock()

    async def handle(self, request: httpx.Request) -> httpx.Response:
        async with self.lock:
            await asyncio.sleep(self.call_s)
            self.served += 1
        content = json.dumps({"verdict": q.VERDICT_LIKES, "target": "blue mug"})
        if b"taste_sign" in request.content:
            #: BRIEF 946 (1): the exchange's sign, read before the origin.
            content = json.dumps({"sign": "liking"})
        elif b"taste_origin" in request.content:
            #: BRIEF 930: the origin judgement asked before a liking is
            #: written: `own`, citing the earlier line of its own shown.
            #: BRIEF 945/946: answered as a real own taste of a thing is: the
            #: target a thing, its own ground found, the sign its liking.
            shown = json.loads(request.content)["messages"][-1]["content"]
            own = re.findall(r"^\[(E\d+)\] \(own_line\) ", shown, re.M)
            content = json.dumps({
                "target_is": "thing", "own_ground_found": "yes",
                "shown_sign": "liking", "origin": "own", "cites": [
                    {"row": t, "kind": "own_line"} for t in own[:1]], "why": "its own"})
        return httpx.Response(200, json={
            "id": f"chatcmpl-{self.served}",
            "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        })


def gateway(engine: OneAtATime, hold=None) -> ModelGateway:
    config = GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="tier-b"),
    )
    return ModelGateway(config, transport=httpx.MockTransport(engine.handle),
                        ambient_hold=hold)


def scheduler(store, specs, handlers) -> Scheduler:
    return Scheduler(jobs=JobsFile(timezone=TZ, jobs=tuple(specs)),
                     handlers=handlers, ledger=JobLedger(store), time=RealTime(TZ))


def ask(gw: ModelGateway, consumer: str):
    async def job():
        return await gw.complete_json(JsonRequest(
            tier="a", priority=1, deadline_s=5.0,
            messages=[{"role": "user", "content": consumer}],
            schema={"type": "object"}, schema_name="t580", max_tokens=8,
            tags={"consumer": consumer}))
    return job


def seed_voiced(store, n: int) -> list[int]:
    #: BRIEF 930: an earlier line of its own about the mug, never voiced (so
    #: never scanned), which the origin judgement cites to write the liking.
    store.append("turns", {"session_id": SESSION, "role": "assistant",
                           "text": "the blue mug is the one I like"}, writer="test")
    ids = []
    for i in range(n):
        turn_id = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                         "text": f"I really love the blue mug, {i}"},
                               writer="test")
        store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                                 writer="test")
        ids.append(turn_id)
    store.set("state", "room_now",
              {"json": {"objects": [{"key": "mug", "label": "blue mug"}]}}, writer="test")
    return ids


def mind(store, gw) -> MindLoop:
    return MindLoop(store=store, gateway=gw,
                    config=MindConfig(enabled=True, taste_verdicts=True))


def shadows(store) -> list:
    return [r for r in store.query("ledger", where={"source": "taste"})
            if r["json"].get("event") == "verdict_shadow"]


# ----------------------------------------------- six jobs, one engine, one tick


async def test_six_jobs_released_in_the_same_tick_all_complete(store):
    """Six jobs, each one model call, fired together against an engine that
    serves one at a time: the sixth's call is served after five others
    (~0.75 s), past its 0.5 s cap. Each waits its turn on its tier
    (`ModelGateway._job_turn`) and the wait is not its own work, so all six
    complete. Pre-580: the queue was charged to the cap and the late ones
    timed out."""
    engine = OneAtATime()
    gw = gateway(engine)
    names = [f"job{i}" for i in range(6)]
    specs = [JobSpec(name=n, every_s=900, wall_cap_s=CAP_S) for n in names]
    sched = scheduler(store, specs, {n: ask(gw, n) for n in names})
    sched.arm()

    results = await asyncio.gather(*(sched.run_job(n) for n in names))

    assert [r.status for r in results] == ["success"] * 6, [r.detail for r in results]
    assert engine.served == 6
    await gw.aclose()


# ---------------------------- a job over its cap on its OWN call stays due


async def test_a_job_whose_own_call_exceeds_its_cap_names_it_and_stays_due(store, caplog):
    """`mind_taste` with one line and an engine whose one call outlasts the
    cap: the run is the timeout (exit 124), its detail and its ONE WARNING
    name the call it was in, and the line stays due -- no cursor moved, no
    shadow row, even after the call would have answered -- and the next
    fire mints it. Pre-580: the detail named nothing, and the cancelled
    scan's thread ran on and advanced the cursor past the line."""
    seed_voiced(store, 1)
    slow = OneAtATime(call_s=0.6)
    gw = gateway(slow)
    loop = mind(store, gw)
    spec = JobSpec(name=TASTE_JOB, cron="*/15 * * * *", wall_cap_s=0.3)
    sched = scheduler(store, [spec], {TASTE_JOB: loop.tick_taste})

    with caplog.at_level(logging.WARNING, logger="brain.scheduler"):
        result = await sched.run_job(TASTE_JOB)
    await asyncio.sleep(0.8)  # past the moment the cut call would have answered

    assert result.status == "error"
    assert "of its own work" in result.detail, result.detail
    assert "the tier a call (mind.taste_verdict)" in result.detail, result.detail
    ended = [r["json"] for r in store.query("ledger", where={"source": "scheduler"})
             if r["json"]["job"] == TASTE_JOB and r["json"]["status"] == "error"]
    assert [e["exit_code"] for e in ended] == [TIMEOUT_EXIT_CODE]
    warned = [r for r in caplog.records if r.levelno >= logging.WARNING
              and TASTE_JOB in r.getMessage()]
    assert len(warned) == 1, [r.getMessage() for r in warned]
    assert "stays due" in warned[0].getMessage()
    assert taste.read_cursor(store) == 0, "the line was marked done by a cut scan"
    assert shadows(store) == []

    slow.call_s = 0.01
    again = await sched.run_job(TASTE_JOB)
    assert again.status == "success"
    assert len(shadows(store)) == 1 and taste.read_cursor(store) > 0
    await gw.aclose()


# --------------------------------- a held gateway is not the job's own time


async def test_a_held_gateway_does_not_count_against_a_jobs_cap(store):
    """A job that sleeps on the speech hold (`until_released`, the one
    sleeping wait) for longer than its cap, then does a little work: it
    succeeds, because the hold is waited on and not worked. Pre-580: cut at
    its cap while asleep."""
    hold = SpeechHold()
    hold.hold("speaking", run_id="r-580")

    async def job():
        assert await until_released(hold, 5.0)
        await asyncio.sleep(0.05)
        return {"done": True}

    sched = scheduler(store, [JobSpec(name="held", every_s=900, wall_cap_s=0.3)],
                      {"held": job})
    asyncio.get_running_loop().call_later(0.6, hold.release, "audio done")
    result = await sched.run_job("held")
    assert result.status == "success", result.detail


async def test_a_held_verdict_ask_waits_out_the_hold_and_mints(store):
    """`mind_taste` fired while the robot speaks: the verdict ask is refused
    (`AmbientHeld`), sleeps on the hold's release past the job's cap, and is
    asked again -- the line mints in the same fire. Pre-580: the refusal
    stopped the scan, nothing was minted, and the line waited a quarter."""
    seed_voiced(store, 1)
    hold = SpeechHold()
    hold.hold("speaking", run_id="r-580")
    gw = gateway(OneAtATime(call_s=0.01), hold=hold)
    loop = mind(store, gw)
    spec = JobSpec(name=TASTE_JOB, cron="*/15 * * * *", wall_cap_s=0.3)
    sched = scheduler(store, [spec], {TASTE_JOB: loop.tick_taste})
    asyncio.get_running_loop().call_later(0.6, hold.release, "audio done")

    result = await sched.run_job(TASTE_JOB)

    assert result.status == "success", result.detail
    assert len(shadows(store)) == 1 and shadows(store)[0]["json"]["minted"] is True
    await gw.aclose()


# --------------------------------------------------------- the live shape


async def test_the_quarter_hour_shape_the_mind_lock_is_not_held_across_the_model(store):
    """THE LIVE SHAPE (11-22 01:15Z): `mind_taste` fires on the quarter with
    lines to judge against a busy engine, and the quarter's other mind jobs
    fire beside it. Pre-580 `tick_taste` held the mind lock across every
    verdict call, so `mind_rhythm` and `mind_mood` -- store work of a few
    milliseconds -- could not start until the scan ended (~0.9 s here) and
    timed out at their caps. Now they run while the scan is still asking."""
    seed_voiced(store, 6)
    engine = OneAtATime()
    gw = gateway(engine)
    loop = mind(store, gw)
    specs = [JobSpec(name=TASTE_JOB, cron="*/15 * * * *", wall_cap_s=5.0),
             JobSpec(name="mind_rhythm", every_s=60, wall_cap_s=CAP_S),
             JobSpec(name="mind_mood", every_s=900, wall_cap_s=CAP_S)]
    sched = scheduler(store, specs, {TASTE_JOB: loop.tick_taste,
                                     "mind_rhythm": loop.tick_rhythm,
                                     "mind_mood": loop.tick_mood})
    scan = asyncio.create_task(sched.run_job(TASTE_JOB))
    while engine.served < 1:  # the scan is mid-way through its asks
        await asyncio.sleep(0.01)

    t0 = asyncio.get_running_loop().time()
    others = await asyncio.wait_for(
        asyncio.gather(sched.run_job("mind_rhythm"), sched.run_job("mind_mood")), 5.0)
    took = asyncio.get_running_loop().time() - t0

    assert [r.status for r in others] == ["success", "success"], [r.detail for r in others]
    assert not scan.done(), "the scan had ended, so this proved nothing"
    assert took < 2 * CALL_S, f"the quarter's store jobs queued {took:.2f}s on the scan"
    assert (await scan).status == "success"
    assert len(shadows(store)) == 6
    await gw.aclose()

