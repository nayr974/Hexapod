"""Brief 629 (2): the body holds a posture for the felt mood.

What was true: the mood frame was pushed at connect, and on change only under
`BRAIN_MOOD_ON_CHANGE` (off); `REACHYD_MOODPUSH` could turn even the connect
push off; and the body read the frame's tag and intensity only, ignoring its
valence and arousal, so the robot's pose did not follow the mood at all.

Now (decision 220, nothing lands switched off): the brain pushes the mood
frame on every change with no knob read, and the body HOLDS a posture that is
a function of the felt valence, arousal and the dominant tag's strength --
head height, pitch, a lean, the pace of idle motion and breathing -- under
every other voice (it is an offset of the equilibrium, not a pull competing
with the look). The posture reads WITHOUT the antennas (decision 226: the
right one is a hardware fault and is not driven harder by this), so the
measurement below reads the head channels only. Decision 185 still holds: the
held pitch stays inside its 3-degree band; the height and the lean carry what
reads across the room.

The frames go through the brain's own builder and the body's own `apply`,
`MotionFrames.handle` and `MovementManager` ticks on a fake clock. No
hardware, no model, no sleep but a loop turn.
"""

from __future__ import annotations

import asyncio
import inspect
import time
from dataclasses import dataclass, field
from typing import Any

import pytest
from body.motion import consumer as cons
from body.motion import voices
from body.motion.attention import AttentionTarget
from body.motion.channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_TX,
    CH_HEAD_TZ,
)
from body.motion.manager import MovementManager
from brain.body import mood_push, v2
from brain.body.hub import Hub
from brain.store import Store
from mind.common import write_state

from body import frames as bf
from brain import app as brain_app
from mind import mood

SESSION = "bench-629"
TICK_S = 0.02
HOLD_S = 30.0
LOOK_PITCH = 0.10
#: Decision 185's band: about 3 degrees.
BAND_RAD = 0.05
SOUR, BRIGHT = -0.4, 0.6


@dataclass
class FakeRobot:
    calls: list = field(default_factory=list)

    def set_target(self, head=None, antennas=None, body_yaw=None) -> None:
        self.calls.append(1)


class Camera:
    def get_attention_target(self) -> AttentionTarget:
        return AttentionTarget(head_xyzrpy=(0.0, 0.0, 0.0, 0.0, LOOK_PITCH, 0.2),
                               body_yaw=None, weight=1.0, source="face")


def _write(store: Any, valence: float, arousal: float = 0.45) -> None:
    now = time.time()
    state = mood.fresh_state(now, alone=False)
    state["valence"] = state["slow_valence"] = valence
    state["arousal"] = state["slow_arousal"] = arousal
    mood.derive(state, now)
    state["updated_at"] = now
    write_state(store, mood.STATE, state, writer=mood.WRITER)


def _pushed(tmp_path, valence: float, monkeypatch) -> dict:
    """The brain half: a mood row written, the frame the robot client gets,
    with both of the old off switches set to off in the environment."""
    monkeypatch.setenv("BRAIN_MOOD_ON_CHANGE", "0")
    monkeypatch.setenv("REACHYD_MOODPUSH", "0")

    async def go() -> list[dict]:
        with Store.open(tmp_path / f"bench-629-{valence}.db") as store:
            hub = Hub()
            client = hub.register(SESSION, "robot")
            _converge, pusher = mood_push.wire(store, hub, session_id=SESSION)
            pusher.attach(store, asyncio.get_running_loop())
            _write(store, valence)
            for _ in range(3):
                await asyncio.sleep(0)  # the hook's call_soon_threadsafe
            pusher.cancel()
            return [f for f in client.queue if f.get("type") == "mood"]

    frames = asyncio.run(go())
    assert len(frames) == 1, "a mood change did not reach the robot client"
    return frames[0]


def _held_pose(frame: dict) -> dict[int, float]:
    """The body half: the frame applied and handled as the link does, then
    the manager ticked until the posture has settled."""
    mgr = MovementManager(current_robot=FakeRobot())
    mgr.camera_worker = Camera()
    state = bf.BodyState()
    frames = cons.MotionFrames(manager=mgr)
    bf.apply(state, frame)
    assert frames.handle(frame) is True
    t = 0.0
    while t < HOLD_S:
        mgr._tick(t, TICK_S)
        t += TICK_S
    return {ch: mgr.channels[ch].p for ch in
            (CH_HEAD_TX, CH_HEAD_TZ, CH_HEAD_PITCH, CH_HEAD_ROLL, CH_ANT_LEFT, CH_ANT_RIGHT)}


def test_a_mood_change_reaches_the_body_without_the_env(tmp_path, monkeypatch) -> None:
    frame = _pushed(tmp_path, SOUR, monkeypatch)
    assert frame["valence"] == pytest.approx(SOUR, abs=1e-3)
    assert "arousal" in frame


def test_629r_the_pose_is_the_same_in_a_sour_and_a_bright_mood() -> None:
    """ADJUSTED BY BRIEF 629r (body 0.8.24). This was `test_the_pose_differs_
    between_a_sour_and_a_bright_mood` (head height, lean and pitch apart by
    more than 10 mm, 2 mm and 0.02 rad). The held posture is reverted
    (`voices.HOLD_MOOD_POSTURE` is False) after it took the robot to a stuck
    pose on body 0.8.23, so the same frames through the same path now hold the
    SAME pose; brief 629c brings the difference back with its fix. Decision
    185's band and the no-roll rule still hold."""
    sour = _held_pose(v2.build_mood(None, 0.0, SOUR, 0.45))
    bright = _held_pose(v2.build_mood(None, 0.0, BRIGHT, 0.45))
    for ch in sour:
        assert bright[ch] == pytest.approx(sour[ch], abs=1e-12), ch
    for pose in (sour, bright):
        assert abs(pose[CH_HEAD_PITCH] - LOOK_PITCH) < BAND_RAD
        assert abs(pose[CH_HEAD_ROLL]) < 1e-6


def test_the_posture_is_graded_strong_plain_mild_a_hint() -> None:
    mild = voices.mood_posture(mood.BASE_V + 0.1, 0.45, 0.0)
    strong = voices.mood_posture(-0.5, 0.15, 1.0)
    assert abs(mild["tz"]) < 0.003
    assert abs(strong["tz"]) >= 0.012
    assert abs(strong["tx"]) >= 0.010
    assert voices.mood_posture(mood.BASE_V, mood.CIRC_CENTER, 0.0)["tz"] == pytest.approx(0.0)


def test_the_right_antenna_is_not_driven_harder() -> None:
    for v, a, s in ((-0.5, 0.15, 1.0), (1.0, 0.9, 1.0), (0.1, 0.5, 0.3)):
        p = voices.mood_posture(v, a, s)
        assert abs(p["ant_right"]) <= abs(p["ant_left"]) + 1e-12


def test_the_neutral_constants_are_the_minds() -> None:
    assert voices.MoodVoice.NEUTRAL_VALENCE == mood.BASE_V
    assert voices.MoodVoice.NEUTRAL_AROUSAL == mood.CIRC_CENTER


def test_no_knob_is_read_for_the_mood_push() -> None:
    src = inspect.getsource(brain_app)
    assert "mood_push.wire(" in src
    assert "BRAIN_MOOD_ON_CHANGE" not in src
    assert "mood_on_change" not in src
    assert "mood_push_enabled_from" not in src
    pusher_src = inspect.getsource(mood_push)
    assert "os.environ" not in pusher_src and "getenv" not in pusher_src
