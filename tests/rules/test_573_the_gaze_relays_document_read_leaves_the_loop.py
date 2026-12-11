"""BRIEF 573: the gaze relay's document read leaves the loop.

The 11-21 08:45Z window's brain.log carries 38 `loop_watch` WARNINGs, the
event loop held 200 to 303 ms. Five were in the gaze relay's document read
(`pathlib.read_bytes <- read_document <- _poll_document <- poll <- run`),
five in the store socket's calls (`Store.get <- _dispatch <- _serve`), two in
the body telemetry's pose row (`Store.set <- _set <- pose <- dispatch`). Each
is now made on a worker thread of its own (`read_ahead.own_thread`) through
557's guard (`read_ahead.off_the_loop`): on the loop it raises under test.

A read double that sleeps 300 ms stands for the stall: with it, the REAL
loop watch (`LoopLagWatch`, at its live threshold) sees no hold while the
relay goes on acting on the last document it holds. ALSO, the card pass's
count: a page a later pass (570) writes again is one page written.
"""

from __future__ import annotations

import asyncio
import json
import logging
import pathlib
import threading
import time
from dataclasses import replace
from typing import Any

import pytest
from brain.body import BodyTelemetry, v2
from brain.body.gaze_relay import DEFAULT_TARGET_TTL_MS, GazeRelay
from brain.body.hub import Hub
from brain.loop_watch import LOOP_LAG_MS, LoopLagWatch
from brain.row_keys import BODY_POSE_STATE_KEY
from brain.store import Store, StoreClient, StoreServer
from brain.store import read_ahead as ra
from mind.nightly import DONE, Digest, Faculty, NightlyPool

from mind import page_cards, pages
from tests.rules import pages_harness as H

SESSION = "reachy"
#: The double's hold: the live stalls were 200 to 303 ms.
SLOW_S = 0.3
#: How long each loop test runs the watched loop.
RUN_S = 1.2


@pytest.fixture()
def loop_reads():
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


def _watch() -> LoopLagWatch:
    watch = LoopLagWatch(threshold_ms=LOOP_LAG_MS)
    assert watch.start()
    return watch


# ------------------------------------------------------------ the gaze relay


def _doc(seq: int, ts: float, yaw: float) -> bytes:
    frame = v2.build_gaze_target(yaw_deg=yaw, pitch_deg=0.0, frame_ts=v2.iso_ms(),
                                 ttl_ms=DEFAULT_TARGET_TTL_MS, ts=v2.iso_ms(), track_id=7)
    return json.dumps({"ts": ts, "seq": seq, "frames": [{"seq": seq, "frame": frame}]}
                      ).encode("utf-8")


#: BRIEF 943 (f): THE HELD-LOOP PROBE. A read in flight off the loop waits
#: until the loop has made `PROBE_POLLS` polls on the document it holds,
#: however slowly a loaded runner turns the loop (no deadline: the test's end
#: releases a read still waiting, and that read is not counted). A read made
#: ON the loop's thread holds the loop for as long as it takes and can never
#: see a poll: it is said at once as 0 polls. Nothing is timed.
PROBE_POLLS = 2


class SlowPath:
    """The relay's document path, whose every read after the first is held
    in flight by the probe. Says which thread each read ran on, which
    document it returned, and how many polls the loop made while it was in
    flight (`polls_seen`)."""

    def __init__(self, path: pathlib.Path, relay: GazeRelay, loop_thread: int) -> None:
        self.path = path
        self.relay = relay
        self.loop_thread = loop_thread
        self.reads: list[tuple[int, int]] = []   # (thread ident, seq)
        self.polls_seen: list[int] = []
        self.released = threading.Event()

    def read_bytes(self) -> bytes:
        if self.reads and threading.get_ident() == self.loop_thread:
            self.polls_seen.append(0)
        elif self.reads:
            began = self.relay.counters.polls
            while (self.relay.counters.polls - began < PROBE_POLLS
                   and not self.released.is_set()):
                self.released.wait(0.005)
            if self.relay.counters.polls - began >= PROBE_POLLS:
                self.polls_seen.append(self.relay.counters.polls - began)
        raw = self.path.read_bytes()
        self.reads.append((threading.get_ident(), json.loads(raw)["seq"]))
        return raw

    def __str__(self) -> str:
        return str(self.path)


#: BRIEF 943 (f): a loaded runner, made in-process. Each busy thread sorts a
#: shuffled list, which holds the GIL for the whole sort (no bytecode runs in
#: `list.sort` over ints, so the interpreter never offers the GIL), so the
#: loop thread waits on them as it waits on a gate's other shards.
#: The sort is grown until one holds the GIL at least `LOAD_HOLD_S`, longer
#: than the loop watch's threshold, so the load is the same on any CPU.
LOAD_THREADS = 1
LOAD_ITEMS = 500_000
LOAD_HOLD_S = 0.25
#: Reads the probe must see through, and the bound on documents written.
PROBES = 3
MAX_WRITES = 600


@pytest.fixture(params=["idle", "loaded"])
def runner_load(request):
    if request.param == "idle":
        yield request.param
        return
    import random

    stop = threading.Event()
    size = LOAD_ITEMS
    while True:
        items = list(range(size))
        random.Random(943).shuffle(items)
        t0 = time.perf_counter()
        sorted(items)
        if time.perf_counter() - t0 >= LOAD_HOLD_S or size >= 16 * LOAD_ITEMS:
            break
        size *= 2

    def busy() -> None:
        while not stop.is_set():
            sorted(items)

    threads = [threading.Thread(target=busy, daemon=True, name=f"load-{n}")
               for n in range(LOAD_THREADS)]
    for t in threads:
        t.start()
    try:
        yield request.param
    finally:
        stop.set()
        for t in threads:
            t.join(timeout=10)


@pytest.mark.asyncio
async def test_a_300_ms_read_leaves_the_loop_unheld_and_gaze_follows_the_held_document(
        tmp_path, loop_reads, runner_load) -> None:
    """Every read but the first is held in flight by the probe (a slow read,
    as the live 200-300 ms stalls were). The relay polls at its period on the
    last document it holds -- the probe sees `PROBE_POLLS` polls during EVERY
    read, whatever the runner's load -- pushes each new document's frame
    once, in order. BRIEF 943 (f): run idle and under a loaded runner (busy
    threads holding the GIL); the old assertion, the live loop watch's
    wall-clock lag under 200 ms, was red under load with the relay unchanged.
    MUTATION: read the file in `poll` again (`read_document(now=at)` without
    `raw=self._held`, with `off_the_loop` bypassed) and the probe sees 0
    polls in a read."""
    path = tmp_path / "gaze.json"
    at = time.time()
    path.write_bytes(_doc(1, at, 1.0))
    hub = Hub()
    hub.register(SESSION, "robot")
    relay = GazeRelay(hub, session_id=SESSION, path=path, poll_period_s=0.05,
                      clock=lambda: at)
    slow = SlowPath(path, relay, threading.get_ident())
    relay.path = slow                                    # type: ignore[assignment]
    watch = _watch()
    relay.start()
    #: Not a time: documents are written until `PROBES` reads have been seen
    #: through (at least `int(RUN_S / 0.1)` idle, fewer under load, where
    #: each loop turn waits on the GIL); `MAX_WRITES` bounds a broken relay.
    least = int(RUN_S / 0.1) if runner_load == "idle" else 2
    seq = 1
    try:
        while seq < MAX_WRITES and (seq <= least or len(slow.polls_seen) < PROBES):
            seq += 1
            await asyncio.sleep(0.1)
            #: Whole, by rename, as perception writes it: under load a read
            #: between `write_bytes`' truncate and its write was a torn file.
            fresh = tmp_path / "gaze.json.tmp"
            fresh.write_bytes(_doc(seq, at, float(seq)))
            fresh.replace(path)
    finally:
        await relay.stop()
        watch.stop()
        slow.released.set()

    #: The load is real: under it the wall-clock watch (the assertion this
    #: test made before 943) sees holds the relay did not make.
    if runner_load == "loaded":
        assert watch.stalls > 0, watch.snapshot()
    loop_thread = threading.get_ident()
    assert slow.reads and all(t != loop_thread for t, _ in slow.reads), slow.reads
    #: The tick acted on the held value while EVERY read was in flight.
    assert len(slow.polls_seen) >= PROBES and min(slow.polls_seen) >= PROBE_POLLS, \
        slow.polls_seen
    #: Gaze followed: each document read came out once, the newest last.
    seqs = sorted({s for _, s in slow.reads})
    assert relay.counters.pushed >= 2
    assert relay.cursor in seqs and relay.cursor >= seqs[-2], (relay.cursor, seqs)
    assert relay.counters.pushed == len([s for s in seqs if s <= relay.cursor])
    assert loop_reads == []


@pytest.mark.asyncio
async def test_the_guard_raises_on_a_read_of_the_document_on_the_loop(tmp_path,
                                                                     loop_reads) -> None:
    """557's guard: a relay that reads its document ON the loop (nothing
    held) raises `ReadOnTheLoop` under test and is recorded; a poll, which
    never raises, still leaves the record `tests/conftest.py` fails a test on.
    MUTATION: `raw = self._read_raw()` in `read_document` and nothing raises."""
    path = tmp_path / "gaze.json"
    path.write_bytes(_doc(1, time.time(), 1.0))
    relay = GazeRelay(Hub(), session_id=SESSION, path=path)
    with pytest.raises(ra.ReadOnTheLoop):
        relay.read_document(now=time.time())
    relay.poll()
    assert len(loop_reads) == 2 and all("gaze_relay.py" in r for r in loop_reads), loop_reads
    assert relay.counters.pushed == 0
    #: Off the loop (a script, a test's own thread) it is a plain read.
    loop_reads.clear()
    await asyncio.to_thread(relay.poll)
    assert relay.counters.pushed == 1 and loop_reads == []


@pytest.mark.asyncio
async def test_live_the_guard_says_the_relays_site_once_and_reads(tmp_path, monkeypatch,
                                                                  caplog) -> None:
    """Live (`STRICT` False) the same read is said ONCE for its site, and the
    relay still relays."""
    monkeypatch.setattr(ra, "STRICT", False)
    monkeypatch.setattr(ra, "_SAID_SITES", set())
    path = tmp_path / "gaze.json"
    path.write_bytes(_doc(1, time.time(), 1.0))
    relay = GazeRelay(Hub(), session_id=SESSION, path=path)
    with caplog.at_level(logging.WARNING, logger=ra.__name__):
        relay.poll()
        relay.poll()
    said = [r for r in caplog.records if "waited on from the loop" in r.getMessage()]
    assert len(said) == 1 and "_read_raw" in said[0].getMessage()
    assert relay.counters.polls == 2 and relay.counters.pushed == 1


# ------------------------------------------------------------ the store socket


class SlowStore:
    """A real store whose `get` and `set` sleep `SLOW_S` first, and say which
    thread they ran on."""

    def __init__(self, store: Store) -> None:
        self._store = store
        self.threads: list[int] = []

    def get(self, *args: Any, **kwargs: Any) -> Any:
        self.threads.append(threading.get_ident())
        time.sleep(SLOW_S)
        return self._store.get(*args, **kwargs)

    def set(self, *args: Any, **kwargs: Any) -> Any:
        self.threads.append(threading.get_ident())
        time.sleep(SLOW_S)
        return self._store.set(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)


@pytest.mark.asyncio
async def test_a_slow_store_behind_the_socket_does_not_hold_the_loop(tmp_path,
                                                                    loop_reads) -> None:
    """Three `get`s across the socket, each 300 ms in the store: answered in
    order, made off the loop, and the watch sees no hold. MUTATION:
    `reply = self._dispatch_now(line)` in `_serve` and the watch holds it."""
    with Store.open(tmp_path / "s.db") as store:
        store.set("state", "k", {"json": {"v": 1}}, writer="test")
        slow = SlowStore(store)
        watch = _watch()
        try:
            async with StoreServer(slow, tmp_path / "s.sock", acl=None), \
                    StoreClient(tmp_path / "s.sock") as client:
                got = [await client.get("state", "k") for _ in range(3)]
        finally:
            watch.stop()
    assert [g["json"] for g in got] == [{"v": 1}] * 3
    assert slow.threads and threading.get_ident() not in slow.threads
    assert watch.stalls == 0, watch.snapshot()
    assert loop_reads == []


@pytest.mark.asyncio
async def test_the_guard_raises_on_a_socket_call_made_on_the_loop(tmp_path,
                                                                 loop_reads) -> None:
    """`StoreServer._dispatch` on the loop is 557's fault: raised under test.
    MUTATION: drop `off_the_loop` from `_dispatch` and it is answered here."""
    with Store.open(tmp_path / "s.db") as store:
        server = StoreServer(store, tmp_path / "s.sock", acl=None)
        line = json.dumps({"id": 1, "method": "get",
                           "args": {"table": "state", "key": "k"}}).encode()
        with pytest.raises(ra.ReadOnTheLoop):
            server._dispatch(line)
        assert len(loop_reads) == 1
        loop_reads.clear()
        assert (await asyncio.to_thread(server._dispatch, line))["ok"] is True


# ------------------------------------------------------------ the pose row


def _pose(yaw: float) -> dict[str, Any]:
    return {"type": "pose", "ts": v2.iso_ms(), "yaw_deg": yaw, "pitch_deg": 0.0,
            "moving": False}


@pytest.mark.asyncio
async def test_a_slow_pose_write_does_not_hold_the_loop_and_the_last_pose_lands(
        tmp_path, loop_reads) -> None:
    """Ten pose frames while each store `set` takes 300 ms: the frames return
    at once, the writes are made on the telemetry's own thread, a pose
    overwritten while its write waited is not written at all, and the row is
    the LAST pose. MUTATION: make `_write` call `_write_now` on the loop and
    the watch holds it 300 ms a frame."""
    with Store.open(tmp_path / "t.db") as store:
        slow = SlowStore(store)
        sink = BodyTelemetry(slow)
        watch = _watch()
        try:
            for i in range(10):
                await _dispatch_raw(sink, _pose(float(i)))
                await asyncio.sleep(0.02)
            assert await asyncio.to_thread(sink.flush)
        finally:
            watch.stop()
        row = store.get("state", BODY_POSE_STATE_KEY)["json"]
    assert watch.stalls == 0, watch.snapshot()
    assert threading.get_ident() not in slow.threads
    assert row["yaw_deg"] == 9.0, row
    assert sink.writes_coalesced > 0 and len(slow.threads) < 10, (sink.writes_coalesced,
                                                                  len(slow.threads))
    assert sink.errors == 0 and loop_reads == []


async def _dispatch_raw(sink: BodyTelemetry, frame: dict[str, Any]) -> None:
    """The real `dispatch`, WITHOUT the harness's flush: the frame returns
    while its write is still waiting."""
    from brain.body import dispatch as real

    await real(None, SESSION, frame, telemetry=sink)


@pytest.mark.asyncio
async def test_the_guard_raises_on_a_telemetry_write_made_on_the_loop(tmp_path,
                                                                     loop_reads) -> None:
    """The write itself goes through 557's guard: made ON the loop it raises
    under test (recorded, and counted as a failed write, never raised into the
    frame). MUTATION: call `write()` bare in `_write_now`."""
    with Store.open(tmp_path / "t.db") as store:
        sink = BodyTelemetry(store)
        sink._write_now(lambda: store.set("state", "x", {"json": {}}, writer="t"), "x")
        assert sink.errors == 1 and len(loop_reads) == 1
        loop_reads.clear()


# ------------------------------------------------------------ the card count


#: Twenty-six pages, one fact each: twenty-six cards due.
NAMES = ("Allison", "Bertram", "Cordelia", "Desmond", "Eloise", "Fitzgerald", "Gwendolyn",
         "Horatio", "Imogen", "Jasper", "Katarina", "Leopold", "Marguerite", "Nathaniel",
         "Ophelia", "Percival", "Quentin", "Rosalind", "Sebastian", "Theodora", "Ulysses",
         "Valentina", "Winifred", "Xavier", "Yolanda", "Zebedee")
CALL_S = 49.0
#: Pages written in the first pass and due again in the second (a fact filed
#: under them mid-night), so the second pass writes them again.
AGAIN = 6


class Clock:
    def __init__(self, wall: float) -> None:
        self.mono = 1000.0
        self.at = wall

    def wall(self) -> float:
        return self.at


class Timed(H.Gateway):
    def __init__(self, clock: Clock) -> None:
        super().__init__()
        self.clock = clock

    def complete_json(self, messages, schema, **kw):
        self.calls.append({"messages": list(messages), "consumer": kw.get("consumer")})
        self.clock.mono += CALL_S
        self.clock.at += CALL_S
        tok, line = next(iter(H.shown_rows(messages).items()))
        return {"gist": "someone he knows", "gist_from": [1],
                "summary": "Someone he knows.", "summary_from": [1],
                "known": [{"text": line[:80] or "someone he knows", "refs": [tok]}],
                "missing": [], "unsure": [], "not_about": []}


def test_a_night_of_two_passes_over_26_due_pages_reports_written_26(store_26,
                                                                    monkeypatch) -> None:
    """26 due at 49 s a call: the first pass writes 16 in its 780 s turn and
    yields; six of those are due again (dirty) by the second pass, which
    writes them and the ten it had not reached. 32 calls, 26 pages written,
    26 due, nothing unreached. MUTATION: append `pid` to `written` whenever
    `write_card` lands (the pre-573 line) and it reports 32 written."""
    store, at = store_26
    clock = Clock(H.night_now(at))
    monkeypatch.setattr(page_cards, "turn_clock", lambda: clock.mono)
    monkeypatch.setattr(page_cards, "window_clock", clock.wall)
    monkeypatch.setattr(page_cards, "run_clock", lambda: H.night_now(at))
    real_write = page_cards.write_card
    dirtied: list[str] = []

    def write_card(st, pid, *args, **kwargs):
        made = real_write(st, pid, *args, **kwargs)
        if made is not None and len(dirtied) < AGAIN:
            #: A fact filed under this page while the night runs.
            page = pages.load_page(st, pid)
            page["dirty"] = True
            pages.save_page(st, page, now=H.night_now(at))
            dirtied.append(pid)
        return made

    monkeypatch.setattr(page_cards, "write_card", write_card)
    gw = Timed(clock)
    legs = [Faculty(name="page_cards", run=page_cards.nightly, timeout_s=900.0,
                    tier="a", priority=2, order=62)]
    pool = NightlyPool(faculties=legs, size=1)

    def runner(f: Faculty, st, digest: Digest, day):
        ctx = replace(digest, gateway=gw, tier=f.tier, priority=f.priority)
        return (DONE, dict(f.run(st, ctx, day)), dict(ctx.data), 0)

    pool._runner = runner
    pool.window_end = clock.wall() + 3 * 3600.0
    run = pool.run(store, target_date=H.day_of(at), resume=False, now=clock.wall)
    (cards,) = [f for f in run["faculties"] if f["name"] == "page_cards"]
    out = cards["outcome"]

    assert cards["state"] == DONE, cards
    assert out["passes"] == 2, out["passes"]
    assert len(gw.calls) == 26 + AGAIN == out["calls"]
    assert out["due"] == 26 and len(out["written"]) == 26, (out["due"], out["written"])
    assert sorted(out["written"]) == sorted(set(out["written"]))
    assert out["night"] == {"due": 26, "written": 26, "held": 0, "unreached": 0,
                            "failed": 0}, out["night"]
    #: The record the console reads (`/api/mind/pages` `last_cards`) is the
    #: same shape plus the new fields: nothing renamed.
    last = store.get("state", pages.PASS_STATE)["json"]["last_cards"]
    assert {"due", "calls", "written", "failed", "unreached", "held", "passes",
            "night"} <= set(last)
    assert last["night"]["written"] == 26 and len(last["written"]) == 26


@pytest.fixture()
def store_26(tmp_path):
    with Store.open(tmp_path / "pages-573.db") as handle:
        at = H.wall(handle)
        for i, who in enumerate(NAMES):
            H.told_fact(handle, who, f"{who} is his friend from the climbing gym",
                        run_id=f"run-{i}")
        H.run_pages(handle, at)
        assert len(page_cards.due_pages(handle, now=H.night_now(at))) == 26
        yield handle, at


# ------------------------------------------------- the holds sampled nowhere


@pytest.mark.asyncio
async def test_a_hold_inside_a_garbage_collection_is_said_on_the_watch_line(caplog) -> None:
    """24 of the 38 had no stack or the idle `select`: a collection holds the
    GIL, so the sampler cannot name a callee. The watch's `gc.callbacks` hook
    says on the line that one held the loop, and for how long. Driven by the
    hook's own two calls around a 350 ms hold (a real collection that long
    cannot be made on demand). MUTATION: drop the `gc_said` clause and the
    line names nothing."""
    watch = _watch()
    try:
        await asyncio.sleep(0.15)
        with caplog.at_level(logging.INFO, logger="brain.loop_watch"):
            watch._gc_seen("start", {"generation": 2})
            #: Past the threshold plus one beat, wherever the beat stood.
            time.sleep(LOOP_LAG_MS / 1000.0 + watch.tick_s + 0.05)
            watch._gc_seen("stop", {"generation": 2})
            await asyncio.sleep(0.15)
    finally:
        watch.stop()
    lines = [r.getMessage() for r in caplog.records if "was held" in r.getMessage()]
    assert lines and "a gen 2 garbage collection held" in lines[0], lines
    assert watch.last is not None and watch.last["gc_ms"] >= LOOP_LAG_MS, watch.last
    import gc

    assert watch._gc_seen not in gc.callbacks
