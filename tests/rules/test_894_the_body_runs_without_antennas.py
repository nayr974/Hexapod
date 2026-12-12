"""Brief 894: the body runs without its antennas, and a fault is not a flood.

Ryan will run the robot with both antennas out while they are replaced. What
was true on `6a51bd060`:

  * `MotionHealth.note_fault` logged one WARNING per failed send -- about 47
    a second against a daemon that refuses every `set_target`;
  * the body sent an antenna target with every pose, released the right
    antenna's torque at start and again at every daemon reconnect, and had no
    way to be told the antennas are gone.

Now:

  * every fault is COUNTED; the first is logged, the second says the rest are
    counted, and after that one line a minute carries the count. The minute is
    a rate on the log, read when a fault arrives -- no timer does work;
  * a console setting, `body.antennas_present` (knob default False), reaches
    the body as the v2 `antennas` frame (4.17, converge step 7) and the body's
    own `BODY_ANTENNAS_PRESENT` (default off) holds until it arrives. Absent:
    no torque release at start or at a reconnect, no antenna target in what
    expression sends, and the head exactly as it was. Present: today's
    behaviour, decision 236's right-antenna release included.

Fake sinks and a fake clock; the manager is ticked by hand and its pending
pose drained inline, so no thread is raced and nothing waits on the wall.
"""

from __future__ import annotations

import logging

from body.motion import health as healthmod
from body.motion import sdk as sdkmod
from body.motion.manager import MovementManager
from body.shell import config as configmod
from body.shell.app import BodyShell

from body import frames as bodyframes

TICK_S = 0.02
RIGHT_MOTOR = "right_antenna"
HEAD_CHANNELS = slice(0, 6)


class Clock:
    def __init__(self, now: float = 500.0) -> None:
        self.now = now

    def mono(self) -> float:
        return self.now


class Sink:
    """A `ReachyMini` stand-in recording every call that reaches a motor."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.sends: list[dict] = []
        self.down = False

    def set_automatic_body_yaw(self, enabled) -> None:
        self.calls.append(("set_automatic_body_yaw", enabled))

    def enable_motors(self, ids=None) -> None:
        self.calls.append(("enable_motors", ids))

    def disable_motors(self, ids=None) -> None:
        self.calls.append(("disable_motors", ids))

    def goto_target(self, *, head=None, antennas=None, duration=0.5, body_yaw=None) -> None:
        self.calls.append(("goto_target", None if antennas is None else list(antennas)))

    def set_target(self, *, head=None, antennas=None, body_yaw=None) -> None:
        if self.down:
            raise ConnectionError("Lost connection with the server.")
        self.sends.append({"head": head, "antennas": antennas, "body_yaw": body_yaw})

    def releases(self) -> list[tuple]:
        return [c for c in self.calls if c[0] == "disable_motors"]


def _shell(sink: Sink, environ: dict[str, str], tmp_path) -> BodyShell:
    cfg = configmod.load(environ, env_file=str(tmp_path / "absent.env"))
    cfg.brain_url = ""
    cfg.tick_s = 0.01
    return BodyShell(cfg, robot_sink=sink, install_logging=False)


def _express(mgr: MovementManager) -> list[list[float]]:
    """Every behaviour that moves the antennas; the head channels per tick."""
    heads: list[list[float]] = []
    t = 0.0

    def run(act, seconds: float) -> None:
        nonlocal t
        act()
        end = t + seconds
        while t < end:
            mgr._tick(t, TICK_S)
            heads.append([round(v, 12) for v in mgr._sent[HEAD_CHANNELS]])
            pose, mgr._pending_pose = mgr._pending_pose, None
            if pose is not None:
                mgr._send_pose(*pose)
            t += TICK_S

    run(lambda: None, 1.0)
    run(lambda: mgr.set_mood(None, 0.0, valence=0.9, arousal=0.8), 4.0)
    run(lambda: mgr.queue_emotion("excited"), 3.0)
    run(lambda: mgr.queue_emotion("sad"), 3.0)
    run(lambda: mgr.set_resting(1.0, True), 4.0)
    run(lambda: mgr.set_resting(0.0, False, event="wake"), 4.0)
    return heads


def _reconnect(mgr: MovementManager) -> None:
    sink = mgr.current_robot
    t = 100.0
    for down in (True, False):
        sink.down = down
        for _ in range(25):
            mgr._tick(t, TICK_S)
            pose, mgr._pending_pose = mgr._pending_pose, None
            if pose is not None:
                mgr._send_pose(*pose)
            t += TICK_S


# ---------------------------------------------------------------------------


def test_a_hundred_faults_in_a_second_log_two_lines_and_count_a_hundred(caplog) -> None:
    clock = Clock()
    health = healthmod.MotionHealth(clock)
    with caplog.at_level(logging.DEBUG, logger=healthmod.log.name):
        for i in range(100):
            health.note_fault("set_target", "ConnectionError: gone", at_mono_s=clock.now + i * 0.01)
    lines = [r for r in caplog.records if r.name == healthmod.log.name]
    assert health.fault_count == 100
    assert len(lines) == 2, [r.getMessage() for r in lines]
    assert all(r.levelno == logging.WARNING for r in lines)
    # the minute is a rate on the log: the next fault a minute on is one line
    # that carries the count, and nothing ran in between to produce it
    caplog.clear()
    with caplog.at_level(logging.DEBUG, logger=healthmod.log.name):
        health.note_fault("set_target", "ConnectionError: gone", at_mono_s=clock.now + 61.0)
        health.note_fault("set_target", "ConnectionError: gone", at_mono_s=clock.now + 61.5)
    lines = [r.getMessage() for r in caplog.records if r.name == healthmod.log.name]
    assert len(lines) == 1 and "101" in lines[0], lines
    assert health.fault_count == 102
    assert health.detail()["faults"] == 102


def test_with_the_setting_false_no_antenna_target_no_release_and_the_head_unchanged(
    tmp_path, monkeypatch,
) -> None:
    from brain.body import v2
    from brain.console import knobs as knobmod

    # the console setting, false at this landing, and the frame it rides
    spec = knobmod.CATALOGUE_BY_NAME["body.antennas_present"]
    assert spec.type == "bool" and spec.value is False
    assert v2.build_antennas(False)["present"] is False
    assert v2.CONVERGE_ORDER[-1] == "antennas"
    assert configmod.load({}, env_file=str(tmp_path / "absent.env")).antennas_present is False

    monkeypatch.setattr("body.motion.sdk.START_POSE_GOTO_S", 0.0)
    absent_sink, present_sink = Sink(), Sink()
    absent = _shell(absent_sink, {}, tmp_path)
    present = _shell(present_sink, {"BODY_ANTENNAS_PRESENT": "1"}, tmp_path)
    # the brain's word, as the frame path delivers it
    frame = v2.build_antennas(False)
    assert bodyframes.apply(absent.state, frame) is True
    absent._on_brain_frame(frame)

    absent._assert_start_state()
    assert absent_sink.releases() == [], "no torque release at start"
    assert [c for c in absent_sink.calls if c[0] == "goto_target"] == [("goto_target", None)]

    absent_heads = _express(absent.motion)
    present_heads = _express(present.motion)
    assert absent_sink.sends, "the head was still sent"
    assert all(s["antennas"] is None for s in absent_sink.sends)
    assert absent_heads == present_heads, "the head targets moved with the setting"
    assert any(s["antennas"] is not None for s in present_sink.sends)

    _reconnect(absent.motion)
    assert absent_sink.releases() == [], "no torque release at a reconnect"
    assert absent.motion.right_antenna_reissues == 0
    assert absent.motion_seam()["antennas"]["present"] is False


def test_with_the_setting_true_todays_behaviour_holds(tmp_path, monkeypatch) -> None:
    from brain.body import v2

    monkeypatch.setattr("body.motion.sdk.START_POSE_GOTO_S", 0.0)
    sink = Sink()
    # brief 966: decision 236's release is now only the explicit off-switch's
    app = _shell(sink, {"BODY_RIGHT_ANTENNA": "0"}, tmp_path)
    app._assert_start_state()
    assert sink.releases() == [], "the body starts with the antennas absent"

    frame = v2.build_antennas(True)
    assert bodyframes.apply(app.state, frame) is True
    app._on_brain_frame(frame)
    assert app.motion.antennas_present is True
    _express(app.motion)
    # decision 236: released for the right antenna alone, once, and every
    # target carries both antennas with the right one held
    assert sink.releases() == [("disable_motors", [RIGHT_MOTOR])]
    sent = [s["antennas"] for s in sink.sends]
    assert sent and all(a is not None and len(a) == 2 for a in sent)
    assert {a[1] for a in sent} == {sdkmod.RIGHT_ANTENNA_HOLD_RAD}
    assert max(a[0] for a in sent) - min(a[0] for a in sent) > 0.03
    _reconnect(app.motion)
    assert sink.releases() == [("disable_motors", [RIGHT_MOTOR])] * 2
    assert app.motion.right_antenna_reissues == 1
