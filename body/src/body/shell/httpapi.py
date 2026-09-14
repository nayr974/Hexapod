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
    X-Frame-Ts-Mono: 91234.512345 the PI's CLOCK_MONOTONIC at capture
    X-Frame-Age-Ms: 7.412         capture -> this reply, measured ON THE PI
    X-Frame-Interval-Ms: 128.004  capture -> capture, this frame and the last
    X-Clock-Synced: 0 | 1         has this Pi's wall clock ever synced
    X-Frame-Ts: 2026-09-14T...Z   wall-clock capture time, ONLY when synced
    X-Body-Uptime-S: 412.601      process uptime, monotonic

WHOSE CLOCK EACH STAMP IS ON, AND WHAT MAY BE SUBTRACTED FROM WHAT

  This is the part that decides whether task 37 C.2's split means anything,
  so it is written out rather than left to the reader.

    * `X-Frame-Ts-Mono` is the PI's `CLOCK_MONOTONIC`. It counts from the
      PI's boot. perception runs on gx10-1, whose monotonic clock counts
      from ITS boot. **The two share no epoch.**
      `arrival_on_gx10_1 - X-Frame-Ts-Mono` is NOT a duration: it is two
      unrelated numbers subtracted, and it produces a confident figure that
      looks like milliseconds and is not one. Nothing may difference this
      header against any clock reading taken on another machine. It is here
      so that two readings of it -- successive frames -- can be differenced,
      and for nothing else.
    * `X-Frame-Age-Ms` and `X-Frame-Interval-Ms` are DURATIONS, both ends
      measured on the Pi's one clock. They cross the wire as numbers of
      milliseconds, which is a quantity that means the same thing on both
      machines. They carry no cross-host assumption at all.
    * `X-Frame-Ts` is the Pi's WALL clock, and it is absent unless
      `X-Clock-Synced` is 1. What the flag licenses is narrow: it says this
      Pi has synchronised at least once, so the stamp is not the hours-wrong
      pre-sync value (results 37 B.1.5 measured a +5 h 21 m step five minutes
      into a boot). It does NOT license using this stamp for the C.2 split.
      Differencing it against gx10-1's wall clock assumes the two hosts'
      clocks agree, and they agree only to whatever NTP gives a WiFi Pi with
      no RTC -- tens of milliseconds, which is the same order as the whole
      quantity being measured. A number built that way would read as measured
      and would be a measurement of the two clocks' disagreement.

  THE SPLIT, DONE WITHOUT ANY CROSS-HOST ASSUMPTION. Today `fetch` conflates
  the Pi's own capture-to-serve latency with the network transfer:
  results 31 C.5 gives fetch p50 18.837 / p95 28.023 / max 43.340 ms over
  n=600, perception frame->document 12.51 ms p50 empty and 16.01 ms with a
  person, total p50 31.350 / p95 40.771 / max 56.004. Splitting fetch is the
  point of window 1, and it needs only durations:

      pi_side_ms      = X-Frame-Age-Ms                  (measured on the Pi)
      fetch_ms        = arrival - request_sent          (measured on gx10-1)
      transport_ms    = fetch_ms - pi_side_ms           (a difference of two
                                                         durations, not of
                                                         two clock readings)

  Every term is a subtraction within one host. The only residual assumption
  is that two quartz oscillators do not differ by a material fraction over a
  40 ms window, which is parts per million.

  Two caveats, stated because a caveat nobody wrote down is a number nobody
  can check. (1) `X-Frame-Age-Ms` is taken when the headers are BUILT, so the
  ~200 KB body write to the socket falls into `transport_ms`, not into
  `pi_side_ms`; the split is therefore capture->first-byte versus
  first-byte->done, which is the honest description of it. (2) On a 304 there
  is no new frame, so the age is of the frame the reader already has and
  belongs to no round trip.

  perception's OWN derivation should use the same rule. Contract 4.10.4 wants
  an ISO `frame_ts` on the gaze frame, on the brain's clock; the way to get
  one with no Pi clock in it at all is
  `frame_ts = arrival_wall_on_gx10_1 - X-Frame-Age-Ms`, which is gx10-1's own
  wall clock minus a duration. `X-Frame-Ts` is a cross-check, never the source.

  WHAT IS MEASURABLE WITH NO ASSUMPTION WHATSOEVER, and it may be the honest
  headline: `X-Frame-Interval-Ms` is the Pi's true capture-to-capture
  interval. A consumer cannot compute it -- a poller that answers 304, drops
  a poll or runs slower than the branch never sees the frames in between, so
  its own arrival deltas measure its polling, not the camera. At
  `RRROBOT_JPEG_FPS`'s 8 (measured 7.8 Hz, results 34) the expected value is
  ~128 ms, and its spread is the rate cap being probabilistic rather than
  paced (`identity drop-probability`, not a clock).

WHAT IS DELIBERATELY UNCHANGED

  * The SIX headers perception already parses are untouched, in name, in
    value and in shape: `Server, Date, Content-Type, Content-Length,
    Cache-Control, ETag`. Everything this slice adds is an `X-` header
    beside them. A v1 reader -- today's perception, unchanged -- sees
    precisely what it saw before, ignores the additions, and measures what
    it measured before; that is the test
    `test_a_v1_reader_sees_exactly_the_six_headers_it_parsed_before`.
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
                if frame.interval_ms is not None:
                    headers["X-Frame-Interval-Ms"] = f"{frame.interval_ms:.3f}"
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
                # The SAME health value the status frame carries, read from the
                # same place. Two spellings of "is the camera well" on two
                # surfaces is a disagreement waiting to be found by whoever is
                # debugging at the time.
                health = app.health()
                body = {
                    "error": "no frame",
                    "camera": health["camera"],
                    "source": app.frames_store.source.describe(),
                    "why": (
                        "the camera is starting: the device reopen takes about "
                        "29 s after an app switch (results 37 C.9), and 503 is "
                        "what perception reads as DARK until then"
                        if app.camera is not None
                        else "the daemon runs --no-media and owns no camera tee; "
                        "set BODY_CAMERA=1, or BODY_FRAME_SOURCE to point at one"
                    ),
                }
                if "camera_detail" in health:
                    body["camera_detail"] = health["camera_detail"]
                payload = json.dumps(body, indent=1).encode("utf-8")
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
