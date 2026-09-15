"""Task 38 D.2 and D.4: contract 4.10's three shapes and 4.11's `look_at`.

Nothing here types a `gaze` frame and then reads it back out of the same
object: every frame goes through `body.frames.apply`, the contract's own
consumer, and every assertion is made on what `AttentionVoice` would read.

THE FOUR LOAD-BEARING PROPERTIES OF `gaze.hold` (4.10.3) EACH HAVE A TEST,
and three of them have a seen-to-fail written out as a subclass, because
naming a trap protects the reader who reads the note and making it impossible
protects the one who does not.
"""

from __future__ import annotations

import datetime as dt
import math

import pytest
from body.motion import gaze as gz
from body.motion.attention import (
    ATTENTION_TICK_HZ,
    FACE_LOST_DELAY_S,
    waiting_weight,
)
from body.motion.bus import ForceBus
from body.motion.channels import (
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_TX,
    CH_HEAD_TY,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
    N_CHANNELS,
    build_default_channels,
)
from body.motion.headframe import from_channels, to_channels
from body.motion.voices import AttentionVoice, DirectedTurnVoice

from body import frames as bf

T0 = dt.datetime(2026, 9, 14, 10, 0, 0, tzinfo=dt.UTC)


def at(ms: float) -> str:
    """A wire timestamp `ms` after T0. One helper, so no test types a string."""
    return bf.iso_ms(T0 + dt.timedelta(milliseconds=ms))


def target_frame(
    *, yaw=-12.4, pitch=3.1, ttl_ms=400, track_id=17, ts_ms=0.0, image=None
) -> dict:
    frame = {
        "type": "gaze",
        "ts": at(ts_ms),
        "frame_ts": at(ts_ms - 32),
        "target": {"yaw_deg": yaw, "pitch_deg": pitch},
        "track_id": track_id,
        "label": "ryan",
        "confidence": 0.87,
        "ttl_ms": ttl_ms,
    }
    if image is not None:
        frame["image"] = image
    return frame


def release_frame(ts_ms=0.0) -> dict:
    return {"type": "gaze", "ts": at(ts_ms), "target": None}


def hold_frame(*, yaw=0.0, pitch=0.0, ttl_ms=120_000, ts_ms=0.0) -> dict:
    return {
        "type": "gaze", "ts": at(ts_ms),
        "hold": {"yaw_deg": yaw, "pitch_deg": pitch}, "ttl_ms": ttl_ms,
    }


def hold_release(ts_ms=0.0) -> dict:
    return {"type": "gaze", "ts": at(ts_ms), "hold": None}


class FakeTracker:
    """D.5's Coral tracker, as this module's seam sees it.

    It returns a LOUD target -- full weight, a bearing nothing else would
    produce -- so a test that expects it to lose cannot pass by accident.
    """

    LOUD = gz.AttentionTarget(
        head_xyzrpy=(0.0, 0.0, 0.0, 0.0, 0.0, math.radians(80.0)),
        body_yaw=None,
        weight=1.0,
        source="local",
    )

    def __init__(self) -> None:
        self.drops = 0

    def get_attention_target(self):
        return self.LOUD

    def drop_lock(self) -> None:
        self.drops += 1


def consumer(**kwargs) -> tuple[bf.BodyState, gz.GazeConsumer]:
    state = bf.BodyState()
    return state, gz.GazeConsumer(state, **kwargs)


def feed(state, consumer, frame) -> None:
    """Through the contract's applier, then the motion consumer's counter."""
    assert bf.apply(state, frame) is True
    consumer.note_frame(frame)


def stream(state, c, *, hz, n=6, first_ms=0.0, **frame_kwargs) -> float:
    """Feed `n` targets `1/hz` apart, ticking once per arrival. Returns the last ms.

    WINDOW 5 IS WHY THIS HELPER EXISTS. The edge boost is now rate-aware and
    the rate is measured in-band, so a test that wants the boost has to say
    at what rate the targets arrive. Every test written before window 5
    implicitly assumed the old app's 25 Hz (`ATTENTION_TICK_HZ`) because that
    is what the old app's local tracker fed; the two that turn on the boost
    now say so.
    """
    step = 1000.0 / hz
    at_ms = first_ms
    for _ in range(n):
        feed(state, c, target_frame(ts_ms=at_ms, **frame_kwargs))
        c.tick(at(at_ms))
        at_ms += step
    return at_ms - step


# ==========================================================================
# 4.10.1 the target shape
# ==========================================================================

def test_a_target_drives_the_head_toward_the_bearing_perception_sent() -> None:
    state, c = consumer()
    feed(state, c, target_frame())
    c.tick(at(10))
    got = c.get_attention_target()
    assert got.source == "gaze"
    assert got.head_xyzrpy is not None
    expected = to_channels(yaw_deg=-12.4, pitch_deg=3.1)
    assert got.head_xyzrpy[5] == pytest.approx(expected.yaw_rad * gz.TARGET_GAIN)
    assert got.head_xyzrpy[4] == pytest.approx(expected.pitch_rad * gz.TARGET_GAIN)


def test_a_contract_pitch_of_ten_degrees_up_is_a_NEGATIVE_channel_pitch() -> None:
    """The sign, which is silent at every magnitude. SEEN TO FAIL BELOW.

    Contract: `pitch_deg` positive UP. Channels: `+pitch = head DOWN`
    (`voices.py:1451`, `manager.py:141`, and rules section 12's "verified via
    `create_head_pose`: +pitch rotates head-forward toward -Z, i.e. looking
    down"). The rules file's port note is "re-derive and then WRITE IT DOWN",
    and this is the writing down.
    """
    assert to_channels(yaw_deg=0.0, pitch_deg=10.0).pitch_rad < 0.0
    assert to_channels(yaw_deg=10.0, pitch_deg=0.0).yaw_rad > 0.0  # +yaw = left, same

    # The obvious-and-wrong implementation: pass the number through.
    def identity(*, yaw_deg, pitch_deg):
        return math.radians(yaw_deg), math.radians(pitch_deg)

    with pytest.raises(AssertionError):
        assert identity(yaw_deg=0.0, pitch_deg=10.0)[1] < 0.0


def test_the_round_trip_is_exact_in_both_directions() -> None:
    channels = to_channels(yaw_deg=-12.4, pitch_deg=3.1)
    back = from_channels(yaw_rad=channels.yaw_rad, pitch_rad=channels.pitch_rad)
    assert back.yaw_deg == pytest.approx(-12.4)
    assert back.pitch_deg == pytest.approx(3.1)


def test_the_angles_cannot_be_passed_positionally_or_swapped() -> None:
    with pytest.raises(TypeError):
        to_channels(-12.4, 3.1)  # type: ignore[misc]
    with pytest.raises(TypeError):
        from_channels(0.1, 0.2)  # type: ignore[misc]


def test_the_edge_gain_is_the_rules_curve_and_has_a_dead_zone() -> None:
    """Rules 7: no boost below R0, maxed above R1, smoothstep between."""
    assert gz.edge_gain(0.0, 0.0) == 1.0
    assert gz.edge_gain(gz.EDGE_BOOST_R0, 0.0) == 1.0
    assert gz.edge_gain(1.0, 0.0) == pytest.approx(1.0 + gz.EDGE_BOOST_MAX)
    mid = gz.edge_gain((gz.EDGE_BOOST_R0 + gz.EDGE_BOOST_R1) / 2.0, 0.0)
    assert 1.0 < mid < 1.0 + gz.EDGE_BOOST_MAX
    # A centred bbox is not boosted; a corner one is.
    centred = {"x": 0.46, "y": 0.46, "w": 0.08, "h": 0.08}
    assert gz.edge_gain_from_image(centred) == 1.0
    assert gz.edge_gain_from_image({"x": 0.0, "y": 0.0, "w": 0.02, "h": 0.02}) > 1.0
    # And a target with no hint behaves as the un-boosted case, never as an
    # error -- `voices.py:1354`'s `getattr(..., 1.0) or 1.0` in this half.
    assert gz.edge_gain_from_image(None) == 1.0


def test_the_edge_gain_reaches_the_head_channels_and_not_body_yaw() -> None:
    """Rules 6: `head_weight = weight * head_gain`, body yaw un-boosted.

    Driven through the REAL `AttentionVoice` and a real `ForceBus`, because
    the claim is about what the voice does with the field, not about the
    field.
    """
    # A face far off-axis AND at the frame edge: far enough that body spill
    # gives the body an opinion at all, so "the head is boosted and the body
    # is not" is a comparison of two real weights and not of one against zero.
    state, c = consumer()
    # WINDOW 5: at the old app's 25 Hz, where the boost is what it always
    # was. The rate is now part of the claim, so the test says it.
    last = stream(
        state, c, hz=ATTENTION_TICK_HZ, n=6,
        yaw=-70.0, ttl_ms=10_000,
        image={"x": 0.0, "y": 0.0, "w": 0.02, "h": 0.02},
    )
    c.tick(at(last + 1000))  # past the acquire ramp
    voice = AttentionVoice(camera_worker=c, emotion_state=None, channels=None)
    bus = ForceBus(N_CHANNELS)
    bus.reset()
    voice.contribute(1.0, 1.0 / 47.0, bus, 1.0)
    head_w = bus.weighted_target(CH_HEAD_YAW)[1]
    body_w = bus.weighted_target(CH_BODY_YAW)[1]
    assert head_w > body_w > 0.0
    assert head_w == pytest.approx(body_w * c.get_attention_target().head_gain)


def test_the_velocity_lead_is_the_voices_and_leads_on_the_HEADS_velocity() -> None:
    """Rules 6: `comp * channel.v` SUBTRACTED, self-zeroing at rest.

    This is the lead the body owns. The producer-side lead on the TARGET's
    velocity is perception's over v2 and is deliberately not here.
    """
    state, c = consumer()
    feed(state, c, target_frame(yaw=0.0, pitch=0.0))
    c.tick(at(1000))
    channels = build_default_channels()
    voice = AttentionVoice(camera_worker=c, emotion_state=None, channels=channels)

    bus = ForceBus(N_CHANNELS)
    bus.reset()
    voice.contribute(1.0, 1.0 / 47.0, bus, 1.0)
    still = bus.weighted_target(CH_HEAD_YAW)[0]
    assert still == pytest.approx(0.0), "self-zeroing: a still head needs no lead"

    channels[CH_HEAD_YAW].v = 2.0
    bus.reset()
    voice.contribute(1.0, 1.0 / 47.0, bus, 1.0)
    led = bus.weighted_target(CH_HEAD_YAW)[0]
    assert led == pytest.approx(-AttentionVoice.LATENCY_COMP_S * 2.0)


def test_the_acquire_ramp_arms_on_a_new_track_and_not_on_the_same_one() -> None:
    """Rules 7's exception is the interesting half: same track, no ramp."""
    state, c = consumer()
    feed(state, c, target_frame(track_id=17, ttl_ms=10_000, ts_ms=0))
    c.tick(at(0))
    assert c.get_attention_target().weight == pytest.approx(0.0)
    c.tick(at(gz.ACQUIRE_RAMP_S * 1000.0 / 2.0))
    assert 0.0 < c.get_attention_target().weight < 1.0
    c.tick(at(gz.ACQUIRE_RAMP_S * 1000.0))
    assert c.get_attention_target().weight == pytest.approx(1.0)

    # The SAME track again does not re-arm the ramp: the path was already
    # holding the target, so ramping would add a stall for nothing.
    feed(state, c, target_frame(track_id=17, ttl_ms=10_000, ts_ms=500))
    c.tick(at(500))
    assert c.get_attention_target().weight == pytest.approx(1.0)
    assert c.acquires == 1


def test_a_track_id_change_drops_the_local_lock() -> None:
    tracker = FakeTracker()
    state, c = consumer(local_tracker=tracker)
    feed(state, c, target_frame(track_id=17, ts_ms=0))
    c.tick(at(0))
    assert tracker.drops == 0 and c.lock_drops == 0

    feed(state, c, target_frame(track_id=18, ts_ms=100))
    c.tick(at(100))
    assert tracker.drops == 1 and c.lock_drops == 1
    assert c.acquires == 2, "a new track is an acquire, so the ramp re-arms"

    # And the same id again drops nothing -- sticky is the default, and only a
    # CHANGE overrides it (rules 8).
    feed(state, c, target_frame(track_id=18, ts_ms=200))
    c.tick(at(200))
    assert tracker.drops == 1 and c.lock_drops == 1


# ==========================================================================
# 4.10.1 / 4.10.2 the release, which is a decay and never a step
# ==========================================================================

def test_the_ttl_releases_to_the_waiting_decay() -> None:
    state, c = consumer()
    feed(state, c, target_frame(ttl_ms=400, ts_ms=0))
    c.tick(at(399))
    assert c.get_attention_target().source == "gaze"
    c.tick(at(400))
    got = c.get_attention_target()
    assert got.source == "waiting"
    assert got.weight == pytest.approx(1.0)
    assert state.target is None


def test_a_null_target_releases_at_once_without_waiting_for_the_ttl() -> None:
    """4.10.2. "At once" is the TTL not being waited out, not a weight step."""
    state, c = consumer()
    feed(state, c, target_frame(ttl_ms=400, ts_ms=0))
    c.tick(at(100))
    feed(state, c, release_frame(ts_ms=100))
    c.tick(at(100))
    got = c.get_attention_target()
    assert got.source == "waiting"
    assert got.weight == pytest.approx(1.0), "the decay STARTS at 1.0, now"
    assert c.releases == 1


def test_one_dropped_frame_costs_about_0_008_and_not_0_2() -> None:
    """Rules 7's "single most transferable bug on the page". SEEN TO FAIL.

    A 25 Hz attention loop dropping ONE frame is 0.04 s of a 5 s window. Under
    the decay that is 0.008 of weight and invisible; under the step-down the
    docstring in the source still advertises it was 0.2 in one tick, which is
    visible and was seen as the head "ping-ponging between current and last
    positions".
    """
    state, c = consumer()
    feed(state, c, target_frame(ttl_ms=0, ts_ms=0))
    c.tick(at(0))
    c.tick(at(40))  # one dropped frame at 25 Hz
    after_one = c.get_attention_target().weight
    assert 1.0 - after_one == pytest.approx(0.008, abs=1e-6)

    class StepDownConsumer(gz.GazeConsumer):
        """The removed design: a fixed 0.8 the moment the face is lost.

        This is what the source's own `AttentionTarget` docstring still
        advertises. It is written out here so the correction toward the
        docstring is red rather than plausible.
        """

        def _waiting_target(self):
            got = super()._waiting_target()
            if got is None:
                return None
            return gz.AttentionTarget(
                head_xyzrpy=got.head_xyzrpy, body_yaw=got.body_yaw,
                weight=0.8, source=got.source, head_gain=got.head_gain,
            )

    state2, _ = consumer()
    stepped = StepDownConsumer(state2)
    assert bf.apply(state2, target_frame(ttl_ms=0, ts_ms=0)) is True
    stepped.tick(at(0))
    stepped.tick(at(40))
    with pytest.raises(AssertionError):
        assert 1.0 - stepped.get_attention_target().weight == pytest.approx(
            0.008, abs=1e-6
        )
    assert 1.0 - stepped.get_attention_target().weight == pytest.approx(0.2)


def test_the_decay_is_linear_over_the_face_lost_delay_and_then_calm_holds() -> None:
    state, c = consumer()
    feed(state, c, target_frame(ttl_ms=0, ts_ms=0))
    c.tick(at(0))
    for fraction in (0.25, 0.5, 0.75):
        c.tick(at(FACE_LOST_DELAY_S * 1000.0 * fraction))
        assert c.get_attention_target().weight == pytest.approx(
            waiting_weight(FACE_LOST_DELAY_S * fraction)
        )
    # CALM_HOLD: weight zero, the head drifts home on the rest spring, and the
    # target is still the last one -- no scanning for 30 s.
    c.tick(at((FACE_LOST_DELAY_S + 1.0) * 1000.0))
    calm = c.get_attention_target()
    assert calm.source == "waiting" and calm.weight == 0.0
    # Beyond WAITING + CALM_HOLD there is no opinion at all; idle is idle.py's.
    c.tick(at((FACE_LOST_DELAY_S + gz.CALM_HOLD_S + 1.0) * 1000.0))
    assert c.get_attention_target().source == "neutral"


def test_waiting_keeps_the_last_lock_s_edge_boost() -> None:
    """Rules 7: "matters when the face was lost while off-centre"."""
    state, c = consumer()
    corner = {"x": 0.0, "y": 0.0, "w": 0.02, "h": 0.02}
    # WINDOW 5: streamed at 25 Hz so the held boost is spendable; the rule
    # is re-evaluated on the way out, and at the old rate it withholds
    # nothing. `test_waiting_relaxes_the_rule_as_its_own_weight_decays`
    # covers the low-rate half of the same path.
    last = stream(state, c, hz=ATTENTION_TICK_HZ, n=6, ttl_ms=0, image=corner)
    c.tick(at(last))
    c.tick(at(last + 100))
    got = c.get_attention_target()
    assert got.source == "waiting"
    assert got.head_gain == pytest.approx(gz.edge_gain_from_image(corner))
    assert got.head_gain > 1.0


# ==========================================================================
# 4.10.3 the hold: the four load-bearing properties
# ==========================================================================

def test_property_1_a_hold_suppresses_the_bodys_local_tracker() -> None:
    """Nothing else in the protocol does, and `rest` explicitly does not."""
    tracker = FakeTracker()
    state, c = consumer(local_tracker=tracker)
    assert c.local_tracker_suppressed() is False

    # `rest` at full depth: NOT a suppression of the tracker (4.8).
    assert bf.apply(state, {"type": "rest", "ts": at(0), "depth": 1.0,
                            "resting": True, "reason": "night"}) is True
    assert c.local_tracker_suppressed() is False
    assert state.local_tracker_suppressed is False

    feed(state, c, hold_frame())
    c.tick(at(0))
    assert c.local_tracker_suppressed() is True
    assert state.local_tracker_suppressed is True
    assert c.get_attention_target().source == "hold"


def test_property_2_a_hold_suppresses_the_tracker_EVEN_IN_FALLBACK_MODE() -> None:
    """6.3's fallback ignores gaze TARGETS. It does not ignore a hold.

    SEEN TO FAIL: `FallbackFirstConsumer` is the obvious reading -- "fallback
    means the local tracker wins" -- written out and run. The head goes to the
    tracker's 80 degrees instead of holding, which is the recording task 31
    C.3 could not make.
    """
    tracker = FakeTracker()
    state, c = consumer(local_tracker=tracker, fallback=True)

    # With no hold, fallback does what it says: the local tracker wins.
    feed(state, c, target_frame(yaw=-12.4))
    c.tick(at(0))
    assert c.get_attention_target().source == "local"

    feed(state, c, hold_frame(yaw=0.0, pitch=0.0))
    c.tick(at(0))
    held = c.get_attention_target()
    assert held.source == "hold"
    assert held.head_xyzrpy[5] == pytest.approx(0.0)

    class FallbackFirstConsumer(gz.GazeConsumer):
        def get_attention_target(self):
            if self.fallback and self._tracker is not None:
                local = self._tracker.get_attention_target()
                if local is not None:
                    return local
            return super().get_attention_target()

    state2 = bf.BodyState()
    wrong = FallbackFirstConsumer(state2, local_tracker=tracker, fallback=True)
    assert bf.apply(state2, hold_frame()) is True
    wrong.tick(at(0))
    with pytest.raises(AssertionError):
        assert wrong.get_attention_target().source == "hold"
    assert wrong.get_attention_target().source == "local"
    assert wrong.get_attention_target().head_xyzrpy[5] == pytest.approx(
        math.radians(80.0)
    ), "the head panned across the room during the take -- task 31 C.3"


def test_property_3_the_hold_ttl_is_a_deadline_not_a_staleness_horizon() -> None:
    """Same field, same release rule, different quantity.

    A 120 s hold and a 400 ms target are driven through the SAME consumer over
    the same silent 119 s: the hold is still in force and the target is long
    gone. A consumer that applied a staleness policy to `ttl_ms` would have
    dropped the hold with the target.
    """
    state, c = consumer()
    feed(state, c, target_frame(ttl_ms=400, ts_ms=0))
    feed(state, c, hold_frame(ttl_ms=120_000, ts_ms=0))
    c.tick(at(119_000))
    assert state.target is None, "400 ms measurement: long stale"
    assert state.hold is not None, "120 s order: still standing"
    assert c.get_attention_target().source == "hold"
    c.tick(at(120_000))
    assert state.hold is None


def test_property_4_a_hold_is_never_converge_state() -> None:
    """Invariant 10 and 2.1, read off the BRAIN's own constant.

    Not a string typed here: `brain.body.v2.CONVERGE_ORDER` is what the server
    actually pushes on connect, so this test fails if someone adds `gaze` to
    it -- which is the only way a hold could ever be replayed.
    """
    from brain.body import v2

    assert "gaze" not in v2.CONVERGE_ORDER
    assert v2.CONVERGE_ORDER == ("mood", "mute", "beeps", "rest")


def test_a_hold_ends_at_its_deadline_with_no_link_and_no_hook() -> None:
    """Invariant 17's floor. SEEN TO FAIL against a refreshed deadline.

    `on_link_down` is NEVER called here, and no frame arrives after the hold:
    this is a body whose brain vanished. The hold still ends, because the
    deadline is a pure function of the frame's own `ts`.
    """
    state, c = consumer()
    feed(state, c, hold_frame(ttl_ms=2_000, ts_ms=0))
    c.tick(at(1_999))
    assert state.hold is not None
    c.tick(at(2_000))
    assert state.hold is None
    assert c.get_attention_target().source == "neutral"

    class RefreshesTheDeadline(gz.GazeConsumer):
        """The head pinned after a LAN flap: the deadline restarted each tick.

        It reads as defensive -- "keep the hold alive while we are still
        ticking" -- and it makes `hold.ttl_ms` mean nothing at all.
        """

        def tick(self, now_iso: str) -> None:
            if self.state.hold is not None:
                self.state.hold.since = now_iso
            super().tick(now_iso)

    state2 = bf.BodyState()
    pinned = RefreshesTheDeadline(state2)
    assert bf.apply(state2, hold_frame(ttl_ms=2_000, ts_ms=0)) is True
    for ms in range(0, 600_000, 1_000):
        pinned.tick(at(ms))
    with pytest.raises(AssertionError):
        assert state2.hold is None
    assert state2.hold is not None, "ten minutes after a dead brain, still held"


def test_a_hold_ends_on_a_real_target() -> None:
    """4.10.3 release rule 2: the hold yields to a real target."""
    state, c = consumer()
    feed(state, c, hold_frame(ttl_ms=120_000, ts_ms=0))
    c.tick(at(0))
    assert c.get_attention_target().source == "hold"
    feed(state, c, target_frame(ts_ms=10))
    c.tick(at(10))
    assert state.hold is None
    assert c.local_tracker_suppressed() is False
    assert c.get_attention_target().source == "gaze"


def test_a_hold_ends_on_hold_null() -> None:
    state, c = consumer()
    feed(state, c, hold_frame(ttl_ms=120_000, ts_ms=0))
    c.tick(at(0))
    feed(state, c, hold_release(ts_ms=10))
    c.tick(at(10))
    assert state.hold is None and c.local_tracker_suppressed() is False
    assert c.holds == 1 and c.hold_releases == 1


def test_a_hold_ends_when_the_socket_dies() -> None:
    """D.2's fourth end condition, stricter than invariant 17's floor."""
    state, c = consumer()
    feed(state, c, hold_frame(ttl_ms=120_000, ts_ms=0))
    c.tick(at(0))
    c.on_link_down()
    assert state.hold is None
    assert c.local_tracker_suppressed() is False


def test_a_socket_death_does_not_drop_a_live_target() -> None:
    """A 250 ms reconnect must not read as the person leaving."""
    state, c = consumer()
    feed(state, c, target_frame(ttl_ms=400, ts_ms=0))
    c.tick(at(0))
    c.on_link_down()
    assert state.target is not None
    c.tick(at(100))
    assert c.get_attention_target().source == "gaze"


def test_a_session_reset_releases_a_held_gaze() -> None:
    """Contract 4.9, the motion half of it."""
    state, c = consumer()
    feed(state, c, hold_frame(ttl_ms=120_000, ts_ms=0))
    c.tick(at(0))
    c.on_session_reset()
    assert state.hold is None


def test_the_suppression_flag_and_the_hold_cannot_disagree() -> None:
    """One fact, two readers: `BodyState`'s field and the consumer's method."""
    state, c = consumer()
    steps = [
        hold_frame(ttl_ms=5_000, ts_ms=0),
        target_frame(ts_ms=10),
        hold_frame(ttl_ms=5_000, ts_ms=20),
        hold_release(ts_ms=30),
    ]
    for ms, frame in zip((0, 10, 20, 30), steps, strict=True):
        feed(state, c, frame)
        c.tick(at(ms))
        assert c.local_tracker_suppressed() == state.local_tracker_suppressed


# ==========================================================================
# 4.11 `look_at` -- D.4's decision
# ==========================================================================

def test_a_person_look_occupies_the_gaze_slot_so_perception_can_take_over() -> None:
    state, c = consumer()
    assert c.look_at(24.0, -3.0, kind="person", hold_ms=2500, now_iso=at(0)) is True
    c.tick(at(0))
    got = c.get_attention_target()
    assert got.source == "look"
    assert got.head_xyzrpy[5] == pytest.approx(
        to_channels(yaw_deg=24.0, pitch_deg=-3.0).yaw_rad * gz.TARGET_GAIN
    )

    # ONE gaze frame supersedes it, on the very next tick. No suppression to
    # wait out: that is the whole decision.
    feed(state, c, target_frame(yaw=-12.4, ts_ms=80))
    c.tick(at(80))
    assert c.get_attention_target().source == "gaze"


def test_a_person_look_lapses_at_its_hold_ms_if_perception_never_speaks() -> None:
    state, c = consumer()
    c.look_at(24.0, 0.0, kind="person", hold_ms=2500, now_iso=at(0))
    c.tick(at(2_499))
    assert c.get_attention_target().source == "look"
    c.tick(at(2_500))
    assert c.get_attention_target().source == "neutral"


def test_only_person_is_taken_by_the_gaze_slot() -> None:
    """Every other kind is `raw` and belongs to the open-loop turn."""
    state, c = consumer()
    for kind in ("object", "place", "raw", "unknown-to-this-body"):
        assert c.look_at(24.0, 0.0, kind=kind, hold_ms=2500, now_iso=at(0)) is False
    assert c.looks == 0


def test_the_open_loop_form_would_silence_the_mechanism_it_depends_on() -> None:
    """WHY the person branch does not use `look_yaw_with_hold`. The evidence.

    `DirectedTurnVoice.GAZE_SUPPRESSION` is `0.0` -- "gaze fully silenced
    during turn+hold" -- so a person look implemented the old app's way
    suppresses `AttentionVoice` for the whole turn-and-hold window, and
    perception's next `gaze` frame cannot take over. Three seconds, no lock,
    no re-acquire: results 36 G.5's open loop.

    This is driven through the real voice and the real suppression pass, not
    asserted about the constant.
    """
    assert DirectedTurnVoice.GAZE_SUPPRESSION == 0.0
    turn = DirectedTurnVoice(
        yaw=math.radians(24.0), turn_duration=0.5, hold_duration=2.5, t_start=0.0
    )
    suppression: dict[str, float] = {}
    turn.suppress(1.0, suppression)
    assert suppression["AttentionVoice"] == 0.0

    state, c = consumer()
    feed(state, c, target_frame(yaw=-12.4, ts_ms=0))
    c.tick(at(1_000))
    voice = AttentionVoice(camera_worker=c, emotion_state=None, channels=None)
    bus = ForceBus(N_CHANNELS)
    bus.reset()
    voice.contribute(1.0, 1.0 / 47.0, bus, suppression["AttentionVoice"])
    assert bus.weighted_target(CH_HEAD_YAW)[1] == 0.0, (
        "with the old app's turn in flight a fresh gaze target moves nothing"
    )


# ==========================================================================
# Housekeeping that closes whole classes of bug
# ==========================================================================

def test_every_source_the_consumer_can_emit_is_declared() -> None:
    """A branch that invents a source string nothing knows about.

    Every one of the six is REACHED, in the order the branches are written,
    and the set is compared with `gaze.SOURCES` -- one constant, read by the
    code and by this test, never two strings that have to agree.
    """
    tracker = FakeTracker()
    state, c = consumer(local_tracker=tracker, fallback=False)
    seen = set()

    seen.add(c.get_attention_target().source)                       # neutral
    feed(state, c, hold_frame())
    c.tick(at(0))
    seen.add(c.get_attention_target().source)                       # hold
    feed(state, c, hold_release(ts_ms=1))
    c.tick(at(1))
    feed(state, c, target_frame(ttl_ms=10_000, ts_ms=1))
    c.tick(at(1))
    c.fallback = True
    seen.add(c.get_attention_target().source)                       # local
    c.fallback = False
    seen.add(c.get_attention_target().source)                       # gaze
    feed(state, c, release_frame(ts_ms=2))
    c.tick(at(2))
    seen.add(c.get_attention_target().source)                       # waiting
    c.look_at(1.0, 1.0, kind="person", hold_ms=100, now_iso=at(3))
    c._released_at = None
    c.tick(at(3))
    seen.add(c.get_attention_target().source)                       # look

    assert seen == set(gz.SOURCES)


def test_the_body_spill_rule_is_the_joint_at_its_limit_rule() -> None:
    """Rules 7: nothing inside the threshold, then a fraction of the demand."""
    assert gz.body_spill_rad(math.radians(30.0)) == 0.0
    spill = gz.body_spill_rad(math.radians(70.0))
    assert 0.0 < spill < math.radians(70.0)
    assert gz.body_spill_rad(math.radians(-70.0)) == pytest.approx(-spill)
    far = gz.body_spill_rad(math.radians(120.0))
    assert far == pytest.approx(math.radians(120.0) * gz.SPILL_MAX_FRACTION)
    # And a centred target leaves the body alone: "no opinion", not zero.
    state, c = consumer()
    feed(state, c, target_frame(yaw=-12.4, ts_ms=0))
    c.tick(at(1_000))
    assert c.get_attention_target().body_yaw is None


def test_the_target_gain_is_applied_exactly_once() -> None:
    """The +-5-10 % lens margin must live on ONE side of the round trip."""
    state, c = consumer()
    feed(state, c, target_frame(yaw=10.0, pitch=0.0, ts_ms=0))
    c.tick(at(1_000))
    got = c.get_attention_target()
    assert got.head_xyzrpy[5] == pytest.approx(math.radians(10.0) * gz.TARGET_GAIN)
    assert got.head_xyzrpy[5] != pytest.approx(
        math.radians(10.0) * gz.TARGET_GAIN * gz.TARGET_GAIN
    )


def test_an_unparseable_timestamp_ends_a_hold_rather_than_wedging_it() -> None:
    """A hold that cannot be measured is a hold that cannot be ended."""
    state, c = consumer()
    feed(state, c, hold_frame(ttl_ms=120_000, ts_ms=0))
    state.hold.since = "not a timestamp"
    c.tick(at(0))
    assert state.hold is None


def test_a_gaze_frame_is_never_a_fault_and_never_a_reconnect() -> None:
    """4.10.5: "Nothing in the body ever waits on this frame."

    Nothing arrives for an hour: the target keeps its TTL, releases, decays,
    and the consumer reports no opinion. No exception, no counter of errors,
    nothing that a watchdog would act on.
    """
    state, c = consumer()
    feed(state, c, target_frame(ttl_ms=400, ts_ms=0))
    for ms in range(0, 3_600_000, 60_000):
        c.tick(at(ms))
    assert c.get_attention_target().weight == 0.0
    assert c.get_attention_target().source == "neutral"


# ==========================================================================
# WINDOW 5: the rate-aware edge boost
#
# `docs/results/38-thin-body-app-slice-2.md` F.11, F.12, F.13. The claim is
# that window 4's hunting is an edge boost tuned for a 25 Hz target loop
# running on a 7.3 Hz one. Nothing here can judge how it FEELS -- there is no
# motor on this box -- so what is asserted is the arithmetic, both directions
# of the rule, and that nothing else moved.
# ==========================================================================

def test_the_derivation_is_an_identity_not_a_story() -> None:
    """`omega(g_allowed) * T == 1` at the binding channel, by construction.

    The docstring's derivation is checked here rather than believed: the
    solve in `max_safe_edge_gain` is inverted through `head_spring_omega`,
    which is the integrator's own arithmetic (`integrator.py:128`, `:151`).
    If either drifts, this goes red.
    """
    channels = build_default_channels()
    # A period strictly between the two crossings, so the answer is inside
    # the open interval and neither clamp is what is being tested.
    period = 1.0 / 8.0
    allowed = gz.max_safe_edge_gain(period, weight=1.0, channels=channels)
    assert 1.0 < allowed < 1.0 + gz.EDGE_BOOST_MAX

    w_bus = AttentionVoice.BASE_WEIGHT * 1.0 * allowed
    omegas = {
        i: gz.head_spring_omega(w_bus, channels[i]) for i in gz.BOOSTED_CHANNELS
    }
    binding = max(omegas, key=lambda i: omegas[i])
    # The head ROTATION channels bind, not the translation ones: same mass
    # and rest weight, stiffness 36 against 16.
    assert binding in (CH_HEAD_PITCH, CH_HEAD_YAW)
    assert omegas[binding] * period == pytest.approx(1.0)
    # And every other boosted channel has slack at that gain.
    for i, w in omegas.items():
        assert w * period <= 1.0 + 1e-9, i


def test_the_two_crossings_are_the_springs_own_omega_in_hertz() -> None:
    """tau = 1/omega, so the rate the boost runs out at IS omega, read as Hz.

    No tuning constant: both numbers below are computed from `channels.py`
    and `AttentionVoice.BASE_WEIGHT` and are not typed into the source.
    """
    channels = build_default_channels()
    ch = channels[CH_HEAD_YAW]
    full = 1.0 + gz.EDGE_BOOST_MAX
    hz_any = gz.head_spring_omega(AttentionVoice.BASE_WEIGHT * 1.0, ch)
    hz_full = gz.head_spring_omega(AttentionVoice.BASE_WEIGHT * full, ch)
    assert hz_any == pytest.approx(7.4458, abs=1e-3)
    assert hz_full == pytest.approx(8.7772, abs=1e-3)
    assert hz_any < hz_full

    # Above the upper crossing: the whole boost, untouched.
    assert gz.max_safe_edge_gain(1.0 / hz_full, weight=1.0) == pytest.approx(full)
    assert gz.max_safe_edge_gain(1.0 / 25.0, weight=1.0) == pytest.approx(full)
    # Below the lower: nothing, and clamped at 1.0 rather than going under --
    # this change withholds the boost, it does not tune the base spring.
    assert gz.max_safe_edge_gain(1.0 / 7.30, weight=1.0) == 1.0
    assert gz.max_safe_edge_gain(1.0 / 5.531, weight=1.0) == 1.0
    assert gz.max_safe_edge_gain(1.0, weight=1.0) == 1.0
    # Between them: monotone, and strictly inside.
    mid = gz.max_safe_edge_gain(2.0 / (hz_any + hz_full), weight=1.0)
    assert 1.0 < mid < full
    assert gz.max_safe_edge_gain(1.0 / 8.5, weight=1.0) > mid


def test_at_the_old_apps_25_hz_the_boost_is_bit_for_bit_what_it_always_was() -> None:
    """The reachability assertion: rate-awareness, not a different gain.

    Fed at `ATTENTION_TICK_HZ` -- the rate the old app's local tracker fed
    `AttentionVoice` at -- the consumer emits EXACTLY `edge_gain_from_image`,
    compared with `==` and not `approx`, for a sweep from the dead zone out
    to the corner. If this ever drifts, the change stopped being about the
    rate.
    """
    for image in (
        {"x": 0.46, "y": 0.46, "w": 0.08, "h": 0.08},   # dead zone
        {"x": 0.20, "y": 0.46, "w": 0.06, "h": 0.06},   # on the smoothstep
        {"x": 0.05, "y": 0.30, "w": 0.04, "h": 0.04},
        {"x": 0.00, "y": 0.00, "w": 0.02, "h": 0.02},   # the corner, maxed
    ):
        state, c = consumer()
        last = stream(
            state, c, hz=ATTENTION_TICK_HZ, n=6, ttl_ms=10_000, image=image
        )
        c.tick(at(last + 1000))
        got = c.get_attention_target()
        assert got.source == "gaze"
        assert got.head_gain == gz.edge_gain_from_image(image), image
    # And the corner one really was boosted, so the sweep is not four 1.0s.
    assert gz.edge_gain_from_image(
        {"x": 0.0, "y": 0.0, "w": 0.02, "h": 0.02}
    ) == pytest.approx(1.0 + gz.EDGE_BOOST_MAX)


def test_at_window_4s_measured_7_30_hz_the_boost_is_withheld() -> None:
    """The other direction, at the rate Ryan actually judged (F.17).

    7.30 Hz sits about 2 % below the 7.446 Hz floor, so the prediction is
    that the boost is withdrawn essentially entirely at window 4's rate --
    which is what makes this falsifiable rather than a softening.
    """
    corner = {"x": 0.0, "y": 0.0, "w": 0.02, "h": 0.02}
    state, c = consumer()
    last = stream(state, c, hz=7.30, n=6, ttl_ms=10_000, image=corner)
    c.tick(at(last + 1000))
    got = c.get_attention_target()
    assert got.source == "gaze"
    assert got.head_gain == 1.0
    # The raw geometric gain is unchanged -- it is the SPENDING that is
    # withheld, so a rate that recovers gets the boost back without the
    # target having to move.
    assert gz.edge_gain_from_image(corner) > 1.0
    assert c.snapshot()["target_hz"] == pytest.approx(7.30, abs=0.01)
    assert c.snapshot()["edge_gain_ceiling"] == 1.0

    # Window 2's 5.531 Hz, the same answer with more margin.
    state2, c2 = consumer()
    last2 = stream(state2, c2, hz=5.531, n=6, ttl_ms=10_000, image=corner)
    c2.tick(at(last2 + 1000))
    assert c2.get_attention_target().head_gain == 1.0


def test_the_rule_is_seen_to_fail_in_BOTH_directions() -> None:
    """A check is seen to fail before it is trusted -- here, each way round.

    The two assertions above are run against the input that must fail them:
    the "boost applies" assertion against 7.30 Hz targets, and the "boost is
    withheld" assertion against 25 Hz targets. A rule that only ever
    withheld, or only ever boosted, would pass one of its own tests and this
    pair is what forbids both.
    """
    corner = {"x": 0.0, "y": 0.0, "w": 0.02, "h": 0.02}

    def gain_at(hz: float) -> float:
        state, c = consumer()
        last = stream(state, c, hz=hz, n=6, ttl_ms=10_000, image=corner)
        c.tick(at(last + 1000))
        return c.get_attention_target().head_gain

    def assert_boost_applies(hz: float) -> None:
        assert gain_at(hz) == gz.edge_gain_from_image(corner)

    def assert_boost_withheld(hz: float) -> None:
        assert gain_at(hz) == 1.0

    # Each passes on its own input ...
    assert_boost_applies(ATTENTION_TICK_HZ)
    assert_boost_withheld(7.30)
    # ... and each FAILS on the other's, which is the half that makes them
    # worth trusting.
    with pytest.raises(AssertionError):
        assert_boost_applies(7.30)
    with pytest.raises(AssertionError):
        assert_boost_withheld(ATTENTION_TICK_HZ)


def test_before_enough_samples_the_boost_is_withheld_and_not_assumed() -> None:
    """The unmeasured state is a real state and it resolves to NO boost.

    Boosting until proven unsafe is the direction that produced window 4's
    hunting; the cost of the other error is the un-boosted spring, which is
    what every target inside `EDGE_BOOST_R0` already gets.
    """
    corner = {"x": 0.0, "y": 0.0, "w": 0.02, "h": 0.02}
    state, c = consumer()
    assert c.target_period_s() is None
    assert c.snapshot()["target_hz"] is None

    step = 1000.0 / ATTENTION_TICK_HZ
    gains = []
    for i in range(gz.RATE_MIN_SAMPLES + 2):
        feed(state, c, target_frame(ts_ms=i * step, ttl_ms=10_000, image=corner))
        c.tick(at(i * step))
        gains.append(c.get_attention_target().head_gain)

    # One and two arrivals are zero and one interval: not enough for a
    # median, so no boost.
    assert gains[0] == 1.0 and gains[1] == 1.0
    assert c.snapshot()["target_period_samples"] == gz.RATE_MIN_SAMPLES + 1
    # The arrival that completes `RATE_MIN_SAMPLES` intervals is the first
    # one that can be boosted.
    assert gains[gz.RATE_MIN_SAMPLES] == pytest.approx(
        gz.edge_gain_from_image(corner)
    )
    # Seen to fail: the same assertion one arrival earlier.
    with pytest.raises(AssertionError):
        assert gains[gz.RATE_MIN_SAMPLES - 1] == pytest.approx(
            gz.edge_gain_from_image(corner)
        )


def test_the_rate_is_measured_in_band_and_is_a_median_not_a_mean() -> None:
    """One long gap must move the estimate without owning it.

    A dropped target or a LAN hiccup inside an otherwise 25 Hz stream would,
    under a mean, withdraw the boost for the next eight arrivals. Under a
    median it does not -- and a SUSTAINED slow rate still does, which is the
    half that keeps the median honest.
    """
    corner = {"x": 0.0, "y": 0.0, "w": 0.02, "h": 0.02}
    state, c = consumer()
    step = 1000.0 / ATTENTION_TICK_HZ
    # Seven arrivals at 25 Hz with one 2-second hole in the middle.
    marks = [0.0, step, 2 * step, 2 * step + 2000.0]
    marks += [marks[-1] + step * k for k in (1, 2, 3)]
    for ms in marks:
        feed(state, c, target_frame(ts_ms=ms, ttl_ms=10_000, image=corner))
        c.tick(at(ms))
    assert c.target_period_s() == pytest.approx(step / 1000.0)
    assert c.get_attention_target().head_gain == pytest.approx(
        gz.edge_gain_from_image(corner)
    )
    # The mean over those same six intervals is ~0.36 s -- 2.8 Hz -- and
    # would have withheld the boost. Stated as arithmetic, not as a second
    # implementation.
    assert sum(c._arrivals) / len(c._arrivals) > 0.3
    assert gz.max_safe_edge_gain(
        sum(c._arrivals) / len(c._arrivals), weight=1.0
    ) == 1.0

    # And a sustained slow rate does withdraw it.
    state2, c2 = consumer()
    last = stream(state2, c2, hz=5.0, n=8, ttl_ms=10_000, image=corner)
    c2.tick(at(last + 1000))
    assert c2.get_attention_target().head_gain == 1.0


def test_waiting_relaxes_the_rule_as_its_own_weight_decays() -> None:
    """The rule is on the spring that will exist, so it follows the weight.

    WAITING holds the last lock's raw edge boost (rules 7) while its own
    weight decays 1.0 -> 0.0. A lower weight is a lower omega is a longer
    tau, so the same held boost becomes admissible again at a rate that
    could not carry it at full weight. That falls out of the formula rather
    than being cased, and it is the reason the gain is rate-limited on the
    way OUT and not stored limited.
    """
    corner = {"x": 0.0, "y": 0.0, "w": 0.02, "h": 0.02}
    state, c = consumer()
    # 7.9 Hz: above the 7.446 floor at a decayed weight, below what the full
    # 1.40 boost needs (8.777) at full weight.
    last = stream(state, c, hz=7.9, n=6, ttl_ms=0, image=corner)
    early = c.get_attention_target()
    assert early.source == "waiting"
    c.tick(at(last + 0.6 * FACE_LOST_DELAY_S * 1000.0))
    late = c.get_attention_target()
    assert late.source == "waiting"
    assert late.weight < early.weight
    assert late.head_gain > early.head_gain
    assert late.head_gain <= gz.edge_gain_from_image(corner)
    # The raw held gain never changed; only what may be spent on it.
    assert c._last_head_gain == pytest.approx(gz.edge_gain_from_image(corner))


def test_the_rule_is_computed_against_exactly_the_channels_the_voice_boosts() -> None:
    """MADE IMPOSSIBLE, NOT NAMED: the boosted set is read out of `voices.py`.

    `AttentionVoice.contribute` multiplies `head_gain` into the pulls it
    passes `weight=head_weight`; body yaw rides the un-boosted `weight`. If
    a sixth channel joins that list, or one leaves, the rule below would
    quietly be computed against the wrong springs -- so the set is parsed
    out of the voice rather than typed twice.
    """
    import ast
    import inspect

    import body.motion.voices as voicesmod

    tree = ast.parse(inspect.getsource(voicesmod))
    fn = next(
        n for n in ast.walk(tree)
        if isinstance(n, ast.ClassDef) and n.name == "AttentionVoice"
        for n in ast.walk(n)
        if isinstance(n, ast.FunctionDef) and n.name == "contribute"
    )
    boosted, unboosted = [], []
    for node in ast.walk(fn):
        if not (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "pull"):
            continue
        weight = next(
            (kw.value for kw in node.keywords if kw.arg == "weight"), None
        )
        channel = node.args[0] if node.args else None
        if not (isinstance(weight, ast.Name) and isinstance(channel, ast.Name)):
            continue
        (boosted if weight.id == "head_weight" else unboosted).append(channel.id)

    names = {
        "CH_HEAD_TX": CH_HEAD_TX, "CH_HEAD_TY": CH_HEAD_TY,
        "CH_HEAD_TZ": CH_HEAD_TZ, "CH_HEAD_PITCH": CH_HEAD_PITCH,
        "CH_HEAD_YAW": CH_HEAD_YAW, "CH_BODY_YAW": CH_BODY_YAW,
    }
    assert {names[n] for n in boosted} == set(gz.BOOSTED_CHANNELS)
    assert CH_BODY_YAW not in set(gz.BOOSTED_CHANNELS)
    assert unboosted == ["CH_BODY_YAW"]

    # Seen to fail: the same walk over a voice that boosted body yaw too.
    bad = ast.parse(
        "class AttentionVoice:\n"
        "    def contribute(self):\n"
        "        bus.pull(CH_HEAD_YAW, target=0.0, weight=head_weight)\n"
        "        bus.pull(CH_BODY_YAW, target=0.0, weight=head_weight)\n"
    )
    bad_boosted = [
        n.args[0].id for n in ast.walk(bad)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
        and n.func.attr == "pull"
        and any(kw.arg == "weight" and getattr(kw.value, "id", None) == "head_weight"
                for kw in n.keywords)
    ]
    with pytest.raises(AssertionError):
        assert {names[n] for n in bad_boosted} == set(gz.BOOSTED_CHANNELS)


def test_window_5_tuned_nothing_except_when_the_boost_may_be_spent() -> None:
    """The window's one change, guarded: every other constant is untouched.

    "Do not tune anything else while you are in there" -- a second
    simultaneous change would make window 5's confirmation read unreadable.
    These are the numbers window 4 ran with.
    """
    assert gz.TARGET_GAIN == 0.95
    assert (gz.EDGE_BOOST_MAX, gz.EDGE_BOOST_R0, gz.EDGE_BOOST_R1) == (0.40, 0.45, 0.95)
    assert gz.ACQUIRE_RAMP_S == 0.4
    assert gz.CALM_HOLD_S == 30.0
    assert FACE_LOST_DELAY_S == 5.0
    assert gz.HOLD_WEIGHT == 1.0
    assert (gz.SPILL_THRESHOLD_DEG, gz.SPILL_RANGE_DEG, gz.SPILL_MAX_FRACTION) == (
        40.0, 60.0, 0.5
    )
    assert AttentionVoice.BASE_WEIGHT == 1.5
    channels = build_default_channels()
    for i in (CH_HEAD_PITCH, CH_HEAD_YAW):
        assert (channels[i].mass_base, channels[i].stiffness_base,
                channels[i].rest_weight) == (1.0, 36.0, 0.04)
    for i in (CH_HEAD_TX, CH_HEAD_TY, CH_HEAD_TZ):
        assert (channels[i].mass_base, channels[i].stiffness_base,
                channels[i].rest_weight) == (1.0, 16.0, 0.04)
    # The curve itself is still rules 7's curve -- the geometry did not move.
    assert gz.edge_gain(0.0, 0.0) == 1.0
    assert gz.edge_gain(1.0, 0.0) == pytest.approx(1.0 + gz.EDGE_BOOST_MAX)
