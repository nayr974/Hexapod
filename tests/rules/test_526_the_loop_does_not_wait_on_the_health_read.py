"""BRIEF 526: the loop does not wait on the health read either.

525 moved `/health`'s two last-bid store reads to a pool thread
(`read_ahead.off_the_loop`) but waited for them synchronously from the loop:
the loop was held exactly as long, and 521's guard no longer saw it. Now
`off_the_loop` called on the loop refuses (raises under test, says once live),
the coroutine callers of `brain.health` (the body server's `/health`, the
console's `HealthMonitor.health`) AWAIT the read (`Brain.health_awaited`,
`Brain.refresh_social_store_health`), and a bare `brain.health()` on the loop
publishes the values the last awaited read kept, reading nothing.

The proof is an ORDERING, not a duration: with the read made to take one
second (a test double), a second coroutine runs while it is in progress.
"""

from __future__ import annotations

import asyncio
import inspect
import pathlib
import threading

import pytest
from brain.app import Brain, Config
from brain.store import Store
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
OFFLINE = "http://127.0.0.1:1/v1"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture()
def brain(store):
    b = Brain(Config(prompts_root=str(REPO / "prompts"), tier_a_url=OFFLINE))
    b.social_store = ReadAhead(store)
    return b


@pytest.fixture()
def drained():
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


def test_the_body_servers_health_leaves_the_loop_free_during_a_one_second_read(
        brain, store, monkeypatch):
    import httpx
    from brain.body.hub import Hub
    from brain.body.server import ConvergeState, build_app
    from brain.social import last_bid

    marks: list[str] = []
    started = threading.Event()
    other_ran = threading.Event()
    real = last_bid.health

    def slow_health(*args, **kwargs):
        """The store read, made to take one second (or until the second
        coroutine has run, whichever is first)."""
        marks.append("read-start")
        started.set()
        other_ran.wait(timeout=1.0)
        marks.append("read-end")
        return real(*args, **kwargs)

    monkeypatch.setattr(last_bid, "health", slow_health)
    #: The production wiring passes `self.health_awaited` (asserted below);
    #: before 526 there was only `brain.health`.
    route_health = getattr(brain, "health_awaited", brain.health)
    app = build_app(engine=None, hub=Hub(),
                    converge=ConvergeState(store, clock=lambda: 1_000.0),
                    health=route_health)

    async def other():
        while not started.is_set():
            await asyncio.sleep(0.005)
        marks.append("other")
        other_ran.set()

    async def go():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
            got, _ = await asyncio.wait_for(
                asyncio.gather(client.get("/health"), other()), timeout=10)
        return got.json()

    got = asyncio.run(go())
    assert marks == ["read-start", "other", "read-end"], (
        f"the loop was held during the health read: {marks}")
    assert "error" not in got["social"]["last_bid"], got["social"]["last_bid"]
    assert "health=self.health_awaited" in inspect.getsource(Brain), (
        "the body server's /health is not wired to the awaited path")


def test_off_the_loop_waited_on_synchronously_from_the_loop_raises(drained):
    ran: list[int] = []

    async def go():
        return ra.off_the_loop(lambda: ran.append(threading.get_ident()) or "read")

    with pytest.raises(ra.ReadOnTheLoop):
        asyncio.run(go())
    assert not ran, "the read ran (and the loop waited on it)"
    assert drained, "the refusal was not recorded"
    drained.clear()


def test_off_the_loop_awaited_runs_on_a_thread_and_off_the_loop_calls_inline():
    async def go():
        loop = threading.get_ident()
        got = await ra.awaited_off_the_loop(threading.get_ident)
        return loop, got

    loop, got = asyncio.run(go())
    assert got != loop
    assert ra.off_the_loop(threading.get_ident) == threading.get_ident()


def test_a_bare_health_on_the_loop_reads_nothing_and_shows_the_last_awaited_values(
        brain, drained, monkeypatch):
    from brain.social import last_bid

    calls: list[int] = []
    real = last_bid.health

    def spy(*args, **kwargs):
        calls.append(threading.get_ident())
        return real(*args, **kwargs)

    monkeypatch.setattr(last_bid, "health", spy)

    async def go():
        before = brain.health()["social"]["last_bid"]
        n_before = len(calls)
        await brain.refresh_social_store_health()
        after = brain.health()["social"]["last_bid"]
        return before, n_before, after

    before, n_before, after = asyncio.run(go())
    assert n_before == 0, "a bare health() on the loop read the store"
    assert "error" in before, before
    assert len(calls) == 1 and "error" not in after, after
    assert not drained, list(drained)
