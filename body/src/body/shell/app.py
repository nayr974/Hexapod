"""The shell, assembled: five parts, one process, and nothing that exits.

    config      what the robot's `.env` and the environment say (config.py)
    journal     lines under this app's OWN identifier (journal.py)
    clock       CLOCK_MONOTONIC, and an opinion about the wall clock (clock.py)
    frames      the JPEG source and the sequence (framesource.py)
    camera      two branches, and the instruments the Pi never had (camera.py)
    link        the /robot socket, verified and backed off (link.py)
    http        latest.jpg with the new headers, and the way back (httpapi.py)

WHAT IT DOES NOT TOUCH, ON PURPOSE

  No `reachy_mini` import, no SDK client, no motors, no ALSA, no tracker.
  Task 37 B.3: "running the shell instead of the old app is a measurement
  window, not a switch." The daemon takes the robot lock before it spawns any
  app, so the lock is held either way; this app uses almost nothing the lock
  protects.

  ALMOST. Slice 2 adds the camera, and only the camera -- `BODY_CAMERA=1`,
  off by default, and off on every box that is not Ryan's robot inside an
  announced window. `import body.shell.camera` costs nothing and imports no
  GStreamer: the `gi` import is inside a function in that module, so a box
  without it (gx10-1, every developer machine) starts the shell, serves
  `/status` and `/healthz`, runs its brain link, and reports `camera:
  unknown` -- the value contract 3.10 reserves for a checker that could not
  run.

  The consequence to say out loud, because it is the whole cost of the
  window: while this app is the current app, the robot does not listen, does
  not speak and does not move. From slice 2 it does see. Everything else the
  old app does is off, which is what makes the measurement clean, and it is
  why the slice ends with the old app running again.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Any

from .. import frames as protocol
from . import camera as cameramod
from . import clock as clockmod
from . import config as configmod
from . import framesource, httpapi, journal
from .link import BrainLink, StatusReporter

log = logging.getLogger("body.app")

#: The app name, which is ALSO the entry point name, the distribution name
#: and the package directory. They are one string on purpose -- see
#: `body/README.md` and the report for why each of the four wants it.
APP_NAME = "body"


class BodyShell:
    """One instance per process. `start()` is non-blocking, `wait()` blocks."""

    def __init__(
        self,
        cfg: configmod.Config | None = None,
        *,
        version: str = "0.0.0",
        clock=None,
        connect=None,
        spawn=None,
        camera_backend=None,
        install_logging: bool = True,
    ) -> None:
        self.cfg = cfg or configmod.load()
        self.name = APP_NAME
        self.version = version
        self.clock = clock or clockmod.Clock()
        self.spawn = spawn or httpapi.DEFAULT_SPAWN
        self.state = protocol.BodyState()
        self.journal_writer: journal.JournalWriter | None = None
        if install_logging:
            self.journal_writer = journal.install(
                self.cfg.syslog_identifier,
                socket_path=self.cfg.journal_socket,
                level=self.cfg.log_level,
            )
        # The camera, when it is on, IS the frame source: the frames arrive
        # on the pipeline's own drain thread, so there is nothing to poll and
        # `FramePoller` does not run. `BODY_FRAME_SOURCE` still works and is
        # what slice 1 used; the camera wins when both are set, and the log
        # line says so rather than leaving two sources looking equal.
        if self.cfg.camera_enabled:
            if self.cfg.frame_source not in ("", "none"):
                log.warning(
                    "BODY_CAMERA=1 and BODY_FRAME_SOURCE=%r are both set; the "
                    "camera is the source and %r is ignored.",
                    self.cfg.frame_source,
                    self.cfg.frame_source,
                )
            source: framesource.FrameSource = framesource.PushSource(
                cameramod.JPEG_SINK
            )
        else:
            source = framesource.build(self.cfg.frame_source)
        self.frames_store = framesource.FrameStore(source, self.clock)
        self.poller = framesource.FramePoller(self.frames_store)
        self.camera: cameramod.CameraService | None = None
        if self.cfg.camera_enabled:
            self.camera = cameramod.CameraService(
                cameramod.CameraConfig(
                    lores_fps=self.cfg.camera_lores_fps,
                    jpeg_fps=self.cfg.camera_jpeg_fps,
                    jpeg_quality=self.cfg.camera_jpeg_quality,
                    stall_s=self.cfg.camera_stall_s,
                    first_frame_grace_s=self.cfg.camera_first_frame_grace_s,
                ),
                self.clock,
                store=self.frames_store,
                backend_factory=camera_backend,
            )
        #: The motion system, when there is one. `None` on this box and on
        #: any body that has not started a `MovementManager`, which is why
        #: `status.motion` is `unknown` and `motion_detail` is ABSENT rather
        #: than zero. Task 38 D.1 lifted the motion package and its health
        #: surface; D.2 and D.3 are what set this, when the gaze consumer and
        #: `pose` out give the tick something to do. Typed loosely on purpose:
        #: anything with `.health.state()` and `.health.detail()` satisfies
        #: the only thing this module asks of it.
        self.motion: Any = None
        link_kwargs = {"state": self.state}
        if connect is not None:
            link_kwargs["connect"] = connect
        self.link = BrainLink(self.cfg, self.clock, **link_kwargs)
        self.status = StatusReporter(self.cfg, self.health, self.link.send)
        self.http_server = None
        self._http_error: str | None = None
        self._stopped = threading.Event()
        self._clock_watch = threading.Thread(
            target=self._watch_clock, name="body-clock", daemon=True
        )

    # -- what the status frame and the local surface read -------------------

    def health(self) -> dict:
        """The seven fields of contract 3.10, and where each one comes from.

        `audio` is `unknown` and will stay `unknown` until slice 3 opens it.
        That is not a placeholder: this app opens no audio, so it has not
        looked, and "a checker that could not run reports unknown, never ok"
        is the rule the enum exists for.

        `motion` now has a real checker -- a fault counter, sends attempted
        against sends acknowledged, and a stall watch on both the tick and
        the send path (task 38 D.1, `body/motion/health.py`) -- but only once
        a `MovementManager` has been started and `self.motion` set. Until
        then it reports `unknown` and `motion_detail` is absent, for exactly
        the reason the camera's is: a body with no motion system has no fault
        count, and a zero would read as "looked, found nothing wrong".

        `camera` now has one that watches a pipeline rather than a file
        (brief C.4), and it reports `unknown` in the two cases where nothing
        has looked: the camera is off, or GStreamer is not importable here.
        `camera_detail` is the optional object contract 3.10 gained on
        2026-09-14, and it is ABSENT -- not empty -- when there is no camera.
        """
        health = {
            "app_version": self.version,
            "uptime_s": self.clock.uptime_s(),
            "brain_reachable": self.link.connected,
            "camera": (
                self.camera.state()
                if self.camera is not None
                else self.frames_store.camera_state(self.cfg.camera_stale_s)
            ),
            "audio": "unknown",
            "motion": (
                "unknown" if self.motion is None else self.motion.health.state()
            ),
            "reconnects": self.link.stats.reconnects,
        }
        if self.camera is not None:
            health["camera_detail"] = self.camera.health.detail()
        if self.motion is not None:
            health["motion_detail"] = self.motion.health.detail()
        return health

    def snapshot(self) -> dict:
        writer = self.journal_writer
        return {
            "app": self.name,
            "version": self.version,
            "pid": os.getpid(),
            "health": self.health(),
            "clock": self.clock.snapshot(),
            "link": self.link.snapshot(),
            "camera": self.frames_store.snapshot(self.cfg.camera_stale_s),
            "camera_pipeline": None if self.camera is None else self.camera.snapshot(),
            "journal": {
                "identifier": self.cfg.syslog_identifier,
                "socket": self.cfg.journal_socket,
                "degraded": writer.degraded if writer else None,
                "degraded_reason": writer.degraded_reason if writer else None,
                "sent": writer.sent if writer else None,
                "fell_back": writer.fell_back if writer else None,
            },
            "http": {
                "port": self.cfg.http_port,
                "keepalive": self.cfg.http_keepalive,
                "bound": self.http_server is not None,
                "error": self._http_error,
                "routes": list(httpapi.ROUTES),
            },
            "status_frame": self.status.last_frame,
            "config": self.cfg.masked_summary(),
        }

    # -- the clock watcher --------------------------------------------------

    def _watch_clock(self) -> None:
        """Log every step of the wall clock, with its size.

        One line per step, and the +5 h 21 m one will appear in the journal of
        every boot that follows a power cut. That line is the evidence a
        reader needs to know which of the timestamps around it mean anything.
        """
        while not self._stopped.is_set():
            try:
                step = self.clock.poll()
                if step is not None:
                    log.warning(
                        "wall clock stepped by %+.3fs (%s -> %s); monotonic "
                        "timestamps are unaffected, wall_clock_synced=%s",
                        step.delta_s,
                        clockmod.iso_ms_from_epoch(step.from_wall_s),
                        clockmod.iso_ms_from_epoch(step.to_wall_s),
                        self.clock.wall_clock_synced(),
                    )
            except Exception:  # noqa: BLE001 -- a clock read is not an app exit
                pass
            self._stopped.wait(max(0.05, self.cfg.tick_s))

    # -- lifecycle ----------------------------------------------------------

    def start(self) -> None:
        log.info(
            "%s %s starting: pid=%d python=%s",
            self.name,
            self.version,
            os.getpid(),
            ".".join(str(p) for p in __import__("sys").version_info[:3]),
        )
        log.info("config: %s", self.cfg.masked_summary())
        if self.journal_writer is not None and self.journal_writer.degraded:
            log.warning(
                "journald socket unavailable (%s): these lines are going to "
                "stdout, where the daemon re-emits them under ITS identity "
                "(results 37 B.1.2). journalctl -t %s will find nothing.",
                self.journal_writer.degraded_reason,
                self.cfg.syslog_identifier,
            )
        try:
            self.http_server, _ = httpapi.serve(self)
            log.info(
                "local surface on %s:%d (%s)",
                self.cfg.http_host,
                self.cfg.http_port,
                ", ".join(httpapi.ROUTES),
            )
        except OSError as exc:
            # Port 8765 taken means the old app is still up (B.1.5). Say so
            # and keep running: an app that exits is not restarted.
            self._http_error = f"{type(exc).__name__}: {exc}"
            log.error(
                "could not bind %s:%d (%s) -- is the old app still running? "
                "Carrying on with no local surface.",
                self.cfg.http_host,
                self.cfg.http_port,
                self._http_error,
            )
        if self.camera is not None:
            if self.cfg.old_app_camera.get(configmod.ENV_OWN_CAMERA):
                # Not an error: the daemon runs one app at a time, so only one
                # of the two can be holding v4l2. It is written down because
                # the day that stops being true it is "a camera nobody owns"
                # (docs/rules/body-camera.md section 1).
                log.info(
                    "the old app's %s is %r in %s; the shell owns the camera "
                    "while it is the current app, and the daemon runs one app "
                    "at a time.",
                    configmod.ENV_OWN_CAMERA,
                    self.cfg.old_app_camera[configmod.ENV_OWN_CAMERA],
                    self.cfg.env_file,
                )
            self.camera.start()
        self.poller.start()
        self._clock_watch.start()
        self.link.start()
        self.status.start()

    def wait(self) -> None:
        """Block until `stop()`. The process lives here."""
        while not self._stopped.is_set():
            self._stopped.wait(1.0)

    def stop(self) -> None:
        """Idempotent, because it is called twice on the normal path.

        The daemon sends SIGINT (`09-manager-restart.txt`); the handler stops
        the shell, `wait()` returns, and `main()`'s `finally` stops it again.
        Without this guard the second call logs AFTER the journal socket has
        been closed, so the last line of every clean run fell back to stdout
        -- where the daemon re-emits it under its own identity, which is
        exactly the thing this app exists to stop doing. Caught by the
        installed-wheel smoke run, not by a unit test.
        """
        if self._stopped.is_set():
            return
        log.info("%s stopping (uptime %.1fs)", self.name, self.clock.uptime_s())
        self._stopped.set()
        self.status.stop()
        self.link.stop()
        self.poller.stop()
        if self.camera is not None:
            self.camera.stop()
        if self.http_server is not None:
            try:
                self.http_server.shutdown()
                self.http_server.server_close()
            except Exception:  # noqa: BLE001
                pass
        if self.journal_writer is not None:
            self.journal_writer.close()
