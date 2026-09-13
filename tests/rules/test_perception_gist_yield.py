"""Task 36 Part B: the gist yields to speech, and every slot leaves a row.

THE MEASUREMENT THIS IS WRITTEN AGAINST. Results 33 A.3.6, nine runs on
`bench19-speak`, `remote-idle`: the first byte is untouched (first chunk p50
586.4 ms against the 579 ms pre-gist baseline) but **the stream crosses below
real time when a gist call sits six seconds or more inside it** -- RTF p50
0.9625 with an overlap >= 6 s against 1.2383 without, on the eight clean runs.
The gist's Tier B (`192.168.200.2:8004`) and the TTS (`192.168.200.2:8013`) are
the same box. And A.3.5: 869 calls in a day, zero failures, and **no ledger row
at all** -- the whole of that had to be parsed out of `perception.log`.

WHAT IS PINNED HERE, AND THE ONE THING THAT MATTERS MOST. `runs` is
**append-only, one row per state transition**, so a run that has finished still
has its `PENDING` and `STREAMING` rows for ever.
`test_a_finished_run_does_not_stop_the_gist_for_ever` is the test for that, and
it is the test this whole part would otherwise have got wrong: the query
`StoreIdleProbe` uses -- `where={"state": ["PENDING","STREAMING"]}, order="id
desc", limit=1` -- has returned "a run is in flight" continuously on this box
since the first run of its life.

SEEN TO FAIL, BOTH WAYS (`bench/36/gx10-1/partB/seen-to-fail.txt`). A mutant
whose probe NEVER yields must fail `..._while_a_run_is_streaming`; a mutant
whose probe ALWAYS yields -- so the gist never runs at all, which is the
failure a "yield" is most likely to become -- must fail
`..._when_nothing_is_speaking` and `..._one_ledger_row_per_call`. Both mutants
are run by `bench/36/gx10-1/partB/seen_to_fail.py` and both outputs are in that
file.
"""

from __future__ import annotations

import json
import threading
import time

import numpy as np
import perception.tick as tick_mod
from perception.ingest_head import FrameSlot

from perception import gist as gist_mod

# ----------------------------------------------------------------- the doubles


class _Faces:
    def __init__(self, frame, fresh=True, etag="x"):
        self._frame = frame
        self.last = type("L", (), {"fresh": fresh, "etag": etag,
                                   "frame_wh": (1920, 1080)})()


class _Client:
    def __init__(self, text="a lamp and a desk.", fail=False):
        self.text, self.fail = text, fail
        self.calls: list[list] = []
        self.done = threading.Event()
        self.block = None                    # an Event the call waits on

    def complete(self, messages):
        self.calls.append(messages)
        self.done.set()
        if self.block is not None:
            self.block.wait(5.0)
        if self.fail:
            raise RuntimeError("tier b returned HTTP 503")
        return self.text, {"prompt_tokens": 306, "completion_tokens": 72}

    def describe(self):
        return {"url": "http://192.168.200.2:8004", "model": "tier-b"}


class _Store:
    """A ledger sink with both legs, and a scripted `runs` / `turns` table."""

    def __init__(self, runs=(), turns=(), raises=None):
        self.appends: list[tuple[dict, str]] = []
        self.runs = list(runs)
        self.turns = list(turns)
        self.raises = raises              # an exception to raise from `query`
        self.queries: list[tuple] = []

    def append(self, value, *, writer="x"):
        self.appends.append((value, writer))

    def query(self, table, where=None, order=None, limit=None):
        """`where` is honoured, because the grace window IS a `where` clause.

        A double that ignored `{"ts": {">=": ...}}` would pass the ageing-out
        test over rows the real store would never have returned -- which is
        exactly the "checker reads a key the writer does not use" fault.
        """
        self.queries.append((table, where, order, limit))
        if self.raises is not None:
            raise self.raises
        rows = self.runs if table == "runs" else self.turns
        for name, want in (where or {}).items():
            if isinstance(want, dict):
                op, operand = next(iter(want.items()))
                assert op == ">=", f"this double only speaks '>=', not {op!r}"
                rows = [r for r in rows if r[name] >= operand]
            else:
                rows = [r for r in rows if r.get(name) == want]
        # Newest first, the way `order="id desc"` returns them.
        return sorted(rows, key=lambda r: r["id"], reverse=True)[:limit or 100]

    def rows(self, event):
        return [v for v, _ in self.appends if v.get("event") == event]


def _slot(fresh=True):
    return FrameSlot(frame=None, fresh=fresh, camera="ok", age_s=0.0,
                     dark_s=0.0, frozen_s=0.0, camera_ok=True)


#: 2026-09-13T21:40:00.000Z, so `_iso` of it is a real store timestamp.
T0 = 1789335600.0


def _run_row(id_, state, at=0.0, run_id="r1", session="reachy"):
    from perception.ingest_head import _iso
    return {"id": id_, "run_id": run_id, "session_id": session,
            "state": state, "ts": _iso(T0 + at)}


def _turn_row(id_, outcome, at=0.0, run_id="r1", session="reachy"):
    from perception.ingest_head import _iso
    return {"id": id_, "run_id": run_id, "session_id": session,
            "role": "assistant", "speech_outcome": outcome, "ts": _iso(T0 + at)}


def _gist(clock, client, store=None, **kw):
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    frame[:, :, 1] = 200
    faces = _Faces(frame)
    stage = gist_mod.GistStage(faces, client=client, clock=clock, store=store,
                               wall=lambda: T0, **kw)
    return stage, faces


def _settle(predicate, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.005)
    return False


# ======================================================================
# B.1 -- what "speaking or queued" is, in rows that exist
# ======================================================================


def test_the_gist_runs_when_nothing_is_speaking():
    """The other half of every yield test. A mutant that always yields -- the
    shape a broken yield actually takes -- fails HERE and nowhere else."""
    store = _Store(runs=[_run_row(1, "PENDING", 0.0), _run_row(2, "FINAL", 3.0)],
                   turns=[_turn_row(10, "spoken", 3.0)])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.handoffs == 1
    assert stage.counters.skipped_speech == 0
    assert store.rows(gist_mod.ROW_SKIPPED) == []


def test_the_gist_does_not_run_while_a_run_is_streaming():
    store = _Store(runs=[_run_row(1, "PENDING", 0.0), _run_row(2, "STREAMING", 0.6)],
                   turns=[])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.handoffs == 0
    assert stage.counters.by_reason[gist_mod.REASON_STREAMING] == 1


def test_a_queued_run_counts_as_speech_before_a_byte_of_audio_exists():
    """PENDING, not just STREAMING: the first chunk is 586 ms behind the
    admission and a gist call is 3.9 s at p50, so a call started at PENDING
    lands entirely inside the reply. Yielding only at STREAMING yields too
    late to be the fix A.3.6 asks for."""
    store = _Store(runs=[_run_row(1, "PENDING", 0.0)], turns=[])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.handoffs == 0
    row = store.rows(gist_mod.ROW_SKIPPED)[0]
    assert row["reason"] == gist_mod.REASON_QUEUED
    assert row["detail"]["run_id"] == "r1"


def test_a_finished_run_does_not_stop_the_gist_for_ever():
    """THE APPEND-ONLY TRAP, and the reason this probe is not `StoreIdleProbe`.

    `runs` keeps one row per transition, so `r1`'s `PENDING` and `STREAMING`
    rows outlive it. A probe that asks `where={"state": ["PENDING",
    "STREAMING"]}` gets one of them back and answers "a run is in flight" for
    the rest of the process's life. The state of a run is the state on its
    NEWEST row, and this run's newest row is FINAL.
    """
    store = _Store(runs=[_run_row(1, "PENDING", 0.0),
                         _run_row(2, "STREAMING", 0.6),
                         _run_row(3, "FINAL", 4.2)],
                   turns=[_turn_row(10, "spoken", 4.2)])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.handoffs == 1, "a finished run is not speech"


def test_the_reply_is_still_being_spoken_after_the_run_is_final():
    """FINAL is the end of GENERATION. Measured on this box over 826 traces,
    the audio runs on for p50 9.3 s, p95 30.4 s, max 123.1 s after the run's
    terminal row -- so `turns.speech_outcome IS NULL` inside the grace is the
    rest of the reply, and the gist yields to it."""
    store = _Store(runs=[_run_row(1, "FINAL", 0.0)],
                   turns=[_turn_row(10, None, 0.0)])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.by_reason[gist_mod.REASON_UNSPOKEN] == 1
    assert store.rows(gist_mod.ROW_SKIPPED)[0]["detail"]["turn_id"] == 10


def test_an_outcome_that_never_arrives_costs_two_slots_and_no_more():
    """The failure in the other direction, bounded and visible. 1516 assistant
    rows in this store have a NULL outcome for ever; a 120 s grace lets one of
    them suppress at most two 60 s slots, each of which says so on its own
    row."""
    from perception.ingest_head import _iso

    turn = _turn_row(10, None, 0.0)
    store = _Store(runs=[_run_row(1, "FINAL", 0.0)], turns=[turn])
    now = [0.0]
    stage, _ = _gist(lambda: now[0], _Client(), store, start=False)
    # The probe's wall clock is the stage's `wall`, pinned at T0 by `_gist`;
    # walking the TURN backwards is the same relative age and keeps the
    # monotonic clock and the wall clock from having to agree in a test.
    for step in (0.0, 60.0):
        now[0] = step
        turn["ts"] = _iso(T0 - step)
        stage(_slot())
    assert stage.counters.skipped_speech == 2, "120 s of grace is two 60 s slots"
    assert stage.counters.handoffs == 0
    now[0] = 120.5
    turn["ts"] = _iso(T0 - 120.5)                  # past the grace: not speech
    stage(_slot())
    assert stage.counters.handoffs == 1, "and then the gist runs again"


def test_a_read_that_raises_yields_and_names_the_read():
    """`docs/contracts/store.md`, "Shutdown, and what a client may assume": a
    read raises and the client reopens. Unknown is not quiet -- the gist
    yields, and the reason on the row is the read, not a guess."""
    store = _Store(raises=OSError("store socket closed mid-call"))
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.handoffs == 0
    assert stage.counters.yield_errors == 1
    row = store.rows(gist_mod.ROW_SKIPPED)[0]
    assert row["reason"] == gist_mod.REASON_UNREADABLE
    assert row["detail"]["table"] == "runs"


def test_no_session_is_exempt_from_the_yield():
    """Results 33 A.3.6 run 8 is what an exemption costs: a live `reachy` turn
    arrived inside a `bench19-speak` window and the measurement read as the
    effect under study. The TTS engine is one engine; a bench session's reply
    contends with a gist exactly as the robot's does."""
    store = _Store(runs=[_run_row(1, "STREAMING", 0.0, session="bench19-speak")])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.handoffs == 0
    assert store.rows(gist_mod.ROW_SKIPPED)[0]["detail"]["session_id"] == "bench19-speak"


def test_a_sink_with_no_query_leg_does_not_yield_and_says_why():
    """The log fallback, and the box with no store socket. A gist that yielded
    to a store it cannot read would never run there at all."""
    class _LogOnly:
        def append(self, value, *, writer="x"):
            pass

    stage, _ = _gist(lambda: 0.0, _Client(), _LogOnly(), start=False)
    stage(_slot())
    assert stage.counters.handoffs == 1
    assert stage.describe()["yield"]["enabled"] is False
    assert "query" in stage.describe()["yield"]["why"]


def test_a_call_in_flight_is_not_cancelled_when_speech_starts():
    """"the cost is at most one call". The call that was already running when
    the person started talking finishes; the SLOT after it is the one that
    yields."""
    client = _Client()
    client.block = threading.Event()
    store = _Store(runs=[], turns=[])
    now = [0.0]
    stage, _ = _gist(lambda: now[0], client, store)
    try:
        stage(_slot())                                  # hands off, call starts
        assert client.done.wait(5.0)
        assert _settle(lambda: stage._in_flight)
        # Now a run starts speaking, mid-call.
        store.runs = [_run_row(1, "STREAMING", 0.0)]
        now[0] = 61.0
        stage(_slot())
        assert stage.counters.skipped_speech == 1       # the SLOT yielded
        assert len(client.calls) == 1                   # the CALL was not cancelled
        client.block.set()
        assert _settle(lambda: stage.last is not None and stage.last.ok)
    finally:
        client.block.set()
        stage.close()


# ======================================================================
# B.1 -- one row per SKIPPED SLOT, not one per tick
# ======================================================================


def test_one_row_per_skipped_slot_and_not_one_per_tick():
    """Three minutes of speech at 8 Hz is 1440 ticks and THREE skipped slots.
    A row per tick would be the `skipped_cadence` mistake written to disk."""
    store = _Store(runs=[_run_row(1, "STREAMING", 0.0)], turns=[])
    now = [0.0]
    stage, _ = _gist(lambda: now[0], _Client(), store, start=False)
    for i in range(8 * 180):
        now[0] = i * 0.125
        stage(_slot())
    rows = store.rows(gist_mod.ROW_SKIPPED)
    assert len(rows) == 3, [r["reason"] for r in rows]
    assert stage.counters.handoffs == 0
    assert [r["skipped_slots"] for r in rows] == [1, 2, 3]
    assert stage.counters.skipped_cadence == 8 * 180 - 3


def test_the_cadence_grid_is_not_pushed_out_by_a_skip():
    """A skipped slot advances the deadline by exactly one period, so the gist
    keeps its 60 s rhythm and the skip count is directly comparable with the
    call count -- and it does NOT fire the instant the mouth stops, because
    nothing waits on a gist."""
    store = _Store(runs=[_run_row(1, "STREAMING", 0.0)], turns=[])
    now = [0.0]
    stage, _ = _gist(lambda: now[0], _Client(), store, start=False)
    stage(_slot())                                    # slot 0 skipped
    store.runs = []                                   # the room goes quiet at once
    now[0] = 1.0
    stage(_slot())
    assert stage.counters.handoffs == 0, "the slot was skipped, not deferred"
    now[0] = 60.0
    stage(_slot())
    assert stage.counters.handoffs == 1


# ======================================================================
# B.2 -- one ledger row per call, and what is not on it
# ======================================================================


def test_one_ledger_row_per_call_with_its_cadence_and_its_cost():
    client = _Client()
    store = _Store(runs=[], turns=[])
    stage, _ = _gist(lambda: 0.0, client, store)
    try:
        stage(_slot())
        assert _settle(lambda: stage.last is not None)
        stage(_slot())                                 # the tick drains the row
        rows = store.rows(gist_mod.ROW_CALL)
        assert len(rows) == 1
        row = rows[0]
        assert row["ok"] is True and row["tier"] == "b"
        assert row["prompt_tokens"] == 306 and row["completion_tokens"] == 72
        assert row["call_ms"] >= 0.0 and row["encode_ms"] > 0.0
        assert row["jpeg_bytes"] > 0 and row["frame"] == [1920, 1080]
        assert row["etag"] == "x" and row["error"] is None
        assert row["chars"] == len("a lamp and a desk.")
        # Three timestamps, so an overlap query cannot be written backwards:
        # `ts` the frame, `started_at` the call's start, `at` its end.
        assert row["ts"] and row["started_at"] and row["at"]
        assert store.appends[0][1] == gist_mod.GIST_WRITER
    finally:
        stage.close()


def test_the_ledger_row_never_carries_the_description():
    """The ledger is never pruned (store contract rule 2), `ledger_fts` indexes
    the whole `json`, and `recall.LEDGER_SOURCES` includes `perception` -- so a
    gist row carrying prose would become searchable memory and be rendered into
    the model's context, a thousand a day, because of an instrumentation row.
    The live rows on this box describe a named person in his own house."""
    secret = "A shirtless man with headphones sits before a microphone."
    store = _Store(runs=[], turns=[])
    stage, _ = _gist(lambda: 0.0, _Client(text=secret), store)
    try:
        stage(_slot())
        assert _settle(lambda: stage.last is not None)
        stage(_slot())
        row = store.rows(gist_mod.ROW_CALL)[0]
        assert "text" not in row
        assert secret not in json.dumps(row)
        assert "shirtless" not in json.dumps(row).lower()
        # ... and the description IS still live where something reads it.
        assert stage.fold()["text"] == secret
    finally:
        stage.close()


def test_a_failed_call_is_a_row_and_not_an_absence():
    client = _Client(fail=True)
    store = _Store(runs=[], turns=[])
    stage, _ = _gist(lambda: 0.0, client, store)
    try:
        stage(_slot())
        assert _settle(lambda: stage.counters.failed == 1)
        stage(_slot())
        row = store.rows(gist_mod.ROW_CALL)[0]
        assert row["ok"] is False
        assert "HTTP 503" in row["error"]
        assert row["chars"] == 0
    finally:
        stage.close()


def test_the_last_call_row_is_drained_at_close():
    """The most interesting call there is, on a stop, is the one in flight."""
    store = _Store(runs=[], turns=[])
    stage, _ = _gist(lambda: 0.0, _Client(), store)
    stage(_slot())
    assert _settle(lambda: stage.last is not None)
    stage.close()
    assert len(store.rows(gist_mod.ROW_CALL)) == 1


# ======================================================================
# B.3 -- the counters reach the minute row
# ======================================================================


def test_the_brains_own_acl_admits_both_rows():
    """The gate `StoreServer` actually makes, not a copy of the rule. A ledger
    row the ACL refuses is a row that is written nowhere and warned about in a
    log nobody is reading -- which is the shape of the fault this part exists
    to close, one table over."""
    from brain.store.acl import PERCEPTION

    store = _Store(runs=[_run_row(1, "STREAMING", 0.0)], turns=[])
    stage, _ = _gist(lambda: 0.0, _Client(), store)
    try:
        stage(_slot())                                  # a skip row
        store.runs = []
        stage_two, _ = _gist(lambda: 0.0, _Client(), store)
        try:
            stage_two(_slot())
            assert _settle(lambda: stage_two.last is not None)
            stage_two(_slot())                          # drains the call row
        finally:
            stage_two.close()
        assert store.rows(gist_mod.ROW_SKIPPED) and store.rows(gist_mod.ROW_CALL)
        for value, writer in store.appends:
            PERCEPTION.check("append", {"table": "ledger", "writer": writer,
                                        "value": {"source": "perception",
                                                  "json": value}})
    finally:
        stage.close()


def test_the_yield_counters_are_on_the_tick_summary_row():
    """Task 36 Part I put every stage's `counters` on `tick_summary`. A gist
    that is yielding constantly has to be visible THERE and not only in a log:
    `skipped_cadence` is 480 a minute in every state the stage can be in and
    says nothing about it."""
    store = _Store(runs=[_run_row(1, "STREAMING", 0.0)], turns=[])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    tick = tick_mod.PerceptionTick(stages=[stage], ledger=tick_mod.LogLedger("test"))
    counters = tick.stage_counters()
    assert "gist" in counters
    assert counters["gist"]["skipped_speech"] == 1
    assert counters["gist"][f"skipped_{gist_mod.REASON_STREAMING}"] == 1
    # Every reason is a key even at zero: a missing key and a zero are not the
    # same thing, which is task 34's `pcm_sec` / `pcm_seconds` fault.
    for reason in gist_mod.SKIP_REASONS:
        assert f"skipped_{reason}" in counters["gist"]
    assert counters["gist"]["yield_checks"] == 1
    assert "dropped" not in counters, "the gist's counters must all be scalars"
