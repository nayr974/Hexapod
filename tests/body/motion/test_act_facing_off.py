"""`facing: false`: a composed act animates without aiming the head.

BODY 0.8.10, BRIEF 156(b)'s BODY HALF. The brain sends `facing: false` on the
`emotion` frame of a COMPOSED ACT during an active conversation; this body
answers by withholding that activation's pulls on the two channels that decide
where the head POINTS, and keeping everything else.

WHY THIS IS HERE AND NOT A BOUND

  Body 0.8.9 bounded EVERY emotion's facing pulls to 3.00 deg because the
  social layer's composed act fired `curious` on an answer and took the head
  55.04 deg off Ryan's face. Ryan, 2026-10-12: the reply animations "have been
  working prefectly previously" and the lurch "was introduced by other
  conflicting logic". So the bound came off (task 156(a),
  `test_emotion_full_range.py`) and the suppression went back to 0.5 -- which
  on its own is a REGRESSION, because the tracker halves itself to 0.75 for
  any active emotion AND the 48.70 deg sway returns at full authority: two
  mechanisms pulling the head off him in one tick. 0.5 was right for years
  because no 49 deg FACING sway ever arrived during an answer. This field
  restores that precondition at the emission, which is where it belongs.

THE WIRE, AND WHY ONLY A BOOLEAN CROSSES IT

  4.12's `$defs/emotion` is `"additionalProperties": true`, and
  `anchor_samples` (added 2026-09-18) is the stated pattern: "a new body
  receiving no `anchor_samples` behaves exactly as it does today, and an old
  body receiving one ignores it. Neither half waits for the other." `facing`
  is the same shape -- ABSENT MEANS TODAY'S BEHAVIOUR, every channel the spec
  names.

  WHICH channels a withheld `facing` means is the BODY's business
  (`channels.FACING_CHANNELS`), never the wire's. The brain does not learn
  this body's channel vocabulary and no channel list is read off a frame, so
  the body can re-draw that tuple without a protocol change.

THE PARSE IS AN ALLOWLIST, AND THAT IS LOAD-BEARING

  `BRAIN_GAZE_POLICY` parses through a denylist, so `00` reads ON: a typo
  turns a knob on. Here a typo must fail SAFE, and safe is the FULL
  behaviour Ryan has just had restored -- a frame carrying `facing: 0` or
  `facing: "no"` keeps its whole animation and is counted in
  `emotion.facing_bad`, rather than quietly flattening it again.
"""

from __future__ import annotations

import math

import pytest
from body.motion.bus import ForceBus
from body.motion.channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
    FACING_CHANNELS,
    N_CHANNELS,
)
from body.motion.consumer import MotionFrames
from body.motion.emotion import MAX_INTENSITY, EmotionState
from body.motion.integrator import TARGET_HZ
from body.motion.voices import EmotionVoice

DT = 1.0 / TARGET_HZ
DEG = 180.0 / math.pi

#: `curious`'s full animation on its one remaining FACING channel, the chin-up
#: `StaticPull(CH_HEAD_PITCH, -0.22, 0.4)`. BRIEF 377 (decision 146) took the
#: 0.85 rad yaw sway out of the spec entirely, so the field-absent guard is
#: asserted on pitch, the facing channel the field still governs, and on the
#: roll sway that replaced the yaw.
CURIOUS_PITCH_WEIGHT = 0.4
CURIOUS_PITCH_TARGET = -0.22

#: Every channel that is NOT a facing channel, with `curious`'s own
#: non-facing pulls among them. These must read IDENTICALLY with and without
#: the field, so the field cannot become a second blanket flattening.
NON_FACING = (
    CH_HEAD_ROLL, CH_HEAD_TZ, CH_BODY_YAW, CH_ANT_LEFT, CH_ANT_RIGHT,
)


def _bus(emotion: str, *, facing: bool, t: float = 0.0) -> ForceBus:
    state = EmotionState()
    state.bump(emotion, MAX_INTENSITY, 0.0, facing=facing)
    bus = ForceBus(N_CHANNELS)
    EmotionVoice(state).contribute(t=t, dt=DT, bus=bus, my_factor=1.0)
    return bus


class _Manager:
    """A `MovementManager` duck type recording what the consumer queued."""

    def __init__(self) -> None:
        self.bumps: list[tuple[str, float, bool]] = []
        self.clears = 0

    def queue_emotion(
        self, emotion_name: str, delta: float = 0.8, *, facing: bool = True,
    ) -> None:
        self.bumps.append((emotion_name, delta, facing))

    def queue_emotion_clear(self) -> None:
        self.clears += 1


def _frame(**extra) -> dict:
    frame = {"type": "emotion", "tag": "curious", "intensity": 1.0}
    frame.update(extra)
    return frame


# ---------------------------------------------------------------------
# The vocabulary
# ---------------------------------------------------------------------


def test_the_facing_channels_are_the_two_that_aim_the_head() -> None:
    """head.pitch and head.yaw, and nothing else.

    Pinned as a SET so the order of the tuple is not load-bearing, and
    asserted to exclude roll, the translations, body_yaw and the antennas --
    each of which `channels.py` gives its own reason. Were `body_yaw` ever
    added here, a composed act would stop leaning with the head and the
    dog-head-tilt would lose half of what makes it read.
    """
    assert set(FACING_CHANNELS) == {CH_HEAD_PITCH, CH_HEAD_YAW}
    for ch in NON_FACING:
        assert ch not in FACING_CHANNELS


# ---------------------------------------------------------------------
# The behaviour
# ---------------------------------------------------------------------


def test_facing_off_contributes_zero_facing_pull() -> None:
    """Not a smaller pull. ZERO weight on both facing channels.

    The whole point of 156(b) over 0.8.9 is that an act gives the channel UP
    rather than being allowed a reduced share of it: a reduced share is what
    the 3 deg bound was, and it is what flattened the eleven animations.
    """
    bus = _bus("curious", facing=False, t=0.0)
    for ch in FACING_CHANNELS:
        target, weight = bus.weighted_target(ch)
        assert weight == 0.0, f"channel {ch} still pulled at weight {weight}"
    # And over a whole 5 s sway cycle, not only at the sample where the sine
    # happens to be zero -- `curious`'s yaw target IS 0.0 at t=0, so a test
    # on the target alone at one tick would pass against a live pull.
    for i in range(int(5.0 * TARGET_HZ) + 1):
        b = _bus("curious", facing=False, t=i * DT)
        for ch in FACING_CHANNELS:
            _, weight = b.weighted_target(ch)
            assert weight == 0.0, f"tick {i}, channel {ch}"


def test_the_non_facing_channels_are_byte_for_byte_what_they_were() -> None:
    """Asserted against the no-field case, not against "nonzero".

    This is the assertion that stops `facing: false` becoming a second
    blanket flattening: the antennas, the head cock, the z-bob and the body
    lean must be the SAME NUMBERS as a frame with no field at all. Driven
    across a full cycle so an oscillation's phase and amplitude are both
    covered, and the count of compared samples is asserted so a loop that
    silently compared nothing cannot pass.
    """
    compared = 0
    for i in range(int(5.0 * TARGET_HZ) + 1):
        t = i * DT
        full = _bus("curious", facing=True, t=t)
        off = _bus("curious", facing=False, t=t)
        for ch in NON_FACING:
            a = full.weighted_target(ch)
            b = off.weighted_target(ch)
            assert a == pytest.approx(b), (
                f"tick {i}, channel {ch}: {a} with the field absent against "
                f"{b} with facing=false; the field reached a channel that "
                "does not aim the head"
            )
            compared += 1
    assert compared == (int(5.0 * TARGET_HZ) + 1) * len(NON_FACING)
    # And at least one of them is actually moving, or the comparison above is
    # a pair of zeros agreeing.
    moving = _bus("curious", facing=True, t=0.0)
    _, roll_w = moving.weighted_target(CH_HEAD_ROLL)
    _, ant_w = moving.weighted_target(CH_ANT_LEFT)
    assert roll_w > 0.0 and ant_w > 0.0


def test_the_modulations_still_land_on_every_channel() -> None:
    """A withheld facing channel keeps its mass/stiffness/damping reshaping.

    The emotion reshapes the channel the tracking runs through -- a sad robot
    tracks sluggishly, an excited one snappily -- and that is the blend Ryan
    described, not the aiming. `excited` carries a global modulation, so its
    facing channels must still be modulated with `facing: false`.
    """
    off = _bus("excited", facing=False, t=0.0)
    full = _bus("excited", facing=True, t=0.0)
    for ch in FACING_CHANNELS:
        assert off.mass_mul[ch] == pytest.approx(full.mass_mul[ch])
        assert off.stiffness_mul[ch] == pytest.approx(full.stiffness_mul[ch])
        assert off.damping_mul[ch] == pytest.approx(full.damping_mul[ch])
        assert off.mass_mul[ch] != pytest.approx(1.0), (
            "excited's global modulation is not reaching the channel at all; "
            "this test would then pass on two untouched defaults"
        )


def test_the_same_act_with_the_field_absent_keeps_its_full_sway() -> None:
    """THE GUARD ON THE REVERT. The exact spec numbers, not an inequality.

    This is the idle case and every other caller in this body: no field, so
    the full animation. Since brief 377 no emotion pulls head.yaw at all, so
    the facing channel the field still governs is pitch, asserted at the
    spec's own weight; the roll sway that replaced curious's yaw sway is
    asserted at its spec weight too, and yaw carries nothing either way.
    """
    state = EmotionState()
    state.bump("curious", MAX_INTENSITY, 0.0)
    assert state.no_facing == set()

    for i in range(int(5.0 * TARGET_HZ) + 1):
        bus = _bus("curious", facing=True, t=i * DT)
        target, weight = bus.weighted_target(CH_HEAD_PITCH)
        assert weight == pytest.approx(CURIOUS_PITCH_WEIGHT), f"tick {i}"
        assert target == pytest.approx(CURIOUS_PITCH_TARGET), f"tick {i}"
        _, roll_weight = bus.weighted_target(CH_HEAD_ROLL)
        assert roll_weight == pytest.approx(0.4 + 0.6), f"tick {i}"
        assert bus.weighted_target(CH_HEAD_YAW)[1] == 0.0, f"tick {i}"


def test_the_flag_is_per_activation_and_does_not_stick() -> None:
    """The same tag arrives as an act, then as an idle animation.

    A sticky flag would silently flatten the second one, which is the bug
    this whole task exists to undo arriving by a side door. Both directions
    are driven, because a flag that only ever sets would be caught by one and
    a flag that only ever clears by the other.
    """
    state = EmotionState()
    state.bump("curious", MAX_INTENSITY, 0.0, facing=False)
    assert state.no_facing == {"curious"}
    state.bump("curious", MAX_INTENSITY, 1.0, facing=True)
    assert state.no_facing == set()
    state.bump("curious", MAX_INTENSITY, 2.0, facing=False)
    assert state.no_facing == {"curious"}


def test_a_pruned_emotion_takes_its_flag_with_it() -> None:
    """`no_facing` is pruned in lockstep with `intensities`, like bump_times.

    Otherwise a name's flag outlives its activation and applies to the next
    one -- the sticky case again, by way of the decay rather than the bump.
    """
    state = EmotionState()
    state.bump("curious", MAX_INTENSITY, 0.0, facing=False)
    assert state.no_facing == {"curious"}
    # `curious`'s half-life is 4.0 s; 200 s is far past PRUNE_THRESHOLD.
    state.decay(200.0)
    assert state.intensities == {}
    assert state.no_facing == set(), (
        "the flag survived the emotion it belonged to"
    )


# ---------------------------------------------------------------------
# The wire parse: an allowlist, failing safe
# ---------------------------------------------------------------------


def test_the_field_absent_means_todays_behaviour() -> None:
    """The `anchor_samples` pattern: neither half waits for the other.

    A body with this code and a brain that has not landed its half is
    IDENTICAL to the bare revert, which is what makes the two halves
    independently deployable.
    """
    mgr = _Manager()
    frames = MotionFrames(manager=mgr)
    assert frames.handle(_frame()) is True
    assert mgr.bumps == [("curious", pytest.approx(1.5), True)]
    assert frames.emotion.facing_off == 0
    assert frames.emotion.facing_bad == 0


def test_a_json_false_is_the_one_value_that_withholds_the_channel() -> None:
    mgr = _Manager()
    frames = MotionFrames(manager=mgr)
    assert frames.handle(_frame(facing=False)) is True
    assert mgr.bumps == [("curious", pytest.approx(1.5), False)]
    assert frames.emotion.facing_off == 1
    assert frames.emotion.facing_bad == 0


def test_a_json_true_or_null_reads_as_todays_behaviour_silently() -> None:
    """`true` and `null` are the two values that MEAN today, so neither is
    counted as a malformed frame -- a brain that spells the default out
    explicitly is not making a mistake."""
    mgr = _Manager()
    frames = MotionFrames(manager=mgr)
    assert frames.handle(_frame(facing=True)) is True
    assert frames.handle(_frame(facing=None)) is True
    assert [b[2] for b in mgr.bumps] == [True, True]
    assert frames.emotion.facing_off == 0
    assert frames.emotion.facing_bad == 0


@pytest.mark.parametrize(
    "value",
    [0, 1, "no", "false", "true", "", "0", [], {}, 0.0, "off"],
)
def test_a_garbage_value_keeps_the_full_animation_and_is_counted(
    value,
) -> None:
    """FAIL SAFE, and safe is the FULL behaviour.

    `BRAIN_GAZE_POLICY` parses through a denylist and `00` reads ON; the scar
    is that a typo there turns a knob on. The polarity here is the other way
    round on purpose: a typo must leave the animations Ryan has just had
    restored at their full ranges, never silently flatten them.

    `0`, `""`, `[]` and `{}` are the dangerous rows -- all falsy, and a
    truthiness test (`if not frame.get("facing")`) would disable the channel
    on every one of them. `1` and `"true"` are the mirror rows: truthy, and
    they must still be counted as malformed rather than absorbed as `true`,
    so a brain spelling the field wrongly is VISIBLE here. Note
    `isinstance(False, int)` is True in Python, so the real parse tests the
    bool type and not equality against 0 or 1.
    """
    mgr = _Manager()
    frames = MotionFrames(manager=mgr)
    assert frames.handle(_frame(facing=value)) is True
    assert mgr.bumps == [("curious", pytest.approx(1.5), True)], (
        f"facing={value!r} changed the animation; only the JSON false may"
    )
    assert frames.emotion.facing_bad == 1, (
        f"facing={value!r} was absorbed silently; a brain sending it would "
        "get behaviour it did not ask for with nothing to read"
    )
    assert frames.emotion.facing_off == 0


def test_the_two_counters_are_on_the_snapshot_surface() -> None:
    """A boolean on the wire leaves no other trace.

    "Did the brain's half reach this body" and "is the brain spelling the
    field wrongly" are both questions with a number for an answer, and a
    counter nobody can read is not an instrument. Both are driven to a
    nonzero value here, because a key present and stuck at 0 reads the same
    as a key with no writer.
    """
    mgr = _Manager()
    frames = MotionFrames(manager=mgr)
    frames.handle(_frame(facing=False))
    frames.handle(_frame(facing="no"))
    snap = frames.snapshot()["emotion"]
    assert snap["facing_off"] == 1
    assert snap["facing_bad"] == 1
