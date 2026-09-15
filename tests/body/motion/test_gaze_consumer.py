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
from body.motion.attention import FACE_LOST_DELAY_S, waiting_weight
from body.motion.bus import ForceBus
from body.motion.channels import (
    CH_BODY_YAW,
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
    feed(state, c, target_frame(
        yaw=-70.0, ttl_ms=10_000,
        image={"x": 0.0, "y": 0.0, "w": 0.02, "h": 0.02},
    ))
    c.tick(at(1000))  # past the acquire ramp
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
    feed(state, c, target_frame(ttl_ms=0, ts_ms=0, image=corner))
    c.tick(at(0))
    c.tick(at(100))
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
    # The push gained a fifth step on 2026-09-15 -- `volume`, contract 4.14 --
    # and the list is spelled out rather than length-checked so that the next
    # addition has to be typed here too, which is the whole point of reading
    # the brain's own constant.
    assert v2.CONVERGE_ORDER == ("mood", "mute", "beeps", "rest", "volume")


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
