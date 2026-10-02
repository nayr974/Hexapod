"""Task 38 D.7: idle glances, explore buckets, and the `rest` exception.

`docs/rules/body-motion.md` sections 10 and 11. The exception -- what `rest`
does NOT suppress -- is the point of section 11 and is the first block below,
because rules 11's own port note says it "should be a test, because it is
currently an omission from a tuple".
"""

from __future__ import annotations

import math

import pytest
from body.motion import gaze as gz
from body.motion import idle
from body.motion.bus import ForceBus
from body.motion.channels import CH_HEAD_YAW, N_CHANNELS, build_default_channels
from body.motion.emotion import EmotionState
from body.motion.integrator import step
from body.motion.voices import (
    AttentionVoice,
    BreathingVoice,
    ConfusedShakeVoice,
    EmotionVoice,
    MoodVoice,
    ParkVoice,
    RestingVoice,
    SurprisedImpulseVoice,
)

#: Every voice class the manager can register. Read from the module so a new
#: one appears here without anybody remembering to add it.
ALL_VOICE_NAMES = {
    cls.name
    for cls in vars(__import__("body.motion.voices", fromlist=["v"])).values()
    if isinstance(cls, type) and hasattr(cls, "name") and hasattr(cls, "contribute")
}


# ==========================================================================
# Section 11: what `rest` does NOT suppress
# ==========================================================================

def test_the_rest_suppression_list_is_the_voices_own() -> None:
    """One list, two readers. Never two tuples that have to agree.

    NINE SINCE TASK 134, not eight: `BreathingVoice` moved from the exempt side
    on Ryan's word (RYAN-DECISIONS 34, 2026-10-02), "I'd rather the robot be
    totally silent while sleeping and if there is any sleeping effect it should
    be removed." The count is still asserted rather than left open, because the
    whole value of this pair is that a voice cannot drift onto one side alone.
    """
    assert set(idle.REST_SUPPRESSED) == set(RestingVoice.SUPPRESS_TARGETS)
    assert len(idle.REST_SUPPRESSED) == 9
    assert "BreathingVoice" in RestingVoice.SUPPRESS_TARGETS
    assert "BreathingVoice" not in idle.REST_EXEMPT


def test_the_rest_partition_is_exhaustive_over_every_registered_voice() -> None:
    """The omission-from-a-tuple bug, closed. SEEN TO FAIL below.

    In the source, a voice added later is silently exempt from
    `RestingVoice.SUPPRESS_TARGETS` -- it simply never appears, and nothing
    anywhere says whether that was a decision. Here every voice must be on one
    side or the other WITH A REASON, so adding one without deciding is red.
    """
    declared = set(idle.REST_SUPPRESSED) | set(idle.REST_EXEMPT)
    assert declared == ALL_VOICE_NAMES, (
        f"undeclared: {ALL_VOICE_NAMES - declared}; "
        f"declared but not a voice: {declared - ALL_VOICE_NAMES}"
    )
    assert set(idle.REST_SUPPRESSED).isdisjoint(idle.REST_EXEMPT)
    assert all(reason for reason in idle.REST_EXEMPT.values())

    # Seen to fail: a voice on neither side.
    with pytest.raises(AssertionError):
        assert (ALL_VOICE_NAMES | {"NewIdeaVoice"}) == declared


def test_the_sleeping_robot_still_feels_startles_and_parks_but_NO_LONGER_BREATHES() -> None:
    """The exception, driven rather than described.

    At full depth the attending voices are faded to zero and the exempt ones
    are untouched. This runs the REAL suppression pass, so it is a statement
    about what the integrator does and not about a tuple's contents.
    """
    resting = RestingVoice(enabled=True)
    resting.set_resting(1.0, True, None, "night", 0.0)
    # The doze eases locally, so let it sink to full depth first.
    channels = build_default_channels()
    bus = ForceBus(N_CHANNELS)
    for i in range(2000):
        step(channels, [resting], i * 0.02, 0.02, bus=bus)

    suppression: dict[str, float] = {}
    resting.suppress(40.0, suppression)
    for name in idle.REST_SUPPRESSED:
        assert suppression.get(name, 1.0) == pytest.approx(0.0, abs=1e-3), name
    for name in idle.REST_EXEMPT:
        assert name not in suppression, f"{name} is exempt: {idle.REST_EXEMPT[name]}"

    # And the three the exemption is now FOR are named in the mapping's reasons.
    # "breathes" is NOT among them any more: task 134 moved breathing to the
    # suppressed side, so a reason still claiming it would be a comment asserting
    # a property the code no longer has.
    reasons = " ".join(idle.REST_EXEMPT.values())
    for word in ("feels", "startles", "parks"):
        assert word in reasons
    assert "breathes" not in reasons, (
        "the exempt list still says she breathes at rest; Ryan asked for silence")


def test_the_suppression_is_a_gradient_and_not_a_switch() -> None:
    """`max(0, 1 - depth)`: that is what makes drowsy a state, not a mode."""
    assert idle.rest_factor(0.0) == 1.0
    assert idle.rest_factor(0.4) == pytest.approx(0.6)
    assert idle.rest_factor(1.0) == 0.0
    assert idle.rest_factor(1.5) == 0.0


def test_park_wins_over_rest_and_not_the_other_way_round() -> None:
    assert "RestingVoice" in ParkVoice.SUPPRESSED
    assert "ParkVoice" not in RestingVoice.SUPPRESS_TARGETS
    assert idle.REST_EXEMPT["ParkVoice"].endswith("not the other way round")


def test_the_park_suppression_list_has_one_undeclared_omission() -> None:
    """Rules 11's ParkVoice caveat, made into the one assertion it asks for.

    "`ParkVoice.SUPPRESSED` and `RestingVoice.SUPPRESS_TARGETS` are both
    tuples of name strings; a voice added later is silently exempt from both"
    -- port note: "carry a test, not just the list".

    Run against the lifted source, that test does not pass clean, and the
    residue is the finding: `ParkVoice` is absent from its own list (correct,
    and it is what "park wins" means) and **`ConfusedShakeVoice` is absent
    with no statement anywhere that it was meant to be**. It is the later
    addition the rules file predicted. Recorded here rather than fixed:
    changing `ParkVoice.SUPPRESSED` is a behaviour change to D.1-lifted code
    with 163 tests against it, and nothing on this box can judge whether a
    head-shake should survive a shutdown park.
    """
    missing = ALL_VOICE_NAMES - set(ParkVoice.SUPPRESSED)
    assert missing == {"ParkVoice", ConfusedShakeVoice.name}, missing


def test_a_hold_at_full_rest_depth_fades_with_the_doze() -> None:
    """The interaction found by writing section 11's decision down.

    `gaze.hold` is delivered through `AttentionVoice`, which is one of the
    eight the doze fades. So a hold commanded at depth 1.0 does not hold. This
    is the code as lifted; it is asserted here so the behaviour is a recorded
    measurement rather than an assumption in either direction, and the case it
    matters for -- the recorder -- is slice 3's, by which time the brain's
    wake path has lifted the depth anyway.
    """
    from body import frames as bf

    state = bf.BodyState()
    consumer = gz.GazeConsumer(state)
    assert bf.apply(state, {
        "type": "gaze", "ts": "2026-09-14T10:00:00.000Z",
        "hold": {"yaw_deg": 30.0, "pitch_deg": 0.0}, "ttl_ms": 120_000,
    }) is True
    consumer.tick("2026-09-14T10:00:00.000Z")
    assert consumer.get_attention_target().source == "hold"

    voice = AttentionVoice(camera_worker=consumer, emotion_state=None, channels=None)
    bus = ForceBus(N_CHANNELS)
    bus.reset()
    voice.contribute(1.0, 0.02, bus, 1.0)
    awake_weight = bus.weighted_target(CH_HEAD_YAW)[1]
    assert awake_weight > 0.0

    bus.reset()
    voice.contribute(1.0, 0.02, bus, idle.rest_factor(1.0))
    asleep_weight = bus.weighted_target(CH_HEAD_YAW)[1]
    assert asleep_weight == 0.0, (
        "UNTESTED UNTIL SLICE 3: a hold at full doze depth does not hold. "
        "Recorded in body/motion/idle.py and in the results."
    )


# ==========================================================================
# Section 10: the explore buckets, and the selector that pins itself
# ==========================================================================

def test_the_buckets_cover_the_envelope_and_nothing_outside_it() -> None:
    buckets = idle.ExploreBuckets()
    assert buckets.n_buckets == 12
    assert buckets.range_rad == pytest.approx(math.radians(120.0))
    assert buckets.index_for(0.0) == 6 or buckets.index_for(0.0) == 5
    assert buckets.index_for(math.radians(200.0)) is None
    width_deg = 240.0 / 12
    assert width_deg == 20.0


def test_the_coldest_bucket_must_be_reachable() -> None:
    """`room_model.py`'s review C1, carried. SEEN TO FAIL below.

    "Never updated" sorts as "coldest" in any staleness scheme, so an
    unreachable item wins for ever. Any least-recently-X selector needs a
    reachability filter.
    """
    buckets = idle.ExploreBuckets()
    index = buckets.coldest(0.0, yaw_max_rad=idle.REFRESH_YAW_MAX_RAD)
    assert index is not None
    assert abs(buckets.centre_rad(index)) <= idle.REFRESH_YAW_MAX_RAD

    # Sweep every reachable bucket; the coldest is still a reachable one, not
    # the out-of-envelope ones that have never been swept at all.
    now = 100.0
    for i in range(buckets.n_buckets):
        if abs(buckets.centre_rad(i)) <= idle.REFRESH_YAW_MAX_RAD:
            buckets.swept_at[i] = now
    index = buckets.coldest(now, yaw_max_rad=idle.REFRESH_YAW_MAX_RAD)
    assert index is not None
    assert abs(buckets.centre_rad(index)) <= idle.REFRESH_YAW_MAX_RAD


def test_an_unfiltered_selector_pins_to_the_envelope_edge_for_ever() -> None:
    """The bug, demonstrated over two hundred glances rather than described."""

    class PinsToTheEdgeBuckets(idle.ExploreBuckets):
        """The obvious form: the coldest bucket, without asking what is reachable."""

        def coldest(self, now_s, *, yaw_max_rad):  # noqa: ARG002
            best, best_age = None, -1.0
            for index in range(self.n_buckets):
                swept = self.swept_at[index]
                age = float("inf") if swept is None else now_s - swept
                if age > best_age:
                    best_age, best = age, index
            return best

    pinned = PinsToTheEdgeBuckets()
    chosen = []
    for glance in range(200):
        index = pinned.coldest(float(glance), yaw_max_rad=idle.REFRESH_YAW_MAX_RAD)
        chosen.append(index)
        # The head can only reach the envelope, so only a reachable bucket is
        # ever actually swept -- which is precisely why the unreachable one
        # stays at "never" and keeps winning.
        if abs(pinned.centre_rad(index)) <= idle.REFRESH_YAW_MAX_RAD:
            pinned.sweep(pinned.centre_rad(index), float(glance))

    assert len(set(chosen)) == 1, "the same bucket, two hundred times"
    assert abs(pinned.centre_rad(chosen[0])) > idle.REFRESH_YAW_MAX_RAD
    assert all(swept is None for swept in pinned.swept_at), (
        "and the interior was never swept once"
    )

    # The filtered selector, on the same feed, sweeps the whole interior.
    good = idle.ExploreBuckets()
    for glance in range(200):
        index = good.coldest(float(glance), yaw_max_rad=idle.REFRESH_YAW_MAX_RAD)
        good.sweep(good.centre_rad(index), float(glance))
    assert len([s for s in good.swept_at if s is not None]) >= 6


def test_the_envelope_cannot_be_left_out_of_the_question() -> None:
    """The filter is not forgettable because the argument has no default."""
    buckets = idle.ExploreBuckets()
    with pytest.raises(TypeError):
        buckets.coldest(0.0)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        buckets.refresh_target_rad([], 0.0)  # type: ignore[call-arg]


def test_an_overdue_entity_beats_the_coldest_bucket_and_people_break_ties() -> None:
    buckets = idle.ExploreBuckets()
    person = idle.Entity("ryan", math.radians(20.0), 60.0, "person")   # 60/30 = 2.0
    thing = idle.Entity("bottle", math.radians(-30.0), 240.0, "object")  # 240/120 = 2.0
    assert person.staleness() == pytest.approx(thing.staleness())
    target = buckets.refresh_target_rad(
        [thing, person], 0.0, yaw_max_rad=idle.REFRESH_YAW_MAX_RAD
    )
    assert target == pytest.approx(person.bearing_rad), "people break ties"

    # Nothing overdue: the coldest reachable bucket wins instead.
    fresh = idle.Entity("bottle", math.radians(-30.0), 10.0, "object")
    target = buckets.refresh_target_rad(
        [fresh], 0.0, yaw_max_rad=idle.REFRESH_YAW_MAX_RAD
    )
    assert target is not None
    assert abs(target) <= idle.REFRESH_YAW_MAX_RAD


def test_an_unreachable_entity_never_wins_either() -> None:
    """The same filter, one level up: an overdue thing behind the robot."""
    buckets = idle.ExploreBuckets()
    behind = idle.Entity("shelf", math.radians(150.0), 10_000.0, "object")
    target = buckets.refresh_target_rad(
        [behind], 0.0, yaw_max_rad=idle.REFRESH_YAW_MAX_RAD
    )
    assert target != pytest.approx(behind.bearing_rad)
    assert abs(target) <= idle.REFRESH_YAW_MAX_RAD


def test_the_reverify_horizons_are_decoupled_from_how_long_a_thing_is_remembered() -> None:
    """Rules 10: "collapsing them is a bug waiting"."""
    assert idle.REVERIFY_HORIZON_PERSON_S == 30.0
    assert idle.REVERIFY_HORIZON_OBJECT_S == 120.0
    assert idle.Entity("a", 0.0, 30.0, "person").staleness() == pytest.approx(1.0)
    assert idle.Entity("a", 0.0, 30.0, "object").staleness() == pytest.approx(0.25)


# ==========================================================================
# Section 10: the glance's shape and cadence
# ==========================================================================

def test_the_glance_hands_the_slot_back_even_when_it_raises() -> None:
    """The `finally` IS the rule: a glance that cannot fail to hand back."""

    class Slot:
        def __init__(self) -> None:
            self.events: list[str] = []

        def enter_refresh(self, yaw): self.events.append("enter")
        def return_refresh(self): self.events.append("return")
        def exit_refresh(self): self.events.append("exit")

    slot = Slot()
    driver = idle.GlanceDriver(slot, enabled=True)

    def boom(_seconds):
        raise RuntimeError("the perception call timed out mid-glance")

    with pytest.raises(RuntimeError):
        driver.run_once(math.radians(30.0), 0.0, boom)
    assert slot.events == ["enter", "exit"]
    assert driver.state.active is False

    # And the happy path is the full shape, in order.
    slot.events.clear()
    driver.run_once(math.radians(30.0), 1.0, lambda _s: None)
    assert slot.events == ["enter", "return", "exit"]


def test_the_glance_sleeps_are_the_sources_arithmetic() -> None:
    slept: list[float] = []
    driver = idle.GlanceDriver(None, enabled=True)
    driver.run_once(0.5, 0.0, slept.append)
    cap = idle.OFF_PERSON_MAX_S
    assert slept == [
        min(idle.GLANCE_DWELL_S, cap * 0.5),
        max(0.5, cap - idle.GLANCE_DWELL_S),
    ]
    assert sum(slept) <= cap


def test_the_off_person_cap_tightens_when_the_mic_gate_needs_a_face() -> None:
    """Looking away has a HEARING cost. Slice 3 owns the gate."""
    assert idle.off_person_cap_s(require_face=False) == 6.0
    assert idle.off_person_cap_s(require_face=True) == pytest.approx(3.6)


def test_the_allowance_is_a_ramp_with_a_probability_and_never_a_step() -> None:
    """"A step makes every conversational pause look like abandonment.""" ""
    holdoff, ramp = idle.REFRESH_HOLDOFF_S, idle.REFRESH_RAMP_S
    assert idle.refresh_allowance(0.0, holdoff_s=holdoff, ramp_s=ramp) == 0.0
    assert idle.refresh_allowance(holdoff, holdoff_s=holdoff, ramp_s=ramp) == 0.0
    mid = idle.refresh_allowance(holdoff + ramp / 2, holdoff_s=holdoff, ramp_s=ramp)
    assert mid == pytest.approx(0.5)
    full = idle.refresh_allowance(holdoff + ramp, holdoff_s=holdoff, ramp_s=ramp)
    assert full == pytest.approx(1.0)
    assert holdoff + ramp == 300.0, "five minutes, as config.py:491-494 says"

    # It is a PROBABILITY: at half allowance a low draw fires and a high one
    # does not, so the cadence recovers gradually rather than switching on.
    class Draw:
        def __init__(self, value): self.value = value
        def random(self): return self.value

    for value, expected in ((0.1, True), (0.9, False)):
        driver = idle.GlanceDriver(None, enabled=True, rng=Draw(value))
        driver.last_interaction_s = 0.0
        got = driver.may_glance(
            holdoff + ramp / 2, last_face_s=1.0, idle_s=holdoff + ramp / 2
        )
        assert got is expected


def test_rest_and_the_listening_hold_each_skip_the_glance_BY_A_FLAG() -> None:
    """Rules 10: two features that own one slot exclude each other by a flag,
    "not by their timing constants happening not to overlap"."""

    class Always:
        def random(self): return 0.0

    driver = idle.GlanceDriver(None, enabled=True, rng=Always())
    assert driver.may_glance(1000.0, last_face_s=1.0, idle_s=1000.0) is True

    driver.resting = True
    assert driver.may_glance(1000.0, last_face_s=1.0, idle_s=1000.0) is False
    assert driver.counts.skipped_resting == 1

    driver.resting = False
    driver.listening_hold = True
    assert driver.may_glance(1000.0, last_face_s=1.0, idle_s=1000.0) is False
    assert driver.counts.skipped_listening_hold == 1


def test_the_entry_needs_a_recent_face_or_a_long_idle() -> None:
    class Always:
        def random(self): return 0.0

    driver = idle.GlanceDriver(None, enabled=True, rng=Always())
    assert driver.may_glance(1000.0, last_face_s=None, idle_s=5.0) is False
    assert driver.counts.skipped_no_recent_face == 1
    assert driver.may_glance(1000.0, last_face_s=5.0, idle_s=5.0) is True
    assert driver.may_glance(1000.0, last_face_s=None, idle_s=idle.IDLE_RELAX_S) is True


def test_the_glance_is_off_by_default_as_it_is_on_the_robot() -> None:
    assert idle.IDLE_REFRESH_ENABLED is False
    driver = idle.GlanceDriver(None)
    assert driver.may_glance(1e9, last_face_s=0.0, idle_s=1e9) is False


def test_the_glance_slews_and_does_not_snap() -> None:
    """A position spring's peak velocity scales with the error; a far target
    would snap. The slew limit is on the TARGET and composes with the spring."""
    far = math.radians(100.0)
    applied = 0.0
    ticks = 0
    while applied < far - 1e-9 and ticks < 10_000:
        applied = idle.slew_toward(applied, far, 1.0 / 47.0)
        ticks += 1
    seconds = ticks / 47.0
    assert seconds == pytest.approx(100.0 / idle.REFRESH_SLEW_DEG_PER_S, rel=0.05)
    # A long stall does not become one huge step.
    assert idle.slew_toward(0.0, far, 10.0) == pytest.approx(
        math.radians(idle.REFRESH_SLEW_DEG_PER_S * idle.REFRESH_SLEW_DT_MAX_S)
    )


def test_re_entering_a_glance_keeps_the_slew_continuous() -> None:
    driver = idle.GlanceDriver(None, enabled=True)
    driver.enter(math.radians(60.0), 0.0)
    for _ in range(20):
        driver.advance(1.0 / 47.0)
    part_way = driver.state.applied_yaw_rad
    assert part_way > 0.0
    driver.enter(math.radians(-60.0), 1.0)  # re-aim, still active
    assert driver.state.applied_yaw_rad == part_way
    assert driver.counts.fired == 1


def test_voice_preempts_a_glance_in_flight() -> None:
    class Slot:
        def __init__(self): self.exits = 0
        def exit_refresh(self): self.exits += 1

    slot = Slot()
    driver = idle.GlanceDriver(slot, enabled=True)
    driver.enter(math.radians(30.0), 0.0)
    driver.mark_interaction(5.0)
    assert slot.exits == 1
    assert driver.counts.preempted == 1
    assert driver.last_interaction_s == 5.0
    assert driver.state.active is False


def test_every_refusal_is_counted_so_a_silent_no_is_impossible() -> None:
    """A `False` nobody can explain is the fault this project keeps finding."""
    driver = idle.GlanceDriver(None, enabled=True, rng=type("R", (), {"random": lambda s: 0.99})())
    driver.resting = True
    driver.may_glance(1000.0, last_face_s=1.0, idle_s=1000.0)
    driver.resting = False
    driver.listening_hold = True
    driver.may_glance(1000.0, last_face_s=1.0, idle_s=1000.0)
    driver.listening_hold = False
    driver.may_glance(1000.0, last_face_s=None, idle_s=1.0)
    # Half-way up the ramp, so the 0.99 draw loses: allowance is a
    # probability, and losing the draw is its own counted refusal.
    half = idle.REFRESH_HOLDOFF_S + idle.REFRESH_RAMP_S / 2
    driver.may_glance(half, last_face_s=1.0, idle_s=half)
    skipped = driver.snapshot()["skipped"]
    assert skipped == {
        "resting": 1, "listening_hold": 1, "no_recent_face": 1, "allowance": 1,
    }


def test_the_unused_voice_imports_are_the_registry_this_file_checks() -> None:
    """`ALL_VOICE_NAMES` is read from the module, so the names above are only
    here to make the partition legible. This asserts they are all in it."""
    for cls in (
        AttentionVoice, BreathingVoice, ConfusedShakeVoice, EmotionVoice,
        MoodVoice, ParkVoice, RestingVoice, SurprisedImpulseVoice,
    ):
        assert cls.name in ALL_VOICE_NAMES
    assert EmotionState is not None
