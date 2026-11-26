"""`pose` consumed: the head pose perception reads back, and what it unlocks.

TASK 38 PART E.2. Contract 3.5 (`docs/contracts/body-protocol-v2.md`) is the
frame; `brain/body/telemetry.py` is its writer; this is the reader that did not
exist. `brain/row_keys.py` and `perception/row_keys.py` have carried
`state.body_pose` as **declared and unexercised** since Part B.2 landed, in as
many words. This module is what exercises it.

WHY IT IS A PULL AND NOT A PUSH, WHICH IS NOT A PREFERENCE

  The store socket is a request/reply store API with perception as the only
  client (`docs/contracts/store.md`, Scope; `brain/store/server.py`). The brain
  cannot push down it -- the only direction that exists is perception asking.
  So the brain writes the pose to `state.body_pose` on every `pose` frame and
  perception `get`s it. Both halves spell the key and every field from ONE
  constant, mirrored between the two `row_keys` modules and held equal by
  `tests/rules/test_row_keys.py`.

THE CLOCK, WHICH IS THE LOAD-BEARING PART

  Three clocks touch this row and only two of them may ever be subtracted:

    `ts`            the BODY's wall clock (the Pi's), stamped by the shell.
    `received_at`   `time.time()` in the BRAIN's process, on gx10-1.
    now             `time.time()` in PERCEPTION's process, on gx10-1.

  `received_at` and `now` are the same clock on the same box, so
  `now - received_at` is a duration and is the only staleness this module will
  state. `ts` is the Pi's and is carried through untouched, for a reader who
  wants to line a pose up against the shell's own journal; **nothing here ever
  differences `ts` against anything measured on gx10-1.** Window 2 of this
  slice measured what that costs: `transport = fetch - age` came out **p50
  -65.6 ms** because two intervals that overlap were subtracted as though they
  nested (results 38 C.3, second window), and `body/shell/httpapi.py`'s header
  docstring is the long form of the same rule.

  MADE IMPOSSIBLE, NOT NAMED (the D.1 pattern). `HeadPose.ts` is a `str` and
  stays a `str`: it is never parsed to a float here, so there is no number to
  subtract. The one function that turns this row into an age,
  `HeadPose.age_s`, takes `now` keyword-only with no default and reads
  `received_at` and nothing else. `test_the_bodys_own_ts_is_never_differenced`
  runs the obvious-and-wrong form -- parse `ts`, subtract gx10-1's clock -- and
  shows it producing a confident number off two hosts that share no epoch.

  THE PREMISE THIS INHERITS, STATED SO IT CAN FAIL LOUDLY: the brain and
  perception run on the SAME BOX. That is true of gx10-1 today (both units are
  `systemd --user` services beside each other, `deploy/brain.service` and
  `deploy/perception.service`) and it is the whole reason `received_at` is
  usable. If perception ever moves to gx10-2, every age in this module becomes
  a cross-host subtraction and `POSE_STALE_S` starts measuring NTP skew. There
  is nothing in a row that can detect that, so it is written here.

WHAT A STALE POSE DOES, AND WHAT IT MUST NOT DO

  `POSE_STALE_S` is not a tuning knob, it is the honesty boundary. Past it the
  reader reports **no pose at all** rather than an old one, because every
  consumer below turns a pose into an angle a head will be driven to, and an
  old angle is not a small error -- it is a confident wrong one. The
  compensation then falls back to exactly what this slice did before (the
  identity TF, zero shift, one viewpoint), which is a known state with a
  measured cost, and the fall-back is COUNTED so a run that spent its life
  uncompensated cannot read as a run that was compensated.

WHAT READS IT

  * `perception/gaze.py` -- the head-frame target of contract 4.10.1 is the
    camera bearing PLUS the head pose. Without a pose there is no head-frame
    target, only a camera-frame one, which is a different quantity.
    BRIEF 639: the pose it adds is the MEASURED one (`frame_pose`), the
    daemon's reading of where the head is, interpolated to the camera
    frame's instant; the SENT pose only when no measurement is fresh, and
    then marked. The camera sees from where the head is; a target built from
    where it was sent adds every gap between the two into the next command,
    and with a frozen head that walked the target to the limits (incident
    2026-11-25). `FollowState` is 629c's frozen-head bound on this stream.
  * `HeadPoseMotion` below -- rules 4's camera-motion compensation, whose port
    note has been "re-derive: the plan's head pose comes from the body" since
    the rules file was written, and whose re-derivation came back negative in
    `track.NoCameraMotion` for exactly one reason: there was no pose.
  * `Viewpoints.bump()` (`perception/persistence.py`) -- rules 1's "what counts
    as a new viewpoint", which on this stack becomes a pose delta rather than
    an optical-flow estimate. That is the point of the row.

UNTESTED UNTIL THE ROBOT (window 3), recorded here and not only in a report

  * That the pose perception reads is the pose the head was at when the FRAME
    was taken. It is not, and it cannot be made so from this row: the pose is
    sampled at 10 Hz plus completions on the Pi, relayed, stored, and read
    here one tick later. The reader measures the staleness it can measure
    (`received_at`, gx10-1's clock) and reports it on every derived value;
    the residual -- the Pi-side link and the pose sampler's own phase -- is
    E.3's to measure and is not claimed here.
  * That a pose arrives at all. No `pose` frame has ever reached this brain
    from a real body: the shell has not run with motion yet (Part F is the
    first window that does). Every number in this module is arithmetic over a
    row shape, not a measurement of a robot.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

#: TASK 113 B.1: the gate this module now holds the residual against is the
#: one `track.py` applies it under. IMPORTED, not retyped: if the threshold
#: moves, the hold moves with it, and a second copy of the number is how the
#: two ends of one decision drift apart.
from .persistence import VIEWPOINT_SHIFT_PX
from .pixel_scale import DECODED_H, DECODED_W, focal_px
from .row_keys import (
    BODY_POSE_STATE_KEY,
    POSE_MEASURED_AGE_MS,
    POSE_MEASURED_PITCH_DEG,
    POSE_MEASURED_TS,
    POSE_MEASURED_YAW_DEG,
    POSE_MOVING,
    POSE_PITCH_DEG,
    POSE_RECEIVED_AT,
    POSE_SEQ,
    POSE_TS,
    POSE_YAW_DEG,
)

log = logging.getLogger(__name__)

#: The `state` table's row this reader asks for. One constant, both packages.
POSE_TABLE = "state"

#: How old a pose may be, in SECONDS ON GX10-1's CLOCK, before this module
#: reports no pose rather than an old one.
#:
#: DERIVED, NOT CHOSEN. Contract 3.5 sends `pose` "at 10 Hz, and on every
#: commanded move's completion", so a healthy stream puts a row down every
#: 100 ms. Three of those is 300 ms: two may be lost to the socket's
#: fire-and-forget (invariant 18: "`pose` is lossy by declaration") and the
#: third is the one that says the stream itself has stopped. Below it a pose
#: is late; at it the body has missed three sends in a row, which is not a
#: late pose, it is a body that is not reporting.
#:
#: WHAT IT COSTS AT THE HEAD'S OWN SPEED, so the number is legible rather than
#: round: the shell's aim clamp and voices move the head at tens of degrees a
#: second, so 300 ms of staleness is tens of degrees of error at full slew and
#: near zero when the head is still. That is why `moving` rides on the row and
#: why `HeadPose.moving` is on every derived record: a stale pose from a STILL
#: head is nearly as good as a fresh one, and a stale pose from a MOVING head
#: is the worst input this module can be given. Nothing here refuses a moving
#: stale pose -- window 3 is the first run that can see whether it should --
#: but every consumer is handed the flag and the age, and `stale_moving` is
#: counted separately from `stale_still` for exactly that question.
POSE_STALE_S = 0.3

#: BRIEF 639: how far from a camera frame's instant a MEASURED head pose may
#: be and still be that frame's pose. The same three-frames-lost derivation
#: as `POSE_STALE_S` (the measurement rides the `pose` frame, 10 Hz plus the
#: move edges), so it is that constant and not a second number.
MEASURED_STALE_S = POSE_STALE_S

#: What a gaze target was built from (`FramePose.source`).
SOURCE_MEASURED = "measured"
SOURCE_SENT = "sent"

#: BRIEF 639: 629c'S FROZEN-HEAD BOUND, mirrored from
#: `body/motion/limiter.py` (perception may not import the body) and held
#: equal to it by `tests/rules/test_639_gaze_works_from_where_the_head_is.py`.
#: The sent and the measured head apart by more than `FOLLOW_GAP_RAD` for
#: `FOLLOW_HOLD_S` is a head that is not following; under `FOLLOW_CLEAR_RAD`
#: they agree again.
FOLLOW_GAP_RAD = 0.25
FOLLOW_HOLD_S = 1.0
FOLLOW_CLEAR_RAD = 0.10

#: How many poses to keep. The ring exists so a consumer can ask for the pose
#: nearest an INSTANT (a frame's arrival) rather than only for the newest one.
#: 32 at 10 Hz is 3.2 s, comfortably longer than any frame is old by the time
#: a stage sees it, and small enough that the walk is free.
POSE_RING = 32

#: BRIEF 393 (2): the off-tick reader's cadence. The tick asked the store once
#: per tick (about 8 Hz) and WAITED for the reply: p50 about 0.4 ms, p95
#: 179-189 ms in every minute of 391's read, max 647 ms -- the brain's event
#: loop answering after a 197 ms view render (393 (3)). Off the tick the wait
#: is the reader thread's, and the tick takes whatever the newest completed
#: read holds. 50 ms is 2.5x the tick rate, so the pose a tick takes is at
#: most one read period plus one round trip older than a synchronous read
#: would have been, and `read_age_ms` on the row says how old it was.
POSE_READ_EVERY_S = 0.05
#: After a failed read, the next one waits this long instead: a socket that
#: is not there (the brain restarting) is retried twice a second, not twenty.
POSE_READ_RETRY_S = 0.5
#: The window `read_age_ms_max_60s` is the maximum over: one `tick_summary`
#: period, so each row says how old the oldest pose a tick took that minute was.
POSE_READ_AGE_WINDOW_S = 60.0


class HeadPose:
    """One `state.body_pose` row, read through the mirrored constants.

    Immutable on purpose: it is handed to several consumers in a tick and a
    consumer that could edit it would be a second writer of one fact.

    `ts` is the BODY's clock and is a string here and for ever. See the module
    docstring: it exists to be shown, never to be subtracted.
    """

    __slots__ = ("yaw_deg", "pitch_deg", "moving", "ts", "received_at", "seq",
                 "measured_yaw_deg", "measured_pitch_deg", "measured_age_s",
                 "measured_ts")

    def __init__(
        self,
        *,
        yaw_deg: float,
        pitch_deg: float,
        moving: bool,
        ts: str | None,
        received_at: float,
        seq: int,
        measured_yaw_deg: float | None = None,
        measured_pitch_deg: float | None = None,
        measured_age_s: float | None = None,
        measured_ts: str | None = None,
    ) -> None:
        #: The pose the body SENT (brief 629c: the limiter's output).
        self.yaw_deg = float(yaw_deg)
        self.pitch_deg = float(pitch_deg)
        self.moving = bool(moving)
        self.ts = None if ts is None else str(ts)
        self.received_at = float(received_at)
        self.seq = int(seq)
        #: BRIEF 639: the pose the head IS in, or all None. `measured_ts` is
        #: the Pi's and is a string for the reason `ts` is.
        complete = None not in (measured_yaw_deg, measured_pitch_deg, measured_age_s)
        self.measured_yaw_deg = float(measured_yaw_deg) if complete else None
        self.measured_pitch_deg = float(measured_pitch_deg) if complete else None
        self.measured_age_s = float(measured_age_s) if complete else None
        self.measured_ts = None if not complete or measured_ts is None else str(measured_ts)

    @property
    def measured_at(self) -> float | None:
        """When the head was measured, ON GX10-1's CLOCK: the brain's receive
        instant less the age the body stated (a duration), so no two hosts'
        clocks are differenced. The Pi-to-brain link is not subtracted; the
        camera frame's instant (`gaze.frame_instant`) leaves out its own
        transport the same way, so the two lean the same way."""
        if self.measured_age_s is None:
            return None
        return self.received_at - self.measured_age_s

    @classmethod
    def from_row(cls, row: dict[str, Any] | None) -> HeadPose | None:
        """The row as the brain wrote it, or `None` if it is not one.

        Every name comes from `perception/row_keys.py`, which
        `tests/rules/test_row_keys.py` asserts equal to the brain's own module
        key for key, in both directions. A field this reader names that the
        writer does not write is the fault family CLAUDE.md names five times;
        here it cannot happen silently, because `BODY_POSE_READS` is asserted
        to be a subset of `BODY_POSE_WRITES` and `body_pose_row` is asserted to
        produce exactly `BODY_POSE_WRITES`.
        """
        if not isinstance(row, dict):
            return None
        payload = row.get("json") if isinstance(row.get("json"), dict) else row
        if POSE_YAW_DEG not in payload or POSE_RECEIVED_AT not in payload:
            return None
        try:
            age_ms = _finite_or_none(payload.get(POSE_MEASURED_AGE_MS))
            return cls(
                yaw_deg=float(payload.get(POSE_YAW_DEG) or 0.0),
                pitch_deg=float(payload.get(POSE_PITCH_DEG) or 0.0),
                moving=bool(payload.get(POSE_MOVING)),
                ts=payload.get(POSE_TS),
                received_at=float(payload.get(POSE_RECEIVED_AT) or 0.0),
                seq=int(payload.get(POSE_SEQ) or 0),
                measured_yaw_deg=_finite_or_none(payload.get(POSE_MEASURED_YAW_DEG)),
                measured_pitch_deg=_finite_or_none(payload.get(POSE_MEASURED_PITCH_DEG)),
                measured_age_s=None if age_ms is None or age_ms < 0.0 else age_ms / 1000.0,
                measured_ts=payload.get(POSE_MEASURED_TS),
            )
        except (TypeError, ValueError):
            return None

    def age_s(self, *, now: float) -> float:
        """Seconds since the BRAIN received this frame, on gx10-1's clock.

        `now` is keyword-only with no default so a caller cannot pass the wrong
        clock by position, and so "whose clock is this" is answered at every
        call site rather than in this docstring alone.
        """
        return max(0.0, float(now) - self.received_at)

    def fresh(self, *, now: float, stale_s: float = POSE_STALE_S) -> bool:
        return self.age_s(now=now) < stale_s

    def as_dict(self, *, now: float) -> dict[str, Any]:
        """What a derived record carries: the pose, its age, and `moving`.

        `moving` is not decoration. A pose read while the head was in flight is
        a different quality of measurement from one read while it was still,
        and every consumer of a bearing computed through this pose is entitled
        to know which it got.
        """
        return {
            "yaw_deg": round(self.yaw_deg, 3),
            "pitch_deg": round(self.pitch_deg, 3),
            "moving": self.moving,
            "age_s": round(self.age_s(now=now), 4),
            "body_ts": self.ts,
            "pose_seq": self.seq,
            #: BRIEF 639: where the head IS, None when the frame had no reading.
            "measured_yaw_deg": (None if self.measured_yaw_deg is None
                                 else round(self.measured_yaw_deg, 3)),
            "measured_pitch_deg": (None if self.measured_pitch_deg is None
                                   else round(self.measured_pitch_deg, 3)),
        }


def _finite_or_none(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def direction_gap_rad(yaw_a_deg: float, pitch_a_deg: float,
                      yaw_b_deg: float, pitch_b_deg: float) -> float:
    """The angle between two head-frame directions, rad.

    629c's `rotation_gap_rad` compares the full rotations; the pose row
    carries yaw and pitch and no roll, so this is the same angle for a head
    that does not roll -- the angle between the two directions the head
    points -- and it is what gaze aims (roll is not a gaze quantity)."""
    ya, pa, yb, pb = (math.radians(v) for v in (yaw_a_deg, pitch_a_deg,
                                                 yaw_b_deg, pitch_b_deg))
    dot = (math.cos(pa) * math.cos(pb) * math.cos(ya - yb)
           + math.sin(pa) * math.sin(pb))
    return math.acos(max(-1.0, min(1.0, dot)))


class FramePose:
    """BRIEF 639: the head pose for one camera frame, and what it came from.

    `source` is `SOURCE_MEASURED` (the measured head, interpolated to the
    frame's instant) or `SOURCE_SENT` (no fresh measurement: the newest sent
    pose, which is what gaze used for every frame before 639 and is the
    11-25 loop when the head does not follow -- so it is MARKED, on every
    target built from it)."""

    __slots__ = ("yaw_deg", "pitch_deg", "source", "age_s", "seq")

    def __init__(self, *, yaw_deg: float, pitch_deg: float, source: str,
                 age_s: float, seq: int | None = None) -> None:
        self.yaw_deg = float(yaw_deg)
        self.pitch_deg = float(pitch_deg)
        self.source = source
        #: How far the pose used is from the frame's instant, s.
        self.age_s = float(age_s)
        #: BRIEF 639d: the `pose_seq` of the newest pose frame this was taken
        #: from, so a reader of DIFFERENCES (`HeadPoseMotion`) can tell "no new
        #: pose since the last call" from "a new pose, the head still".
        self.seq = None if seq is None else int(seq)


class FollowState:
    """BRIEF 639: 629c's frozen-head bound, on the pose stream.

    Fed one row at a time (each new pose that carries both heads), on the
    rows' `received_at` (gx10-1's clock). `held` is True once the sent and
    the measured head have been more than `FOLLOW_GAP_RAD` apart for
    `FOLLOW_HOLD_S`, and False again once they are under `FOLLOW_CLEAR_RAD`
    -- the body's `FollowWatch`, read where gaze can act on it. A row with no
    measurement says nothing about following: the state resets (a hold
    cannot outlive the evidence for it), and gaze falls back to the sent
    pose, marked."""

    def __init__(self) -> None:
        self.held = False
        self.over = False
        self.episodes = 0
        self.gap_deg: float | None = None
        self._over_since: float | None = None

    def note(self, pose: HeadPose) -> None:
        if pose.measured_yaw_deg is None or pose.measured_pitch_deg is None:
            self.held = False
            self.over = False
            self.gap_deg = None
            self._over_since = None
            return
        gap = direction_gap_rad(pose.yaw_deg, pose.pitch_deg,
                                pose.measured_yaw_deg, pose.measured_pitch_deg)
        self.gap_deg = math.degrees(gap)
        at = pose.received_at
        self.over = gap > FOLLOW_GAP_RAD
        if self.over:
            if self._over_since is None:
                self._over_since = at
            if not self.held and at - self._over_since >= FOLLOW_HOLD_S - 1e-9:
                self.held = True
                self.episodes += 1
                log.warning(
                    "gaze: the head is %.1f deg from the pose sent and has been for "
                    "%.1f s -- holding the last good target until they agree; "
                    "logged once per episode", self.gap_deg, at - self._over_since)
            return
        if gap < FOLLOW_CLEAR_RAD:
            if self.held:
                log.info("gaze: the head follows again (%.1f deg); targets resume",
                         self.gap_deg)
            self.held = False
            self._over_since = None
        elif not self.held:
            self._over_since = None

    def describe(self) -> dict[str, Any]:
        return {
            "held": self.held,
            "over": self.over,
            "episodes": self.episodes,
            "gap_deg": None if self.gap_deg is None else round(self.gap_deg, 2),
            "gap_bound_deg": round(math.degrees(FOLLOW_GAP_RAD), 1),
            "hold_s": FOLLOW_HOLD_S,
            "clear_deg": round(math.degrees(FOLLOW_CLEAR_RAD), 1),
        }


class PoseReader:
    """`get("state", "body_pose")` once a tick, with a ring and the counters.

    `get` is a callable `(table, key) -> dict | None` so the store socket
    (`tick.StoreSocketLedger.get`), an in-process `Store` and a test stub all
    fit the same seam -- the shape `StoreIdleProbe` already uses for `query`,
    and for the same reason.

    A `get` that raises costs a tick's pose and never a tick: the socket client
    raises on a read by design ("a read must raise so `StoreIdleProbe` never
    guesses") and the loop must not die of a brain that restarted. The failure
    is counted, not swallowed into silence.

    THE COST, MEASURED BEFORE IT WAS BUILT. One `get` over the store socket
    against a real `StoreServer` and a real `Store` on this box, 2026-09-14:
    **p50 0.050 ms, p95 0.058 ms, max 0.112 ms over n=500** (temp store, an
    otherwise idle asyncio loop; `bench/38/gx10-1/partE/store_get_probe.py`
    and its `.log`, which carries an earlier run at p50 0.034 ms). It is not the
    25.4 ms Part B.3 measured for a `set` on the LIVE brain -- a `set` fires
    the markdown view hook and contends with a busy loop, and that measurement
    is why `state.room_now` was cut to a 5 s heartbeat. A read fires no hook
    and writes nothing. The live figure is still window 3's to take, and until
    it is taken this reader polls at the tick rate and no faster.
    """

    def __init__(
        self,
        get: Callable[[str, str], Any],
        *,
        clock: Callable[[], float] = time.time,
        stale_s: float = POSE_STALE_S,
        ring: int = POSE_RING,
        background: bool = False,
        read_every_s: float = POSE_READ_EVERY_S,
        mono: Callable[[], float] = time.monotonic,
        close_get: Callable[[], Any] | None = None,
    ) -> None:
        self._get = get
        self._clock = clock
        #: BRIEF 393 (2): OFF THE TICK. With `background` the `get` is called
        #: by a `pose-read` thread every `read_every_s` and never by the tick;
        #: `poll` takes the newest completed read without waiting for one. The
        #: deployed build gives that thread ITS OWN store-socket client
        #: (`tick.build_stages`), because `StoreSocketLedger` is one socket
        #: with no lock and the sink's is the tick's. `close_get` closes it.
        #: A replay keeps the synchronous read: its clock is the recording's.
        self.background = bool(background)
        self.read_every_s = max(0.005, float(read_every_s))
        self._mono = mono
        self._close_get = close_get
        self._latest_lock = threading.Lock()
        #: (read number, row or exception, monotonic instant it completed).
        self._latest: tuple[int, Any, float] | None = None
        self._taken = 0
        self._reader: threading.Thread | None = None
        self._reader_stop = threading.Event()
        #: Off-tick counters: reads the thread made, and the longest one --
        #: the wait the tick no longer pays -- and how old the read was that
        #: the newest tick took (`read_age_ms`), its maximum, and ticks that
        #: found no read newer than the one they had already taken.
        self.thread_reads = 0
        self.read_ms_last: float | None = None
        self.read_ms_max = 0.0
        self.read_age_ms: float | None = None
        self.read_age_ms_max = 0.0
        self._ages: deque[tuple[float, float]] = deque()
        self.reads_taken = 0
        self.reused = 0
        self.waiting = 0
        self.stale_s = float(stale_s)
        self._ring: deque[HeadPose] = deque(maxlen=int(ring))
        self._last_seq: int | None = None
        #: Counters. Every one of these answers a question a reader of the
        #: tick summary will actually ask, and `poses_seen == 0` with
        #: `reads > 0` is the shape of "the body never reported a pose",
        #: which must not look like "the pose was fine".
        self.reads = 0
        self.errors = 0
        self.absent = 0
        self.poses_seen = 0
        self.repeats = 0
        self.stale_still = 0
        self.stale_moving = 0
        self.last_error: str | None = None
        #: BRIEF 639: sent against measured, on every new pose.
        self.follow = FollowState()
        #: `frame_pose` answers, by what they came from.
        self.frame_poses_measured = 0
        self.frame_poses_sent = 0
        #: BRIEF 639d: asked with `sent_fallback=False` and no measurement
        #: fresh enough for the instant -- the reader took its no-pose path.
        self.frame_poses_unmeasured = 0

    #: `tick.Stage`'s name. It is FIRST in the stage list, before `detect`,
    #: because everything downstream that uses a pose must use the same one:
    #: the tracker's camera-motion shift, the room's compensated bearing and
    #: the gaze target are three readings of one tick's head position, and a
    #: reader that polled for itself would give three answers to one question.
    #: rules 10's phase list calls the slot between decode and detect `motion`,
    #: which is the phase this fills; it is named `pose` on the ring because
    #: the motion estimate is what `HeadPoseMotion` derives FROM it.
    name = "pose"

    def __call__(self, slot: Any) -> None:  # noqa: ARG002
        """One tick. Called on EVERY tick, stale ones included -- caveat 8.

        The slot is unread on purpose: the head moves whether or not a camera
        frame arrived, and a tick that skipped the poll on a 304 would leave
        the tracker comparing a pose from before a pan. A frozen camera and a
        moving head is precisely the case the compensation is for.
        """
        self.poll()

    # -- BRIEF 393 (2): the reader thread -------------------------------------

    def start(self) -> None:
        """Start the reader thread, if this reader is a background one. Idempotent."""
        if not self.background or self._reader is not None:
            return
        self._reader_stop.clear()
        self._reader = threading.Thread(target=self._read_loop, name="pose-read",
                                        daemon=True)
        self._reader.start()

    def close(self) -> None:
        """Stop the reader thread and close its own client. Never raises."""
        self._reader_stop.set()
        thread, self._reader = self._reader, None
        if thread is not None:
            thread.join(timeout=2.0)
        if self._close_get is not None:
            try:
                self._close_get()
            except Exception:  # noqa: BLE001 -- a close never fails a stop
                log.debug("pose: closing the reader's client failed", exc_info=True)

    def read_once(self) -> None:
        """One off-tick read, stored for the next tick. The thread's body."""
        began = self._mono()
        try:
            result: Any = self._get(POSE_TABLE, BODY_POSE_STATE_KEY)
        except Exception as exc:  # noqa: BLE001 -- counted when a tick takes it
            result = exc
        done = self._mono()
        ms = max(0.0, (done - began) * 1000.0)
        with self._latest_lock:
            self.thread_reads += 1
            self.read_ms_last = ms
            self.read_ms_max = max(self.read_ms_max, ms)
            self._latest = (self.thread_reads, result, done)

    def _read_loop(self) -> None:
        while not self._reader_stop.is_set():
            self.read_once()
            failed = isinstance(self._latest[1], Exception) if self._latest else False
            self._reader_stop.wait(POSE_READ_RETRY_S if failed else self.read_every_s)

    def _take(self) -> tuple[bool, Any]:
        """The newest completed read the tick has not taken: (fresh, row|exc)."""
        if not self._reader_stop.is_set():
            self.start()
        with self._latest_lock:
            latest = self._latest
        if latest is None:
            self.waiting += 1
            return False, None
        number, result, done = latest
        now = self._mono()
        age = max(0.0, (now - done) * 1000.0)
        self.read_age_ms = age
        self.read_age_ms_max = max(self.read_age_ms_max, age)
        self._ages.append((now, age))
        self._roll_ages(now)
        if number == self._taken:
            self.reused += 1
            return False, None
        self._taken = number
        self.reads_taken += 1
        return True, result

    def _roll_ages(self, now: float) -> None:
        while self._ages and now - self._ages[0][0] > POSE_READ_AGE_WINDOW_S:
            self._ages.popleft()

    def read_age_ms_max_60s(self) -> float:
        """The oldest read a tick took in the last minute, ms. 0.0 with none."""
        self._roll_ages(self._mono())
        return round(max((a for _, a in self._ages), default=0.0), 3)

    # -- the poll -----------------------------------------------------------

    def poll(self) -> HeadPose | None:
        """One read. Returns the newest pose, fresh or not; `None` if there is
        none at all.

        Deduplication is on `pose_seq` and not on the angles: two genuinely
        identical poses 100 ms apart are two measurements of a still head, and
        treating them as one would make a still head look like a dead stream.
        `pose_seq` is monotonic within a brain process and is exactly the field
        `brain/row_keys.py` says exists so "a reader can tell a new pose from a
        repeated one without comparing floats".
        """
        self.reads += 1
        if self.background:
            # BRIEF 393 (2): never wait. A read not yet newer than the last
            # one taken leaves the ring as it is.
            fresh, row = self._take()
            if not fresh:
                return self.latest_raw()
            if isinstance(row, Exception):
                self.errors += 1
                self.last_error = f"{type(row).__name__}: {row}"
                return self.latest_raw()
            return self._accept(row)
        try:
            row = self._get(POSE_TABLE, BODY_POSE_STATE_KEY)
        except Exception as exc:  # noqa: BLE001 -- a lost read costs a pose, never a tick
            self.errors += 1
            self.last_error = f"{type(exc).__name__}: {exc}"
            return self.latest_raw()
        return self._accept(row)

    def _accept(self, row: Any) -> HeadPose | None:
        """One read's row, into the ring if it is a new pose."""
        pose = HeadPose.from_row(row)
        if pose is None:
            self.absent += 1
            return self.latest_raw()
        if self._last_seq is not None and pose.seq == self._last_seq:
            self.repeats += 1
            return self.latest_raw()
        self._last_seq = pose.seq
        self.poses_seen += 1
        self._ring.append(pose)
        self.follow.note(pose)
        return pose

    # -- what consumers ask for ---------------------------------------------

    def latest_raw(self) -> HeadPose | None:
        """The newest pose held, WITHOUT the staleness rule. Internal, and the
        only caller outside this class is a test that has to see the pose the
        staleness rule is hiding."""
        return self._ring[-1] if self._ring else None

    def latest(self, *, now: float | None = None) -> HeadPose | None:
        """The newest pose, or `None` when it is too old to be one.

        THIS IS THE FUNCTION THE WHOLE MODULE IS FOR, and it returns `None`
        rather than an old pose on purpose -- see the module docstring. The
        two stale counters are split by `moving` because those are different
        failures: a stale pose from a still head costs almost nothing and a
        stale pose from a moving head is the worst input a bearing can have.
        """
        pose = self.latest_raw()
        if pose is None:
            return None
        when = self._clock() if now is None else now
        if pose.fresh(now=when, stale_s=self.stale_s):
            return pose
        if pose.moving:
            self.stale_moving += 1
        else:
            self.stale_still += 1
        return None

    def frame_pose(self, when: float | None = None, *,
                   sent_fallback: bool = True) -> FramePose | None:
        """BRIEF 639: the head pose for a camera frame taken at `when`.

        `when` is the frame's instant on gx10-1's clock (`time.time()` in
        this process: the arrival less the Pi's stated frame age). The
        MEASURED head is placed on the same clock (`HeadPose.measured_at`)
        and interpolated linearly between the two measurements either side
        of `when`; past the newest it is held (never extrapolated), and the
        measurement used must be within `MEASURED_STALE_S` of `when`. With no
        such measurement the answer is the newest SENT pose (`latest`, its
        own staleness rule), marked `SOURCE_SENT`; with neither, None.

        BRIEF 639d: `sent_fallback=False` is the measured head or None, for
        the readers of pose DIFFERENCES (`sev._pose_px`, `HeadPoseMotion`):
        the picture moves by what the head DID, and a sent pose standing in
        for a missing measurement counts motion that did not happen (a
        refused pose, a stalled motor, a limiter clipping). They take their
        own no-pose path on None. `when` defaults to this reader's clock.
        And for them the two measurements either side of `when` may be no
        further apart than `MEASURED_STALE_S` (planning's ruling on 639d): in
        a wider bracket the head could have gone and come back between them,
        so the line between the two is not a reading of it, and the answer is
        None. Gaze's path (`sent_fallback=True`) is unchanged.
        """
        when = self._clock() if when is None else float(when)
        samples = [p for p in self._ring if p.measured_at is not None]
        chosen = _interpolate(samples, when,
                              max_bracket_s=None if sent_fallback else MEASURED_STALE_S)
        if chosen is not None:
            self.frame_poses_measured += 1
            return chosen
        if not sent_fallback:
            self.frame_poses_unmeasured += 1
            return None
        sent = self.latest(now=when)
        if sent is None:
            return None
        self.frame_poses_sent += 1
        return FramePose(yaw_deg=sent.yaw_deg, pitch_deg=sent.pitch_deg,
                         source=SOURCE_SENT,
                         age_s=sent.age_s(now=float(when)))

    def at(self, when: float) -> HeadPose | None:
        """The held pose nearest an instant ON GX10-1's CLOCK.

        `when` is a `time.time()` reading taken in THIS process -- typically
        the moment a frame arrived. The comparison is against `received_at`,
        which is the brain's `time.time()` on the same box; see the module
        docstring for why that is the one cross-process comparison this file
        makes and why `ts` is not it.

        The nearest sample is returned whether it is before or after `when`,
        and that is deliberate: a pose 40 ms AFTER the frame arrived is a
        better estimate of where the head was than one 200 ms before it, and
        insisting on "the last pose before" would systematically pick the
        older of the two.
        """
        if not self._ring:
            return None
        return min(self._ring, key=lambda p: abs(p.received_at - float(when)))

    def describe(self) -> dict[str, Any]:
        """For `tick_summary`'s `stage_counters` walk and for a log line.

        The counters live under `counters` because that is the entire contract
        `tick.PerceptionTick.stage_counters` states: "a stage must put its
        counters in a dict called `counters`". Task 35 Part G's
        `wakes_withheld_labelled` reached a replay report and no live row for
        want of that one word.
        """
        now = self._clock()
        pose = self.latest_raw()
        return {
            "stale_s": self.stale_s,
            "held": len(self._ring),
            "last": None if pose is None else pose.as_dict(now=now),
            "last_error": self.last_error,
            #: BRIEF 393 (2): where the read happens, and its age at the tick.
            "read": {
                "off_tick": self.background,
                "running": self._reader is not None,
                "every_ms": round(self.read_every_s * 1000.0, 3),
                #: `None` until a tick has taken a read: not yet, not zero.
                "age_ms": (None if self.read_age_ms is None
                           else round(self.read_age_ms, 3)),
                "ms_last": (None if self.read_ms_last is None
                            else round(self.read_ms_last, 3)),
            },
            "follow": self.follow.describe(),
            "counters": {
                "frame_poses_measured": self.frame_poses_measured,
                "frame_poses_sent": self.frame_poses_sent,
                "frame_poses_unmeasured": self.frame_poses_unmeasured,
                "read_age_ms_max_60s": self.read_age_ms_max_60s(),
                "read_age_ms_max": round(self.read_age_ms_max, 3),
                "read_ms_max": round(self.read_ms_max, 3),
                "thread_reads": self.thread_reads,
                "reads_taken": self.reads_taken,
                "reused": self.reused,
                "waiting": self.waiting,
                "reads": self.reads,
                "errors": self.errors,
                "absent": self.absent,
                "poses_seen": self.poses_seen,
                "repeats": self.repeats,
                "stale_still": self.stale_still,
                "stale_moving": self.stale_moving,
            },
        }


def _interpolate(samples: list[HeadPose], when: float, *,
                 max_bracket_s: float | None = None) -> FramePose | None:
    """The measured head at `when` from `samples` (ring order), or None.

    `max_bracket_s` (BRIEF 639d): with it, a `when` between two measurements
    further apart than it is None -- not interpolated across the gap."""
    timed = sorted(((p.measured_at, p) for p in samples), key=lambda x: x[0])
    if not timed:
        return None
    before = [x for x in timed if x[0] <= when]
    after = [x for x in timed if x[0] > when]
    if before and after:
        (t0, a), (t1, b) = before[-1], after[0]
        if min(when - t0, t1 - when) > MEASURED_STALE_S:
            return None
        if max_bracket_s is not None and t1 - t0 > max_bracket_s:
            return None
        u = (when - t0) / (t1 - t0)
        return FramePose(
            yaw_deg=a.measured_yaw_deg + u * (b.measured_yaw_deg - a.measured_yaw_deg),
            pitch_deg=(a.measured_pitch_deg
                       + u * (b.measured_pitch_deg - a.measured_pitch_deg)),
            source=SOURCE_MEASURED, age_s=min(when - t0, t1 - when), seq=b.seq)
    t, p = before[-1] if before else after[0]
    if abs(when - t) > MEASURED_STALE_S:
        return None
    return FramePose(yaw_deg=p.measured_yaw_deg, pitch_deg=p.measured_pitch_deg,
                     source=SOURCE_MEASURED, age_s=abs(when - t), seq=p.seq)


# =========================================================================
# rules 4's camera-motion compensation, re-derived from the pose
# =========================================================================


def pose_shift_px(
    *,
    d_yaw_deg: float,
    d_pitch_deg: float,
    frame_w: int = DECODED_W,
    frame_h: int = DECODED_H,
) -> tuple[float, float]:
    """How far the IMAGE CONTENT moved, in decoded pixels, for a pose delta.

    Keyword-only with no defaults on the two deltas, so a call that passes
    pitch where yaw belongs is a `TypeError` and not a silently transposed
    axis. (The D.1 pattern: `create_head_pose` is keyword-only for the same
    reason, where the wrong shape was 57.3x on every rotation.)

    THE GEOMETRY, WRITTEN OUT BECAUSE THE SIGNS ARE THE WHOLE THING.

      Contract 3.5's `yaw_deg` is positive LEFT and `pitch_deg` positive UP.
      `room.bearing_rad` is positive RIGHT with 0 on the optical axis, and
      image `y` grows DOWNWARD. A fixed world point at camera bearing `theta`
      sits at column `W/2 + f*tan(theta)` (`pixel_scale.focal_px`, the same
      pinhole the robot's own `look_at_image` builds its K from -- rules 12,
      "Head command": "K from 98 deg HFOV").

      Turn the head LEFT by `d`: the point is now further to the RIGHT of the
      new optical axis, `theta -> theta + d`, so the content moves in `+x`.
      Pitch the head UP by `d`: the point is now LOWER in the frame, so the
      content moves in `+y`.

          dx = +f_x * tan(d_yaw)
          dy = +f_y * tan(d_pitch)

    THE APPROXIMATION, AND IT IS THE SAME ONE THE LK PASS MADE. The exact
    shift is `f*(tan(theta+d) - tan(theta))`, which depends on WHERE in the
    frame the content is -- a rotation is not a translation of an image. This
    evaluates it at the optical axis (`theta = 0`). rules 4's estimator was a
    **median vector** over 50 points, which is also one translation for the
    whole frame and is wrong in the same way at the same places; so this is no
    worse in KIND than what it replaces. It is worse at the edges for large
    deltas: at the 0.8333 px threshold the error is nothing, and at a 20 deg
    tick-to-tick delta a point at the frame edge moves about 10 % further than
    the axis says. What consumes the number decides whether that matters --
    `TrackManager.assign` uses it to keep an IoU match alive through a pan,
    and IoU at 0.2 tolerates a tenth of a bbox.

    `f_y = f_x`: square pixels, which the two paths' exact 16:9-to-16:9 scale
    already assumes (`pixel_scale.assert_same_field_of_view`, which runs at
    import). If the Pi ever serves a non-square-pixel mode that assert is the
    thing that fails, not this.
    """
    f = focal_px(int(frame_w))
    dx = f * math.tan(math.radians(float(d_yaw_deg)))
    dy = f * math.tan(math.radians(float(d_pitch_deg)))
    # `frame_h` is taken and not used in the arithmetic, because f_y == f_x on
    # square pixels; it is on the signature so a caller with a different frame
    # is not silently given the default one, and so the day a non-square mode
    # appears the change is here rather than at every call site.
    del frame_h
    return dx, dy


class HeadPoseMotion:
    """`track.CameraMotion`, filled from the pose. Task 38 E.2.

    `track.NoCameraMotion`'s docstring names this exactly: "THE SEAM. Swap
    this object for one whose `shift()` reads a head-pose delta (when a gaze
    frame is frozen)". The frame is frozen (contract 3.5) and this is that
    object. Nothing in `track.py` changes: `TrackManager.assign` applies
    whatever `shift()` returns under the same `>= VIEWPOINT_SHIFT_PX` gate, to
    live and dead bboxes, centres and landmarks.

    THE CONTRACT OF `shift`, WHICH IS EASY TO GET WRONG ONCE: it is called
    exactly once per `assign`, and it must return the delta SINCE THE LAST
    CALL, not since some absolute reference. So this consumes its state. A
    second caller in the same tick would get `(0, 0)` and the first would have
    eaten the shift -- which is why `TrackManager` owns exactly one of these
    and nothing else may call `shift`. The viewpoint bump is taken from the
    same consumed delta, inside this method, for the same reason: two readers
    of one delta is two chances to disagree about whether the head moved.

    WITH NO POSE THIS IS `NoCameraMotion` EXACTLY. `shift` returns `(0.0, 0.0)`
    and `skipped_no_pose` counts it. BRIEF 639d: "no pose" is no MEASURED
    head pose fresh enough for the instant (`PoseReader.frame_pose` with
    `sent_fallback=False`); the pose the body was SENT is never the delta.
    That is the state this slice was in before the pose existed, it has a
    measured cost written down in `track.NoCameraMotion` ("tracks fork and
    re-merge through a head pan ... and re-joins the same pid and fires no
    second wake"), and it is what a run against a body with no motion will do
    all day.
    """

    name = "head_pose"

    def __init__(
        self,
        reader: PoseReader,
        *,
        viewpoints: Any = None,
        objects: Any = None,
        frame_w: int = DECODED_W,
        frame_h: int = DECODED_H,
    ) -> None:
        self.reader = reader
        #: `persistence.Viewpoints`, whose `bump()` this is the first caller
        #: of. Optional so a tracker can be built with the compensation and
        #: without the room-model bookkeeping (a bench, a unit test).
        self.viewpoints = viewpoints
        #: `objects.ObjectModel`, whose entities carry
        #: `head_positions_since_seen`. rules 1: every object's counter
        #: increments with the viewpoint index "unless it was just seen".
        self.objects = objects
        self.frame_w = int(frame_w)
        self.frame_h = int(frame_h)
        self._last: FramePose | None = None
        #: TASK 113 B.1: what was measured and not yet big enough to apply.
        #: Carried to the next tick instead of being discarded with the
        #: reference that produced it.
        self._residual: tuple[float, float] = (0.0, 0.0)
        #: How many ticks the shift was held rather than emitted. A run that
        #: holds every tick and never emits is a pan too slow to matter OR a
        #: threshold that has drifted; the counter is what tells them apart.
        self.held = 0
        #: TASK 113 B.1.1: how many applied shifts existed ONLY because the
        #: residual was carried -- a shift that crossed the gate on the back of
        #: ticks that would each have been discarded. `bumps` cannot say it:
        #: one large movement and a slow creep look identical there.
        self.bumps_from_residual = 0
        self.shifts = 0
        self.applied = 0
        self.skipped_no_pose = 0
        self.bumps = 0
        self.last_shift: tuple[float, float] = (0.0, 0.0)
        self.last_delta_deg: tuple[float, float] = (0.0, 0.0)

    def shift(self, now: float) -> tuple[float, float]:  # noqa: ARG002 -- the tick's clock, unused
        """The pose delta since the last call, in decoded pixels.

        `now` is the tracker's monotonic tick clock and is deliberately NOT
        used: the pose's own ordering is `pose_seq` and its own clock is
        `received_at`, and mixing a third clock in here would put a
        cross-domain subtraction inside the one function that must not have
        one. It stays on the signature because `track.CameraMotion` is a
        Protocol and this must satisfy it.
        """
        self.shifts += 1
        # BRIEF 639d: THE MEASURED HEAD, NOT THE SENT ONE. The picture moves by
        # what the head DID; the pose the body was SENT differs from it by
        # every degree the head failed to follow (a refused pose, a stalled
        # motor, a limiter clipping), so a sent delta is camera motion that did
        # not happen and misses motion that did. `frame_pose` is the one
        # reader (639); with no measurement fresh enough for this instant it
        # answers None and this takes the no-pose path below -- the sent pose
        # is never a stand-in. The instant is the reader's clock, as
        # `latest()` used.
        pose = self.reader.frame_pose(sent_fallback=False)
        if pose is None:
            # No measured pose, or one too old to be one. `NoCameraMotion`'s behaviour,
            # exactly, and counted so a run cannot claim compensation it did
            # not have. The previous pose is DROPPED as well: resuming from a
            # pose that is 5 s old would deliver 5 s of accumulated rotation as
            # one tick's shift and throw every track across the frame.
            self._last = None
            #: The RESIDUAL goes with the reference, and for the same reason:
            #: resuming from a pose 5 s old would deliver 5 s of rotation as
            #: one tick's shift. A held residual from before a pose gap is a
            #: delta whose other end no longer exists.
            self._residual = (0.0, 0.0)
            self.skipped_no_pose += 1
            self.last_shift = (0.0, 0.0)
            self.last_delta_deg = (0.0, 0.0)
            return (0.0, 0.0)
        previous, self._last = self._last, pose
        if previous is None or (pose.seq is not None and previous.seq == pose.seq):
            self.last_shift = (0.0, 0.0)
            self.last_delta_deg = (0.0, 0.0)
            return (0.0, 0.0)
        d_yaw = pose.yaw_deg - previous.yaw_deg
        d_pitch = pose.pitch_deg - previous.pitch_deg
        dx, dy = pose_shift_px(
            d_yaw_deg=d_yaw, d_pitch_deg=d_pitch,
            frame_w=self.frame_w, frame_h=self.frame_h,
        )
        self.last_delta_deg = (round(d_yaw, 4), round(d_pitch, 4))
        # TASK 113 B.1: THE SUB-THRESHOLD RESIDUAL IS CARRIED, NOT DROPPED.
        #
        # THE DEFECT. This function advances `self._last` unconditionally, so
        # the pose delta is CONSUMED whether or not anything uses it, and
        # `track.py:955` applies the shift only when `|dx| + |dy| >=
        # VIEWPOINT_SHIFT_PX`. A delta under that gate was therefore measured,
        # reported, discarded, and then unrecoverable -- the reference had
        # already moved past it.
        #
        # WHAT IT COST. `VIEWPOINT_SHIFT_PX` is a PER-TICK threshold, so the
        # angular rate it hides depends on the pull rate: 0.4577 deg/s at 8 Hz
        # and **0.8009 deg/s at the deployed 14 Hz** -- the band widens as the
        # robot looks faster. Under it nothing is compensated at all, while
        # `MIN_BBOX_MOTION_PX` 4.1667 px is about five sub-threshold ticks, so
        # a picture on the wall drifts across the frame and is validated as a
        # MOVING PERSON in half a second under a slow scan (task 113 A.2).
        # That is Ryan's "a picture on the wall" reaching the room model by way
        # of the robot's own head.
        #
        # THE FIX IS ARITHMETIC AND NOT POLICY. A measured delta is held until
        # it is big enough to be applied, and then applied in full. Nothing is
        # invented, nothing is thresholded differently, and the total rotation
        # reported over any span is unchanged -- it arrives in fewer, larger
        # pieces. Priced before it was built: the picture is never validated at
        # any pan rate, and a real person still validates, at worst 0.285 s
        # later.
        #: Whether anything was PENDING coming into this tick. Not "was
        #: something held on this tick": the holding happened on the ticks
        #: BEFORE the one that finally crosses, and on that tick `held` does
        #: not move at all -- which is why the first version of this counter
        #: read zero on a creep it was watching.
        had_pending = self._residual != (0.0, 0.0)
        dx += self._residual[0]
        dy += self._residual[1]
        if abs(dx) + abs(dy) < VIEWPOINT_SHIFT_PX:
            #: Held. `last_shift` is what was APPLIED, so it is zero here --
            #: a reader of the counters must never be told a shift went out
            #: that did not, and the pending amount lives in `_residual` with
            #: `held` counting the ticks.
            self._residual = (dx, dy)
            self.held += 1
            self.last_shift = (0.0, 0.0)
            return (0.0, 0.0)
        self._residual = (0.0, 0.0)
        self.last_shift = (dx, dy)
        bumps_before = self.bumps
        self._maybe_bump(dx, dy)
        #: TASK 113 B.1.1: THE FIX CARRIES ITS OWN WITNESS.
        #:
        #: The whole finding was a blind band that nothing on the tick row
        #: could see, and B.1 on its own is no different: a bump from one large
        #: shift and a bump from an accumulated residual are the same number in
        #: `bumps`. This counts the second kind, so a reader of the tick row can
        #: tell "the head moved a lot" from "the head crept and we finally
        #: applied it" -- and can see the fix working at all, which today needs
        #: a face to appear before anything else about this task does.
        if had_pending and self.bumps > bumps_before:
            self.bumps_from_residual += 1
        return dx, dy

    def _maybe_bump(self, dx: float, dy: float) -> None:
        """rules 1, "What counts as a new viewpoint", re-derived.

        The source rule is `bump_head_position()` when the LK estimate is
        `>= 1.0 px` at 2304 wide (`presence.py:2695-2702`, `215`), and
        `persistence.VIEWPOINT_SHIFT_PX` already carries that to 0.8333 px on
        the decoded frame. The port note is "re-derive: the plan uses TF pose,
        not optical flow" -- so the THRESHOLD is unchanged and only the
        ESTIMATOR changes, which is the narrowest reading of the note and the
        one that keeps the 2-viewpoint forget rule meaning what it meant.

        The SAME threshold `TrackManager.assign` applies to the same numbers,
        imported from the same constant, because a viewpoint that counted at a
        shift the tracker ignored would be two answers to one question.
        """
        from .persistence import VIEWPOINT_SHIFT_PX

        if abs(dx) + abs(dy) < VIEWPOINT_SHIFT_PX:
            return
        self.bumps += 1
        if self.viewpoints is not None:
            self.viewpoints.bump()
        if self.objects is not None:
            bump = getattr(self.objects, "bump_viewpoint", None)
            if callable(bump):
                bump()

    def describe(self) -> dict[str, Any]:
        from .persistence import VIEWPOINT_SHIFT_PX

        return {
            "estimator": self.name,
            "applied_at_px": round(VIEWPOINT_SHIFT_PX, 4),
            "last_delta_deg": list(self.last_delta_deg),
            "last_shift_px": [round(self.last_shift[0], 3),
                              round(self.last_shift[1], 3)],
            "why": ("the MEASURED head pose from contract 3.5, relayed by the "
                    "brain into state.body_pose and read back over the store "
                    "socket (task 38 E.2, brief 639d). With no measured pose, "
                    f"or one older than {MEASURED_STALE_S} s, this is "
                    "track.NoCameraMotion exactly and skipped_no_pose counts it"),
            "counters": {
                "shifts": self.shifts,
                "skipped_no_pose": self.skipped_no_pose,
                "bumps": self.bumps,
                # TASK 113 B.1: how many ticks were HELD because the measured
                # delta was under `VIEWPOINT_SHIFT_PX`, and how many applied
                # shifts existed only because those were carried rather than
                # discarded. Without the second, B.1 has no witness on the tick
                # row at all: a bump from one large shift and a bump from an
                # accumulated creep are the same number in `bumps`.
                "held": self.held,
                "bumps_from_residual": self.bumps_from_residual,
            },
        }


__all__ = [
    "FOLLOW_CLEAR_RAD",
    "FOLLOW_GAP_RAD",
    "FOLLOW_HOLD_S",
    "MEASURED_STALE_S",
    "POSE_RING",
    "POSE_STALE_S",
    "POSE_TABLE",
    "SOURCE_MEASURED",
    "SOURCE_SENT",
    "FollowState",
    "FramePose",
    "HeadPose",
    "HeadPoseMotion",
    "PoseReader",
    "pose_shift_px",
]
