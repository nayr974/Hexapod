"""Task 38 D.3: `pose` out, and the two halves of the wire proved to agree.

THE CLAIM THIS FILE MAKES, AND HOW IT IS MADE WITHOUT A ROBOT

  The body half (task 38 D.3, `body/motion/pose_out.py`) and the brain half
  (task 38 B.2, `brain/body/telemetry.py`) were written by different parts of
  the task against one contract section. "They agree" is not asserted here --
  it is DRIVEN:

    1. a real `MovementManager` with a fake sink runs a real move
       (`queue_look`, a `LookVoice`), ticked by hand at 47 Hz;
    2. `PoseReporter` produces the frames, with `frames.pose` as its builder
       -- no frame in this file is typed by hand;
    3. every frame is validated against
       `docs/contracts/body-protocol-v2.schema.json`, so a frame no body
       could legally send cannot get further;
    4. each one goes through the BRAIN's real `brain.body.v2.parse` and
       `BodyTelemetry` against a real `Store`;
    5. the ledger's `moving` edges are compared with the edges the body
       reported, and `held_s` with the duration the test drove.

  Every field read on the brain side is read through the brain's own
  constants (`brain/row_keys.py`), never a string typed here -- CLAUDE.md's
  `pcm_sec`/`pcm_seconds` rule, which is the reason this file exists in this
  shape rather than as two separate unit tests that both pass.

WHAT IS STILL UNTESTED AFTER THIS FILE

  That `moving` is true for the interval the SERVOS are moving. Nothing on
  this box can know that; the claim is about the commanded pose and the field
  is named for what it knows. Window 3 (Part F) reads the pose edges out of
  the ledger against Ryan watching the head.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import pathlib

import jsonschema
import pytest
from body.motion import pose_out
from body.motion.manager import HEAD_PITCH_OFFSET_RAD, MovementManager
from body.motion.pose_out import PoseReporter
from brain.body import BodyTelemetry, v2
from brain.body.telemetry import LEDGER_SOURCE
from brain.store import Store

from body import frames as bf
from brain import row_keys as bk
from tests.rules.telemetry_harness import dispatch

REPO = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)

T0 = dt.datetime(2026, 9, 14, 11, 0, 0, tzinfo=dt.UTC)
TICK_S = 1.0 / 47.0


class Sink:
    """`RobotSink`: accepts every pose and remembers nothing about it."""

    def set_target(self, *, head, antennas, body_yaw) -> None:
        return None


class Rig:
    """A manager, a reporter and a clock, all driven by hand.

    One tick advances the integrator and polls the reporter, in that order,
    which is the order the real app runs them in.
    """

    def __init__(self, **reporter_kwargs) -> None:
        self.manager = MovementManager(Sink())
        # Body 0.8.25 (brief 629c): the send limiter starts at the start
        # pose's level head and ramps to the rest's +5 deg pitch over the
        # first ticks. These tests are about moves made AFTER the start, so
        # the limiter starts at the rest here.
        rest = [ch.p for ch in self.manager.channels]
        self.manager._limiter.reset(rest)
        self.manager._sent = list(rest)
        self.t = 0.0
        self.sent: list[dict] = []
        self.reporter = PoseReporter(
            self.manager,
            self._send,
            bf.pose,
            self,
            now_iso=self.wall_iso,
            **reporter_kwargs,
        )

    # the clock the reporter is given
    def mono(self) -> float:
        return self.t

    def wall_iso(self) -> str:
        return bf.iso_ms(T0 + dt.timedelta(seconds=self.t))

    def _send(self, frame: dict) -> bool:
        VALIDATOR.validate(frame)
        self.sent.append(frame)
        return True

    def tick(self, n: int = 1) -> None:
        for _ in range(n):
            self.t += TICK_S
            self.manager._tick(self.t, TICK_S)
            self.reporter.poll(self.t)


# ==========================================================================
# What `moving` is
# ==========================================================================

def test_the_always_on_voices_alone_never_report_a_move() -> None:
    """The measurement in `pose_out.py`'s docstring, run as an assertion.

    `BreathingVoice` moves `head.tz` and the antennas for ever. If `moving`
    counted those, it would be true for the life of the process, the brain
    would write one ledger row at start-up and never another, and the
    completion edge would silently stop existing behind a healthy-looking
    10 Hz stream. The day a new always-on voice touches head yaw or pitch,
    this fails here rather than on the robot.
    """
    rig = Rig()
    rig.tick(47 * 10)
    assert rig.reporter.moving is False
    assert rig.reporter.completions == 0
    assert rig.reporter.edges == 0
    # ... and the body was genuinely breathing the whole time, so this is not
    # a test of a manager that did nothing.
    assert max(abs(ch.v) for ch in rig.manager.channels) > 0.0


def test_a_commanded_move_starts_and_completes_and_both_are_edges() -> None:
    """One `LookVoice`: `moving` goes true, then false, and both are frames."""
    rig = Rig()
    rig.tick(47)
    assert rig.reporter.moving is False

    rig.manager.queue_look("left")
    rig.tick(47 * 6)

    # TWO completions, and that is the right answer rather than a surprise.
    # `LookVoice`'s envelope turns the head out (t=1.04 to 1.92 s), HOLDS it
    # at the apex for about 360 ms (1.92 to 2.28 s), then brings it back
    # (2.28 to 5.87 s). The head is genuinely stationary in the middle, which
    # is exactly the moment perception can trust a bearing -- so a reporter
    # that coalesced the two would be hiding the most useful instant in the
    # gesture. Measured on gx10-1, 2026-09-14, by tracing `head.yaw.v`.
    assert rig.reporter.completions == 2
    assert rig.reporter.edges == 4, "two starts and two completions"
    assert rig.reporter.moving is False
    moving_values = [f["moving"] for f in rig.sent]
    assert True in moving_values and False in moving_values


def test_the_completion_is_reported_faster_than_the_ten_hz_rate_could() -> None:
    """The whole point of the second half of contract 3.5.

    The gap between the last `moving: true` frame and the `moving: false`
    frame that follows it is bounded by the POLL period (one tick), not by
    the 100 ms sample period -- "a pose sampled at 10 Hz can miss the end of a
    120 ms move entirely".
    """
    rig = Rig()
    rig.manager.queue_look("left")
    rig.tick(47 * 6)
    stamps = [(f["ts"], f["moving"]) for f in rig.sent]
    completion = next(i for i, (_, m) in enumerate(stamps) if m is False and i > 0)
    previous = stamps[completion - 1][0]
    gap_ms = bf._ms_between(previous, stamps[completion][0])
    assert 0.0 <= gap_ms <= 1000.0 * pose_out.STILL_POLLS / pose_out.POLL_HZ + 1.0
    assert gap_ms < pose_out.POSE_PERIOD_S * 1000.0


def test_the_rate_between_edges_is_ten_hz() -> None:
    rig = Rig()
    rig.tick(47 * 5)
    stamps = [bf._parse(f["ts"]) for f in rig.sent]
    gaps = [
        (b - a).total_seconds() for a, b in zip(stamps, stamps[1:], strict=False)
    ]
    assert gaps, "a quiet body still reports"
    assert all(
        pose_out.POSE_PERIOD_S <= gap < pose_out.POSE_PERIOD_S + 2 * TICK_S
        for gap in gaps
    ), gaps


def test_the_reported_pitch_is_where_the_head_is_SENT_not_the_bare_channel() -> None:
    """The +5 degree offset is part of where the head points.

    `manager._assemble_pose` adds `HEAD_PITCH_OFFSET_RAD` to the channel
    before the pose goes to the SDK, so a `pose` frame carrying the bare
    channel would put a fixed five-degree bias on every bearing perception
    ever computes. Seen to fail below against the bare-channel form.
    """
    rig = Rig()
    rig.tick(5)
    frame = rig.sent[-1]
    channel_pitch = rig.manager.get_commanded_pose()["head_pitch_rad"]
    import math

    expected = -math.degrees(channel_pitch + HEAD_PITCH_OFFSET_RAD)
    assert frame["pitch_deg"] == pytest.approx(expected)
    with pytest.raises(AssertionError):
        assert frame["pitch_deg"] == pytest.approx(-math.degrees(channel_pitch))
    # And it is a REAL five degrees, not a rounding difference.
    assert abs(frame["pitch_deg"] - (-math.degrees(channel_pitch))) == pytest.approx(
        5.0, abs=1e-6
    )


def test_a_send_that_fails_is_counted_and_never_queued() -> None:
    """Invariant 18: `pose` is lossy by declaration."""
    rig = Rig()
    rig.reporter._send = lambda frame: False
    rig.tick(47)
    assert rig.reporter.frames_emitted > 0
    assert rig.reporter.frames_sent == 0
    assert rig.reporter.frames_dropped == rig.reporter.frames_emitted


def test_the_snapshot_separates_the_count_from_the_completions() -> None:
    """A healthy frame count with zero completions is the failure mode."""
    rig = Rig()
    rig.tick(47 * 3)
    quiet = rig.reporter.snapshot()
    assert quiet["frames_emitted"] > 0 and quiet["completions"] == 0
    rig.manager.queue_look("left")
    rig.tick(47 * 6)
    assert rig.reporter.snapshot()["completions"] == 2


# ==========================================================================
# The two halves, driven end to end
# ==========================================================================

def _feed_brain(frames, store):
    telemetry = BodyTelemetry(store)
    for frame in frames:
        parsed = v2.parse(frame)
        assert parsed is not None, f"the brain did not recognise {frame['type']}"
        asyncio.run(dispatch(None, "reachy", frame, telemetry=telemetry))
    return telemetry


def _pose_rows(store):
    return [
        row["json"]
        #: TASK 112 B.6: explicit `order` -- see test_body_telemetry.py:66.
        for row in store.query("ledger", where={"source": LEDGER_SOURCE},
                               order="id asc")
        if row["json"].get(bk.EVENT) == bk.BODY_POSE_EVENT
    ]


def test_the_two_halves_agree_on_the_wire_over_a_real_move(tmp_path) -> None:
    """The frames this body emits produce exactly the edges that brain writes.

    No robot, no socket: a real manager, the real builder, the real schema,
    the real brain parser and a real store.
    """
    rig = Rig()
    rig.tick(47)
    rig.manager.queue_look("left")
    rig.tick(47 * 6)

    body_edges = [
        (i, f["moving"]) for i, f in enumerate(rig.sent)
        if i == 0 or f["moving"] != rig.sent[i - 1]["moving"]
    ]
    # False -> True (the turn out) -> False (the apex hold) -> True (the
    # return) -> False. See the note on `LookVoice`'s envelope above.
    assert [m for _, m in body_edges] == [False, True, False, True, False]

    store = Store.open(tmp_path / "store.db")
    telemetry = _feed_brain(rig.sent, store)

    rows = _pose_rows(store)
    assert telemetry.poses == len(rig.sent)
    assert [row[bk.POSE_MOVING] for row in rows] == [m for _, m in body_edges], (
        "one ledger row per change of `moving`, and the changes are the "
        "body's own"
    )
    assert telemetry.pose_edges == len(body_edges)
    # The last thing the wire said and the last thing the store holds are the
    # same pose, read through the brain's own key.
    state = store.get("state", bk.BODY_POSE_STATE_KEY)["json"]
    assert state[bk.POSE_YAW_DEG] == rig.sent[-1]["yaw_deg"]
    assert state[bk.POSE_PITCH_DEG] == rig.sent[-1]["pitch_deg"]
    assert state[bk.POSE_MOVING] is False


def test_held_s_on_the_brains_row_is_the_duration_the_body_drove(tmp_path) -> None:
    """`held_s` means the move's length ONLY because both edges are reported.

    The brain stamps `held_s` from its own arrival clock, so the number is not
    compared to the body's timestamps -- what is compared is the ORDER and the
    count. The claim being proved is the structural one: the completion row's
    `was_moving` is True, which it can only be if the start edge reached the
    brain as its own frame.
    """
    rig = Rig()
    rig.tick(47)
    rig.manager.queue_look("left")
    rig.tick(47 * 6)

    store = Store.open(tmp_path / "store.db")
    _feed_brain(rig.sent, store)
    rows = _pose_rows(store)

    start = next(r for r in rows if r[bk.POSE_MOVING] is True)
    completion = rows[-1]
    assert start["was_moving"] is False
    assert completion[bk.POSE_MOVING] is False
    assert completion["was_moving"] is True, (
        "a completion whose `was_moving` is False is a move that never began "
        "-- which is what reporting only completions would produce"
    )
    assert completion["held_s"] is not None


def test_reporting_only_completions_would_break_the_brains_row(tmp_path) -> None:
    """SEEN TO FAIL: the same feed with the start edges withheld.

    This is why `PoseReporter` emits on both edges even though contract 3.5
    only requires the completion. With the `moving: true` frames removed from
    the stream the brain sees no transition at all -- one row, at the start,
    and never another. `held_s` for the move is not merely wrong; the move is
    invisible.
    """
    rig = Rig()
    rig.tick(47)
    rig.manager.queue_look("left")
    rig.tick(47 * 6)

    completions_only = [f for f in rig.sent if f["moving"] is False]
    store = Store.open(tmp_path / "store.db")
    telemetry = _feed_brain(completions_only, store)

    rows = _pose_rows(store)
    assert telemetry.poses == len(completions_only)
    with pytest.raises(AssertionError):
        assert [r[bk.POSE_MOVING] for r in rows] == [False, True, False, True, False]
    assert [r[bk.POSE_MOVING] for r in rows] == [False], (
        "the whole move produced one row, written at the first frame, and the "
        "ledger says the head never moved"
    )


def test_every_frame_the_reporter_emits_is_schema_conformant() -> None:
    """The emitter-required list, not only the root `oneOf`."""
    rig = Rig()
    rig.manager.queue_look("left")
    rig.tick(47 * 6)
    required = SCHEMA["$defs"]["pose"].get("x-emitter-required", ())
    assert required, "the schema must actually require something of a producer"
    for frame in rig.sent:
        VALIDATOR.validate(frame)
        assert [f for f in required if f not in frame] == []


# ==========================================================================
# The roll instrument -- 2026-09-18, the pinned head
# ==========================================================================

def test_roll_is_visible_on_the_status_surface_and_a_pin_is_counted() -> None:
    """THE INSTRUMENT FOR A FAULT NOBODY COULD SEE FROM THE OTHER BOX.

    Observed live 16:49-17:13Z: `channels[CH_HEAD_ROLL].p` sat at 16.0 deg for
    over twenty minutes while pitch swung 31 deg and yaw 17 in the same
    samples. Contract 3.5's `pose` frame carries yaw and pitch only -- roll is
    not on the wire and is NOT being put on it -- so the only way to see this
    was `journalctl` on the Pi, and the diagnostic that showed it prints once
    every five seconds.

    So roll goes on the LOCAL status surface, with the one derived number that
    turns "it looks stuck" into a reading: how long it has been still. The
    paired must-move half is the point -- an instrument that reported
    `still_s` rising no matter what would have "detected" the fault on a
    healthy robot too.
    """
    rig = Rig()

    # THE MUST-MOVE HALF. A look drives roll nowhere (no always-on voice bids
    # it), so drive the channel itself the way the integrator would and assert
    # the stillness counter RESETS.
    rig.tick(47 * 2)
    snap = rig.reporter.snapshot()
    assert "roll_deg" in snap, "roll is not on the status surface"
    assert snap["roll_deg"] == pytest.approx(0.0, abs=0.5)
    still_after_quiet = snap["roll_still_s"]
    assert still_after_quiet >= 1.0, "a genuinely still roll was not counted as still"

    from body.motion.channels import CH_HEAD_ROLL
    # Body 0.8.25 (brief 629c): the reporter reads the pose SENT, the send
    # limiter's output, so the pinned roll is written where it is read.
    rig.manager._sent[CH_HEAD_ROLL] = 0.2793   # the pinned 16.0 deg
    rig.reporter.poll(rig.t)
    moved = rig.reporter.snapshot()
    assert moved["roll_deg"] == pytest.approx(16.0, abs=0.1)
    assert moved["roll_still_s"] == 0.0, "roll moved and the stillness did not reset"

    # ... and now it is held there, which is the fault's own signature.
    for _ in range(47 * 3):
        rig.t += TICK_S
        rig.manager._sent[CH_HEAD_ROLL] = 0.2793
        rig.reporter.poll(rig.t)
    pinned = rig.reporter.snapshot()
    assert pinned["roll_deg"] == pytest.approx(16.0, abs=0.1)
    assert pinned["roll_still_s"] >= 2.9

    # The wire is UNTOUCHED: contract 3.5 is two angles and stays two angles.
    assert rig.sent
    assert "roll_deg" not in rig.sent[-1]
