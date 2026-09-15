"""Task 38 Part D: the neck, actually wired into the app.

THE FAULT THIS FILE EXISTS TO PREVENT is the third of the family CLAUDE.md
names: a writer publishing where nobody reads. Every module in `body/motion/`
can be perfect and the robot still not move, if the gaze consumer is not the
object `AttentionVoice` reads, if the link never hands a frame to the router,
or if nothing starts the tick. So each of those is asserted here against the
assembled `BodyShell`, not against the parts.
"""

from __future__ import annotations

import json
import logging
import signal

import pytest
from body.motion import head as headmod
from body.motion import sdk as sdkmod
from body.motion.gaze import GazeConsumer
from body.shell import config as configmod
from body.shell import wsclient
from body.shell.app import BodyShell

from body import frames as protocol
from body import main as mainmod

TS = "2026-09-14T13:00:00.000Z"


class Sink:
    """The injected SDK seam. `ReachyMini` satisfies the same shape."""

    def __init__(self) -> None:
        self.sends = 0

    def set_target(self, *, head, antennas, body_yaw) -> None:
        self.sends += 1


def shell(*, motion=True, sink=None, factory=None, seam_error=None,
          **cfg_kwargs) -> BodyShell:
    cfg = configmod.Config(
        brain_url="", motion_enabled=motion, tick_s=0.01, **cfg_kwargs
    )
    return BodyShell(
        cfg,
        robot_sink=sink,
        head_pose_factory=factory,
        motion_seam_error=seam_error,
        install_logging=False,
    )


# ==========================================================================
# Off by default, and honest about it
# ==========================================================================

def test_motion_is_off_by_default_and_the_status_says_unknown() -> None:
    """A body that has not looked reports `unknown`, never `ok`."""
    app = shell(motion=False)
    assert app.motion is None and app.gaze is None and app.pose_out is None
    health = app.health()
    assert health["motion"] == "unknown"
    assert "motion_detail" not in health, "absent, not an empty object of zeros"
    assert configmod.Config().motion_enabled is False


def test_the_switch_is_read_through_pick_so_the_robots_env_can_set_it() -> None:
    """Window 1's lost hour: `BODY_CAMERA` was read from `os.environ` only,
    "which the daemon does not pass" (results 38 C.3). Same mistake, same fix,
    and this is the test that says the fix was actually applied to this key."""
    cfg = configmod.load({}, env_file="/nonexistent")
    assert cfg.motion_enabled is False
    cfg = configmod.load({"BODY_MOTION": "1"}, env_file="/nonexistent")
    assert cfg.motion_enabled is True


def test_the_switch_without_a_sink_starts_nothing_and_says_why(caplog) -> None:
    """A tick over no robot is the exact fault `motion_detail` exists for.

    There is no `reachy_mini` on this box and there never will be, so
    `BODY_MOTION=1` with no injected sink is a configuration error. It must
    not start a 47 Hz loop that reports a healthy send rate over nothing --
    which is window 1's shape, and rules 19.6 item 2's.
    """
    with caplog.at_level(logging.ERROR):
        app = shell(motion=True, sink=None)
    assert app.motion is None
    assert app.health()["motion"] == "unknown"
    assert any("BODY_MOTION" in r.getMessage() for r in caplog.records)


# ==========================================================================
# The seam, the router, and the tick
# ==========================================================================

def test_the_gaze_consumer_IS_the_seam_the_attention_voice_reads() -> None:
    """`AttentionVoice.contribute` calls `camera_worker.get_attention_target()`.

    If that slot holds anything else, every `gaze` frame the brain sends is
    applied to a `BodyState` nothing reads, and the head does not move -- with
    a healthy tick, a healthy send rate and a full status page.
    """
    app = shell(sink=Sink())
    assert isinstance(app.gaze, GazeConsumer)
    assert app.motion.camera_worker is app.gaze
    # And the voice picks it up on the tick, which is where the re-bind is.
    app.motion._tick(0.0, 1.0 / 47.0)
    assert app.motion._gaze_voice.camera_worker is app.gaze


def test_the_gaze_consumer_and_the_link_share_ONE_body_state() -> None:
    """Two `BodyState`s would be two answers to "is there a hold"."""
    app = shell(sink=Sink())
    assert app.gaze.state is app.state
    assert app.link.state is app.state


def test_an_inbound_frame_reaches_the_motion_router_through_the_link() -> None:
    """Driven through the real receive loop, not by calling the hook."""
    app = shell(sink=Sink())
    script = [
        json.dumps({"type": "gaze", "ts": TS, "target": None}),
        json.dumps({"type": "sfx", "ts": TS, "bank": "thinking", "cue": None,
                    "run_id": None, "stop": False}),
        json.dumps({"type": "emotion", "ts": TS, "tag": "curious",
                    "intensity": 0.6, "run_id": None}),
        wsclient.WebSocketClosed(1000, "bye"),
    ]

    class FakeSocket:
        def __init__(self): self.sent = []
        def recv(self):
            item = script.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        def send_text(self, text): self.sent.append(text)
        def close(self, code=1000): pass

    app.link.cfg.brain_url = "ws://127.0.0.1:1/robot"
    app.link._connect = lambda url, headers=None, timeout=None: FakeSocket()
    app.link._session()

    assert app.gaze.releases == 1, "the gaze frame reached the gaze consumer"
    assert app.motion_frames.sfx.accepted == 1
    assert app.motion_frames.emotion.applied == 1


def test_a_consumer_that_raises_costs_one_frame_and_not_the_socket() -> None:
    """A reconnect loop is a far worse failure than a dropped `gaze`."""
    app = shell(sink=Sink())
    seen = []

    def explode(frame):
        seen.append(frame)
        raise RuntimeError("the router is broken")

    app.link._on_frame = explode
    script = [
        json.dumps({"type": "gaze", "ts": TS, "target": None}),
        json.dumps({"type": "mute", "ts": TS, "muted": True}),
        wsclient.WebSocketClosed(1000, "bye"),
    ]

    class FakeSocket:
        def recv(self):
            item = script.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        def send_text(self, text): pass
        def close(self, code=1000): pass

    app.link.cfg.brain_url = "ws://127.0.0.1:1/robot"
    app.link._connect = lambda url, headers=None, timeout=None: FakeSocket()
    app.link._session()
    assert len(seen) == 2, "the loop kept reading after the first raise"
    assert app.state.muted is True, "and `frames.apply` still ran on both"


def test_the_socket_dying_ends_a_hold_through_the_apps_own_hook() -> None:
    """Contract 4.10.3's fourth end condition, at the assembly."""
    app = shell(sink=Sink())
    protocol.apply(app.state, {
        "type": "gaze", "ts": TS,
        "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0}, "ttl_ms": 120_000,
    })
    assert app.state.hold is not None
    app._on_link_down()
    assert app.state.hold is None
    assert app.state.local_tracker_suppressed is False


def test_the_pose_reporter_sends_through_the_link_and_ticks_the_gaze() -> None:
    """One 47 Hz instrument thread does both, and both are observable."""
    app = shell(sink=Sink())
    sent: list[dict] = []
    app.pose_out._send = lambda frame: (sent.append(frame), True)[1]
    app.motion._tick(0.0, 1.0 / 47.0)
    frame = app.pose_out.poll(0.0)
    assert frame is not None and frame["type"] == "pose"
    assert sent and sent[0] is frame
    # The gaze consumer's deadlines were evaluated on the same pass.
    assert app.gaze._now_iso is not None


def test_the_local_status_surface_carries_the_sfx_counter() -> None:
    """D.6's requirement: it SAYS the bank was not played, on `/status`.

    The counter is deliberately not on the wire -- adding a field to a frozen
    frame for a slice-2 placeholder is the wrong price -- so this is the
    surface that has to carry it, and it is the one read from gx10-1 without
    ssh.
    """
    app = shell(sink=Sink())
    app._on_brain_frame({"type": "sfx", "ts": TS, "bank": "thinking",
                         "cue": None, "run_id": None, "stop": False})
    snapshot = app.snapshot()
    assert snapshot["motion"]["sfx"]["accepted"] == 1
    assert snapshot["motion"]["sfx"]["dropped_no_audio"] == 1
    assert "not played" in snapshot["motion"]["sfx"]["reason"]
    json.dumps(snapshot), "the local surface serves this as JSON"


def test_the_snapshot_has_no_motion_sections_when_motion_is_off() -> None:
    app = shell(motion=False)
    snapshot = app.snapshot()
    assert snapshot["motion"] is None
    assert snapshot["pose_out"] is None


@pytest.mark.parametrize("attribute", ["motion", "gaze", "motion_frames", "pose_out"])
def test_nothing_motion_shaped_exists_with_the_switch_off(attribute) -> None:
    assert getattr(shell(motion=False), attribute) is None


# ==========================================================================
# main() is the caller the docstrings named and did not have (2026-09-15)
# ==========================================================================

class _StubShell:
    """Records what `main()` hands `BodyShell`, and does nothing else."""

    built: list[dict] = []

    def __init__(self, cfg, **kwargs) -> None:
        self.cfg = cfg
        _StubShell.built.append(dict(kwargs))
        self.started = False

    def start(self) -> None:
        self.started = True

    def wait(self) -> None:
        pass

    def stop(self) -> None:
        pass


@pytest.fixture
def stub_shell(monkeypatch):
    """`main()` installs process-wide SIGINT/SIGTERM handlers that call
    `shell.stop()`. Left in place they would outlive the test and point
    pytest's own Ctrl-C at a stub, so they are restored here."""
    _StubShell.built = []
    monkeypatch.setattr(mainmod, "BodyShell", _StubShell)
    saved = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    yield _StubShell
    for sig, handler in saved.items():
        signal.signal(sig, handler)


def _cfg(monkeypatch, **kwargs) -> None:
    monkeypatch.setattr(
        mainmod.configmod, "load", lambda: configmod.Config(brain_url="", **kwargs)
    )


def test_main_does_not_touch_the_sdk_when_motion_is_off(stub_shell, monkeypatch) -> None:
    """Off is off: nothing is imported, nothing is constructed, no robot."""
    _cfg(monkeypatch, motion_enabled=False)

    def must_not_be_called():
        raise AssertionError("the SDK was reached with BODY_MOTION off")

    monkeypatch.setattr(mainmod.sdkmod, "build_motion_seam", must_not_be_called)
    assert mainmod.main([]) == 0
    assert mainmod.sdkmod is sdkmod, "main() loads the seam from this module"
    assert stub_shell.built[0]["robot_sink"] is None
    assert stub_shell.built[0]["head_pose_factory"] is None


def test_main_builds_the_seam_and_passes_BOTH_halves_when_motion_is_on(
    stub_shell, monkeypatch
) -> None:
    """THE BLOCKER, asserted at the only place it could have been caught.

    Before this, `main()` did `BodyShell(cfg, version=...)` -- no sink, no
    factory -- so `BODY_MOTION=1` on the robot started no motion system at
    all and spent the window on one ERROR line.
    """
    _cfg(monkeypatch, motion_enabled=True)
    robot, factory = Sink(), (lambda **kw: None)
    monkeypatch.setattr(mainmod.sdkmod, "build_motion_seam", lambda: (robot, factory))
    assert mainmod.main([]) == 0
    built = stub_shell.built[0]
    assert built["robot_sink"] is robot, "the sink reaches the shell"
    assert built["head_pose_factory"] is factory, "and so does the pose factory"
    assert built["motion_seam_error"] is None


def test_main_starts_the_shell_anyway_when_the_seam_cannot_be_built(
    stub_shell, monkeypatch, caplog
) -> None:
    """An app that exits is not restarted (results 37 B.1.5/B.1.7), and
    exiting would take `/status` and the way back with it. So: loud, total,
    and still serving."""
    _cfg(monkeypatch, motion_enabled=True)

    def explode():
        raise sdkmod.SdkUnavailable("reachy_mini is not importable: no module")

    monkeypatch.setattr(mainmod.sdkmod, "build_motion_seam", explode)
    with caplog.at_level(logging.ERROR):
        assert mainmod.main([]) == 0, "not an exit"
    built = stub_shell.built[0]
    assert built["robot_sink"] is None and built["head_pose_factory"] is None
    assert "no module" in built["motion_seam_error"]
    assert any("HEAD WILL NOT MOVE" in r.getMessage() for r in caplog.records)


def test_main_lets_anything_that_is_not_an_sdk_failure_escape(
    stub_shell, monkeypatch
) -> None:
    """`main()` catches exactly `SdkUnavailable`. A bug in the seam builder
    must not be swallowed into "the robot is not there"."""
    _cfg(monkeypatch, motion_enabled=True)

    def bug():
        raise KeyError("a bug, not a missing robot")

    monkeypatch.setattr(mainmod.sdkmod, "build_motion_seam", bug)
    with pytest.raises(KeyError):
        mainmod.main([])


# ==========================================================================
# /status says WHICH pose factory ran
# ==========================================================================

def test_the_status_says_the_stdlib_standin_ran_when_that_is_what_ran() -> None:
    """The off-robot default, named as the untested thing it is."""
    app = shell(sink=Sink())
    seam = app.snapshot()["motion_seam"]
    assert seam["enabled"] is True and seam["started"] is True
    assert seam["error"] is None
    assert seam["head_pose_factory"] == "body.motion.head.create_head_pose"
    assert seam["head_pose_factory_is_the_stdlib_standin"] is True
    assert seam["robot_sink"].endswith("Sink")
    json.dumps(seam), "the local surface serves this as JSON"


def test_the_status_says_the_injected_factory_ran_when_that_is_what_ran() -> None:
    """On the robot this reads `reachy_mini.utils.create_head_pose`, which is
    how a window tells which kinematics drove the head."""
    def sdk_create_head_pose(*, x, y, z, roll, pitch, yaw, degrees, mm):
        return headmod.create_head_pose(
            x=x, y=y, z=z, roll=roll, pitch=pitch, yaw=yaw, degrees=degrees, mm=mm
        )

    app = shell(sink=Sink(), factory=sdk_create_head_pose)
    seam = app.snapshot()["motion_seam"]
    assert seam["head_pose_factory"].endswith("sdk_create_head_pose")
    assert seam["head_pose_factory_is_the_stdlib_standin"] is False
    assert app.motion.head_pose_factory is sdk_create_head_pose, (
        "and the manager is actually holding it, not just reporting it"
    )


def test_the_status_reads_the_factory_off_the_MANAGER_not_off_the_argument() -> None:
    """"What was passed" and "what is running" are different facts, and the
    one a window needs is the second. Swap it on the manager and the status
    must follow."""
    app = shell(sink=Sink())
    assert app.snapshot()["motion_seam"]["head_pose_factory_is_the_stdlib_standin"]

    def other(**kwargs):
        return None

    app.motion.head_pose_factory = other
    seam = app.snapshot()["motion_seam"]
    assert seam["head_pose_factory"].endswith(".other")
    assert seam["head_pose_factory_is_the_stdlib_standin"] is False


def test_the_status_carries_the_seam_failure_when_there_is_one() -> None:
    """The line a window reads from gx10-1 without ssh when the head is still."""
    app = shell(sink=None, seam_error="ReachyMini() could not be constructed: boom")
    seam = app.snapshot()["motion_seam"]
    assert seam == {
        "enabled": True,
        "started": False,
        "error": "ReachyMini() could not be constructed: boom",
        "robot_sink": None,
        "head_pose_factory": None,
        "head_pose_factory_is_the_stdlib_standin": None,
    }


def test_the_status_says_motion_was_never_asked_for_when_it_was_not() -> None:
    """`enabled: False` and `started: False` is not the same fact as a
    failure, and the two must not read alike."""
    seam = shell(motion=False).snapshot()["motion_seam"]
    assert seam["enabled"] is False and seam["started"] is False
    assert seam["error"] is None


def test_the_seam_failure_reason_reaches_the_log_at_start(caplog) -> None:
    """`main()`'s copy of this line is emitted before the journal socket is
    open, so it lands under the daemon's identity. This one does not."""
    app = shell(sink=None, seam_error="reachy_mini is not importable: nope")
    with caplog.at_level(logging.ERROR):
        app.start()
    try:
        messages = [r.getMessage() for r in caplog.records]
        assert any("HEAD WILL NOT MOVE" in m for m in messages)
        assert any("nope" in m for m in messages)
    finally:
        app.stop()
