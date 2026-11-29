"""426: `engine_verification` re-verifies after an engine start.

The 424 shape: the brain verified the engine once at its own boot, a bench
window then stopped and started the container, and `/health.engine_verification`
went on describing the boot BEFORE the bench until the brain was restarted.
The verdict is now keyed to the container's running identity -- `Id` and
`StartedAt`, the key `KeptBoot` already compares -- and a different key, seen
by the first successful request after a connection failure or by a periodic
check (one `docker inspect`, no log read, at most once every 60 s), runs
`_verify_engine_boot` again: one `engine_boot_verified` row per re-verification.

Every time is DERIVED from one seeded instant (`_SEED`), never typed. Nothing
calls real docker: the `run` double answers `docker inspect` and `docker logs`
in the shapes `read_boot` and `read_key` ask for.
"""
from __future__ import annotations

import datetime
import json
import subprocess
from types import SimpleNamespace

import pytest
from brain.app import ENGINE_BOOT_VERIFIED_EVENT, Brain, Config
from brain.engine_boot import read_boot, read_key
from brain.engine_reverify import (
    REVERIFY_MIN_INTERVAL_S,
    TRIGGER_PERIODIC,
    TRIGGER_RECONNECT,
    EngineReverify,
)

from brain import row_keys as bk
from tests.rules.live_state import no_live_state_dir  # noqa: F401

UTC = datetime.UTC
_SEED = datetime.datetime.now(UTC).replace(microsecond=0)
FIRST = _SEED - datetime.timedelta(hours=2)
SECOND = _SEED - datetime.timedelta(minutes=40)
CID = "5d9efa00382d" + "0" * 52


def _z(at: datetime.datetime, frac: str = ".725796191") -> str:
    return at.isoformat().replace("+00:00", frac + "Z")


def _boot_text(at: datetime.datetime, block: int) -> str:
    def s(dt: float) -> str:
        return _z(at + datetime.timedelta(seconds=dt), ".000000000")
    return "\n".join([
        f"{s(0)} Initializing a V1 LLM engine "
        f"model='/hf/hub/models--local-inference-lab--M/snapshots/{'s' * 40}'",
        f"{s(10)} Setting attention block size to {block} tokens",
        f"{s(20)} Application startup complete.",
    ])


class _Engine:
    """One container. `restart()` changes `StartedAt` (and may change the
    boot's block size), which is exactly what docker restarting it does."""

    def __init__(self) -> None:
        self.started, self.block = FIRST, 1600
        self.calls: list[str] = []

    def restart(self, *, block: int | None = None) -> None:
        self.started = SECOND
        if block is not None:
            self.block = block

    def run(self, argv, **kw):
        self.calls.append(argv[1])
        if argv[1] == "inspect":
            return subprocess.CompletedProcess(argv, 0, json.dumps({
                "Id": CID, "Image": "sha256:img",
                "State": {"Running": True, "StartedAt": _z(self.started)}}), "")
        text = _boot_text(self.started + datetime.timedelta(seconds=30), self.block)
        return subprocess.CompletedProcess(argv, 0, text, "")


class _Store:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def append(self, table, value, *, writer):
        self.rows.append({"table": table, "writer": writer, **value})
        return len(self.rows)


def _brain(tmp_path, engine: _Engine, monkeypatch):
    """The production methods (`_verify_engine_boot`, `_record_engine_boot`,
    `_engine_boot_key`) on a namespace, docker answered by the double."""
    import brain.engine_boot as eb

    monkeypatch.setattr(eb, "read_boot",
                        lambda c: read_boot(c, run=engine.run, now=_SEED))
    monkeypatch.setattr(eb, "read_key", lambda c: read_key(c, run=engine.run))
    ns = SimpleNamespace(
        config=SimpleNamespace(engine_container="e",
                               engine_boot_kept_path=str(tmp_path / "k.json"),
                               prefix_block=1600),
        block_size=None, store=_Store(), _engine_verify_task=None,
        engine_verification={"status": "pending", "warnings": []})
    ns._verify_engine_boot = lambda **kw: Brain._verify_engine_boot(ns, **kw)
    ns._record_engine_boot = lambda v, **kw: Brain._record_engine_boot(ns, v, **kw)
    ns._engine_boot_key = lambda: Brain._engine_boot_key(ns)
    return ns


def _verified_rows(ns) -> list[dict]:
    return [r["json"] for r in ns.store.rows
            if r["json"]["event"] == ENGINE_BOOT_VERIFIED_EVENT]


@pytest.mark.asyncio
async def test_426_A_A_CHANGED_STARTED_AT_IS_RE_VERIFIED_ONCE(tmp_path, monkeypatch):
    engine = _Engine()
    ns = _brain(tmp_path, engine, monkeypatch)
    await ns._verify_engine_boot()                     # the brain's boot
    assert ns.engine_verification["status"] == "verified"
    now = [0.0]
    re = EngineReverify(ns, clock=lambda: now[0])
    assert await re.check(TRIGGER_PERIODIC) is False   # same key
    engine.restart()
    for i in range(1, 6):
        now[0] = i * REVERIFY_MIN_INTERVAL_S
        await re.check(TRIGGER_PERIODIC)
    assert re.reverified == 1
    rows = _verified_rows(ns)
    assert len(rows) == 2, "one row at boot and ONE per re-verification"
    assert rows[1]["engine_started_at"] == _z(SECOND)
    assert rows[1]["verified_at"] is not None
    assert rows[1]["reverify_trigger"] == TRIGGER_PERIODIC
    assert rows[0]["engine_started_at"] == _z(FIRST)
    assert ns.engine_verification["started_at"] == _z(SECOND)


@pytest.mark.asyncio
async def test_426_B_AN_UNCHANGED_KEY_OVER_MANY_CHECKS_RE_VERIFIES_NOTHING(
        tmp_path, monkeypatch):
    engine = _Engine()
    ns = _brain(tmp_path, engine, monkeypatch)
    await ns._verify_engine_boot()
    logs_at_boot = engine.calls.count("logs")
    now = [0.0]
    re = EngineReverify(ns, clock=lambda: now[0])
    for i in range(50):
        now[0] = i * REVERIFY_MIN_INTERVAL_S
        await re.check(TRIGGER_PERIODIC)
    assert re.reverified == 0
    assert len(_verified_rows(ns)) == 1
    assert engine.calls.count("logs") == logs_at_boot, "a check read the log"
    assert re.checks == 50


@pytest.mark.asyncio
async def test_426_C_THE_PERIODIC_CHECK_IS_BOUNDED_TO_ONE_A_MINUTE(tmp_path, monkeypatch):
    engine = _Engine()
    ns = _brain(tmp_path, engine, monkeypatch)
    await ns._verify_engine_boot()
    inspects = engine.calls.count("inspect")
    now = [1000.0]
    re = EngineReverify(ns, clock=lambda: now[0])
    for _ in range(10):
        await re.check(TRIGGER_PERIODIC)
        now[0] += REVERIFY_MIN_INTERVAL_S / 10
    assert REVERIFY_MIN_INTERVAL_S >= 60.0
    assert engine.calls.count("inspect") - inspects == 1
    assert re.checks == 1


@pytest.mark.asyncio
async def test_426_D_THE_FIRST_SUCCESS_AFTER_A_CONNECTION_FAILURE_RE_VERIFIES(
        tmp_path, monkeypatch):
    """The gateway's observer: a failure arms it, the first success checks
    the key in a task of its own (never inside the request), later successes
    do not."""
    engine = _Engine()
    ns = _brain(tmp_path, engine, monkeypatch)
    await ns._verify_engine_boot()
    now = [0.0]
    re = EngineReverify(ns, clock=lambda: now[0])
    await re.check(TRIGGER_PERIODIC)                   # a check just ran
    re.note_transport("a", True)
    assert re.pending() is None, "a success with no failure before it checked"
    engine.restart()
    re.note_transport("a", False)
    re.note_transport("b", True)                       # the other tier: not ours
    assert re.pending() is None
    re.note_transport("a", True)
    task = re.pending()
    assert task is not None
    re.note_transport("a", True)
    assert re.pending() is task, "a second success spawned a second check"
    await task
    assert re.reverified == 1
    assert _verified_rows(ns)[-1]["reverify_trigger"] == TRIGGER_RECONNECT


@pytest.mark.asyncio
async def test_426_E_THE_VERDICTS_WARNINGS_CHANGE_WITH_THE_NEW_BOOT(tmp_path, monkeypatch):
    engine = _Engine()
    ns = _brain(tmp_path, engine, monkeypatch)
    await ns._verify_engine_boot()
    before = list(ns.engine_verification["warnings"])
    assert not any("prefix block" in w for w in before)
    engine.restart(block=3200)
    re = EngineReverify(ns, clock=lambda: 0.0)
    assert await re.check(TRIGGER_PERIODIC) is True
    after = ns.engine_verification["warnings"]
    assert after != before
    assert "prefix block 1600 differs from engine boot 3200" in after
    assert _verified_rows(ns)[-1]["warnings"] == after


def test_426_F_HEALTH_ENGINE_VERIFICATION_IS_HELD_EQUAL_TO_ITS_DECLARATION():
    """`HEALTH_WRITES` is an equality over TOP-LEVEL keys, so the two keys this
    brief adds INSIDE `engine_verification` are declared beside it and held
    equal here; the top-level equality still holds with them in."""
    brain = Brain(Config())
    health = brain.health()
    assert set(health) == set(bk.HEALTH_WRITES)
    block = health["engine_verification"]
    added = set(block) - set(brain.engine_verification)
    assert added == set(bk.HEALTH_ENGINE_VERIFICATION_ADDS)
    assert block["reverified"] == 0
    assert block["engine_started_at"] is None


@pytest.mark.asyncio
async def test_426_G_THE_GATEWAY_REPORTS_EACH_REQUESTS_TRANSPORT_OUTCOME():
    """The wiring of trigger (1): a refused connection is `(a, False)`, the
    next answered request `(a, True)`; the brain passes `note_transport`."""
    import httpx
    from brain.gateway import (
        CompletionRequest,
        GatewayConfig,
        ModelGateway,
        TierConfig,
        TierUnavailable,
    )

    down = [True]

    def handler(request: httpx.Request) -> httpx.Response:
        if down[0]:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, json={
            "id": "chatcmpl-1", "choices": [{"message": {"content": "hi"},
                                             "finish_reason": "stop"}]})

    seen: list[tuple[str, bool]] = []
    gateway = ModelGateway(
        GatewayConfig(a=TierConfig(base_url="http://tier-a.test", served_model_name="a"),
                      b=TierConfig(base_url="http://tier-b.test", served_model_name="b")),
        transport=httpx.MockTransport(handler),
        reachability=lambda tier, ok: seen.append((tier, ok)))
    req = CompletionRequest(tier="a", priority=1, deadline_s=5.0,
                            messages=[{"role": "user", "content": "x"}])
    with pytest.raises(TierUnavailable):
        await gateway.complete(req)
    down[0] = False
    await gateway.complete(req)
    await gateway.aclose()
    assert seen == [("a", False), ("a", True)]
    import inspect
    src = inspect.getsource(Brain.start)
    assert "reachability=self.engine_reverify.note_transport" in src
