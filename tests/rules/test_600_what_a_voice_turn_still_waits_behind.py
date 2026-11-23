"""BRIEF 600 (decision 216): what a voice turn still waited behind.

599 left four things running through a reply that shares a GPU, a model or
the loop with it: the perception gist (Tier B, its own process: it held from a
run's PENDING and aborted only at his onset, so a greeting's gist ran on), the
history fold past its prefill (the backstop's exemption from the voice abort),
an inner-life pass's own Tier A drive (aborted at his voice admission, not at a
greeting or a bid), and an embed batch in flight (CPU on a thread; the nightly
findings backfill's batch is the 4.8 s end). Each now gets 598's one mechanism
-- the reply hold (`SpeechHold.reply_coming`) and `abort_deferrable` -- and
nothing else: no timer, counter or cap, and nothing cancelled is spent.

Each test was seen RED on the tree before 600.
"""

from __future__ import annotations

import asyncio
import threading
import time
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from brain.gateway import AmbientAborted, ModelGateway
from brain.scheduler.hold import SpeechHold
from brain.store import Store
from mind.common import append_ledger, epoch

RUN = "r-a-greeting"
#: 599's bench: a Tier B call cancelled mid-prefill frees the GPU in 153.5 ms
#: at the median (bench/599). The order a released engine is held to here.
MID_PREFILL_FLOOR_MS = 153.5


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-600.db") as handle:
        yield handle


def _settle(predicate, timeout: float = 5.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.005)
    return False


async def _until(predicate, timeout: float = 5.0) -> bool:
    end = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < end:
        if predicate():
            return True
        await asyncio.sleep(0.005)
    return False


# ================================================================ the gist


class _Client:
    """`TierBClient`'s seam: `complete` blocks like a socket read until it is
    answered or `abort` shuts it, which raises `GistAborted` as the real one."""

    def __init__(self) -> None:
        from perception import gist as gist_mod

        self.gist = gist_mod
        self.calls = 0
        self.aborts = 0
        self._gate = threading.Event()
        self._aborted = False
        self.lock = threading.Lock()

    def complete(self, _messages):
        with self.lock:
            self.calls += 1
            self._gate.clear()
            self._aborted = False
        self._gate.wait(5.0)
        if self._aborted:
            raise self.gist.GistAborted("the gist call's socket was shut down")
        return ("A desk and a lamp.\nACTIVITY: working\nINTERRUPTIBLE: yes",
                {"prompt_tokens": 306, "completion_tokens": 12}, "stop")

    def answer(self) -> None:
        self._gate.set()

    def abort(self) -> bool:
        self.aborts += 1
        self._aborted = True
        self._gate.set()
        return True

    def describe(self) -> dict[str, Any]:
        return {"url": "http://192.0.2.1:8004", "model": "tier-b"}


class _QuietStore:
    """The store's two legs, every run long over and nothing speaking."""

    def __init__(self) -> None:
        self.appends: list[dict] = []

    def append(self, value, *, writer="x"):
        self.appends.append(value)

    def query(self, _table, where=None, order=None, limit=None):
        return []


class _Faces:
    def __init__(self) -> None:
        self._frame = np.zeros((360, 640, 3), dtype=np.uint8)
        self.last = SimpleNamespace(fresh=True, etag="x", frame_wh=(640, 360))


def _slot():
    from perception.ingest_head import FrameSlot

    return FrameSlot(frame=None, fresh=True, camera="ok", age_s=0.0, dark_s=0.0,
                     frozen_s=0.0, camera_ok=True)


def test_a_gist_under_way_when_a_reply_becomes_certain_is_cancelled_and_runs_after(tmp_path):
    """A greeting's reply becomes certain while a gist call is out, and he has
    not spoken (no onset): the brain's reply hold, published beside the onset
    (`SpeechHold.publish` -> `OnsetWriter.note_reply_hold`), is read by the
    gist's watcher and the call is aborted. It is not spent: while the reply
    is coming no call goes, and the first tick after the reply's last audio
    runs the slot again, on the grid it had. RED before 600: the brain did
    not publish the reply hold, and the gist aborted only at his onset."""
    from brain.speech_onset import OnsetWriter
    from perception.speech_onset import OnsetReader

    from perception import gist as gist_mod

    path = str(tmp_path / "speech-onset.json")
    writer = OnsetWriter(path)
    writer.start()
    hold = SpeechHold()
    hold.publish = writer.note_reply_hold
    client = _Client()
    clock = [0.0]
    stage = gist_mod.GistStage(_Faces(), client=client, clock=lambda: clock[0],
                               store=_QuietStore(), onset=OnsetReader(path),
                               onset_watch_s=0.01)
    try:
        stage(_slot())
        assert _settle(lambda: client.calls == 1), "the slot's call is out"
        grid = stage._next_slot_at
        # `RunEngine._reply_coming`: the greeting's run starts its drive.
        assert hold.reply_coming(RUN)
        assert _settle(lambda: stage.counters.aborted == 1), \
            "the gist ran on through a reply the brain held as certain"
        assert client.aborts == 1 and stage.counters.failed == 0
        # The reply is coming and then spoken: ticks, fresh frames, no call.
        for t in (1.0, 2.0, 3.0):
            clock[0] = t
            stage(_slot())
        time.sleep(0.05)
        assert client.calls == 1, "a gist started while a reply was coming"
        # The reply's last audio (`_lower_reply_hold`'s callback).
        assert hold.reply_over(RUN, "last audio")
        clock[0] = 4.0
        stage(_slot())
        assert _settle(lambda: client.calls == 2), \
            "the aborted slot was not run again after the reply's last audio"
        client.answer()
        assert _settle(lambda: stage.counters.ok == 1)
        assert stage._next_slot_at == grid, "the rerun moved the 60 s grid"
    finally:
        client.answer()
        stage.close()


# ======================================================== the history fold


@pytest.mark.asyncio
async def test_a_fold_under_way_is_cancelled_and_the_next_turns_history_is_whole(
        store, monkeypatch):
    """The backstop fold is past its prefill (its first token is in) when a
    reply becomes certain: the voice admission's abort exempts it, as task 18
    ruled, but the reply hold's `abort_deferrable` takes it. The region is
    untouched -- the next turn's history carries every turn -- nothing is
    counted a failure or backed off, and the fold is due again and lands
    after the reply. RED before 600: the fold was in no deferrable scope, so
    `abort_deferrable` reached nothing and it ran on (3.0 to 11.1 s into five
    of his replies on gx10-1 since 11-09)."""
    import httpx

    from tests.rules.test_ambient_abort import _AlwaysAborts, _GatedStream, _mock_gateway
    from tests.rules.test_history import SESSION, _per_turn_brain, _SummaryGateway, say

    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2,
                            history_fold_backstop_blocks=0)
    brain._history_loop = asyncio.get_running_loop()
    hold = SpeechHold()
    brain.scheduler = SimpleNamespace(speech_hold=hold)
    brain.gateway = _AlwaysAborts()
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)
    region = brain.assembler.histories[SESSION]
    assert region.at_backstop and region.summaries == 0
    if brain._summary_retry is not None:
        brain._summary_retry.cancel()
        brain._summary_retry = None
    region.summary_retry_at = 0.0

    first, done = asyncio.Event(), asyncio.Event()
    gw = _mock_gateway(lambda _r: httpx.Response(
        200, stream=_GatedStream(first, done), headers={"content-type": "text/event-stream"}))
    gw.ambient_hold = hold
    brain.gateway = gw
    try:
        fold = asyncio.ensure_future(brain.summarise_history(SESSION))
        assert await _until(lambda: bool(gw.ambient_in_flight()))
        first.set()
        assert await _until(lambda: gw.ambient_in_flight()[0]["past_prefill"])
        assert gw.ambient_in_flight()[0]["exempt"], "the backstop fold, past its prefill"
        # His voice admission: exempt, as before.
        assert gw.abort_ambient(reason="voice:reachy") == []
        # The reply becomes certain (`RunEngine._reply_coming`).
        assert hold.reply_coming(RUN)
        assert gw.abort_deferrable(reason=f"reply coming ({RUN})") == ["history_summary"], \
            "the fold ran on past its prefill through the reply"
        result = await asyncio.wait_for(fold, 5.0)
    finally:
        first.set()
        done.set()
        await gw.aclose()
    assert result["aborted"] is True and result["deferred"] is True
    assert "error" not in result
    assert region.summaries == 0 and region.summary == ""
    assert region.summary_failures == 0 and region.summary_backoff_s == 0.0
    assert not region.summary_in_flight
    system = brain.assembler.build("x", session_id=SESSION).messages[0]["content"]
    for n in range(1, 4):
        assert f"question {n}" in system and f"answer {n}" in system, \
            "the next turn's history lost a turn to the aborted fold"
    # Due again, and not while the reply is coming.
    region.summary_retry_at = 0.0
    brain.gateway = _SummaryGateway()
    held = await brain.summarise_history(SESSION)
    assert held["deferred"] is True and not brain.gateway.completions
    hold.reply_over(RUN, "last audio")
    region.summary_retry_at = 0.0  # the held deferral's own retry, come due
    landed = await brain.summarise_history(SESSION)
    assert landed["ok"] is True and region.summaries == 1


# ========================================== an inner-life pass's Tier A drive


class _PassEngine:
    """`RunEngine.submit`'s shape: a run's drive is a task spawned at submit
    (so it carries the submitter's context, as the engine's does), which
    streams its reply from the real gateway at the pass's wire priority and
    writes its `runs` and `turns` rows."""

    def __init__(self, store, gw) -> None:
        self.store = store
        self.gw = gw
        self.submitted: list[str] = []
        self.tasks: list[asyncio.Task] = []

    async def submit(self, turn):
        run_id = f"r-pass-{len(self.submitted) + 1}"
        self.submitted.append(run_id)
        self.tasks.append(asyncio.get_running_loop().create_task(self._drive(run_id)))
        return run_id, "run_now"

    def _run_row(self, run_id: str, state: str) -> None:
        self.store.append("runs", {"run_id": run_id, "session_id": "reachy-iv",
                                   "state": state}, writer="test")

    async def _drive(self, run_id: str) -> None:
        from brain.gateway import AMBIENT_PRIORITY, TurnRequest

        self._run_row(run_id, "PENDING")
        parts: list[str] = []
        try:
            async for delta in self.gw.stream_turn(TurnRequest(
                    tier="a", priority=AMBIENT_PRIORITY, deadline_s=30.0,
                    messages=[{"role": "user", "content": "[private] think"}],
                    max_tokens=64, tags={"consumer": "turn", "run_id": run_id,
                                         "session": "reachy-iv"})):
                if getattr(delta, "kind", "") == "text":
                    parts.append(delta.text or "")
        except AmbientAborted:
            self._run_row(run_id, "ERROR")
            return
        self.store.append("turns", {"session_id": "reachy-iv", "role": "assistant",
                                    "text": "".join(parts), "run_id": run_id},
                          writer="test")
        self._run_row(run_id, "FINAL")


def _pass_rows(store) -> list[dict]:
    from brain.mind_loop import inner_life

    rows = store.query("ledger", where={"source": inner_life.LEDGER_SOURCE}, order="id")
    return [r for r in rows if (r.get("json") or {}).get("event") == inner_life.LEDGER_EVENT]


@pytest.mark.asyncio
async def test_an_inner_life_pass_under_way_is_cancelled_applies_nothing_and_runs_after(
        store):
    """A quiet pass (not a mull's: the tick's own kind) is streaming on Tier A
    at its wire priority when a greeting's reply becomes certain: its drive is
    aborted, nothing it said is applied, discharged or written, and it is
    submitted again after the reply's last audio. RED before 600: the pass's
    drive was in no deferrable scope, so it ran on through the greeting (5.4
    to 106.8 s at five greetings and bids on gx10-1 since 11-09)."""
    import httpx
    from brain.mind_loop import inner_life

    from tests.rules.test_ambient_abort import _mock_gateway

    append_ledger(store, "route", {"event": "bench.600.seed"}, writer="test")
    now = float(epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"]))
    hold = SpeechHold()
    gates: list[asyncio.Event] = []

    class _Stream(httpx.AsyncByteStream):
        def __init__(self, gate: asyncio.Event) -> None:
            self.gate = gate

        async def __aiter__(self):
            await self.gate.wait()
            body = '{"choices": [{"index": 0, "delta": {"content": "Nothing to add."}}]}'
            yield f"data: {body}\n\n".encode()
            yield b"data: [DONE]\n\n"

    def handler(_request):
        gate = asyncio.Event()
        gates.append(gate)
        return httpx.Response(200, stream=_Stream(gate),
                              headers={"content-type": "text/event-stream"})

    gw = _mock_gateway(handler)
    gw.ambient_hold = hold
    engine = _PassEngine(store, gw)
    mind = SimpleNamespace(store=store, now=lambda: now, gateway=gw, _hold=hold,
                           engine=engine, asleep=lambda: False,
                           config=SimpleNamespace(session_id="bench-600", eyes=False,
                                                  tz="UTC"))
    faculty = inner_life.InnerLife(mind)
    try:
        task = asyncio.ensure_future(faculty._pass(inner_life.quiet_trigger(0.9), now=now))
        assert await _until(lambda: len(gates) == 1 and bool(gw.ambient_in_flight()))
        # The greeting's run starts its drive (`RunEngine._reply_coming`).
        assert hold.reply_coming(RUN)
        assert gw.abort_deferrable(reason=f"reply coming ({RUN})"), \
            "the pass's Tier A drive ran on through the greeting"
        assert await _until(lambda: engine.tasks[0].done())
        await asyncio.sleep(0.5)
        assert not task.done(), "the aborted pass was taken as a pass"
        assert engine.submitted == ["r-pass-1"], "a pass was submitted while a reply was coming"
        assert _pass_rows(store) == [], "the aborted pass wrote its row"
        # The reply's last audio: the pass goes again, and this time it ends.
        hold.reply_over(RUN, "last audio")
        assert await _until(lambda: len(gates) == 2)
        gates[1].set()
        got = await asyncio.wait_for(task, 10.0)
    finally:
        for gate in gates:
            gate.set()
        await gw.aclose()
    assert engine.submitted == ["r-pass-1", "r-pass-2"]
    assert got["run_id"] == "r-pass-2" and got["state"] == "FINAL"
    assert len(_pass_rows(store)) == 1, "one pass, one row"


# ================================================== a long embed batch in flight


class _SlowEmbedder:
    """bge-small's interface, `per_text_s` of CPU a text, and a record of
    when it was busy: the engine a turn's own recall embed shares."""

    def __init__(self, per_text_s: float) -> None:
        self.per_text_s = per_text_s
        self.lock = threading.Lock()
        self.busy = 0
        self.idle_at = 0.0
        self.texts = 0

    @property
    def dim(self) -> int:
        return 384

    def encode(self, texts, *, query: bool = False):
        with self.lock:
            self.busy += 1
        try:
            out = []
            for _text in texts:
                time.sleep(self.per_text_s)
                with self.lock:
                    self.texts += 1
                out.append([1.0] + [0.0] * 383)
            return out
        finally:
            with self.lock:
                self.busy -= 1
                self.idle_at = time.monotonic()

    def count_tokens(self) -> int:
        return 0


@pytest.mark.asyncio
async def test_a_long_embed_batch_under_way_releases_its_engine_at_the_hold_and_loses_no_row(
        store, monkeypatch):
    """The nightly findings backfill's batch (64 texts, the 4.8 s end of 599's
    figures) is on the embedder when a reply becomes certain: it lets the
    embedder go within the mid-prefill floor's order (153.5 ms), makes no
    vector while the reply is coming, and after the last audio the rest of
    the batch is made: every row gets its vector, once. RED before 600: one
    `encode` of the whole batch, uncancellable, held the embedder seconds
    past the hold."""
    from brain.context import findings
    from brain.gateway import GatewayConfig, TierConfig

    hold = SpeechHold()
    embedder = _SlowEmbedder(per_text_s=0.05)
    gw = ModelGateway(GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="b")),
        embedder=embedder)
    gw.ambient_hold = hold
    ids = list(range(1, findings.EMBED_BATCH + 1))
    written: list[int] = []
    monkeypatch.setattr(findings, "available", lambda _s: True)
    monkeypatch.setattr(findings, "_rows_to_embed",
                        lambda _s, want: [(i, f"finding {i}") for i in want])

    def write(_s, batch, vectors):
        assert len(batch) == len(vectors)
        written.extend(i for i, _ in batch)
        return len(batch)

    monkeypatch.setattr(findings, "_write_vectors", write)
    try:
        task = asyncio.ensure_future(findings.embed_rows(
            store, gw, ids, consumer=findings.CONSUMER_BACKFILL,
            priority=findings.PRIORITY_BACKFILL))
        assert await _until(lambda: embedder.texts >= 4)
        assert hold.reply_coming(RUN)
        at = time.monotonic()
        gw.abort_deferrable(reason=f"reply coming ({RUN})")
        assert await _until(lambda: embedder.busy == 0, timeout=10.0)
        released_ms = (embedder.idle_at - at) * 1000.0
        assert released_ms <= MID_PREFILL_FLOOR_MS, (
            f"the batch held the embedder {released_ms:.0f} ms past the hold")
        made = embedder.texts
        assert made < len(ids), "the batch was not split"
        await asyncio.sleep(0.3)
        assert embedder.texts == made, "a vector was made while a reply was coming"
        assert not task.done()
        hold.reply_over(RUN, "last audio")
        assert await asyncio.wait_for(task, 10.0) == len(ids)
    finally:
        await gw.aclose()
    assert sorted(written) == ids, "a row lost its vector, or got two"
    assert embedder.texts == len(ids)


# ======================================================== the brain's loop


@pytest.mark.asyncio
async def test_the_subconscious_reads_his_turns_off_the_brains_loop(store, monkeypatch):
    """The one loop hold found inside a reply on code current to 599 (gx10-1's
    `loop_watch`, 2026-11-23 02:19:57Z, 269 ms): the subconscious pass read
    and folded his half-hour of turns (`exchange`) on the event loop. It runs
    on a worker thread now. RED before 600."""
    from brain.mind_loop import subconscious

    from tests.rules.test_599_a_voice_turn_cancels_everything_else_that_can_delay_it import (
        _settle as settle_599,
    )
    from tests.rules.test_599_a_voice_turn_cancels_everything_else_that_can_delay_it import (
        _subconscious,
    )

    loop_thread = threading.get_ident()
    threads: list[int] = []
    real = subconscious.exchange

    def exchange(*a, **kw):
        threads.append(threading.get_ident())
        return real(*a, **kw)

    monkeypatch.setattr(subconscious, "exchange", exchange)
    fac, wire = _subconscious(store, SpeechHold())
    await fac.run()
    await settle_599(wire, fac._task, asked=1)
    assert threads, "the pass never read the exchange"
    assert loop_thread not in threads, "his turns were read on the brain's loop"


# ================================================ SEV, the gist's neighbour


def test_a_sev_describe_under_way_when_a_reply_becomes_certain_is_aborted(tmp_path):
    """SEV's clip describe (Tier A, the reply's engine) is out when a
    greeting's reply becomes certain: the brain's published reply hold ends
    it exactly as his onset does, and the clip is dropped (Ryan's event-loss
    rule; SEV's next clip is its own due state). RED before 600: SEV aborted
    only at his onset."""
    from brain.speech_onset import OnsetWriter

    from tests.rules import test_sev_speech_onset as sev_t

    if not sev_t.HAVE_CV2:
        pytest.skip("perception's overlay: cv2")
    from perception.sev import DROP_ABORTED, TierAClient

    path = str(tmp_path / "speech-onset.json")
    writer = OnsetWriter(path)
    hold = SpeechHold()
    hold.publish = writer.note_reply_hold
    engine = sev_t._Engine(hold_s=5.0)
    client = TierAClient(url=engine.url, model="test")
    stage = sev_t.onset_stage(tmp_path, path, client=client, store=sev_t._Store(),
                              start=True)
    try:
        writer.start()
        with stage._lock:
            stage._pending = sev_t.a_job()
        stage._event.set()
        sev_t.wait_until(engine.received.is_set, what="the POST to reach the engine")
        assert hold.reply_coming(RUN)
        assert _settle(lambda: stage.counters.aborted == 1), \
            "the describe ran on through a reply the brain held as certain"
        assert client.aborts == 1
        assert stage.counters.by_drop.get(DROP_ABORTED, 0) == 1
        assert stage.counters.calls_failed == 0
    finally:
        stage.close()
        engine.close()


# ============ planning's ruling 1: an aborted pass writes nothing, ends held


@pytest.mark.asyncio
async def test_a_pass_a_reply_took_writes_nothing_and_ends_held_not_error(store):
    """The real run engine drives the pass over the real gateway. A greeting's
    reply becomes certain while the pass streams: that run ends ABORTED
    `held_for_reply` (never ERROR) and writes no observation row, no reply row
    and no `run_aborted` row. The pass submitted again after the reply writes
    its observation once. RED before the ruling: the aborted run ended ERROR
    and its observation row had been written at its drive's start."""
    import httpx
    from brain.mind_loop import inner_life
    from brain.turn import ManualClock
    from brain.turn import engine as engine_mod

    from tests.rules.test_ambient_abort import _mock_gateway
    from tests.rules.test_tool_loop import make_engine

    append_ledger(store, "route", {"event": "bench.600.seed"}, writer="test")
    now = float(epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"]))
    hold = SpeechHold()
    gates: list[asyncio.Event] = []

    class _Stream(httpx.AsyncByteStream):
        def __init__(self, gate: asyncio.Event) -> None:
            self.gate = gate

        async def __aiter__(self):
            await self.gate.wait()
            body = '{"choices": [{"index": 0, "delta": {"content": "Nothing to add."}}]}'
            yield f"data: {body}\n\n".encode()
            yield b"data: [DONE]\n\n"

    def handler(_request):
        gate = asyncio.Event()
        gates.append(gate)
        return httpx.Response(200, stream=_Stream(gate),
                              headers={"content-type": "text/event-stream"})

    gw = _mock_gateway(handler)
    gw.ambient_hold = hold
    engine, _sink = make_engine(store, gw, ManualClock(1_000.0))
    mind = SimpleNamespace(store=store, now=lambda: now, gateway=gw, _hold=hold,
                           engine=engine, asleep=lambda: False,
                           config=SimpleNamespace(session_id="bench-600", eyes=False,
                                                  tz="UTC"))
    faculty = inner_life.InnerLife(mind)
    try:
        task = asyncio.ensure_future(faculty._pass(inner_life.quiet_trigger(0.9), now=now))
        assert await _until(lambda: len(gates) == 1 and bool(gw.ambient_in_flight()))
        first = gw.ambient_in_flight()[0]
        assert hold.reply_coming(RUN)
        assert gw.abort_deferrable(reason=f"reply coming ({RUN})")
        runs = lambda: store.query("runs", order="id")  # noqa: E731
        assert await _until(lambda: any(r["state"] == "ABORTED" or r["state"] == "ERROR"
                                        for r in runs()))
        held = [r for r in runs() if r["state"] in ("ABORTED", "ERROR")]
        assert [r["state"] for r in held] == ["ABORTED"], "the held pass ended ERROR"
        aborted_id = held[0]["run_id"]
        assert store.query("turns", where={"run_id": aborted_id}) == [], \
            "the pass a reply took wrote a turn"
        aborted_rows = [r for r in store.query("ledger", order="id")
                        if (r.get("json") or {}).get("run_id") == aborted_id
                        and "abort" in str((r.get("json") or {}).get("event") or "")]
        assert aborted_rows == [], "the held pass wrote a run_aborted row"
        assert not task.done()
        hold.reply_over(RUN, "last audio")
        assert await _until(lambda: len(gates) == 2)
        gates[1].set()
        got = await asyncio.wait_for(task, 10.0)
        await asyncio.wait_for(engine.settle(), 5.0)
    finally:
        for gate in gates:
            gate.set()
        await gw.aclose()
    assert first["consumer"] == "turn"
    assert got["state"] == "FINAL" and got["run_id"] != aborted_id
    users = store.query("turns", where={"role": "user"}, order="id")
    assert len(users) == 1 and users[0]["run_id"] == got["run_id"], \
        "the observation is written once, by the run that completed"
    assert getattr(engine_mod, "HELD_FOR_REPLY_REASON", None) == "held_for_reply"


# ===================== planning's ruling 2(ii): the fold at the hard edge


@pytest.mark.asyncio
async def test_a_fold_at_the_contexts_hard_edge_is_the_one_a_reply_waits_for(
        store, monkeypatch):
    """The session's last request plus the reply cap reaches Tier A's
    `max_model_len`: without the fold its next turn fails at the engine. So
    the fold starts though a reply is coming, at the turn's priority, outside
    every scope: neither the reply hold's abort nor his voice admission takes
    it, and the session's next run waits for it (`await_history`) until it
    lands. Below the edge the same fold defers (the control). RED before:
    every fold deferred while a reply was coming."""
    import httpx

    from tests.rules.test_ambient_abort import _AlwaysAborts, _GatedStream, _mock_gateway
    from tests.rules.test_history import SESSION, _per_turn_brain, say

    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2,
                            history_fold_backstop_blocks=0)
    brain._history_loop = asyncio.get_running_loop()
    hold = SpeechHold()
    brain.scheduler = SimpleNamespace(speech_hold=hold)
    brain.gateway = _AlwaysAborts()
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)
    region = brain.assembler.histories[SESSION]
    if brain._summary_retry is not None:
        brain._summary_retry.cancel()
        brain._summary_retry = None
    brain._tier_a_max_model_len = 131_072
    brain.engine = SimpleNamespace(last_prompt_tokens={SESSION: 100_000}, max_tokens=1_024)
    assert hold.reply_coming(RUN)
    region.summary_retry_at = 0.0
    below = await brain.summarise_history(SESSION)
    assert below["deferred"] is True, "below the edge the fold waits out the reply"

    brain.engine.last_prompt_tokens[SESSION] = 130_500
    region.summary_retry_at = 0.0
    first, done = asyncio.Event(), asyncio.Event()
    seen: list[dict] = []

    def handler(request):
        seen.append(__import__("json").loads(request.content))
        return httpx.Response(200, stream=_GatedStream(first, done),
                              headers={"content-type": "text/event-stream"})

    gw = _mock_gateway(handler)
    gw.ambient_hold = hold
    brain.gateway = gw
    try:
        fold = asyncio.ensure_future(brain.summarise_history(SESSION))
        assert await _until(lambda: bool(seen)), "the fold at the hard edge did not start"
        assert seen[0].get("priority", 0) == 0, "not at the turn's priority"
        assert gw.abort_deferrable(reason=f"reply coming ({RUN})") == []
        assert gw.abort_ambient(reason="voice:reachy") == []
        waiter = asyncio.ensure_future(brain.await_history(SESSION))
        await asyncio.sleep(0.05)
        assert not waiter.done(), "the next run did not wait for the fold at the edge"
        first.set()
        done.set()
        result = await asyncio.wait_for(fold, 5.0)
        await asyncio.wait_for(waiter, 5.0)
    finally:
        first.set()
        done.set()
        await gw.aclose()
    assert result.get("hard_edge") is True and result["ok"] is True
    assert region.summaries == 1
    await asyncio.wait_for(brain.await_history(SESSION), 1.0)
