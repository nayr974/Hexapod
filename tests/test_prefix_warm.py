"""Task 10 Part A.3: the synthetic turn that warms the prefix at brain start.

Task 09 finding 11: "a cold prefix costs 6.6 s on the first turn after a brain
restart -- `cached 0` on turn 1 against `cached 14112` on every turn after
it", and that first turn was a person speaking. The brain now spends that
turn on itself, and says `warming` on `/health` while it does.

The gateway is stubbed here; the cost of the real warm turn against live
Tier A is a measurement, recorded in
`docs/results/10-turn-latency-and-hardening.md` A3 and `bench/10/partA/`.
"""

from __future__ import annotations

import pathlib

import pytest
from brain.app import WARM_TEXT, Brain, Config
from brain.context import ContextAssembler
from brain.gateway import EngineError, UsageDelta

REPO = pathlib.Path(__file__).resolve().parents[1]


class WarmGateway:
    """Records the request; yields one usage delta, as Tier A does last."""

    def __init__(self, fail: BaseException | None = None) -> None:
        self.requests: list[object] = []
        self.fail = fail

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        if self.fail is not None:
            raise self.fail
        yield UsageDelta(prompt_tokens=14_407, cached_tokens=14_112, completion_tokens=3)


def brain_with(gateway: WarmGateway, **cfg) -> Brain:
    brain = Brain(Config(prompts_root=str(REPO / "prompts"), **cfg))
    brain.assembler = ContextAssembler(REPO / "prompts")
    brain.gateway = gateway
    return brain


def test_the_knob_defaults_on_and_zero_turns_it_off():
    assert Config.from_env({}).prefix_warm is True
    assert Config.from_env({"BRAIN_PREFIX_WARM": "0"}).prefix_warm is False
    assert Config.from_env({"BRAIN_PREFIX_WARM": "false"}).prefix_warm is False
    assert Config.from_env({"BRAIN_PREFIX_WARM_MAX_TOKENS": "16"}).prefix_warm_max_tokens == 16


def test_health_says_warming_until_the_warm_turn_finishes():
    gateway = WarmGateway()
    brain = brain_with(gateway)
    assert brain.health()["status"] == "warming"
    assert brain.health()["prefix_warm"] is None


@pytest.mark.asyncio
async def test_the_warm_turn_is_one_short_priority_zero_turn_on_the_prefix():
    gateway = WarmGateway()
    brain = brain_with(gateway)
    result = await brain.warm_prefix()

    assert len(gateway.requests) == 1, "one synthetic turn, not a loop"
    req = gateway.requests[0]
    assert req.tier == "a" and req.priority == 0 and req.thinking is False
    assert req.max_tokens == 8
    assert req.tags == {"consumer": "warm"}
    # the assembler's own messages, so the aligned prefix is what Tier A caches
    assert [m["role"] for m in req.messages] == ["system", "user"]
    assert req.messages[0]["content"] == brain.assembler.prefix
    assert req.messages[1]["content"].endswith(WARM_TEXT)

    assert result["ok"] is True and result["ran"] is True
    assert (result["prompt_tokens"], result["cached_tokens"]) == (14_407, 14_112)
    assert result["ms"] >= 0
    assert brain.ready is True
    assert brain.health()["status"] == "ok"
    assert brain.health()["prefix_warm"]["cached_tokens"] == 14_112


@pytest.mark.asyncio
async def test_a_tier_that_is_down_still_leaves_the_brain_ready():
    """A brain that never became ready would be worse than a cold prefix."""
    gateway = WarmGateway(fail=EngineError("tier a: HTTP 503", tier="a", status_code=503, body=""))
    brain = brain_with(gateway)
    result = await brain.warm_prefix()
    assert result["ok"] is False and "EngineError" in result["error"]
    assert brain.ready is True and brain.health()["status"] == "ok"


@pytest.mark.asyncio
async def test_the_knob_off_means_ready_from_the_first_health_probe():
    gateway = WarmGateway()
    brain = brain_with(gateway, prefix_warm=False)
    assert brain.ready is True and brain.health()["status"] == "ok"
    assert gateway.requests == []
