"""**The double tap**: two knocks on the robot's head toggle the mute.

Task 39 Part E, from Ryan's decision of 2026-09-15 05:57Z, his words:

    "I would like the robot's 'double tap' action to persist, but the mute
    action can trigger the console's mute it does not need a separate mute
    mechanism."

So the gesture persists and the mute does not multiply. The body reports the
raw `touch` edges of contract 3.6 and **holds no mute opinion**; this module
recognises the gesture from those edges and calls `body/mute.py`, which is the
same switch the console's button throws. One mute, and the brain owns it.

THE COUPLING IS NOT NEW, AND THAT IS THE ARGUMENT. The deployed app already
did exactly this: `robot/src/rrrobot/config.py:548-552` says the double bump
"toggles the console mic-mute (the SAME state as the brain's mute button: the
gesture POSTs /web/robot/mute so button and gesture stay interchangeable)", and
`TOUCH_BUMP_COOLDOWN_S`'s own trailing comment is "debounce the mute toggle".
Ryan's decision therefore moves an existing coupling to where the state lives;
it does not invent one.

=========================================================================
THE VALUES, WRITTEN OUT -- NOT "THE DETECTOR'S DEFAULTS"
=========================================================================

Two spikes `0.15 s .. 1.4 s` apart fire; a lone first spike expires after the
max gap; a fire starts a `2.0 s` cooldown. Sources, verified 2026-09-15 against
the read-only checkout:

    TOUCH_BUMP_MIN_GAP_S   0.15  `RRRobot/robot/src/rrrobot/config.py:571`
                                 trailing comment: "closer = same knock"
    TOUCH_BUMP_MAX_GAP_S   1.4   `config.py:572`
    TOUCH_BUMP_COOLDOWN_S  2.0   `config.py:573`  "debounce the mute toggle"
    TOUCH_WARMUP_S        10.0   `config.py:558`
    DoubleBumpDetector           `robot/src/rrrobot/touch.py:181-211`
    TouchSensor's construction   `touch.py:247-251`

**0.9 IS THE VALUE MEASURED WRONG, AND IT IS THE CONSTRUCTOR'S OWN DEFAULT.**
`DoubleBumpDetector.__init__` (`touch.py:185-186`) declares
`max_gap_s: float = 0.9`. The shipped app never meets it, because `TouchSensor`
passes `config.TOUCH_BUMP_MAX_GAP_S` -- 1.4 -- on every construction. The
config's own comment says why 0.9 is wrong, dated:

    "Hardware 2026-07-11: natural bump-bump cadence measured ~1.0-1.1 s;
     0.9 expired real pairs"

A max gap BELOW the measured cadence expires real pairs, so a lift that took
the constructor's defaults would give a gesture that works sometimes and is
dead the rest of the time -- which does not read as a wrong constant, it reads
as a flaky touch sensor, and it would be chased in the sensor.

SO 0.9 IS MADE UNREACHABLE, TWICE OVER:

1. `DoubleTap.__init__` takes **no gap arguments at all**. There is no
   `max_gap_s=` keyword on the detector to pass 0.9 to. The only way to vary
   the thresholds is to build a `Thresholds`, which is one object with one
   place to look at.
2. `Thresholds.__post_init__` **refuses** any `max_gap_s` below
   `MAX_GAP_FLOOR_S`, with the 2026-07-11 measurement in the message. The floor
   is 1.2 s: above the measured 1.0-1.1 s cadence, below the shipped 1.4, so it
   admits the value that works and refuses the one that was measured not to.

`tests/rules/test_double_tap.py` asserts both: `Thresholds(max_gap_s=0.9)`
raises, and `inspect.signature(DoubleTap.__init__)` carries no parameter whose
name contains `gap`.

=========================================================================
THE WARM-UP SUPPRESSION IS PART OF THE GESTURE, NOT AN OPTION
=========================================================================

`TOUCH_WARMUP_S = 10.0`, `config.py:558`, trailing comment quoted whole:
"no fires this long after start -- startup settling (motor enable, neutral
goto, load spikes) reads as touch". Whoever owns the gesture owns this, or the
robot mutes itself on every start -- silently, because a muted robot looks like
a robot that is not listening.

So the suppression is INSIDE the detector, not at the caller: `update` returns a
`Tap` with `detected` and `fired` as separate fields, and inside the warm-up it
returns `detected=True, fired=False, reason="warmup"`. A caller cannot forget
to apply it, because there is no boolean to forget -- the result has no
`__bool__`, so `if detector.update(...)` is a TypeError rather than a bug.

WHICH CLOCK THE WARM-UP RUNS ON. The body's, not the brain's. A brain restart
must not mute the gesture for ten seconds, and a body that has just booted must
have it muted, so the start instant is taken from `status.uptime_s`
(contract 3.10) when a status frame has been seen: `started_at = now -
uptime_s`. Before the first status frame -- at most five seconds, since the
body sends one every five -- it falls back to the socket's connect time, which
is a bound and not a guess, and never a permanent suppression.

A NEGATIVE RESULT NOT TO RETRY. A head-pet detector "lived here briefly --
removed 2026-07-11, the pose-disturbance signal wasn't reliable enough"
(`RRRobot/robot/src/rrrobot/touch.py:3-4`); `config.py:554-555` records the
same removal as "the sustained pose-disturbance signal fired on phantom
contact". One gesture, and this is it.
"""

from __future__ import annotations

import dataclasses
import logging
from typing import Any

log = logging.getLogger(__name__)

__all__ = [
    "BUMP_COOLDOWN_S",
    "BUMP_MAX_GAP_S",
    "BUMP_MIN_GAP_S",
    "GESTURE_SENSOR",
    "MAX_GAP_FLOOR_S",
    "SUPPRESSED_WARMUP",
    "SUPPRESS_REASONS",
    "THRESHOLDS",
    "TOUCH_WARMUP_S",
    "DoubleTap",
    "GestureRecogniser",
    "Tap",
    "Thresholds",
]

#: `RRRobot/robot/src/rrrobot/config.py:571`. "closer = same knock" -- two
#: spikes this close are one knock's ringing, not two taps.
BUMP_MIN_GAP_S = 0.15

#: `config.py:572`. "farther = two unrelated knocks. Hardware 2026-07-11:
#: natural bump-bump cadence measured ~1.0-1.1 s; 0.9 expired real pairs."
BUMP_MAX_GAP_S = 1.4

#: `config.py:573`, whose own trailing comment is "debounce the mute toggle" --
#: the proof that this gesture was always the mute.
BUMP_COOLDOWN_S = 2.0

#: `config.py:558`. "no fires this long after start -- startup settling (motor
#: enable, neutral goto, load spikes) reads as touch."
TOUCH_WARMUP_S = 10.0

#: **The floor that makes 0.9 unreachable.** Above the measured 1.0-1.1 s
#: cadence and below the shipped 1.4, so it admits every value that was
#: measured to work and refuses the one that was measured not to. See the
#: module docstring.
MAX_GAP_FLOOR_S = 1.2

#: Contract 3.6's `sensor` vocabulary. The gesture is the head's: a bump on an
#: antenna is a different contact with a different meaning, and pairing a head
#: knock with an antenna knock would be two unrelated touches read as one
#: gesture. The Pi had one channel and therefore no such question.
GESTURE_SENSOR = "head"

#: Why a DETECTED tap did not fire. One member today, and the tuple is here so
#: that a second one cannot be added without the row's vocabulary growing with
#: it.
#:
#: **THE COOLDOWN IS NOT IN THIS SET, AND THAT IS NOT AN OVERSIGHT.** The
#: cooldown suppresses the SPIKE, before any pair can form
#: (`touch.py:198-200`: a spike inside the cooldown returns without touching
#: the pending first), so there is never a detected tap for it to suppress.
#: Listing it here would give the row a reason that can never appear and the
#: snapshot a counter that can only ever read zero -- the "check that measures
#: nothing" fault in miniature. The spikes it swallows are counted as
#: `cooldown_spikes` instead, which is a number that moves.
SUPPRESSED_WARMUP = "warmup"
SUPPRESS_REASONS: tuple[str, ...] = (SUPPRESSED_WARMUP,)


@dataclasses.dataclass(frozen=True, slots=True)
class Thresholds:
    """The four numbers, in one object, validated on construction.

    Frozen: a threshold that can be reassigned after the detector is built is a
    threshold that can be reassigned to 0.9.
    """

    min_gap_s: float = BUMP_MIN_GAP_S
    max_gap_s: float = BUMP_MAX_GAP_S
    cooldown_s: float = BUMP_COOLDOWN_S
    warmup_s: float = TOUCH_WARMUP_S

    def __post_init__(self) -> None:
        if self.max_gap_s < MAX_GAP_FLOOR_S:
            raise ValueError(
                f"max_gap_s={self.max_gap_s} is below the floor "
                f"{MAX_GAP_FLOOR_S}. Hardware 2026-07-11: natural bump-bump "
                "cadence measured ~1.0-1.1 s and 0.9 expired real pairs "
                "(RRRobot config.py:572). A max gap under the measured cadence "
                "makes the gesture intermittently dead and reads as a flaky "
                "sensor."
            )
        if not 0.0 < self.min_gap_s < self.max_gap_s:
            raise ValueError(
                f"min_gap_s={self.min_gap_s} must be positive and below "
                f"max_gap_s={self.max_gap_s}: below it there is no window at "
                "all, and a zero admits one knock's ringing as two taps."
            )
        if self.cooldown_s <= 0.0:
            raise ValueError(
                f"cooldown_s={self.cooldown_s} must be positive: its own "
                "comment in the source is 'debounce the mute toggle', and a "
                "mute with no debounce flickers on one knock's ringing."
            )
        if self.warmup_s < 0.0:
            raise ValueError(
                f"warmup_s={self.warmup_s} must not be negative: motor enable, "
                "the neutral goto and start-up load spikes all read as touch "
                "(RRRobot config.py:558), so the robot mutes itself on every "
                "start without it."
            )


#: The one the process uses. Built once, at import, so a construction error is
#: a start-up failure rather than a first-touch failure.
THRESHOLDS = Thresholds()


@dataclasses.dataclass(frozen=True, slots=True)
class Tap:
    """What one edge did. **`detected` and `fired` are separate fields.**

    A suppressed tap is a real observation -- it is what tells a reader that
    the sensor worked and the rule refused -- so it is reported, not dropped.
    There is deliberately no `__bool__`: `if detector.update(...)` must not
    compile into "a suppressed warm-up tap toggled the mute".
    """

    detected: bool = False
    fired: bool = False
    reason: str = ""
    #: Seconds between the two spikes, when there were two.
    gap_s: float | None = None

    def __bool__(self) -> bool:  # pragma: no cover - the point is that it raises
        raise TypeError(
            "Tap has no truth value: read `.fired` (the gesture toggles the "
            "mute) or `.detected` (two knocks were seen, and may have been "
            "suppressed by the warm-up or the cooldown)."
        )


class DoubleTap:
    """Two spikes `min_gap_s .. max_gap_s` apart, with a cooldown and a warm-up.

    `RRRobot/robot/src/rrrobot/touch.py:181-211`'s `DoubleBumpDetector`,
    carried with two changes and no third:

    * **no gap arguments on the constructor** (module docstring, trap 1);
    * **the warm-up is inside** rather than at the caller (module docstring).

    The state machine is the original's, statement for statement: a spike
    inside the cooldown is ignored; a first spike with no pending first, or one
    whose pending first has aged past the max gap, becomes the new first; a
    second spike closer than the min gap is one knock still ringing and is
    ignored WITHOUT clearing the pending first; otherwise it fires. A
    non-spike sample expires a pending first once it is older than the max gap.
    """

    __slots__ = ("thresholds", "_first_t", "_last_fire_t", "detected", "fired",
                 "suppressed", "cooldown_spikes")

    def __init__(self, thresholds: Thresholds | None = None) -> None:
        self.thresholds = THRESHOLDS if thresholds is None else thresholds
        self._first_t: float | None = None
        self._last_fire_t: float | None = None
        self.detected = 0
        self.fired = 0
        #: reason -> count. Both members of `SUPPRESS_REASONS` are pre-seeded,
        #: so a zero here is a measured zero and not a missing key.
        self.suppressed: dict[str, int] = dict.fromkeys(SUPPRESS_REASONS, 0)
        #: Spikes swallowed by the cooldown. See `SUPPRESS_REASONS`.
        self.cooldown_spikes = 0

    def update(self, spike: bool, now: float, *, armed_at: float | None) -> Tap:
        """One sample. `armed_at` is when the BODY started, for the warm-up.

        `armed_at` is required and may be None: None means the body's start is
        not known, and a gesture with an unknown start is suppressed rather
        than fired, because the failure it guards against is the robot muting
        itself at boot. It is a keyword with no default so a caller cannot pass
        the warm-up by omission.
        """
        th = self.thresholds
        if not spike:
            if self._first_t is not None and (now - self._first_t) > th.max_gap_s:
                self._first_t = None
            return Tap()
        if self._last_fire_t is not None and (now - self._last_fire_t) < th.cooldown_s:
            self.cooldown_spikes += 1
            return Tap()
        if self._first_t is None or (now - self._first_t) > th.max_gap_s:
            self._first_t = now
            return Tap()
        gap = now - self._first_t
        if gap < th.min_gap_s:
            # Same knock still ringing -- keep waiting. The pending first is
            # NOT cleared, which is the original's behaviour and matters: a
            # ringing sensor would otherwise reset the window on every bounce
            # and no pair could ever complete.
            return Tap()
        self._first_t = None
        self.detected += 1
        warm = self._warmup_reason(now, armed_at)
        if warm is not None:
            # Detected, logged and SUPPRESSED. The fire clock is not stamped:
            # a suppressed tap must not start a cooldown that would then eat
            # the real tap two seconds later.
            self.suppressed[warm] += 1
            log.info(
                "gesture: double tap detected and suppressed (%s), gap %.3f s",
                warm, gap,
            )
            return Tap(detected=True, fired=False, reason=warm, gap_s=gap)
        self._last_fire_t = now
        self.fired += 1
        return Tap(detected=True, fired=True, reason="", gap_s=gap)

    def _warmup_reason(self, now: float, armed_at: float | None) -> str | None:
        if armed_at is None:
            return SUPPRESSED_WARMUP
        return SUPPRESSED_WARMUP if (now - armed_at) < self.thresholds.warmup_s else None

    def reset(self) -> None:
        """`touch.py:210-211`. Forget the pending first; keep the cooldown."""
        self._first_t = None

    def snapshot(self) -> dict[str, Any]:
        return {
            "detected": self.detected,
            "fired": self.fired,
            "suppressed": dict(self.suppressed),
            "cooldown_spikes": self.cooldown_spikes,
        }


class GestureRecogniser:
    """One per brain process: the body's `touch` edges in, the mute switch out.

    Shared across connections for the reason `BodyTelemetry` is: a
    per-connection detector would lose its cooldown on every reconnect, and the
    body reconnects with a 250 ms to 5 s backoff (contract 2.4).

    **It holds no mute state.** It calls `switch.toggle(source="gesture")` and
    reads the answer; the state lives in `body/mute.py` and in the store row
    the console's button writes. That is the whole of Ryan's decision, and
    `tests/rules/test_one_mute.py` asserts there is exactly one writer of it.
    """

    def __init__(
        self,
        switch: Any,
        *,
        thresholds: Thresholds | None = None,
        ledger: Any = None,
    ) -> None:
        self.switch = switch
        self.detector = DoubleTap(thresholds)
        #: `(row) -> Any`, the same sink `BodyTelemetry` writes through. One
        #: row per DETECTED tap, fired or suppressed -- a warm-up suppression
        #: leaves no other trace anywhere, and "the gesture is dead" and "the
        #: gesture fired and the mute did not move" have to be different
        #: readings.
        self.ledger = ledger
        #: session id -> the body's start instant on the brain's clock, or None
        #: while it is unknown. See the module docstring's "which clock".
        self._started: dict[str, float | None] = {}
        self.toggles = 0
        self.errors = 0

    # -- what the body's socket tells us ------------------------------------

    def note_connect(self, session_id: str, *, now: float) -> None:
        """The body's socket opened. A BOUND on the body's start, not the
        start itself: a body that has been up for hours and reconnected after a
        LAN flap must not have its gesture suppressed for ten seconds, so this
        is replaced by the first `status` frame's `uptime_s`."""
        self._started.setdefault(session_id, now)

    def note_uptime(self, session_id: str, uptime_s: float | None, *, now: float) -> None:
        """Contract 3.10's `status.uptime_s`: "seconds since the body process
        started, not since the socket opened". The warm-up's real clock.

        Taken as the EARLIER of what we had and what this implies, so a bound
        from `note_connect` can only move backwards -- towards the body's true
        start -- and the warm-up can never be re-armed by a later frame.
        """
        if uptime_s is None:
            return
        implied = now - float(uptime_s)
        held = self._started.get(session_id)
        self._started[session_id] = implied if held is None else min(held, implied)

    def forget(self, session_id: str) -> None:
        self._started.pop(session_id, None)

    # -- the edge -----------------------------------------------------------

    def touch(self, data: dict[str, Any], *, session_id: str, now: float) -> Tap:
        """One `touch` frame (contract 3.6), already parsed by `v2.parse`.

        A spike is a PRESS on the gesture's sensor: `touched: true` on `head`.
        A release carries `held_ms` and is fed in as a non-spike, which is what
        expires a lone first knock -- the body sends both edges, so the
        detector sees the gaps it needs without a timer of its own.
        """
        if data.get("sensor") != GESTURE_SENSOR:
            return Tap()
        spike = bool(data.get("touched"))
        tap = self.detector.update(spike, now, armed_at=self._started.get(session_id))
        if not tap.detected:
            return tap
        muted: bool | None = None
        if tap.fired:
            muted = self._toggle(session_id)
        self._record(tap, session_id=session_id, muted=muted)
        return tap

    def _record(self, tap: Tap, *, session_id: str, muted: bool | None) -> None:
        """One `body.gesture` ledger row per detected tap. Never raises.

            select json from ledger where source='gateway'
              and json_extract(json,'$.event')='body.gesture'

        WHO READS IT. `GET /api/ledger` serves any row in the table, and the
        row sits beside the `body.touch` edges it was recognised from, on the
        same source and the same writer, so one query returns both. **Nothing
        in the running brain decides anything on it** -- the decision is the
        `MuteSwitch` call, which has already happened by the time this is
        written -- and that is recorded here rather than implied, the same
        sentence `body/telemetry.py` writes about `state.body_pose`.
        """
        if self.ledger is None:
            return
        from ..row_keys import BODY_GESTURE_EVENT, EVENT

        try:
            self.ledger({
                EVENT: BODY_GESTURE_EVENT,
                "session_id": session_id,
                "gesture": "double_tap",
                "fired": tap.fired,
                #: "" on a fire; `warmup` or `cooldown` on a suppression.
                "suppressed": tap.reason,
                "gap_s": None if tap.gap_s is None else round(tap.gap_s, 3),
                #: What the mute became, or None when the tap did not fire or
                #: the switch refused. `fired` True with `muted` None is the
                #: store failing, which is a different fault from a suppression.
                "muted": muted,
            })
        except Exception:  # noqa: BLE001 - the instrument never stops the robot
            self.errors += 1
            log.exception("gesture: the body.gesture row could not be written")

    def _toggle(self, session_id: str) -> bool | None:
        """Throw the console's switch. Never raises: a store that refuses the
        write is logged and stepped over, the rule `BodyTelemetry` states.

        Returns what the mute became, or None when the switch refused -- which
        is the reading that separates "nobody tapped" from "the tap fired and
        the mute did not move".
        """
        try:
            result = self.switch.toggle(source="gesture", session=session_id)
        except Exception:  # noqa: BLE001 - the instrument never stops the robot
            self.errors += 1
            log.exception("gesture: the double tap could not toggle the mute")
            return None
        self.toggles += 1
        muted = bool(result.get("muted")) if isinstance(result, dict) else bool(result)
        log.info("gesture: double tap %s the microphone",
                 "muted" if muted else "unmuted")
        return muted

    def snapshot(self) -> dict[str, Any]:
        """For `/health`. `toggles` beside `detected` is what separates "the
        gesture fired and the mute did not move" from "nobody tapped"."""
        return {**self.detector.snapshot(), "toggles": self.toggles,
                "errors": self.errors}
