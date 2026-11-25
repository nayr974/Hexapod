"""Task 38 D.6: `emotion` and `sfx` as frames, and the routing around them.

`sfx` PLAYS NOTHING IN THIS SLICE. The tests below are mostly about making
that fact loud, because "a frame accepted and dropped in silence" is this
project's recurring fault -- `pcm_sec` against `pcm_seconds`, the replay rules
reading a key nobody wrote, the camera faults reported as zero.
"""

from __future__ import annotations

import json
import pathlib

import pytest
from body.motion import consumer as cons
from body.motion import gaze as gz
from body.motion import idle
from body.motion.emotion import MAX_INTENSITY
from body.motion.emotion_specs import EMOTION_SPECS

from body import frames as bf

REPO = pathlib.Path(__file__).resolve().parents[3]
SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)
WIRE_TAGS = set(SCHEMA["$defs"]["mood_tag"]["enum"])

TS = "2026-09-14T12:00:00.000Z"


class FakeManager:
    """Records the manager calls, so "the right call with the right numbers"
    is an assertion about a call and not about a mood."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def queue_emotion(self, name, delta=0.8, *, facing=True):
        # `facing` MIRRORS the real `MovementManager.queue_emotion` (body
        # 0.8.10, brief 156(b)). A double that omits a keyword the writer
        # gained raises TypeError in tests the change never touched, and
        # patching the CALL SITE with a getattr would make every future
        # keyword read as absent in every double at once.
        self.calls.append(("queue_emotion", name, delta, facing))

    def queue_emotion_clear(self):
        self.calls.append(("queue_emotion_clear",))

    def set_mood(self, tag, intensity=0.0, *, valence=None, arousal=None):
        # `valence`/`arousal` MIRROR the real `MovementManager.set_mood`
        # (body 0.8.22, brief 629), for the reason `queue_emotion` gives.
        self.calls.append(("set_mood", tag, intensity, valence, arousal))

    def set_resting(self, depth, resting, event=None, reason=""):
        self.calls.append(("set_resting", depth, resting, event, reason))

    def look_yaw_with_hold(self, yaw_deg, turn=0.45, hold=2.0, pitch_deg=0.0):
        self.calls.append(("look_yaw_with_hold", yaw_deg, turn, hold, pitch_deg))


def rig(**kwargs):
    state = bf.BodyState()
    manager = FakeManager()
    gaze = gz.GazeConsumer(state)
    glances = idle.GlanceDriver(None)
    frames = cons.MotionFrames(
        manager=manager, gaze=gaze, glances=glances, **kwargs
    )
    return state, manager, gaze, glances, frames


def feed(state, frames, frame):
    """Through `frames.apply` first, exactly as the link does."""
    bf.apply(state, frame)
    return frames.handle(frame, beeps_enabled=state.beeps_enabled)


# ==========================================================================
# `emotion`
# ==========================================================================

def test_every_tag_the_wire_allows_has_a_spec_in_this_body() -> None:
    """The reader and the writer share one set, read from both ends.

    The wire's set comes out of the SCHEMA; the body's comes out of
    `EMOTION_SPECS`. If the two ever diverge, a tag the brain is entitled to
    send lands on a body that silently does nothing with it -- which is
    exactly what contract 4.12's "because that is the set the body's emotion
    specs are written against" is promising cannot happen.
    """
    assert cons.EMOTION_TAGS == frozenset(EMOTION_SPECS)
    assert set(cons.EMOTION_TAGS) == WIRE_TAGS
    assert len(WIRE_TAGS) == 11


def test_a_wire_intensity_of_one_reaches_the_voice_as_alpha_one() -> None:
    """The scale, which is silent at every value. SEEN TO FAIL below.

    Contract `intensity` is an alpha in `[0, 1]`. `EmotionState` stores a raw
    number with `MAX_INTENSITY = 1.5` and `alpha()` divides by it. Passing the
    wire number through unconverted expresses every emotion at two thirds of
    what the brain asked for.
    """
    assert cons.raw_intensity(alpha=1.0) == MAX_INTENSITY
    assert cons.raw_intensity(alpha=0.6) == pytest.approx(0.9)
    assert cons.raw_intensity(alpha=2.0) == MAX_INTENSITY, "clamped, not scaled past"
    assert cons.raw_intensity(alpha=-1.0) == 0.0

    state, manager, _, _, frames = rig()
    assert feed(state, frames, {
        "type": "emotion", "ts": TS, "tag": "curious",
        "intensity": 1.0, "run_id": None,
    }) is True
    assert manager.calls == [
        ("queue_emotion", "curious", MAX_INTENSITY, True)
    ]

    # The identity form: the wire number passed straight through.
    with pytest.raises(AssertionError):
        assert 1.0 == MAX_INTENSITY  # noqa: PLR0133
    from body.motion.emotion import EmotionState

    unconverted = EmotionState()
    unconverted.bump("curious", 1.0, t=0.0)
    assert unconverted.alpha("curious") == pytest.approx(0.667, abs=1e-3), (
        "a full-intensity emotion expressed at two thirds, silently"
    )
    converted = EmotionState()
    converted.bump("curious", cons.raw_intensity(alpha=1.0), t=0.0)
    assert converted.alpha("curious") == pytest.approx(1.0)


def test_the_intensity_cannot_be_passed_positionally() -> None:
    with pytest.raises(TypeError):
        cons.raw_intensity(1.0)  # type: ignore[misc]


def test_a_null_tag_returns_the_body_to_the_ambient_mood_pose() -> None:
    state, manager, _, _, frames = rig()
    assert feed(state, frames, {
        "type": "emotion", "ts": TS, "tag": None, "intensity": 0.0, "run_id": None,
    }) is True
    assert manager.calls == [("queue_emotion_clear",)]
    assert frames.emotion.cleared == 1
    assert frames.emotion.last_tag is None


def test_a_tag_with_no_spec_is_counted_and_never_silently_dropped() -> None:
    state, manager, _, _, frames = rig()
    assert feed(state, frames, {
        "type": "emotion", "ts": TS, "tag": "wistful",
        "intensity": 0.5, "run_id": None,
    }) is False
    assert manager.calls == []
    assert frames.emotion.unknown_tag == 1
    assert frames.snapshot()["emotion"]["unknown_tag"] == 1


# ==========================================================================
# `sfx`: accepted, and loudly not played
# ==========================================================================

def test_an_sfx_frame_is_accepted_counted_and_NOT_played() -> None:
    state, manager, _, _, frames = rig()
    assert feed(state, frames, {
        "type": "sfx", "ts": TS, "bank": "thinking", "cue": None,
        "run_id": "r3f9a1c2d4e5b", "stop": False,
    }) is True
    assert frames.sfx.accepted == 1
    assert frames.sfx.dropped_no_audio == 1
    assert frames.sfx.banks == {"thinking": 1}
    assert manager.calls == [], "no motion system call: sfx is not a movement"


def test_the_counter_separates_the_two_reasons_a_bank_did_not_play() -> None:
    """"The brain told me not to" and "I cannot" are different facts.

    Pooling them would make a body with beeps off indistinguishable from a
    body with no speaker, which is precisely the ambiguity a status counter
    exists to remove.
    """
    state, _, _, _, frames = rig()
    feed(state, frames, {"type": "sfx", "ts": TS, "bank": "thinking",
                         "cue": None, "run_id": None, "stop": False})
    bf.apply(state, {"type": "beeps", "ts": TS, "enabled": False})
    feed(state, frames, {"type": "sfx", "ts": TS, "bank": "thinking",
                         "cue": None, "run_id": None, "stop": False})
    assert frames.sfx.accepted == 2
    assert frames.sfx.dropped_no_audio == 1
    assert frames.sfx.gated_by_beeps == 1
    assert frames.sfx.accepted == (
        frames.sfx.dropped_no_audio + frames.sfx.gated_by_beeps
    ), "every accepted frame is accounted for by exactly one reason"


def test_the_reason_is_on_the_status_surface_in_words() -> None:
    """The whole requirement: it says so, rather than being silent."""
    state, _, _, _, frames = rig()
    feed(state, frames, {"type": "sfx", "ts": TS, "bank": "filler",
                         "cue": None, "run_id": None, "stop": False})
    detail = frames.snapshot()["sfx"]
    assert detail["reason"] == cons.SFX_UNPLAYED_REASON
    assert "not played" in detail["reason"]
    assert "slice 3" in detail["reason"]
    assert detail["dropped_no_audio"] == 1
    assert detail["banks"] == {"filler": 1}


def test_a_stop_is_counted_as_a_stop_and_not_as_a_play() -> None:
    state, _, _, _, frames = rig()
    feed(state, frames, {"type": "sfx", "ts": TS, "bank": "thinking",
                         "cue": None, "run_id": None, "stop": True})
    assert frames.sfx.stops == 1


def test_nothing_in_this_module_can_make_a_sound() -> None:
    """The honest negative, as a structural fact rather than a promise.

    There is no `play`, no bank table and no audio import anywhere in the
    module, so the counter cannot drift out of agreement with the behaviour by
    someone half-wiring a player.
    """
    import ast

    tree = ast.parse(
        pathlib.Path(cons.__file__).read_text(encoding="utf-8")
    )
    imported = {
        node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
    } | {
        alias.name
        for node in ast.walk(tree) if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert not any(
        name and any(a in name for a in ("audio", "alsa", "sounddevice", "wave"))
        for name in imported
    ), imported
    assert not hasattr(cons.MotionFrames, "play")


# ==========================================================================
# `look_at`: D.4's branch, at the router
# ==========================================================================

def test_a_person_look_never_reaches_the_turn_that_silences_gaze() -> None:
    state, manager, gaze, _, frames = rig()
    assert feed(state, frames, {
        "type": "look_at", "ts": TS, "yaw_deg": 24.0, "pitch_deg": -3.0,
        "kind": "person", "label": "ryan", "hold_ms": 2500,
    }) is True
    assert manager.calls == [], "no DirectedTurnVoice: it would silence gaze"
    assert frames.looks_as_target == 1 and frames.looks_open_loop == 0
    gaze.tick(TS)
    assert gaze.get_attention_target().source == "look"


@pytest.mark.parametrize("kind", ["object", "place", "raw"])
def test_every_other_kind_is_treated_as_raw(kind) -> None:
    """Contract 4.11: "A body that treats every `kind` as `raw` is conformant"."""
    state, manager, gaze, _, frames = rig()
    assert feed(state, frames, {
        "type": "look_at", "ts": TS, "yaw_deg": 24.0, "pitch_deg": -3.0,
        "kind": kind, "label": "shelf", "hold_ms": 2500,
    }) is True
    assert frames.looks_open_loop == 1 and frames.looks_as_target == 0
    call = manager.calls[-1]
    assert call[0] == "look_yaw_with_hold"
    assert call[1] == 24.0
    assert call[2] == cons.LOOK_TURN_DURATION_S
    assert call[3] == pytest.approx(2.5), "hold_ms, in seconds"
    # The pitch is INVERTED: the contract says positive up, and
    # `look_yaw_with_hold`'s own docstring says "NEGATIVE = head UP".
    assert call[4] == pytest.approx(3.0)


def test_a_look_at_with_no_hold_ms_uses_the_carried_default() -> None:
    state, manager, _, _, frames = rig()
    feed(state, frames, {
        "type": "look_at", "ts": TS, "yaw_deg": 10.0, "pitch_deg": 0.0,
        "kind": "raw", "label": None, "hold_ms": None,
    })
    assert manager.calls[-1][3] == cons.LOOK_HOLD_DURATION_S


# ==========================================================================
# `mood`, `rest`, `session_reset`
# ==========================================================================

def test_rest_reaches_both_halves_because_they_are_two_signals() -> None:
    """Rules 11: the continuous depth and the resting boolean are different."""
    state, manager, _, glances, frames = rig()
    assert feed(state, frames, {
        "type": "rest", "ts": TS, "depth": 0.6, "resting": True,
        "event": "stir", "reason": "night",
    }) is True
    assert manager.calls == [("set_resting", 0.6, True, "stir", "night")]
    assert glances.resting is True

    feed(state, frames, {"type": "rest", "ts": TS, "depth": 0.0,
                         "resting": False, "event": "wake", "reason": "name"})
    assert glances.resting is False


def test_a_malformed_rest_depth_fails_awake() -> None:
    """The body lifts rather than pinning asleep -- `frames.apply`'s rule."""
    state, manager, _, _, frames = rig()
    feed(state, frames, {"type": "rest", "ts": TS, "depth": "deep",
                         "resting": True, "reason": ""})
    assert manager.calls[-1][1] == 0.0


def test_mood_reaches_the_mood_voice() -> None:
    state, manager, _, _, frames = rig()
    assert feed(state, frames, {
        "type": "mood", "ts": TS, "dominant": "curious", "intensity": 0.4,
    }) is True
    assert manager.calls == [("set_mood", "curious", 0.4, None, None)]


def test_mood_carries_the_felt_valence_and_arousal_to_the_posture() -> None:
    """Body 0.8.22, brief 629: the frame's felt mood reaches the manager; a
    value that is not a finite number holds no posture."""
    state, manager, _, _, frames = rig()
    feed(state, frames, {"type": "mood", "ts": TS, "dominant": None,
                         "intensity": 0.0, "valence": -0.4, "arousal": 0.7})
    feed(state, frames, {"type": "mood", "ts": TS, "dominant": "sad",
                         "intensity": 0.5, "valence": "low", "arousal": True})
    assert manager.calls == [("set_mood", None, 0.0, -0.4, 0.7),
                             ("set_mood", "sad", 0.5, None, None)]


def test_a_session_reset_releases_the_hold_and_has_no_bank_to_stop() -> None:
    state, _, gaze, _, frames = rig()
    feed(state, frames, {"type": "gaze", "ts": TS,
                         "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0},
                         "ttl_ms": 120_000})
    gaze.tick(TS)
    assert state.hold is not None
    assert feed(state, frames, {"type": "session_reset", "ts": TS,
                                "reason": "daily"}) is True
    assert state.hold is None


def test_an_unknown_frame_is_not_this_modules_business() -> None:
    """Invariant 12, and the honest `False`: routed nowhere, no exception."""
    state, manager, _, _, frames = rig()
    assert feed(state, frames, {"type": "base_state", "ts": TS,
                                "moving": False, "heading_deg": None}) is False
    assert frames.handle({"type": "nonsense"}) is False
    assert frames.handle("not a frame") is False
    assert manager.calls == []


def test_a_gaze_frame_is_counted_here_and_applied_there() -> None:
    """One writer for the state; this module only counts."""
    state, _, gaze, _, frames = rig()
    feed(state, frames, {"type": "gaze", "ts": TS, "target": None})
    assert gaze.releases == 1
    assert frames.snapshot()["gaze"]["releases"] == 1


def test_the_snapshot_is_json_serialisable_because_status_serves_it() -> None:
    state, _, _, _, frames = rig()
    feed(state, frames, {"type": "sfx", "ts": TS, "bank": "thinking",
                         "cue": None, "run_id": None, "stop": False})
    json.dumps(frames.snapshot())
