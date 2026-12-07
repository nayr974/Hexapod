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


# ------------------------------------- the speech engines, absent at boot
#
# 862 dropped the unit's tts and stt waits as well. That stands only if the
# brain reaches each engine when it comes up AFTER the brain, with nothing
# restarted. Neither engine is contacted at boot (`Brain._mount_voice` builds
# `Qwen3TtsEngine` and `NemoSpeechWsEngine`, both of which hold no connection
# until used). These two arms drive the return; the behaviour predates 862
# (task 39 F.2 for TTS, contract 3.1 and task 34 D.3 for STT), so neither can
# go red against main: they pin what the dropped waits now rely on.

PCM = b"\x01\x00" * 2400


class TtsDouble:
    """The TTS server as a MockTransport: refuses every connect until `up`."""

    def __init__(self) -> None:
        self.up = False
        self.speech_requests = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if not self.up:
            raise httpx.ConnectError("Connection refused", request=request)
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        self.speech_requests += 1
        return httpx.Response(200, content=PCM)


@pytest.mark.asyncio
async def test_tts_absent_at_boot_drops_that_reply_and_the_first_after_it_comes_up_speaks(
        store, monkeypatch):
    """The production adapter, refused then served, on one shell socket: the
    reply while TTS is absent is one `tts_unavailable` (no audio, one
    `speech_dropped` row); the first reply after it answers is spoken, on the
    same engine object and the same socket."""
    from brain.gateway_voice import Qwen3TtsEngine
    from brain.gateway_voice.driven import RunObserver
    from brain.turn import SpeechProgress

    from tests.rules.test_tts_failure_is_one_reply import (
        DRIVEN_TTS,
        REPLY_A,
        REPLY_B,
        bind_recorder,
        shell_socket,
        speak_one_reply,
        turn_for,
    )

    double = TtsDouble()
    transport = httpx.MockTransport(double)
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda *a, **kw: real(*a, **{**kw, "transport": transport}))
    bind_recorder(monkeypatch, store)
    turn_for(store, "rA")
    turn_for(store, "rB")
    tts = Qwen3TtsEngine(url="http://tts.test")
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
        await observer.on_frame({"type": "assistant_delta", "run_id": "rA", "text": REPLY_A})
        await socket.on_tts(dict(DRIVEN_TTS))
        await observer.on_frame({"type": "run_state", "run_id": "rA", "state": "final"})
        assert socket.sends.errors() == ["tts_unavailable"]
        assert socket.sends.count("audio.start") == 0
        double.up = True
        await speak_one_reply(observer, socket, "rB", REPLY_B)
        assert socket.sends.count("audio.start") == 1
        assert socket.sends.count("audio.end") == 1
        assert sum(len(b) for b in socket.sends.binary) > 0, "no audio reached the body"
        assert double.speech_requests >= 1
    await tts.aclose()


def test_stt_absent_when_the_body_connects_then_up_its_next_socket_is_transcribed():
    """The gateway's half of the STT return: a socket that finds STT down is
    answered `engine_unavailable` + close 4502 (contract 3.1), which the body's
    `VoiceLink.run` reconnects from (backoff 0.25 s to `BACKOFF_MAX_S` 5 s,
    forever); the next socket's first audio opens a new STT session and its
    transcripts reach the body. No restart of anything."""
    from brain.gateway_voice import StubSttEngine
    from brain.gateway_voice.stt import SttEvent
    from fastapi.testclient import TestClient

    from tests.contract.test_voice_protocol_v1 import PCM_FRAME, build, wait_for_stream

    stt = StubSttEngine(fail=RuntimeError("Connection refused"))
    app, _, stt, _ = build(stt=stt)
    with TestClient(app) as client:
        with client.websocket_connect("/v1/realtime") as ws:
            ws.send_bytes(PCM_FRAME)
            assert ws.receive_json()["error"] == "engine_unavailable"
            assert ws.receive()["code"] == 4502
        stt.fail = None  # the STT engine comes up
        with client.websocket_connect("/v1/realtime") as ws:
            ws.send_bytes(PCM_FRAME)
            stream = wait_for_stream(stt)
            stream.script = [SttEvent("partial", "are you there")]
            ws.send_bytes(PCM_FRAME)
            assert ws.receive_json() == {"type": "partial", "text": "are you there"}


def test_the_stt_dial_hold_clears_on_the_first_good_dial():
    """And the engine's own hold cannot keep a returned STT away: it is at
    most `CONNECT_BACKOFF_CEILING_S` (5 s), checked before each dial, and the
    first dial that connects clears it."""
    from brain.gateway_voice.stt import CONNECT_BACKOFF_CEILING_S, ConnectBackoff

    now = [0.0]
    hold = ConnectBackoff(clock=lambda: now[0])
    for _ in range(20):
        hold.note_failure()
    assert hold.held_for() <= CONNECT_BACKOFF_CEILING_S == 5.0
    now[0] += CONNECT_BACKOFF_CEILING_S
    assert hold.held_for() == 0.0
    hold.note_success()
    assert hold.failures == 0 and hold.held_for() == 0.0
