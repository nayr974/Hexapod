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
    X-Frame-Intake-Ms: 0.048      capture -> the frame entered the CACHE, ON
                                  THE PI. The boundary the age alone lacked;
                                  `age - intake` is the cache dwell.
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
    * `X-Frame-Age-Ms`, `X-Frame-Intake-Ms` and `X-Frame-Interval-Ms` are
      DURATIONS, both ends measured on the Pi's one clock. They cross the
      wire as numbers of milliseconds, which is a quantity that means the
      same thing on both machines. They carry no cross-host assumption at
      all. **A duration is the only thing on this response that may be
      combined with anything measured on gx10-1.** `X-Frame-Ts-Mono` and
      `X-Frame-Ts` are INSTANTS on the Pi and must never be differenced
      against gx10-1's clock, monotonic or wall -- see the bullets either
      side of this one, which is where window 2's surviving lesson lives.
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

  THE SPLIT. THE FIRST FORMULA WAS MEASURED AND WAS NOT A QUANTITY, SO THE
  ARITHMETIC IS WRITTEN OUT HERE RATHER THAN LEFT TO LOOK OBVIOUS.

  What slice 2 shipped, and what this docstring used to say, was

      transport_ms = fetch_ms - X-Frame-Age-Ms          <- WRONG. Do not.

  Measured on the robot 08:11:34-08:14:11Z on 2026-09-14 (results 38 C.3,
  second window, n=200): **p50 -65.618 ms**, p95 +6.550, max +11.630. A
  distribution straddling zero is the instrument saying the model is wrong,
  not the robot misbehaving, and it was cheap only because the dwell happened
  to be large.

  The model assumed the intervals nest, capture -> headers -> arrival. They
  do not. `X-Frame-Age-Ms` is the age of a CACHED frame: the store keeps the
  newest frame and serves whatever is in hand, so the age carries however
  long that frame sat waiting to be asked for, and that wait is no part of
  the asking request's latency. The age and the fetch OVERLAP; neither
  contains the other; subtracting them means nothing.

  `X-Frame-Intake-Ms` is the boundary that was missing. It ends exactly where
  the cache begins, so the age splits in two and the pieces nest:

      capture --[intake]--> available --[dwell]--> headers built
                                                  |
                     request sent --------[fetch]-+------------> done
                     (gx10-1's clock alone)

      intake_ms = X-Frame-Intake-Ms                      (the Pi's clock)
      dwell_ms  = X-Frame-Age-Ms - X-Frame-Intake-Ms     (the Pi's clock)
      fetch_ms  = arrival - request_sent                 (gx10-1's clock)

      X-Frame-Age-Ms == intake_ms + dwell_ms, exactly and by construction.

  Each of the three is a subtraction WITHIN one host; the only residual
  assumption is that two quartz oscillators agree to parts per million over a
  100 ms window. `intake` and `dwell` partition the age; `fetch` is beside
  them, not inside them.

  THE DWELL IS DERIVED AND IS NOT SENT, deliberately. It is built from the
  same two instants the age and the intake already carry, and a quantity
  spelled twice on one response is a quantity that can disagree with itself
  (contract 3.10's own rule). The subtraction is written above so that the
  next reader does not re-derive it the other way round -- which is exactly
  how the negative number above came to exist.

  WHAT MAY AND MAY NOT BE ADDED TO `fetch_ms`. The Pi's three durations and
  gx10-1's one meet at "headers built", and that instant falls INSIDE the
  fetch, so the end-to-end staleness is bounded rather than known:

      staleness at the first byte  = X-Frame-Age-Ms                 (exact)
      staleness when the body is in hand:
          X-Frame-Age-Ms  <  it  <  X-Frame-Age-Ms + fetch_ms

  and `transport` is STILL not separable from `serve` by subtraction on this
  response: nothing here marks when the reply left the Pi. What the intake
  buys is not the transport. It is that the 80.226 ms p50 staleness measured
  in window 2 can now be told apart from the camera that produced it.

  WHAT `X-Frame-Intake-Ms` DOES NOT INCLUDE, said here because otherwise it
  will be reported as the camera's latency. Its START is `X-Frame-Ts-Mono`,
  which is the instant THIS PROCESS took the bytes off the appsink
  (`camera.Sample.mono_s`) -- not the sensor's exposure. Sensor -> ISP ->
  encoder -> appsink is real, is the larger part, and is NOT in this number;
  recovering it needs `base_time + buffer PTS`, arithmetic that has never
  been run on this hardware (see `camera.Sample`). So the intake is a LOWER
  BOUND on capture->available, exact for the handoff the shell owns and blind
  to the pipeline GStreamer owns. Expect a small value -- it is a memory
  copy, two locks and a dataclass. A small value means "the shell's handoff
  is cheap", never "the camera is instant".

  perception's OWN derivation is unchanged and still uses the age, not the
  intake. Contract 4.10.4 wants an ISO `frame_ts` on the gaze frame, on the
  brain's clock; the way to get one with no Pi clock in it at all is
  `frame_ts = arrival_wall_on_gx10_1 - X-Frame-Age-Ms`, which is gx10-1's own
  wall clock minus a duration. `X-Frame-Ts` is a cross-check, never the
  source. The age is the right term there BECAUSE it is the full staleness:
  perception wants when the photons were, not how the Pi spent the interval.

  ON A 304, AND ON A 503. A 304 carries the age and the intake of the frame
  the reader ALREADY HAS: both are properties of that frame, both are
  well-defined, and the dwell derived from them is that frame's dwell -- but
  it belongs to no round trip, because no frame was transferred. It must not
  be combined with this request's `fetch_ms`. They are emitted anyway, and
  emitted together, because suppressing one of a pair whose whole value is
  their difference would leave a reader deriving a dwell from a missing term.
  A 503 has no frame at all, so it carries neither, along with no
  `X-Frame-Ts-Mono` and no `X-Frame-Interval-Ms`.

  UNTESTED UNTIL THE NEXT WINDOW. Everything above is exercised on gx10-1
  with a fake clock and a file source. The intake on the CAMERA's path -- the
  capture instant stamped on a GStreamer thread, `offer` running on that same
  thread a moment later -- has never run on real GStreamer, because gx10-1
  has no `gi` and no camera (C.0). What the next window confirms is the sign
  and the identity, on live responses: `intake >= 0`, `dwell >= 0`, and
  `intake + dwell == age` on every one.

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


#: `serve_forever`'s wake-up interval, and therefore the WORST CASE of
#: `shutdown()` -- the loop checks the shutdown flag once per interval, so a
#: stop waits up to one of these for the serve thread to notice.
#:
#: CPython's default is 0.5 s, which is exactly the shell's whole `http`
#: teardown bound (`shell/app.py TEARDOWN_BOUNDS_S`), so a stop that happened
#: to arrive just after a wake-up was abandoned at its bound for no reason
#: other than the default. 0.1 s is a wake-up on an idle thread ten times a
#: second -- a `select` that returns nothing, costing nothing measurable --
#: and it turns the http step from marginal into 5x inside its bound.
#: Measured on gx10-1, 2026-09-15: the step was reported OVERRAN at 0.5 s
#: before this line and `ok in ~0.1s` after it.
SHUTDOWN_POLL_S = 0.1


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
            """The `X-` set, and the boundary that makes the split nest.

            `X-Frame-Age-Ms` is read HERE, one call before the body is
            written, so it is capture -> first byte and the ~200 KB write
            falls outside it. `X-Frame-Intake-Ms` was read on the frame's own
            thread when the frame entered the store, so it does not move
            between requests: the age varies per request, the intake does not,
            and their difference is the cache dwell. The module docstring
            carries the arithmetic; do not re-derive it here.

            The intake is omitted, not defaulted to zero, when the frame does
            not carry one -- a `Frame` that `FrameStore.offer` did not build.
            A zero would be a measurement.
            """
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
                if frame.intake_ms is not None:
                    headers["X-Frame-Intake-Ms"] = f"{frame.intake_ms:.3f}"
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
                        else "this app has no camera service: BODY_CAMERA is "
                        "ON by default since task 40 B.1, so something set "
                        "BODY_CAMERA=0 -- unset it, or point BODY_FRAME_SOURCE "
                        "at a directory. The daemon runs --no-media and owns "
                        "no camera tee, so nothing else is serving one"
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


def serve(app) -> tuple[list[BodyHTTPServer], list[dict]]:
    """Bind each configured address and serve each in its own daemon thread.

    ONE SOCKET PER ADDRESS, BECAUSE THE SURFACE NO LONGER BINDS A WILDCARD.
    Through slice 4 this bound `0.0.0.0`, which put `/camera/latest.jpg` -- a
    live picture of Ryan's room -- and `POST /app/restart-previous`, the route
    that stops this app, on the Pi's LAN address with no authentication.
    `config.DEFAULT_HTTP_HOSTS` is now loopback and the head link, and a
    `ThreadingHTTPServer` binds one address, so there are two of them.

    WHICH FAILURES ARE FATAL, AND WHY THE OLD REASON NO LONGER COVERS IT.
    The rule this function used to state was: "port 8765 is free the moment
    the old app stops (B.1.5), so a bind failure means the old app is still
    running". That reasoning is about a PORT CONFLICT, which was the only way
    a wildcard bind could fail. Binding a named interface address adds a
    second failure the rule was never written for -- **the head link being
    down when the shell starts** -- and under the old rule a robot with an
    unplugged or unconfigured eth1 would have had no app at all. An
    unreachable HTTP port is an inconvenience; a robot with no app is an
    outage, and the exchange would have been strictly the wrong way round.

    So the two failures are separated, and the split follows what each one
    means:

      * THE FIRST ADDRESS (`config.HTTP_LOOPBACK`) IS REQUIRED. Loopback is up
        on any Linux box that booted, so its bind can only fail for the
        original reason -- something already holds the port -- and that still
        means the old app is running, this app should not pretend to be it,
        and the honest answer is to say so loudly. `EADDRNOTAVAIL` on
        loopback would mean a networking stack so broken that the brain link
        is not going to work either.
      * EVERY OTHER ADDRESS IS BEST-EFFORT. A refused head-link bind is
        recorded, logged at ERROR and put on `/status` under
        `http.bind_errors`, and the shell goes on serving on loopback. The
        camera feed is then dark to perception and the brain, which is
        visible on both sides within a poll -- and the robot still has an app,
        still speaks, still moves, and still has its way back.

    Raises `OSError` only for the first address. The caller (`app.start()`)
    logs it and carries on with no local surface rather than exiting, because
    an app that exits is not restarted.
    """
    servers: list[BodyHTTPServer] = []
    bound: list[dict] = []
    handler_cls = make_handler(app)
    for index, host in enumerate(app.cfg.http_hosts):
        try:
            server = BodyHTTPServer((host, app.cfg.http_port), handler_cls, app)
        except OSError as exc:
            if index == 0:
                # Close whatever is already up: half a surface with no owner
                # is worse than none, and `app.start()` is about to be told.
                for opened in servers:
                    opened.server_close()
                raise
            log.error(
                "could not bind %s:%d (%s: %s) -- is the head link up? "
                "Carrying on: the local surface is serving on %s and the "
                "camera route is dark to perception and the brain until the "
                "link comes back. /status carries it under http.bind_errors.",
                host,
                app.cfg.http_port,
                type(exc).__name__,
                exc,
                ", ".join(row["host"] for row in bound),
            )
            bound.append(
                {"host": host, "bound": False, "error": f"{type(exc).__name__}: {exc}"}
            )
            continue
        thread = threading.Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": SHUTDOWN_POLL_S},
            name=f"body-http-{host}",
            daemon=True,
        )
        thread.start()
        servers.append(server)
        bound.append({"host": host, "bound": True, "error": None})
    return servers, bound


DEFAULT_SPAWN = _default_spawn
