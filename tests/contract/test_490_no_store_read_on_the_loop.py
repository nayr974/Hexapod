"""BRIEF 490 (1): no console route reads the store on the brain's event loop.

488 moved `/mind/speech` and its four siblings to `asyncio.to_thread` after
the loop watch caught `/mind/speech`'s poll holding the loop 2376 ms. The rest
of the console still read the store synchronously in its handlers: `/runs`
(`_query` and `domain_views.run_derivations`), `/turns` (`_query` and
`with_speaker_label`), `/jobs` (`_job_rows`), `/ledger`, `/state/*`,
`/knobs`, `/stt/substitutions`, `/health` (the monitor's store and perception
blocks), the perception views and the Pi's two pulls, the crop's named-pid
check, the wipe's COUNT(*) plan, the restart's in-flight read, and the reads
inside the write routes.

THE DOUBLE IS THE FIXTURE'S REAL STORE BEHIND A SLOW FRONT: every read --
`query`, `get`, `current_session_id`, `pragma`, `schema_version` and a raw
`_conn.execute` -- sleeps `SLOW_S` on the calling thread first. A ticker on
the test's own loop records its worst gap while the request is served on the
same loop through `httpx.ASGITransport`. A read on the loop shows as a gap of
at least `SLOW_S`; a read on a worker thread does not. Seen to fail first: on
the pre-490 `api.py` and `health.py` every arm below except the ones 488
already moved held the ticker for `SLOW_S` or more.

The 488 routes and the other already-threaded reads are arms too, so the pin
covers EVERY console route that reads the store, and
`test_every_contract_route_is_an_arm_or_named` keeps a new route from slipping
past it.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
import pytest

from .test_console_api import CONTRACT_ROUTES, auth

#: Each slowed read sleeps this long on its caller's thread.
SLOW_S = 0.25
#: The ticker's period, and the worst gap a route may cost it: under `SLOW_S`,
#: so one read on the loop fails it, and over the 122 ms a full-suite run saw.
TICK_S = 0.005
BOUND_S = 0.2

SLOW_METHODS = frozenset({"query", "get", "current_session_id", "pragma",
                          #: BRIEF 491: the raw reads, on a read connection.
                          "read_sql", "reading"})


class SlowConn:
    """`store._conn`, whose `execute` sleeps first (`danger.plan`, `_runs_in_flight`)."""

    def __init__(self, conn: Any, spy: SlowStore) -> None:
        self._conn = conn
        self._spy = spy

    def execute(self, *args: Any, **kwargs: Any) -> Any:
        self._spy.slow("_conn.execute")
        return self._conn.execute(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._conn, name)


class SlowStore:
    """The real store; every read sleeps `SLOW_S` on the calling thread first."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.reads: list[str] = []

    def slow(self, name: str) -> None:
        self.reads.append(name)
        time.sleep(SLOW_S)

    @property
    def schema_version(self) -> Any:
        self.slow("schema_version")
        return self._store.schema_version

    def __getattr__(self, name: str) -> Any:
        if name == "_conn":
            return SlowConn(self._store._conn, self)
        found = getattr(self._store, name)
        if name not in SLOW_METHODS:
            return found

        def call(*args: Any, **kwargs: Any) -> Any:
            self.slow(name)
            return found(*args, **kwargs)

        return call


#: (method, contract path, concrete request path, json body). One per read.
ARMS: tuple[tuple[str, str, str, Any], ...] = (
    ("GET", "/api/state/{table}", "/api/state/runs", None),
    ("GET", "/api/state/{table}/{key}", "/api/state/jobs/digest", None),
    ("GET", "/api/overview", "/api/overview", None),
    ("GET", "/api/mind/domains", "/api/mind/domains", None),
    ("GET", "/api/mind/curiosities", "/api/mind/curiosities", None),
    ("GET", "/api/mind/curiosities/items", "/api/mind/curiosities/items", None),
    ("GET", "/api/mind/domain/{name}", "/api/mind/domain/curiosity", None),
    ("GET", "/api/mind/rhythm", "/api/mind/rhythm", None),
    ("GET", "/api/perception/objects", "/api/perception/objects", None),
    ("GET", "/api/series/{name}", "/api/series/second_pass.ms", None),
    ("GET", "/api/runs", "/api/runs", None),
    ("GET", "/api/turns", "/api/turns", None),
    ("GET", "/api/jobs", "/api/jobs", None),
    ("GET", "/api/ledger", "/api/ledger", None),
    ("GET", "/api/health", "/api/health", None),
    ("GET", "/api/knobs", "/api/knobs", None),
    ("GET", "/api/mind/affect", "/api/mind/affect", None),
    ("GET", "/api/mind/route", "/api/mind/route", None),
    ("GET", "/api/mind/night", "/api/mind/night", None),
    ("GET", "/api/mind/speech", "/api/mind/speech", None),
    ("GET", "/api/mind/inner_life", "/api/mind/inner_life", None),
    ("PUT", "/api/knobs/{name}", "/api/knobs/gate.floor", {"value": "shadow"}),
    ("POST", "/api/robot/{action}", "/api/robot/volume", {"level": 40}),
    ("POST", "/api/robot/{action}", "/api/robot/app_restart", {}),
    ("PUT", "/api/voice/settings", "/api/voice/settings", {"speed": 1.0}),
    ("GET", "/api/stt/substitutions", "/api/stt/substitutions", None),
    ("POST", "/api/danger/wipe", "/api/danger/wipe", {"dry_run": True}),
    ("POST", "/api/speakers/{id}/relabel", "/api/speakers/speaker_0/relabel",
     {"name": "Ryan"}),
    ("POST", "/api/session/reset", "/api/session/reset", {}),
    ("GET", "/api/perception/mint-crop", "/api/perception/mint-crop?pid=abc123", None),
    ("GET", "/api/perception/room", "/api/perception/room", None),
    ("GET", "/api/perception/gallery", "/api/perception/gallery", None),
    ("POST", "/api/perception/enroll", "/api/perception/enroll",
     {"pid": "abc123", "name": "Sam"}),
    ("GET", "/api/perception/object_bearing", "/api/perception/object_bearing?ref=cup",
     None),
    ("GET", "/api/perception/attention/refresh_target",
     "/api/perception/attention/refresh_target", None),
    ("GET", "/api/perception/person", "/api/perception/person", None),
    ("GET", "/api/perception/person", "/api/perception/person?key=id:ryan", None),
    ("GET", "/api/perception/faults", "/api/perception/faults", None),
)

#: CONTRACT ROUTES WITH NO ARM, each with why. Not "it was fast": a route
#: here reads no store row in its handler.
NAMED = {
    ("GET", "/api/series"): "the catalogue is a constant",
    ("GET", "/api/prompt"): "the in-memory prompt ring",
    ("GET", "/api/prompt/latest"): "the in-memory prompt ring",
    ("GET", "/api/prompt/{prompt_id}"): "the in-memory prompt ring",
    ("GET", "/api/soul"): "a file",
    ("PUT", "/api/soul"): "a file, then the ledger row (a write)",
    ("POST", "/api/voice/clone"): "forwards to the TTS service; the ledger row is a write",
    ("PUT", "/api/stt/substitutions"): "a write, then the ledger row",
    ("GET", "/api/danger/wipe"): "the wipe's own log file",
    ("POST", "/api/message"): "submits a turn to the engine; no store read here",
    ("GET", "/api/perception/frame"): "a file",
    ("GET", "/api/perception/faces.json"): "a file",
    ("GET", "/api/events"): "the in-memory event bus; a GET never returns",
}


def test_every_contract_route_is_an_arm_or_named() -> None:
    armed = {(method, path) for method, path, _, _ in ARMS}
    missing = [r for r in CONTRACT_ROUTES if r not in armed and r not in NAMED]
    assert not missing, f"a contract route with neither an arm nor a reason: {missing}"
    stale = [r for r in [*armed, *NAMED] if r not in CONTRACT_ROUTES]
    assert not stale, f"an arm or a reason for a route the contract does not have: {stale}"


async def _worst_gap_while(request: Any) -> tuple[float, Any]:
    """Serve `request` on this loop while a ticker records its worst gap."""
    done = asyncio.Event()
    worst = 0.0

    async def tick() -> None:
        nonlocal worst
        last = time.perf_counter()
        while not done.is_set():
            await asyncio.sleep(TICK_S)
            now = time.perf_counter()
            worst = max(worst, now - last)
            last = now

    ticker = asyncio.create_task(tick())
    await asyncio.sleep(TICK_S * 2)
    try:
        response = await request
    finally:
        done.set()
        await ticker
    return worst, response


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "path", "url", "body"), ARMS,
                         ids=[f"{m} {u}" for m, _, u, _ in ARMS])
async def test_a_slow_store_does_not_hold_the_loop(app, tmp_path, method, path,
                                                    url, body) -> None:
    api = app.state.console
    spy = SlowStore(api.store)
    api.store = spy
    api.monitor.store = spy
    api.mint_crops_dir = tmp_path / "no-mint-crops-here"
    if url.endswith("/app_restart"):
        # A run in flight, so the route answers 409 on its read and never
        # dials the Pi.
        spy._store.append("runs", {"run_id": "run-490", "session_id": "reachy",
                                   "state": "PENDING"}, writer="test")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://console") as client:
        worst, r = await _worst_gap_while(
            client.request(method, url, headers=auth(), json=body))
    assert r.status_code < 500, r.text
    assert spy.reads, "the route read nothing, so the arm has no subject"
    assert worst < BOUND_S, (
        f"{method} {url}: the loop was held {worst * 1000:.0f} ms across "
        f"{len(spy.reads)} slowed reads ({sorted(set(spy.reads))})")


def test_the_loop_watch_reports_a_hold_a_voice_turn_would_notice() -> None:
    """BRIEF 490 (1): the slow-callback report stays on, at 200 ms.

    500 ms was "past the gaze relay's 400 ms horizon" -- a threshold for the
    head, not for his turn. `docs/rules/turn-latency-invariants.md`
    invariant 16 counts a synchronous call on the loop at p50 130 ms (worst
    1,309 ms) as a latency fault on every turn, and the speaker's cushion at
    the start of a reply is 0.0 ms on 29 of 29 (`buffered_at_start_ms`), so a
    hold of a few hundred ms in a reply is a gap he hears. 200 ms is two of
    the watch's 100 ms ticks: the lowest threshold whose hold the sampler is
    still awake inside to name.
    """
    from brain.app import Config
    from brain.loop_watch import LOOP_LAG_MS, TICK_S

    assert LOOP_LAG_MS == 200.0
    assert Config().loop_lag_ms == 200.0
    assert Config.from_env({}).loop_lag_ms == 200.0
    assert LOOP_LAG_MS >= 2 * TICK_S * 1000
