"""The emotion animations at their FULL ranges, pinned to exact numbers.

BODY 0.8.10, TASK 156(a). Ryan, 2026-10-12 23:2xZ:

    "Let's revert it back to the full ranges, the lurching was a recently
    introduced issue but the animations have been working prefectly
    previously. My comment was corrolating the animations to the lurching to
    help trace the bug, not suggesting that the emotion animations were the
    cause"

WHY THE PINS ARE EXACT AND NOT INEQUALITIES

  Body 0.8.9 (31a7a837, 2026-10-09) set `AttentionVoice.EMOTION_SUPPRESSION`
  0.5 -> 0.0 and bounded every emotion's pulls on head.yaw and head.pitch to
  3.00 deg of facing error, on a measurement of `curious` taking the head
  55.04 deg off a tracked face. That 55.04 was the SOCIAL layer's composed
  act firing `curious` on an answer; the reply animations had coexisted with
  face tracking for weeks with no complaint. The bound cured one caller by
  flattening eleven emotions.

  An inequality ("more than the 3 deg bound") would be satisfied by any
  re-flattening that left a little more room, which is exactly the
  well-meaning change this file exists to refuse. So every number here is an
  EQUALITY against the value in 0.8.9's parent commit (31a7a837~1), and the
  measured rows are the identical rows 0.8.9's own commit message recorded as
  its BEFORE table -- the one artefact that proves a revert reverted rather
  than approximated.

  Red on reverse-apply: against 0.8.9's `voices.py` every test in this file
  fails, which is the defect Ryan reported reproduced.

WHAT THIS FILE DOES NOT COVER

  The `facing: false` half of brief 156(b) is
  `tests/body/motion/test_act_facing_off.py`. This file is the revert, and
  its last test is the guard that the two are not the same thing: the full
  sway must survive the new field's existence.
"""

from __future__ import annotations

import math
import pathlib

import pytest
from body.motion.attention import AttentionTarget
from body.motion.bus import ForceBus
from body.motion.channels import (
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_YAW,
    N_CHANNELS,
    build_default_channels,
)
from body.motion.emotion import MAX_INTENSITY, EmotionState
from body.motion.emotion_specs import EMOTION_SPECS
from body.motion.integrator import TARGET_HZ, step
from body.motion.voices import AttentionVoice, EmotionVoice

DT = 1.0 / TARGET_HZ
DEG = 180.0 / math.pi

#: The restored constants, read out of 31a7a837~1 (`voices.py:1290,1296`
#: there and here), not out of a summary.
RESTORED_EMOTION_SUPPRESSION = 0.5
RESTORED_GAZE_BASE_WEIGHT = 1.5

#: `curious`'s yaw sway, `emotion_specs.py`'s `OscillatingPull(CH_HEAD_YAW,
#: amplitude=0.85, freq_hz=0.2, weight=0.8)`. 0.85 rad is 48.70 deg, which is
#: the "49 deg sway" the social layer fires on an answer and the whole visible
#: character of the dog-head-tilt. 0.8.9 left these NUMBERS alone and took the
#: authority away downstream, which is why a spec-value test could not have
#: caught it and the bus is where the assertion belongs.
CURIOUS_YAW_AMPLITUDE = 0.85
CURIOUS_YAW_WEIGHT = 0.8
#: `happy`'s chin-up, the second-largest facing pull and the one 0.8.9's own
#: test was rewritten to expect at 0.0735.
HAPPY_PITCH_TARGET = -0.55
HAPPY_PITCH_WEIGHT = 2.0

#: The bearings 0.8.9 measured over, and the window: longer than every
#: `lifetime_s` in the specs (the longest is 3.0 s) so a faded pull is inside
#: it, and the WORST tick is reported rather than the last -- `happy`'s
#: chin-up has faded by 8.5 s, which is how a 31.60 deg error once hid behind
#: a settled measurement.
BEARINGS = ((0.0, 0.0), (40.0, 10.0), (60.0, 15.0))
WINDOW_S = 6.0
TICKS = int(WINDOW_S * TARGET_HZ)

#: 0.8.9's own BEFORE table (commit 31a7a837's message and the docstring of
#: the `gazefirst.py` it added), re-measured here rather than quoted. The
#: worst facing error over 11 specs x 3 bearings, in degrees.
BEFORE_TABLE_WORST_DEG = 55.04
#: And the row it comes from, so the table's shape is pinned and not just its
#: maximum: `curious` at the 60/15 deg bearing.
CURIOUS_AT_60_15_YAW_DEG = 55.04
HAPPY_AT_60_15_PITCH_DEG = 31.60
FOCUSED_AT_60_15_PITCH_DEG = 30.95
ANGRY_AT_60_15_YAW_DEG = 30.14
THINKING_AT_60_15_YAW_DEG = 24.57
#: `confused` carries NO motion rules at all, so this row is the SUPPRESSION's
#: cost with every other variable removed: 3.04 deg against gaze-alone's 1.56.
#: It is the single most diagnostic row in the table -- it cannot move for any
#: reason except `EMOTION_SUPPRESSION` -- and under 0.8.9 it read 1.56.
CONFUSED_AT_60_15_YAW_DEG = 3.04

#: The fastest CONTINUOUS-target head.yaw path at the body, `curious`'s sway,
#: measured as peak |head.yaw v| over 200 ticks of the real integrator. This
#: is `budget.py`'s floor two and `test_head_speed_budget.py`'s
#: `FASTEST_CONTINUOUS_DEG_PER_S`; 0.8.9 moved it to 17.80 and the revert puts
#: it back.
CURIOUS_PEAK_YAW_DEG_PER_S = 55.10

#: BRIEF 377, DECISION 146 (body 0.8.15). Ryan, 2026-11-06: "the animations
#: shouldn't turn the head in my opinion, routations or up and down drops are
#: font, but the face should always face the object being looked at". So no
#: spec pulls head.yaw any more, and the YAW rows of the before table above
#: are HISTORY: curious, angry and thinking now read exactly the no-rules
#: floor (`confused`'s 3.04), and the table's worst is happy's PITCH row,
#: which his word keeps. The constants above are left as the record of what
#: 156(a) restored; the tests below pin today's table against them.
AFTER_377_WORST_DEG = HAPPY_AT_60_15_PITCH_DEG
#: curious's yaw sway became a head-ROLL sway, `OscillatingPull(CH_HEAD_ROLL,
#: amplitude=0.35, freq_hz=0.2, weight=0.6)` on the held 0.15 cock at 0.4:
#: bus weight 1.0, peak target (0.4 * 0.15 + 0.6 * 0.35) / 1.0 = 0.27 rad.
CURIOUS_ROLL_WEIGHT = 1.0
CURIOUS_ROLL_PEAK_TARGET = 0.27


class _Cam:
    """A `camera_worker` duck type holding one face bearing at full weight."""

    def __init__(self, yaw_rad: float, pitch_rad: float = 0.0) -> None:
        self.yaw, self.pitch = yaw_rad, pitch_rad

    def get_attention_target(self) -> AttentionTarget:
        return AttentionTarget(
            head_xyzrpy=(0.0, 0.0, 0.0, 0.0, self.pitch, self.yaw),
            body_yaw=None, weight=1.0, source="face",
        )


def _track(emotion: str, face_yaw_deg: float, face_pitch_deg: float,
           *, facing: bool = True):
    """Head ALREADY ON the face, the emotion then fires.

    `facing` is TASK 164's addition and defaults True, so every call that
    existed before it is unchanged and this file's before-table control still
    measures what it measured. False is what the brain now sends on an act
    during a conversation (`bid.py:303`, `:377` -> `build_emotion(...,
    facing=False)`), and the body withholds that activation's pulls on
    `channels.FACING_CHANNELS`.

    Returns the worst |head - face| on each facing channel, in degrees.
    Seeding the head on the face isolates the emotion's contribution from
    gaze's own step transient: a run that starts at zero measures the step
    and the emotion added together and cannot say which paid.
    """
    cam = _Cam(math.radians(face_yaw_deg), math.radians(face_pitch_deg))
    ch = build_default_channels()
    ch[CH_HEAD_YAW].p = cam.yaw
    ch[CH_HEAD_PITCH].p = cam.pitch
    state = EmotionState()
    state.bump(emotion, MAX_INTENSITY, 0.0, facing=facing)
    voices: list = [
        AttentionVoice(camera_worker=cam, emotion_state=state, channels=ch),
        EmotionVoice(state),
    ]
    worst_y = worst_p = 0.0
    t = 0.0
    for _ in range(TICKS):
        step(ch, voices, t, DT)
        worst_y = max(worst_y, abs(ch[CH_HEAD_YAW].p - cam.yaw) * DEG)
        worst_p = max(worst_p, abs(ch[CH_HEAD_PITCH].p - cam.pitch) * DEG)
        t += DT
    return worst_y, worst_p


def _bus_for(emotion: str, t: float = 0.0, *, facing: bool = True):
    """One tick of `EmotionVoice` at full intensity onto a fresh bus."""
    state = EmotionState()
    state.bump(emotion, MAX_INTENSITY, 0.0, facing=facing)
    bus = ForceBus(N_CHANNELS)
    EmotionVoice(state).contribute(t=t, dt=DT, bus=bus, my_factor=1.0)
    return bus


# ---------------------------------------------------------------------
# The two constants
# ---------------------------------------------------------------------


def test_the_gaze_voice_stands_down_for_an_emotion_again() -> None:
    """`EMOTION_SUPPRESSION` is 0.5, EXACTLY, as it was before 0.8.9.

    0.8.9 set it to 0.0 and argued the constant was the fault. It is not a
    bug to keep bounded: it was correct for years because no 49 deg FACING
    sway ever arrived during an answer, and what broke that precondition is
    the social layer's composed acts -- which brief 156(b) fixes at the
    emission, not here. An inequality would pass at 0.1.
    """
    assert AttentionVoice.EMOTION_SUPPRESSION == RESTORED_EMOTION_SUPPRESSION


def test_the_gaze_weight_is_spelled_here_again_at_its_own_value() -> None:
    """`BASE_WEIGHT` is the literal 1.5 and sources nothing.

    0.8.9 rewrote it as `BASE_WEIGHT = GAZE_BASE_WEIGHT`, imported from the
    `gazefirst` module that computed every emotion's facing allowance FROM
    it. With the bound gone there is nothing to keep in step, so the import
    goes too -- and this is asserted STRUCTURALLY as well as by value,
    because a value test alone passes on a re-introduced alias.
    """
    assert AttentionVoice.BASE_WEIGHT == RESTORED_GAZE_BASE_WEIGHT

    src = pathlib.Path(
        __import__("body.motion.voices", fromlist=["x"]).__file__
    ).read_text()
    assert "gazefirst" not in src, (
        "voices.py still names gazefirst; the facing bound is 0.8.9's and "
        "task 156 removed it entirely"
    )


def test_the_facing_bound_module_is_gone() -> None:
    """`body.motion.gazefirst` does not exist.

    The module was 0.8.9's whole arithmetic -- `FACING_TOL_RAD`,
    `facing_scale`, `scale_facing_pulls` -- and nothing in it survives the
    revert. Leaving it on disk unused would be an invitation to re-wire it,
    so it is removed and this test is what says so. `channels.FACING_CHANNELS`
    is where the body's facing vocabulary lives now, for brief 156(b)'s
    field, and it is a tuple of channel indices with no bound attached.
    """
    with pytest.raises(ModuleNotFoundError):
        __import__("body.motion.gazefirst")


# ---------------------------------------------------------------------
# What reaches the bus: the authority, pinned per pull
# ---------------------------------------------------------------------


def test_happys_chin_up_reaches_the_bus_at_its_full_weight() -> None:
    """2.0, not 0.0735.

    `head.pitch` at weight 2.0 against gaze's 1.5 is the chin-up dominating
    the facing channel, which is what `happy` has always looked like and what
    0.8.9's rewritten assertion in `test_emotion.py` replaced with
    `pytest.approx(0.0735)`, a 27-fold reduction.
    """
    target, weight = _bus_for("happy").weighted_target(CH_HEAD_PITCH)
    assert target == pytest.approx(HAPPY_PITCH_TARGET)
    assert weight == pytest.approx(HAPPY_PITCH_WEIGHT)


def test_curiouss_sway_reaches_the_bus_at_its_full_weight_and_amplitude(
) -> None:
    """Brief 377: the sway is head ROLL now, at its full weight and amplitude.

    Weight 1.0 every tick (the held cock's 0.4 plus the sway's 0.6), and the
    target swings to 0.27 rad over a full 5 s cycle (0.2 Hz). head.yaw carries
    no pull at all: that is decision 146, and this is where a re-introduced
    yaw sway would show first.
    """
    peak_target = 0.0
    for i in range(int(5.0 * TARGET_HZ) + 1):
        bus = _bus_for("curious", t=i * DT)
        target, weight = bus.weighted_target(CH_HEAD_ROLL)
        assert weight == pytest.approx(CURIOUS_ROLL_WEIGHT), f"tick {i}"
        assert bus.weighted_target(CH_HEAD_YAW)[1] == 0.0, f"tick {i}"
        peak_target = max(peak_target, target)
    assert peak_target == pytest.approx(CURIOUS_ROLL_PEAK_TARGET, abs=1e-3)


def test_every_facing_pull_in_every_spec_arrives_at_its_spec_weight() -> None:
    """THE CLOSED CLASS, with its denominator printed.

    Per-emotion assertions pass while a twelfth spec is quietly bounded, so
    this enumerates every static and oscillating pull on head.pitch or
    head.yaw across all of `EMOTION_SPECS` and asserts the bus weight equals
    the spec weight. `facing_scale` applied one factor per channel, so EVERY
    row here moved under 0.8.9: the count is the test's own control.
    """
    pairs = 0
    weighted_pulls = 0
    gravity_pulls = 0
    for name, spec in sorted(EMOTION_SPECS.items()):
        for ch in (CH_HEAD_PITCH, CH_HEAD_YAW):
            statics = [p for p in spec.static_pulls if p.channel == ch]
            oscs = [o for o in spec.oscillating_pulls if o.channel == ch]
            gravs = [g for g in spec.gravity_pulls if g.channel == ch]
            if not statics and not oscs and not gravs:
                continue
            pairs += 1
            weighted_pulls += len(statics) + len(oscs)
            gravity_pulls += len(gravs)
            # Several pulls on one channel sum on the bus (`weight_sum`), and
            # four of these pairs carry two -- `affectionate`, `angry` pitch
            # and `sleepy` pair a held pose with an oscillation, `sad` pitch
            # adds a gravity bias. The SUM is the
            # right quantity precisely because 0.8.9 scaled a channel's pulls
            # TOGETHER by one factor: a per-pull assertion would be satisfied
            # by a bound that redistributed between them.
            expected = (
                sum(p.weight for p in statics) + sum(o.weight for o in oscs)
            )
            _, weight = _bus_for(name).weighted_target(ch)
            assert weight == pytest.approx(expected), (
                f"{name} on channel {ch}: bus weight {weight} against the "
                f"spec's {expected}; a facing bound is back"
            )
    #: 13 / 17 / 1 before brief 377; its four yaw pulls (curious's sway,
    #: thinking's hold and drift, angry's tremor) and their three pairs left.
    assert (pairs, weighted_pulls, gravity_pulls) == (10, 13, 1), (
        f"enumerated {pairs} spec/channel pairs, {weighted_pulls} weighted "
        f"pulls and {gravity_pulls} gravity pulls; today's facing population "
        "is 10 / 13 / 1. Re-derive this count from the specs rather than "
        "widening it -- the denominator is this test's own control"
    )


def test_the_non_facing_channels_were_never_the_question() -> None:
    """head.roll, body_yaw and the translations at their spec weights too.

    0.8.9 left these alone by design, so they are a CONTROL on this file: if
    they were to move, the cause is not the facing bound and the diagnosis
    this file encodes would be wrong.
    """
    bus = _bus_for("curious")
    _, roll_w = bus.weighted_target(CH_HEAD_ROLL)
    _, body_w = bus.weighted_target(CH_BODY_YAW)
    # 0.4 the held cock + 0.6 the roll sway that replaced the yaw (377).
    assert roll_w == pytest.approx(0.4 + 0.6)
    # HISTORY: until brief 379 (decision 147, body 0.8.16) curious leaned the
    # body, 0.20 rad at 0.2 Hz, weight 0.3, and this read 0.3. No emotion
    # pulls body_yaw now, so curious puts no weight on it at all.
    assert body_w == pytest.approx(0.0)


# ---------------------------------------------------------------------
# The measured behaviour: 0.8.9's own BEFORE table, row by row
# ---------------------------------------------------------------------


def test_the_before_table_is_reproduced_row_for_row() -> None:
    """The six rows, after brief 377: the PITCH rows stand, the YAW rows fall.

    0.8.9's before table was `curious` 55.04, `happy` 31.60, `focused` 30.95,
    `angry` 30.14, `thinking` 24.57, `confused` 3.04. Decision 146 took every
    emotion's yaw pull out, so the three YAW rows now read EXACTLY the
    no-rules row -- `confused`, which carries no motion rules and is
    `EMOTION_SUPPRESSION`'s cost alone -- and the two PITCH rows, which his
    word keeps ("up and down drops are font"), are unchanged to the degree.
    """
    floor, _ = _track("confused", 60.0, 15.0)
    assert floor == pytest.approx(CONFUSED_AT_60_15_YAW_DEG, abs=0.2), (
        "confused carries no motion rules, so this row is "
        "EMOTION_SUPPRESSION's cost alone; 1.56 means it is back at 0.0"
    )
    for name in ("curious", "angry", "thinking"):
        y, _ = _track(name, 60.0, 15.0)
        assert y == pytest.approx(floor, rel=1e-3), (
            f"{name} held {y:.3f} deg of yaw against the no-rules floor "
            f"{floor:.3f}: an emotion is turning the head (decision 146)")
    _, p = _track("happy", 60.0, 15.0)
    assert p == pytest.approx(HAPPY_AT_60_15_PITCH_DEG, abs=0.5)
    _, p = _track("focused", 60.0, 15.0)
    assert p == pytest.approx(FOCUSED_AT_60_15_PITCH_DEG, abs=0.5)


def test_the_worst_row_over_the_whole_enumeration_is_the_before_table_s(
) -> None:
    """31.60 deg over 11 specs x 3 bearings, counted: happy's pitch, not yaw.

    Before brief 377 the worst was curious's 55.04 deg of YAW. With no
    emotion pulling yaw, the worst row is happy's chin-up on PITCH, which
    decision 146 keeps; and the worst YAW over the whole enumeration is the
    no-rules floor. The 33 is the denominator.
    """
    rows = 0
    worst = worst_yaw = 0.0
    for name in sorted(EMOTION_SPECS):
        for fy, fp in BEARINGS:
            y, p = _track(name, fy, fp)
            worst = max(worst, y, p)
            worst_yaw = max(worst_yaw, y)
            rows += 1
    assert rows == len(EMOTION_SPECS) * len(BEARINGS) == 33, rows
    assert worst == pytest.approx(AFTER_377_WORST_DEG, abs=0.5)
    assert worst_yaw == pytest.approx(CONFUSED_AT_60_15_YAW_DEG, abs=0.1)


def test_no_emotion_moves_head_yaw_on_its_own() -> None:
    """Brief 377: curious alone moves head.yaw by NOTHING.

    This was floor two of `budget.py`, curious's sway at 55.10 deg/s, the
    fastest continuous-target head.yaw path at the body. Decision 146 took
    the sway out, so with no other voice the yaw channel never leaves rest
    for any spec, and the head-speed cap no longer has an emotion to clear.
    """
    for name in sorted(EMOTION_SPECS):
        ch = build_default_channels()
        state = EmotionState()
        state.bump(name, MAX_INTENSITY, 0.0)
        voices = [EmotionVoice(state)]
        peak = 0.0
        t = 0.0
        for _ in range(200):
            step(ch, voices, t, DT)
            peak = max(peak, abs(ch[CH_HEAD_YAW].v), abs(ch[CH_HEAD_YAW].p))
            t += DT
        assert peak == 0.0, f"{name} moved head.yaw ({peak})"


# ---------------------------------------------------------------------
# The guard on the revert itself
# ---------------------------------------------------------------------


def test_the_same_act_at_idle_keeps_its_full_restored_sway() -> None:
    """THE FIELD'S EXISTENCE MUST NOT COST THE IDLE ANIMATION ANYTHING.

    Brief 156(b)'s optional `facing` flag, ABSENT -- the idle case. Since
    brief 377 curious's sway is head ROLL, so the guard is: with no flag the
    roll sway arrives at its full weight and amplitude, the chin-up on pitch
    arrives at its spec weight 0.4, and nothing reaches yaw.
    """
    state = EmotionState()
    state.bump("curious", MAX_INTENSITY, 0.0)
    assert state.no_facing == set(), (
        "a bump with no `facing` argument must not withhold anything"
    )

    bus = ForceBus(N_CHANNELS)
    EmotionVoice(state).contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    assert bus.weighted_target(CH_HEAD_ROLL)[1] == pytest.approx(
        CURIOUS_ROLL_WEIGHT)
    assert bus.weighted_target(CH_HEAD_PITCH)[1] == pytest.approx(0.4)
    assert bus.weighted_target(CH_HEAD_YAW)[1] == 0.0

    peak_target = 0.0
    for i in range(int(5.0 * TARGET_HZ) + 1):
        b = _bus_for("curious", t=i * DT)
        target, _ = b.weighted_target(CH_HEAD_ROLL)
        peak_target = max(peak_target, target)
    assert peak_target == pytest.approx(CURIOUS_ROLL_PEAK_TARGET, abs=1e-3)


# ---------------------------------------------------------------------
# TASK 164: the same sweep with a reply ACTIVE
# ---------------------------------------------------------------------
#
# **THE SWEEP IS THE ONE COMPARISON 55.04 CAN TAKE PART IN.** A live
# `|head - face|` read off the robot during replies is a single sample from an
# uncontrolled population -- the head starts where the last tick left it, the
# bearing is wherever his face is, one reply is one spec at one bearing -- while
# 55.04 is a WORST over a constructed one: 33 spec-bearing pairs, head seeded ON
# the face, 6 s from a KNOWN START, offline at this rate. Same unit, same name,
# different quantity. So the magnitude half of task 164's after-read is this
# arm, offline, and gx10-1's in-room step line carries only the discrimination
# (weight 0.0 while a reply is active) and telemetry (results 164 section 6).
#
# The 6 s is a METHOD TERM and not a duration: it holds one full period of
# `curious`'s 0.2 Hz sway from phase zero, which a live window at an arbitrary
# phase cannot.


def _sweep(*, facing: bool) -> tuple[float, dict[tuple[str, float, float],
                                                 tuple[float, float]]]:
    """The whole enumeration: 11 specs x 3 bearings, worst per row."""
    rows: dict[tuple[str, float, float], tuple[float, float]] = {}
    worst = 0.0
    for name in sorted(EMOTION_SPECS):
        for face_yaw, face_pitch in BEARINGS:
            yaw, pitch = _track(name, face_yaw, face_pitch, facing=facing)
            rows[(name, face_yaw, face_pitch)] = (yaw, pitch)
            worst = max(worst, yaw, pitch)
    return worst, rows


def test_a_reply_collapses_every_row_onto_the_no_rules_row() -> None:
    """**EVERY SPEC LANDS EXACTLY ON `confused`, WHICH IS THE WHOLE CLAIM.**

    `confused` carries NO motion rules at all, so its row is the floor with
    every emotion variable removed: `EMOTION_SUPPRESSION` 0.5 halving the
    tracker to 0.75 against the channel's own `rest_weight` 0.1, which at a
    60 deg bearing leaves 3.04 deg of yaw and 0.76 of pitch. Under
    `facing: false` the emotion contributes NOTHING to the two facing channels,
    so what remains is identical for all eleven specs by construction -- and
    measured, it is identical to four digits.

    That is a stronger statement than "near zero" and it is the one worth
    pinning: near-zero would also be satisfied by a reduced pull, which is what
    0.8.9's 3 deg bound was and what flattened the eleven animations. This says
    the channel is GIVEN UP, by showing that the spec no longer makes any
    difference to it.
    """
    worst_off, off = _sweep(facing=False)
    floor = off[("confused", 60.0, 15.0)]
    assert len(off) == len(EMOTION_SPECS) * len(BEARINGS) == 33, len(off)
    for (name, face_yaw, face_pitch), (yaw, pitch) in off.items():
        if (face_yaw, face_pitch) != (60.0, 15.0):
            continue
        assert yaw == pytest.approx(floor[0], rel=1e-3), (
            f"{name} at 60/15 held {yaw:.4f} deg of yaw against `confused`'s "
            f"{floor[0]:.4f}: the emotion is still reaching head.yaw under "
            f"`facing: false`")
        assert pitch == pytest.approx(floor[1], rel=1e-3), (
            f"{name} at 60/15 held {pitch:.4f} deg of pitch against "
            f"`confused`'s {floor[1]:.4f}")
    #: AND THE WORST OVER THE WHOLE ENUMERATION, against the table's own.
    assert worst_off == pytest.approx(CONFUSED_AT_60_15_YAW_DEG, abs=0.1), (
        f"worst facing error under `facing: false` is {worst_off:.2f} deg; the "
        f"floor is `confused`'s {CONFUSED_AT_60_15_YAW_DEG} deg and anything "
        f"above it is an emotion still aiming the head during a reply")
    assert worst_off < BEFORE_TABLE_WORST_DEG / 10.0, (
        f"{worst_off:.2f} against the before table's "
        f"{BEFORE_TABLE_WORST_DEG} -- 164's whole point is an order of "
        f"magnitude here, not a trim")


def test_the_no_reply_sweep_still_reproduces_the_before_table() -> None:
    """THE CONTROL, in the same call shape as the arm above.

    `_sweep(facing=True)` against `_sweep(facing=False)`, so the arm and the
    control differ ONLY in the flag. After brief 377 the yaw half of every
    row is the floor in BOTH sweeps (no spec pulls yaw), so what the flag
    still separates is PITCH: happy's 31.60 and focused's 30.95 with the
    field absent, the floor with it false.
    """
    worst_on, on = _sweep(facing=True)
    assert worst_on == pytest.approx(AFTER_377_WORST_DEG, abs=0.5), worst_on
    floor = on[("confused", 60.0, 15.0)][0]
    for name in ("curious", "angry", "thinking"):
        assert on[(name, 60.0, 15.0)][0] == pytest.approx(floor, rel=1e-3)
    assert on[("happy", 60.0, 15.0)][1] == pytest.approx(
        HAPPY_AT_60_15_PITCH_DEG, abs=0.5)
    assert on[("focused", 60.0, 15.0)][1] == pytest.approx(
        FOCUSED_AT_60_15_PITCH_DEG, abs=0.5)
    #: The two sweeps disagree by 10x at the worst row, all of it pitch.
    worst_off, _ = _sweep(facing=False)
    assert worst_on / worst_off > 9.0, (
        f"the two sweeps differ by only {worst_on / worst_off:.1f}x "
        f"({worst_on:.2f} against {worst_off:.2f})")


