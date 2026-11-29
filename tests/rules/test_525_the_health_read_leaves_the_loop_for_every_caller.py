"""BRIEF 525: the body server's health read leaves the loop, for every caller.

522 took `/health`'s last-bid store reads on a thread only on the console's
path (`Brain.read_social_store_health`, then `brain.health()`); the body
server's `/health` (`server.py` `health_route` -> `Brain.health` ->
`social_health` -> `_last_bid_health` -> `last_bid.health`) still read
`state.social.last_bid` on the loop, and the read-ahead's door said so live.
Now the read is taken on a worker thread inside `Brain.social_health` itself,
which every route reaches through `Brain.health`, so the body server, the
console and any later caller take the same path.

Every assertion is about the thread a read ran on (521's guard,
`read_ahead.LOOP_READS` / `ReadOnTheLoop`), never a duration.
"""

from __future__ import annotations

import asyncio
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
def drained():
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


@pytest.fixture()
def brain(store):
    """A real `Brain`, unstarted, its social reads through the read-ahead
    exactly as `_lifespan` binds them (`self.social_store`)."""
    b = Brain(Config(prompts_root=str(REPO / "prompts"), tier_a_url=OFFLINE))
    b.social_store = ReadAhead(store)
    return b


@pytest.fixture()
def last_bid_threads(monkeypatch):
    """The thread each of `/health`'s two last-bid reads ran on."""
    from brain.social import last_bid

    seen: list[tuple[str, int]] = []
    for name in ("health", "cause_health"):
        real = getattr(last_bid, name)

        def spy(*args, _real=real, _name=name, **kwargs):
            seen.append((_name, threading.get_ident()))
            return _real(*args, **kwargs)

        monkeypatch.setattr(last_bid, name, spy)
    return seen


def _off_the_loop(seen, loop_ident, drained):
    assert not drained, f"a store read on the loop: {list(drained)}"
    assert {n for n, _ in seen} == {"health", "cause_health"}, seen
    assert all(t != loop_ident for _, t in seen), f"a last-bid read ran on the loop: {seen}"


def test_the_body_servers_health_route_reads_nothing_on_the_loop(
        brain, store, drained, last_bid_threads):
    from brain.body.hub import Hub
    from brain.body.server import ConvergeState, build_app
    from fastapi.testclient import TestClient

    loop: list[int] = []

    async def health():
        loop.append(threading.get_ident())
        #: BRIEF 526: the route's production wiring, awaited.
        return await brain.health_awaited()

    app = build_app(engine=None, hub=Hub(),
                    converge=ConvergeState(store, clock=lambda: 1_000.0), health=health)
    with TestClient(app) as client:
        got = client.get("/health").json()
    assert loop, "the route never called health"
    _off_the_loop(last_bid_threads, loop[0], drained)
    assert "error" not in got["social"]["last_bid"], got["social"]["last_bid"]
    assert "error" not in got["social"]["last_bid_cause"], got["social"]


def test_the_consoles_health_reads_nothing_on_the_loop(
        brain, drained, last_bid_threads):
    from brain.console.health import HealthMonitor

    loop: list[int] = []

    async def go():
        loop.append(threading.get_ident())
        return await HealthMonitor(brain=brain, units=(), engines=()).health()

    got = asyncio.run(go())
    _off_the_loop(last_bid_threads, loop[0], drained)
    assert "error" not in got["brain"]["social"]["last_bid"], got["brain"]["social"]


def test_a_new_caller_of_brain_health_on_the_loop_reads_nothing_there(
        brain, drained, last_bid_threads):
    """No route, no pre-read: a bare `brain.health()` from a coroutine.
    BRIEF 526: it reads nothing at all (it publishes the last awaited read's
    values), rather than waiting on a pool thread's read."""
    async def go():
        return brain.health()

    got = asyncio.run(go())
    assert not drained, list(drained)
    assert last_bid_threads == [], f"a bare health() on the loop read: {last_bid_threads}"
    assert got["social"]["last_bid"]["at"] is None

