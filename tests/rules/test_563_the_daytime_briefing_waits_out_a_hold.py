"""BRIEF 563: the daytime briefing waits out a hold without a retry count.

409 answered a `briefing_summarize` held by the gateway's speech hold by
re-arming the job 60 s on, up to `MAX_HELD_RETRIES` (30) times: a loop of
calls ended by a counter, so a conversation longer than thirty minutes spent
all thirty and lost the briefing. Now a hold is ONE sleeping wait on the
gateway's own release signal (`ModelGateway.ambient_hold`, the scheduler's
`SpeechHold.on_release`, via `scheduler.hold.until_released`), then the call
again, bounded by the next scheduled briefing (the next `briefing_fetch`
fire). Holds are one INFO line per run with their count, never a WARNING.

The hold here is the REAL `SpeechHold` on a fake wall clock; the gateway is a
stub that raises `AmbientHeld` exactly when that hold is held, the way
`ModelGateway._check_ambient_hold` does. Nothing reaches an engine, a live
store or a service.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import logging
import time

import pytest
from brain.gateway import AmbientHeld
from brain.integrations import briefing as briefing_module
from brain.integrations import build_integrations
from brain.integrations.secrets import IntegrationEnv
from brain.scheduler import FakeTime, build_scheduler
from brain.scheduler.hold import SpeechHold
from brain.store import Store
from brain.tools import ToolRegistry

pytestmark = pytest.mark.asyncio

LOGGER = "brain.integrations.briefing"

#: What 409's count allowed a hold to last: thirty re-arms, 60 s apart.
THIRTY_RETRIES_S = 30 * 60.0
#: One reply of his conversation, on the hold's wall clock.
REPLY_S = 60.0

SUMMARY_TEXT = (
    "A wet morning on the island.\n\n"
    "## Highlights\n\n"
    "A storm crossed the island overnight.\n\n"
    "Transit talks resumed and stalled again."
)


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod-563.db")
    try:
        yield s
    finally:
        s.close()


def the_fire() -> _dt.datetime:
    """The last `briefing_fetch` fire before now, from the clock (never a
    literal): the instant the held summarise runs."""
    now = _dt.datetime.fromtimestamp(time.time(), _dt.UTC).replace(second=0, microsecond=0)
    at = now - _dt.timedelta(hours=4)
    from brain.scheduler.cron import CronSpec

    spec = CronSpec.parse(briefing_module.FETCH_CRON)
    fire = spec.next_after(at)
    while (nxt := spec.next_after(fire)) <= now:
        fire = nxt
    return fire + _dt.timedelta(seconds=5)


def seed_cache(store, *, fetched_at: _dt.datetime, items: int = 4) -> None:
    store.set("state", briefing_module.CACHE_KEY, {"json": {
        "fetched_at": fetched_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": [{"source": "https://feed.example", "ok": True, "items": items}],
        "items": [{"title": f"headline {i}", "source": "https://feed.example"}
                  for i in range(items)],
        "ok": 1,
    }}, writer="test")


class Wall:
    """The hold's wall clock, moved by the conversation."""

    def __init__(self, at: float) -> None:
        self.at = at

    def __call__(self) -> float:
        return self.at


class HeldGateway:
    """Raises `AmbientHeld` exactly while its `ambient_hold` is held, as
    `ModelGateway._check_ambient_hold` does; otherwise answers `text`."""

    def __init__(self, hold: SpeechHold, text: str = SUMMARY_TEXT) -> None:
        self.ambient_hold = hold
        self.text = text
        self.requests: list = []
        self.on_held = None

    async def complete(self, request):
        self.requests.append(request)
        if self.ambient_hold.held():
            if self.on_held is not None:
                self.on_held()
            raise AmbientHeld("speech onset or voice run", tier="a", priority=1)
        return type("R", (), {"text": self.text})()


def conversation(gateway: HeldGateway, wall: Wall, replies: int) -> list[int]:
    """His conversation: `replies` replies back to back, each `REPLY_S` on the
    hold's wall clock. Each held call is answered, on the loop's next turn, by
    the reply ending (the hold releases, which wakes the one wait) and the
    next reply starting (the hold is taken again) -- so the briefing's next
    call is held again until the last reply ends."""
    left = [replies]
    loop = asyncio.get_running_loop()

    def step() -> None:
        wall.at += REPLY_S
        gateway.ambient_hold.release("reply done")
        left[0] -= 1
        if left[0] > 0:
            gateway.ambient_hold.hold("speaking")

    gateway.on_held = lambda: loop.call_soon(step)
    gateway.ambient_hold.hold("speaking")
    return left


def lines(caplog, level: int) -> list[str]:
    return [r.getMessage() for r in caplog.records
            if r.name == LOGGER and r.levelno == level]


def warnings_or_worse(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records
            if r.name == LOGGER and r.levelno >= logging.WARNING]


# ------------------ 1. held longer than thirty retries lasted, then free


async def test_a_hold_longer_than_thirty_retries_then_free_ends_with_the_briefing(
        store, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    at = the_fire()
    seed_cache(store, fetched_at=at - _dt.timedelta(seconds=3))
    wall = Wall(at.timestamp())
    hold = SpeechHold(clock=wall)
    gateway = HeldGateway(hold)
    replies = int(THIRTY_RETRIES_S // REPLY_S) + 10
    conversation(gateway, wall, replies)

    payload = await asyncio.wait_for(briefing_module.summarize_handler(
        store=store, gateway=gateway, clock=lambda: at,
        next_briefing=lambda: at + _dt.timedelta(hours=3))(), timeout=10.0)

    row = (store.get("state", briefing_module.SUMMARY_KEY) or {}).get("json") or {}
    assert row.get("text") == SUMMARY_TEXT, "the briefing is written"
    assert payload.get("stories"), payload
    held_for = wall.at - at.timestamp()
    assert held_for > THIRTY_RETRIES_S, "the hold outlasted what thirty retries allowed"
    assert len(gateway.requests) == replies + 1, "asked once per release, then answered"
    last = briefing_module.last_run_state(store)
    assert last["outcome"] == "summarised"
    held_lines = [m for m in lines(caplog, logging.INFO) if "hold" in m or "held" in m]
    assert len(held_lines) == 1, held_lines
    assert f"after {replies} hold(s)" in held_lines[0]
    assert warnings_or_worse(caplog) == []


# ---------------------- 2. held past the bound: no briefing, one INFO line


async def test_a_hold_past_the_bound_ends_with_no_briefing_and_one_info_line(
        store, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    at = the_fire()
    seed_cache(store, fetched_at=at - _dt.timedelta(seconds=3))
    hold = SpeechHold(clock=Wall(at.timestamp()))
    hold.hold("speaking")
    gateway = HeldGateway(hold)
    bound_s = 0.4
    asked: list[int] = []

    def next_briefing() -> _dt.datetime:
        asked.append(1)
        return at + _dt.timedelta(seconds=bound_s)

    t0 = time.monotonic()
    payload = await asyncio.wait_for(briefing_module.summarize_handler(
        store=store, gateway=gateway, clock=lambda: at,
        next_briefing=next_briefing)(), timeout=10.0)
    slept = time.monotonic() - t0

    assert asked, "the bound is read from the next scheduled briefing"
    assert slept >= bound_s * 0.9, f"the run waited to the bound ({slept:.3f} s)"
    assert payload["job_status"] == "held"
    assert store.get("state", briefing_module.SUMMARY_KEY) is None, "no briefing"
    assert len(gateway.requests) == 1, "one call, one wait, no polling"
    info = lines(caplog, logging.INFO)
    assert len(info) == 1, info
    assert "held 1 time(s)" in info[0]
    assert warnings_or_worse(caplog) == []
    last = briefing_module.last_run_state(store)
    assert last["outcome"] == "held" and last["holds"] == 1
    assert last["bound"] == briefing_module.utc_iso(at + _dt.timedelta(seconds=bound_s))


# ------------------------------- the wiring: the bound is the next fetch


async def test_the_supervisor_bounds_the_wait_by_the_next_fetch_and_caps_for_it(
        store) -> None:
    """`build_integrations` wires `next_briefing` to the scheduler's next
    `briefing_fetch` fire and gives the job a wall cap that covers a wait to
    it, or the scheduler would cancel a wait the bound still allows."""
    at = the_fire()
    clock = FakeTime(at)
    sched = build_scheduler(store=store, rewarm=lambda: None, time=clock)
    supervisor = build_integrations(
        registry=ToolRegistry(), store=store,
        env=IntegrationEnv({}, path="(test)", exists=False, mode=0o600),
        clock=clock.now, gateway=None)
    supervisor.attach(sched)

    spec = sched.spec("briefing_summarize")
    assert spec.wall_cap_s >= briefing_module.FETCH_GAP_S + briefing_module.SUMMARY_DEADLINE_S
    assert briefing_module.FETCH_GAP_S == 3 * 3600.0
    next_fire = supervisor.next_fire_of("briefing_fetch")()
    assert next_fire is not None and next_fire == sched.next_fire("briefing_fetch")
    assert next_fire > at
