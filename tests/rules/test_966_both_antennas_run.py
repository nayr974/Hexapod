"""Brief 966 (decision 413): both antennas run.

Ryan, 12-12: "both antennas should run". Decision 236 is ended: the new
antenna servos are fitted and answer with no faults.

What was true (0.8.23, brief 629b): with `BODY_RIGHT_ANTENNA` unset the body
released the right antenna's torque at start and after every daemon
reconnect, and held its target slot at `sdk.RIGHT_ANTENNA_HOLD_RAD`.

Now, with nothing set, the right antenna is driven like the left: no
`disable_motors` call is ever made, and the right slot of every target the
body sends carries the voices' own right-antenna target. `BODY_RIGHT_ANTENNA=0`
still takes it offline exactly as 629b did (`test_629b_*`).

Fake sinks only; the manager is ticked by hand and the sender's pending pose
drained inline, so no thread is raced.
"""

from __future__ import annotations

from body.motion import sdk as sdkmod
from body.motion.channels import CH_ANT_LEFT, CH_ANT_RIGHT
from body.shell import config as configmod

from tests.rules.test_629b_the_right_antenna_is_offline import (
    LEFT_MOVES_RAD,
    TICK_S,
    Sink,
    _behaviours,
    _drive,
    _shell,
    _spread,
)


def test_unset_means_the_right_antenna_is_online(tmp_path) -> None:
    absent = str(tmp_path / "absent.env")
    assert configmod.Config().right_antenna_enabled is True
    assert configmod.load({}, env_file=absent).right_antenna_enabled is True
    off = configmod.load({"BODY_RIGHT_ANTENNA": "0"}, env_file=absent)
    assert off.right_antenna_enabled is False


def test_with_nothing_set_both_antennas_take_targets_and_nothing_is_released(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setattr("body.motion.sdk.START_POSE_GOTO_S", 0.0)
    sink = Sink()
    app = _shell(sink, {}, tmp_path)
    app._assert_start_state()
    assert sink.releases() == [], "no torque release at start"
    assert app.start_pose["pose"]["right_antenna"] is None
    seam = app.motion_seam()["right_antenna"]
    assert seam["online"] is True and seam["hold_rad"] is None

    mgr = app.motion
    behaviours = _behaviours(mgr)
    for name in ("mood posture", "gesture excited", "gesture sad"):
        targets = behaviours[name]
        assert _spread(a[0] for a in targets) > LEFT_MOVES_RAD, name
        assert _spread(a[1] for a in targets) > LEFT_MOVES_RAD, (
            f"{name}: the right antenna was not driven with nothing set"
        )
        assert {a[1] for a in targets} != {sdkmod.RIGHT_ANTENNA_HOLD_RAD}

    # the right slot is the computed target, not the hold: what the voices
    # put in the right channel is what was sent
    t = 200.0
    mgr.queue_emotion("excited")
    for _ in range(40):
        mgr._tick(t, TICK_S)
        t += TICK_S
        pose, mgr._pending_pose = mgr._pending_pose, None
        if pose is None:
            continue
        _head, antennas, _yaw = pose
        assert antennas == (float(mgr._sent[CH_ANT_LEFT]), float(mgr._sent[CH_ANT_RIGHT]))
        mgr._send_pose(*pose)
        assert sink.targets[-1] == antennas

    # a reconnect releases nothing either
    sink.down = True
    t = _drive(mgr, 0.5, t)
    assert sink.refused > 0
    sink.down = False
    _drive(mgr, 0.5, t)
    assert sink.releases() == [], "online: a reconnect releases nothing"
    assert mgr.right_antenna_reissues == 0
