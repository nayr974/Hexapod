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


def _no_daemon(url, *, timeout):
    """The motor-error watch's connect, refused without a socket.

    `Config.daemon_base` defaults to the Pi daemon's `http://127.0.0.1:8000`
    (`body/shell/config.py`), and with motion on `BodyShell.start()` starts a
    `MotorErrorWatch` that dials `ws://127.0.0.1:8000/logs/ws/daemon` on its own
    thread with the REAL `wsclient.connect`. Under the suite's outbound guard
    that dial raises `OutboundSocketBlocked` (a BaseException, so the watch's
    `except Exception` does not count it) and the thread dies as a
    PytestUnhandledThreadExceptionWarning in every test that starts the shell;
    on a box where something serves :8000 it would reach it. Nothing in this
    file is about the daemon's log stream (`tests/rules/test_655_*` owns
    that), so the watch is handed a connect that refuses the way a down
    daemon does.
    """
    raise ConnectionRefusedError(f"no daemon under test ({url})")


def shell(*, motion=True, sink=None, factory=None, seam_error=None,
          **cfg_kwargs) -> BodyShell:
    # BRIEF 894: these pin the antennas-FITTED start sequence; absent is
    # `tests/rules/test_894_*`'s.
    cfg_kwargs.setdefault("antennas_present", True)
    cfg = configmod.Config(
        brain_url="", motion_enabled=motion, tick_s=0.01, **cfg_kwargs
    )
    app = BodyShell(
        cfg,
        robot_sink=sink,
        head_pose_factory=factory,
        motion_seam_error=seam_error,
        install_logging=False,
    )
    if app.motor_errors is not None:
        app.motor_errors._connect = _no_daemon
    return app


def test_the_shell_under_test_never_dials_the_daemon() -> None:
    """The motor-error watch built by `shell()` cannot reach :8000."""
    app = shell(sink=Sink())
    assert app.motor_errors is not None
    assert app.motor_errors._connect is _no_daemon
    assert app.motor_errors._connect is not wsclient.connect


# ==========================================================================
# Switched off, and honest about it
# ==========================================================================

def test_motion_switched_off_starts_nothing_and_the_status_says_unknown() -> None:
    """A body that has not looked reports `unknown`, never `ok`.

    The DEFAULT is on since task 40 B.1 (`test_shell_wayback_and_config.py`
    holds the four defaults); this is the `BODY_MOTION=0` side, which is now
    the direction that has to keep working.
    """
    app = shell(motion=False)
    assert app.motion is None and app.gaze is None and app.pose_out is None
    health = app.health()
    assert health["motion"] == "unknown"
    assert "motion_detail" not in health, "absent, not an empty object of zeros"
    assert configmod.Config().motion_enabled is True


def test_the_switch_is_read_through_pick_so_the_robots_env_can_set_it() -> None:
    """Window 1's lost hour: `BODY_CAMERA` was read from `os.environ` only,
    "which the daemon does not pass" (results 38 C.3). Same mistake, same fix,
    and this is the test that says the fix was actually applied to this key.

    Since task 40 B.1 the key that must reach the robot is `BODY_MOTION=0`,
    so that is the one read here from both places.
    """
    cfg = configmod.load({}, env_file="/nonexistent")
    assert cfg.motion_enabled is True
    cfg = configmod.load({"BODY_MOTION": "0"}, env_file="/nonexistent")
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
        # Task 39 Part G: the IK's spill flag, and `None` is its own reading --
        # the start assert has not run, so nothing was set and nothing is
        # claimed. `asserted: false` with an error would be a different fact.
        "automatic_body_yaw": None,
        # Brief 894: whose word on the antennas, and no manager to release.
        "antennas": {
            "present": True,
            "source": "config BODY_ANTENNAS_PRESENT",
            "release_on_return": None,
        },
        # Brief 629b, 966: online by default (decision 413), nothing
        # released, no manager.
        "right_antenna": {
            "setting": "BODY_RIGHT_ANTENNA",
            "online": True,
            "hold_rad": None,
            "at_start": None,
            "reissues": None,
            "last_reissue": None,
        },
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


# ==========================================================================
# Task 39 Part G: body-follow is WIRED, the flag is ASSERTED, the pose is SET
# ==========================================================================


class PoseSink(Sink):
    """The injected seam plus the three methods the start assert reaches for.

    `ReachyMini` has all of them; `Sink` above deliberately has none, which is
    what keeps "a stand-in with only `set_target`" a tested case.
    """

    def __init__(self, *, fail: str | None = None, block: float = 0.0) -> None:
        super().__init__()
        self.calls: list[str] = []
        self._fail = fail
        self._block = block

    def set_automatic_body_yaw(self, enabled) -> None:
        if self._fail == "flag":
            raise RuntimeError("no")
        self.calls.append(f"set_automatic_body_yaw={enabled}")

    def enable_motors(self) -> None:
        if self._fail == "enable":
            raise RuntimeError("Motor communication error!")
        self.calls.append("enable_motors")

    def goto_target(self, *, head, antennas, duration, body_yaw) -> None:
        if self._block:
            import time as _t
            _t.sleep(self._block)
        self.calls.append(f"goto_target duration={duration} body_yaw={body_yaw}")

    def set_target(self, *, head, antennas, body_yaw) -> None:
        # Recorded in the SAME list as the assert's calls, because the thing
        # under test is the ORDER between them (rules 19.4's race).
        super().set_target(head=head, antennas=antennas, body_yaw=body_yaw)
        self.calls.append("set_target")


def _fast_pose(monkeypatch) -> None:
    """Make the 2 s settle free, so a unit test is not a two-second test.

    The settle's VALUE is argued and tested in `tests/body/motion/
    test_sdk_seam.py`; what these tests are about is the wiring around it.
    """
    monkeypatch.setattr("body.motion.sdk.START_POSE_GOTO_S", 0.0)


def test_the_body_follow_consensus_is_bound_to_the_MANAGERS_commanded_yaw() -> None:
    """The line that makes body-follow exist, asserted by identity.

    Rules 19.4 records the old app's version of exactly this hazard: the two
    camera-worker re-binds "look redundant", and dropping them means "gaze
    never sees a camera, the head never follows a face, and nothing errors".
    Same shape here, so the binding is a test and not a comment.
    """
    app = shell(sink=Sink())
    assert app.gaze is not None and app.motion is not None
    source = app.gaze.body_follow.head_yaw_source
    # `==` and not `is`: a bound method is a fresh object on every attribute
    # access, and what is being asserted is which OBJECT and which FUNCTION,
    # which is exactly what a bound method's equality compares.
    assert source == app.motion.get_commanded_head_yaw
    assert source.__self__ is app.motion
    assert app.gaze.snapshot()["body_follow"]["bound"] is True


def test_an_unwired_consensus_is_seen_to_fail_and_says_bound_false() -> None:
    """SEEN TO FAIL. A `GazeConsumer` built the way every test outside the
    shell builds one has nobody to ask, so the consensus can never fire --
    which from a window looks exactly like "the body never followed"."""
    lonely = GazeConsumer(protocol.BodyState())
    assert lonely.body_follow.head_yaw_source is None
    assert lonely.snapshot()["body_follow"]["bound"] is False
    for _ in range(500):
        lonely.body_follow.update()
    assert lonely.body_follow.fires == 0


def test_the_start_assert_runs_once_inside_its_bound_and_before_the_tick(
    monkeypatch, caplog,
) -> None:
    """The brief's three conditions for the start pose, in one run.

    ORDER MATTERS AND IS PART OF THIS: rules 19.4 says the manager's first
    tick always sends, "so a 47 Hz stream of `set_target` races a 2 s
    `goto_target` from the first millisecond". The assert's calls must all be
    on the sink BEFORE the first `set_target`.
    """
    _fast_pose(monkeypatch)
    sink = PoseSink()
    app = shell(sink=sink)
    with caplog.at_level(logging.INFO):
        app.start()
    try:
        # ONCE, and ALL OF IT BEFORE THE FIRST `set_target`. The tick thread
        # is already running by now and appending to this same list, so the
        # assertion is on the PREFIX -- an exact equality here would be a
        # race, and a race in a test is a test that gets deleted.
        assert sink.calls[:3] == [
            "set_automatic_body_yaw=True",
            "enable_motors",
            "goto_target duration=0.0 body_yaw=0.0",
        ]
        assert sink.calls.count("enable_motors") == 1
        assert sink.calls.count("set_automatic_body_yaw=True") == 1
        assert len([c for c in sink.calls if c.startswith("goto_target")]) == 1
        record = app.start_pose
        assert record["attempted"] is True
        assert record["borrowed_client"] is False
        assert record["step"]["outcome"] == "ok"
        assert record["step"]["elapsed_s"] <= record["step"]["bound_s"]
        assert record["pose"]["errors"] == []
        lines = [r.getMessage() for r in caplog.records]
        assert any("start assert start_pose: ok in" in m for m in lines), (
            "the journal line must not claim to be part of a teardown"
        )
        assert not any("teardown step start_pose" in m for m in lines)
    finally:
        app.stop()


def test_the_start_asserts_failure_is_a_status_field_and_not_a_dead_start(
    monkeypatch,
) -> None:
    """`enable_motors()` is the one line the daemon left unguarded and it is
    the one that took the daemon down (results 39, "F.1, first attempt"). Here
    it raises and the shell still starts, still serves, still links."""
    _fast_pose(monkeypatch)
    app = shell(sink=PoseSink(fail="enable"))
    app.start()
    try:
        assert app.motion is not None, "the motion system still started"
        record = app.start_pose
        assert record["step"]["outcome"] == "ok", "the STEP did not fail"
        assert record["pose"]["enabled_motors"] is False
        assert any("enable_motors" in e for e in record["pose"]["errors"])
        assert app.snapshot()["start_pose"] is record
    finally:
        app.stop()


def test_a_start_assert_that_overruns_is_abandoned_and_the_shell_carries_on(
    monkeypatch,
) -> None:
    """The teardown's property 3, at the other end of the process: an
    overrunning step is abandoned on its own daemon thread, the outcome is
    recorded by name, and `start()` returns inside the bound. Waiting is what
    produced the SIGKILL in results 38 F.29; not asserting at all is what Ryan
    saw in seconds."""
    monkeypatch.setattr("body.shell.app.START_POSE_BOUND_S", 0.05)
    monkeypatch.setattr("body.motion.sdk.START_POSE_GOTO_S", 0.0)
    app = shell(sink=PoseSink(block=0.6))
    started = __import__("time").monotonic()
    app.start()
    try:
        elapsed = __import__("time").monotonic() - started
        assert app.start_pose["step"]["outcome"] == "overran"
        assert elapsed < 0.5, f"start() waited on the abandoned step ({elapsed:.2f}s)"
        assert app.motion is not None
    finally:
        app.stop()


def test_the_pose_is_asserted_with_motion_OFF_by_borrowing_a_client(
    monkeypatch,
) -> None:
    """Task 40 Part B.2: "run at start whether motion is on or off".

    With `BODY_MOTION` off there is no sink at all -- that is the one
    configuration that exists to keep the seam shut -- so the assert borrows a
    client, uses it, and RELEASES it through the same `close_robot_sink` the
    teardown uses. `BODY_MOTION=0` still means no manager, no tick, no `pose`
    frames and `status.motion: unknown`.
    """
    _fast_pose(monkeypatch)
    sink = PoseSink()
    sink.client = type("C", (), {"disconnect": lambda self: closed.append(True)})()
    closed: list[bool] = []
    app = shell(motion=False)
    app._start_pose_seam = lambda: (sink, None)
    app.start()
    try:
        assert app.motion is None and app.pose_out is None
        assert app.health()["motion"] == "unknown"
        assert sink.calls == [
            "set_automatic_body_yaw=True",
            "enable_motors",
            "goto_target duration=0.0 body_yaw=0.0",
        ]
        assert app.start_pose["borrowed_client"] is True
        assert closed == [True], "the borrowed client was not released"
    finally:
        app.stop()


def test_with_no_sink_and_no_seam_the_reason_is_recorded_not_guessed(
    monkeypatch,
) -> None:
    """"nothing to assert on" and "asserted and it failed" are different
    facts; gx10-1 is the first, every window on the robot is the second."""
    _fast_pose(monkeypatch)
    app = shell(motion=False)
    app.start()
    try:
        assert app.start_pose["attempted"] is False
        assert "no robot sink" in app.start_pose["skipped_reason"]
        assert app.snapshot()["motion_seam"]["automatic_body_yaw"] is None
    finally:
        app.stop()


def test_the_status_carries_the_flag_the_shell_ACTUALLY_SET(monkeypatch) -> None:
    """Item 1.3's whole point: a window reads what the shell set, not what a
    constructor default happened to be. Recorded as UNREAD in results 39:
    whether automatic body yaw is enabled on the RUNNING daemon."""
    _fast_pose(monkeypatch)
    app = shell(sink=PoseSink())
    app.start()
    try:
        flag = app.snapshot()["motion_seam"]["automatic_body_yaw"]
        assert flag == {"requested": True, "asserted": True, "error": None}
    finally:
        app.stop()

    refused = shell(sink=PoseSink(fail="flag"))
    refused.start()
    try:
        flag = refused.snapshot()["motion_seam"]["automatic_body_yaw"]
        assert flag["requested"] is True and flag["asserted"] is False
        assert "RuntimeError" in flag["error"]
    finally:
        refused.stop()


def test_the_link_has_an_on_connect_hook_and_it_is_the_audio_one() -> None:
    """Task 39 item 2: the event the orphaned run is cleared on. The hook
    already existed on `BrainLink` and this shell was not using it."""
    app = shell(motion=False)
    assert app.link._on_connect == app._on_link_up
    # And with no audio service it is a no-op rather than an attribute error.
    app._on_link_up()


# ==========================================================================
# Task 39 Part G, the robot's corrections to 0.5.0 (22:47 on 2026-09-15):
# what the bounds are ON, and what an ABANDONED step may not do afterwards
# ==========================================================================


def _wait_for(predicate, *, timeout_s: float = 3.0) -> bool:
    """Poll until `predicate()` or the timeout. Returns what it last saw.

    The thing being waited for here is a thread that has ALREADY been
    abandoned, so there is nothing to join -- which is the property under
    test, not a shortcut around it.
    """
    import time as _t

    deadline = _t.monotonic() + timeout_s
    while _t.monotonic() < deadline:
        if predicate():
            return True
        _t.sleep(0.01)
    return predicate()


def test_an_abandoned_start_pose_may_not_backfill_the_field_its_verdict_used(
    monkeypatch,
) -> None:
    """THE fault the robot showed, and it is the instrument's own.

    Journal, gx10-1 UTC, body 0.5.0:

        22:47:31  start assert start_pose: OVERRAN its 4.00s bound and was
                  ABANDONED ...          <- `pose: None` at this moment
        22:47:33  start pose: borrowed client released

    and `/status` read at 22:47:49 showed `start_pose.pose` FILLED IN and
    successful under `step.outcome: "overran"`. Two readings of one event
    that disagree, with nothing in the record to say which came first --
    precisely the fault family this slice keeps finding, committed by the
    thing doing the finding.

    The work cannot be cancelled (there is no interrupting a thread inside
    the SDK's `goto_target`), so the RECORD is what is made unambiguous: it
    is sealed when the verdict is taken, and the late completion becomes its
    own timestamped fact instead of an edit to the field the verdict was
    computed from.
    """
    monkeypatch.setattr("body.shell.app.START_POSE_BOUND_S", 0.05)
    _fast_pose(monkeypatch)
    sink = PoseSink(block=0.6)
    app = shell(sink=sink)
    app.start()
    try:
        record = app.start_pose
        assert record["step"]["outcome"] == "overran"
        assert record["sealed_at"] is not None, "the verdict did not seal the record"
        # The late thread is still inside `goto_target` right now.
        assert record["pose"] is None

        # Wait for the abandoned thread to finish its pose, by EITHER signal:
        # a late fact appearing where late facts go, or -- the fault -- the
        # verdict's own field changing under a reader's feet.
        assert _wait_for(
            lambda: bool(record["after_abandonment"]) or record["pose"] is not None
        ), "the abandoned thread never finished; this test proved nothing"
        # THE HEADLINE, first: /status at 22:47:49 showed a successful pose
        # record under an `overran` verdict, and could not say which came
        # first.
        assert record["pose"] is None, (
            "a reader of /status sees a SUCCESSFUL pose under an OVERRAN "
            "verdict: the abandoned step edited the field its own verdict "
            "was computed from"
        )
        late = [e for e in record["after_abandonment"] if "pose" in e["fields"]]
        assert len(late) == 1, record["after_abandonment"]
        entry = late[0]
        assert entry["step"] == "start_pose"
        assert entry["at"].endswith("Z")
        assert entry["after_verdict_s"] >= 0.0
        assert entry["fields"]["pose"]["goto"] is True, (
            "the pose really did complete -- that is why this matters"
        )
        assert app.snapshot()["start_pose"] is record
    finally:
        app.stop()


def test_the_abandoned_start_line_says_START_and_names_the_right_thread(
    monkeypatch, caplog,
) -> None:
    """`run_step`'s wording is the teardown's, and 0.5.0 shipped it verbatim
    at the other end of the process: "the stop carries on without it", about
    a step that runs at START, on a thread called `body-teardown-start_pose`
    that no longer exists under that name."""
    monkeypatch.setattr("body.shell.app.START_POSE_BOUND_S", 0.05)
    _fast_pose(monkeypatch)
    app = shell(sink=PoseSink(block=0.4))
    with caplog.at_level(logging.ERROR):
        app.start()
    try:
        lines = [r.getMessage() for r in caplog.records]
        overran = [m for m in lines if "OVERRAN" in m]
        assert len(overran) == 1, lines
        assert "the start carries on without it" in overran[0]
        assert "the stop carries on" not in overran[0]
        assert "on thread body-start-start_pose" in overran[0]
        assert "body-teardown-" not in overran[0]
    finally:
        app.stop()


def test_the_client_borrow_has_its_OWN_bound_and_its_own_verdict(
    monkeypatch,
) -> None:
    """The bound was on a constructor, not on a motion.

    `ReachyMini()` cost ~4.5 s on the Pi (22:47:26 app start -> 22:47:31 "SDK
    seam built"), which is more than the whole 4.00 s bound that was supposed
    to be watching a 2 s `goto_target`. The borrow is its own step now, so
    "the client would not open" and "the head would not move" are two
    different readings and the pose's bound is a bound on the pose.
    """
    monkeypatch.setattr("body.shell.app.START_CLIENT_BOUND_S", 0.05)
    _fast_pose(monkeypatch)
    closed: list[bool] = []
    sink = PoseSink()
    sink.client = type("C", (), {"disconnect": lambda self: closed.append(True)})()

    def _slow_seam():
        import time as _t

        _t.sleep(0.4)
        return sink, None

    app = shell(motion=False)
    app._start_pose_seam = _slow_seam
    app.start()
    try:
        record = app.start_pose
        assert record["client_step"]["outcome"] == "overran"
        assert record["client_step"]["bound_s"] == 0.05
        assert record["step"] is None, "the pose step must not have run at all"
        assert record["attempted"] is False
        assert record["borrowed_client"] is False
        assert "did not arrive inside its 0.05s bound" in record["skipped_reason"]
        assert sink.calls == [], "no pose was commanded on a client we do not hold"

        # AND THE LATE CLIENT IS RELEASED, NOT LEAKED. This is the one part of
        # an abandoned step that CAN be cancelled, so it is: the object holds
        # the robot connection away from whoever asks for it next.
        assert _wait_for(lambda: closed == [True]), (
            "the client that arrived after its bound was left open"
        )
        fields = [e["fields"] for e in record["after_abandonment"]]
        assert {"borrowed_client": True} in fields
        assert any("client_released" in f for f in fields)
        assert record["borrowed_client"] is False, (
            "a late client must not backfill the field the verdict used"
        )
    finally:
        app.stop()


def test_a_client_that_arrives_inside_its_bound_is_used_normally(
    monkeypatch,
) -> None:
    """The happy path of the same two steps: both verdicts `ok`, the pose
    commanded on the borrowed client, and nothing after the verdict."""
    _fast_pose(monkeypatch)
    closed: list[bool] = []
    sink = PoseSink()
    sink.client = type("C", (), {"disconnect": lambda self: closed.append(True)})()
    app = shell(motion=False)
    app._start_pose_seam = lambda: (sink, None)
    app.start()
    try:
        record = app.start_pose
        assert record["client_step"]["outcome"] == "ok"
        assert record["client_step"]["bound_s"] == 10.0
        assert record["step"]["outcome"] == "ok"
        assert record["step"]["bound_s"] == 4.0
        assert record["borrowed_client"] is True
        assert record["client_released"] == "client disconnected"
        assert record["after_abandonment"] == []
        assert closed == [True]
    finally:
        app.stop()


def test_with_motion_ON_there_is_no_client_step_because_nothing_is_borrowed(
    monkeypatch,
) -> None:
    """`client_step: null` is its own reading: the manager's sink already
    existed, so the start cost is bounded by the pose's 4 s alone."""
    _fast_pose(monkeypatch)
    app = shell(sink=PoseSink())
    app.start()
    try:
        assert app.start_pose["client_step"] is None
        assert app.start_pose["borrowed_client"] is False
        assert app.start_pose["client_released"] is None
        assert app.start_pose["step"]["outcome"] == "ok"
    finally:
        app.stop()
