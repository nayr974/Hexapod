"""`mood` pushed when the mood changes, not only at connect. Social autonomy A3.

THE GAP. Contract 4.5's `mood` is the body's slow ambient floor, and this brain
sends it in exactly one place: the converge push when a body connects
(`server.py`, `ConvergeState.frames`). The mind rewrites `state.mind.mood`
(`row_keys.MOOD_STATE_KEY`) as it moves, and none of that reached a body that
stayed connected. The design's requirement 9 ("moods show",
`docs/architecture/social-autonomy-design.md` 3.3 and section 7) needs the
posture to follow the mood, which a connect-time frame cannot do.

THE SHAPE, AND WHY IT CANNOT DIVERGE FROM A RECONNECT. The frame pushed here is
built by `ConvergeState._mood_frame()`, the same method the connect push
calls, from the same row. So a body that reconnects converges to exactly what
the last push said (the systems review's finding 15); there is no second
builder to drift. The 35-minute freshness rule applies here for the same
reason: it is inside that method.

RATE. At most one push per `MIN_INTERVAL_S`. A change inside the window is
not dropped: the LATEST row is pushed when the window closes (a trailing
push), so the body never ends a burst of changes on a stale mood. A row
rewritten with the same four values pushes nothing.

BRIEF 629: EVERY CHANGE THAT WOULD ALTER THE POSE IS PUSHED. The body now
holds a posture from the frame's valence, arousal and intensity (body 0.8.22,
`MoodVoice`), so the frame is no longer a tag change and a gesture: any
change of the four values moves the pose, and the only filter is the frame's
own resolution (`v2.build_mood` rounds each to three places; a row whose
rounded values are the last push's pushes nothing). There is no size
threshold: a valence step of 0.02 moves the held height about 0.3 mm, which
the body's 1 mm send dedup already absorbs, so a threshold in the brain would
only be a second, coarser copy of that one. The window was 30 s, A3's rate
for a frame that played a gesture; a posture that lags a reply by half a
minute reads as a different moment, so it is `MIN_INTERVAL_S` 2 s, which
still folds a burst (628's push and the episode it raises, one row write
apart) into one frame, and the body eases toward each frame over seconds.

THREADS. A store view hook runs in whatever thread wrote the row, and mind jobs
can write from an executor. The hook therefore does nothing but hand the event
to the loop with `call_soon_threadsafe`; every read, build and broadcast
happens on the loop, where the relay's broadcasts already run.

LOSSY. `hub.broadcast_robot`: drop-and-count, never an abort (the gaze relay's
header has the argument). A mood frame that misses a full queue costs one
posture until the next change or the next connect.

NO KNOB (BRIEF 629, decision 220: nothing lands switched off). The push on change
was behind A3's switch, off in code, and the connect push behind brief 475's;
no environment is read for either any more. `wire` is the one way the app
builds the pair, so a test builds exactly what the brain runs.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from ..row_keys import MOOD_STATE_KEY

log = logging.getLogger(__name__)

#: BRIEF 629: one push per 2 s at most (A3's was 30 s; see the header).
MIN_INTERVAL_S = 2.0
#: The view hook's name on the store.
HOOK_NAME = "mood_push"


def _signature(frame: dict[str, Any] | None) -> tuple | None:
    if frame is None:
        return None
    return (frame.get("dominant"), frame.get("intensity"), frame.get("valence"),
            frame.get("arousal"))


class MoodPusher:
    """The hook, the window and the counters. One per brain."""

    def __init__(self, hub: Any, converge: Any, *, session_id: str,
                 min_interval_s: float = MIN_INTERVAL_S,
                 clock: Any = time.monotonic,
                 #: TASK 171: `() -> bool`, the rest gate's own `asleep`
                 #: predicate (`app.py` passes `lambda:
                 #: self.gates.rest.asleep`). A mood frame changes the eyes
                 #: and the posture, which is a bid for attention by Ryan's
                 #: own words (08:3xZ: "brightening its eyes or moving"), so
                 #: it is held while the robot sleeps. `None` is awake, the
                 #: same fail-open direction as every other rest reader: a
                 #: brain with no gate stack must not be silently expressionless.
                 asleep: Any = None) -> None:
        self.hub = hub
        self.converge = converge
        self.session_id = session_id
        self.min_interval_s = float(min_interval_s)
        self.clock = clock
        self.loop: asyncio.AbstractEventLoop | None = None
        self.last_push_at: float | None = None
        self._last_sig: tuple | None = None
        self._trailing: asyncio.TimerHandle | None = None
        self.asleep = asleep
        #: `asleep` is its OWN counter and not folded into `deferred`: a
        #: deferral is the 2 s window and comes back, a sleep refusal does not,
        #: and a counter whose meaning covers both would answer neither
        #: question. It is the instrument the publish step line reads.
        self.counts = {"changes": 0, "pushed": 0, "unchanged": 0, "deferred": 0,
                       "no_frame": 0, "dropped": 0, "no_client": 0, "faults": 0,
                       "asleep": 0}

    # ---- wiring ---------------------------------------------------------

    def attach(self, store: Any, loop: asyncio.AbstractEventLoop) -> None:
        """Register the view hook on `state` writes; bind the loop it posts to."""
        self.loop = loop
        store.register_view_hook(HOOK_NAME, self.on_write, tables=("state",))

    def on_write(self, table: str, key: str | None) -> None:
        """The store's view hook. Any thread. Never raises, never blocks."""
        if table != "state" or key != MOOD_STATE_KEY or self.loop is None:
            return
        try:
            self.loop.call_soon_threadsafe(self.changed)
        except RuntimeError:  # the loop is closed: the brain is stopping
            pass

    # ---- on the loop ------------------------------------------------------

    def changed(self) -> None:
        """The mood row was written. Push now, or once the window closes."""
        self.counts["changes"] += 1
        now = self.clock()
        if self.last_push_at is not None and now - self.last_push_at < self.min_interval_s:
            if self._trailing is None and self.loop is not None:
                delay = self.min_interval_s - (now - self.last_push_at)
                self._trailing = self.loop.call_later(delay, self._flush)
            self.counts["deferred"] += 1
            return
        self._push(now)

    def _flush(self) -> None:
        self._trailing = None
        self._push(self.clock())

    def _push(self, now: float) -> None:
        #: TASK 171: BEFORE the frame is built, because building it is the only
        #: work here and a sleeping robot's posture is not wanted at all. The
        #: read is in its own `except`: a rest reader that raised must not stop
        #: a mood push, the same fail-open direction as the constructor's None.
        try:
            if self.asleep is not None and self.asleep():
                self.counts["asleep"] += 1
                return
        except Exception:  # noqa: BLE001 - never worth the push
            log.warning("mood push: the asleep read raised", exc_info=True)
        try:
            frame = self.converge._mood_frame()
        except Exception:  # noqa: BLE001 - a posture never costs the loop
            self.counts["faults"] += 1
            log.exception("mood push: building the frame raised")
            return
        if frame is None:
            # disabled, absent or stale: exactly the connect push's answer
            self.counts["no_frame"] += 1
            return
        sig = _signature(frame)
        if sig == self._last_sig:
            self.counts["unchanged"] += 1
            return
        try:
            queued, dropped = self.hub.broadcast_robot(self.session_id, frame)
        except Exception:  # noqa: BLE001
            self.counts["faults"] += 1
            log.exception("mood push: the broadcast raised")
            return
        self._last_sig = sig
        self.last_push_at = now
        self.counts["pushed"] += 1
        self.counts["dropped"] += int(dropped)
        if queued == 0 and dropped == 0:
            self.counts["no_client"] += 1

    def cancel(self) -> None:
        if self._trailing is not None:
            self._trailing.cancel()
            self._trailing = None

    def snapshot(self) -> dict[str, Any]:
        return {"min_interval_s": self.min_interval_s,
                "pending": self._trailing is not None,
                "counts": dict(self.counts)}


def wire(store: Any, hub: Any, *, session_id: str,
         asleep: Any = None) -> tuple[Any, MoodPusher]:
    """BRIEF 629: the converge state and the pusher, as the brain runs them.

    No environment is read: the connect push and the push on change are both
    always on. The pusher is attached to the store on the running loop by
    the caller (`MoodPusher.attach`)."""
    from .server import ConvergeState

    converge = ConvergeState(store)
    return converge, MoodPusher(hub, converge, session_id=session_id, asleep=asleep)


__all__ = ["HOOK_NAME", "MIN_INTERVAL_S", "MoodPusher", "wire"]
