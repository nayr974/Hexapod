"""Brief 629b: the right antenna is taken offline (decision 236).

Ryan: "the right antenna is not moving at all. Let's take it offline for now."
The daemon logs `Motor 'right_antenna' hardware errors: ['Overheating Error']`
about once a second.

What was true: every behaviour that moves the antennas -- 629's mood posture,
the gestures, the doze and wake, the start pose -- drove the right antenna as
well as the left, and nothing released its torque.

Brief 966 (decision 413, "both antennas should run") flipped the default to
ON (`test_966_both_antennas_run.py`); what follows is what
`BODY_RIGHT_ANTENNA=0` still gives:

  * its torque is released by the body's own code, for that motor alone
    (`ReachyMini.disable_motors(ids=["right_antenna"])`), at app start AFTER
    the start pose's `enable_motors()` and again whenever the motion sends
    come back after failing (a daemon reconnect);
  * the right slot of every target the body sends carries one held value
    that never changes -- the SDK takes both antennas or neither
    (`set_target`/`goto_target` refuse a 1-element `antennas`), so "never
    addressed" is "never given a new value" -- while the left moves;
  * nothing errors or logs a fault for the missing antenna;
  * `BODY_RIGHT_ANTENNA=1` (and, since 966, unset) drives it and releases
    nothing.

Fake sinks only; the manager is ticked by hand on its own timebase and the
sender's pending pose is drained inline, so no thread is raced.
"""

from __future__ import annotations

import logging

from body.motion import sdk as sdkmod
from body.motion.manager import MovementManager
from body.shell import config as configmod
from body.shell.app import BodyShell

TICK_S = 0.02
#: The left must visibly move in each behaviour (radians, peak to peak).
LEFT_MOVES_RAD = 0.03
RIGHT_MOTOR = "right_antenna"
#: Brief 966 (decision 413): unset is ON now; the offline behaviour below is
#: what the explicit off-switch still gives.
OFF = {"BODY_RIGHT_ANTENNA": "0"}


class Sink:
    """A `ReachyMini` stand-in recording every call that reaches a motor."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.targets: list[tuple[float, float]] = []
        #: While True every `set_target` raises as the SDK does with the
        #: daemon gone (`ws_client.send_command`).
        self.down = False
        self.refused = 0

    def set_automatic_body_yaw(self, enabled) -> None:
        self.calls.append(("set_automatic_body_yaw", enabled))

    def enable_motors(self, ids=None) -> None:
        self.calls.append(("enable_motors", ids))

    def disable_motors(self, ids=None) -> None:
        self.calls.append(("disable_motors", ids))

    def goto_target(self, *, head, antennas, duration, body_yaw) -> None:
        self.calls.append(("goto_target", list(antennas)))
        self.targets.append(tuple(float(a) for a in antennas))

    def set_target(self, *, head, antennas, body_yaw) -> None:
        if self.down:
            self.refused += 1
            raise ConnectionError("Lost connection with the server.")
        self.calls.append(("set_target",))
        self.targets.append(tuple(float(a) for a in antennas))

    def releases(self) -> list[tuple]:
        return [c for c in self.calls if c[0] == "disable_motors"]


def _shell(sink: Sink, environ: dict[str, str], tmp_path) -> BodyShell:
    """The shell as `main()` builds it: the config read through `load`, so the
    setting's default is the one the robot gets."""
    # BRIEF 894: these are the antennas-FITTED behaviours (decision 236), so
    # the body starts with them present; absent is `test_894_*`'s.
    environ = {"BODY_ANTENNAS_PRESENT": "1", **environ}
    cfg = configmod.load(environ, env_file=str(tmp_path / "absent.env"))
    cfg.brain_url = ""
    cfg.tick_s = 0.01
    return BodyShell(cfg, robot_sink=sink, install_logging=False)


def _drive(mgr: MovementManager, seconds: float, t: float = 0.0) -> float:
    """Tick the manager and send each committed pose inline."""
    end = t + seconds
    while t < end:
        mgr._tick(t, TICK_S)
        pose, mgr._pending_pose = mgr._pending_pose, None
        if pose is not None:
            mgr._send_pose(*pose)
        t += TICK_S
    return t


def _behaviours(mgr: MovementManager) -> dict[str, list[tuple[float, float]]]:
    """Each behaviour that addresses the antennas, and the targets it sent."""
    sink = mgr.current_robot
    out: dict[str, list[tuple[float, float]]] = {}
    t = _drive(mgr, 1.0)

    def run(name: str, act, seconds: float) -> None:
        nonlocal t
        before = len(sink.targets)
        act()
        t = _drive(mgr, seconds, t)
        out[name] = sink.targets[before:]

    run("mood posture", lambda: mgr.set_mood(None, 0.0, valence=0.9, arousal=0.8), 6.0)
    run("gesture excited", lambda: mgr.queue_emotion("excited"), 3.0)
    run("gesture sad", lambda: mgr.queue_emotion("sad"), 3.0)
    run("sleep pose", lambda: mgr.set_resting(1.0, True), 8.0)
    run("wake pose", lambda: mgr.set_resting(0.0, False, event="wake"), 6.0)
    return out


def _spread(values) -> float:
    values = list(values)
    return max(values) - min(values)


# ---------------------------------------------------------------------------


def test_the_setting_defaults_to_online_and_one_key_takes_it_offline(tmp_path) -> None:
    # brief 966, decision 413: the default flipped to ON
    absent = str(tmp_path / "absent.env")
    assert configmod.load({}, env_file=absent).right_antenna_enabled is True
    assert configmod.Config().right_antenna_enabled is True
    off = configmod.load(OFF, env_file=absent)
    assert off.right_antenna_enabled is False
    on = configmod.load({"BODY_RIGHT_ANTENNA": "1"}, env_file=absent)
    assert on.right_antenna_enabled is True
    # read through `pick`, so the robot's `.env` can set it (the daemon does
    # not pass the process environment)
    env = tmp_path / "robot.env"
    env.write_text("BODY_RIGHT_ANTENNA=0\n")
    assert configmod.load({}, env_file=str(env)).right_antenna_enabled is False


def test_no_behaviour_gives_the_right_antenna_a_new_target_and_the_left_moves(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setattr("body.motion.sdk.START_POSE_GOTO_S", 0.0)
    sink = Sink()
    app = _shell(sink, OFF, tmp_path)
    app._assert_start_state()
    start = [c for c in sink.calls if c[0] == "goto_target"]
    assert len(start) == 1
    held = start[0][1][1]
    for name, targets in _behaviours(app.motion).items():
        assert targets, f"{name}: nothing was sent"
        rights = {a[1] for a in targets}
        assert rights == {held}, f"{name} gave the right antenna {sorted(rights)[:4]}"
        assert _spread(a[0] for a in targets) > LEFT_MOVES_RAD, (
            f"{name}: the left antenna did not move"
        )
    assert held == sdkmod.RIGHT_ANTENNA_HOLD_RAD


def test_the_torque_is_released_for_the_right_antenna_alone_at_start(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setattr("body.motion.sdk.START_POSE_GOTO_S", 0.0)
    sink = Sink()
    app = _shell(sink, OFF, tmp_path)
    app._assert_start_state()
    names = [c[0] for c in sink.calls]
    assert sink.releases() == [("disable_motors", [RIGHT_MOTOR])]
    # after the global enable (which re-enables every motor) and before the
    # start pose's goto, and no torque call names any other motor
    assert names.index("enable_motors") < names.index("disable_motors") < names.index("goto_target")
    assert all(c[1] is None for c in sink.calls if c[0] == "enable_motors")
    record = app.start_pose["pose"]["right_antenna"]
    assert record["released"] is True and record["error"] is None
    seam = app.motion_seam()["right_antenna"]
    assert seam["online"] is False and seam["setting"] == "BODY_RIGHT_ANTENNA"


def test_the_release_is_reissued_after_the_daemon_comes_back(tmp_path) -> None:
    sink = Sink()
    app = _shell(sink, OFF, tmp_path)
    mgr = app.motion
    t = _drive(mgr, 0.5)
    assert sink.releases() == [], "a healthy send is not a reconnect"
    sink.down = True  # the daemon goes away ...
    t = _drive(mgr, 0.5, t)
    assert sink.refused > 0 and sink.releases() == []
    sink.down = False  # ... and comes back
    t = _drive(mgr, 0.5, t)
    assert sink.releases() == [("disable_motors", [RIGHT_MOTOR])]
    assert mgr.right_antenna_reissues == 1
    sink.down = True
    t = _drive(mgr, 0.5, t)
    sink.down = False
    _drive(mgr, 0.5, t)
    assert sink.releases() == [("disable_motors", [RIGHT_MOTOR])] * 2


class RefusingSink(Sink):
    """The daemon refuses the release (an overheated servo can answer every
    write with its alert bit set)."""

    def disable_motors(self, ids=None) -> None:
        self.calls.append(("disable_motors", ids))
        raise RuntimeError("Motor communication error! Check connections")


def test_nothing_is_logged_as_a_fault_for_the_missing_antenna(
    tmp_path, monkeypatch, caplog,
) -> None:
    monkeypatch.setattr("body.motion.sdk.START_POSE_GOTO_S", 0.0)
    sink = Sink()
    app = _shell(sink, OFF, tmp_path)
    with caplog.at_level(logging.DEBUG):
        app._assert_start_state()
        _behaviours(app.motion)
    assert app.start_pose["pose"]["right_antenna"]["released"] is True
    loud = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert loud == [], [r.getMessage() for r in loud]
    assert app.start_pose["pose"]["errors"] == []
    assert app.motion.health.fault_count == 0


def test_a_refused_release_is_a_status_field_and_the_body_carries_on(
    tmp_path, monkeypatch, caplog,
) -> None:
    monkeypatch.setattr("body.motion.sdk.START_POSE_GOTO_S", 0.0)
    sink = RefusingSink()
    app = _shell(sink, OFF, tmp_path)
    with caplog.at_level(logging.DEBUG):
        app._assert_start_state()
        behaviours = _behaviours(app.motion)
    record = app.start_pose["pose"]["right_antenna"]
    assert record["released"] is False and "RuntimeError" in record["error"]
    assert app.start_pose["pose"]["goto"] is True
    assert app.start_pose["pose"]["errors"] == []
    assert _spread(a[0] for a in behaviours["mood posture"]) > LEFT_MOVES_RAD
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


def test_with_the_setting_on_the_right_antenna_is_driven_again(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setattr("body.motion.sdk.START_POSE_GOTO_S", 0.0)
    sink = Sink()
    app = _shell(sink, {"BODY_RIGHT_ANTENNA": "1"}, tmp_path)
    app._assert_start_state()
    assert sink.releases() == [], "online: no torque is released"
    assert app.motion_seam()["right_antenna"]["online"] is True
    behaviours = _behaviours(app.motion)
    for name in ("mood posture", "gesture excited", "gesture sad"):
        assert _spread(a[1] for a in behaviours[name]) > LEFT_MOVES_RAD, (
            f"{name}: the right antenna was not driven with the setting on"
        )
    sink.down = True
    t = _drive(app.motion, 0.5, 100.0)
    assert sink.refused > 0
    sink.down = False
    _drive(app.motion, 0.5, t)
    assert sink.releases() == [], "online: a reconnect releases nothing"
