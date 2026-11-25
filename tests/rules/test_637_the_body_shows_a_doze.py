"""Brief 637 (2, 5): the body shows a doze, not the full sleep pose, and comes
up slowly when a trigger wakes it out of deep sleep. Body 0.8.26.

The frame's `sleep` (brain `RestScalar.sleep_depth`) tells the two apart. The
pose still goes through `RestingVoice` (a voice) and so through `SendLimiter`;
the doze pose is checked against the measured workspace. Driven on the voice's
own tick with fake time.
"""

from __future__ import annotations

from body.motion import workspace
from body.motion.channels import CH_ANT_LEFT, CH_HEAD_PITCH, CH_HEAD_TZ
from body.motion.config import MotionConfig
from body.motion.consumer import MotionFrames
from body.motion.voices import RestingVoice
from brain.turn import gates

DT = 0.02


class _Bus:
    def __init__(self) -> None:
        self.pulls: dict[str, tuple[float, float]] = {}

    def modulate(self, *a, **k) -> None:
        pass

    def pull(self, ch, *, target, weight) -> None:
        self.pulls[ch] = (target, weight)

    def impulse(self, *a, **k) -> None:
        pass


def _voice() -> RestingVoice:
    cfg = MotionConfig()
    return RestingVoice(enabled=True, pitch=cfg.rest_pitch_target, tz=cfg.rest_tz_target,
                        ant_droop=cfg.rest_ant_droop, ant_full=cfg.rest_ant_full,
                        ant_settle_s=cfg.rest_ant_settle_s)


def _run(voice: RestingVoice, t: float, seconds: float) -> tuple[float, _Bus]:
    bus = _Bus()
    end = t + seconds
    while t < end:
        t += DT
        bus = _Bus()
        voice.contribute(t, DT, bus, 1.0)
    return t, bus


def _settled(sleep: float | None) -> tuple[RestingVoice, float, _Bus]:
    voice = _voice()
    t = 0.0
    voice.set_resting(1.0, True, None, "", t, sleep=sleep)
    t, bus = _run(voice, t, 600.0)
    for _ in range(3):  # keepalives
        voice.set_resting(1.0, True, None, "", t, sleep=sleep)
        t, bus = _run(voice, t, 60.0)
    return voice, t, bus


def test_the_deep_line_is_the_brains():
    assert RestingVoice.DEEP_SLEEP_AT == gates.REST_DEEP_AT


def test_a_doze_shows_less_than_the_full_sleep_pose():
    _, _, doze = _settled(0.2)
    _, _, deep = _settled(0.8)
    _, _, legacy = _settled(None)
    for ch in (CH_HEAD_PITCH, CH_HEAD_TZ, CH_ANT_LEFT):
        assert abs(doze.pulls[ch][0]) < abs(deep.pulls[ch][0]), ch
        assert legacy.pulls[ch] == deep.pulls[ch], ch


def test_the_doze_pose_is_inside_the_workspace():
    from body.motion.manager import HEAD_PITCH_OFFSET_RAD

    cfg = MotionConfig()
    frac = RestingVoice.DOZE_POSE_FRAC
    tz, pitch = cfg.rest_tz_target * frac, cfg.rest_pitch_target * frac
    assert workspace.reachable(tz, 0.0, pitch + HEAD_PITCH_OFFSET_RAD, 0.0)


def test_a_trigger_out_of_deep_sleep_rouses_slowly_and_one_out_of_a_doze_does_not():
    def rouse_s(sleep: float, reason: str) -> float:
        voice, t, _ = _settled(sleep)
        voice.set_resting(0.0, False, "wake", reason, t, sleep=0.0)
        t0 = t
        while voice._depth > 0.0:
            t, _ = _run(voice, t, DT)
        return t - t0

    deep, doze = rouse_s(0.8, "voice"), rouse_s(0.2, "voice")
    assert deep >= RestingVoice.ROUSE_GROGGY_S * 0.9
    assert doze <= RestingVoice.ROUSE_FAST_S * 1.5
    assert rouse_s(0.8, "rested") <= RestingVoice.ROUSE_GENTLE_S * 1.5


def test_the_consumer_passes_sleep_to_the_manager():
    calls = []

    class _Mgr:
        def set_resting(self, depth, resting, event=None, reason="", sleep=None):
            calls.append((depth, resting, event, reason, sleep))

    consumer = MotionFrames(manager=_Mgr())
    consumer._on_rest({"type": "rest", "depth": 1.0, "resting": True, "event": None,
                       "reason": "", "sleep": 0.25})
    consumer._on_rest({"type": "rest", "depth": 1.0, "resting": True, "event": None,
                       "reason": ""})
    assert calls == [(1.0, True, None, "", 0.25), (1.0, True, None, "", None)]
