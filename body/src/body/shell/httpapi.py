"""The local surface: `latest.jpg` with a frame timestamp, and the way back.

WHAT IS NEW, AND WHY IT IS THE POINT OF THE SLICE

  results 31 C.5.2, quoted in contract 4.10.4: "The Pi puts no frame
  timestamp on the wire. The full response header set is `Server, Date,
  Content-Type, Content-Length, Cache-Control, ETag` -- **no
  `Last-Modified`** -- and `ETag` is `"<boot salt>-j<encoder sequence>"`, a
  counter, not a clock." Verified again on 2026-09-14 in results 37 B.1.5
  against the live endpoint: those six headers and nothing else.

  Because of that, `ts - frame_ts` (perception's latency) and `arrival - ts`
  (the link's) cannot be separated today. This route is the change that lets
  them be.

THE HEADERS THIS ROUTE ADDS

    X-Frame-Seq: 41207            the monotonic capture counter, = ETag's -j
    X-Frame-Ts-Mono: 91234.512345 CLOCK_MONOTONIC seconds at capture
    X-Frame-Age-Ms: 7.412         now - capture, at the instant of the reply
    X-Clock-Synced: 0 | 1         has this Pi's wall clock ever synced
    X-Frame-Ts: 2026-09-14T...Z   wall-clock capture time, ONLY when synced
    X-Body-Uptime-S: 412.601      process uptime, monotonic

  `X-Frame-Age-Ms` is the one a consumer should prefer, and it is why the
  monotonic clock is not a limitation here. The reader knows its OWN wall
  clock; capture-in-the-reader's-frame is `arrival - age`, and that needs no
  agreement between the two machines at all. `X-Frame-Ts` is the convenience,
  and it is absent -- not wrong, absent -- exactly when the Pi does not know
  what time it is, which is the first hours after every power cut
  (results 37 B.1.5: no RTC, a +5 h 21 m step five minutes into this boot).

WHAT IS DELIBERATELY UNCHANGED

  * `ETag` keeps the `"<salt>-j<seq>"` shape and `If-None-Match` still
    answers 304, because perception's `HeadFetcher` is built on both
    (`perception/ingest_head.py` `parse_etag`, `fetch`), and slice 1 must not
    make perception's ingest need a change to keep working.
  * 503 is the no-frame answer, because perception already reads 503 as
    `DARK`, "the app is up, the pipeline is not" -- not as an error.
  * HTTP/1.0 by default, which is what `BaseHTTPRequestHandler` speaks and
    therefore what the old debug server spoke. perception PROBES the
    connection mode on the first response (`_note_connection`) and would
    silently switch to persistent connections against an HTTP/1.1 server --
    changing the link measurement and the timestamp in the same window.
    `BODY_HTTP_KEEPALIVE=1` turns it on deliberately, for its own measurement.
  * Only GET. The old app's debug API had emotion, look, stop and audio
    routes that moved the robot; this slice serves none of them, because
    "nothing it does yet changes what the robot does" (task 37 Part B.3).

THE ONE ROUTE THAT CHANGES ANYTHING

  `POST /app/restart-previous` is the way back (brief item 7). It is POST so
  that nothing which merely READS this server -- a browser, a poller, a
  health check -- can trip it, and it spawns a detached helper because the
  first thing that helper does is stop this app. See `wayback.py`.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger("body.http")

ROUTES = (
    "GET  /camera/latest.jpg",
    "GET  /status",
    "GET  /healthz",
    "POST /app/restart-previous",
)


def _default_spawn(argv: list[str]) -> int:
    """Detached, with both streams on /dev/null. See wayback.py's docstring."""
    proc = subprocess.Popen(  # noqa: S603 -- argv is built here, never from the request
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    )
    return proc.pid


class BodyHTTPServer(ThreadingHTTPServer):
    """Threaded so one slow poll cannot block the next, and the status read."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler_cls, app) -> None:
        self.app = app
        super().__init__(address, handler_cls)


def make_handler(app):
    """Bind the handler class to one app instance (one per server)."""

    class Handler(BaseHTTPRequestHandler):
        server_version = f"hexapod-body/{app.version}"
        protocol_version = "HTTP/1.1" if app.cfg.http_keepalive else "HTTP/1.0"

        # -- plumbing -------------------------------------------------------

        def log_message(self, fmt: str, *args) -> None:  # noqa: A003
            # The default writes to stderr, which the daemon re-emits at
            # WARNING under its own identity (B.1.2). Ours goes to the
            # journal, under ours, at DEBUG: an 8 Hz poll is not news.
            log.debug("http %s", fmt % args)

        def _send(self, status: int, headers: dict[str, str], body: bytes | None) -> None:
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            if body is not None:
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body is not None and self.command != "HEAD":
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def _json(self, status: int, payload: dict) -> None:
            body = json.dumps(payload, indent=1, sort_keys=True).encode("utf-8")
            self._send(status, {"Content-Type": "application/json"}, body)

        # -- the frame headers ----------------------------------------------

        def _frame_headers(self, frame, seq: int) -> dict[str, str]:
            clock = app.clock
            now = clock.mono()
            synced = clock.wall_clock_synced()
            headers = {
                "Cache-Control": "no-cache",
                "ETag": app.frames_store.etag(seq),
                "X-Frame-Seq": str(seq),
                "X-Clock-Synced": "1" if synced else "0",
                "X-Body-Uptime-S": f"{clock.uptime_s():.3f}",
            }
            if frame is not None:
                headers["X-Frame-Ts-Mono"] = f"{frame.mono_s:.6f}"
                headers["X-Frame-Age-Ms"] = f"{(now - frame.mono_s) * 1000.0:.3f}"
                iso = clock.iso_at(frame.mono_s)
                if iso is not None:
                    headers["X-Frame-Ts"] = iso
            return headers

        # -- the routes ------------------------------------------------------

        def do_GET(self) -> None:  # noqa: N802 -- BaseHTTPRequestHandler's name
            path = self.path.partition("?")[0]
            if path == "/camera/latest.jpg":
                return self._camera()
            if path in ("/status", "/"):
                return self._json(200, app.snapshot())
            if path == "/healthz":
                # Deliberately content-free and always 200 while the process
                # is up: this route answers "is there an app at all", which is
                # the question B.1.7's four-part "it worked" starts with.
                return self._json(200, {"ok": True, "app": app.name, "version": app.version})
            return self._json(404, {"error": f"Unknown path: {self.path}", "routes": list(ROUTES)})

        def do_HEAD(self) -> None:  # noqa: N802
            return self.do_GET()

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.partition("?")[0]
            if path == "/app/restart-previous":
                return self._restart_previous()
            return self._json(404, {"error": f"Unknown path: {self.path}", "routes": list(ROUTES)})

        def _camera(self) -> None:
            frame = app.frames_store.latest()
            if frame is None:
                headers = self._frame_headers(None, app.frames_store.seq)
                headers["Content-Type"] = "application/json"
                payload = json.dumps(
                    {
                        "error": "no frame",
                        "camera": app.frames_store.camera_state(app.cfg.camera_stale_s),
                        "source": app.frames_store.source.describe(),
                        "why": (
                            "the daemon runs --no-media and owns no camera tee; "
                            "set BODY_FRAME_SOURCE to point at one"
                        ),
                    },
                    indent=1,
                ).encode("utf-8")
                return self._send(503, headers, payload)

            headers = self._frame_headers(frame, frame.seq)
            if self.headers.get("If-None-Match", "").strip() == headers["ETag"]:
                return self._send(304, headers, None)
            headers["Content-Type"] = "image/jpeg"
            return self._send(200, headers, frame.data)

        def _restart_previous(self) -> None:
            argv = [
                sys.executable,
                "-m",
                "body.shell.wayback",
                "--base",
                app.cfg.daemon_base,
                "--app",
                app.cfg.previous_app,
            ]
            log.warning(
                "way back requested over HTTP: stopping this app and starting %r",
                app.cfg.previous_app,
            )
            try:
                pid = app.spawn(argv)
            except Exception as exc:  # noqa: BLE001 -- report it, do not die of it
                log.error("way back could not be spawned: %s", exc)
                return self._json(500, {"error": f"{type(exc).__name__}: {exc}"})
            return self._json(
                202,
                {
                    "accepted": True,
                    "helper_pid": pid,
                    "will_start": app.cfg.previous_app,
                    "daemon": app.cfg.daemon_base,
                    "note": "this app is about to be stopped by the daemon",
                },
            )

    return Handler


def serve(app) -> tuple[BodyHTTPServer, threading.Thread]:
    """Bind and serve in a daemon thread. Raises if the port is taken.

    A refused bind IS worth failing the start for, and only here: port 8765
    is free the moment the old app stops (B.1.5), so a bind failure means the
    old app is still running -- in which case the robot has an app, this one
    should not pretend to be it, and the honest answer is to say so loudly.
    The caller decides what to do about it; `main.py` logs it and carries on
    with no local surface rather than exiting, because an app that exits is
    not restarted.
    """
    server = BodyHTTPServer((app.cfg.http_host, app.cfg.http_port), make_handler(app), app)
    thread = threading.Thread(target=server.serve_forever, name="body-http", daemon=True)
    thread.start()
    return server, thread


DEFAULT_SPAWN = _default_spawn
