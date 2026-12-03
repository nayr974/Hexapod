"""BRIEF 759 (b): the verdict scan ends inside its job's cap and keeps its work.

From gx10-1's rows (743 and 759, read-only): 6,333 `mind.taste_verdict` calls
on Tier A in three days, and the scan that made them mostly kept nothing.

Real `ModelGateway` over an `httpx.MockTransport` engine and a real `Store`
in tmp_path, as 580's arms are.
"""

from __future__ import annotations

import json

import httpx
import pytest
from brain.decision import questions as q
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store

from mind import taste

SESSION = MindConfig().session_id

pytestmark = pytest.mark.asyncio


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "t759b.db") as handle:
        yield handle


class Engine:
    """Answers every ask with one verdict; keeps every request body."""

    def __init__(self) -> None:
        self.bodies: list[dict] = []

    async def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.bodies.append(body)
        content = json.dumps({"verdict": q.VERDICT_LIKES, "target": "blue mug"})
        return httpx.Response(200, json={
            "id": f"chatcmpl-{len(self.bodies)}",
            "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        })


def gateway(engine: Engine) -> ModelGateway:
    config = GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="tier-b"),
    )
    return ModelGateway(config, transport=httpx.MockTransport(engine.handle))


def seed_voiced(store, n: int) -> None:
    for i in range(n):
        turn_id = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                         "text": f"I really love the blue mug, {i}"},
                               writer="test")
        store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                                 writer="test")
    store.set("state", "room_now",
              {"json": {"objects": [{"key": "mug", "label": "blue mug"}]}}, writer="test")


def shadows(store) -> list:
    return [r for r in store.query("ledger", where={"source": "taste"})
            if r["json"].get("event") == "verdict_shadow"]


# ------------------ (b) the scan ends inside its job's cap, and keeps its work


async def test_a_scan_longer_than_its_cap_keeps_the_lines_it_judged(store):
    """THE DEFECT (gx10-1, read-only, ledger 7917555.., three days): 6,534
    answered verdict calls wrote 102 `verdict_shadow` rows; 185 of the
    `mind_taste` runs ended `timed out after 60s of its own work (in the tier a
    call (mind.taste_verdict))`, and a cancelled scan writes nothing, so the
    next fire asked the same lines again. The scan now stops asking at a share
    of its cap (`TASTE_SCAN_SHARE`) and writes what it judged."""
    import asyncio

    from brain.mind_loop.loop import TASTE_JOB
    from brain.scheduler import JobLedger, JobsFile, JobSpec, RealTime, Scheduler

    class Slow(Engine):
        async def handle(self, request):
            await asyncio.sleep(0.15)
            return await super().handle(request)

    engine = Slow()
    gw = gateway(engine)
    seed_voiced(store, 10)
    loop = MindLoop(store=store, gateway=gw,
                    config=MindConfig(enabled=True, taste_verdicts=True))
    spec = JobSpec(name=TASTE_JOB, cron="*/15 * * * *", wall_cap_s=0.8)
    sched = Scheduler(jobs=JobsFile(timezone="America/Vancouver", jobs=(spec,)),
                      handlers={TASTE_JOB: loop.tick_taste}, ledger=JobLedger(store),
                      time=RealTime("America/Vancouver"))
    loop._scheduler = sched
    result = await sched.run_job(TASTE_JOB)
    assert result.status == "success", result.detail
    judged = shadows(store)
    assert 1 <= len(judged) < 10, len(judged)
    assert taste.read_cursor(store) == max(r["json"]["id"] for r in judged)
    await gw.aclose()
