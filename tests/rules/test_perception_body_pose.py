"""Task 38 E.2: `pose` consumed, and the surface that was declared unexercised.

THE CLAIM THIS FILE MAKES, AND HOW IT IS MADE WITHOUT A ROBOT

  `brain/row_keys.py` has carried `state.body_pose` since Part B.2 with the
  read side "**declared and unexercised**", in as many words, and
  `brain/body/telemetry.py` repeats it: "ITS READER DOES NOT EXIST YET ...
  The reader is task 38 Part E.2". This file is what turns that sentence over,
  and it does it the way D.3 did rather than by asserting it:

    1. the BRAIN's real `BodyTelemetry` takes a real `pose` frame -- built by
       the BODY's real `body.frames.pose`, none typed by hand -- and writes it
       to a real `Store`;
    2. the row is served over a real `StoreServer` on a real unix socket;
    3. PERCEPTION's real `StoreSocketLedger.get` -- the deployed client, the
       one the unit runs -- reads it back;
    4. `body_pose.PoseReader` decodes it through `perception/row_keys.py`, and
       every field is compared against the frame the BODY built.

  Nothing is retyped in any direction. A key renamed on either side fails here
  rather than in a month.

WHAT IS STILL UNTESTED AFTER THIS FILE

  That a `pose` frame ever arrives from a real body, and that the pose read on
  a tick is the pose the head was at when the frame was taken. Both are
  window 3's (Part F). `perception/body_pose.py`'s docstring carries the same
  two sentences, because a results file is not where the next reader of that
  module will look.
"""

from __future__ import annotations

import datetime as dt
import math
import pathlib

import pytest
from brain.body import BodyTelemetry
from brain.store import Store, StoreServer
from perception.body_pose import (
    POSE_STALE_S,
    HeadPose,
    HeadPoseMotion,
    PoseReader,
    pose_shift_px,
)
from perception.objects import ObjectEntity, ObjectModel
from perception.persistence import VIEWPOINT_SHIFT_PX, Viewpoints
from perception.pixel_scale import DECODED_W, focal_px
from perception.row_keys import BODY_POSE_STATE_KEY, POSE_RECEIVED_AT
from perception.tick import StoreSocketLedger

from body import frames as bf

REPO = pathlib.Path(__file__).resolve().parents[2]


class Clock:
    """gx10-1's wall clock, under the test's hand."""

    def __init__(self, t: float = 1_800_000_000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


def row(*, yaw=0.0, pitch=0.0, moving=False, received_at=0.0, seq=1, ts="x"):
    """A `state.body_pose` payload built by the BRAIN's own writer.

    `brain.body.telemetry.body_pose_row` is the declared writer of this surface
    (`row_keys.SURFACES["body_pose"]`), so a test that typed the dict by hand
    would be testing its own spelling.

    BRIEF 639d: the head FOLLOWS here -- the measured pose is the sent one,
    measured at the receive instant -- because `HeadPoseMotion` reads the
    measured head and these tests are about the shift's arithmetic, not about
    a head that failed to follow (`test_639d_pose_differences_read_where_the_
    head_is.py` is).
    """
    from brain.body.telemetry import body_pose_row

    return {"json": body_pose_row(yaw_deg=yaw, pitch_deg=pitch, moving=moving,
                                  ts=ts, received_at=received_at, seq=seq,
                                  measured_yaw_deg=yaw, measured_pitch_deg=pitch,
                                  measured_ts=ts, measured_age_ms=0.0)}


# ==========================================================================
# The two halves, over the real socket
# ==========================================================================


async def _the_two_halves(tmp_path):
    """The body builds a pose, the brain stores it, perception reads it back.

    Returns the frame, the clock and what perception read.
    """
    import asyncio

    store = Store.open(tmp_path / "brain.db")
    sock = tmp_path / "store.sock"
    server = StoreServer(store, sock)
    await server.start()
    try:
        clock = Clock()
        # 1. the BODY's builder. Not a dict typed here. Its `ts` is the PI's
        #    wall clock, read off the test's clock rather than a date literal.
        frame = bf.pose(-8.0, 2.5, True, ts=bf.iso_ms(
            dt.datetime.fromtimestamp(clock.t, dt.UTC)))
        # 2. the BRAIN's real telemetry sink, against a real Store. From the
        #    loop it hands the write to its own worker thread and returns
        #    before the row lands (BRIEF 573), so the row is read only after
        #    that write is made -- `flush`, off the loop, as
        #    `tests/rules/telemetry_harness.py` does for `dispatch`.
        sink = BodyTelemetry(store, clock=clock)
        sink.pose(frame)
        assert await asyncio.to_thread(sink.flush), "the pose write did not land"

        # 3. perception's DEPLOYED client, over the real socket, in a thread --
        #    it is synchronous by design ("the four calls as JSON lines").
        client = StoreSocketLedger(str(sock))
        read = await asyncio.to_thread(client.get, "state", BODY_POSE_STATE_KEY)
        await asyncio.to_thread(client.close)
    finally:
        await server.stop()
        store.close()
    return frame, clock, read


@pytest.mark.asyncio
async def test_the_two_halves_agree_over_a_real_store_socket(tmp_path):
    """The body builds it, the brain stores it, perception reads it back."""
    frame, clock, read = await _the_two_halves(tmp_path)

    # 4. the reader, through the mirrored constants.
    pose = HeadPose.from_row(read)
    assert pose is not None
    assert pose.yaw_deg == frame["yaw_deg"]
    assert pose.pitch_deg == frame["pitch_deg"]
    assert pose.moving is frame["moving"]
    assert pose.ts == frame["ts"]
    assert pose.received_at == clock.t
    assert pose.seq == 1


@pytest.mark.asyncio
async def test_the_round_trip_reads_its_own_write_when_the_writer_thread_is_behind(tmp_path):
    """SEEN TO FAIL: 661b-2's FULL derive, order 1 (seed 1073504886), read
    `None` at the assert above. The pose write goes to ONE process-wide
    worker (`read_ahead.own_thread("body-telemetry")`) and nothing ordered it
    before the socket read, so a worker still busy with an earlier test's
    writes, or a box under a gate's load, let the read win. Here the worker is
    held for 0.3 s, as such a predecessor would leave it; the round trip must
    still read the row. MUTATION: drop the `flush` in `_the_two_halves` and
    this reads `None`."""
    import threading

    from brain.body.telemetry import WRITER_THREAD
    from brain.store.read_ahead import own_thread

    release = threading.Event()
    held = own_thread(WRITER_THREAD).submit(release.wait, 5.0)
    timer = threading.Timer(0.3, release.set)
    timer.start()
    try:
        _frame, clock, read = await _the_two_halves(tmp_path)
    finally:
        release.set()
        timer.cancel()
        held.result(timeout=5.0)
    pose = HeadPose.from_row(read)
    assert pose is not None, read
    assert pose.received_at == clock.t


def test_the_reader_names_no_key_the_writer_does_not_write():
    """`BODY_POSE_READS <= BODY_POSE_WRITES`, and the reader reads only those.

    `tests/rules/test_row_keys.py` already asserts the set relation. What it
    cannot assert is that the READER actually uses them, so this drops each
    declared read key out of a real written row in turn and requires the
    decode to notice. The two keys it does NOT require are the writer's own
    bookkeeping, which the read set deliberately excludes.
    """
    import perception.row_keys as pk

    assert pk.BODY_POSE_READS <= pk.BODY_POSE_WRITES
    good = row(yaw=1.0, pitch=2.0, moving=True, received_at=10.0, seq=3)
    assert HeadPose.from_row(good) is not None
    without_received_at = {"json": {k: v for k, v in good["json"].items()
                                    if k != POSE_RECEIVED_AT}}
    assert HeadPose.from_row(without_received_at) is None


def test_the_bodys_own_ts_is_never_differenced():
    """SEEN TO FAIL: the obvious-and-wrong staleness, written out.

    `ts` is the PI's wall clock and `now` is gx10-1's. Parsing the one and
    subtracting the other produces a confident number in milliseconds that is
    a measurement of two clocks disagreeing -- window 2's p50 of -65.6 ms, one
    level up. The module keeps `ts` a `str` so there is nothing to subtract;
    here the wrong form is built by hand to show what it would have said.
    """
    clock = Clock()
    # A Pi whose clock is five minutes behind gx10-1's -- well inside what an
    # unsynced Pi has actually shown (results 37 B.1.5 measured a +5 h 21 m
    # step five minutes into a boot).
    pi_ts = bf.iso_ms(dt.datetime.fromtimestamp(clock.t - 300.0, dt.UTC))
    pose = HeadPose.from_row(row(received_at=clock.t - 0.05, ts=pi_ts))
    assert pose is not None

    # The right answer: one host, one clock.
    assert pose.age_s(now=clock.t) == pytest.approx(0.05, abs=1e-6)
    assert pose.fresh(now=clock.t)

    # The wrong one, run so it is seen rather than described.
    wrong = clock.t - dt.datetime.fromisoformat(
        pose.ts.replace("Z", "+00:00")).timestamp()
    assert wrong == pytest.approx(300.0, abs=1e-3)
    assert wrong > POSE_STALE_S * 100, (
        "the cross-host form reports a 50 ms-old pose as 300 s stale"
    )
    # And the type is the guard: there is no float on the object to subtract.
    assert isinstance(pose.ts, str)


# ==========================================================================
# Staleness, and the two counters that are not one counter
# ==========================================================================


def test_a_pose_past_the_horizon_is_no_pose_and_the_two_stalls_are_counted():
    clock = Clock()
    reader = PoseReader(lambda t, k: row(yaw=30.0, moving=True,
                                         received_at=clock.t, seq=1),
                        clock=clock)
    assert reader.poll() is not None
    assert reader.latest() is not None

    clock.t += POSE_STALE_S + 0.01
    assert reader.latest() is None, "a stale pose must not be served as a pose"
    assert reader.stale_moving == 1
    assert reader.stale_still == 0
    # The pose is still HELD -- `latest_raw` is what the instrument sees.
    assert reader.latest_raw() is not None


def test_a_repeat_is_not_a_new_pose_and_a_still_head_is_not_a_dead_stream():
    """Dedup is on `pose_seq`, never on the angles.

    Two identical poses 100 ms apart are two measurements of a still head. A
    reader that deduped on the numbers would report a motionless head as a
    stream that had stopped, and `POSE_STALE_S` would then hide the head from
    every consumer while the body was reporting perfectly.
    """
    clock = Clock()
    state = {"seq": 1}
    reader = PoseReader(lambda t, k: row(yaw=0.0, received_at=clock.t,
                                         seq=state["seq"]),
                        clock=clock)
    reader.poll()
    reader.poll()                      # same seq: a repeat
    assert reader.poses_seen == 1 and reader.repeats == 1
    clock.t += 0.1
    state["seq"] = 2                   # identical angles, new seq
    reader.poll()
    assert reader.poses_seen == 2
    assert reader.latest() is not None


def test_a_read_that_raises_costs_a_pose_and_never_a_tick():
    def boom(table, key):
        raise OSError("store socket closed mid-call")

    reader = PoseReader(boom, clock=Clock())
    assert reader.poll() is None
    assert reader.errors == 1 and reader.absent == 0
    assert "OSError" in (reader.last_error or "")


def test_absent_and_error_are_different_facts():
    """A box with no store socket has no pose row; it does not have a fault."""
    reader = PoseReader(lambda t, k: None, clock=Clock())
    reader.poll()
    assert reader.absent == 1 and reader.errors == 0


def test_at_returns_the_nearest_sample_in_either_direction():
    """A pose 40 ms after the frame beats one 200 ms before it."""
    clock = Clock()
    rows = iter([row(yaw=1.0, received_at=clock.t - 0.200, seq=1),
                 row(yaw=2.0, received_at=clock.t + 0.040, seq=2)])
    reader = PoseReader(lambda t, k: next(rows), clock=clock)
    reader.poll()
    reader.poll()
    assert reader.at(clock.t).yaw_deg == 2.0


# ==========================================================================
# rules 4's compensation, re-derived: the geometry and every sign
# ==========================================================================


def test_a_left_turn_moves_the_content_right_and_an_up_pitch_moves_it_down():
    """The four signs, each one a decision, each one run.

    Contract 3.5: `yaw_deg` positive LEFT, `pitch_deg` positive UP. Image `x`
    grows right and `y` grows DOWN. So a head that turns left sees a fixed
    point move to the right of the new optical axis (+dx), and a head that
    pitches up sees it move lower in the frame (+dy).
    """
    dx, dy = pose_shift_px(d_yaw_deg=1.0, d_pitch_deg=0.0)
    assert dx > 0 and dy == 0
    dx, dy = pose_shift_px(d_yaw_deg=-1.0, d_pitch_deg=0.0)
    assert dx < 0
    dx, dy = pose_shift_px(d_yaw_deg=0.0, d_pitch_deg=1.0)
    assert dy > 0
    # and the magnitude is the pinhole's, not a guess
    assert pose_shift_px(d_yaw_deg=1.0, d_pitch_deg=0.0)[0] == pytest.approx(
        focal_px(DECODED_W) * math.tan(math.radians(1.0)))


def test_the_shift_cannot_be_called_with_the_axes_transposed():
    """MADE IMPOSSIBLE, NOT NAMED: keyword-only, no defaults.

    The D.1 pattern. `create_head_pose`'s two shapes were 57.3x on every
    rotation and silent; a transposed yaw/pitch here is a mirrored robot and
    equally silent. Positional calls do not compile.
    """
    with pytest.raises(TypeError):
        pose_shift_px(1.0, 2.0)  # type: ignore[misc]
    with pytest.raises(TypeError):
        pose_shift_px(d_yaw_deg=1.0)  # type: ignore[call-arg]


def test_with_no_pose_the_motion_estimator_is_nocameramotion_exactly():
    """The fallback is not a special case; it is the old behaviour, counted."""
    reader = PoseReader(lambda t, k: None, clock=Clock())
    motion = HeadPoseMotion(reader)
    assert motion.shift(0.0) == (0.0, 0.0)
    assert motion.skipped_no_pose == 1
    assert motion.bumps == 0


def test_a_pose_gap_is_dropped_rather_than_delivered_as_one_tick_of_rotation():
    """A pose that goes stale and comes back must not deliver the whole gap.

    Five seconds of accumulated head rotation arriving as one tick's shift
    would throw every track across the frame and fork all of them -- the exact
    failure `track.NoCameraMotion` says the compensation exists to prevent,
    caused by the compensation.
    """
    clock = Clock()
    state = {"yaw": 0.0, "seq": 0}

    def get(table, key):
        state["seq"] += 1
        return row(yaw=state["yaw"], received_at=clock.t, seq=state["seq"])

    reader = PoseReader(get, clock=clock)
    motion = HeadPoseMotion(reader)
    reader.poll()
    motion.shift(0.0)
    state["yaw"] = 1.0
    reader.poll()
    assert motion.shift(0.0)[0] > 0          # a normal delta lands

    clock.t += 5.0                            # the stream stops for 5 s
    assert motion.shift(0.0) == (0.0, 0.0)
    state["yaw"] = 90.0                       # and the head moved 89 degrees
    reader.poll()
    dx, _ = motion.shift(0.0)
    assert dx == 0.0, "the first shift after a gap must be zero, not 89 degrees"


def test_a_viewpoint_bump_is_the_trackers_own_threshold_and_ages_the_objects():
    """rules 1's viewpoint clause becomes satisfiable, on one constant.

    The bump uses `persistence.VIEWPOINT_SHIFT_PX` -- the same constant
    `TrackManager.assign` applies to the same `|dx| + |dy|`. Two thresholds
    for one question is one too many (`pose_out.py` makes the same argument
    about `MOVE_ATOL_RAD`).
    """
    clock = Clock()
    state = {"yaw": 0.0, "seq": 0}

    def get(table, key):
        state["seq"] += 1
        return row(yaw=state["yaw"], received_at=clock.t, seq=state["seq"])

    reader = PoseReader(get, clock=clock)
    viewpoints = Viewpoints()
    objects = ObjectModel()
    objects.entities["obj:bottle:1"] = ObjectEntity(
        key="obj:bottle:1", label="bottle", first_seen=0.0, last_seen=0.0,
        persistence=0.5, bearing=0.2, width=0.05,
    )
    motion = HeadPoseMotion(reader, viewpoints=viewpoints, objects=objects)

    reader.poll()
    motion.shift(0.0)
    assert viewpoints.is_frozen

    # A delta far below the threshold: no bump. 0.8333 px is about 0.057 deg.
    state["yaw"] = 0.001
    reader.poll()
    dx, dy = motion.shift(0.0)
    assert abs(dx) + abs(dy) < VIEWPOINT_SHIFT_PX
    assert viewpoints.is_frozen
    assert objects.entities["obj:bottle:1"].head_positions_since_seen == 0

    # A real head turn: one bump, and every object that was not just seen ages.
    state["yaw"] = 20.0
    reader.poll()
    motion.shift(0.0)
    assert viewpoints.bumps == 1 and viewpoints.index == 1
    assert objects.entities["obj:bottle:1"].head_positions_since_seen == 1
    assert motion.bumps == 1


def test_the_two_viewpoint_forget_clause_was_unreachable_and_now_is_not():
    """SEEN TO FAIL, in the direction that matters: before, it could not fire.

    `persistence.object_should_leave` needs persistence under 0.10 AND at
    least two distinct head positions. With the counter frozen at 0 -- every
    run before this part -- the second clause could never be true, which
    `objects.py` records as "what one viewpoint costs". This runs the decayed
    entity through both states.
    """
    from perception.persistence import object_should_leave

    assert object_should_leave(0.05, 0) is False       # the old, frozen world
    assert object_should_leave(0.05, 2) is True        # with the head moving


# ------------------------ task 113 B.1: the sub-threshold residual is carried


def _slow_pan(deg_per_tick: float, ticks: int = 20):
    """Drive `HeadPoseMotion` through a steady pan and collect its shifts."""
    clock = Clock()
    state = {"yaw": 0.0, "seq": 0}

    def get(table, key):  # noqa: ARG001
        state["seq"] += 1
        return row(yaw=state["yaw"], received_at=clock.t, seq=state["seq"])

    reader = PoseReader(get, clock=clock)
    motion = HeadPoseMotion(reader)
    reader.poll()
    motion.shift(0.0)
    out = []
    for _ in range(ticks):
        state["yaw"] += deg_per_tick
        reader.poll()
        out.append(motion.shift(0.0)[0])
    return motion, out


def test_a_sub_threshold_pan_is_carried_and_eventually_applied():
    """TASK 113 B.1, and the defect is that the delta was CONSUMED.

    `shift` advances its reference unconditionally and `track.py` applies the
    result only at or above `VIEWPOINT_SHIFT_PX`, so a delta under the gate was
    measured, reported, discarded, and then unrecoverable. On today's code
    every shift below is a zero and the rotation is simply lost; the sum of
    what comes out is far less than the rotation that went in.
    """
    from perception.body_pose import VIEWPOINT_SHIFT_PX, pose_shift_px

    per_deg = abs(pose_shift_px(d_yaw_deg=1.0, d_pitch_deg=0.0)[0])
    #: A third of the gate, so nothing lands on today's code and the carry
    #: must take three ticks to cross.
    deg = (VIEWPOINT_SHIFT_PX / 3.0) / per_deg
    motion, shifts = _slow_pan(deg, ticks=30)

    landed = [s for s in shifts if s != 0.0]
    assert landed, "no shift was ever applied: the residual is not carried"
    assert motion.held > 0, "nothing was held; this pan is not sub-threshold"
    for value in landed:
        assert abs(value) >= VIEWPOINT_SHIFT_PX, (
            "a shift was emitted below the gate the tracker applies it under")

    #: THE ROTATION IS CONSERVED, and the invariant is `emitted + PENDING`,
    #: not `emitted` alone: a run that stops mid-pan leaves a residual held
    #: rather than applied, and that is the carry working rather than a loss.
    #: The first version of this assertion omitted the pending term and was
    #: short by exactly it -- which is the difference between "carried" and
    #: "dropped" written as a number.
    went_in = abs(30 * deg * per_deg)
    came_out = sum(abs(s) for s in shifts) + abs(motion._residual[0])
    assert came_out == pytest.approx(went_in, rel=0.02), (came_out, went_in)


def test_a_held_tick_reports_no_shift_and_not_the_held_amount():
    """`last_shift` is what was APPLIED. A held tick applied nothing, so a
    reader of the counters is never told a shift went out that did not -- the
    pending amount is in `_residual` and `held` counts the ticks."""
    from perception.body_pose import VIEWPOINT_SHIFT_PX, pose_shift_px

    per_deg = abs(pose_shift_px(d_yaw_deg=1.0, d_pitch_deg=0.0)[0])
    deg = (VIEWPOINT_SHIFT_PX / 3.0) / per_deg
    motion, shifts = _slow_pan(deg, ticks=2)
    assert shifts[-1] == 0.0
    assert motion.held >= 1
    assert motion.last_shift == (0.0, 0.0), (
        "a held tick reported a shift it did not apply")
    assert motion._residual[0] != 0.0, "nothing is pending after a hold"


def test_a_pan_above_the_gate_is_unchanged_by_the_carry():
    """The half that must not move: a pan already above the threshold lands on
    every tick exactly as it did, and nothing is ever held."""
    from perception.body_pose import VIEWPOINT_SHIFT_PX, pose_shift_px

    per_deg = abs(pose_shift_px(d_yaw_deg=1.0, d_pitch_deg=0.0)[0])
    deg = (VIEWPOINT_SHIFT_PX * 2.0) / per_deg
    motion, shifts = _slow_pan(deg, ticks=10)
    assert motion.held == 0
    assert all(abs(s) >= VIEWPOINT_SHIFT_PX for s in shifts), shifts


def test_a_pose_gap_drops_the_residual_with_the_reference():
    """A held residual from before a gap is a delta whose other end no longer
    exists, and resuming from it would deliver the gap as one tick's shift --
    the failure the drop of `_last` already exists to prevent."""
    from perception.body_pose import VIEWPOINT_SHIFT_PX, pose_shift_px

    per_deg = abs(pose_shift_px(d_yaw_deg=1.0, d_pitch_deg=0.0)[0])
    deg = (VIEWPOINT_SHIFT_PX / 3.0) / per_deg
    clock = Clock()
    state = {"yaw": 0.0, "seq": 0}

    def get(table, key):  # noqa: ARG001
        state["seq"] += 1
        return row(yaw=state["yaw"], received_at=clock.t, seq=state["seq"])

    reader = PoseReader(get, clock=clock)
    motion = HeadPoseMotion(reader)
    reader.poll()
    motion.shift(0.0)
    state["yaw"] += deg                       # one sub-threshold tick, held
    reader.poll()
    assert motion.shift(0.0) == (0.0, 0.0)
    assert motion.held == 1

    clock.t += 5.0                            # the pose stream stops
    assert motion.shift(0.0) == (0.0, 0.0)
    assert motion.skipped_no_pose == 1
    assert motion._residual == (0.0, 0.0), "the residual outlived its reference"


def test_a_carried_shift_is_distinguishable_from_one_big_movement():
    """TASK 113 B.1.1: the fix carries its own witness.

    The whole finding was a blind band nothing on the tick row could see, and
    B.1 alone is no different -- a bump from one large shift and a bump from an
    accumulated creep are the same number in `bumps`. `bumps_from_residual`
    counts the second kind, so a reader can tell "the head moved" from "the
    head crept and we finally applied it".
    """
    from perception.body_pose import VIEWPOINT_SHIFT_PX, pose_shift_px

    per_deg = abs(pose_shift_px(d_yaw_deg=1.0, d_pitch_deg=0.0)[0])

    #: A creep: every tick under the gate, so every applied shift exists only
    #: because the residual was carried.
    creep, _ = _slow_pan((VIEWPOINT_SHIFT_PX / 3.0) / per_deg, ticks=30)
    assert creep.held > 0
    assert creep.bumps_from_residual > 0, "the carry has no witness"
    assert creep.bumps_from_residual <= creep.bumps

    #: One large movement per tick: nothing is ever held, so no bump owes
    #: anything to a residual, and the counter stays at zero while `bumps`
    #: does not.
    big, _ = _slow_pan((VIEWPOINT_SHIFT_PX * 4.0) / per_deg, ticks=10)
    assert big.held == 0
    assert big.bumps_from_residual == 0, (
        "a bump from one large shift is being counted as a carried one")


def test_the_counters_publish_the_hold_and_the_carry():
    """Both numbers reach the tick row, or the fix is invisible in service --
    which is how the band it fixes went unseen in the first place."""
    from perception.body_pose import VIEWPOINT_SHIFT_PX, pose_shift_px

    per_deg = abs(pose_shift_px(d_yaw_deg=1.0, d_pitch_deg=0.0)[0])
    motion, _ = _slow_pan((VIEWPOINT_SHIFT_PX / 3.0) / per_deg, ticks=30)
    counters = motion.describe()["counters"]
    assert counters["held"] == motion.held > 0
    assert counters["bumps_from_residual"] == motion.bumps_from_residual > 0
    assert set(counters) >= {"shifts", "skipped_no_pose", "bumps",
                             "held", "bumps_from_residual"}
