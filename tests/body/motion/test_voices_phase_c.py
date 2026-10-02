"""Tests for the Phase C voices: Breathing, Look, Nod, GazeStandin, Park."""

from __future__ import annotations

import pytest
from body.motion.bus import ForceBus
from body.motion.channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
    N_CHANNELS,
    build_default_channels,
)
from body.motion.integrator import TARGET_HZ, step
from body.motion.voices import (
    AttentionVoice,
    BreathingVoice,
    LookVoice,
    NodVoice,
    ParkVoice,
    RestingVoice,
)

DT = 1.0 / TARGET_HZ


# ---------------------------------------------------------------------
# BreathingVoice
# ---------------------------------------------------------------------


def test_breathing_voice_always_alive():
    voice = BreathingVoice()
    assert voice.is_alive(t=0.0)
    assert voice.is_alive(t=10000.0)


def test_breathing_voice_oscillates_head_tz_and_antennas():
    """At a quarter-period, z should be near max amplitude; antennas
    should sway out of phase between left and right.

    RED BEFORE THE LIFT, FIXED ON IT (task 38 D.1, 2026-09-14). The
    assertion was unchanged; the way the voice is driven was. It used to
    make ONE `contribute(t=2.5, dt=DT)` call and expect a quarter period of
    phase out of it, which is `sin(2*pi*f*t)` -- and `BreathingVoice`
    stopped working that way when its phase became INTEGRATED:
    `self._z_phase += 2*pi*f*(1 - 0.5*d)*dt` (`voices.py:444-446`), so one
    call advances one `dt` of phase and the old call produced 0.00016
    instead of 0.012. That integration is deliberate and is a rule --
    "Phase is integrated (not f*t) so a frequency change never causes a
    phase-jump twitch", `docs/rules/body-motion.md` section 5 -- so the
    code is right and the test was addressing it wrongly. Verified red
    against the UNLIFTED source at RRRobot@487a4db before changing a
    character here, to the same 0.00016041697423767182.

    Driving the voice to the quarter period instead of naming it keeps the
    test's intent and now exercises the integration itself.
    """
    voice = BreathingVoice()
    # Quarter period of the z sin wave: 1/(4 * 0.1Hz) = 2.5 s of TICKS.
    ticks = round(2.5 / DT)
    for _ in range(ticks):
        bus = ForceBus(N_CHANNELS)
        voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    z_target, z_weight = bus.weighted_target(CH_HEAD_TZ)
    assert z_target == pytest.approx(BreathingVoice.Z_AMPLITUDE, abs=1e-4)
    assert z_weight == pytest.approx(BreathingVoice.WEIGHT)
    # `t` is passed and ignored: no voice in this file reads a clock and
    # none derives phase from `t` (rules 19.3). Driving with t=0.0 every
    # tick would break any voice that did, which is the point of doing it.


def test_breathing_voice_contributes_NOTHING_at_full_REST_DEPTH():
    """TASK 134 ITEM 1, AND RYAN'S WORDS ARE THE SPECIFICATION.

    2026-10-02 (RYAN-DECISIONS 34): "I'd rather the robot be totally silent
    while sleeping and if there is any sleeping effect it should be removed."

    THE MEASUREMENT THAT PRODUCED IT, so this test says what it is defending:
    with the robot resting at both ends of a 90 s window (08:07:38Z to
    08:09:08Z) `health.motion_detail.sends_attempted` rose by 27 -- **0.300
    sends per second** -- and the mover sending them was this voice, whose
    `head.tz` bob crosses the 1 mm send dedup about once every three seconds.
    No sleep sound effect existed to remove (eleven banks); the "sleeping
    effect" he could hear was the MOTION.

    **THE FACTOR IS TAKEN FROM `RestingVoice.suppress`, NOT PASSED AS 0.** An
    earlier version of this test called `contribute(my_factor=0.0)` directly and
    passed against the UNCHANGED code, because the `my_factor <= 0` early return
    was already there: it tested a predicate this task did not touch. What task
    134 changed is the COMPOSITION -- whether the resting voice asks for this one
    to be faded at all -- so the factor comes from the real suppression pass,
    which is the sequence and not the predicate (CLAUDE.md: a guard is tested
    against the state sequence that ordered it).

    At depth 1 the factor must be 0 and the voice must put NOTHING on the bus --
    not a small pull, not a zero-target pull with weight. A zero-weight pull is
    still a contribution the integrator carries, and a zero-TARGET pull would
    fight another voice for the channel.
    """
    #: DRIVEN EXACTLY AS `test_idle_and_rest.py` DRIVES IT, and both details
    #: matter: `enabled=True`, because `set_resting` returns early without it,
    #: and the integrator loop, because the doze EASES at `SINK_RATE` 0.10/s and
    #: `set_resting` only sets a TARGET. My first attempt did neither and read a
    #: factor of 1.0 -- it would have reported "the resting voice does not fade
    #: breathing" about a voice that had never been asleep.
    resting = RestingVoice(enabled=True)
    resting.set_resting(1.0, True, None, "night", 0.0)
    channels = build_default_channels()
    bus = ForceBus(N_CHANNELS)
    for i in range(2000):
        step(channels, [resting], i * 0.02, 0.02, bus=bus)
    suppression: dict[str, float] = {}
    resting.suppress(40.0, suppression)
    factor = suppression.get(BreathingVoice.name, 1.0)
    assert factor == pytest.approx(0.0, abs=1e-3), (
        "the resting voice does not fade breathing; Ryan asked for silence")

    voice = BreathingVoice()
    voice.set_rest_depth(1.0)
    for _ in range(round(5.0 / DT)):
        bus = ForceBus(N_CHANNELS)
        voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=factor)
    for channel in (CH_HEAD_TZ, CH_ANT_LEFT, CH_ANT_RIGHT):
        target, weight = bus.weighted_target(channel)
        assert weight == 0.0, f"channel {channel} still carries weight at rest"
        assert target == 0.0, f"channel {channel} still pulled at rest"


def test_breathing_still_breathes_on_the_way_DOWN_and_the_sway_fades_first():
    """The re-shaping survives the ruling: she slows and deepens as she sinks,
    and only STOPS at the bottom. Ryan asked for silence while SLEEPING, which
    is depth 1 -- a robot that stopped breathing the moment the depth left zero
    would be a different change, and a worse one.

    The antenna sway fades on its own `(1 - d)` term, so at half depth the bob
    is still there and the sway is halved: "hanging antennas don't wag".
    """
    voice = BreathingVoice()
    voice.set_rest_depth(0.5)
    ticks = round(2.5 / DT)
    for _ in range(ticks):
        bus = ForceBus(N_CHANNELS)
        voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=0.5)
    z_target, z_weight = bus.weighted_target(CH_HEAD_TZ)
    assert z_weight == pytest.approx(BreathingVoice.WEIGHT * 0.5)
    assert abs(z_target) > 0.0, "she stopped breathing before she was asleep"
    #: DEEPER, not shallower: the amplitude carries `(1 + 0.5 * d)`.
    assert abs(z_target) > BreathingVoice.Z_AMPLITUDE * 0.9
    sway_target, _w = bus.weighted_target(CH_ANT_LEFT)
    assert abs(sway_target) < BreathingVoice.ANT_AMPLITUDE, "the sway did not fade"


def test_breathing_voice_low_weight_is_dominated_by_higher_voice():
    """A weight-1.0 voice pulling toward 0.5 should dominate breathing's
    tiny 0.05-weight oscillation; the channel should sit near 0.5, not
    near breathing's wandering target."""
    channels = build_default_channels()
    breathing = BreathingVoice()

    class ConstantPull:
        name = "constant"

        def is_alive(self, t):
            return True

        def contribute(self, t, dt, bus, my_factor):
            bus.pull(CH_HEAD_TZ, target=0.02, weight=1.0)

    t = 0.0
    for _ in range(400):
        step(channels, [breathing, ConstantPull()], t, DT)
        t += DT
    # Steady state weighted average: (1.0 * 0.02 + 0.05 * z(t) + 0.1 * 0)
    # / (1.0 + 0.05 + 0.1). Breathing's z(t) is tiny vs 0.02, so the
    # channel hovers near 0.02 * 1.0 / 1.15 ≈ 0.0174 — but oscillates
    # ±a bit because breathing modulates the average.
    final = channels[CH_HEAD_TZ].p
    assert final == pytest.approx(0.0174, abs=2e-3)


# ---------------------------------------------------------------------
# LookVoice
# ---------------------------------------------------------------------


def test_look_voice_envelope_rises_holds_falls():
    """LookVoice's weight envelope: 0 at start, 1 during hold,
    back to 0 at the end of the TOTAL_S window."""
    voice = LookVoice(direction="left", t_start=0.0)
    # Just before start.
    assert voice._envelope(t=-0.01) == 0.0
    # Quarter through ramp-up — somewhere between 0 and 1.
    e_quarter = voice._envelope(t=LookVoice.RAMP_UP_S * 0.25)
    assert 0.0 < e_quarter < 1.0
    # End of ramp-up — should be 1.0.
    assert voice._envelope(t=LookVoice.RAMP_UP_S) == pytest.approx(1.0, abs=1e-6)
    # During hold.
    assert voice._envelope(t=LookVoice.RAMP_UP_S + 0.1) == pytest.approx(1.0, abs=1e-6)
    # End of hold.
    end_of_hold = LookVoice.RAMP_UP_S + LookVoice.HOLD_S
    assert voice._envelope(t=end_of_hold) == pytest.approx(1.0, abs=1e-6)
    # Mid ramp-down.
    e_decay = voice._envelope(t=end_of_hold + LookVoice.RAMP_DOWN_S * 0.5)
    assert 0.0 < e_decay < 1.0
    # End of envelope.
    assert voice._envelope(t=LookVoice.TOTAL_S + 0.01) == 0.0


def test_look_voice_dies_after_total_duration():
    voice = LookVoice(direction="left", t_start=0.0)
    assert voice.is_alive(t=0.5)
    assert voice.is_alive(t=LookVoice.TOTAL_S - 0.001)
    assert not voice.is_alive(t=LookVoice.TOTAL_S + 0.001)


def test_look_voice_left_pulls_head_yaw_positive():
    """`look left` corresponds to positive yaw (per HEAD_DIRECTION_DELTAS)."""
    voice = LookVoice(direction="left", t_start=0.0)
    bus = ForceBus(N_CHANNELS)
    # During hold phase, envelope is 1.0.
    voice.contribute(t=0.5, dt=DT, bus=bus, my_factor=1.0)
    target, weight = bus.weighted_target(CH_HEAD_YAW)
    assert weight > 0
    assert target > 0


def test_look_voice_suppresses_gaze():
    """LookVoice writes a suppression factor for AttentionVoice."""
    voice = LookVoice(direction="left", t_start=0.0)
    sup: dict[str, float] = {}
    voice.suppress(t=0.5, sup=sup)
    assert sup.get("AttentionVoice") == pytest.approx(LookVoice.GAZE_SUPPRESSION)


def test_look_voice_dead_voice_doesnt_suppress():
    voice = LookVoice(direction="left", t_start=0.0)
    sup: dict[str, float] = {}
    voice.suppress(t=10.0, sup=sup)  # well past expiry
    assert "AttentionVoice" not in sup


def test_look_voice_unknown_direction_falls_back_to_front():
    """An unrecognized direction shouldn't crash — falls back to 'front'
    which is zero offsets."""
    voice = LookVoice(direction="weird", t_start=0.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.5, dt=DT, bus=bus, my_factor=1.0)
    # No nonzero pulls produced.
    for i in range(N_CHANNELS):
        _, weight = bus.weighted_target(i)
        assert weight == 0.0


# ---------------------------------------------------------------------
# NodVoice
# ---------------------------------------------------------------------


def test_nod_voice_fires_first_kick_on_first_tick():
    voice = NodVoice(t_start=0.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    assert bus.impulse_sum[CH_HEAD_PITCH] == pytest.approx(NodVoice.FIRST_KICK)


def test_nod_voice_fires_kick_only_once():
    """The single nod kick fires on the first tick after t_start and
    not again. v3 dropped the v2 second kick — the spring's natural
    return is responsible for recovery."""
    voice = NodVoice(t_start=0.0)
    # First tick → fires.
    bus_a = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus_a, my_factor=1.0)
    assert bus_a.impulse_sum[CH_HEAD_PITCH] == pytest.approx(NodVoice.FIRST_KICK)
    # Subsequent ticks → no further impulse.
    bus_b = ForceBus(N_CHANNELS)
    voice.contribute(t=0.1, dt=DT, bus=bus_b, my_factor=1.0)
    assert bus_b.impulse_sum[CH_HEAD_PITCH] == 0.0
    bus_c = ForceBus(N_CHANNELS)
    voice.contribute(t=0.25, dt=DT, bus=bus_c, my_factor=1.0)
    assert bus_c.impulse_sum[CH_HEAD_PITCH] == 0.0


def test_nod_voice_dies_after_total_duration():
    voice = NodVoice(t_start=0.0)
    assert voice.is_alive(t=0.3)
    assert not voice.is_alive(t=NodVoice.TOTAL_S + 0.01)


def test_nod_voice_end_to_end_produces_pitch_dip():
    """Full integration: run the nod under realistic conditions.

    NodVoice in isolation is too floppy because head.pitch's rest spring
    is intentionally weak (rest_weight=0.1 for the "alive feel" of the
    idle robot — see §4.4). In production, AttentionVoice always pulls
    head.pitch with weight ~1.5, which gives k_total ≈ 25.6 and ω ≈ 5
    — the regime where the design doc's "1.5/(4·e) ≈ 0.14 rad" peak
    displacement math holds. This test reproduces those realistic
    conditions with a stand-in for AttentionVoice.
    """
    channels = build_default_channels()
    nod = NodVoice(t_start=0.0)

    class GazeBackground:
        """Mimics AttentionVoice pulling pitch toward 0 with weight ~1.0
        — typical production load when the user is looking at the
        robot (face-locked, confidence=1.0, BASE_WEIGHT=1.5 × 1.0)."""

        name = "background"

        def is_alive(self, t):
            return True

        def contribute(self, t, dt, bus, my_factor):
            bus.pull(CH_HEAD_PITCH, target=0.0, weight=1.5)

    history = []
    t = 0.0
    for _ in range(150):  # ~3.2 s
        step(channels, [nod, GazeBackground()], t, DT)
        history.append(channels[CH_HEAD_PITCH].p)
        t += DT
    max_pitch = max(history)
    final_pitch = history[-1]
    # +pitch = head down on this hardware, so a "nod" peaks positive.
    assert max_pitch > 0.05, f"Nod should dip pitch positive (down), got max={max_pitch}"
    assert abs(final_pitch) < 0.02, (
        f"Pitch should recover toward 0, got final={final_pitch}"
    )


# ---------------------------------------------------------------------
# AttentionVoice (Phase F replacement for GazeStandinVoice)
# ---------------------------------------------------------------------


class FakeAttention:
    """Mocks the camera_worker.AttentionTarget interface."""

    def __init__(self, head_xyzrpy=None, body_yaw=None, weight=0.0, source="neutral"):
        self.head_xyzrpy = head_xyzrpy
        self.body_yaw = body_yaw
        self.weight = weight
        self.source = source


class FakeCameraWorker:
    def __init__(self, attention):
        self.attention = attention

    def get_attention_target(self):
        return self.attention


def test_attention_returns_silently_when_camera_worker_is_none():
    voice = AttentionVoice(camera_worker=None)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


def test_attention_returns_silently_on_zero_weight():
    fake = FakeCameraWorker(FakeAttention(
        head_xyzrpy=(0.01, 0, 0, 0, 0, 0.3),
        body_yaw=0.0, weight=0.0, source="neutral",
    ))
    voice = AttentionVoice(camera_worker=fake)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


def test_attention_returns_silently_on_none_target():
    """`head_xyzrpy=None` means 'no opinion' — no pulls."""
    fake = FakeCameraWorker(FakeAttention(
        head_xyzrpy=None, body_yaw=None, weight=0.6, source="neutral",
    ))
    voice = AttentionVoice(camera_worker=fake)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


def test_attention_pulls_each_head_channel_toward_target():
    """Passes through tx/ty/tz/pitch/yaw verbatim. DROPS roll
    (replaces the input roll with 0.0) to avoid the XYZ-Euler
    decomposition artifact discussed in AttentionVoice's docstring."""
    fake = FakeCameraWorker(FakeAttention(
        head_xyzrpy=(0.01, -0.02, 0.005, 0.1, -0.05, 0.3),
        body_yaw=0.15, weight=1.0, source="face",
    ))
    voice = AttentionVoice(camera_worker=fake)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)

    expected_targets = {
        0: 0.01,    # CH_HEAD_TX
        1: -0.02,   # CH_HEAD_TY
        2: 0.005,   # CH_HEAD_TZ
        # CH_HEAD_ROLL not pulled — voice discards it intentionally.
        4: -0.05,   # CH_HEAD_PITCH
        5: 0.3,     # CH_HEAD_YAW
    }
    for ch_id, exp in expected_targets.items():
        target, weight = bus.weighted_target(ch_id)
        assert weight == pytest.approx(AttentionVoice.BASE_WEIGHT)
        assert target == pytest.approx(exp, abs=1e-6)
    # Roll explicitly not pulled.
    _, roll_w = bus.weighted_target(3)
    assert roll_w == 0.0
    # Body yaw pulled separately.
    body_target, _ = bus.weighted_target(CH_BODY_YAW)
    assert body_target == pytest.approx(0.15)


def test_attention_latency_compensation_subtracts_velocity_term():
    """With a `channels` reference the voice subtracts
    LATENCY_COMP_S × channel velocity from each head target — the
    perception-latency compensation that cancels the tracking loop's
    settle overshoot."""
    channels = build_default_channels()
    # Head in motion: nonzero yaw / pitch velocity.
    channels[CH_HEAD_YAW].v = 2.0       # rad/s
    channels[CH_HEAD_PITCH].v = -1.0
    fake = FakeCameraWorker(FakeAttention(
        head_xyzrpy=(0.0, 0.0, 0.0, 0.0, 0.2, 0.5),
        body_yaw=0.0, weight=1.0, source="face",
    ))
    voice = AttentionVoice(camera_worker=fake, channels=channels)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)

    comp = AttentionVoice.LATENCY_COMP_S
    yaw_target, _ = bus.weighted_target(CH_HEAD_YAW)
    pitch_target, _ = bus.weighted_target(CH_HEAD_PITCH)
    # target = raw - comp * velocity
    assert yaw_target == pytest.approx(0.5 - comp * 2.0, abs=1e-9)
    assert pitch_target == pytest.approx(0.2 - comp * (-1.0), abs=1e-9)


def test_attention_latency_compensation_zero_when_head_still():
    """Head at rest (v=0) → compensation term vanishes → targets pass
    through verbatim, identical to the no-channels behaviour."""
    channels = build_default_channels()  # all velocities 0 by default
    fake = FakeCameraWorker(FakeAttention(
        head_xyzrpy=(0.0, 0.0, 0.0, 0.0, 0.2, 0.5),
        body_yaw=0.0, weight=1.0, source="face",
    ))
    voice = AttentionVoice(camera_worker=fake, channels=channels)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    yaw_target, _ = bus.weighted_target(CH_HEAD_YAW)
    assert yaw_target == pytest.approx(0.5, abs=1e-9)


def test_attention_scales_weight_by_target_weight():
    """AttentionTarget.weight=0.6 (scanning) should produce 60% of
    the base weight."""
    fake = FakeCameraWorker(FakeAttention(
        head_xyzrpy=(0, 0, 0, 0, 0, 0.3),
        body_yaw=0.0, weight=0.6, source="scan",
    ))
    voice = AttentionVoice(camera_worker=fake)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    _, w = bus.weighted_target(CH_HEAD_YAW)
    assert w == pytest.approx(AttentionVoice.BASE_WEIGHT * 0.6)


def test_attention_suppressed_to_zero_means_no_pulls():
    fake = FakeCameraWorker(FakeAttention(
        head_xyzrpy=(0, 0, 0, 0, 0, 0.3),
        body_yaw=0.0, weight=1.0, source="face",
    ))
    voice = AttentionVoice(camera_worker=fake)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=0.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


def test_attention_resilient_to_camera_worker_exception():
    class BrokenCameraWorker:
        def get_attention_target(self):
            raise RuntimeError("camera unhealthy this tick")

    voice = AttentionVoice(camera_worker=BrokenCameraWorker())
    bus = ForceBus(N_CHANNELS)
    # Must not raise.
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


# ---------------------------------------------------------------------
# ParkVoice
# ---------------------------------------------------------------------


def test_park_voice_pulls_all_channels_to_zero():
    channels = build_default_channels()
    # Offset some channels so park has something to do.
    channels[CH_HEAD_YAW].p = 0.5
    channels[CH_ANT_LEFT].p = 1.0
    park = ParkVoice(channels=channels, t_start=0.0)
    bus = ForceBus(N_CHANNELS)
    park.contribute(t=0.1, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        target, weight = bus.weighted_target(i)
        assert target == 0.0
        assert weight == pytest.approx(ParkVoice.WEIGHT)


def test_park_voice_alive_until_channels_at_rest():
    channels = build_default_channels()
    channels[CH_HEAD_YAW].p = 0.5  # off rest
    park = ParkVoice(channels=channels, t_start=0.0)
    assert park.is_alive(t=0.1)
    # Force all channels to rest manually.
    for ch in channels:
        ch.p = 0.0
        ch.v = 0.0
    assert not park.is_alive(t=0.2)


def test_park_voice_max_duration_safety_cap():
    """If a stuck channel never reaches rest, park times out at MAX_DURATION_S."""
    channels = build_default_channels()
    channels[CH_HEAD_YAW].p = 0.5
    park = ParkVoice(channels=channels, t_start=0.0)
    # Even with channel still off-rest, alive returns False after MAX_DURATION_S.
    assert not park.is_alive(t=ParkVoice.MAX_DURATION_S + 0.1)


def test_park_voice_suppresses_emotion_attention_breathing():
    park = ParkVoice(channels=build_default_channels(), t_start=0.0)
    sup: dict[str, float] = {}
    park.suppress(t=0.1, sup=sup)
    for name in ("AttentionVoice", "EmotionVoice", "BreathingVoice",
                 "ListeningVoice", "ProcessingVoice", "SpeechWobbleVoice",
                 "LookVoice", "DirectedTurnVoice"):
        assert sup[name] == 0.0


def test_park_voice_end_to_end_drives_channels_home():
    """Plant an offset, let ParkVoice run, confirm channels are near rest."""
    channels = build_default_channels()
    channels[CH_HEAD_YAW].p = 0.5
    channels[CH_ANT_LEFT].p = 1.5
    channels[CH_ANT_RIGHT].p = -1.5
    park = ParkVoice(channels=channels, t_start=0.0)
    t = 0.0
    for _ in range(150):
        step(channels, [park], t, DT)
        t += DT
    for i, ch in enumerate(channels):
        assert abs(ch.p) < 0.05, f"Channel {i}: p={ch.p}"


def test_park_voice_resists_concurrent_voice_via_suppression():
    """A LookVoice running during park should be silenced — channels still go home."""
    channels = build_default_channels()
    channels[CH_HEAD_YAW].p = 0.5
    park = ParkVoice(channels=channels, t_start=0.0)
    look = LookVoice(direction="left", t_start=0.0)
    t = 0.0
    # 1.2 s — well past LookVoice's TOTAL_S, well within ParkVoice's window.
    for _ in range(60):
        step(channels, [park, look], t, DT)
        t += DT
    # Head yaw should be heading toward 0 (because park dominates),
    # NOT toward +look's positive yaw target.
    assert abs(channels[CH_HEAD_YAW].p) < 0.1
