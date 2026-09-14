"""What `AttentionVoice` reads, and the one number in it that is a trap.

SCOPE. This module is the INPUT CONTRACT of the gaze voice and nothing
more. The state machine that produces these targets -- the camera worker's
ACQUIRE / TRACK / WAITING / CALM_HOLD / SCAN loop -- is Part D.2's, not
D.1's, and is not here. What is here is the shape `AttentionVoice.contribute`
duck-types (`voices.py:1312-1368`) and the weight rule that shape carries,
because the rule is the thing a port loses.

TRAP 1, WHICH IS A REMOVED DESIGN AND NOT A STALE NUMBER

  `docs/rules/body-motion.md` section 17, on `camera_worker.py:86-92`:

    the comment says   weight "0.8 -- WAITING (slight decay; we still want
                       to hold the last face position briefly)"
    the code does      `waiting_weight = max(0, 1 - elapsed/face_lost_delay)`,
                       a linear decay 1.0 -> 0.0
    which runs         the decay

  The docstring is not merely out of date. The fixed 0.8 step-down WAS a
  bug, and the bug has a name and a description three hundred lines below
  the docstring that still advertises it (`camera_worker.py:1791-1809`):

    "MediaPipe drops the occasional frame during user motion (motion blur,
    small-face detection threshold). A sub-tick drop with the old step-down
    (1.0 -> 0.8) caused the other voices (Breathing etc.) to immediately
    pull the head slightly toward neutral; the next tick's re-acquisition
    snapped it back to 1.0 and the head jumped back to the face. Done
    ~1x/s during sustained motion this reads as the head 'ping-ponging
    between current and last positions'."

  A single dropped frame under the decay costs about 0.008 of weight (one
  25 Hz tick, 0.04 s, out of a 5 s window), so the snap-back is invisible;
  under the step-down it cost 0.2 in one tick, which is visible and was
  seen. A port that implements the docstring reintroduces a bug that was
  found and fixed once, in the one place -- the head following a face --
  where it will be judged by eye.

  So the decay lives HERE, as one function with the rule in its name, and
  `test_the_waiting_weight_decays_linearly_and_is_never_a_fixed_step`
  fails against the 0.8 step-down. The docstring's number appears nowhere
  in this package except in this explanation of why it is wrong.

UNTESTED UNTIL THE ROBOT

  `FACE_LOST_DELAY_S` is carried from `camera_worker.py:463` (5.0 s) and
  nothing here has ever run against a real detector, so the claim "one
  dropped frame costs about 0.008" is arithmetic on a 25 Hz tick rate
  (`camera_worker.py:_TICK_HZ`), not a measurement on this box.
"""

from __future__ import annotations

from dataclasses import dataclass

#: `camera_worker.py:463`. How long the head holds the last face position
#: after detection stops -- and, because the weight decays across exactly
#: this window, how long the release to neutral takes.
FACE_LOST_DELAY_S = 5.0

#: `camera_worker.py:_TICK_HZ`. The attention loop's own rate, carried only
#: so the cost of one dropped frame can be stated in weight rather than in
#: seconds. It is NOT the motion tick rate (47 Hz, `integrator.TARGET_HZ`).
ATTENTION_TICK_HZ = 25.0

#: What produced a target, for diagnostics. Consumers may weight by source;
#: the voice itself does not.
SOURCES: tuple[str, ...] = ("face", "scan", "interp_out", "neutral", "refresh")


@dataclass(frozen=True)
class AttentionTarget:
    """Where the head and body want to point: RAW targets, never smoothed.

    `head_xyzrpy` is `(tx, ty, tz, roll, pitch, yaw)` in metres and radians,
    or `None` for "no opinion -- let the channels rest at their zero pose".
    `AttentionVoice` discards the roll component (`voices.py:1313`).

    NO SMOOTHING HAPPENS ON THIS SIDE. The integrator's spring is the only
    filter, and that is section 16 item 1 of the rules: "Two smoothers in
    series is the bug ... Anything that smooths on the brain side has to be
    argued for." A `gaze` frame from the brain becomes one of these and the
    spring does the rest.

    `weight` is the bus-level contribution weight. `head_gain` multiplies the
    HEAD-ROTATION pull weight only, never body yaw -- the edge-aware
    responsiveness boost. Frozen because `AttentionVoice` reads it from
    another thread every tick.
    """

    head_xyzrpy: tuple[float, float, float, float, float, float] | None
    body_yaw: float | None
    weight: float
    source: str = "neutral"
    head_gain: float = 1.0


def waiting_weight(
    elapsed_s: float, *, face_lost_delay_s: float = FACE_LOST_DELAY_S
) -> float:
    """The WAITING weight: a LINEAR decay from 1.0 to 0.0, never a step.

    `max(0.0, 1.0 - elapsed/face_lost_delay)`, which is
    `camera_worker.py:1808-1809` verbatim. Read this module's docstring
    before changing it: the constant 0.8 that the `AttentionTarget`
    docstring in the source advertises is the bug this replaced.

    At the attention loop's 25 Hz, one dropped frame is 0.04 s of a 5 s
    window and costs 0.008 of weight. A one-second gap costs 0.2 -- the
    whole of the old step-down -- which is the point: a sustained absence
    should release the head, and a single dropped frame should not.
    """
    if face_lost_delay_s <= 0.0:
        # A zero window cannot decay across anything. Releasing at once is
        # the safe side: the head drifts home rather than holding a face
        # that is gone.
        return 0.0
    decay_fraction = min(1.0, max(0.0, elapsed_s) / face_lost_delay_s)
    return max(0.0, 1.0 - decay_fraction)


def cost_of_one_dropped_frame(
    *,
    face_lost_delay_s: float = FACE_LOST_DELAY_S,
    tick_hz: float = ATTENTION_TICK_HZ,
) -> float:
    """How much weight one missed detection costs. ~0.008 at the defaults.

    Exists so the number in the rules file is computed rather than quoted:
    a reader who changes `face_lost_delay_s` gets the new cost instead of a
    comment that has quietly stopped being true.
    """
    return (1.0 / tick_hz) / face_lost_delay_s


__all__ = [
    "ATTENTION_TICK_HZ",
    "FACE_LOST_DELAY_S",
    "SOURCES",
    "AttentionTarget",
    "cost_of_one_dropped_frame",
    "waiting_weight",
]
