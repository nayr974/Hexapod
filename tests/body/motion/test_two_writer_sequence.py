"""TWO writers, 60 goal changes a minute each, through the real manager.

TASK 145 ITEM 4, and it is the deliverable that proves the rest.

A SEQUENCE, NOT A PREDICATE, AND THAT IS THE WHOLE POINT

  CLAUDE.md: "a test per guard cannot see a fault in their composition,
  because each mutant removes one guard from a harness that hands it the
  state it wants." A speed cap tested per writer is two green tests and an
  unbounded head -- which is exactly how the gesture bursts (task 142 Part 4:
  43 unspaced `composed` acts in an hour, 13 in one second, because
  `Gate._refuse` applied its two spacing rules only `if isinstance(who,
  str)`) and 2026-10-06's head thrash both got through. Those two are one
  fault shape: **every limiter in the path lived in a caller, and a caller
  with a null key or a false premise escapes it.**

  So this file drives the COMPOSITION. The two writers are the ones that are
  live:

    * the brain's gaze stream, which arrives as `AttentionTarget`s through
      `camera_worker.get_attention_target()` (`voices.py` AttentionVoice) --
      the writer that stormed on 2026-10-06;
    * the emotion path, through `queue_emotion` / `queue_emotion_set`
      (`manager.py`), whose specs reach head.yaw across the full +-1.6 rad
      clamp (`emotion_specs.py:47`).

  NOT the body's idle refresh, which ships off (`idle.py:130`,
  `IDLE_REFRESH_ENABLED = False`).

THE RATE, AND WHY IT IS 60 EACH AND NOT 60 SHARED

  Brief 145 says "60 goals a minute from TWO writers". Read as 60 shared that
  is 30 each; read as 60 each it is 120 changes a minute total. This file
  drives **60 each**, the stricter reading, so it satisfies both. For scale:
  2026-10-06's storm ran 290 `social.gaze_policy` rows in fifteen minutes --
  19.3 a minute -- so this is 3.1x the measured storm from each of two
  writers at once.

THE FIXTURE'S SHAPE IS THE INCIDENT'S

  Results 144's worked example: a step of 63 deg arriving 31 ms after a
  policy change, from a head that had been still 5.6 s. The gaze writer here
  alternates +-63 deg at 1 Hz, which reproduces that step once a second and
  also produces the 126 deg reversal the storm's alternating policy entries
  produced.

RED ON THE PRE-CAP BODY, BY REVERSE-APPLYING THE SOURCE

  `docs/results/145-head-motion-budget.md` carries the reversal and the
  verbatim failure. The defect is reproduced, not a mutant caught: the
  enforcement hunk in `integrator.py` is reverse-applied and this file's
  three sequence tests go red with the measured speeds in the message.
"""

from __future__ import annotations

import math

import pytest
from body.motion import budget as bud
from body.motion.attention import AttentionTarget
from body.motion.channels import CH_HEAD_YAW
from body.motion.emotion import MAX_INTENSITY
from body.motion.integrator import TARGET_HZ
from body.motion.manager import MovementManager

DT = 1.0 / TARGET_HZ
DEG = 180.0 / math.pi

#: Each writer changes its goal this often. 60 a minute.
GOAL_PERIOD_S = 1.0
#: The incident's own amplitude (results 144's worked example).
STORM_YAW_DEG = 63.0
#: Long enough that every writer has changed its goal sixty times.
WINDOW_S = 60.0

#: The emotions whose specs actually pull head.yaw, measured 2026-10-06:
#: `curious` (55.10 deg/s, landing -43 deg), `angry` (14.64) and `thinking`
#: (12.54). `curious` is the one that matters and it is driven first.
#: Since brief 377 (decision 146) none of them pulls head.yaw; they are kept
#: as the emotion writer because they still modulate and animate the head.
YAW_EMOTIONS = ("curious", "angry", "thinking")


class GazeWriter:
    """Writer 1: the brain's gaze stream, storming.

    A `camera_worker` duck type, which is the seam `AttentionVoice` reads --
    the same seam a `gaze` frame reaches through `GazeConsumer`. It alternates
    +-63 deg, so each goal change is the incident's 63 deg step and every
    other one is a 126 deg reversal.
    """

    def __init__(self) -> None:
        self.yaw_rad = 0.0
        self.changes = 0

    def retarget(self, i: int) -> None:
        self.yaw_rad = math.radians(STORM_YAW_DEG if i % 2 == 0 else -STORM_YAW_DEG)
        self.changes += 1

    def get_attention_target(self) -> AttentionTarget:
        return AttentionTarget(
            head_xyzrpy=(0.0, 0.0, 0.0, 0.0, 0.0, self.yaw_rad),
            body_yaw=None, weight=1.0, source="gaze",
        )


class EmotionWriter:
    """Writer 2: the emotion path, through the manager's own public API.

    `queue_emotion` is what `frames.handle` calls for an `emotion` frame, so
    this is the live path and not a stand-in. The specs are cycled so the
    head.yaw-pulling ones land repeatedly.
    """

    def __init__(self, manager: MovementManager) -> None:
        self.manager = manager
        self.changes = 0

    def retarget(self, i: int) -> None:
        name = YAW_EMOTIONS[i % len(YAW_EMOTIONS)]
        self.manager.queue_emotion_clear()
        self.manager.queue_emotion(name, MAX_INTENSITY)
        self.changes += 1


def _run_two_writers(*, with_budget: bool) -> dict:
    """Drive both writers through the real manager for WINDOW_S and report.

    The manager is ticked directly (`_tick`, public-ish for exactly this) so
    no thread, no clock and no sink is involved: the quantity under test is
    the integrator's resolved head.yaw velocity, and a real tick thread would
    only add jitter to it.
    """
    gaze = GazeWriter()
    manager = MovementManager(current_robot=None, camera_worker=gaze)
    if not with_budget:
        manager._head_budget = None
    emotion = EmotionWriter(manager)

    peak = 0.0
    peak_at_s = 0.0
    over_cap_ticks = 0
    ticks = int(WINDOW_S / DT)
    next_goal_at = 0.0
    goal_i = 0
    t = 0.0
    cap_rad = bud.HEAD_YAW_CAP_RAD_PER_S
    for _ in range(ticks):
        if t >= next_goal_at:
            # BOTH writers retarget on the same tick, deliberately. The
            # composition is the subject, and two writers whose goals change
            # together is the state a per-writer test never builds.
            gaze.retarget(goal_i)
            emotion.retarget(goal_i)
            goal_i += 1
            next_goal_at += GOAL_PERIOD_S
        manager._tick(t, DT)
        v = abs(manager.channels[CH_HEAD_YAW].v)
        if v > peak:
            peak, peak_at_s = v, t
        if v > cap_rad + 1e-12:
            over_cap_ticks += 1
        t += DT
    return {
        "ticks": ticks,
        "peak_deg_per_s": peak * DEG,
        "peak_at_s": peak_at_s,
        "over_cap_ticks": over_cap_ticks,
        "gaze_changes": gaze.changes,
        "emotion_changes": emotion.changes,
        "budget": manager._head_budget,
    }


def test_two_writers_at_sixty_goals_a_minute_each_stay_inside_the_cap() -> None:
    """ITEM 4. The body's OUTPUT, under composition, at 3.1x the storm.

    THE DENOMINATOR BEFORE THE VERDICT: the assertion below is worthless if
    the fixture did not actually drive anything, so the tick count and both
    writers' change counts are asserted first. A sequence test that drove
    nothing is the shape that goes green for ever.
    """
    r = _run_two_writers(with_budget=True)
    assert r["ticks"] == pytest.approx(int(WINDOW_S * TARGET_HZ), rel=0.01)
    assert r["gaze_changes"] == 60, r["gaze_changes"]
    assert r["emotion_changes"] == 60, r["emotion_changes"]

    assert r["over_cap_ticks"] == 0, (
        f"head.yaw exceeded the {bud.HEAD_YAW_CAP_DEG_PER_S:.2f} deg/s cap on "
        f"{r['over_cap_ticks']} of {r['ticks']} ticks; peak "
        f"{r['peak_deg_per_s']:.2f} deg/s at t={r['peak_at_s']:.2f}s"
    )
    assert r["peak_deg_per_s"] <= bud.HEAD_YAW_CAP_DEG_PER_S + 1e-9

    budget = r["budget"]
    assert budget is not None
    assert budget.moving_ticks > 0, "the denominator is zero: nothing was measured"
    assert budget.clamped_moves > 0, (
        "the cap never bound, so this window does not test it: the fixture is "
        "not driving the head hard enough to be a sequence test"
    )
    assert budget.peak_refused_deg_per_s > bud.HEAD_YAW_CAP_DEG_PER_S


def test_the_same_sequence_is_unbounded_without_the_budget() -> None:
    """The defect, reproduced through the same fixture.

    This is the control, not the proof: the proof is the reverse-apply
    recorded in the results file. What this asserts is that the fixture CAN
    produce an out-of-cap head, so a green result above is a statement about
    the cap and not about a harness that could never fail.
    """
    r = _run_two_writers(with_budget=False)
    assert r["gaze_changes"] == 60 and r["emotion_changes"] == 60
    assert r["over_cap_ticks"] > 0
    assert r["peak_deg_per_s"] > bud.HEAD_YAW_CAP_DEG_PER_S
    # And it is not marginally over: the composition of two writers reaches
    # well past the incident's own ledger figure.
    assert r["peak_deg_per_s"] > 91.2


def test_a_cap_at_each_writers_entry_is_satisfied_while_the_head_exceeds_it() -> None:
    """WHY THE ENFORCEMENT POINT IS NOT THE COMMAND'S ENTRY, demonstrated.

    Brief 145 item 2 says the bound goes "where the command enters the motion
    system". This test is the reason it does not. Both writers below hold a
    STATIONARY target -- each one's entry rate is exactly zero, so any cap
    applied at either writer's entry is satisfied with room to spare -- and
    the head still moves faster than the cap, because what moves is the
    WEIGHT. `ForceBus.weighted_target` resolves two fixed targets through
    changing weights, and an emotion onset IS a weight ramp.

    That is the same fault shape as the gesture bursts and 2026-10-06's
    thrash: a limiter that lives in a caller is escaped by a caller that
    never violates it.

    A MEASURED SURPRISE, RECORDED BECAUSE I ASSERTED THE OPPOSITE FIRST.
    The composition is NOT monotonically faster than its parts. Driven
    through the manager at 60 goals a minute each, the gaze writer alone
    peaked at 282.44 deg/s and the two writers together at 261.94 -- the
    emotion pull partly DAMPED the gaze step by dragging the weighted target
    short of it. "Two writers are faster than one" is false, and the true
    statement is the one this test makes: two writers each inside a cap can
    put the head outside it.
    """
    from body.motion.bus import ForceBus
    from body.motion.channels import build_default_channels
    from body.motion.integrator import step as istep

    class Fixed:
        """A writer with a target that NEVER moves and a weight that does."""

        def __init__(self, name, target, weights):
            self.name = name
            self.target = target
            self.weights = weights
            self.i = 0

        def is_alive(self, t):
            return True

        def contribute(self, t, dt, bus, my_factor):
            w = self.weights[min(self.i, len(self.weights) - 1)]
            self.i += 1
            if w > 0.0:
                bus.pull(CH_HEAD_YAW, target=self.target, weight=w)

    def drive(budget):
        hold = [1.5] * 400
        # Writer B's weight ramps in over five ticks -- an emotion onset.
        ramp = [0.0] * 40 + [min(1.0, (i - 40) / 5.0) * 3.0 for i in range(40, 400)]
        a = Fixed("A", math.radians(-60.0), hold)
        b = Fixed("B", math.radians(60.0), ramp)
        channels = build_default_channels()
        bus = ForceBus(len(channels))
        peak = 0.0
        t = 0.0
        for _ in range(400):
            istep(channels, [a, b], t, DT, bus=bus, budget=budget)
            peak = max(peak, abs(channels[CH_HEAD_YAW].v))
            t += DT
        return peak * DEG

    # Each writer's own entry rate is zero: neither target ever moves.
    unbounded = drive(None)
    assert unbounded > bud.HEAD_YAW_CAP_DEG_PER_S, (
        f"two stationary targets produced only {unbounded:.2f} deg/s; the "
        "fixture does not demonstrate what it claims"
    )
    bounded = drive(bud.HeadSpeedBudget())
    assert bounded <= bud.HEAD_YAW_CAP_DEG_PER_S + 1e-9
