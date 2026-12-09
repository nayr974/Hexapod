"""TASK 43 PART A. The brain's rest watcher: wakefulness advances on a clock.

THE FAULT THIS CLOSES. `RestScalar` (`brain/turn/gates.py:567-761`) is a
faithful port of the old app's `rest.py` -- the same tau, the same night
multiplier, the same hysteresis, the same depth formula and the same frame
gate. What did not come across is the thing that *turns* it: in this brain
`self.rest.tick(now)` has exactly ONE call site, `gates.py:1201`, inside
`GateStack._decide`. So `W` only relaxes when a turn arrives, which is to say
the robot only gets sleepy while it is being talked to. Left alone in a quiet
room it stays at `W = 1.0` for ever, `depth` stays 0.0, and the rest frame the
body converges on at connect carries a depth the scalar never earned.

This watcher is the clock. Every `WATCH_PERIOD_S` (20 s) it ticks the scalar,
WRITES the `state.rest` row, and then decides -- by the contract's own emit
rule -- whether a frame goes out.

WHY IT WRITES THE ROW ON EVERY TICK AND NOT ONLY WHEN IT SENDS. The
connect-time push does not read this object; it reads the stored row
(`body/server.py:181-190`, `ConvergeState.frames()` -> `self._state("rest")`).
A watcher that only *sent* would leave that row at whatever the last turn
wrote, and the next reconnect -- which the body does on a 250 ms to 5 s
backoff -- would push a depth from an hour ago. The row is the state; the
frame is the notification.

THE EMIT RULE, AND WHY IT IS NOT "SEND EVERY 20 s". `body-protocol-v1.md`
:411-416 documents what the old app really did:

    emitted when an event is pending, when `resting` flips, or when depth
    moved by 0.05 or more since the last emit; while `depth > 0` or resting,
    an unchanged state is still re-sent about every 60 s as a keepalive

So the tick is 20 s and the frame is change-gated with a ~60 s keepalive
*while the robot is down*. **Fully awake -- depth 0, not resting -- it sends
NOTHING**, deliberately: the body's staleness rule fails AWAKE at 300 s, so
silence already means awake and a blind 20 s frame would be 4,300 frames a day
saying so. `RestScalar.take_frame` (`gates.py:688-712`) already holds exactly
that rule; this module does not re-implement it, it turns it.

WHY THE `body.rest` ROW HAS A FIXED 5-MINUTE CADENCE OF ITS OWN.
`depth` is `(drowsy - W) / (drowsy - rest_at)` clamped at 0, so it is 0 for as
long as `W >= rest_drowsy_at` (0.35) -- about the first 63 minutes of a decay
at tau 60 min, and the first ~31 at night. A row written only when depth moves
therefore writes NOTHING across the entire first hour, which is precisely the
stretch that answers "is tau right, and is the night multiplier really
doubling the rate". So `W` and `depth` are logged every `W_ROW_PERIOD_S`
regardless of the emit gate -- about 200 rows across a night, which is
nothing beside the ledger's turn traffic and is the only evidence the decay
curve ever leaves behind.

RESILIENCE. Three separate `except`s, and the order matters: the tick and the
store write happen BEFORE the push, and the push is suppressed, for the reason
`body/mute.py:135-143` states at the same seam -- *"a hub that raises must not
leave the state half-written."* A raise anywhere in a tick is logged and
counted and the loop takes the next one; nothing here can stop the loop, and
nothing here can abort a run.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from typing import Any

from ..row_keys import BODY_REST_EVENT, EVENT
from ..store.read_ahead import write_off_the_loop
from ..turn.gates import FRAME_DEPTH_STEP
from . import frames

log = logging.getLogger(__name__)

#: How often the scalar is ticked and the `state.rest` row rewritten. NOT how
#: often a frame is sent -- see the module header's emit rule. 20 s is a third
#: of the 60 s keepalive, so a keepalive is never more than one tick late, and
#: it is 1/15th of the body's 300 s staleness window.
WATCH_PERIOD_S = 20.0

#: The fixed `body.rest` cadence, independent of the emit gate. See the module
#: header for why a depth-triggered row is not enough.
W_ROW_PERIOD_S = 300.0

#: `ledger.source` for the row. `gateway` is "this side of the process talking
#: about itself" and is already what `body.pose`, `body.touch`, `body.gesture`
#: and `body.emotion` wear; the argument, including why a new source is a
#: table rebuild, is in `brain/row_keys.py` above `BODY_POSE_EVENT`.
LEDGER_SOURCE = "gateway"
WRITER = "brain.body.rest_watch"

#: Why a given `body.rest` row was written. Distinguishable in one query.
ROW_CADENCE = "cadence"
ROW_RESTING = "resting"
#: BRIEF 459: `RestScalar.quiet` flipped (the first heavy blink, or the wake
#: that lifted it), so the nap's quiet instant is a row of its own.
ROW_QUIET = "quiet"
ROW_DEPTH = "depth"


class RestWatcher:
    """Ticks a `RestScalar` on a timer, persists it, and pushes its frames.

    Holds no state the scalar already holds: `W`, `depth`, `resting` and the
    change gate all live on `RestScalar`. What is here is the timer, the
    counters `/health` reports, and the ledger's own cadence.
    """

    def __init__(
        self,
        rest: Any,
        *,
        push: Callable[..., int],
        store: Any = None,
        session_id: str = "",
        ledger: Callable[[dict[str, Any]], Any] | None = None,
        clock: Any = None,
        period_s: float = WATCH_PERIOD_S,
        w_row_period_s: float = W_ROW_PERIOD_S,
    ) -> None:
        self.rest = rest
        self.push = push
        self.store = store
        self.session_id = session_id
        self.ledger = ledger
        self.clock = clock if clock is not None else rest.clock
        self.period_s = max(1.0, float(period_s))
        self.w_row_period_s = max(1.0, float(w_row_period_s))
        #: `/health`.
        self.ticks = 0
        self.frames_sent = 0
        self.clients_last = 0
        self.rows = 0
        self.errors = 0
        self.last_error: str | None = None
        self.last_depth: float = 0.0
        self.last_resting: bool = False
        #: BRIEF 459.
        self.last_quiet: bool = False
        self.last_w: float = 1.0
        self.last_sent_at: float | None = None
        #: None until the first cadence row, so the first tick writes one and
        #: the record has a `W` from before any decay to measure against.
        self._row_at: float | None = None
        self._row_depth: float = 0.0
        self._row_resting: bool = False
        self._row_quiet: bool = False
        self._task: asyncio.Task[None] | None = None

    # -- construction ------------------------------------------------------

    @classmethod
    def for_hub(
        cls,
        rest: Any,
        hub: Any,
        *,
        session_id: str,
        store: Any = None,
        ledger: Callable[[dict[str, Any]], Any] | None = None,
        clock: Any = None,
        period_s: float = WATCH_PERIOD_S,
    ) -> RestWatcher:
        """A watcher that pushes through `body.hub.Hub`.

        The closure is `body/mute.py:135-143` verbatim in shape, and for the
        reason its docstring gives: `Hub.broadcast` takes `(session_id, frame)`
        while `ConsoleAPI.broadcast` takes `(frame, session_id)`, and both
        calls are suppressed because *"a hub that raises must not leave the
        state half-written."* The count is `len(hub.clients(...))`, taken the
        way every other asker on this hub takes it.
        """

        def push(frame: dict[str, Any], session: str | None = None) -> int:
            target = session or session_id
            clients = 0
            with contextlib.suppress(Exception):
                clients = len(hub.clients(target))
            with contextlib.suppress(Exception):
                hub.broadcast(target, frame)
            return clients

        return cls(rest, push=push, store=store, session_id=session_id,
                   ledger=ledger, clock=clock, period_s=period_s)

    # -- one tick ----------------------------------------------------------

    def tick(self, now: float | None = None) -> frames.Frame | None:
        """Advance, persist, maybe emit, maybe record. Never raises.

        Returns the frame that went out, or None. The order is the contract:
        **tick, then write, then push** -- a push that raises has already left
        a correct row behind it.
        """
        try:
            at = self.clock.now() if now is None else float(now)
        except Exception:  # noqa: BLE001 - a clock with no loop under it
            self._fault("clock")
            return None
        self.ticks += 1

        try:
            self.rest.tick(at)
        except Exception:  # noqa: BLE001
            self._fault("tick")
            return None
        self.last_w = float(getattr(self.rest, "w", 1.0))
        self.last_depth = round(float(self.rest.depth), 2)
        self.last_resting = bool(self.rest.resting)
        self.last_quiet = bool(getattr(self.rest, "quiet", False))

        # THE ROW BEFORE THE FRAME. `save` swallows its own store errors
        # (`gates.py:726-733`) and is the sole writer of `state.rest`.
        #: BRIEF 917 (1): the row is taken here, on the loop, and written on
        #: the store's writer in its order (798b): `store.set` waited on the
        #: store's lock behind the writer's own writes (12-09 13:19:11Z
        #: 285 ms, 13:39:11Z, 16:14:15Z; `set` x4 since 11:56Z). Off the loop
        #: (a script, a test's sync tick) it is made here, now, as before.
        try:
            if self.store is not None:
                write_off_the_loop(self.rest.save, self.store, row=self.rest.snapshot())
        except Exception:  # noqa: BLE001 - belt and braces; `save` never raises
            self._fault("save")

        # THE FLIP IS MEASURED AGAINST THE LAST ROW, NOT AGAINST THIS TICK.
        # Until 2026-09-18 this read `resting` one line before `self.rest.tick`
        # and compared against that, so `flipped` was true only when the
        # WATCHER'S OWN tick moved the boolean. Every real wake is a
        # `RestScalar.wake` on the turn path (`turn/gates.py`, `GateStack.
        # _decide` and `on_terminal`), which lands BETWEEN two ticks: by the
        # next tick the pre-tick read already said False, the flip was
        # invisible, and the robot's first wake of the night left no
        # `reason: resting` row in the instrument built to record it.
        # `_row_resting` is the last state actually WRITTEN TO A ROW, so a
        # change made by anyone, at any time between two rows, is seen exactly
        # once. `tests/rules/test_rest_watcher.py` drives the flip from
        # outside the watcher, which is the only kind the brain has.
        flipped = self.last_resting != self._row_resting

        frame: frames.Frame | None = None
        try:
            frame = self.rest.take_frame(at)
        except Exception:  # noqa: BLE001
            self._fault("take_frame")
            frame = None

        if frame is not None and self._opening_awake(frame):
            # THE OPENING FRAME, AND WHY IT IS DROPPED. `take_frame`'s change
            # gate has nothing to compare against until something has been
            # sent (`gates.py:697`, `self._sent is not None`), so the FIRST
            # tick of a fresh process always emits -- and on a brain that has
            # just started that frame says `depth 0.0, resting false, event
            # null`, which is the one frame the emit rule says never to send.
            # Contract 2.1 has already pushed exactly that state to every
            # connected body from the stored row (`body/server.py:181-190`),
            # so this would be a duplicate of the converge push and the start
            # of a 20 s heartbeat the body does not want. Dropping it still
            # PRIMES the gate -- `take_frame` has already recorded
            # `(0.0, False)` as sent -- so the next real change emits.
            # Anything with an event, any depth, or `resting` goes out.
            log.debug("rest watcher: the opening awake frame is not sent; "
                      "silence is what means awake")
            frame = None

        if frame is not None:
            try:
                self.clients_last = int(self.push(frame, self.session_id) or 0)
            except Exception:  # noqa: BLE001 - `for_hub`'s push cannot, another can
                self._fault("push")
            self.frames_sent += 1
            self.last_sent_at = at

        self._maybe_row(at, frame=frame, flipped=flipped)
        return frame

    def _opening_awake(self, frame: Any) -> bool:
        """True for the first tick's `depth 0, resting false, event null`."""
        return (
            self.frames_sent == 0
            and frame.get("event") is None
            and not frame.get("resting")
            and float(frame.get("depth") or 0.0) == 0.0
        )

    def _maybe_row(self, at: float, *, frame: Any, flipped: bool) -> None:
        """The three reasons a `body.rest` row is written, in priority order."""
        due = self._row_at is None or (at - self._row_at) >= self.w_row_period_s
        moved = frame is not None and abs(self.last_depth - self._row_depth) >= FRAME_DEPTH_STEP
        if flipped:
            reason = ROW_RESTING
        elif self.last_quiet != self._row_quiet:
            reason = ROW_QUIET
        elif moved:
            reason = ROW_DEPTH
        elif due:
            reason = ROW_CADENCE
        else:
            return
        self._row_at = at
        self._row_depth = self.last_depth
        self._row_resting = self.last_resting
        self._row_quiet = self.last_quiet
        self._write_row(reason, frame is not None)

    def _write_row(self, reason: str, sent: bool) -> None:
        if self.ledger is None:
            return
        try:
            self.ledger({
                EVENT: BODY_REST_EVENT,
                "session_id": self.session_id,
                #: Why this row exists: `cadence` (the fixed 5 min),
                #: `resting` (the boolean flipped), `depth` (an emitted frame
                #: whose depth moved by `FRAME_DEPTH_STEP` or more).
                "reason": reason,
                #: The whole point of the cadence row. Four decimals, because
                #: the first hour of a decay is entirely in the third.
                "w": round(float(self.last_w), 4),
                "depth": self.last_depth,
                "resting": self.last_resting,
                #: BRIEF 459: the latched bid predicate, `RestScalar.quiet`.
                "quiet": self.last_quiet,
                #: Whether a frame went out on the tick that wrote this row.
                #: A `cadence` row with `sent: false` is the normal quiet case.
                "sent": bool(sent),
                "tau_s": self._tau_s(),
                "mode": getattr(self.rest.config, "rest_mode", None),
                #: A6 (`BRAIN_REST_CIRCADIAN`), so the curve leaves evidence:
                #: the divisor on tau this tick (knob off: 1.0, or
                #: `rest_night_mult` inside quiet hours) and what a wake would
                #: lift W to (knob off: 1.0).
                "tau_mult": self._rest_read("tau_mult"),
                "wake_ceiling": self._rest_read("wake_ceiling"),
                #: BRIEF 637: the sleep need and how far under the line.
                "need": self._rest_attr("need"),
                "sleep": self._rest_attr("sleep_depth"),
            })
            self.rows += 1
        except Exception:  # noqa: BLE001 - the instrument never stops the robot
            self._fault("row")

    def _last_wake(self, now: float | None) -> dict[str, Any] | None:
        """`{"reason", "age_s"}` of the scalar's last wake, or None (none yet)."""
        reason = getattr(self.rest, "last_wake_reason", None)
        if reason is None:
            return None
        at = getattr(self.rest, "last_wake_at", None)
        try:
            at_now = self.clock.now() if now is None else float(now)
            age = None if at is None else round(max(0.0, at_now - float(at)), 1)
        except Exception:  # noqa: BLE001 - a clock with no loop under it
            age = None
        return {"reason": str(reason), "age_s": age}

    def _tau_s(self) -> float | None:
        try:
            return round(float(self.rest.tau_s()), 1)
        except Exception:  # noqa: BLE001
            return None

    def _rest_read(self, name: str) -> float | None:
        try:
            return round(float(getattr(self.rest, name)()), 4)
        except Exception:  # noqa: BLE001 - the instrument never stops the robot
            return None

    def _rest_attr(self, name: str) -> float | None:
        """BRIEF 637: a scalar's attribute (not a method), rounded, or None."""
        try:
            return round(float(getattr(self.rest, name)), 4)
        except Exception:  # noqa: BLE001 - the instrument never stops the robot
            return None

    def _fault(self, where: str) -> None:
        self.errors += 1
        self.last_error = where
        log.exception("rest watcher: the %s step raised; the loop continues", where)

    # -- the loop ----------------------------------------------------------

    async def run(self) -> None:
        """Tick for ever. Cancellation is the only way out, and it is instant.

        `gaze_relay.py:780-794`'s shape and for its reason: the body of the
        loop is arithmetic and one store write, the only await is a sleep, so
        the teardown's cancel lands in the sleep and the join is a loop turn.
        """
        while True:
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - `tick` already swallows
                self._fault("loop")
            await asyncio.sleep(self.period_s)

    def start(self) -> asyncio.Task[None]:
        """Create the watch task on the running loop. Idempotent."""
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(
                self.run(), name="rest-watch")
            log.info("rest watcher: ticking every %.0f s for session %r "
                     "(frames are change-gated; silence means awake)",
                     self.period_s, self.session_id)
        return self._task

    async def stop(self) -> None:
        """Cancel the watch task and join it. Always returns; never waits."""
        task, self._task = self._task, None
        if task is None or task.done():
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task

    # -- what a reader sees ------------------------------------------------

    def snapshot(self, *, now: float | None = None) -> dict[str, Any]:
        """`/health.body.rest_watch`.

        `period_s` beside `frames_sent` beside `depth` is three different
        failures told apart: a watcher that is not running at all, one running
        and correctly silent (awake), and one running with a depth that is
        moving. `frames_sent` staying 0 while `depth` is 0.0 is the healthy
        awake reading, not a fault -- which is exactly why `ticks` is here too.
        """
        return {
            "running": self._task is not None and not self._task.done(),
            "period_s": self.period_s,
            "w_row_period_s": self.w_row_period_s,
            "frames_sent": self.frames_sent,
            "depth": self.last_depth,
            "resting": self.last_resting,
            #: BRIEF 459: `RestScalar.quiet` NOW (not the last tick's), and the
            #: last WAKE's cause with its age -- a nap that never came reads
            #: here as a recent wake and the reason names who woke it.
            "quiet": bool(getattr(self.rest, "quiet", False)),
            "last_wake": self._last_wake(now),
            "w": round(float(self.last_w), 4),
            "ticks": self.ticks,
            "rows": self.rows,
            "clients_last": self.clients_last,
            "errors": self.errors,
            "last_error": self.last_error,
        }


__all__ = [
    "LEDGER_SOURCE",
    "ROW_CADENCE",
    "ROW_QUIET",
    "ROW_DEPTH",
    "ROW_RESTING",
    "WATCH_PERIOD_S",
    "WRITER",
    "W_ROW_PERIOD_S",
    "RestWatcher",
]
