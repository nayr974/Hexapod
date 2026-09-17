"""The stop, bounded: nine steps, one budget, and a daemon that can kill.

WHAT THIS FILE IS FOR (task 39 Part B, results 38 F.29)

  The shell outlasted the daemon's 20 s stop budget, was SIGKILLed, and left
  the daemon holding it in ERROR -- after which `start-app/<other>` fails
  SILENTLY. The restore did not take and the robot had no working app for
  3 min 44 s. So the thing under test is not "does `stop()` run": it is
  "does a stop that goes wrong still let the NEXT app start".

  That is why `FakeDaemon` below is a state machine and not a helper. It
  models the three facts the shell has to survive:

    1. stop is SIGINT, then the tree is killed 20 s later;
    2. a killed app is held in ERROR, not DONE;
    3. `start_app` for a DIFFERENT app returns without starting it while the
       last one is in ERROR.

  `test_the_daemon_model_can_actually_fail` drives an app that ignores its
  stop and proves all three fire -- the check is seen to fail before the
  checks that depend on it are trusted (CLAUDE.md).

WHAT IT DRIVES AND WHAT IT DOES NOT PROVE. Said here because the difference
is the whole risk of this change:

  DRIVEN: the real `body.main.main()`, the real `BodyShell`, the real plan,
  the real `teardown.run_plan`, on this box. The camera is the real
  `CameraService` over `camera.Backend` -- the seam -- with a fake behind it,
  including one whose `stop()` never returns.

  NOT PROVEN: that 3.0 s is enough for `Gst.Element.set_state(NULL)` on the
  Pi's hardware JPEG encoder, or that 3.5 s is enough for the SDK's teardown.
  Neither GStreamer nor `reachy_mini` exists on gx10-1 and neither has ever
  run under a timer. What is proven is that whatever those calls cost, the
  stop ends, the process leaves, and the daemon does not mark the app ERROR.
  Whether the bound was generous enough is a question for the next window's
  journal, which now prints each step's duration by name.

  ALSO NOT PROVEN: that a thread parked in UNINTERRUPTIBLE kernel sleep can
  be abandoned. It cannot -- results 34 `:292-294` recorded the wedged
  encoder's reader in `v4l2_m2m_fop_poll` where "the process cannot even
  exit". A Python `join` with a timeout returns from that; `os._exit` may not.
  The daemon's own SIGKILL did not survive it either, so that case is not
  made worse here, only unfixed.
"""

from __future__ import annotations

import logging
import threading
import time

import pytest
from body.shell import camera as cam
from body.shell import clock as clockmod
from body.shell import config as configmod
from body.shell import journal as journalmod
from body.shell import teardown
from body.shell.app import TEARDOWN_BOUNDS_S, TEARDOWN_BUDGET_S, BodyShell

from body import main as mainmod

# ===========================================================================
# Step and plan: the bound cannot be left off
# ===========================================================================


def test_a_step_cannot_be_built_without_a_finite_positive_bound() -> None:
    """Property 1, at the constructor. There is no default and no None."""
    ok = teardown.Step(name="x", bound_s=0.5, run=lambda: None)
    assert ok.bound_s == 0.5

    for bad in (0, -1.0, float("inf"), float("nan"), None, "0.5", True):
        with pytest.raises(ValueError):
            teardown.Step(name="x", bound_s=bad, run=lambda: None)

    with pytest.raises(ValueError):
        teardown.Step(name="  ", bound_s=0.5, run=lambda: None)
    with pytest.raises(ValueError):
        teardown.Step(name="x", bound_s=0.5, run="not callable")


def test_validate_plan_refuses_a_plan_whose_bounds_do_not_sum_to_the_budget() -> None:
    """Property 2, and THE trap this file exists to set.

    Part D added the audio module to the shell, and this is the check that
    made it pay for itself: its 0.75 s came OUT of `http`, `status`,
    `pose_out`, `poller` and `journal` in the same diff (see
    `shell/app.py TEARDOWN_BOUNDS_S`), because a step appended without that
    subtraction fails right here. The placeholder below is therefore a step
    the plan does NOT have -- `audio` is in the shipping table now, and using
    a name the table already holds would have this test failing on
    "duplicate teardown step names" instead of on the arithmetic it is for,
    which is a check passing for the wrong reason.
    """
    good = [
        teardown.Step(name=name, bound_s=bound, run=lambda: None)
        for name, bound in TEARDOWN_BOUNDS_S.items()
    ]
    teardown.validate_plan(good, TEARDOWN_BUDGET_S)  # the shipping table passes

    with_extra = good + [teardown.Step(name="base", bound_s=0.5, run=lambda: None)]
    with pytest.raises(ValueError, match="sum to 10.500s but the budget is 10.000s"):
        teardown.validate_plan(with_extra, TEARDOWN_BUDGET_S)


def test_validate_plan_refuses_an_empty_plan_and_duplicate_names() -> None:
    with pytest.raises(ValueError, match="no steps"):
        teardown.validate_plan([], TEARDOWN_BUDGET_S)
    twice = [
        teardown.Step(name="camera", bound_s=1.0, run=lambda: None),
        teardown.Step(name="camera", bound_s=1.0, run=lambda: None),
    ]
    with pytest.raises(ValueError, match="duplicate teardown step names: camera"):
        teardown.validate_plan(twice, 2.0)


def test_validate_plan_keeps_the_journal_close_last() -> None:
    """A line logged after the journal socket closes lands on stdout, where
    the daemon re-emits it under ITS identity (results 37 B.1.2)."""
    steps = [
        teardown.Step(name="journal", bound_s=1.0, run=lambda: None, after_summary=True),
        teardown.Step(name="camera", bound_s=1.0, run=lambda: None),
    ]
    with pytest.raises(ValueError, match="must be last"):
        teardown.validate_plan(steps, 2.0)

    two = [
        teardown.Step(name="a", bound_s=1.0, run=lambda: None, after_summary=True),
        teardown.Step(name="b", bound_s=1.0, run=lambda: None, after_summary=True),
    ]
    with pytest.raises(ValueError, match="at most one step"):
        teardown.validate_plan(two, 2.0)


def test_an_invalid_plan_is_logged_and_run_rather_than_raised(caplog) -> None:
    """`run_plan` never raises: a stop that throws is a stop that does not
    finish, which is the fault being fixed. The raise lives in
    `validate_plan`, where the test above calls it."""
    ran = []
    steps = [
        teardown.Step(name="a", bound_s=0.2, run=lambda: ran.append("a")),
        teardown.Step(name="b", bound_s=0.2, run=lambda: ran.append("b")),
    ]
    with caplog.at_level(logging.INFO, logger="body.teardown"):
        report = teardown.run_plan(steps, budget_s=99.0)  # 0.4 != 99.0
    assert ran == ["a", "b"]
    assert report.budget_s == pytest.approx(0.4)
    assert "the teardown plan is invalid" in caplog.text


# ===========================================================================
# run_step: ok, raised, and the one that matters -- abandoned
# ===========================================================================


def test_a_step_that_raises_is_recorded_and_the_next_step_still_runs() -> None:
    ran = []

    def boom() -> None:
        raise RuntimeError("the port is gone")

    report = teardown.run_plan(
        [
            teardown.Step(name="a", bound_s=1.0, run=boom),
            teardown.Step(name="b", bound_s=1.0, run=lambda: ran.append("b")),
        ],
        budget_s=2.0,
    )
    assert report.raised == ("a",)
    assert report.results[0].detail == "RuntimeError: the port is gone"
    assert ran == ["b"], "a raising step must not take the rest of the stop with it"
    assert report.abandoned == ()


def test_a_step_that_overruns_is_abandoned_and_the_stop_carries_on() -> None:
    """The decision, exercised: the runner returns at the bound, the thread
    is left running, and every later step still gets its turn."""
    never = threading.Event()
    ran = []
    steps = [
        teardown.Step(name="hangs", bound_s=0.3, run=never.wait),
        teardown.Step(name="after", bound_s=0.3, run=lambda: ran.append("after")),
    ]
    started = time.monotonic()
    try:
        report = teardown.run_plan(steps, budget_s=0.6)
        elapsed = time.monotonic() - started
        assert report.abandoned == ("hangs",)
        assert ran == ["after"]
        assert 0.3 <= elapsed < 0.6, elapsed
        assert "OVERRAN its 0.30s bound" in report.results[0].line()
    finally:
        never.set()


def test_the_whole_plan_is_bounded_even_when_every_step_hangs() -> None:
    """The guarantee is a property of the construction, not of the steps.

    Four steps that never return, 0.2 s each: the run must come back at
    ~0.8 s, not never. This is the assertion that would have caught window
    5's overrun on this box.
    """
    never = threading.Event()
    steps = [
        teardown.Step(name=f"s{i}", bound_s=0.2, run=never.wait) for i in range(4)
    ]
    started = time.monotonic()
    try:
        report = teardown.run_plan(steps, budget_s=0.8)
        elapsed = time.monotonic() - started
        assert report.abandoned == ("s0", "s1", "s2", "s3")
        assert elapsed < 0.8 + 0.3, elapsed
    finally:
        never.set()


def test_the_summary_is_logged_before_the_step_that_closes_the_journal(caplog) -> None:
    order = []
    steps = [
        teardown.Step(name="camera", bound_s=0.2, run=lambda: order.append("camera")),
        teardown.Step(
            name="journal",
            bound_s=0.2,
            run=lambda: order.append("journal"),
            after_summary=True,
        ),
    ]
    with caplog.at_level(logging.INFO, logger="body.teardown"):
        teardown.run_plan(steps, budget_s=0.4)
    assert order == ["camera", "journal"]
    messages = [r.getMessage() for r in caplog.records]
    summary_at = next(i for i, m in enumerate(messages) if m.startswith("teardown:"))
    journal_at = next(i for i, m in enumerate(messages) if "2/2 journal" in m)
    assert summary_at < journal_at
    assert "1 step(s) follow this line" in messages[summary_at]


# ===========================================================================
# The shell's own plan: the table, and nothing left out of it
# ===========================================================================


class _Quiet(cam.Backend):
    """A pipeline that produces nothing and stops when asked. No `gi`."""

    description = "fake://quiet"

    def __init__(self) -> None:
        self.stopped = False
        self._closed = threading.Event()

    def start(self) -> None:
        return None

    def pull(self, sink: str, timeout_s: float):
        # Blocks like a real appsink does, so the reader threads do not spin.
        self._closed.wait(timeout_s)
        return None

    def poll_bus(self, timeout_s: float):
        self._closed.wait(min(timeout_s, 0.05))
        return []

    def stop(self) -> None:
        self.stopped = True
        self._closed.set()


class _WedgedOnStop(_Quiet):
    """`set_state(NULL)` that never returns: the named suspect, as a fake.

    This is the ONLY way this box can exercise the case. What the real call
    does on a Pi with a live `v4l2video31jpegenc` is unknown here and is
    recorded as unknown in `camera.py`.
    """

    description = "fake://wedged-on-stop"

    def __init__(self) -> None:
        super().__init__()
        self.never = threading.Event()
        self.stop_entered = threading.Event()

    def stop(self) -> None:
        self.stop_entered.set()
        self.never.wait()


def make_shell(tmp_path, *, backend=None, camera_enabled=False, journal_writer=False):
    cfg = configmod.Config(
        brain_url="",
        http_hosts=("127.0.0.1",),
        http_port=0,
        status_period_s=60.0,
        tick_s=0.05,
        camera_enabled=camera_enabled,
        eyes_enabled=False,
    )
    shell = BodyShell(
        cfg,
        version="0.0.0-test",
        clock=clockmod.Clock(marker_path=str(tmp_path / "nope")),
        install_logging=False,
        camera_backend=(lambda: backend) if backend is not None else None,
    )
    if journal_writer:
        # `install_logging=False` leaves no writer; the plan's `journal` step
        # reads the attribute, so give it a real one pointed at nothing.
        shell.journal_writer = journalmod.JournalWriter(
            "hexapod-body-test", socket_path=str(tmp_path / "no-such-socket")
        )
    return shell


def test_the_shipping_plan_validates_against_the_shipping_budget(tmp_path) -> None:
    """The one that fires when Part D adds a component and forgets a bound."""
    shell = make_shell(tmp_path, journal_writer=True)
    plan = shell._teardown_plan()
    teardown.validate_plan(plan, TEARDOWN_BUDGET_S)
    assert [s.name for s in plan] == list(TEARDOWN_BOUNDS_S)
    assert plan[-1].name == "journal" and plan[-1].after_summary is True


def test_the_plan_is_the_same_nine_steps_whether_or_not_a_component_exists(
    tmp_path,
) -> None:
    """So the bounds sum to the budget on every box, and so the journal's
    teardown table has one shape to compare across windows."""
    without = make_shell(tmp_path)
    with_camera = make_shell(tmp_path, camera_enabled=True, backend=_Quiet())
    assert [s.name for s in without._teardown_plan()] == [
        s.name for s in with_camera._teardown_plan()
    ]
    assert without.camera is None
    assert [s.owner for s in without._teardown_plan() if s.name == "camera"] == [None]


STOP_METHODS = ("stop", "close", "shutdown")


def _uncovered_stoppables(shell) -> list[str]:
    """Attributes of the shell that can be torn down and are not in the plan.

    By IDENTITY of the object, not by name, so renaming an attribute cannot
    quietly drop it out of the teardown.
    """
    owners = {id(s.owner) for s in shell._teardown_plan() if s.owner is not None}
    missing = []
    for name, obj in vars(shell).items():
        if obj is None or id(obj) in owners:
            continue
        if any(callable(getattr(obj, m, None)) for m in STOP_METHODS):
            missing.append(name)
    return sorted(missing)


class _FakeStoppable:
    """A component added to the shell and not to the plan. It has a `stop()`.

    It used to be called `_FakeAudioModule` and used to be attached as
    `shell.audio`, which was the right shape while Part D was in the future.
    Part D landed, `audio` is a real step, and an object named after a step
    the plan already covers would be matched by identity and the check would
    pass -- for ever, silently. So the placeholder is the NEXT component
    instead (the base, slice 4's), and the check is still seen to fail below.
    """

    def stop(self) -> None:
        return None


def test_every_stoppable_thing_the_shell_holds_is_in_the_teardown_plan(
    tmp_path,
) -> None:
    shell = make_shell(tmp_path, camera_enabled=True, backend=_Quiet(), journal_writer=True)
    assert _uncovered_stoppables(shell) == []

    # SEEN TO FAIL. Slice 4's diff in miniature: a component added to the
    # shell and not to the plan. The check must notice, or it is a check that
    # passes for ever (CLAUDE.md).
    shell.base = _FakeStoppable()
    assert _uncovered_stoppables(shell) == ["base"]


# ===========================================================================
# The acceptance test: two stops by the daemon, the old app started after each
# ===========================================================================


class FakeDaemon:
    """`AppManager`, reduced to the three facts that produced results 38 F.29.

    Not a mock of the daemon's API -- a model of its STATE, because the state
    is what broke the restore: SIGINT, 20 s, then the tree is killed; a killed
    app is ERROR; and `start_app` for another app does nothing while the last
    one is in ERROR (results 37 B.1.5/B.1.7, 38 F.29).
    """

    def __init__(self, *, stop_budget_s: float = 20.0) -> None:
        self.stop_budget_s = stop_budget_s
        self.current = None
        #: "stopped" | "running" | "done" | "error"
        self.state = "stopped"
        self.log: list[str] = []

    def start_app(self, app) -> bool:
        if self.state == "error":
            # The silent failure. The daemon returns; nothing starts.
            self.log.append(f"start-app/{app.name} -- DID NOT TAKE (last app in ERROR)")
            return False
        app.start()
        self.current = app
        self.state = "running"
        self.log.append(f"start-app/{app.name} -- running")
        return True

    def stop_current_app(self) -> tuple[str, float]:
        app = self.current
        started = time.monotonic()
        app.sigint()
        exited = app.wait_exit(self.stop_budget_s)
        elapsed = time.monotonic() - started
        if not exited:
            app.kill()
            self.state = "error"
            self.log.append(
                f"stop-current-app ({app.name}) -- SIGKILL after "
                f"{elapsed:.1f}s, 'Process exited with code -9', state ERROR"
            )
        else:
            self.state = "done"
            self.log.append(f"stop-current-app ({app.name}) -- clean in {elapsed:.2f}s")
        self.current = None
        return self.state, elapsed


class _StandInOldApp:
    """`rrrobot`'s stand-in: it exists so `start-app/<old>` has something to
    take. Nothing about the old app is under test here."""

    name = "rrrobot"

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._stop.wait, daemon=True)
        self._thread.start()

    def sigint(self) -> None:
        self._stop.set()

    def wait_exit(self, timeout: float) -> bool:
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def kill(self) -> None:
        self._stop.set()


class _DeafApp(_StandInOldApp):
    """An app that ignores its stop. Only used to prove the daemon can fail."""

    name = "deaf"

    def sigint(self) -> None:
        return None

    def kill(self) -> None:
        self._stop.set()


class _ShellApp:
    """The real `body.main.main()`, run the way the daemon runs it.

    `main()` is the production entry point and is therefore what is driven:
    it builds the shell, installs the handlers (which fail harmlessly off the
    main thread, as its own comment says), runs `start`/`wait`, and takes the
    `finally`. `BodyShell` is replaced only to inject the camera backend and
    to keep the root logger alone -- the seam `main()` has no argument for.
    """

    name = "body"

    def __init__(self, monkeypatch, tmp_path, *, backend=None) -> None:
        self._monkeypatch = monkeypatch
        self._tmp_path = tmp_path
        self._backend = backend
        self.shell: BodyShell | None = None
        self.forced_exit: list[int] = []
        self.rc: int | None = None
        self._thread: threading.Thread | None = None

    def _build(self, cfg, **kwargs) -> BodyShell:
        kwargs["install_logging"] = False
        kwargs["clock"] = clockmod.Clock(marker_path=str(self._tmp_path / "nope"))
        if self._backend is not None:
            kwargs["camera_backend"] = lambda: self._backend
        self.shell = BodyShell(cfg, **kwargs)
        return self.shell

    def start(self) -> None:
        # `main()` takes its whole configuration from the environment
        # (`configmod.load()`), which is the production path and therefore
        # the one driven here -- there is no config argument to inject.
        env = {
            "BODY_CAMERA": "1" if self._backend is not None else "0",
            "BODY_EYES": "0",  # no pyserial on gx10-1; the step stays in the plan
            "BODY_MOTION": "0",  # no `reachy_mini` here; likewise
            # NAMED, not inherited: task 40 B.1 turned this default on, and
            # `main()` reads it from the environment like everything else. It
            # is left ON here because that is what the robot runs and there is
            # no `sounddevice` on this box, so the service is built, opens
            # nothing, reports `audio: unknown` -- and the teardown's FIRST
            # step therefore has an owner in this run, which is the production
            # shape rather than the empty one.
            "BODY_AUDIO": "1",
            "BODY_HTTP_HOST": "127.0.0.1",
            "BODY_HTTP_PORT": "0",  # a free port, so two runs cannot collide
            "BODY_BRAIN_URL": "",
            "REACHYD_URL": "",
            "BODY_STATUS_PERIOD_S": "60",
            "BODY_TICK_S": "0.05",
            "BODY_JOURNAL_SOCKET": str(self._tmp_path / "no-such-socket"),
        }
        for key, value in env.items():
            self._monkeypatch.setenv(key, value)

        class _Exited(BaseException):
            pass

        def _force_exit(code: int) -> None:
            # `os._exit` does not return, so neither does this.
            self.forced_exit.append(code)
            raise _Exited

        self._monkeypatch.setattr(mainmod, "BodyShell", self._build)
        self._monkeypatch.setattr(mainmod, "FORCE_EXIT", _force_exit)

        def run() -> None:
            try:
                self.rc = mainmod.main([])
            except _Exited:
                self.rc = 0
            except BaseException as exc:  # noqa: BLE001 -- surfaced by the assert
                self.rc = f"raised {type(exc).__name__}: {exc}"  # type: ignore[assignment]

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        for _ in range(500):
            if self.shell is not None and self.shell.status.is_alive():
                return
            time.sleep(0.01)
        raise AssertionError("the shell never started")

    def sigint(self) -> None:
        """Deliver the signal and RETURN, which is what the daemon does.

        The handler itself runs on the APP's main thread -- `main()` installs
        it with `signal.signal`, and CPython runs signal handlers there -- so
        the sender is never inside `shell.stop()`. Modelled with a thread
        because pytest owns the real main thread and `signal.signal` off it
        raises (which `main()` catches, as its own comment says).

        THE DETAIL IS LOAD-BEARING and was found by mutation: with this
        method calling `shell.stop()` inline, a teardown that hangs hangs the
        DAEMON model too, so the 20 s timeout and the ERROR it produces could
        never be reached and the test hung instead of failing. A harness that
        cannot reproduce the fault cannot prove the fix.
        """
        threading.Thread(
            target=self.shell.stop, name="fake-sigint-handler", daemon=True
        ).start()

    def wait_exit(self, timeout: float) -> bool:
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def kill(self) -> None:
        return None


def test_the_daemon_model_can_actually_fail(monkeypatch) -> None:
    """SEEN TO FAIL FIRST. An app that ignores SIGINT must produce all three
    of the facts the acceptance test depends on: the kill, the ERROR, and the
    next `start-app` silently not taking. Without this, a green acceptance
    test proves nothing about the daemon at all."""
    daemon = FakeDaemon(stop_budget_s=0.3)
    deaf = _DeafApp()
    assert daemon.start_app(deaf) is True
    state, _ = daemon.stop_current_app()
    assert state == "error"
    assert daemon.start_app(_StandInOldApp()) is False
    assert "DID NOT TAKE" in daemon.log[-1]


def test_two_daemon_stops_in_a_row_with_the_old_app_started_after_each(
    monkeypatch, tmp_path
) -> None:
    """THE BRIEF'S ACCEPTANCE TEST (task 39 Part B).

    Two stops, each followed by `start-app/rrrobot`. The second start is the
    one that failed on the robot, because the first stop was killed and the
    app was held in ERROR. Here the shell is the real one, with the camera
    running over the seam, and the daemon is the state machine above.
    """
    daemon = FakeDaemon()
    old = _StandInOldApp()
    for _ in range(2):
        backend = _Quiet()
        shell_app = _ShellApp(monkeypatch, tmp_path, backend=backend)
        assert daemon.start_app(shell_app) is True

        state, elapsed = daemon.stop_current_app()
        assert state == "done", daemon.log
        assert elapsed < TEARDOWN_BUDGET_S, daemon.log
        assert shell_app.rc == 0
        report = shell_app.shell.teardown_report
        assert report is not None and report.abandoned == ()
        assert shell_app.forced_exit == []
        assert backend.stopped is True

        assert daemon.start_app(old) is True
        assert daemon.stop_current_app()[0] == "done"

    assert not any("DID NOT TAKE" in line for line in daemon.log), daemon.log


def test_a_camera_that_never_finishes_stopping_still_leaves_a_startable_daemon(
    monkeypatch, tmp_path
) -> None:
    """Window 5's shape, with the fix in.

    `set_state(NULL)` never returns. Before this change that was an unbounded
    wait inside `stop()`, 20 s, SIGKILL, ERROR, and the old app's start not
    taking. Now: the step is abandoned by name, the process leaves through
    `os._exit(0)`, the daemon sees a clean exit, and `start-app/rrrobot`
    takes.
    """
    backend = _WedgedOnStop()
    daemon = FakeDaemon()
    shell_app = _ShellApp(monkeypatch, tmp_path, backend=backend)
    assert daemon.start_app(shell_app) is True
    try:
        state, elapsed = daemon.stop_current_app()

        assert backend.stop_entered.is_set(), "the wedged call was never reached"
        assert state == "done", daemon.log
        assert elapsed < TEARDOWN_BUDGET_S + 1.0, elapsed

        report = shell_app.shell.teardown_report
        assert report.abandoned == ("camera",)
        camera_step = next(r for r in report.results if r.name == "camera")
        assert camera_step.outcome == teardown.OVERRAN
        assert camera_step.elapsed_s == pytest.approx(
            TEARDOWN_BOUNDS_S["camera"], abs=0.5
        )
        # Every LATER step still ran: the eyes, the surface and the journal
        # are not sacrificed to the one call that hung.
        names_after = [r.name for r in report.results[report.results.index(camera_step) + 1 :]]
        assert names_after == ["http", "journal"]
        assert all(r.outcome == teardown.OK for r in report.results if r is not camera_step)

        # And the process left the hard way rather than letting interpreter
        # shutdown wait on the abandoned thread.
        assert shell_app.forced_exit == [0]

        assert daemon.start_app(_StandInOldApp()) is True
        assert "DID NOT TAKE" not in daemon.log[-1]
    finally:
        backend.never.set()


def test_the_journal_names_the_step_that_overran(monkeypatch, tmp_path, caplog) -> None:
    """The brief's other half: "the shell's own stop logs each step's duration
    so the next overrun names itself". The next window greps these lines."""
    backend = _WedgedOnStop()
    shell = make_shell(tmp_path, camera_enabled=True, backend=backend, journal_writer=True)
    shell.start()
    try:
        with caplog.at_level(logging.INFO):
            shell.stop()
    finally:
        backend.never.set()

    lines = [r.getMessage() for r in caplog.records]
    # DERIVED, not hardcoded: adding a teardown step must not fail this test for
    # the wrong reason. Inserting `sdk` once moved camera from 7/9 to 8/10 and
    # broke two literals that were asserting position rather than behaviour.
    names = list(TEARDOWN_BOUNDS_S)
    total = len(names)
    camera_i = names.index("camera") + 1
    before_summary = total - 1  # `journal` alone runs after the summary line
    assert any(
        line.startswith(
            f"teardown step {camera_i}/{total} camera: "
            f"OVERRAN its {TEARDOWN_BOUNDS_S['camera']:.2f}s bound"
        )
        for line in lines
    ), lines
    assert any(
        f"teardown: {before_summary} steps in" in line and "abandoned: camera" in line
        for line in lines
    ), lines
    # Every step names itself and its duration, which is what window 5 lacked.
    for index, name in enumerate(TEARDOWN_BOUNDS_S, start=1):
        assert any(f"teardown step {index}/{total} {name}: " in line for line in lines), name


def test_the_abandoned_line_is_the_TEARDOWNS_by_default_and_the_callers_on_ask(
) -> None:
    """Whose process is carrying on, and which thread is it carrying on from.

    The start assert borrows this runner (`shell/app.py`), and 0.5.0 shipped
    it borrowing the WORDS too: read off the robot at 22:47:31 on 2026-09-15,
    a start-pose overrun said "the stop carries on without it" about a step
    that runs at start, on "thread body-teardown-start_pose", which is not
    what that thread was called for a reader who went looking. Both halves
    are the caller's to say; both default to the teardown's own.
    """
    default = teardown.StepResult("camera", 3.0, 3.001, teardown.OVERRAN)
    assert default.line() == (
        "camera: OVERRAN its 3.00s bound and was ABANDONED on thread "
        "body-teardown-camera; the stop carries on without it"
    ), "an existing teardown line changed, and windows grep for these"

    never = threading.Event()
    step = teardown.Step(name="start_pose", bound_s=0.05, run=never.wait)
    try:
        result = teardown.run_step(
            step,
            label="start assert",
            thread_prefix="body-start-",
            carry_on="the start carries on without it",
        )
    finally:
        never.set()
    assert result.outcome == teardown.OVERRAN
    assert result.line() == (
        "start_pose: OVERRAN its 0.05s bound and was ABANDONED on thread "
        "body-start-start_pose; the start carries on without it"
    )
    # And the thread really is called that, which is the half a reader can
    # check with `py-spy` while the process is still up.
    assert result.thread_name == "body-start-start_pose"
