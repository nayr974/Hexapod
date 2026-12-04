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

THE DOUBLE IS THE FIXTURE'S REAL STORE BEHIND A SPY: every read -- `query`,
`get`, `current_session_id`, `pragma`, `schema_version` and a raw
`_conn.execute` -- records whether the calling thread is running an event
loop (`read_ahead._on_loop`, 521's own seam), while the request is served on
the test's loop through `httpx.ASGITransport`. A read on the loop is named
with its stack; a read on a worker thread is not. Seen to fail first: on the
pre-490 `api.py` and `health.py` every arm below except the ones 488 already
moved held a ticker on the loop for the read's whole length.

BRIEF 521 (planning's ruling, 2026-11-17): the arm used to prove "off the
loop" by a DURATION -- every read slept 0.25 s and a 5 ms ticker had to see
no gap of 200 ms. On 521's FULL receipt (gx10-1, order seed 927677396) the
`/api/stt/substitutions` arm, whose read is already on `asyncio.to_thread`,
failed at 235 ms: a timing fuse on a loaded box. The bound is gone; the arm
asserts the thread. The thread assertion fails the same arms when
`asyncio.to_thread` is made to run its function inline on the loop.

The 488 routes and the other already-threaded reads are arms too, so the pin
covers EVERY console route that reads the store, and
`test_every_contract_route_is_an_arm_or_named` keeps a new route from slipping
past it.
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from brain.store.read_ahead import _on_loop, _stack

from tests.rules.live_state import no_live_state_dir  # noqa: F401

from .test_console_api import CONTRACT_ROUTES, auth

READ_METHODS = frozenset({"query", "get", "current_session_id", "pragma",
                          #: BRIEF 491: the raw reads, on a read connection.
                          "read_sql", "reading"})


class SpyConn:
    """`store._conn`, whose `execute` is a read the spy sees (`danger.plan`,
    `_runs_in_flight`)."""

    def __init__(self, conn: Any, spy: ReadSpy) -> None:
        self._conn = conn
        self._spy = spy

    def execute(self, *args: Any, **kwargs: Any) -> Any:
        self._spy.read("_conn.execute")
        return self._conn.execute(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._conn, name)


class ReadSpy:
    """The real store; every read records its name, and a read on the loop's
    thread records its stack in `on_loop`."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.reads: list[str] = []
        self.on_loop: list[str] = []

    def read(self, name: str) -> None:
        self.reads.append(name)
        if _on_loop():
            self.on_loop.append(f"{name}: {_stack()}")

    @property
    def schema_version(self) -> Any:
        self.read("schema_version")
        return self._store.schema_version

    def __getattr__(self, name: str) -> Any:
        if name == "_conn":
            return SpyConn(self._store._conn, self)
        found = getattr(self._store, name)
        if name not in READ_METHODS:
            return found

        def call(*args: Any, **kwargs: Any) -> Any:
            self.read(name)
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
    #: BRIEF 649 SLICE 6: a domain whose summary reads a second row through
    #: its faculty's own reader, and a series over `turns`.
    ("GET", "/api/mind/domain/{name}", "/api/mind/domain/seen_activity", None),
    ("GET", "/api/series/{name}", "/api/series/replies.heard", None),
    ("GET", "/api/mind/rhythm", "/api/mind/rhythm", None),
    ("GET", "/api/perception/objects", "/api/perception/objects", None),
    ("GET", "/api/series/{name}", "/api/series/second_pass.ms", None),
    ("GET", "/api/runs", "/api/runs", None),
    ("GET", "/api/turns", "/api/turns", None),
    ("GET", "/api/jobs", "/api/jobs", None),
    ("GET", "/api/ledger", "/api/ledger", None),
    #: BRIEF 649 SLICE 3: the route's three new reads, each of which is a
    #: different store call (`query` by event, `read_sql` by kind, `read_sql`
    #: in pages for a count).
    ("GET", "/api/ledger", "/api/ledger?source=gateway&event=body.doa", None),
    ("GET", "/api/ledger", "/api/ledger?source=gateway&kind=gate", None),
    ("GET", "/api/ledger", "/api/ledger?source=gateway&event=body.doa&days=7", None),
    #: BRIEF 649 SLICE 4: the four views over the social layer's rows.
    ("GET", "/api/mind/agenda", "/api/mind/agenda", None),
    ("GET", "/api/social/speaking_up", "/api/social/speaking_up?limit=10&days=2", None),
    ("GET", "/api/social/addressing", "/api/social/addressing", None),
    ("GET", "/api/mind/questions", "/api/mind/questions", None),
    #: BRIEF 649 SLICE 5: the seven views of rest, the mute, the scene, faces,
    #: comings and goings, music and tools. The mute's asks the mind's own
    #: `presence.due_leave`, which reads the store: off the loop with the rest.
    ("GET", "/api/body/rest", "/api/body/rest", None),
    ("GET", "/api/body/mute", "/api/body/mute?limit=10&days=2", None),
    ("GET", "/api/perception/scene", "/api/perception/scene", None),
    ("GET", "/api/perception/identities", "/api/perception/identities", None),
    ("GET", "/api/perception/comings", "/api/perception/comings", None),
    ("GET", "/api/perception/vocabulary", "/api/perception/vocabulary", None),
    ("GET", "/api/mind/music", "/api/mind/music", None),
    ("GET", "/api/tools/usage", "/api/tools/usage?days=2", None),
    ("GET", "/api/health", "/api/health", None),
    ("GET", "/api/knobs", "/api/knobs", None),
    ("GET", "/api/mind/affect", "/api/mind/affect", None),
    ("GET", "/api/mind/route", "/api/mind/route", None),
    ("GET", "/api/mind/night", "/api/mind/night", None),
    ("GET", "/api/mind/speech", "/api/mind/speech", None),
    ("GET", "/api/mind/inner_life", "/api/mind/inner_life", None),
    #: Topic pages (541): the review page's two reads. `allison` is a page id
    #: with no row, so the arm reads the store and answers 404.
    ("GET", "/api/mind/pages", "/api/mind/pages", None),
    ("GET", "/api/mind/pages/{page_id}", "/api/mind/pages/allison", None),
    ("PUT", "/api/knobs/{name}", "/api/knobs/gate.floor", {"value": "shadow"}),
    ("POST", "/api/robot/{action}", "/api/robot/volume", {"level": 40}),
    ("POST", "/api/robot/{action}", "/api/robot/app_restart", {}),
    ("PUT", "/api/voice/settings", "/api/voice/settings", {"speed": 1.0}),
    ("GET", "/api/turn/sampling", "/api/turn/sampling", None),
    ("PUT", "/api/turn/sampling", "/api/turn/sampling", {"temperature": 0.6}),
    ("GET", "/api/turn/word_bias", "/api/turn/word_bias", None),
    ("PUT", "/api/turn/word_bias", "/api/turn/word_bias", {"entries": []}),
    ("POST", "/api/turn/word_bias/preview", "/api/turn/word_bias/preview", {"entries": []}),
    ("GET", "/api/turn/word_bias/helper", "/api/turn/word_bias/helper", None),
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
    #: BRIEF 686: the soul's three depths, his reading, the freeze, a restore.
    ("GET", "/api/soul/self", "/api/soul/self", None),
    ("POST", "/api/soul/proposals/{n}/approve", "/api/soul/proposals/1/approve", {}),
    ("POST", "/api/soul/proposals/{n}/decline", "/api/soul/proposals/1/decline", {}),
    ("POST", "/api/soul/freeze", "/api/soul/freeze", {"frozen": False}),
    ("POST", "/api/soul/restore", "/api/soul/restore", {"version": 1}),
    #: BRIEF 780: the yardstick's sample, a frame of it, and an answer.
    ("GET", "/api/yardstick", "/api/yardstick", None),
    ("POST", "/api/yardstick/freeze", "/api/yardstick/freeze", {}),
    ("GET", "/api/yardstick/frame", "/api/yardstick/frame?clip=c1&n=0", None),
    ("POST", "/api/yardstick/label", "/api/yardstick/label", {"clip": "c1", "skip": True}),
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


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "path", "url", "body"), ARMS,
                         ids=[f"{m} {u}" for m, _, u, _ in ARMS])
async def test_no_store_read_runs_on_the_loop_thread(app, tmp_path, method, path,
                                                    url, body) -> None:
    api = app.state.console
    spy = ReadSpy(api.store)
    api.store = spy
    api.monitor.store = spy
    api.mint_crops_dir = tmp_path / "no-mint-crops-here"
    api.scenes_dir = tmp_path / "no-scenes-here"
    api.yardstick_dir = tmp_path / "no-yardstick-here"
    if url.endswith("/app_restart"):
        # A run in flight, so the route answers 409 on its read and never
        # dials the Pi.
        spy._store.append("runs", {"run_id": "run-490", "session_id": "reachy",
                                   "state": "PENDING"}, writer="test")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://console") as client:
        r = await client.request(method, url, headers=auth(), json=body)
    assert r.status_code < 500, r.text
    assert spy.reads, "the route read nothing, so the arm has no subject"
    assert not spy.on_loop, (
        f"{method} {url}: {len(spy.on_loop)} of {len(spy.reads)} store reads ran on "
        f"the loop thread: {spy.on_loop}")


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


# ---------------------------------------------------------------- BRIEF 793 (1)

SESSION_793 = "bench-793"


async def _two_turns_through_the_engine(tmp_path: Any) -> tuple[Any, Any]:
    """Two of his turns through `RunEngine` with a history source that holds
    the tail, its store behind the spy. Returns (spy, the assembler)."""
    from brain.context.assembly import ContextAssembler, LiveBlockSource
    from brain.context.history import HistorySource
    from brain.store import Store
    from brain.turn import ManualClock, RunEngine
    from brain.turn.turns import Turn

    from tests.rules.test_779_the_reply_is_shown_both_readings import (
        ScriptedGateway,
        fixture_prompts,
        stub_tokens,
    )

    store = Store.open(tmp_path / "bench-793.db")
    spy = ReadSpy(store)
    asm = ContextAssembler(fixture_prompts(tmp_path), count_tokens=stub_tokens, block=1600,
                           live=LiveBlockSource(store, count_tokens=stub_tokens),
                           history=HistorySource(spy, tail=True))
    asm.align(stub_tokens)
    engine = RunEngine(store=store, gateway=ScriptedGateway(), assembler=asm,
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0)
    for words in ("I fixed the desk lamp", "Good."):
        await engine.submit(Turn(text=words, session_id=SESSION_793, speaker="Ryan",
                                 via="voice"))
        await engine.settle()
    return spy, asm


@pytest.mark.asyncio
async def test_his_turns_build_reads_the_tail_ahead_and_never_on_the_loop(tmp_path) -> None:
    """BRIEF 793 (1): live 2026-12-04 20:20:21Z (turn 52284, "Good.") the loop
    was held 526 ms inside `HistorySource.hold_tail`'s `turns` read while the
    reply was built: commit to submit 759 ms. The hold's read is now taken with
    the build's other reads ahead (`ContextAssembler.take_ahead`, awaited on a
    worker thread at the commit), and the build takes the held rows: no read
    under `hold_tail` runs on the loop thread."""
    spy, asm = await _two_turns_through_the_engine(tmp_path)
    try:
        region = asm.histories[SESSION_793]
        assert region.hold_from > 0, "the tail was never held: the arm has no subject"
        held = [s for s in spy.on_loop if "hold_tail" in s]
        assert not held, f"{len(held)} tail read(s) ran on the loop thread: {held}"
    finally:
        spy._store.close()
