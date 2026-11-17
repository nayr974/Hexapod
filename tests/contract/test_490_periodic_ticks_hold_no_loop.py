"""BRIEF 490 (3): no periodic task holds the loop on a store read.

490 (1) moved the console's reads and five periodic scans to worker threads.
Published, the loop watch (`BRAIN_LOOP_LAG_MS` 200) still caught ten holds in
ten minutes, every one a periodic task reading the store on the loop: the
social scene's tick (`_rows_after` <- `row_openings`, 210-217 ms once a
minute; `_newest_id` 395 ms in its constructor at boot) and the rendered
views (`_state` under `_provisional` and `_self_rows`, 215 and 244 ms). Each
arm here runs one of those tasks, and each other periodic task 490 (3) moved,
beside a ticker on the same loop, over a store whose every read sleeps
`SLOW_S` on the calling thread: a read on the loop shows as a gap of at least
`SLOW_S`, a read on a worker thread does not.

Seen to fail first: on the tree before 490 (3) every arm below held the
ticker for `SLOW_S` or more (the moment's arm with the tick run inline, as
`MomentTask.run` did).

The read-ahead the moment's tick is served from (`store/read_ahead.py`) has
its own arms at the end: an answer is served when no write since could have
changed it, so the tick reads what it would have read; BRIEF 498: a stale one
is served too and refreshed at the next prefetch, and only the tick's own
writes are read live.
"""

from __future__ import annotations

import asyncio
import time
import types
from collections.abc import Callable
from typing import Any

import pytest
from brain.store import Store

#: Each slowed read sleeps this long on its caller's thread.
SLOW_S = 0.25
#: The ticker's period, and the worst gap a task may cost it: under `SLOW_S`,
#: so one read on the loop fails it, and clear of a loaded suite's jitter
#: (490 (1)'s bound, for the reason its file gives).
TICK_S = 0.005
BOUND_S = 0.2

SLOW_METHODS = frozenset({"query", "get", "current_session_id", "pragma",
                          #: BRIEF 491: the raw reads, on a read connection.
                          "read_sql", "reading"})


class SlowConn:
    """`store._conn`, whose `execute` sleeps first (`since_his_turn_s`)."""

    def __init__(self, conn: Any, spy: SlowStore) -> None:
        self._conn = conn
        self._spy = spy

    def execute(self, *args: Any, **kwargs: Any) -> Any:
        self._spy.slow("_conn.execute")
        return self._conn.execute(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._conn, name)


class SlowStore:
    """The real store; every read sleeps `slow_s` on the calling thread first."""

    def __init__(self, store: Any, slow_s: float = SLOW_S) -> None:
        self._store = store
        self.slow_s = slow_s
        self.reads: list[str] = []

    def slow(self, name: str) -> None:
        self.reads.append(name)
        if self.slow_s:
            time.sleep(self.slow_s)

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


class Ticker:
    """A callback on the loop every `TICK_S`; `worst` is its longest gap."""

    def __init__(self) -> None:
        self.worst = 0.0
        self._last = time.monotonic()
        self._task: asyncio.Task[None] | None = None

    async def _run(self) -> None:
        self._last = time.monotonic()
        while True:
            await asyncio.sleep(TICK_S)
            now = time.monotonic()
            self.worst = max(self.worst, now - self._last)
            self._last = now

    async def __aenter__(self) -> Ticker:
        self._task = asyncio.create_task(self._run())
        await asyncio.sleep(TICK_S * 2)
        return self

    async def __aexit__(self, *exc: object) -> None:
        assert self._task is not None
        #: The gap still open counts too: a hold just before the exit would
        #: otherwise be cancelled before the ticker woke to see it.
        self.worst = max(self.worst, time.monotonic() - self._last)
        self._task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await self._task


async def until(done: Callable[[], bool], timeout_s: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_s
    while not done():
        assert time.monotonic() < deadline, "the task never finished its tick"
        await asyncio.sleep(TICK_S)


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-490-3.db") as handle:
        yield handle


def _seed_social(store: Any, wall: float) -> None:
    """The scene's room row and one row under each ledger cursor it keeps."""
    from brain.social import rows

    from tests.rules.test_452_the_room_gets_a_wordless_answer import _room
    from tests.rules.test_455_two_more_openings_and_the_quiet_edge import _gate_row

    _room(store, wall=wall, events=[])
    _gate_row(store, gate="floor:ambient")
    store.append("ledger", {"source": rows.SOURCE, "json": {"event": "bench.490"}},
                 writer="test")


# --------------------------------------------------------------- the arms


@pytest.mark.asyncio
async def test_the_scene_tick_reads_off_the_loop(store) -> None:
    """`SceneTask.run`: the room row, the runs, his last turn, the mute and
    `row_openings`' two ledger scans past their cursors."""
    from brain.social.scene import SceneFeed, SceneTask
    from mind.common import epoch

    from tests.rules.test_380_a_scene_event_reaches_the_mind import seeded_now

    wall = seeded_now(store)
    _seed_social(store, wall)
    slow = SlowStore(store, slow_s=0.0)
    feed = SceneFeed()
    scene = SceneTask(slow, feed, wall=lambda: wall)
    assert scene._gate_seen and scene._focus_seen, "the cursors were not adopted"
    from tests.rules.test_455_two_more_openings_and_the_quiet_edge import _gate_row
    _gate_row(store, gate="floor:ambient")  # a row past the gate cursor
    feed.bind_loop(asyncio.get_running_loop())
    slow.slow_s, slow.reads = SLOW_S, []
    task = asyncio.create_task(scene.run())
    try:
        async with Ticker() as ticker:
            feed.queue.put_nowait(("state", "room_now"))
            await until(lambda: scene._scene_writes >= 1)
    finally:
        task.cancel()
    assert epoch(store.get("state", "social.scene")["json"]["ts"]) is not None
    assert slow.reads.count("query") >= 3, slow.reads
    assert ticker.worst < BOUND_S, f"the loop was held {ticker.worst * 1000:.0f} ms"


@pytest.mark.asyncio
async def test_a_view_render_after_a_write_on_the_loop_reads_off_it(store, tmp_path) -> None:
    """`RenderedViews.on_write`, the store's view hook, called inside a `state`
    write made on the loop (the live `Task-62`)."""
    from brain.context.views import RenderedViews

    slow = SlowStore(store)
    views = RenderedViews(store=slow, directory=tmp_path / "views", debounce_s=0.0)
    async with Ticker() as ticker:
        views.on_write("state", "room_now")
        await until(lambda: views.renders >= 1)
    assert (tmp_path / "views" / "SELF.md").is_file()
    assert len(slow.reads) >= 5, slow.reads
    assert ticker.worst < BOUND_S, f"the loop was held {ticker.worst * 1000:.0f} ms"


@pytest.mark.asyncio
async def test_the_moment_tick_is_served_its_reads_off_the_loop(store) -> None:
    """`MomentTask.run` over a `ReadAhead`, as `app.py` builds it: after the
    first tick (whose reads are its record), the tick's reads are taken on a
    worker thread before it and the tick is answered from them."""
    from brain.social import bid as bid_mod
    from brain.social import moment as moment_mod
    from brain.store.read_ahead import ReadAhead

    from tests.rules.test_380_a_scene_event_reaches_the_mind import seeded_now
    from tests.rules.test_452_the_room_gets_a_wordless_answer import _Hub, _Relay, _scene

    wall = seeded_now(store)
    slow = SlowStore(store, slow_s=0.0)
    ahead = ReadAhead(slow)
    relay, hub = _Relay(), _Hub()
    #: BRIEF 521: built on a worker thread, as `app.py` builds them: each
    #: constructor's reload is a read the read-ahead refuses on the loop.
    m = await asyncio.to_thread(
        lambda: moment_mod.Moment(ahead, relay=relay, clock=lambda: wall, wall=lambda: wall))
    ans = bid_mod.Answerer(ahead, m, hub=hub, relay=relay, session_id="reachy",
                           clock=lambda: wall, wall=lambda: wall)
    task = await asyncio.to_thread(
        lambda: moment_mod.MomentTask(ahead, m, answerer=ans, clock=lambda: wall))
    task.bind_loop(asyncio.get_running_loop())
    _scene(store, wall=wall)
    runner = asyncio.create_task(task.run())
    try:
        task.queue.put_nowait(("state", "social.scene"))
        await until(lambda: task.ticks >= 1)
        _scene(store, wall=wall)
        slow.slow_s, slow.reads = SLOW_S, []
        live, served = ahead.live, ahead.served
        async with Ticker() as ticker:
            task.queue.put_nowait(("state", "social.scene"))
            await until(lambda: task.ticks >= 2)
    finally:
        runner.cancel()
    assert len(slow.reads) >= 5, slow.reads
    assert ahead.served - served >= 5 and ahead.live == live, ahead.describe()
    assert ticker.worst < BOUND_S, f"the loop was held {ticker.worst * 1000:.0f} ms"


@pytest.mark.asyncio
async def test_the_interpretation_reads_its_doors_off_the_loop(store) -> None:
    """`l4.interpret` (`MindLoop.tick_interpret`, the scheduler's): the
    doors' `pre_checks` scans."""
    from brain.social import l4

    slow = SlowStore(store)
    async with Ticker() as ticker:
        out = await l4.interpret(None, slow, enabled=False, scene=None, now=time.time())
    assert out, out
    assert slow.reads, "the doors read nothing, so the arm has no subject"
    assert ticker.worst < BOUND_S, f"the loop was held {ticker.worst * 1000:.0f} ms"


@pytest.mark.asyncio
async def test_the_activities_tick_takes_its_readings_off_the_loop(store) -> None:
    """`Activities.tick` (`mind_activities`): `take_readings` and the state row."""
    from brain.mind_loop import activities

    slow = SlowStore(store)
    mind = types.SimpleNamespace(store=slow, now=time.time,
                                 config=types.SimpleNamespace(activities=False))
    acts = activities.Activities(mind)
    async with Ticker() as ticker:
        out = await acts.tick()
    assert out == {"status": "off"}, out
    assert slow.reads, "the tick read nothing, so the arm has no subject"
    assert ticker.worst < BOUND_S, f"the loop was held {ticker.worst * 1000:.0f} ms"


@pytest.mark.asyncio
async def test_the_inner_life_reads_his_turn_off_the_loop_for_a_scene_pass(
        store, monkeypatch) -> None:
    """`InnerLife.run`'s scene trigger: `_scene_due`'s `since_his_turn_s`."""
    from brain.mind_loop import inner_life

    trigger = inner_life.Trigger(kind=inner_life.TRIGGER_SCENE, why="w", observation="o")
    monkeypatch.setattr(inner_life, "take_readings",
                        lambda *a, **k: inner_life.Readings())
    monkeypatch.setattr(inner_life, "arm", lambda r, cursor, **k: (cursor, False))
    monkeypatch.setattr(inner_life, "choose_trigger", lambda *a, **k: trigger)
    passes: list[Any] = []

    async def _pass(self: Any, trig: Any, **_k: Any) -> dict[str, Any]:
        passes.append(trig)
        return {}

    monkeypatch.setattr(inner_life.InnerLife, "_pass", _pass)
    slow = SlowStore(store)
    mind = types.SimpleNamespace(store=slow, now=time.time, config=None,
                                 engine=object(), asleep=lambda: False)
    life = inner_life.InnerLife(mind)
    monkeypatch.setattr(life, "_scene_tick", lambda *a, **k: None)
    monkeypatch.setattr(life, "_arrival_tick", lambda *a, **k: None)
    async with Ticker() as ticker:
        await life.run()
    assert passes == [trigger], passes
    assert "read_sql" in slow.reads, slow.reads  # since_his_turn_s, raw SQL (491)
    assert ticker.worst < BOUND_S, f"the loop was held {ticker.worst * 1000:.0f} ms"


@pytest.mark.asyncio
async def test_a_reflective_job_re_arms_off_the_loop(store) -> None:
    """`ReflectiveJobs._rearm` after every armed pass: the stamp row."""
    from tests.rules.test_mind_loop_reflective import FakeScheduler, build

    slow = SlowStore(store)
    jobs = build(slow, loom=False)
    jobs._scheduler = FakeScheduler()
    async with Ticker() as ticker:
        out = await jobs.run_loom()
    assert out == {"skipped": "knob off"}, out
    assert jobs._scheduler.armed[0][0] == "mind_loom"
    assert "get" in slow.reads, slow.reads
    assert ticker.worst < BOUND_S, f"the loop was held {ticker.worst * 1000:.0f} ms"


def test_the_social_constructors_read_off_the_loop_at_boot() -> None:
    """`Brain.start` needs a whole brain; the calls' shape is pinned instead:
    `SceneTask`, `Moment`, `Gate` and `MomentTask` (whose constructors reload
    their rows and adopt their ledger cursors) are each built inside a lambda
    handed to `asyncio.to_thread`, and the views' first render too."""
    import ast
    import inspect
    from pathlib import Path

    import brain.app as app

    tree = ast.parse(Path(inspect.getsourcefile(app)).read_text(encoding="utf-8"))
    (start,) = [n for n in ast.walk(tree)
                if isinstance(n, ast.AsyncFunctionDef) and n.name == "start"
                and any(isinstance(c, ast.Call) and ast.unparse(c.func) == "SceneTask"
                        for c in ast.walk(n))]
    threaded: set[str] = set()
    for call in ast.walk(start):
        if isinstance(call, ast.Call) and ast.unparse(call.func) == "asyncio.to_thread":
            for arg in call.args:
                threaded.add(ast.unparse(arg))
                for inner in ast.walk(arg):
                    if isinstance(inner, ast.Call):
                        threaded.add(ast.unparse(inner.func))
    for built in ("SceneTask", "Moment", "Gate", "MomentTask", "self._start_views"):
        assert built in threaded, f"{built} is not built off the loop in start()"


# ------------------------------------------------------------ the read-ahead

#: Three ledger sources the schema admits.
X, Y, Z = "social", "gateway", "perception"


def test_the_read_ahead_serves_what_it_fetched_and_refreshes_a_stale_answer(store) -> None:
    from brain.store.read_ahead import ReadAhead

    store.set("state", "a", {"json": 1}, writer="test")
    store.append("ledger", {"source": X, "json": {"n": 1}}, writer="test")
    ahead = ReadAhead(store)

    def tick() -> tuple[Any, Any]:
        return (ahead.get("state", "a")["json"],
                [r["json"]["n"]
                 for r in ahead.query("ledger", where={"source": X}, order="id")])

    with ahead.serving():
        assert tick() == (1, [1])           # the record
    ahead.prefetch()
    with ahead.serving():
        assert tick() == (1, [1])
    assert ahead.served == 2 and ahead.live == 2

    ahead.prefetch()
    store.set("state", "a", {"json": 2}, writer="test")          # someone else's write
    store.append("ledger", {"source": X, "json": {"n": 2}}, writer="test")
    with ahead.serving():
        #: BRIEF 498: both STALE, served (never re-read on the loop) ...
        assert tick() == (1, [1])
    assert ahead.served == 4 and ahead.live == 2 and ahead.stale == 2
    ahead.prefetch()
    with ahead.serving():
        assert tick() == (2, [1, 2])        # ... and refreshed behind
    assert ahead.served == 6 and ahead.stale == 2

    ahead.prefetch()
    store.set("state", "b", {"json": 0}, writer="test")          # another key
    with ahead.serving():
        assert tick()[0] == 2
    assert ahead.served == 8 and ahead.stale == 2, "a write to another key unseated an answer"


def test_the_read_ahead_reads_past_the_ticks_own_rows_of_another_source(store) -> None:
    from brain.store.read_ahead import ReadAhead

    store.append("ledger", {"source": X, "json": {"n": 1}}, writer="test")
    ahead = ReadAhead(store)

    def scan(source: str) -> list[Any]:
        found = ahead.query("ledger", where={"source": source}, order="id")
        return [r["json"]["n"] for r in found]

    with ahead.serving():
        scan(X), scan(Y)
    ahead.prefetch()
    with ahead.serving():
        ahead.append("ledger", {"source": Y, "json": {"n": 9}}, writer="test")
        assert scan(X) == [1]             # served: its own row is not an X
        assert scan(Y) == [9]             # live: its own row is a Y
    assert ahead.served == 1, ahead.describe()

    #: BRIEF 496: someone else's row of ANOTHER source is read past too -- the
    #: store says which source each append wrote, and a Z row cannot be in a
    #: read of X. (Before 496 every other writer's row unseated it, which is
    #: what kept `_recent_act_term` live while perception wrote.)
    ahead.prefetch()
    store.append("ledger", {"source": Z, "json": {"n": 0}}, writer="test")
    with ahead.serving():
        assert scan(X) == [1]
    assert ahead.served == 2, ahead.describe()
    ahead.prefetch()
    store.append("ledger", {"source": X, "json": {"n": 3}}, writer="test")
    with ahead.serving():
        #: BRIEF 498: stale by someone else's row of the same source: served
        #: (it is not the 496 answer, `stale` says so), and refreshed behind.
        assert scan(X) == [1]
    assert ahead.served == 3 and ahead.stale == 1, ahead.describe()
    ahead.prefetch()
    with ahead.serving():
        assert scan(X) == [1, 3]


def test_the_read_ahead_is_the_store_off_its_serving_thread(store) -> None:
    from brain.store.read_ahead import ReadAhead

    store.set("state", "a", {"json": 1}, writer="test")
    ahead = ReadAhead(store)
    with ahead.serving():
        ahead.get("state", "a")
    ahead.prefetch()
    assert ahead.get("state", "a")["json"] == 1
    assert ahead.served == 0 and ahead.path == store.path


def test_a_raw_read_through_the_read_ahead_is_refreshed_after_a_write_to_its_table(
        store) -> None:
    """BRIEF 498: someone else's write to its table makes the answer stale; it
    is served (never re-read on the loop) and the next prefetch refreshes it.
    The tick's own write to the table is read live."""
    from brain.store.read_ahead import ReadAhead, read_via

    def newest(handle: Any, source: str) -> int:
        return handle._conn.execute(
            "SELECT COALESCE(MAX(id), 0) FROM ledger WHERE source = ?", (source,)).fetchone()[0]

    first = store.append("ledger", {"source": X, "json": {}}, writer="test")
    ahead = ReadAhead(store)
    with ahead.serving():
        assert read_via(ahead, newest, X, tables=("ledger",)) == first
    ahead.prefetch()
    with ahead.serving():
        assert read_via(ahead, newest, X, tables=("ledger",)) == first
    assert ahead.served == 1
    ahead.prefetch()
    second = store.append("ledger", {"source": X, "json": {}}, writer="test")
    with ahead.serving():
        assert read_via(ahead, newest, X, tables=("ledger",)) == first     # stale
    assert ahead.served == 2 and ahead.stale == 1
    ahead.prefetch()
    with ahead.serving():
        assert read_via(ahead, newest, X, tables=("ledger",)) == second    # refreshed
        third = ahead.append("ledger", {"source": X, "json": {}}, writer="test")
        assert read_via(ahead, newest, X, tables=("ledger",)) == third     # its own: live
    assert ahead.served == 3 and read_via(store, newest, X, tables=("ledger",)) == third
