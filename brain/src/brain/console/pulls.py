"""What the Pi pulled, counted -- because `access_log=False` means nothing else does.

THE GAP THIS CLOSES, IN ONE SENTENCE. The brain runs its listener with
`access_log=False`, so when the robot pulls `object_bearing` there is no row on
our side: on the night of 2026-09-12 the reverse channel was built, deployed and
prompted for, and afterwards there was no way to answer "did the Pi ever fetch
it". That is a gap in the instruments, not evidence either way, and an absent
instrument reads exactly like a dead feature.

THE SHAPE IS A COUNTER SAMPLED ONCE A MINUTE, NOT A LINE PER REQUEST. The Pi's
idle loop polls `attention/refresh_target` and its face client polls
`faces.json` at 4 Hz; a `ledger` row per pull is roughly 345,000 rows a day per
route, which would bury every other source in the table the console reads. So
the counters live in memory, `/api/health` shows them live, and at most one row
a minute reaches the `ledger`.

WHAT A RESTART DOES TO THEM. **The counters are process-lifetime.** A brain
restart -- which is a publish, and the orchestrator's to make -- zeroes every
one of them; nothing is recovered from the store at start, deliberately, because
a counter that resumed from a row would claim pulls this process never served.
What survives is the `ledger` rows: each carries `since` (this process's start)
and `uptime_s`, so a reader seeing `pulls` fall from 14,000 to 12 is reading a
restart and not a lost feature, and the rows on either side of the gap still add
up to the day's traffic. The cost is the last, unflushed part of a minute: if
the brain stops less than `FLUSH_S` after the last pull, those pulls are in no
row. Counts are cumulative-per-process, so a *quiet* Pi loses nothing -- the
next pull's row carries everything before it.

WHAT "NOT FOUND" MEANS PER ROUTE, because the word is doing different work:

  * `object_bearing` -- the answer was `found: false`, i.e. no located object of
    that class. **This is the number worth watching.** It is a 200, the robot
    falls through to the person-look path on it, and a run of them means the
    model is aiming at names the roster never gave it.
  * `attention/refresh_target` -- structurally always `found: true` (there is
    always an explore sector to fall back on), so `not_found` here is
    permanently 0 and says nothing. `modes` is the informative split for this
    route: `reverify` means something was overdue, `explore` means nothing was.
  * `faces.json` -- `found` is a document served, `not_found` is one of
    `read_faces_feed`'s three 503s (never written, unreadable, stale). A climbing
    `not_found` here is perception's problem, not the robot's.

`faces.json` IS COUNTED TOO, AND IT IS THE ONE TO READ FIRST. It is not part of
the reverse channel -- it runs the other way -- but the Pi *derives both reverse
addresses by stripping `/faces.json` from its `FACE_WIDE_SERVICE_URL`
(`audio_coordinator.py:622-628`), so a zero here means the robot is not pointed
at this brain at all and the two reverse counters below it cannot be anything
but zero either. Reading `object_bearing: 0` without it cannot distinguish "the
model never emitted an object look" from "the robot is still pointed at the old
service"; reading the two together can.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

log = logging.getLogger("brain.console.pulls")

#: The `ledger` row's `source` and `writer`, the same pair every console write
#: uses (`api.ConsoleAPI.ledger`), so `GET /api/ledger?source=console` finds
#: these beside the knob writes and the robot actions.
LEDGER_SOURCE = "console"
WRITER = "brain.console"

#: The `event` field, which is how a reader greps them out of the source.
LEDGER_EVENT = "pull_counters"

#: At most one `ledger` row per route-set per this many seconds. Sixty is the
#: brief's "once a minute"; at the Pi's 4 Hz it turns ~240 pulls into one row.
FLUSH_S = 60.0

#: The three routes, in the order a reader should read them: the forward feed
#: first, because the two reverse addresses are derived from its URL.
FACES = "faces.json"
OBJECT_BEARING = "object_bearing"
REFRESH_TARGET = "attention/refresh_target"
ROUTES: tuple[str, ...] = (FACES, OBJECT_BEARING, REFRESH_TARGET)


def _utc(ts: float | None) -> str | None:
    if ts is None:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ts)) + \
        f".{int((ts % 1) * 1000):03d}Z"


class PullCounters:
    """One counter per route, live on `/api/health` and sampled to the `ledger`.

    Not thread-safe by accident: every handler that records is `async def` on
    one event loop, but `HealthMonitor` is reachable from the SSE task as well,
    so the increments and the flush decision are taken under one lock. The
    `ledger` write itself is outside no lock but the store's own.
    """

    def __init__(self, store: Any = None, *, clock: Callable[[], float] = time.time,
                 flush_s: float = FLUSH_S, routes: tuple[str, ...] = ROUTES) -> None:
        self.store = store
        self.clock = clock
        self.flush_s = float(flush_s)
        self.started_at = clock()
        self._lock = threading.Lock()
        self._routes: dict[str, dict[str, Any]] = {
            name: {"pulls": 0, "found": 0, "not_found": 0,
                   "last_ref": None, "last_pull_ts": None}
            for name in routes
        }
        # `attention/refresh_target` answers `found: true` every time, so its
        # `not_found` can never move. This is what to read instead.
        self._modes: dict[str, int] = {"reverify": 0, "explore": 0}
        self._last_flush: float | None = None
        self._flushed_pulls = 0
        self.rows = 0
        self.flush_errors = 0

    # ------------------------------------------------------------- recording

    def record(self, route: str, *, found: bool, ref: Any = None,
               mode: str | None = None) -> None:
        """One pull. Never raises: an instrument must not cost the request it
        is measuring -- the same rule `ConsoleAPI.ledger` states for its row."""
        try:
            now = self.clock()
            with self._lock:
                counts = self._routes.get(route)
                if counts is None:
                    counts = self._routes.setdefault(
                        route, {"pulls": 0, "found": 0, "not_found": 0,
                                "last_ref": None, "last_pull_ts": None})
                counts["pulls"] += 1
                counts["found" if found else "not_found"] += 1
                counts["last_pull_ts"] = _utc(now)
                if ref is not None:
                    text = str(ref).strip()
                    # Capped: `?ref=` is a query parameter and therefore a
                    # caller's string, and it is about to be written to the
                    # store. The value is recorded, never interpreted.
                    counts["last_ref"] = text[:64] or None
                if mode is not None and mode in self._modes:
                    self._modes[mode] += 1
        except Exception:  # noqa: BLE001 - see the docstring
            log.debug("pull counters: recording %s failed", route, exc_info=True)
            return
        self.maybe_flush()

    # -------------------------------------------------------------- the view

    def snapshot(self, *, now: float | None = None) -> dict[str, Any]:
        """What `/api/health` shows and what a `ledger` row carries.

        `since` and `uptime_s` are in the object rather than left implicit: they
        are how a reader tells a restart from a stall. Every count below them
        is since `since` and nothing else.
        """
        at = self.clock() if now is None else float(now)
        with self._lock:
            routes = {name: dict(counts) for name, counts in self._routes.items()}
            routes[REFRESH_TARGET]["modes"] = dict(self._modes)
            return {
                "since": _utc(self.started_at),
                "uptime_s": round(max(0.0, at - self.started_at), 3),
                "process_lifetime": True,
                "flush_s": self.flush_s,
                "ledger_event": LEDGER_EVENT,
                "ledger_rows": self.rows,
                "last_ledger_ts": _utc(self._last_flush),
                "routes": routes,
            }

    # ----------------------------------------------------------- the sampling

    def maybe_flush(self, *, now: float | None = None) -> int | None:
        """Write one `ledger` row if a minute has passed AND anything moved.

        Both halves matter. Without the minute this is a row per pull, which is
        ~345,000 rows a day. Without "anything moved" an idle brain whose
        console is open would write a row a minute forever saying nothing
        happened -- and a *gap* in these rows is itself the reading: no rows
        between 01:00 and 02:00 means the Pi pulled nothing in that hour.
        """
        at = self.clock() if now is None else float(now)
        with self._lock:
            total = sum(c["pulls"] for c in self._routes.values())
            if total == self._flushed_pulls:
                return None
            if self._last_flush is not None and (at - self._last_flush) < self.flush_s:
                return None
            self._last_flush = at
            self._flushed_pulls = total
        return self._write(self.snapshot(now=at))

    def _write(self, payload: dict[str, Any]) -> int | None:
        store = self.store
        if store is None:
            return None
        try:
            row_id = store.append(
                "ledger",
                {"source": LEDGER_SOURCE,
                 "json": {"event": LEDGER_EVENT, "path": "/api/perception", **payload}},
                writer=WRITER,
            )
        except Exception:  # noqa: BLE001 - losing a sample must not cost a pull
            self.flush_errors += 1
            log.debug("pull counters: the ledger row could not be written", exc_info=True)
            return None
        self.rows += 1
        return row_id


__all__ = [
    "FACES",
    "FLUSH_S",
    "LEDGER_EVENT",
    "OBJECT_BEARING",
    "REFRESH_TARGET",
    "ROUTES",
    "PullCounters",
]
