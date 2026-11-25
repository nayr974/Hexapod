"""`pose` out: 10 Hz, and on every commanded move's completion (contract 3.5).

TASK 38 D.3. **The completion is the half that matters**, and the contract
says so in as many words: "a pose sampled at 10 Hz can miss the end of a
120 ms move entirely, and the end of a move is the moment perception's
compensation needs." A pose stream without completions cannot tell you a move
finished; it can only tell you where the head was at ten arbitrary instants a
second.

WHAT `moving` IS, DECIDED AGAINST THE REAL MOTION CODE

  Contract 3.5: "true while a commanded move is in flight". Three words in
  that sentence do work.

  COMMANDED, not measured. Nothing in this package can ask a servo where it
  is. `health.py` already spells this distinction -- `sends_acknowledged` is
  called `acknowledged` and not `landed` because "the SDK call returned ...
  is not the same as a servo having moved". `moving` is the same kind of
  claim: the tick is still issuing new head rotations. It is named after what
  it knows.

  A MOVE, not a sway. `moving` is computed over the two channels this frame
  reports -- head yaw and head pitch -- and nothing else. `BreathingVoice`
  moves `head.tz` and the antennas continuously and for ever; a `moving` that
  included them would be true for the life of the process, the brain would
  write one ledger row at start-up and never another, and the completion
  edge -- the whole point of this module -- would never fire. That failure
  would look exactly like a healthy 10 Hz stream.

  MEASURED, so it is not a guess: 30 s of the nine always-on voices with no
  command at all, after a 2 s settle, on gx10-1 on 2026-09-14 --

      peak |head.yaw.v|   = 0.000000 rad/s
      peak |head.pitch.v| = 0.000000 rad/s
      peak |any channel|  = 0.262214 rad/s      <- breathing, tz and antennas

  `test_the_always_on_voices_alone_never_report_a_move` runs that measurement
  as an assertion, so the day a new always-on voice touches head yaw the
  completion edge does not quietly stop existing.

  IN FLIGHT, which is a threshold, and the threshold is NOT a new number.
  `manager._CHANNEL_QUIET_ATOL` is `1e-3` rad: the manager's own answer to
  "has this channel moved enough to be worth sending". Below it the tick
  skips the pose build entirely. So "in flight" is "the commanded head
  rotation changed by at least that much since the last poll" -- the same
  question the tick asks itself, asked at the same tolerance. Inventing a
  second threshold here would be two numbers that have to agree.

WHY A POLLER AND NOT A HOOK IN THE TICK

  The exact edge is on the tick thread, and a callback there would be free.
  It is not taken, for two reasons: `manager._tick` is D.1's lifted hot path
  and this task does not need to touch it, and a reporter that lives outside
  the thread it measures is the discipline `health.StallWatch` keeps ("the
  instrument that survives the fault it watches for"). The cost is bounded
  and stated: the poller runs at the tick rate, so a completion is reported
  at most one poll late -- about 21 ms at 47 Hz, inside the 120 ms move the
  contract is worried about, and an order of magnitude better than the 100 ms
  the 10 Hz rate alone would give.

WHY BOTH EDGES AND NOT ONLY THE COMPLETION

  The contract requires the completion. This emits on the START edge too,
  because of what the other half of the wire does with it: `brain/body/
  telemetry.py` writes **one ledger row per change of `moving`**, carrying
  `held_s`, the duration of the state that just ended. If the body reported
  only completions, a start that the 10 Hz sampler happened to miss would
  make the next row read `moving: false, was_moving: false` -- a completion
  of a move that never began, with a `held_s` covering the still period AND
  the move. Reporting both edges is what makes the brain's `held_s` the
  duration of the move.

HOW THE TWO HALVES WERE VERIFIED TO AGREE WITHOUT A ROBOT

  `tests/rules/test_body_pose_out.py` drives a real `MovementManager` with a
  fake sink, takes the frames THIS module emits, validates each against
  `docs/contracts/body-protocol-v2.schema.json`, feeds them through the
  brain's real `brain.body.v2.parse` and `BodyTelemetry` against a real
  `Store`, and asserts the ledger's `moving` edges are exactly the edges the
  body reported, with `held_s` matching the move it drove. No frame in that
  test is typed by hand: every one comes out of this module and every field
  read on the brain side is read by the brain's own constant.

UNTESTED UNTIL THE ROBOT

  That `moving` is true for the same interval the servos are actually in
  motion. It cannot be: the daemon reports nothing back. The claim this
  module makes is about the commanded pose and it is spelled that way.
"""

from __future__ import annotations

import logging
import math
import threading
from typing import Any

from ..frames import iso_ms as frames_iso_ms
from ..frames import measured_pose
from .headframe import commanded_pitch_rad, from_channels
from .integrator import TARGET_HZ
from .manager import _CHANNEL_QUIET_ATOL, HEAD_PITCH_OFFSET_RAD

log = logging.getLogger(__name__)

#: Contract 3.5: "at 10 Hz, and on every commanded move's completion".
POSE_PERIOD_S = 0.1

#: How often the mover is looked at. One tick, so a completion is at most one
#: tick late. NOT a rate the wire ever sees -- the wire sees 10 Hz plus edges.
POLL_HZ = TARGET_HZ

#: The manager's own dedup tolerance, re-exported rather than re-chosen. See
#: the module docstring: two thresholds that must agree is one too many.
MOVE_ATOL_RAD = _CHANNEL_QUIET_ATOL

#: BRIEF 639: THE MEASURED HEAD, ITS RATE AND ITS LAG. The reading is
#: `get_current_head_pose()`: on the robot the SDK's websocket client's last
#: `head_pose` message (`reachy_mini/io/ws_client.py`), which the daemon
#: publishes from every pass of its control loop -- motors read, forward
#: kinematics, publish -- at `control_loop_frequency = 50.0` Hz
#: (`daemon/backend/robot/backend.py`, read on the Pi, SDK in
#: `/venvs/mini_daemon`). The message carries no time, so its age when this
#: reporter reads it is between 0 and one loop period (20 ms) plus a
#: loopback websocket hop; `MEASURED_LAG_MS` is the middle of that, half a
#: period, and is what `age_ms` says. It is read when a frame is built, so
#: the measurement travels at the frame's rate (10 Hz plus the edges), and
#: perception interpolates between consecutive frames to a camera frame's
#: instant (`perception/body_pose.py:PoseReader.frame_pose`).
MEASURED_RATE_HZ = 50.0
MEASURED_LAG_MS = 0.5 * 1000.0 / MEASURED_RATE_HZ

#: Consecutive quiet polls before a move is called finished. Two, about
#: 42 ms: one quiet poll inside a slow move must not report a completion that
#: has not happened, and waiting longer would blunt the edge this exists for.
#: Going TRUE is immediate -- one poll over the tolerance -- because a late
#: start edge costs the brain's `held_s` its meaning.
STILL_POLLS = 2


class PoseReporter(threading.Thread):
    """Contract 3.5's producer. `send(frame) -> bool`, and False is fine.

    Invariant 18: `pose` is lossy by declaration. A frame that could not be
    sent is a frame that did not arrive and is never queued -- the next one
    is 100 ms away and carries the same two angles. The EDGE is the exception
    worth stating: a completion that could not be sent is genuinely lost, and
    `frames_dropped` counts it rather than letting the stream look complete.
    """

    def __init__(
        self,
        manager: Any,
        send: Any,
        build: Any,
        clock: Any,
        *,
        now_iso: Any = None,
        on_poll: Any = None,
        period_s: float = POSE_PERIOD_S,
        poll_hz: float = POLL_HZ,
        pitch_offset_rad: float = HEAD_PITCH_OFFSET_RAD,
    ) -> None:
        super().__init__(name="body-pose-out", daemon=True)
        self.manager = manager
        self._send = send
        #: `frames.pose`, injected so this module builds no wire frame of its
        #: own. One builder, one schema, one test.
        self._build = build
        self.clock = clock
        #: What stamps `ts`. `None` means "let the builder stamp it", which is
        #: `frames.pose`'s own `iso_ms()` -- ONE spelling of the timestamp for
        #: every frame this body sends (invariant 14). A test passes its own
        #: so the wire times are the times it drove.
        self._now_iso = now_iso
        #: Run at the top of every poll, on this thread. ONE 47 Hz instrument
        #: thread rather than two: the gaze consumer's deadlines (contract
        #: 4.10) have to be evaluated at about the tick rate and this loop
        #: already runs there. A hook that raises is logged and skipped by
        #: `run`, exactly as a poll that raises is -- an instrument is not an
        #: app exit.
        self._on_poll = on_poll
        self.period_s = float(period_s)
        self.poll_s = 1.0 / float(poll_hz)
        self.pitch_offset_rad = float(pitch_offset_rad)

        self._stopping = threading.Event()
        self._last = None  # type: tuple[float, float] | None
        self._still_polls = 0
        self._due_mono = 0.0

        self.moving = False
        #: THE ROLL INSTRUMENT (2026-09-18). Contract 3.5 carries yaw and
        #: pitch; roll is deliberately NOT going on the wire for this. But a
        #: head roll that stops moving is a fault the user can see and nobody
        #: off the Pi could -- observed live sitting at 16.0 deg for twenty
        #: minutes while pitch swung 31 -- so the commanded roll and how long
        #: it has been still are published on `/status`. `roll_still_s` is the
        #: reading, not `roll_deg`: a value alone cannot say whether it is
        #: held or merely passing through.
        self.roll_rad = 0.0
        self._last_roll_rad: float | None = None
        self._roll_still_s = 0.0
        self._last_roll_mono: float | None = None
        #: BRIEF 639: frames that carried the measured head, and frames that
        #: could not (`measured: null`).
        self.measured_reads = 0
        self.measured_missing = 0
        self.frames_emitted = 0
        self.frames_sent = 0
        self.frames_dropped = 0
        self.edges = 0
        self.completions = 0
        self.last_frame: dict | None = None

    # -- the measurement ----------------------------------------------------

    def sample(self) -> tuple[float, float]:
        """The commanded head rotation, in CHANNEL radians.

        Read through `manager.get_commanded_pose()`, which is the manager's
        own cross-thread reader and documents why it takes no lock: "a float
        read under the GIL is consistent enough". Two floats read one tick
        apart is the same guarantee `get_commanded_head_yaw` gives the old
        app's body-follow check.
        """
        pose = self.manager.get_commanded_pose()
        # `get`, not `[]`: roll is an instrument added after this reader, and a
        # manager stand-in without the key must keep reporting the two angles
        # the contract asks for rather than raising inside the poll loop.
        self.roll_rad = float(pose.get("head_roll_rad") or 0.0)
        return float(pose["head_yaw_rad"]), float(pose["head_pitch_rad"])

    def frame(self, yaw_rad: float, pitch_rad: float) -> dict:
        """One `pose` frame from the commanded channel state.

        The pitch that goes on the wire is the pitch the head is SENT to,
        offset included -- see `headframe.commanded_pitch_rad`. Reporting the
        bare channel would put a fixed five-degree bias on every bearing
        perception ever computes from this frame.
        """
        angles = from_channels(
            yaw_rad=yaw_rad,
            pitch_rad=commanded_pitch_rad(pitch_rad, offset_rad=self.pitch_offset_rad),
        )
        ts = (frames_iso_ms() if self._now_iso is None else self._now_iso())
        return self._build(angles.yaw_deg, angles.pitch_deg, self.moving, ts=ts,
                           measured=self.measure(ts))

    def measure(self, ts: str) -> dict | None:
        """BRIEF 639: the measured head for the frame stamped `ts`, or None.

        `manager.get_measured_head()` never raises; a manager stand-in
        without it is a body that cannot measure, and says so with null."""
        read = getattr(self.manager, "get_measured_head", None)
        angles = None if read is None else read()
        if angles is None:
            self.measured_missing += 1
            return None
        self.measured_reads += 1
        return measured_pose(angles.yaw_deg, angles.pitch_deg, ts=ts,
                             age_ms=MEASURED_LAG_MS)

    # -- one poll -----------------------------------------------------------

    def poll(self, now_mono_s: float) -> dict | None:
        """One pass. Emits on an edge, or when the 10 Hz period is due.

        Returns the frame it emitted, or `None`. The edge is evaluated BEFORE
        the period so a completion that coincides with a due sample is one
        frame and not two.
        """
        if self._on_poll is not None:
            self._on_poll()
        yaw, pitch = self.sample()
        self._note_roll(now_mono_s)
        previous, self._last = self._last, (yaw, pitch)

        edge = False
        if previous is not None:
            moved = (
                abs(yaw - previous[0]) >= MOVE_ATOL_RAD
                or abs(pitch - previous[1]) >= MOVE_ATOL_RAD
            )
            if moved:
                self._still_polls = 0
                if not self.moving:
                    self.moving = True
                    edge = True
            else:
                self._still_polls += 1
                if self.moving and self._still_polls >= STILL_POLLS:
                    self.moving = False
                    edge = True
                    self.completions += 1

        if edge:
            self.edges += 1
        elif now_mono_s < self._due_mono:
            return None
        return self._emit(yaw, pitch, now_mono_s)

    def _note_roll(self, now_mono_s: float) -> None:
        """How long the commanded roll has been still, on the poll clock.

        MEASURED THE SAME WAY `moving` IS -- `MOVE_ATOL_RAD`, the integrator's
        own quiet threshold -- so "still" here and "not moving" there mean one
        thing. The counter is wall-time and not polls because the reading is
        for a human: "roll has not moved for 1_400 s" is the sentence that
        names the fault, and a poll count is that sentence in units nobody
        holds in their head.
        """
        roll = self.roll_rad
        previous, self._last_roll_rad = self._last_roll_rad, roll
        last_mono, self._last_roll_mono = self._last_roll_mono, now_mono_s
        if previous is None or last_mono is None:
            self._roll_still_s = 0.0
            return
        if abs(roll - previous) >= MOVE_ATOL_RAD:
            self._roll_still_s = 0.0
            return
        self._roll_still_s += max(0.0, now_mono_s - last_mono)

    def _emit(self, yaw: float, pitch: float, now_mono_s: float) -> dict:
        frame = self.frame(yaw, pitch)
        self.frames_emitted += 1
        self.last_frame = frame
        self._due_mono = now_mono_s + self.period_s
        if self._send(frame):
            self.frames_sent += 1
        else:
            self.frames_dropped += 1
        return frame

    def snapshot(self) -> dict[str, Any]:
        """What `/status` shows. `completions` is the number that matters.

        A reader checking that this half works looks at `completions`, not at
        `frames_emitted`: a stream with a healthy frame count and zero
        completions is the failure mode this module's docstring opens with,
        and it is only visible if the two numbers are separate.
        """
        return {
            "moving": self.moving,
            "frames_emitted": self.frames_emitted,
            "frames_sent": self.frames_sent,
            "frames_dropped": self.frames_dropped,
            "edges": self.edges,
            "completions": self.completions,
            "period_s": self.period_s,
            "last": self.last_frame,
            #: BRIEF 639: the measured head on the frame, its rate and lag.
            "measured": {"reads": self.measured_reads,
                         "missing": self.measured_missing,
                         "rate_hz": MEASURED_RATE_HZ,
                         "lag_ms": MEASURED_LAG_MS},
            #: The roll instrument. `roll_deg` is the commanded CHANNEL angle
            #: in degrees -- no pitch-style offset, because roll has none --
            #: and `roll_still_s` is how long it has not moved by
            #: `MOVE_ATOL_RAD`. On a healthy body roll is bid by emotion,
            #: wobble and the look gestures, so a `roll_still_s` in the
            #: hundreds with the robot in conversation is the 2026-09-18
            #: fault; a few seconds of it is just a calm robot.
            "roll_deg": round(math.degrees(self.roll_rad), 2),
            "roll_still_s": round(self._roll_still_s, 1),
            #: Body 0.8.19, brief 475's ruling: WHAT holds the roll (and
            #: pitch), voice by voice -- `{voice: {"roll": {"w", "target"},
            #: "pitch": {...}}}` in radians at the manager's last probed tick
            #: (~0.5 s). `{}` from a manager without the probe.
            "head_pulls": self._head_pulls(),
        }

    def _head_pulls(self) -> dict[str, Any]:
        reader = getattr(self.manager, "head_pulls", None)
        if reader is None:
            return {}
        try:
            pulls = reader()
        except Exception:  # noqa: BLE001 -- an instrument is not an app exit
            return {}
        return pulls if isinstance(pulls, dict) else {}

    # -- the thread ---------------------------------------------------------

    def run(self) -> None:
        while not self._stopping.is_set():
            try:
                self.poll(self.clock.mono())
            except Exception:  # noqa: BLE001 -- an instrument is not an app exit
                log.debug("pose poll raised", exc_info=True)
            self._stopping.wait(self.poll_s)

    def stop(self) -> None:
        self._stopping.set()


__all__ = [
    "MEASURED_LAG_MS",
    "MEASURED_RATE_HZ",
    "MOVE_ATOL_RAD",
    "POLL_HZ",
    "POSE_PERIOD_S",
    "STILL_POLLS",
    "PoseReporter",
]
