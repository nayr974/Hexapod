"""BRIEF 798b: what 798 left on the event loop comes off it.

Each arm drives the path through the real store behind 490's spy
(`tests/contract/test_490_no_store_read_on_the_loop.py`): every read records
whether its thread runs an event loop, and an arm asserts that the read it
moved still happens (its subject) and that none of it ran on the loop's
thread. Seen to fail first on 38d63721c.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.contract.test_490_no_store_read_on_the_loop import WhereSpy
from tests.rules.live_state import no_live_state_dir  # noqa: F401

SESSION = "bench-798b"


def _history_reads(stacks: list[str]) -> list[str]:
    """The reads a history refresh or tail made (`history.py` on the stack)."""
    return [s for s in stacks if "history.py:" in s]


# ------------------------------------------------------------------ (1)

class _PromiseGateway:
    """Every reply opens with a look-it-up promise, so the refresh's
    `tool_calls_by_run` reads its `tool_loop` row (797b's 13 s)."""

    def __init__(self) -> None:
        self.requests: list[Any] = []

    def stream_turn(self, req: Any) -> Any:
        self.requests.append(req)
        return self._run()

    async def _run(self) -> Any:
        from brain.gateway import TextDelta

        yield TextDelta(text="Hang on, it is the hall light.")

    async def aclose(self) -> None:
        pass


@pytest.mark.asyncio
async def test_798b_1_his_reply_build_reads_the_history_off_the_loop(tmp_path) -> None:
    """BRIEF 798b (1): 793 took the tail's hold ahead, and the reply's build
    (`engine._build_base -> assembly.build -> refresh_history`) still read
    on the loop: the day boundary, the summary, the new `turns` rows with
    their labels, `tool_calls_by_run`'s `tool_loop` rows (797b: 13 s at
    02:12Z 12-05), the pending marks, the cut points, and then `tail()`'s
    rows, labels and `tool_calls_of`. All of it is now read at the commit
    on a worker thread (`HistorySource.read_ahead`) and applied on the loop
    with no read."""
    from brain.context.assembly import ContextAssembler, LiveBlockSource
    from brain.context.history import HistorySource
    from brain.store import Store
    from brain.turn import ManualClock, RunEngine
    from brain.turn.turns import Turn

    from tests.rules.test_779_the_reply_is_shown_both_readings import (
        fixture_prompts,
        stub_tokens,
    )

    store = Store.open(tmp_path / "bench-798b-1.db")
    spy = WhereSpy(store)
    try:
        asm = ContextAssembler(fixture_prompts(tmp_path), count_tokens=stub_tokens,
                               block=1600, live=LiveBlockSource(store, count_tokens=stub_tokens),
                               history=HistorySource(spy, tail=True))
        asm.align(stub_tokens)
        engine = RunEngine(store=store, gateway=_PromiseGateway(), assembler=asm,
                           broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                           merge_window_s=0.0)
        for words in ("Which light is on?", "And the kitchen?", "Good."):
            await engine.submit(Turn(text=words, session_id=SESSION, speaker="Ryan",
                                     via="voice"))
            await engine.settle()
        read = _history_reads(spy.stacks)
        assert any("tool_calls_by_run" in s or "_tool_loop_row" in s for s in read), (
            "the promise's tool_loop row was never read: the arm has no subject")
        assert any("tool_calls_of" in s for s in read), "no tail calls read: no subject"
        held = _history_reads(spy.on_loop)
        assert not held, f"{len(held)} history read(s) ran on the loop thread: {held}"
        region = asm.histories[SESSION]
        assert region.last_row_id > 0 and region.entries, "the region took no rows"
    finally:
        store.close()


@pytest.mark.asyncio
async def test_798b_1_the_seal_and_its_warm_read_the_history_off_the_loop(
        tmp_path, monkeypatch) -> None:
    """BRIEF 798b (1): 798 (4) held the tail's hold ahead for the per-turn
    seal's refresh, the seal before a warm and the warm's build; their
    refresh's rows and the warm's `tail()` were still read on the loop."""
    from brain.app import Brain, Config
    from brain.context import history as history_mod
    from brain.context.assembly import ContextAssembler
    from brain.store import Store

    from tests.conftest import OFFLINE_TIER_A
    from tests.rules import test_582_the_conversation_as_messages as t582

    store = Store.open(tmp_path / "bench-798b-seal.db")
    spy = WhereSpy(store)
    try:
        brain = Brain(Config(prompts_root=str(t582.PROMPTS), tier_a_url=OFFLINE_TIER_A,
                             session_id=t582.SESSION, history_reseal_min_s=30.0,
                             history_layout=history_mod.LAYOUT_PER_TURN,
                             history_fold_silence_s=0.0))
        brain.store = store
        brain.gateway = t582._WarmGateway()
        asm = ContextAssembler(t582.PROMPTS, count_tokens=t582.stub_tokens, block=t582.BLOCK,
                               live=t582.Live(store),
                               history=history_mod.HistorySource(spy, tail=True),
                               history_layout=history_mod.LAYOUT_PER_TURN)
        asm.align(t582.stub_tokens)
        brain.assembler = asm
        brain.aligned = asm.aligned
        monkeypatch.setattr(Brain, "prefix_token_counter",
                            lambda self, specs=None: t582.stub_tokens)
        t582.reply(store, "r1", "is the kitchen light on", "The kitchen light is off.")
        await brain.per_turn_seal(t582.SESSION)
        t582.reply(store, "r2", "and the hall", "The hall light is on.")
        result = await brain.per_turn_seal(t582.SESSION)
        assert result.get("warm", {}).get("ok") is True, result
        read = _history_reads(spy.stacks)
        assert any(" refresh" in s or "read_ahead" in s for s in read), "no subject"
        held = _history_reads(spy.on_loop)
        assert not held, f"{len(held)} history read(s) ran on the loop thread: {held}"
    finally:
        store.close()


# ------------------------------------------------------------------ (2)

class _HeldStore:
    """The real store with every database read made slow (`hold_s`) and
    recorded with whether it ran on the loop's thread: a store held by a
    writer, as `/health` met it live."""

    METHODS = ("_timed_get", "_timed_query", "_read_sql", "_schema_version", "_pragma")

    def __init__(self, store: Any, hold_s: float) -> None:
        import time

        from brain.store.read_ahead import _on_loop, _stack

        self.reads: list[str] = []
        self.on_loop: list[str] = []
        for name in self.METHODS:
            real = getattr(store, name)

            def held(*args: Any, _real: Any = real, _name: str = name, **kwargs: Any) -> Any:
                self.reads.append(_name)
                if _on_loop():
                    self.on_loop.append(f"{_name}: {_stack()}")
                time.sleep(hold_s)
                return _real(*args, **kwargs)

            setattr(store, name, held)


@pytest.mark.asyncio
async def test_798b_2_health_under_a_held_store_does_not_hold_the_loop(tmp_path) -> None:
    """BRIEF 798b (2), planning's ruling: `/health` called `brain.health()`
    on the loop (console/health.py:378), and its store reads held it up to
    7.8 s live (`briefing.last_run_state`, `reach_out.health`,
    `current_session_id`, `schema_version`). Its store reads now run on a
    thread; the loop takes its snapshot from them and reads nothing; a
    ticker on the loop sees no gap near a held read's length."""
    import asyncio
    import time

    from brain.app import Brain, Config
    from brain.row_keys import HEALTH_WRITES
    from brain.store import Store

    store = Store.open(tmp_path / "bench-798b-health.db")
    try:
        brain = Brain(Config())
        brain.store = store
        held = _HeldStore(store, hold_s=0.6)
        gaps: list[float] = []
        done = asyncio.Event()

        async def ticker() -> None:
            last = time.monotonic()
            while not done.is_set():
                await asyncio.sleep(0.01)
                now = time.monotonic()
                gaps.append(now - last)
                last = now

        tick = asyncio.create_task(ticker())
        await asyncio.sleep(0.05)
        try:
            got = await brain.health_awaited()
        finally:
            done.set()
            await tick
        assert held.reads, "health read nothing: the arm has no subject"
        assert not held.on_loop, (
            f"{len(held.on_loop)} of {len(held.reads)} health read(s) ran on the loop "
            f"thread: {held.on_loop}")
        assert max(gaps) < 0.3, f"the loop was held {max(gaps):.3f} s under /health"
        assert set(got) == set(HEALTH_WRITES)
        assert got["session_id"] == store.current_session_id()
        assert got["schema_version"] == store.schema_version
    finally:
        store.close()


# ------------------------------------------------------------------ (3)

WRITE_METHODS = frozenset({"set", "append", "set_if", "set_speech_outcome",
                           "mark_superseded"})


class WriteSpy:
    """490's spy, for writes: the real store; every write records its name
    and stack, and a write on the loop's thread records it in `on_loop`."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.writes: list[str] = []
        self.on_loop: list[str] = []

    def __getattr__(self, name: str) -> Any:
        from brain.store.read_ahead import _on_loop, _stack

        found = getattr(self._store, name)
        if name not in WRITE_METHODS:
            return found

        def call(*args: Any, **kwargs: Any) -> Any:
            where = f"{name} {args[:2]}: {_stack()}"
            self.writes.append(where)
            if _on_loop():
                self.on_loop.append(where)
            return found(*args, **kwargs)

        return call


async def drained_writer() -> None:
    """Every write queued on the store's writer so far has been made."""
    from brain.store.read_ahead import drain_store_writer

    await drain_store_writer()


@pytest.mark.asyncio
async def test_798b_3_a_jobs_row_is_written_off_the_loop(tmp_path) -> None:
    """BRIEF 798b (3): `JobLedger.start` and `.end` under `run_job` held
    his turn on 145 and 59 runs (the biggest two on-loop writes). Each is
    now awaited on the store's writer, in order: start, then end."""
    from brain.scheduler import JobLedger, JobsFile, JobSpec, Scheduler
    from brain.store import Store

    with Store.open(tmp_path / "bench-798b-jobs.db") as store:
        spy = WriteSpy(store)
        #: The real clock: a `FakeTime` scheduler (the golden tests' fake
        #: clock, each step a loop yield) keeps its writes inline.
        sched = Scheduler(
            jobs=JobsFile(timezone="America/Vancouver",
                          jobs=(JobSpec(name="bench_798b", kind="internal",
                                        handler="bench_798b", every_s=60),)),
            handlers={"bench_798b": lambda: None}, ledger=JobLedger(spy))
        result = await sched.run_job("bench_798b")
        assert result.status == "success", result
        moved = [w for w in spy.writes if "jobs" in w]
        assert len(moved) >= 2, f"the job row was not written: no subject: {spy.writes}"
        assert not spy.on_loop, f"{len(spy.on_loop)} job write(s) on the loop: {spy.on_loop}"
        assert store.get("jobs", "bench_798b")["last_status"] == "success"


@pytest.mark.asyncio
async def test_798b_3_the_scene_tick_writes_off_the_loop(tmp_path) -> None:
    """BRIEF 798b (3): `SceneTask.tick`'s `state.social.scene` write held his
    turn 44 times; the tick now runs on the store's writer, ticks in order."""
    import asyncio

    from brain.social.scene import SceneFeed, SceneTask
    from brain.store import Store

    from tests.contract.test_490_periodic_ticks_hold_no_loop import _seed_social, until
    from tests.rules.test_380_a_scene_event_reaches_the_mind import seeded_now

    with Store.open(tmp_path / "bench-798b-scene.db") as store:
        wall = seeded_now(store)
        _seed_social(store, wall)
        spy = WriteSpy(store)
        feed = SceneFeed()
        scene = SceneTask(spy, feed, wall=lambda: wall)
        feed.bind_loop(asyncio.get_running_loop())
        task = asyncio.create_task(scene.run())
        try:
            feed.queue.put_nowait(("state", "room_now"))
            await until(lambda: scene._scene_writes >= 1)
        finally:
            task.cancel()
        assert any("social.scene" in w for w in spy.writes), "no subject"
        assert not spy.on_loop, f"{len(spy.on_loop)} scene write(s) on the loop: {spy.on_loop}"


@pytest.mark.asyncio
async def test_798b_3_his_runs_rows_and_request_rows_are_written_off_the_loop(
        tmp_path) -> None:
    """BRIEF 798b (3, 6): on his turn the engine's `runs` rows
    (`_append_run_row`, 24 holds), the `turn_request` row
    (`_record_request`, 20), its `prompt_text` rows with their read
    (`_store_prompt_text`, 18) and the gateway's own row (`write_row`, 20)
    were written on the loop. Each is now made on the store's writer."""
    from brain.context.assembly import ContextAssembler, LiveBlockSource
    from brain.context.history import HistorySource
    from brain.gateway.ledger import store_ledger_sink, write_row
    from brain.store import Store
    from brain.turn import ManualClock, RunEngine
    from brain.turn.turns import Turn

    from tests.rules.test_779_the_reply_is_shown_both_readings import (
        ScriptedGateway,
        fixture_prompts,
        stub_tokens,
    )

    with Store.open(tmp_path / "bench-798b-runs.db") as store:
        spy = WriteSpy(store)
        asm = ContextAssembler(fixture_prompts(tmp_path), count_tokens=stub_tokens,
                               block=1600, live=LiveBlockSource(store, count_tokens=stub_tokens),
                               history=HistorySource(store, tail=True))
        asm.align(stub_tokens)
        engine = RunEngine(store=spy, gateway=ScriptedGateway(), assembler=asm,
                           broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                           merge_window_s=0.0)
        engine.replay_sessions = frozenset({SESSION})
        for words in ("Which light is on?", "Good."):
            await engine.submit(Turn(text=words, session_id=SESSION, speaker="Ryan",
                                     via="voice"))
            await engine.settle()

        class _Row:
            method, tier = "stream_turn", "a"

            def as_dict(self) -> dict[str, Any]:
                return {"method": "stream_turn", "tier": "a", "consumer": "bench-798b-sink"}

        write_row(store_ledger_sink(spy), _Row())  # type: ignore[arg-type]
        await engine.settle()
        await drained_writer()
        names = " ".join(spy.writes)
        #: Made on the writer, a write's own caller is not on its stack: each
        #: is named by its row (`_append_run_row`, `_record_request`,
        #: `_store_prompt_text`, `write_row`).
        moved = ("('runs'", "'turn_request'", "'prompt_text'", "bench-798b-sink")
        for row in moved:
            assert row in names, f"no {row} row was written: the arm has no subject"
        held = [w for w in spy.on_loop if any(row in w for row in moved)]
        assert not held, f"{len(held)} moved write(s) on the loop: {held}"
        assert store.query("runs", where={"session_id": SESSION}), "no runs row landed"


@pytest.mark.asyncio
async def test_798b_3_the_speaking_edge_is_written_off_the_loop(tmp_path) -> None:
    """BRIEF 798b (3): `SpeakingWriter.note`'s `state` row (11 holds), in
    the edges' order, the hooks told at once."""
    from brain.speaking_state import SPEAKING_STATE_KEY, SpeakingWriter
    from brain.store import Store

    with Store.open(tmp_path / "bench-798b-speaking.db") as store:
        spy = WriteSpy(store)
        writer = SpeakingWriter(spy)
        writer.note(True, "first_clause", session_id=SESSION, run_id="r1")
        writer.note(False, "reply_drained", session_id=SESSION, run_id="r1")
        await drained_writer()
        assert len(spy.writes) == 2, f"no subject: {spy.writes}"
        assert not spy.on_loop, f"{len(spy.on_loop)} edge write(s) on the loop: {spy.on_loop}"
        row = store.get("state", SPEAKING_STATE_KEY)["json"]
        assert row["busy"] is False, "the edges landed out of order"
        assert writer.writes == 2


# ------------------------------------------------------------------ (4)

@pytest.mark.asyncio
async def test_798b_4_the_gaze_policys_reads_are_made_off_the_loop(tmp_path) -> None:
    """BRIEF 798b (4): the gaze policy, asked on the loop at 8 Hz, read the
    store there: `binder.left_since` and `room_holds` (`_gaze_room_hold`),
    `key_bound_to` (`_gaze_bound`) and the scene row (`_scene_conversation`
    under `_aside_defer` and `_aside_band`). Each is now read on the gaze's
    worker thread and held; the scene's conversation comes from the scene
    task's own row in memory."""
    import asyncio
    import time

    from brain.app import Brain, Config
    from brain.body import gaze_policy as gp
    from brain.store import Store

    store = Store.open(tmp_path / "bench-798b-gaze.db")
    spy = WhereSpy(store)
    try:
        brain = Brain(Config())
        brain.store = spy
        now = time.time()
        first = brain._gaze_room_hold("id:Ryan", now - 5.0, now)
        assert first == gp.ROOM_HOLDS, "his room hold was released before it was read"
        brain._gaze_bound("anon:p1", "id:Ryan")
        brain._aside_defer()
        deadline = time.monotonic() + 10.0
        while len(brain._gaze_held) < 3:
            assert time.monotonic() < deadline, "the gaze reads never landed"
            await asyncio.sleep(0.01)
        assert brain._gaze_room_hold("id:Ryan", now - 5.0, now) == gp.ROOM_EXPIRED
        assert spy.reads, "the gaze read nothing: the arm has no subject"
        assert not spy.on_loop, (
            f"{len(spy.on_loop)} gaze read(s) ran on the loop thread: {spy.on_loop}")

        class _Scene:
            _last_row = {"conversation": {"open": True, "speaking": True}}

        brain.social_scene = _Scene()
        before = len(spy.reads)
        assert brain._scene_conversation() == {"open": True, "speaking": True}
        assert len(spy.reads) == before, "the scene's own row was read from the store"
    finally:
        store.close()


# ------------------------------------------------------------------ (5)

@pytest.mark.asyncio
async def test_798b_5_a_look_in_his_reply_resolves_off_the_loop(tmp_path) -> None:
    """BRIEF 798b (5): a `[LOOK:]` in his reply resolved on the loop inside
    the delta's broadcast (`LookAtTap._observe -> look_at_for ->
    perception_views.object_bearing -> _located_objects -> _rows`: median
    148 ms, 1,009 ms live). It now resolves on its own worker thread and
    the answer is counted (or the frame sent) back on the loop."""
    import asyncio
    import time

    from brain.body.look import LookAtTap
    from brain.store import Store

    store = Store.open(tmp_path / "bench-798b-look.db")
    spy = WhereSpy(store)
    try:
        sent: list[Any] = []
        tap = LookAtTap(spy, lambda s, f: sent.append(f))
        tap(SESSION, {"type": "assistant_delta", "run_id": "r1",
                      "text": "There it is [LOOK:cup] on the desk."})
        deadline = time.monotonic() + 10.0
        while tap.unresolved + tap.sent < 1:
            assert time.monotonic() < deadline, "the look was never resolved"
            await asyncio.sleep(0.01)
        assert any("perception_views.py" in s for s in spy.stacks), "no subject"
        held = [s for s in spy.on_loop if "perception_views.py" in s]
        assert not held, f"{len(held)} look read(s) ran on the loop thread: {held}"
    finally:
        store.close()


@pytest.mark.asyncio
async def test_798b_3_the_gateways_rows_are_made_before_it_closes() -> None:
    """BRIEF 798b (3), the land's red under `test-clock-span`: the gateway's
    row moved to the store's writer, and `ModelGateway`'s close did not wait
    for it, so `test_store_ledger_sink_appends_through_the_store_contract`
    read the store before the row was made whenever the writer was slower
    than the test (the clock arms run four at once). The close now waits for
    every row its sink queued; the row is still made off the loop."""
    import time

    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.gateway.ledger import store_ledger_sink, write_row
    from brain.store.read_ahead import _on_loop

    class SlowStore:
        """An append that takes as long as a writer held by a busy box."""

        def __init__(self) -> None:
            self.calls: list[tuple[str, bool]] = []

        def append(self, table: str, value: dict[str, Any], *, writer: str) -> int:
            time.sleep(0.3)
            self.calls.append((table, _on_loop()))
            return len(self.calls)

    class _Row:
        method, tier = "stream_turn", "a"

        def as_dict(self) -> dict[str, Any]:
            return {"method": "stream_turn", "tier": "a"}

    store = SlowStore()
    #: No request is sent (the suite's sockets stay closed): the row is the
    #: one a call writes through `write_row`, and the close is the gateway's.
    tier = TierConfig(base_url="http://127.0.0.1:9", served_model_name="tier-a")
    gw = ModelGateway(GatewayConfig(a=tier, b=tier), ledger=store_ledger_sink(store))
    write_row(gw.ledger, _Row())  # type: ignore[arg-type]
    await gw.aclose()
    assert store.calls == [("ledger", False)], (
        f"the row was not made before the close, or was made on the loop: {store.calls}")
