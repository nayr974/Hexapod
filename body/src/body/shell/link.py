"""The brain link: connect, verify, back off, and never exit.

THE ONE FAULT THIS SLICE EXISTS TO FIX (REWRITE-PLAN 6.6, results 37 B.1.5)

  The deployed app exits about two minutes after start when the gateway is
  unreachable, "because its audio subprocess must complete the realtime
  handshake before the app's own debug API and camera path even bind; the
  whole robot goes dark when the brain host is down."

  What makes that fatal rather than annoying is on the daemon's side and was
  measured in B.1.5: **an app that exits is not restarted.** `monitor_process`
  sets DONE or ERROR, logs, releases the robot lock and stops; the unit's
  `Restart=on-failure` covers the DAEMON, not the app. And an app that exited
  cleanly is DONE, which makes `restart-current-app` answer 400 for ever
  (B.1.7) -- so the robot sits appless until someone POSTs `start-app`.

  Therefore: nothing in this file exits the process. Every failure path ends
  in a sleep and another attempt. `run()` catches `Exception` around the
  whole session, because an uncaught exception in a thread whose only job is
  reconnecting would leave a live process that never reconnects again, which
  is the same fault wearing a different hat.

THE BACKOFF AND THE ONE HAZARD IT ANSWERS (contract 2.4)

  250 ms doubling to a 5 s cap, reset on success -- `frames.next_backoff_s`,
  frozen in Part A, used here rather than re-spelled.

  `/robot` accepts the socket and THEN closes it 4401 on a bad token
  (`brain/body/server.py` `_authorized`, `bench/10/partB/00-token-carriers.md`
  section 4b). A body that reset its backoff on a successful HANDSHAKE would
  reconnect once a second for ever. So the reset is on a session that
  outlived `AUTH_FAIL_WINDOW_S` without a 4401, which is `frames.is_refusal`
  read the other way round.

HELLO, AND THE BRAIN THAT DOES NOT SEND IT YET

  Contract 2.0 makes `hello` the first frame on every connection and the body
  verifies `brain_id` before it sends anything. The DEPLOYED brain does not
  send it: v2 is not wired into `brain/body/server.py` (results 37 A.6 --
  `grep -rn 'body.v2' brain/src/` finds nothing, and A.6 says v2 goes live
  when the server path is wired and the brain is restarted). A body that
  BLOCKED on `hello` would therefore never speak to today's brain, and this
  slice is a measurement window against today's brain.

  So the wait is bounded by `hello_timeout_s` and its lapse is a logged,
  counted fact (`hello_missing`) on the status surface. When a `hello` does
  arrive it is verified in full, and a mismatch closes the socket without
  sending a frame -- the task 09 rollback's missing half.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field

from .. import frames
from . import wsclient

log = logging.getLogger("body.link")


@dataclass
class LinkStats:
    """What Part C.1 reads the reconnect behaviour out of without the journal."""

    attempts: int = 0
    connects: int = 0
    #: contract 3.10 `reconnects`: this process's reconnections.
    reconnects: int = 0
    refusals: int = 0
    identity_refusals: int = 0
    hello_seen: int = 0
    hello_missing: int = 0
    frames_in: int = 0
    frames_out: int = 0
    send_failures: int = 0
    last_error: str | None = None
    last_close_code: int | None = None
    #: Every delay this process has slept, in order. The backoff schedule is
    #: a claim about a sequence, so the sequence is recorded rather than
    #: inferred from timestamps in a log.
    delays: list[float] = field(default_factory=list)


class BrainLink(threading.Thread):
    """One socket at a time, for as long as the process lives."""

    def __init__(
        self,
        cfg,
        clock,
        *,
        state: frames.BodyState | None = None,
        connect=wsclient.connect,
        sleep=time.sleep,
        on_connect=None,
        on_disconnect=None,
        on_frame=None,
    ) -> None:
        super().__init__(name="body-brain-link", daemon=True)
        self.cfg = cfg
        self.clock = clock
        self.state = state if state is not None else frames.BodyState()
        if cfg.brain_id:
            self.state.expect(cfg.brain_id)
        self._connect = connect
        self._sleep = sleep
        self._on_connect = on_connect
        self._on_disconnect = on_disconnect
        #: Called with every inbound frame AFTER `frames.apply` has seen it,
        #: and only when `apply` acted on it. Task 38 D.6: the motion system
        #: needs the frames too, and it must not be a SECOND consumer of the
        #: protocol -- `frames.apply` stays the only writer of `BodyState` and
        #: this hook gets a frame that has already been applied. Wrapped at
        #: the call site: a consumer that raises must not drop the socket.
        self._on_frame = on_frame
        self._stopping = threading.Event()
        self._ws: wsclient.WebSocket | None = None
        self._ws_lock = threading.Lock()
        self.stats = LinkStats()
        self.connected = False
        self.backoff_s: float | None = None
        self.brain_identity: dict[str, str] | None = None
        #: Contract 2.0/invariant 15: "the brain identifies itself before the
        #: body speaks". Until `hello` has been accepted -- or its deadline
        #: has passed, which is how a v1 brain is tolerated -- `send` refuses.
        self._hello_ok = False
        self._hello_deadline: float | None = None
        self._hello_lapsed = False

    # -- the public surface -------------------------------------------------

    def may_speak(self) -> bool:
        """Has the brain identified itself, or has its window passed?

        The deadline is checked HERE and not only in the receive loop,
        because the receive loop is BLOCKED in `recv()` between frames. The
        deployed brain sends its converge push (mood, mute, beeps, rest) and
        then nothing until something happens, so a body that only noticed the
        lapse on the next inbound frame would sit silent for hours -- with a
        live socket, a live status timer, and nothing on the wire.
        """
        if self._hello_ok:
            return True
        if self._hello_deadline is None:
            return False
        if self.clock.mono() < self._hello_deadline:
            return False
        if not self._hello_lapsed:
            self._hello_lapsed = True
            self.stats.hello_missing += 1
            log.warning(
                "no hello within %.1fs: the brain is speaking v1 (contract 2.0; "
                "v2 is not wired into brain/body/server.py yet). Carrying on, "
                "identity unverified.",
                self.cfg.hello_timeout_s,
            )
        return True

    def send(self, frame: dict) -> bool:
        """One frame out. False when there is no brain, which is not an error.

        Contract 2.6/invariant 18 in the direction that matters here: a
        status frame that could not be sent is a frame that did not arrive,
        and the body does not queue it for later. The NEXT status is five
        seconds away and carries the same fields.
        """
        if not self.may_speak():
            return False
        with self._ws_lock:
            ws = self._ws
            if ws is None or not self.connected:
                return False
            try:
                ws.send_text(json.dumps(frame, separators=(",", ":")))
                self.stats.frames_out += 1
                return True
            except (OSError, wsclient.WebSocketError, wsclient.WebSocketClosed) as exc:
                self.stats.send_failures += 1
                self.stats.last_error = f"send: {type(exc).__name__}: {exc}"
                self.connected = False
                return False

    def stop(self) -> None:
        self._stopping.set()
        with self._ws_lock:
            ws, self._ws = self._ws, None
        if ws is not None:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass

    def snapshot(self) -> dict[str, object]:
        stats = self.stats
        return {
            "brain_url": self.cfg.brain_url or None,
            "connected": self.connected,
            "may_speak": self.may_speak(),
            "identity_verified": self._hello_ok,
            "brain_identity": self.brain_identity,
            "brain_id_expected": self.cfg.brain_id,
            "backoff_s": self.backoff_s,
            "attempts": stats.attempts,
            "connects": stats.connects,
            "reconnects": stats.reconnects,
            "refusals": stats.refusals,
            "identity_refusals": stats.identity_refusals,
            "hello_seen": stats.hello_seen,
            "hello_missing": stats.hello_missing,
            "frames_in": stats.frames_in,
            "frames_out": stats.frames_out,
            "last_error": stats.last_error,
            "last_close_code": stats.last_close_code,
        }

    # -- the loop -----------------------------------------------------------

    def run(self) -> None:
        if not self.cfg.brain_url:
            log.warning(
                "no brain url configured (%s unset): the link stays down and "
                "the body serves its local functions",
                "REACHYD_URL",
            )
            return
        while not self._stopping.is_set():
            refused = True
            try:
                refused = self._session()
            except Exception as exc:  # noqa: BLE001 -- see the module docstring
                self.stats.last_error = f"{type(exc).__name__}: {exc}"
                log.exception("link session raised; reconnecting anyway")
            if self._stopping.is_set():
                break
            self.backoff_s = frames.next_backoff_s(
                self.backoff_s if refused else None, refused=refused
            )
            self.stats.delays.append(self.backoff_s)
            self._sleep(self.backoff_s)

    def _session(self) -> bool:
        """One connection, start to finish. Returns True if it was a refusal.

        "Refusal" is contract 2.4's word: a close that must NOT reset the
        backoff -- a failed connect, a 4401, an identity mismatch, or a
        session that died inside `AUTH_FAIL_WINDOW_S` of its handshake.
        """
        self.stats.attempts += 1
        headers = {}
        if self.cfg.token:
            # Header first: the same carrier the deployed app uses, and the
            # one that does not put the token in a URL (`_authorized`).
            headers["Authorization"] = f"Bearer {self.cfg.token}"
        try:
            ws = self._connect(self.cfg.brain_url, headers=headers, timeout=10.0)
        except Exception as exc:  # noqa: BLE001 -- every failure is the same failure
            self.stats.last_error = f"connect: {type(exc).__name__}: {exc}"
            log.warning(
                "brain unreachable (%s): %s; retrying",
                self.cfg.brain_url,
                self.stats.last_error,
            )
            return True

        handshake_mono = self.clock.mono()
        with self._ws_lock:
            self._ws = ws
            self.connected = True
        self.stats.connects += 1
        if self.stats.connects > 1:
            self.stats.reconnects += 1
        log.info("brain socket up (%s)", self.cfg.brain_url)
        if self._on_connect is not None:
            self._on_connect()

        identity_refused = False
        close_code: int | None = None
        self._hello_ok = False
        self._hello_lapsed = False
        self._hello_deadline = handshake_mono + self.cfg.hello_timeout_s
        try:
            while not self._stopping.is_set():
                self.may_speak()  # logs the lapse once, if it has happened
                raw = ws.recv()
                self.stats.frames_in += 1
                try:
                    frame = json.loads(raw)
                except ValueError:
                    # Contract 6.4, the body's side of it: ignore, stay up.
                    log.warning("unparseable frame ignored (%d bytes)", len(raw))
                    continue
                if isinstance(frame, dict) and frame.get("type") == "hello":
                    self.stats.hello_seen += 1
                    self.brain_identity = {
                        "protocol": str(frame.get("protocol")),
                        "brain_id": str(frame.get("brain_id")),
                        "instance_id": str(frame.get("instance_id")),
                        "session_id": str(frame.get("session_id")),
                    }
                try:
                    applied = frames.apply(self.state, frame)
                    if applied and isinstance(frame, dict) and frame.get("type") == "hello":
                        # Accepted, so the body may speak -- and only now.
                        self._hello_ok = True
                    if applied and self._on_frame is not None:
                        try:
                            self._on_frame(frame)
                        except Exception:  # noqa: BLE001
                            # A consumer that raises costs one frame, never the
                            # socket. `gaze` is lossy by declaration
                            # (invariant 18) and the rest are re-pushed on
                            # connect; a reconnect loop would be the worse
                            # failure by a wide margin.
                            log.warning(
                                "a frame consumer raised on a %r frame; the "
                                "frame is dropped and the socket stays up",
                                frame.get("type"),
                                exc_info=True,
                            )
                except frames.IdentityRefused as exc:
                    identity_refused = True
                    self.stats.identity_refusals += 1
                    log.error(
                        "brain identity refused: %s (expected brain_id %r). "
                        "Closing without sending a frame -- contract 2.0, the "
                        "task 09 rollback.",
                        exc,
                        self.cfg.brain_id,
                    )
                    break
        except wsclient.WebSocketClosed as exc:
            close_code = exc.code
            self.stats.last_close_code = exc.code
            log.info("brain socket closed: %s", exc)
        except (OSError, wsclient.WebSocketError) as exc:
            self.stats.last_error = f"recv: {type(exc).__name__}: {exc}"
            log.warning("brain socket failed: %s", self.stats.last_error)
        finally:
            with self._ws_lock:
                self.connected = False
                self._ws = None
            self._hello_ok = False
            self._hello_deadline = None
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass
            if self._on_disconnect is not None:
                self._on_disconnect()

        duration = self.clock.mono() - handshake_mono
        # `close_code` is a SESSION local, never the sticky `stats` field: a
        # 4401 from an earlier session must not make a later clean close look
        # like a refusal. The stats copy is for the report, this is for the
        # decision.
        refused = identity_refused or frames.is_refusal(close_code, duration)
        if refused:
            self.stats.refusals += 1
            log.warning(
                "that close was a refusal (code=%s, %.3fs after the handshake): "
                "the backoff does NOT reset (contract 2.4)",
                close_code,
                duration,
            )
        return refused


class StatusReporter(threading.Thread):
    """`status` every 5 s and on change (contract 3.10).

    "On change" is the three fault fields and `brain_reachable` -- never
    `uptime_s`, which changes on every read and would make the period
    meaningless.

    From slice 2 it is also "has the camera ever faulted", as a BOOLEAN and
    deliberately not as the count. The count would make a wedged encoder
    posting bus errors at 2 Hz emit status frames at 2 Hz; the boolean makes
    the FIRST fault arrive immediately and every one after it ride the 5 s
    period. That is `presence.py`'s camera-fault throttle rule -- "a camera
    that's down for hours must not write one log line per retry (that grew
    stderr.log to 624 MB)", `docs/rules/body-camera.md` s5 -- applied to the
    wire. The count itself is never throttled: it rides on `camera_detail`,
    so the next frame carries every fault since the last one.
    """

    def __init__(self, cfg, health, send, *, sleep_event=None) -> None:
        # NB `_stopping`, never `_stop`: `threading.Thread._stop` is a METHOD
        # that `join()` calls, and shadowing it with an Event makes every
        # join of this thread raise "'Event' object is not callable". Found
        # by `tests/body/test_shell_no_exit.py` joining the threads after a
        # stop, which is the only place that path runs.
        super().__init__(name="body-status", daemon=True)
        self.cfg = cfg
        self._health = health
        self._send = send
        self._stopping = sleep_event or threading.Event()
        self.emitted = 0
        self.delivered = 0
        self.last_frame: dict | None = None
        self._last_key: tuple | None = None
        self._due = 0.0

    @staticmethod
    def _key(health: dict) -> tuple:
        camera = health.get("camera_detail") or {}
        motion = health.get("motion_detail") or {}
        return (
            bool(health.get("brain_reachable")),
            health.get("camera"),
            health.get("audio"),
            health.get("motion"),
            bool(camera.get("faults")),
            # A BOOLEAN, for the camera's reason and more sharply: a dead
            # robot daemon fails `set_target` on every commit, which is up to
            # 47 faults a second. The count on the key would make that 47
            # status frames a second. The first fault still arrives at once
            # and the count itself is never throttled -- it rides on
            # `motion_detail`, so the next frame carries every fault since
            # the last one.
            bool(motion.get("faults")),
            # Brief 536: a change of the held filler-sound scales is reported
            # at once, so the console reads the body's new balance within a
            # tick of the frame rather than up to a period later.
            tuple(sorted((health.get("sfx_levels") or {}).items())),
        )

    def emit(self) -> dict:
        """Build one status frame, send it if there is a brain, log it always.

        `brain_reachable` is on the wire even though it is always true on a
        frame the brain receives (contract 3.10): it is the field the body's
        own log and local surface read, "and a field spelled once cannot
        disagree with itself".
        """
        health = self._health()
        frame = frames.status(
            app_version=health["app_version"],
            uptime_s=health["uptime_s"],
            brain_reachable=bool(health["brain_reachable"]),
            camera=health["camera"],
            audio=health["audio"],
            motion=health["motion"],
            reconnects=int(health["reconnects"]),
            camera_detail=health.get("camera_detail"),
            motion_detail=health.get("motion_detail"),
            sfx_levels=health.get("sfx_levels"),
            # BRIEF 655: what only `/status` showed, at this frame's rate.
            **{name: health.get(name) for name in frames.STATUS_DETAIL_OBJECTS},
        )
        self.emitted += 1
        self.last_frame = frame
        self._due = time.monotonic() + self.cfg.status_period_s
        self._last_key = self._key(health)
        if self._send(frame):
            self.delivered += 1
        else:
            detail = frame.get("camera_detail")
            motion = frame.get("motion_detail")
            log.info(
                "status (not sent, no brain): camera=%s%s audio=%s motion=%s%s "
                "uptime=%.1fs",
                frame["camera"],
                "" if detail is None else f" (faults={detail['faults']})",
                frame["audio"],
                frame["motion"],
                ""
                if motion is None
                else (
                    f" (faults={motion['faults']} "
                    f"sends={motion['sends_acknowledged']}/{motion['sends_attempted']})"
                ),
                frame["uptime_s"],
            )
        return frame

    def run(self) -> None:
        self.emit()
        while not self._stopping.is_set():
            # Wake more often than the period so a CHANGE is reported when it
            # happens rather than up to five seconds later.
            self._stopping.wait(max(0.01, min(self.cfg.tick_s, self.cfg.status_period_s)))
            if self._stopping.is_set():
                break
            try:
                changed = self._key(self._health()) != self._last_key
            except Exception:  # noqa: BLE001 -- a health read is not an app exit
                changed = False
            if changed or time.monotonic() >= self._due:
                self.emit()

    def stop(self) -> None:
        self._stopping.set()
