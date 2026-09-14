"""The shell, assembled: five parts, one process, and nothing that exits.

    config      what the robot's `.env` and the environment say (config.py)
    journal     lines under this app's OWN identifier (journal.py)
    clock       CLOCK_MONOTONIC, and an opinion about the wall clock (clock.py)
    frames      the JPEG source and the sequence (framesource.py)
    link        the /robot socket, verified and backed off (link.py)
    http        latest.jpg with the new headers, and the way back (httpapi.py)

WHAT IT DOES NOT TOUCH, ON PURPOSE

  No `reachy_mini` import, no SDK client, no motors, no ALSA, no camera
  device, no tracker. Task 37 B.3: "running the shell instead of the old app
  is a measurement window, not a switch." The daemon takes the robot lock
  before it spawns any app, so the lock is held either way; this app simply
  never uses what the lock protects.

  The consequence to say out loud, because it is the whole cost of the
  window: while this app is the current app, the robot does not listen, does
  not speak, does not move and does not see. Everything the old app does is
  off. That is what makes the measurement clean and it is why the slice ends
  with the old app running again.
"""

from __future__ import annotations

import logging
import os
import threading

from .. import frames as protocol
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
        self.frames_store = framesource.FrameStore(
            framesource.build(self.cfg.frame_source), self.clock
        )
        self.poller = framesource.FramePoller(self.frames_store)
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

        `audio` and `motion` are `unknown` and will stay `unknown` for the
        whole of slice 1. That is not a placeholder: this app opens neither,
        so it has not looked, and "a checker that could not run reports
        unknown, never ok" is the rule the enum exists for. Slice 3 gives
        `audio` a real checker, slice 4 gives `camera` one that watches a
        pipeline rather than a file.
        """
        return {
            "app_version": self.version,
            "uptime_s": self.clock.uptime_s(),
            "brain_reachable": self.link.connected,
            "camera": self.frames_store.camera_state(self.cfg.camera_stale_s),
            "audio": "unknown",
            "motion": "unknown",
            "reconnects": self.link.stats.reconnects,
        }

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
        if self.http_server is not None:
            try:
                self.http_server.shutdown()
                self.http_server.server_close()
            except Exception:  # noqa: BLE001
                pass
        if self.journal_writer is not None:
            self.journal_writer.close()
