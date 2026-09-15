"""`python -m body.main` -- what the daemon actually runs.

HOW THE DAEMON STARTS AN APP (results 37 B.1, `08-manager-start.txt`)

  `AppManager.start_app` takes the robot lock, then

      module_name = local_common_venv.get_app_module(app_name, ...)
      python_path = local_common_venv.get_app_python(app_name, ...)
      asyncio.create_subprocess_exec(python_path, "-u", "-m", module_name, ...)

  and `get_app_module` is `entry_points(group="reachy_mini_apps")
  .select(name=app_name)` -> `ep.module`. So the entry point's NAME is the
  app name the daemon is asked for, and the entry point's MODULE is what is
  run with `-m`. `rrrobot = rrrobot.main:RRRobotApp` becomes
  `python -u -m rrrobot.main`; this file is the same shape.

  The class on the right of the colon is never loaded by THIS daemon: on the
  wireless build apps live in a separate venv, so the daemon lists them by
  running `entry_points(group=...)` in a subprocess and printing the names,
  and starts them with `-m`. `BodyApp` is here so the entry point resolves
  and so a desktop-mode daemon, which does `ep.load()`, gets something with
  the attribute it reads. It imports nothing from the SDK.

SIGINT, NOT SIGTERM

  `stop_current_app` sends **SIGINT** to the app's pid and waits 20 s before
  killing the tree (`09-manager-restart.txt`). So the clean stop path is
  KeyboardInterrupt, and it is handled here: shut the threads down, close the
  journal socket, return 0.

  Returning 0 makes the app DONE, and B.1.7's trap follows from that: a DONE
  app makes `restart-current-app` answer 400 for ever, and only
  `start-app/<name>` brings one back. That is recorded in the way back, and
  it is not a reason to exit non-zero -- an ERROR app is no more restartable
  than a DONE one (B.1.5: `monitor_process` releases the lock either way and
  the unit's `Restart=on-failure` covers the daemon, not the app).
"""

from __future__ import annotations

import logging
import os
import signal
import sys

from . import __version__
from .motion import sdk as sdkmod
from .shell import config as configmod
from .shell.app import BodyShell

log = logging.getLogger("body.main")

#: `os._exit`, named here so a test can replace it. NOT `sys.exit`: the whole
#: point is to skip interpreter finalisation, and `sys.exit` runs it.
FORCE_EXIT = os._exit


def _force_exit_if_a_step_was_abandoned(shell) -> None:
    """Leave the process on time when a teardown step did not come back.

    `BodyShell.stop()` abandons a step that overruns its bound (see
    `shell/teardown.py`), which gets the STOP inside the budget. It does not
    on its own get the PROCESS out: an abandoned step's thread is a daemon
    thread, so `threading._shutdown` will not wait for it, but the thread is
    still running arbitrary third-party code -- a GStreamer state change, an
    SDK teardown -- through interpreter finalisation, and a finaliser that
    blocks there hangs the exit just as expensively as the stop did. The
    daemon cannot tell the two apart: either way the 20 s lapses, SIGKILL
    lands, the exit code is -9, and the app is left in ERROR so the next
    `start-app` does not take (results 38 F.29).

    AND THERE IS A SECOND REASON, which is the one the evidence actually
    supports. The shell logs nothing between `motion.stop()` and the end, so
    the three stops in results 38's journal CANNOT distinguish "a teardown
    step hung" from "the teardown finished and the process would not exit".
    Bounding the steps fixes the first. This fixes the second, and it is
    cheap: it only runs when a step has already been reported as abandoned,
    by name, in the line above it.

    `os._exit(0)` and not a non-zero code: 0 makes the daemon mark the app
    DONE, and a DONE app is what the way back already handles (`stop` ->
    confirm -> `start-app/<old>`, CLAUDE.md). ERROR is the state that makes
    the next start fail SILENTLY, so an exit code chosen to signal a problem
    would signal it by breaking the restore. The problem is signalled in the
    journal, where a person reads it, and every buffer that matters has
    already been flushed by the steps that ran.
    """
    report = getattr(shell, "teardown_report", None)
    if report is None or not report.abandoned:
        return
    log.error(
        "teardown abandoned %s; exiting the hard way (os._exit(0)) rather than "
        "letting interpreter shutdown wait on a thread that did not come back. "
        "The daemon sees a clean exit and the app is DONE, not ERROR.",
        ", ".join(report.abandoned),
    )
    logging.shutdown()
    FORCE_EXIT(0)

#: Read as text by the daemon's lister, never imported
#: (`local_common_venv._get_custom_app_url_from_file`). None means "no custom
#: UI": this app's surface is HTTP on 8765 and the journal.
custom_app_url: str | None = None


class BodyApp:
    """The object the `reachy_mini_apps` entry point points at.

    Deliberately not a subclass of `reachy_mini.ReachyMiniApp`: importing the
    SDK here would put a dependency into a package that is installed with
    `--no-deps`, and this app never touches the robot the SDK would hand it.
    """

    custom_app_url: str | None = None

    def run(self, *args, **kwargs) -> int:  # noqa: ANN002, ANN003 -- SDK shape
        """Whatever a caller passes is ignored; the app owns its own loop."""
        return main([])


def main(argv: list[str] | None = None) -> int:
    """Load the config, build the SDK seam if motion is on, run the shell.

    THE SDK SEAM IS BUILT HERE AND NOWHERE ELSE, and only when `BODY_MOTION`
    is on. Until 2026-09-15 it was built nowhere at all: this function
    constructed `BodyShell` with no `robot_sink`, `_build_motion` logged one
    ERROR and returned, and `BODY_MOTION=1` on the robot would have produced
    a running app with a dead neck -- while `shell/app.py` and
    `motion/head.py` both said "on the robot main passes
    `reachy_mini.ReachyMini`". The docstring named a caller that did not
    exist; this is that caller.

    WHY A FAILED SEAM DOES NOT EXIT

      An app that exits is not restarted: `monitor_process` releases the
      robot lock and marks the app DONE or ERROR, `restart-current-app`
      answers 400 for ever afterwards, and only `start-app/<name>` brings
      one back (results 37 B.1.5/B.1.7). Exiting would therefore also take
      away `/status` and the way-back route -- the two things Ryan uses to
      put the old app back -- at exactly the moment something has gone
      wrong. So a seam failure is loud and total (no sink, no manager, no
      tick, no `pose` thread, `status.motion` stays `unknown`), but the
      shell still starts, still serves the local surface and still runs its
      brain link. It is the same decision `start()` already makes when port
      8765 is taken.

      "Loud and total" is the half that matters: what must never happen is a
      HALF system -- a 47 Hz tick and a healthy send rate over a robot that
      is not there, which is the exact fault `motion_detail` exists to make
      visible and the shape window 1 lost.
    """
    argv = sys.argv[1:] if argv is None else argv
    cfg = configmod.load()

    robot_sink = None
    head_pose_factory = None
    motion_seam_error: str | None = None
    if cfg.motion_enabled:
        try:
            robot_sink, head_pose_factory = sdkmod.build_motion_seam()
        except sdkmod.SdkUnavailable as exc:
            motion_seam_error = str(exc)
            # This line is before `journal.install` (which `BodyShell.__init__`
            # does), so it goes to stderr and the daemon re-emits it under ITS
            # identity. `BodyShell.start()` logs it again once the journal
            # socket is open, so `journalctl -t hexapod-body` has it too. Two
            # lines on a failure path is the cheap half of that trade.
            log.error(
                "BODY_MOTION is on but the SDK seam could not be built: %s. "
                "The shell starts with NO motion system: no sink, no tick, no "
                "pose thread, status.motion stays `unknown`. THE HEAD WILL NOT "
                "MOVE.",
                motion_seam_error,
            )

    # THE DoA SEAM, built here for the motion seam's reason: `motion/sdk.py`
    # is the one module in this package allowed to say `reachy_mini`, and
    # `main()` is the one caller that builds anything from it. Passed as the
    # FACTORY and not as a device, so it is called inside `AudioService.start`
    # -- on the robot, in the app's own start path, where its failure is a
    # logged line and a `/status` field rather than an import-time surprise.
    # `build_doa` never raises and returns None when there is no array, which
    # is the honest answer contract 3.9 wants (`doa_deg` null, never zero).
    doa_factory = sdkmod.build_doa if (cfg.audio_enabled and cfg.doa_enabled) else None

    shell = BodyShell(
        cfg,
        version=__version__,
        robot_sink=robot_sink,
        head_pose_factory=head_pose_factory,
        motion_seam_error=motion_seam_error,
        # THE START ASSERT'S CLIENT, as a factory and not a client (task 40
        # Part B.2). With `BODY_MOTION` on the shell asserts the pose on the
        # sink above; with it OFF there is no sink, and the pose is still
        # asserted -- so the shell is handed the builder and borrows a client
        # inside its own bounded start step, releasing it again in the same
        # step. Passing the BUILDER rather than a built client is `doa_factory`
        # 's rule: the robot connection is taken on the robot, in the app's
        # start path, where its failure is a logged line and a `/status` field.
        start_pose_seam=sdkmod.build_motion_seam,
        doa_factory=doa_factory,
    )

    def _handle(signum, _frame) -> None:
        log.info("signal %s received; stopping", signal.Signals(signum).name)
        shell.stop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle)
        except (ValueError, OSError):
            # Not the main thread (a test, or an embedded run). The caller
            # stops us instead.
            pass

    try:
        shell.start()
        shell.wait()
    except KeyboardInterrupt:
        log.info("KeyboardInterrupt; stopping")
    except Exception:
        # The last line of defence. Anything that gets here has already
        # escaped the link loop's own catch, so it is a bug -- but a bug that
        # logs and exits is better than one that exits silently, and either
        # way the daemon will not restart us (B.1.5).
        log.exception("unhandled exception in the shell; exiting")
        shell.stop()
        return 1
    finally:
        # In the `finally`, so it covers the crash path too: a shell that
        # abandoned a teardown step must not be held open by it, whichever
        # way `main` was leaving. It returns immediately unless a step was
        # actually abandoned, so the clean path pays one attribute read.
        shell.stop()
        _force_exit_if_a_step_was_abandoned(shell)
    return 0


if __name__ == "__main__":
    sys.exit(main())
