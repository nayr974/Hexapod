"""Brief 862: the brain's start never waits on Tier A.

12-06: a brain restarted with the engine down sat `activating` from 23:12:37Z
to 23:52:50Z behind its unit's `wait-engine.sh tier-a` barrier (872 probes,
TimeoutStartSec=2676): no store socket, 5,639 perception failures, and 842's
spell never ran. As built:

* the unit waits on no engine (no `wait-engine.sh` ExecStartPre, no engine on
  After=, TimeoutStartSec the start's own 60 s);
* the boot reads Tier A ONCE through the gateway (`ModelGateway.answers`),
  after the store socket; a refusal opens 842's spell at once (one
  `engine.down` row, his first turn the one spoken line, his later turns held);
* the seal and the startup warm are owed and run exactly once when the engine
  first answers (`engine.up`), whoever's call closed the spell;
* a boot with the engine up is the boot it was.

`Brain.start()` is not driven whole (it cannot be here: `tests/test_prefix_warm.py`
says why); its parts are, with a real `ModelGateway` over an `httpx.MockTransport`
double (no socket), and its order is read off the source. No ordering here is
decided by a sleep: the watch is woken by the gateway's `engine.up`, and the
double flips on a probe COUNT.
"""

from __future__ import annotations

import asyncio
import inspect
import pathlib
import re
from typing import Any

import httpx
import pytest
from brain.app import Brain
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.gateway_voice.floor import FLOOR
from brain.store import Store
from brain.turn import ManualClock
from brain.turn import engine as engine_mod
from brain.turn.why import LEDGER_SOURCE

from mind import mood
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_407_one_seal_after_the_tools_have_registered import a_brain
from tests.rules.test_534_an_error_on_his_turn_does_not_end_in_silence import (
    his,
    one_turn,
    said,
)
from tests.rules.test_turn_route import make_engine, turns_of

REPO = pathlib.Path(__file__).resolve().parents[2]
BRAIN_UNIT = REPO / "deploy" / "brain.service"
TIER_A = "http://tier-a.test"
ENGINE_UNITS = ("tier-a-vllm", "tier-b-vllm", "tts-qwen3-vc", "stt-nemo-speech")
OFFLINE_NOTICE = getattr(engine_mod, "OFFLINE_NOTICE", "<no notice before 842>")
OFFLINE_ACK = getattr(engine_mod, "OFFLINE_ACK", "<no ack before 842>")


class TierADouble:
    """Tier A as a MockTransport: refuses every connect until `up_after`
    health reads have been made (None: never by itself), then serves /health
    and a one-word chat stream. `up` flips it by hand."""

    def __init__(self, *, up: bool = False, up_after: int | None = None) -> None:
        self.up = up
        self.up_after = up_after
        self.health_reads = 0
        self.paths: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == "/health":
            self.health_reads += 1
            if self.up_after is not None and self.health_reads > self.up_after:
                self.up = True
        if not self.up:
            raise httpx.ConnectError("All connection attempts failed", request=request)
        if request.url.path == "/health":
            return httpx.Response(200, text="")
        body = ('data: {"choices":[{"delta":{"content":"hi"},"finish_reason":"stop"}]}\n\n'
                "data: [DONE]\n\n")
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})


def _gateway(double: TierADouble, spells: Any) -> ModelGateway:
    return ModelGateway(
        GatewayConfig(a=TierConfig(base_url=TIER_A, served_model_name="a"),
                      b=TierConfig(base_url="http://tier-b.test", served_model_name="b")),
        transport=httpx.MockTransport(double), spells=spells)


def _spell_writer(store: Store) -> Any:
    from brain.mind_loop import felt_faults

    return felt_faults.spell_writer(store)


def _events(store: Store, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": LEDGER_SOURCE},
                                           order="id")
            if isinstance(r.get("json"), dict) and r["json"].get("event") == event]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _clean():
    FLOOR.clear()
    yield
    FLOOR.clear()


class Counted:
    """A brain's tokenizer counter, counting its calls (the seal's /tokenize)."""

    def __init__(self, brain: Brain) -> None:
        self.calls = 0
        self.brain = brain

    def __call__(self, specs=None):
        use = self.brain.warm_tool_specs() if specs is None else specs
        extra = 40 * len(use or ())

        def count(text: str) -> int:
            self.calls += 1
            return len(text.split()) + extra

        return count


def _booting_brain(double: TierADouble, store: Store) -> tuple[Brain, Counted, list[int]]:
    """`a_brain()` (407's unsealed brain, core families registered) at the
    point `start()` has built its gateway: Tier A has an address, the gateway
    is real over the double, its spells go to the real 849 writer through the
    boot watch's tap, exactly as `start()` wires them. The warm is a counter."""
    brain = a_brain()
    brain.config.tier_a_url = TIER_A
    brain.config.prefix_warm = True
    brain.store = store
    counter = Counted(brain)
    brain.prefix_token_counter = counter  # type: ignore[method-assign]
    brain.gateway = _gateway(double, brain.boot_engine.spell_tap(_spell_writer(store)))
    warms: list[int] = []

    async def warm_prefix(*_a: Any, **_kw: Any) -> dict[str, Any]:
        warms.append(1)
        return {"ran": True, "ok": True}

    brain.warm_prefix = warm_prefix  # type: ignore[method-assign]
    brain._render_prelude()
    return brain, counter, warms


# ------------------------------------------------------------------ the unit


def _directives(name: str) -> list[str]:
    return re.findall(rf"^{name}=(.*)$", BRAIN_UNIT.read_text(), re.M)


def test_the_unit_waits_on_no_engine_and_its_clock_is_the_start_alone():
    pres = _directives("ExecStartPre")
    assert [c for c in pres if "wait-engine" in c] == [], pres
    assert all(c.startswith("/bin/mkdir -p ") for c in pres), pres
    after = " ".join(_directives("After")).split()
    assert not [u for u in after if u.split(".")[0] in ENGINE_UNITS], after
    for coupling in ("Requires", "BindsTo", "PartOf", "Requisite"):
        assert _directives(coupling) == []
    (timeout,) = _directives("TimeoutStartSec")
    assert int(timeout) <= 120, f"TimeoutStartSec={timeout} still pays for an engine wait"


# ------------------------------------------------------- the gateway's read


@pytest.mark.asyncio
async def test_the_gateway_read_opens_the_spell_on_a_refusal_and_closes_it_on_a_200():
    told: list[dict[str, Any]] = []
    double = TierADouble()
    gateway = _gateway(double, told.append)
    try:
        assert await gateway.answers("a") is False
        assert await gateway.answers("a") is False
        assert gateway.engine_down("a") == 1
        double.up = True
        assert await gateway.answers("a") is True
        assert gateway.engine_down("a") is None
    finally:
        await gateway.aclose()
    assert [e["event"] for e in told] == ["engine.down", "engine.up"]
    assert told[0]["spell"] == told[1]["spell"] == 1
    assert "not answering" in told[0]["reason"]


# ------------------------------------------------- a boot with Tier A down


@pytest.mark.asyncio
async def test_a_boot_with_tier_a_refusing_is_in_the_spell_and_owes_the_seal(store):
    double = TierADouble()
    brain, counter, _ = _booting_brain(double, store)
    try:
        assert await brain._engine_at_boot() is False
        missed = await brain._align_at_boot()
    finally:
        await brain.gateway.aclose()
    assert double.health_reads == 1, "the boot reads Tier A once and goes on"
    assert missed == [] and brain.aligned is None
    assert counter.calls == 0, "the seal spent /tokenize on a dead engine"
    assert brain.boot_engine.owed == ["align"]
    (down,) = _events(store, mood.ENGINE_DOWN_EVENT)
    assert down["tier"] == "a" and down["spell"] == 1
    health = brain.health()
    assert health["boot_engine"]["answered_at_boot"] is False
    assert health["boot_engine"]["spell_at_boot"] == 1
    assert health["boot_engine"]["engine_down"] == 1


@pytest.mark.asyncio
async def test_his_voice_turn_in_the_boot_spell_gets_the_one_line_once(store):
    double = TierADouble()
    brain, _, _ = _booting_brain(double, store)
    clock = ManualClock(1_000.0)
    engine, sink = make_engine(store, brain.gateway, clock)
    try:
        await brain._engine_at_boot()
        assert brain.gateway.engine_down("a") == 1, "the spell is open before any turn"
        runs = []
        for i, words in enumerate(("Hello.", "Hi.", "Go on.")):
            runs.append(await one_turn(engine, his(words, i)))
            clock.advance(12.0)
    finally:
        await brain.gateway.aclose()
    assert [said(sink, r) for r in runs] == [OFFLINE_NOTICE, "", ""]
    assert [r["text"] for r in turns_of(store, "assistant")] == (
        [OFFLINE_NOTICE, OFFLINE_ACK, OFFLINE_ACK])
    assert len(_events(store, mood.ENGINE_DOWN_EVENT)) == 1, "one spell, the boot's"


@pytest.mark.asyncio
async def test_the_owed_seal_and_warm_run_once_when_the_engine_answers(store):
    """The watch reads Tier A while the spell holds (probe period 0; the double
    answers on its fourth read), wakes on `engine.up`, and runs the owed
    work once. A later spell owes nothing."""
    double = TierADouble(up_after=3)
    brain, counter, warms = _booting_brain(double, store)
    brain.boot_engine.probe_s = 0.0
    try:
        await brain._engine_at_boot()
        await brain._align_at_boot()
        brain.boot_engine.owe("warm")
        assert warms == [] and counter.calls == 0
        await asyncio.wait_for(brain.boot_engine.wait_and_run(brain._run_owed_boot_work), 30)
        assert brain.gateway.engine_down("a") is None
        assert warms == [1], "the owed warm ran exactly once"
        assert brain.aligned is not None and counter.calls > 0
        assert brain.boot_engine.ran == 1
        (up,) = _events(store, mood.ENGINE_UP_EVENT)
        assert up["spell"] == 1
        # a second spell, and its close: nothing is owed again
        double.up, double.up_after = False, None
        assert await brain.gateway.answers("a") is False
        double.up = True
        assert await brain.gateway.answers("a") is True
        assert await brain.boot_engine.run_owed(brain._run_owed_boot_work) is False
        assert warms == [1]
    finally:
        await brain.gateway.aclose()
    assert brain.health()["boot_engine"]["engine_down"] is None


@pytest.mark.asyncio
async def test_any_callers_answer_closes_the_spell_and_wakes_the_watch(store):
    """Not the watch's own read: another call's 200 is `engine.up`, and the
    watch (whose period is an hour) wakes on it."""
    double = TierADouble()
    brain, _, warms = _booting_brain(double, store)
    brain.boot_engine.probe_s = 3600.0
    try:
        await brain._engine_at_boot()
        brain.boot_engine.owe("warm")
        watch = asyncio.ensure_future(
            brain.boot_engine.wait_and_run(brain._run_owed_boot_work))
        double.up = True
        assert await brain.gateway.answers("a") is True
        await asyncio.wait_for(watch, 30)
    finally:
        await brain.gateway.aclose()
    assert warms == [1]
    assert brain.boot_engine.probes == 1, "the watch never had to read"


# -------------------------------------------------- a boot with Tier A up


@pytest.mark.asyncio
async def test_a_boot_with_tier_a_answering_is_the_boot_it_was(store):
    double = TierADouble(up=True)
    brain, counter, _ = _booting_brain(double, store)
    try:
        assert await brain._engine_at_boot() is True
        await brain._align_at_boot()
    finally:
        await brain.gateway.aclose()
    assert brain.aligned is not None and counter.calls > 0
    assert brain.boot_engine.owed == [] and not brain.boot_engine.down_at_boot
    assert _events(store, mood.ENGINE_DOWN_EVENT) == []


@pytest.mark.asyncio
async def test_a_brain_with_no_tier_a_address_reads_nothing(store):
    """Every offline brain (`OFFLINE_TIER_A`): the boot before 862."""
    double = TierADouble()
    brain, _, _ = _booting_brain(double, store)
    brain.config.tier_a_url = ""
    try:
        assert await brain._engine_at_boot() is None
    finally:
        await brain.gateway.aclose()
    assert double.paths == [] and brain.boot_engine.owed == []


# ------------------------------------------------------------- the order


def test_start_reads_the_engine_after_the_socket_and_before_the_seal():
    start = inspect.getsource(Brain.start)
    socket = start.index("self.store_server = await self._start_store_socket(")
    tap = start.index("spells=self.boot_engine.spell_tap(")
    read = start.index("await self._engine_at_boot()")
    seal = start.index("await self._align_at_boot()")
    assert socket < tap < read < seal


def test_the_lifespan_owes_the_warm_and_starts_the_watch_when_down():
    life = inspect.getsource(Brain._lifespan)
    owed = life.index("self.boot_engine.owe(OWED_WARM)")
    warm = life.index("self.warm_prefix(seal_first=True)")
    watch = life.index("self.boot_engine.wait_and_run(self._run_owed_boot_work)")
    assert owed < warm < watch < life.index("await self.scheduler.start()")
