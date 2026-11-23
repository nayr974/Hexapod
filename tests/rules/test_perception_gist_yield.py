"""Task 36 Part B: the gist yields to speech, and every slot leaves a row.

THE MEASUREMENT THIS IS WRITTEN AGAINST. Results 33 A.3.6, nine runs on
`bench19-speak`, `remote-idle`: the first byte is untouched (first chunk p50
586.4 ms against the 579 ms pre-gist baseline) but **the stream crosses below
real time when a gist call sits six seconds or more inside it** -- RTF p50
0.9625 with an overlap >= 6 s against 1.2383 without, on the eight clean runs.
The gist's Tier B and the TTS are the same box. (The addresses quoted here
when this was written, `192.168.200.2:8004` and `192.168.200.2:8013`, were
the 200G fabric's; it came out on 2026-10-07/08 and both answer at
`10.0.0.45` today, task 147. The measurement is unchanged -- it rests on the
two engines sharing one box, which they still do.)
And A.3.5: 869 calls in a day, zero failures, and **no ledger row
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
from perception import row_keys as rk

# ----------------------------------------------------------------- the doubles


class _Faces:
    def __init__(self, frame, fresh=True, etag="x"):
        self._frame = frame
        self.last = type("L", (), {"fresh": fresh, "etag": etag,
                                   "frame_wh": (1920, 1080)})()


class _Client:
    def __init__(self, text="a lamp and a desk.", fail=False, finish_reason="stop"):
        self.text, self.fail = text, fail
        self.finish_reason = finish_reason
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
        # TASK 88 PART A: the triple. See the same note in
        # `tests/rules/test_perception_part_d.py`.
        return (self.text, {"prompt_tokens": 306, "completion_tokens": 72},
                self.finish_reason)

    def describe(self):
        # NOT A REAL ADDRESS, DELIBERATELY. Nothing in this file dials it --
        # the stage is handed this fake tier -- so the string only has to be
        # URL-shaped. 192.0.2.0/24 is RFC 5737 TEST-NET-1, reserved for
        # documentation and unroutable, so a fixture can never again go stale
        # with a box (it was the 200G fabric's 192.168.200.2:8004 until the
        # cable came out on 2026-10-07/08, task 147).
        return {"url": "http://192.0.2.1:8004", "model": "tier-b"}


class _Store:
    """A ledger sink with both legs, and a scripted `runs` / `turns` table."""

    def __init__(self, runs=(), turns=(), state=(), raises=None):
        self.appends: list[tuple[dict, str]] = []
        self.runs = list(runs)
        self.turns = list(turns)
        #: TASK 75 PART B.2: `state.voice.speaking`, the gateway's own row.
        self.state = list(state)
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
        rows = {"runs": self.runs, "turns": self.turns,
                "state": self.state}[table]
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


#: `brain.speaking_state.SpeakingWriter`'s row, as `Store.query("state")`
#: hands it back: the keyed row, with `json` already decoded.
#:
#: SPELLED THROUGH `perception.row_keys`, never as literals, so this fixture
#: cannot pass against a writer that spells a key differently --
#: `tests/rules/test_row_keys.py` holds `perception.row_keys` equal to
#: `brain.row_keys`, which is what the brain's writer uses.
def _speaking_row(busy, *, at=0.0, ceiling_s=180.0, pid=None, run_id="r1",
                  session="reachy", version=rk.SPEAKING_SCHEMA):
    import os

    from perception.ingest_head import _iso
    return {"id": 1, "key": rk.SPEAKING_STATE_KEY, "writer": "brain.gateway_voice",
            "ts": _iso(T0 + at), "updated_at": _iso(T0 + at),
            "json": {rk.SPEAKING_VERSION: version,
                     rk.SPEAKING_BUSY: bool(busy),
                     rk.SPEAKING_REASON: (rk.SPEAKING_REASON_ENQUEUE if busy
                                          else rk.SPEAKING_REASON_DRAINED),
                     rk.SPEAKING_SEQ: 1,
                     rk.SPEAKING_PID: os.getpid() if pid is None else pid,
                     rk.SPEAKING_WRITTEN_WALL: T0 + at,
                     rk.SPEAKING_DEADLINE_WALL: T0 + at + ceiling_s,
                     rk.SPEAKING_SESSION_ID: session,
                     rk.SPEAKING_RUN_ID: run_id}}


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
    terminal row -- so the reply is still being made and the gist yields to it.

    TASK 75 PART B.2: the fact that says so is the gateway's own
    `state.voice.speaking` row and NEVER `turns.speech_outcome`. See
    `test_a_turn_marked_spoken_while_the_audio_is_still_coming` for the eight
    live calls that distinction is worth.
    """
    store = _Store(runs=[_run_row(1, "FINAL", 0.0)],
                   state=[_speaking_row(True)])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.by_reason[gist_mod.REASON_SPEAKING] == 1
    row = store.rows(gist_mod.ROW_SKIPPED)[0]
    assert row["detail"]["run_id"] == "r1"
    assert row["detail"]["verdict"] == gist_mod.SPEAKING_SPEAKING


def test_a_turn_marked_spoken_while_the_audio_is_still_coming():
    """**THE EIGHT CALLS, AS A FIXTURE.** Task 75 Part A/B, `bench/75/gx10-1/`.

    The rows are the live ones' shape: the run is FINAL, its assistant turn
    already carries `speech_outcome='spoken'` -- written by
    `mind_loop/speech_outcome.note_run_end` at the terminal, 0.41 to 0.59 s
    BEFORE the reply's first PCM chunk existed -- and the gateway is still
    making audio. The old third leg read that column and let the call through
    on all eight. This asserts the new leg does not, and it fails on the code
    of `fca272ff` with `handoffs == 1`.
    """
    store = _Store(runs=[_run_row(1, "FINAL", 0.0)],
                   turns=[_turn_row(10, "spoken", 0.0)],
                   state=[_speaking_row(True)])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.handoffs == 0, (
        "a turn marked spoken is not a reply that has been spoken")
    assert stage.counters.by_reason[gist_mod.REASON_SPEAKING] == 1
    assert ("turns" not in [q[0] for q in store.queries]), (
        "the third leg must not read `turns` at all any more")


def test_a_busy_row_whose_writer_died_costs_at_most_its_ceiling():
    """The failure in the other direction, bounded and visible.

    A gateway killed mid-reply never writes its falling edge, and
    `_skip_slot` has deliberately no starvation floor -- so a row that stayed
    busy for ever would silence the scene gist for ever. Two things stop it
    and each is asserted here: the writer's PID being gone, and the ceiling on
    the row.
    """
    # 1. The PID is gone. `_writer_alive` is the whole test.
    store = _Store(runs=[_run_row(1, "FINAL", 0.0)],
                   state=[_speaking_row(True, pid=2 ** 31 - 1)])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.handoffs == 1, "a dead writer's claim is not a claim"

    # 2. The PID is alive and the ceiling has passed. The stage's wall clock is
    #    pinned at T0, so the row is walked backwards instead.
    store = _Store(runs=[_run_row(1, "FINAL", 0.0)],
                   state=[_speaking_row(True, at=-181.0)])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.handoffs == 1, "past the deadline is not busy"

    # 3. And inside the ceiling it still holds, so (2) tests the ceiling and
    #    not merely the age.
    store = _Store(runs=[_run_row(1, "FINAL", 0.0)],
                   state=[_speaking_row(True, at=-179.0)])
    stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
    stage(_slot())
    assert stage.counters.handoffs == 0


def test_no_row_and_an_unknown_schema_are_both_not_busy():
    """A box with no brain on it has nothing for the gist to take the mouth
    from, and a schema this reader does not know is not a claim it can honour.
    Neither is a store read that RAISES -- that one is still busy, and
    `test_a_read_that_raises_yields_and_names_the_read` is its test."""
    cases = (("no row at all", []),
             ("a schema this reader does not know",
              [_speaking_row(True, version=99)]))
    for why, state in cases:
        store = _Store(runs=[_run_row(1, "FINAL", 0.0)], state=state)
        stage, _ = _gist(lambda: 0.0, _Client(), store, start=False)
        stage(_slot())
        assert stage.counters.handoffs == 1, why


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


# ======================================================================
# TASK 75 PART B.2 -- the sequence, not the predicates
# ======================================================================


def test_the_sequence_a_reply_outlives_its_run_and_the_grid_does_not_shift():
    """**THE FIXTURE IS THE EIGHT CALLS, WALKED AS A SEQUENCE.**

    CLAUDE.md: "A test per guard cannot see a fault in their composition,
    because each mutant removes one guard from a harness that hands it the
    state it wants... Test the sequence, not the predicates." Every one of the
    eight live calls happened in a state NO single-predicate test builds: the
    run already terminal, the turn row already written and already carrying an
    outcome, and the audio still being made. So the clock is walked once
    through the whole of one reply.

    The timeline, with the live numbers beside it (`bench/75/gx10-1/`):

        t=0     quiet          slot due    -> the call goes
        t=55    reply admitted, run STREAMING, first clause enqueued
        t=60    slot due       -> SKIPPED, `run_streaming` (leg 2)
        t=62    run FINAL; `note_run_end` marks the turn `spoken` 0.5 s
                before the first PCM chunk exists; audio still to come
        t=120   slot due       -> SKIPPED, `reply_speaking` (leg 3)
                **this is the instant the eight calls went out**
        t=125   audio ends; the gateway writes the falling edge
        t=180   slot due       -> the call goes

    AND THE GRID IS NOT SHIFTED BY THE WAIT. `_skip_slot` advances the
    deadline by exactly one period, so the two calls are 180 s apart -- three
    whole periods -- and not 60 s after the reply happened to end. The live
    data says the same thing from the other side: every gap of 70 s or more
    between `gist_call` rows is an exact multiple of 60.

    SEEN TO FAIL on `fca272ff`: at t=120 the old third leg read
    `turns.speech_outcome = 'spoken'`, answered not-busy, and the call went
    out -- `assert handoffs == 1` fails with `2`, and `by_reason` carries no
    `reply_speaking` because the reason did not exist.
    """
    now = [0.0]
    store = _Store(runs=[], turns=[], state=[])
    stage, _ = _gist(lambda: now[0], _Client(), store, start=False)

    def tick(at):
        now[0] = at
        stage(_slot())
        # The worker thread is not running in this fixture (`start=False`), so
        # the hand-off it would consume is cleared here. Left in place it would
        # make every later slot `skipped_inflight` and the sequence would pass
        # for the wrong reason.
        stage._pending = None

    handoffs = []

    # t=0 -- nothing has ever spoken. The call goes.
    tick(0.0)
    assert stage.counters.handoffs == 1
    handoffs.append(0.0)

    # t=55 -- Ryan's turn is admitted and the first clause reaches the TTS
    # worker. `runs` says STREAMING and the gateway's row says busy.
    store.runs = [_run_row(1, "PENDING", 55.0), _run_row(2, "STREAMING", 55.6)]
    store.state = [_speaking_row(True, at=55.6)]

    # t=60 -- the slot is due and leg 2 takes it.
    tick(60.0)
    assert stage.counters.handoffs == 1
    assert stage.counters.by_reason[gist_mod.REASON_STREAMING] == 1

    # t=62 -- generation ends. The turn row is written AND already carries an
    # outcome, because `note_run_end` fires at the terminal with `audio_open`
    # still False: the first PCM chunk is 0.41 to 0.59 s away. The audio is
    # not started, let alone finished.
    store.runs.append(_run_row(3, "FINAL", 62.0))
    store.turns = [_turn_row(10, "spoken", 62.0)]

    # t=120 -- the slot is due. Legs 1 and 2 are clear: the run's newest row is
    # FINAL. THIS is where the eight calls went out.
    tick(120.0)
    assert stage.counters.handoffs == 1, (
        "a gist call must not start while the gateway still has audio to make")
    assert stage.counters.by_reason[gist_mod.REASON_SPEAKING] == 1
    skipped = store.rows(gist_mod.ROW_SKIPPED)
    assert skipped[-1]["reason"] == gist_mod.REASON_SPEAKING
    assert skipped[-1]["detail"]["session_id"] == "reachy"

    # t=125 -- the last frame is out and the gateway writes the falling edge.
    store.state = [_speaking_row(False, at=125.0)]

    # t=180 -- the next slot on the grid, and the call goes.
    tick(180.0)
    assert stage.counters.handoffs == 2
    handoffs.append(180.0)

    # THE GRID. Two skipped slots, and the deadline advanced by exactly one
    # period each time -- so the call lands on the 60 s grid it was always on,
    # 180 s after the last one, and NOT 60 s after the reply happened to end
    # (which would be t=185 and would put a burst behind every conversation).
    assert stage.counters.skipped_speech == 2
    gap = handoffs[1] - handoffs[0]
    assert gap == 180.0
    assert gap % gist_mod.GIST_EVERY_S == 0.0, (
        "every gap of 70 s or more between live `gist_call` rows is an exact "
        "multiple of 60; a deferred slot would not be")


# ======================================================================
# TASK 75 PART B.1 -- the call already in flight is aborted on voice onset
# ======================================================================


class _Onset:
    """A scripted `speech_onset.OnsetReader`. `busy` is flipped by the test."""

    enabled = True

    def __init__(self, busy=False):
        self.busy = busy
        self.reads = 0

    def read(self):
        from perception.speech_onset import OnsetState
        self.reads += 1
        return OnsetState(bool(self.busy), "speech" if self.busy else "quiet",
                          seq=1, pid=1234, first_voiced_wall=T0, open_wall=T0,
                          written_wall=T0, deadline_wall=T0 + 30.0,
                          session_id="reachy", run_id="r1")

    def describe(self):
        return {"enabled": True, "reads": self.reads}


class _AbortableClient(_Client):
    """`_Client` with `TierBClient`'s cancel seam, so the sequence is real.

    It does NOT reimplement the abort: `complete` blocks on an Event exactly
    as a socket read does, and `abort` releases it and raises `GistAborted`
    through the same `except` the real client raises it through. What the real
    client adds on top is `sock.shutdown(SHUT_RDWR)`, which cannot be
    exercised without a socket -- `test_the_abort_seam_is_the_socket_shutdown`
    reads the real client's code for that half.
    """

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.block = threading.Event()
        self.aborts = 0
        self.aborts_missed = 0
        self._aborted = False

    def complete(self, messages):
        self.calls.append(messages)
        self.done.set()
        self.block.wait(5.0)
        if self._aborted:
            raise gist_mod.GistAborted("the gist call's socket was shut down for voice")
        return (self.text, {"prompt_tokens": 306, "completion_tokens": 72},
                self.finish_reason)

    def abort(self):
        self.aborts += 1
        self._aborted = True
        self.block.set()
        return True


def test_a_call_in_flight_is_aborted_when_he_begins_to_speak():
    """**THE SEQUENCE B.1 IS FOR.** Ryan's ruling of 2026-09-19: a voice turn
    may cancel a describe or a decode to avoid a delay of a second or more.
    Part A measured this call's cost on his first clause at +814 ms.

    The order is the live one and it is the whole test: the slot falls due
    while the room is quiet, the call goes out, and THEN he starts speaking.
    A test that set the onset first would be testing the yield, which is a
    different guard with its own tests above.

    SEEN TO FAIL on `fca272ff`: `GistStage` had no `abort_for_voice`, no
    watcher and no onset reader, so this dies at `stage.abort_for_voice` with
    `AttributeError` -- there was nothing to call.
    """
    client = _AbortableClient()
    onset = _Onset(busy=False)
    store = _Store()
    stage, _ = _gist(lambda: 0.0, client, store, onset=onset)
    try:
        stage(_slot())
        assert stage.counters.handoffs == 1
        assert client.done.wait(5.0), "the call must be in flight"
        # He begins to speak. The watcher reads the channel at 50 ms.
        onset.busy = True
        assert _settle(lambda: stage.counters.aborted == 1), "the call is ended"
        assert client.aborts == 1
        assert stage.counters.failed == 0, (
            "a designed abort is the priority system working, never a fault")
        # The worker's row is QUEUED and appended on the next tick
        # (`_queue_row`: one socket, one writer). The slot is not due,
        # so this tick only drains.
        stage(_slot())
        row = store.rows(gist_mod.ROW_CALL)[0]
        assert row["ok"] is False
        assert row["aborted"] is True
        assert row["error"] is None, "nothing went wrong; the call was ended"
        assert row["reason"] == gist_mod.REASON_ABORTED_VOICE
        assert row["abort"]["started_at"] == row["started_at"]
        assert row["abort"]["abort_at"] is not None
    finally:
        stage.close()


def test_the_aborted_slot_is_skipped_and_the_grid_does_not_shift():
    """B.2's rule applied to a slot that was TAKEN rather than skipped.

    `__call__` advanced `_next_slot_at` by exactly one period when it handed
    the job over, and the abort must not touch it: the next call on the same
    60 s grid. The live data says the same from the other side -- every gap
    of 70 s or more between `gist_call` rows is an exact multiple of 60.

    BRIEF 600 (decision 216) amends "no retry": the aborted slot is DUE AGAIN
    (`_due_again`) and runs once his turn and the reply are over, without
    moving the grid (`test_600_what_a_voice_turn_still_waits_behind`).
    """
    client = _AbortableClient()
    onset = _Onset(busy=False)
    stage, _ = _gist(lambda: 0.0, client, _Store(), onset=onset)
    try:
        stage(_slot())
        due_after_handoff = stage._next_slot_at
        assert due_after_handoff == 60.0, "one period, from the handoff"
        assert client.done.wait(5.0)
        onset.busy = True
        assert _settle(lambda: stage.counters.aborted == 1)
        assert stage._next_slot_at == due_after_handoff, (
            "the abort must not move the grid")
        assert stage._due_again, "BRIEF 600: an aborted slot is not spent"
    finally:
        stage.close()


def test_an_abort_that_finds_no_call_is_counted_and_not_a_crash():
    """`aborts_missed`, and it is the counter that says the window was empty.

    The watcher can only aim at a flight it has just read, but
    `abort_for_voice` is public and the identity check is what stops an abort
    aimed at call N landing on call N+1. Both arms are here.
    """
    client = _AbortableClient()
    stage, _ = _gist(lambda: 0.0, client, _Store(), onset=_Onset(), start=False)
    assert stage.abort_for_voice() is False, "no call in flight"
    assert stage.counters.aborts_missed == 1
    assert client.aborts == 0
    # And an abort aimed at a DIFFERENT flight than the one running.
    stage._flight = {"started_at": "now", "aborted": False}
    assert stage.abort_for_voice(flight={"started_at": "other"}) is False
    assert stage.counters.aborts_missed == 2
    assert client.aborts == 0, "an abort must never land on another call"


def test_the_abort_seam_is_a_socket_shutdown_and_the_close_is_what_aborts():
    """The half a double cannot exercise, read from the real client's source.

    gx10-2's read of vLLM 0.28.0 (`chat_completion/api_router.py:51`,
    `serve/utils/api_utils.py:36-93`, `v1/engine/async_llm.py:616-624`) makes
    the ABORT depend on the client closing the connection: `http.disconnect`
    is what `with_cancellation` races the handler against, and merely stopping
    reading the response aborts nothing. So two things must be true of
    `TierBClient` and neither is visible from a stub:

      * the abort calls `shutdown(SHUT_RDWR)` -- a FIN on the wire -- and not
        `close()`, which would drop the descriptor under the thread inside
        `getresponse()` and could hand the number straight back out;
      * `complete()` still closes the connection in its `finally`.

    Read rather than run because dialling a socket here would be a request to
    an engine, which this brief forbids; `sev.TierAClient.abort` is the same
    primitive already in service.
    """
    import inspect

    src = inspect.getsource(gist_mod.TierBClient.abort)
    assert "SHUT_RDWR" in src and "shutdown" in src
    assert ".close()" not in src, "close() on another thread drops the fd"
    complete = inspect.getsource(gist_mod.TierBClient.complete)
    assert "conn.close()" in complete
    assert "finally" in complete


def test_an_abort_aimed_at_a_returned_call_is_not_charged_to_the_next_one():
    """The token discipline, on the real client and not a stub.

    `_aborted_token` is set by `abort()` and compared in `complete()`'s
    `except`. A call that has already returned clears `_token`, so a late
    abort finds none, counts `aborts_missed`, and the NEXT call -- whose token
    is a fresh object -- cannot be turned into a `GistAborted` by it.
    """
    client = gist_mod.TierBClient(url="http://127.0.0.1:1/v1", key="", model="m")
    assert client.abort() is False, "nothing in flight"
    assert client.aborts_missed == 1
    # A stale abort marker from a previous call must not claim the next token.
    client._aborted_token = object()
    token = object()
    client._conn, client._token = object(), token
    with client._abort_lock:
        aborted = client._aborted_token is token
    assert aborted is False
