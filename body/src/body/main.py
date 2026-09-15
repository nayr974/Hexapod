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
import signal
import sys

from . import __version__
from .motion import sdk as sdkmod
from .shell import config as configmod
from .shell.app import BodyShell

log = logging.getLogger("body.main")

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

    shell = BodyShell(
        cfg,
        version=__version__,
        robot_sink=robot_sink,
        head_pose_factory=head_pose_factory,
        motion_seam_error=motion_seam_error,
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
        shell.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
