"""The perception tick: the loop `REWRITE-PLAN.md` 6.3 names, and nothing else.

Task 31 Part A.2 (`docs/tasks/31-head-perception-slice-1.md`): "the 40-line loop
6.3 names over the modules built here, with per-stage timing on every tick
written to a ring and summarised to the ledger once a minute (p50 and p95 per
stage, frames in, frames fresh, faults). Nothing else is in the loop."

WHAT IS IN THE LOOP, AND WHAT IS DELIBERATELY NOT. This slice owns three stages:
`fetch`, `decode` (both inside `ingest_head.HeadIngest.poll`) and `publish` (the
fault line and the minute summary). The detector, the tracker and the room model
are Part B's and they are not here. They attach as `Stage` objects -- a name and
a call that takes the tick's `FrameSlot` -- and the ring times them by name the
moment they exist, with no change to this file.

WHERE THEY ATTACH, SINCE 2026-09-12: `build_stages` at the bottom, which
`main()` calls, so the deployed `perception-tick` runs the same six Part B
stages the bench scripts had been assembling by hand. Until that was added the
unit's own console pulled frames, decoded them, and ran no detector at all --
every figure with a detector in it came from `bench/31/gx10-1/tick_smoke_b*.py`
and the deployed path could not be shown to be running the same code on the
same runtime. It also cost Part B.6 its latency: that run took the CPU
execution provider and the summary had no field naming the runtime, so the
provider had to be read out of an ORT warning. `tick_started` now carries the
runtime that built, and every runtime that did not, on the row.

EVERY STAGE IS CALLED ON EVERY TICK. `docs/rules/perception.md` caveat 8: the old
service's unchanged branch returned early, so a 304 streak "looked like
presence" -- tracks were never aged and the room model never ticked, and a camera
frozen on one frame kept everyone in the room forever. There is no early return
in this loop. A frozen camera and a dark camera both reach every stage with
`FrameSlot.fresh=False`, a real `age_s` and a `camera` state, which is the only
shape in which Part B's tracker can age them identically.
`test_the_tick_calls_every_stage_on_a_frozen_camera` pins that.

THE RING. `docs/rules/perception.md` section 10 ("Tick phases") records RRRobot
keeping per-phase milliseconds in a 200-sample window. The same here, sized to
the pull rate so the window is about a minute at 8 Hz, and drained into one
`ledger` row a minute rather than read over a debug HTTP server (which
`REWRITE-PLAN.md` 6.3 drops).

THE LEDGER. `source` is `perception`, the value `brain/store/schema.sql` has
CHECK-constrained since migration 0001 and
`brain/src/brain/store/migrations/0005_ledger_sources.sql:107` re-declares --
verified in the live schema before anything here relied on it. Writes go over the
store's unix socket (`docs/contracts/store.md`, "The socket form is the same four
calls as JSON lines ... Perception is the only planned client"), which
`StoreSocketLedger` below speaks directly rather than by importing the brain: the
wire format is four JSON lines and perception must stay able to run in its own
venv on its own box (Part C.4's second arm).

**The socket is live since 2026-09-11 23:56Z** (Part A.4's authorised
`deploy/brain.service` edit: `RuntimeDirectory=hexapod`, so the socket lands
under `$XDG_RUNTIME_DIR` at `/run/user/1000/hexapod/store.sock` and
`BRAIN_STORE_SOCKET` in `deploy/brain.env.example` points at it). The code
default below stays the path `docs/contracts/store.md` names; the deployed unit
sets `PERCEPTION_STORE_SOCKET` to the runtime-directory path. A socket that is
absent still costs nothing: the sink falls back to the log with a warning and
the loop runs.

Part B.3 adds the keyed leg beside the append one -- `StoreSocketLedger.set`,
which writes `state.room_now` (writer `perception.room`) and the `entities`
rows over the same one connection.
"""

from __future__ import annotations

import base64
import datetime as _dt
import json
import logging
import os
import signal
import socket
import statistics
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any, Protocol

from .camera_recovery import CameraRecoveryLadder
from .ingest_head import (
    CAMERA_OK,
    DARK,
    ERROR,
    FRESH,
    LEDGER_SOURCE,
    SKIPPED,
    UNCHANGED,
    AppRestarter,
    Config,
    FrameSlot,
    HeadIngest,
    NeverIdle,
    StoreIdleProbe,
    describe,
    utcnow,
)
from .row_keys import (
    APP_RESTART_REQUESTED,
    APP_RESTART_SUPPRESSED,
    CAMERA_FAULT,
    CAMERA_RECOVERED,
    HEAD_FETCH_RECOVERED,
    READ_LEGS_BOUND,
    READ_LEGS_N,
    READ_LEGS_ONCE,
    READ_LEGS_REFUSED,
    READ_LEGS_SERVED,
    READ_LEGS_SINK,
    READ_LEGS_STORE_BOUND,
    READ_LEGS_UNBOUND,
    READ_LEGS_WHY,
    STAGES_ATTEMPTS,
    STAGES_BUILT_EVENT,
    STAGES_ERROR,
    STAGES_FAILED_EVENT,
    STAGES_MODE,
    STAGES_MODE_INGEST,
    STAGES_NAMES,
    STAGES_STARTED_AT,
    STAGES_STATE_KEY,
    STORE_UPGRADED,
    SWALLOWED_WRITER,
    TICK_HEAD_ATTEMPTS,
    TICK_HEAD_BACKOFF_S,
    TICK_HEAD_FAIL_CLASS,
    TICK_HEAD_FAILURES,
    TICK_HEAD_FETCH,
    TICK_HEAD_OUTAGE_S,
    TICK_HEAD_OUTAGE_SINCE,
    TICK_HEAD_SKIPPED,
    TICK_READ_LEGS,
    TICK_STARTED,
    TICK_STOPPED,
    TICK_SUMMARY,
)
from .swallow import SwallowRecorder

log = logging.getLogger(__name__)

#: Summarise to the ledger once a minute (the brief).
SUMMARY_EVERY_S = 60.0

#: The per-stage timing ring. RRRobot kept 200 samples (rules 10, "Tick
#: phases"); at the 8 Hz default that is 25 s, so this is sized to hold a whole
#: summary window plus slack -- the summary must never report a p95 drawn from
#: fewer ticks than the window had.
RING_TICKS = 1024

#: How many distinct dropped `counters` paths are named on the tick_summary
#: row. The count and the path total are always there; the names are a courtesy
#: and are bounded, because this row is written every minute for the life of the
#: unit and a stage with a pathological `counters` must not be able to grow it
#: without limit (task 36 Part I).
DROPPED_PATHS_ON_ROW = 8

#: The writer name on every row. `docs/contracts/store.md`: "`writer` is the
#: process or module name". `perception.room` is reserved for Part B's room
#: writes (store.md, `state.room_now`), so the tick uses its own.
WRITER = "perception.tick"

DEFAULT_SOCKET_PATH = "/run/hexapod/store.sock"

#: HOW OFTEN A LOG-ONLY SINK RETRIES THE SOCKET IT WANTED, and the bound is
#: here rather than at a caller because there is one caller (`open_ledger`) and
#: the figure belongs beside the mechanism it paces.
#:
#: 5 s is read off the outage it repairs (results 218 section 6.4, results 219
#: step 4(a)): the brain's store server answered 13.5 s after its restart on
#: this box (2026-10-17 22:14:34Z restart, 22:14:47.682Z first answer), so a
#: 5 s cadence spends about three attempts getting there and recovers within
#: 5 s of the socket appearing -- against the 12.5 minutes and a second human
#: restart it cost on 2026-10-17 19:26Z. The cost is one `connect(2)` on a unix
#: path per 5 s per process, taken on a write that was going to the log anyway:
#: at the deployed 14 Hz that is one attempt per ~70 ticks and NEVER one per
#: write.
STORE_RETRY_EVERY_S = 5.0

#: THE PROBE'S CONNECT BOUND, which is not `StoreSocketLedger`'s 2.0 s
#: request/reply bound. A connect on an absent or refused unix path fails in
#: microseconds; the only way it blocks is a listener with a full accept
#: backlog, and that cost would be paid inside a 71 ms tick. 0.25 s caps it at
#: about three ticks once per cadence, and such a tick is counted by
#: `WindowCounters.overruns` like any other.
STORE_PROBE_CONNECT_TIMEOUT_S = 0.25

#: THE UPGRADE ROW'S EVENT NAME IS NOW REGISTERED and is imported above, not
#: spelled here. 4(a) declared it locally because its instruction forbade
#: touching `brain/` and `PERCEPTION_EVENTS` is mirrored name for name into
#: `brain/row_keys.py`; 219 step 4(b/c) was allowed both modules and registered
#: it, so this file keeps no second copy. The name is re-exported from
#: `__all__` below because `tests/rules/test_perception_store_sink_recovery.py`
#: imports it from here.


# ------------------------------------------------------------ the timing ring


def _pct(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    idx = (len(s) - 1) * q
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def _stage_path(owner: Any) -> str:
    """`FaceStage` -> `faces`, `PersonsStage` -> `persons`. Task 36 Part I.

    Only used when a stage object carries no `name` of its own. The plural is
    deliberate: it is the word the tick's own `stages` timings already use, so
    a reader sees `persons` in both halves of the row rather than `persons` in
    one and `PersonsStage` in the other.
    """
    cls = type(owner).__name__
    base = cls[:-5] if cls.endswith("Stage") else cls
    name = base.lower()
    return name if name.endswith("s") else name + "s"


class StageRing:
    """Per-stage milliseconds for the last `size` ticks, and their percentiles.

    One dict per tick, keyed by stage name, plus `total`. Stages that did not
    run on a tick simply have no key for it, so adding Part B's detector does
    not invalidate the ring -- its percentiles just start when it does.
    """

    def __init__(self, size: int = RING_TICKS) -> None:
        self._ring: deque[dict[str, float]] = deque(maxlen=size)

    def __len__(self) -> int:
        return len(self._ring)

    def add(self, sample: dict[str, float]) -> None:
        self._ring.append(sample)

    def clear(self) -> None:
        self._ring.clear()

    def stages(self) -> list[str]:
        seen: dict[str, None] = {}
        for sample in self._ring:
            for name in sample:
                seen.setdefault(name, None)
        return list(seen)

    def summary(self) -> dict[str, dict[str, float]]:
        """p50, p95, max and n per stage. The shape the brief asks for."""
        out: dict[str, dict[str, float]] = {}
        for name in self.stages():
            values = [s[name] for s in self._ring if name in s]
            if not values:
                continue
            out[name] = {
                "p50_ms": round(_pct(values, 0.50), 3),
                "p95_ms": round(_pct(values, 0.95), 3),
                "max_ms": round(max(values), 3),
                "mean_ms": round(statistics.fmean(values), 3),
                "n": len(values),
            }
        return out


# ------------------------------------------------------------------- the seam


class Stage(Protocol):
    """Part B's seam. A name, and a call that gets the slot on EVERY tick.

    The contract a stage must honour is the one caveat 8 broke: it is called
    with `slot.fresh=False` on a frozen or dark camera, and a tracker must age
    on that call exactly as it would on no frame at all. Nothing in Part A
    implements this protocol; it exists so Part B's detector, tracker and room
    model attach without touching the loop.
    """

    name: str

    def __call__(self, slot: FrameSlot) -> None: ...


# ------------------------------------------------------------------ the sinks


class LedgerSink(Protocol):
    def append(self, value: dict[str, Any], *, writer: str = ...) -> None: ...


class StoreNotYet(OSError):
    """A read leg asked a sink that wants the socket and has not got it yet.

    TASK 225. An `OSError` on purpose, because that is already the read
    contract every consumer of `query`/`get` was written against:
    `StoreSocketLedger.query` "raises on failure, never guesses", and
    `gist.SpeechProbe`, `ingest_head.StoreIdleProbe`,
    `persons_store.LedgerStore.load`, `objects.ObjectsStage._rehydrate_once`
    and `gallery.load_gallery` each already catch it and record the refusal in
    their own words. So a sink that CANNOT read yet refuses in the one way they
    all already understand, instead of handing back an empty list.

    **AND THAT IS THE WHOLE REASON IT IS NOT A RETURN VALUE.** `[]` from
    `query` and `None` from `get` are legitimate answers -- no named people, no
    pose row -- so a degraded sink that returned them would turn "I could not
    ask" into "I asked and the answer is nothing": the false ZERO, which is
    strictly worse than the stub this task removes, because the stub at least
    could not be mistaken for a measurement. `load_gallery` is the sharpest
    case: a callable `query` that returned `[]` would publish
    `provenance["queried"] = True, person_rows: 0` -- a claim that the store
    holds no named faces, from a process that never reached the store.
    """


#: The words `StoreNotYet` carries. One string, so the log line, the
#: `tick_summary` reading and a test quote the same sentence.
STORE_NOT_YET = ("no store yet: this sink wanted the store socket, has not got "
                 "it, and is retrying it; the read is REFUSED rather than "
                 "answered with an empty result")


class LogLedger:
    """Where rows go when the store socket is not there. Nothing is dropped."""

    def __init__(self, why: str = "") -> None:
        self.rows: list[dict[str, Any]] = []
        self.sets: list[tuple[str, str, dict[str, Any]]] = []
        self.why = why

    @property
    def store_bound(self) -> bool:
        """Whether this sink's reads and writes reach the store. Never for this
        class: a plain `LogLedger` is the socket DELIBERATELY DISABLED (see
        `open_ledger`), it has no `get` and no `query`, and task 225 leaves it
        exactly so -- the documented degradation for a box with no brain on it.

        Declared rather than inferred by `isinstance`, so `read_leg_binding`
        can tell "this sink says no" from "this sink does not say", which a
        `getattr(sink, "store_bound", False)` could not (CLAUDE.md: a getattr
        default cannot report ABSENT).
        """
        return False

    def append(self, value: dict[str, Any], *, writer: str = WRITER) -> None:
        self.rows.append(value)
        log.info("ledger[perception] writer=%s %s", writer, json.dumps(value, default=str))

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        """The keyed leg, for Part B.3's `state.room_now` and `entities` rows.

        Kept on the log fallback as well as on the socket so a box with no
        store still runs the whole room model and can be measured -- the rows
        are simply visible instead of durable.
        """
        self.sets.append((table, key, value))
        log.info("state[%s/%s] writer=%s %s", table, key, writer,
                 json.dumps(value, default=str))


def _wire_encode(value: Any) -> Any:
    """Bytes are not JSON. `brain/store/server.py`: "Bytes (an embedding
    vector) are not JSON, so they travel as ``{"$b64": "..."}`` in both
    directions." Spoken here rather than imported, for the same reason the rest
    of this client is: perception keeps no dependency on the brain package.

    Task 32 Part A.2 needed it: `face_prototypes.embedding` is 2048 raw bytes
    and `json.dumps` refuses them outright, so before this the keyed leg could
    carry every column of that table except the only one that matters.
    """
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"$b64": base64.b64encode(bytes(value)).decode("ascii")}
    if isinstance(value, dict):
        return {k: _wire_encode(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_wire_encode(v) for v in value]
    return value


def _wire_decode(value: Any) -> Any:
    """The other direction, so a `query` of a BLOB column hands back bytes."""
    if isinstance(value, dict):
        if set(value) == {"$b64"}:
            return base64.b64decode(value["$b64"])
        return {k: _wire_decode(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_wire_decode(v) for v in value]
    return value


#: BRIEF 745 (1): how many foreign-id replies one call discards before it
#: gives the connection up as out of step (the caller closes and reconnects).
FOREIGN_REPLIES_MAX = 8


class StoreSocketLedger:
    """`append("ledger", ...)` over the store's unix socket, synchronously.

    The wire format is `brain/src/brain/store/server.py`'s: one JSON object per
    line, `{"id", "method", "args"}` out and `{"id", "ok", "result"|"error"}`
    back, with `bytes` as `{"$b64": ...}`. Spoken here rather than imported so
    perception keeps no dependency on the brain package and can run in its own
    venv on the other box.

    A socket that is absent or has gone away never costs the loop a tick: the
    row is logged instead and the connection is retried on the next write.
    """

    def __init__(self, path: str = DEFAULT_SOCKET_PATH, *, timeout: float = 2.0,
                 connect_timeout: float | None = None) -> None:
        self.path = path
        self._timeout = timeout
        #: THE CONNECT'S OWN BOUND, which is not the call's. `timeout` is the
        #: request/reply bound and 2.0 s is right for it; a CONNECT that blocks
        #: for 2 s is paid inside a 71 ms tick, so `RetryingLogLedger`'s probe
        #: passes a short one here. The default is `timeout`, so every caller
        #: that existed before this parameter behaves exactly as it did.
        self._connect_timeout = timeout if connect_timeout is None else connect_timeout
        self._sock: socket.socket | None = None
        self._file: Any = None
        self._next_id = 0
        #: BRIEF 745 (1): ONE CALL AT A TIME ON THIS SOCKET. The vocabulary
        #: pump (its own thread) and `build_stages` (the main thread) share
        #: this client; with no lock each read "the next line" and took the
        #: other's reply (gx10-1, three restarts on 2026-12-02/03 came up
        #: ingest-only on it). Re-entrant because `query`/`get` close on a
        #: failure from inside a call.
        self._lock = threading.RLock()
        #: BRIEF 745 (1): replies refused because their id was not the
        #: request's. Each is discarded unparsed and the read is retried.
        self.foreign_replies = 0
        #: Write calls that failed after their retry, since the process
        #: started. Task 39 Part F.3 adds the three fields beside it, because
        #: a lifetime total alone cannot tell "it dropped one write at the
        #: brain's restart last Tuesday" from "it has dropped every write for
        #: seventeen hours", and on 2026-09-14/15 it was the second: 154,149
        #: of these warnings, 153,876 of them `state[room_now]`, while both
        #: sides reported healthy and the row froze at `camera_ok: false`.
        self.failures = 0
        #: Write calls attempted, so `failures` has a denominator.
        self.calls = 0
        #: Failures since the last success. THIS IS THE FAULT READING: any
        #: non-zero value means the row this client writes is stale RIGHT NOW,
        #: which a lifetime counter cannot say. Reset by the first write that
        #: lands.
        self.consecutive_failures = 0
        #: The last failure's text and what it was writing, for a reader who
        #: has the summary row but not the log.
        self.last_failure: str | None = None
        #: The last write that landed, so "never written" and "wrote and
        #: stopped" are different readings rather than the same silence.
        self.last_ok_ts: str | None = None

    def _connect(self) -> None:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self._connect_timeout)
        s.connect(self.path)
        s.settimeout(self._timeout)
        self._sock = s
        self._file = s.makefile("rwb")

    def _close(self) -> None:
        with self._lock:
            for obj in (self._file, self._sock):
                try:
                    if obj is not None:
                        obj.close()
                except OSError:
                    pass
            self._file = self._sock = None

    def _write_call(self, method: str, args: dict[str, Any], *, what: str) -> None:
        """One write call, retried once on a socket that went away.

        The retry is the whole reason a `_call` and a `_write_call` are two
        methods: a read (`query`) must raise so `StoreIdleProbe` never guesses,
        and a write must cost a row and never a tick -- Part A's rule, kept as
        Part B.3 adds `set` beside `append`.

        THE OTHER HALF OF THIS IS THE BRAIN'S, and it is written down where both
        halves can be seen at once: `docs/contracts/store.md`, "Shutdown, and
        what a client may assume" -- the brain closes every client connection at
        shutdown, a write retries once on `OSError`, a read raises and the
        client reopens. Task 36 Part A added the brain's half; before it, a
        healthy client held the brain open past SIGTERM until it was killed, so
        this retry used to be paid thirty seconds later than it is now.
        """
        self.calls += 1
        for attempt in (1, 2):
            try:
                self._call(method, args)
                self.consecutive_failures = 0
                self.last_ok_ts = utcnow()
                return
            except (OSError, ValueError) as exc:
                self._close()
                if attempt == 2:
                    self.failures += 1
                    self.consecutive_failures += 1
                    self.last_failure = f"{method} {what}: {exc}"
                    log.warning("store[perception] %s failed: %s; %s",
                                method, exc, what)

    def _call(self, method: str, args: dict[str, Any]) -> Any:
        """One request, one reply. Raises on anything that is not `ok`.

        BRIEF 745 (1): held under `_lock` from the write to the reply, so two
        threads on this client take turns; and the reply must carry THIS
        request's id. A line with another id is refused -- counted, its result
        never decoded -- and the read retried, at most `FOREIGN_REPLIES_MAX`
        times; the request is not sent again, so a write is never doubled.
        """
        with self._lock:
            if self._sock is None:
                self._connect()
            self._next_id += 1
            request_id = self._next_id
            request = {"id": request_id, "method": method, "args": _wire_encode(args)}
            self._file.write(json.dumps(request).encode("utf-8") + b"\n")
            self._file.flush()
            refused = 0
            while True:
                line = self._file.readline()
                if not line:
                    raise OSError("store socket closed mid-call")
                reply = json.loads(line)
                if isinstance(reply, dict) and reply.get("id") == request_id:
                    break
                refused += 1
                self.foreign_replies += 1
                got = reply.get("id") if isinstance(reply, dict) else None
                log.warning("store[perception] %s: refused a reply with id %r "
                            "(request %d); reading again", method, got, request_id)
                if refused >= FOREIGN_REPLIES_MAX:
                    raise OSError(f"store socket: {refused} replies with a foreign "
                                  f"id for request {request_id}")
            if not reply.get("ok"):
                err = reply.get("error") or {}
                raise OSError(f"{err.get('type')}: {err.get('message')}")
            return _wire_decode(reply.get("result"))

    def append(self, value: dict[str, Any], *, writer: str = WRITER) -> None:
        """One `ledger` row, `source = "perception"`.

        `writer` defaults to the tick's own name and is overridden by the room
        writer for its event and wake rows: `docs/contracts/store.md` says
        "`writer` is the process or module name", and `perception.room` and
        `perception.tick` are two modules sharing one connection.
        """
        self._write_call(
            "append",
            {"table": "ledger",
             "value": {"source": LEDGER_SOURCE, "json": value},
             "writer": writer},
            what=f"row: {json.dumps(value, default=str)}",
        )

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        """`Store.set` over the socket -- the keyed leg Part B.3 writes
        `state.room_now` and the `entities` rows through.

        `writer` is the caller's, not this class's: `docs/contracts/store.md`
        names `perception.room` as `state.room_now`'s writer while the tick's
        own ledger rows are `perception.tick`, and one connection carries both.
        """
        self._write_call(
            "set",
            {"table": table, "key": key, "value": value, "writer": writer},
            what=f"{table}[{key}]",
        )

    def snapshot(self) -> dict[str, Any]:
        """The store client's own health, for the `tick_summary` row.

        Task 39 Part F.3. The shape is this file's own `faults`/`camera_*`
        shape on `summary_row`: scalar counters plus a `last_*` string, so the
        reading is on a row a reader already has rather than in a log line.
        `consecutive_failures` is the one to act on -- non-zero means the rows
        this client writes are stale now.
        """
        return {
            "calls": self.calls,
            "failures": self.failures,
            "consecutive_failures": self.consecutive_failures,
            "ok": self.consecutive_failures == 0,
            "last_ok_ts": self.last_ok_ts,
            "last_failure": self.last_failure,
        }

    def close(self) -> None:
        """Let go of the socket. An asyncio `StoreServer` cannot finish
        `wait_closed()` while a client connection is still open, so a client
        that never closes hangs the brain's shutdown."""
        self._close()

    def query(self, table: str, where: dict | None = None,
              order: str | None = None, limit: int | None = None) -> list[dict]:
        """The read leg, for `StoreIdleProbe`. Raises on failure, never guesses."""
        try:
            return self._call("query", {"table": table, "where": where,
                                        "order": order, "limit": limit}) or []
        except (OSError, ValueError):
            self._close()
            raise

    def get(self, table: str, key: str) -> dict | None:
        """The keyed read, for a round-trip check. Raises like `query` does."""
        try:
            return self._call("get", {"table": table, "key": key})
        except (OSError, ValueError):
            self._close()
            raise

    @property
    def store_bound(self) -> bool:
        """Always: this sink IS the store socket. See `LogLedger.store_bound`
        for why the three sinks declare this rather than being told apart by
        `isinstance` at each reader."""
        return True


class RetryingLogLedger(LogLedger):
    """A `LogLedger` that wanted the socket, and keeps asking for it.

    WHY THIS EXISTS, FROM THE OUTAGE IT REPAIRS (results 218 section 6.4,
    results 219 step 4(a)). On 2026-10-17 a `systemctl --user restart
    brain.service perception.service` restarted both IN ONE COMMAND; perception
    started 0 s after the brain, inside the window where the brain's
    `RuntimeDirectory=hexapod` (`deploy/brain.service:234`, no
    `RuntimeDirectoryPreserve` line in either unit so systemd's default `no`
    applies) had been deleted, and `open_ledger` found no socket at
    19:26:41.681Z. `open_ledger` connects ONCE per process, so the `LogLedger`
    it returned was the sink for the LIFE of the process: perception then
    ticked NORMALLY into the log for 12.5 minutes -- 1,662 `perception.tick`
    INFO lines, ERROR 0, write-failure warnings 0, `frame.jpg` and `faces.json`
    still written, healthy on every surface but the only one that mattered --
    until a SECOND HUMAN RESTART at 19:39:09Z ended it. `source='perception'`
    rows in [19:26:39, 19:39:12) were 3 (the old process's shutdown) against
    564 in the 12.5 minutes before and 1,513 after.

    The per-call reconnect in `StoreSocketLedger._write_call` did not help and
    could not: it belongs to the socket client, and this process never held
    one. So the retry belongs HERE, at the sink chosen in its place, and a
    human restart stops being the recovery.

    WHAT IT DOES. Every write asks whether the cadence is due
    (`STORE_RETRY_EVERY_S`); at most one `connect(2)` is spent per cadence, and
    the upgrade is committed only when a row has LANDED -- `_upgrade` writes
    the `store_upgraded` row through the candidate and keeps the candidate only
    if the candidate's own counters say that write succeeded. A connect that
    returns and a store that takes a row are two different facts, and only the
    second one is the recovery.

    WHAT IT DOES NOT DO, said plainly rather than implied:

      * NOTHING WRITTEN WHILE DEGRADED IS REPLAYED. Those rows are in
        `perception.log` and in `self.rows`/`self.sets`, and this class does
        not and will not push them into the store: they have no ids, their
        order against other writers is lost, and a replay would write minutes
        of stale `state.room_now` over the live one. The upgrade row carries
        their COUNTS so the gap has a size, and `replayed` is on it as a 0 so
        no reader has to wonder.

      * TASK 225 CLOSED THE READ LEGS, AND THIS PARAGRAPH USED TO SAY THEY
        COULD NOT BE. It read: "THE READ LEGS DO NOT UPGRADE. This class has no
        `query` and no `get`, deliberately: `GistStage`, `ObjectsStage`,
        `SevStage`, `persons_store.LedgerStore` and `StoreIdleProbe` all probe
        for them with `getattr` AT CONSTRUCTION, once, before any upgrade can
        have happened." Two of those five were MISATTRIBUTED (read in the tree,
        2026-10-19): `ObjectsStage` probes at CALL time inside
        `_rehydrate_once` (`objects.py:972`) and `persons_store.LedgerStore`
        probes at call time in `why` (`persons_store.py:397`); both hold the
        SINK and would have followed it already -- what they actually do is
        READ ONCE, AT START, which no rebinding can help and which is recorded
        under `read_leg_binding` as `once_at_start`. The four legs that really
        captured a bound method are `faces_stage.FaceStage` (the gallery's
        `query`), `body_pose.PoseReader` (`get`), and `gist.SpeechProbe` /
        `sev.SpeechProbe` (`query`), plus `StoreIdleProbe` in `main`, which was
        gated out by `isinstance` and so was never built at all.

        THE COST OF THAT PARAGRAPH, MEASURED. In the cold boot of
        2026-10-18T21:14Z perception started before `store.sock` existed, so
        `tick.build_stages` bound `PoseReader` to `_no_pose_get` for the life
        of the process: `pose.absent 24,602 of 24,602`, `poses_seen 0`,
        `gaze.targets_no_pose 9,890`, `targets_built 0`,
        `camera_motion.skipped_no_pose 24,602 of 24,602`, seven `person.enter`
        rows and no `id:` among them -- a head sweeping its explore pattern for
        34 minutes with Ryan in front of it. A perception-only restart fixed
        all of it in one step. `PoseReader` was not on the list above and is
        the leg that mattered most.

        SO THIS CLASS NOW HAS `query` AND `get`, AND THEY FOLLOW THE SOCKET.
        `getattr(sink, "get", None)` returns a bound method of THIS object, and
        that method resolves `self.sock` on every call, so the reader that took
        it at start upgrades the instant this sink does, with no restart and no
        change at any call site. Both legs REFUSE while degraded, raising
        `StoreNotYet` -- never `[]` and never `None`, for the reason that
        exception's docstring gives: an empty result is a legitimate answer and
        would turn "I could not ask" into "I asked and there is nothing". Every
        consumer already handles a raising read, because
        `StoreSocketLedger.query` has always raised.

        A plain `LogLedger` -- the socket DELIBERATELY DISABLED -- still has
        neither method, so "a sink that had it from the start would reverse the
        documented degradation on a box that has no store at all" stays true
        where it was ever true: the two causes are two classes, which is this
        class's whole reason for existing.

        The WRITES -- every event row, every wake, the whole room model -- are
        unchanged.

    WHY NOT A THREAD OR A TIMER. `StoreSocketLedger` is one socket with a strict
    request/reply discipline (`gist.py:561`, `sev.py:3211`); since BRIEF 745 (1)
    its calls take turns under a lock, so a second thread through it is safe
    but serialised -- a wait, not a speed-up.
    The cadence rides on the writes the loop was making anyway and costs the
    loop nothing it was not already paying.
    """

    def __init__(self, why: str = "", *, path: str = DEFAULT_SOCKET_PATH,
                 retry_every_s: float | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 make_socket: Callable[[], Any] | None = None) -> None:
        super().__init__(why)
        self.path = path
        #: Read off the MODULE at construction, not bound as a default
        #: argument, so the cadence can be set for a process (and a test can
        #: set it to 0 and drive the mechanism without waiting 5 s).
        self.retry_every_s = (STORE_RETRY_EVERY_S if retry_every_s is None
                              else float(retry_every_s))
        self._clock = clock
        self._make_socket = make_socket or (
            lambda: StoreSocketLedger(
                self.path, connect_timeout=STORE_PROBE_CONNECT_TIMEOUT_S))
        self._started = clock()
        #: BRIEF 282 STEP 1: THE DEGRADED WINDOW's START, AS A WALL-CLOCK
        #: STAMP, TAKEN WHEN IT HAPPENS. `_started` is monotonic and
        #: `store_upgraded` carries only `degraded_s`, so the window's start
        #: can be recovered from that row ONLY by subtracting the span from
        #: `ts` -- 282 step 0's census read all seven of that row's keys and
        #: there is no `since` among them. The camera row written at the
        #: upgrade carries the window instead, and this is the end of it that
        #: cannot be stamped later: `open_ledger` builds this class only after
        #: a connect has already failed, so now IS when the store went away.
        self.started_at = utcnow()
        #: BRIEF 282 STEP 1: called ONCE, from the upgrade commit, with the
        #: window. One slot and not a list: the camera state machine is the
        #: one owner of this hook (`PerceptionTick.__init__` sets it), and a
        #: second subscriber would be a second writer of the same row.
        self.on_upgraded: Callable[[dict[str, Any]], Any] | None = None
        #: The first retry is one whole cadence away: `open_ledger` has just
        #: tried this very path and failed, microseconds ago.
        self._next_try = self._started + self.retry_every_s
        #: Connect attempts spent, the successful one included.
        self.attempts = 0
        #: The last attempt's failure, for a reader who has the summary row and
        #: not the log. A socket error and a path; never scene content.
        self.last_attempt_error: str | None = None
        #: The socket client, once one has taken a row. `None` is degraded.
        self.sock: StoreSocketLedger | None = None
        #: Monotonic seconds from this sink's construction to the upgrade.
        self.upgraded_after_s: float | None = None
        #: TASK 225, the read legs' own two counters. `reads_refused` is reads
        #: this sink turned away while degraded and `reads_served` reads it
        #: passed to the socket, so "every read leg upgraded" is a number and
        #: not an inference: a sink that upgraded and then served nothing has a
        #: reader that gave up, which reads differently from one that never
        #: asked. The per-reader counts stay where they already are
        #: (`pose.absent`/`pose.errors`, `SpeechProbe.read_errors`, the
        #: gallery's `provenance`, `LedgerStore.failures`); these two are the
        #: SINK's side of it, on the row `read_leg_binding` publishes.
        self.reads_refused = 0
        self.reads_served = 0

    # ---- the two write legs ------------------------------------------------

    def append(self, value: dict[str, Any], *, writer: str = WRITER) -> None:
        sock = self._live()
        if sock is not None:
            sock.append(value, writer=writer)
            return
        super().append(value, writer=writer)

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        sock = self._live()
        if sock is not None:
            sock.set(table, key, value, writer=writer)
            return
        super().set(table, key, value, writer=writer)

    # ---- the cadence -------------------------------------------------------

    def _live(self) -> StoreSocketLedger | None:
        """The socket if this sink holds one, else AT MOST ONE attempt per cadence.

        The two early returns are the whole guarantee: once upgraded this is an
        attribute read, and while degraded a write that arrives before
        `_next_try` costs a clock read and nothing else. The cadence is
        advanced BEFORE the attempt, so an attempt that blocks on a pathological
        listener cannot be followed immediately by another one.
        """
        if self.sock is not None:
            return self.sock
        now = self._clock()
        if now < self._next_try:
            return None
        self._next_try = now + self.retry_every_s
        self.attempts += 1
        candidate = self._make_socket()
        try:
            candidate._connect()
        except OSError as exc:
            self.last_attempt_error = f"{type(exc).__name__}: {exc}"
            candidate.close()
            return None
        if not self._upgrade(candidate, now):
            self.last_attempt_error = (
                candidate.last_failure or "connected, but the upgrade row did not land")
            candidate.close()
            return None
        return self.sock

    def _upgrade(self, candidate: StoreSocketLedger, now: float) -> bool:
        """Commit the upgrade if, and only if, a row LANDS in the store.

        THE COUNTED ROW IS THE INSTRUMENT, and it is numbers and flags only:
        the attempts spent, how long the sink was degraded, the cadence that
        paced it (so a reader of the row needs no copy of this file to know
        what bound it), how many ledger rows and keyed writes went to the log
        in that time, and `replayed: 0` -- which is not a placeholder, it is
        the statement that those rows are NOT in the store and are not coming.

        It asserts the EFFECT and not the call: `StoreSocketLedger.append`
        swallows and counts its own transport failures and never raises, so a
        bare `append` here would have proved only that the method was called.
        `consecutive_failures` and `last_ok_ts` are the candidate's own reading
        of whether the row reached the store.
        """
        row = {
            "event": STORE_UPGRADED,
            "attempts": self.attempts,
            "degraded_s": round(now - self._started, 3),
            "retry_every_s": self.retry_every_s,
            "logged_rows": len(self.rows),
            "logged_sets": len(self.sets),
            "replayed": 0,
        }
        candidate.append(row, writer=WRITER)
        if candidate.consecutive_failures or candidate.last_ok_ts is None:
            return False
        self.sock = candidate
        self.upgraded_after_s = row["degraded_s"]
        log.warning(
            "perception: the store socket at %s answered after %.3f s and %d "
            "attempt(s); %d ledger rows and %d state writes went to the log only "
            "in that time and are NOT replayed",
            self.path, row["degraded_s"], self.attempts,
            row["logged_rows"], row["logged_sets"],
        )
        self._announce_upgrade(row)
        return True

    def _announce_upgrade(self, row: dict[str, Any]) -> None:
        """BRIEF 282 STEP 1: tell the state machine the store is back. ONCE.

        CALLED AFTER THE COUNTED ROW HAS LANDED and after `self.sock` is set,
        which is both halves of the brief's "from the upgrade commit after the
        counted row lands": the callback's own row goes out through the socket
        this upgrade just committed, so it lands AFTER the instrument that
        says there was a gap at all. It cannot be called from `_live` before
        `_upgrade` returns: an upgrade that did not commit has no socket to
        write the callback's row through, and a row in the log would be the
        very loss this hook exists to answer for.

        THE WINDOW IS STAMPED, NEVER BACK-DATED. `degraded_since` was taken
        when this sink was constructed and `degraded_until` is taken here;
        `degraded_s` is the same monotonic span `store_upgraded` carries, so a
        reader can check the two stamps against it. 282 step 0's census is why
        they travel on the camera's row: `store_upgraded` has seven keys and
        no window start, so the start is recoverable from it only by
        subtracting a float from `ts`, and that row is not the one a camera
        reader joins.

        ONE CALL PER SINK. `_live` returns early once `self.sock` is set and
        there is no downgrade path, so this fires exactly once per process
        however many writes follow.

        A CALLBACK THAT RAISES DOES NOT BREAK THE WRITE that triggered the
        upgrade. The store coming back is the fact being committed here; the
        camera's state row is a consequence of it, and a sink whose `append`
        started raising because a consequence failed would turn a recovery
        into an outage. Logged at WARNING with the traceback, which is where
        a swallowed consequence can still be seen.
        """
        hook = self.on_upgraded
        if hook is None:
            return
        window = {
            "degraded_since": self.started_at,
            "degraded_until": utcnow(),
            "degraded_s": row["degraded_s"],
        }
        try:
            hook(window)
        except Exception:
            log.warning(
                "perception: the store upgraded and the camera's state row "
                "could not be written (%s)", self.path, exc_info=True)

    # ---- the two read legs, TASK 225 --------------------------------------
    #
    # Each resolves `self.sock` AT THE CALL, which is what makes a reader that
    # captured the bound method at start follow this sink into the store. The
    # cadence is NOT driven from here: a read is not a write, `_live()` spends
    # a connect and writes the `store_upgraded` row through the candidate, and
    # a read that could trigger an upgrade would put that write inside
    # `PoseReader.poll`, eight times a second, on the one path whose contract
    # is "a lost read costs a pose, never a tick". The writes carry the
    # cadence; the reads ride whatever the writes have achieved. The tick
    # writes `tick_summary` once a minute and `state.room_now` every 5 s, so
    # the upgrade is at most one `STORE_RETRY_EVERY_S` behind the socket.

    def query(self, table: str, where: dict | None = None,
              order: str | None = None, limit: int | None = None) -> list[dict]:
        """`StoreSocketLedger.query` once upgraded; `StoreNotYet` before that."""
        if self.sock is not None:
            self.reads_served += 1
            return self.sock.query(table, where=where, order=order, limit=limit)
        self.reads_refused += 1
        raise StoreNotYet(f"{STORE_NOT_YET} (query {table}; {self.why})")

    def get(self, table: str, key: str) -> dict | None:
        """`StoreSocketLedger.get` once upgraded; `StoreNotYet` before that.

        NOT `None`: `PoseReader` counts a `None` as `absent` ("there is no pose
        row") and an exception as `errors` ("the read failed"), and on a sink
        that wanted the socket and has not got it the second is the true one --
        which is exactly the distinction `_no_pose_get`'s docstring draws, kept
        for the OTHER cause, where "never had one" makes `absent` right.
        """
        if self.sock is not None:
            self.reads_served += 1
            return self.sock.get(table, key)
        self.reads_refused += 1
        raise StoreNotYet(f"{STORE_NOT_YET} (get {table}/{key}; {self.why})")

    @property
    def store_bound(self) -> bool:
        """Whether the reads and writes reach the store RIGHT NOW. See
        `LogLedger.store_bound`; this is the one of the three that moves."""
        return self.sock is not None

    # ---- what the tick already reads off its sink --------------------------

    def close(self) -> None:
        """Let go of the socket, if this sink took one.

        `PerceptionTick.run` calls `close` through `getattr` at shutdown and a
        `LogLedger` had nothing to close. This one can, and must: an asyncio
        `StoreServer` cannot finish `wait_closed()` while a client connection
        is open, so a sink that upgraded and never closed would hang the
        brain's shutdown (`StoreSocketLedger.close`).
        """
        if self.sock is not None:
            self.sock.close()

    @property
    def failures(self) -> int:
        """Store writes that did not land -- `faults.store_writes`' source.

        While degraded this is EVERY write, because every write is a store
        write that went to the log instead, and THAT IS THE NUMBER THE OUTAGE
        NEVER PRODUCED: 12.5 minutes of `tick_summary` rows carrying
        `faults.store_writes` 0 and `store` null while not one row reached the
        store. After the upgrade it is the socket client's own lifetime count;
        `PerceptionTick._store_failures_this_window` clamps the step at 0 and
        its comment already names "a client swapped mid-run".
        """
        if self.sock is not None:
            return int(self.sock.failures)
        return len(self.rows) + len(self.sets)

    def snapshot(self) -> dict[str, Any]:
        """The `tick_summary.store` reading, degraded or upgraded.

        The keys are `StoreSocketLedger.snapshot`'s six and no others
        (`row_keys.TICK_STORE`'s comment names them), so no reader of that row
        needs anything new. While degraded `ok` is False, `last_ok_ts` is None
        and `last_failure` is why the socket was not there: exactly the reading
        the outage's own rows did not carry, on the row a reader already has.
        """
        if self.sock is not None:
            return self.sock.snapshot()
        logged = len(self.rows) + len(self.sets)
        return {
            "calls": logged,
            "failures": logged,
            "consecutive_failures": logged,
            "ok": False,
            "last_ok_ts": None,
            "last_failure": self.last_attempt_error or self.why,
        }


def pose_reader_for(sink: Any, *, faces_path: Any, wall: Callable[[], float]) -> Any:
    """The tick's `PoseReader`. BRIEF 393 (2): OFF THE TICK, ON ITS OWN SOCKET.

    The deployed build (no `faces_path`, the same test 391's beat makes) reads
    the pose from a `pose-read` thread through a store-socket client of its
    own, so the tick takes the newest completed read and never waits on the
    brain's loop -- p95 about 180 ms and max 647 ms in 391's read, which was
    the tick's wait every fifth pass. Its own client because
    `StoreSocketLedger` is one socket whose calls take turns (BRIEF 745 (1)'s
    lock): a second thread on the sink's socket would wait behind the tick's.
    A sink with no socket path (the store deliberately off) and a replay keep
    the synchronous read, exactly as before.
    """
    from .body_pose import PoseReader

    get = getattr(sink, "get", None)
    path = getattr(sink, "path", None) if faces_path is None else None
    if callable(get) and isinstance(path, str) and path:
        client = StoreSocketLedger(path, connect_timeout=STORE_PROBE_CONNECT_TIMEOUT_S)
        return PoseReader(client.get, clock=wall, background=True,
                          close_get=client.close)
    return PoseReader(get if callable(get) else _no_pose_get, clock=wall)


def gesture_capture_for(sink: Any) -> Any:
    """BRIEF 802 Part A: the gesture session's capture, for the deployed path
    only, or None. Its control read runs on its own thread through a
    store-socket client of its own (`pose_reader_for`'s reason: the sink's
    socket is the tick's). None when `PERCEPTION_GESTURES_KEPT=0` or the sink
    has no socket path (the store deliberately off)."""
    from .gestures_kept import GestureCapture
    from .gestures_kept import enabled_from_env as gestures_on

    path = getattr(sink, "path", None)
    if not gestures_on() or not callable(getattr(sink, "get", None)) \
            or not isinstance(path, str) or not path:
        return None
    client = StoreSocketLedger(path, connect_timeout=STORE_PROBE_CONNECT_TIMEOUT_S)
    capture = GestureCapture(get=client.get, close_get=client.close)
    capture.start()
    return capture


def _no_pose_get(table: str, key: str) -> None:  # noqa: ARG001
    """The `get` a `LogLedger` does not have. Always `None`, never a raise.

    `PoseReader` counts a `None` as `absent` and an exception as `errors`, and
    those are different facts: `absent` is "there is no pose row", `errors` is
    "the read failed". A box with no store socket has the first and not the
    second, and a stub that raised would report a broken socket on every tick
    of a run that never had one.

    TASK 225 NARROWED WHICH SINK REACHES THIS, AND THE SENTENCE ABOVE IS WHY.
    It is now the DISABLED cause only -- a plain `LogLedger`, which is
    `PERCEPTION_STORE_SOCKET` empty, every `--record`/`--replay` cell and a box
    with no brain on it. For those "a run that never had one" is the literal
    truth and `absent` is the honest count. A `RetryingLogLedger` has its own
    `get`, which raises `StoreNotYet` while degraded and delegates to the
    socket once it answers, because there the socket WAS asked for and a
    counted `errors` is the true reading. The two causes are two classes and
    now they are two answers.
    """
    return None


@dataclass(frozen=True)
class ReadLeg:
    """One declared read leg off the tick's sink. TASK 225 step 0's population.

    A DECLARED TABLE AND NOT AN ENUMERATION OF THE LIVE OBJECTS, for the
    reason `row_keys` already gives about building a grid: a census that walks
    whatever this process happens to have built cannot report a leg that was
    never built (`StoreIdleProbe` under a log-only sink is exactly that), and
    "absent because it was gated out" is the reading this row exists for.
    `tests/rules/test_perception_store_sink_recovery.py` holds the table equal
    to the call sites, so a leg added in `build_stages` and not here reds.
    """

    #: The name on the row. Short, stable, and the reader's job rather than
    #: its class, because a class gets renamed and a job does not.
    name: str
    #: The sink method this leg resolves -- `get` or `query`.
    method: str
    #: Who holds it, as module.Class, for a reader with the row and not the tree.
    reader: str
    #: Where THIS leg's own refusals are already counted, so step 1's
    #: "counted per reader" is a citation and not a new counter per leg.
    counted: str
    #: True when the leg resolves the sink's method AT EVERY CALL, so an
    #: upgrade reaches it with no restart. False when the leg reads ONCE, at
    #: start, which no rebinding can repair -- that is a re-read, not a bind,
    #: and it is out of task 225's scope.
    follows: bool


#: EVERY READ LEG BOUND FROM THE SINK AT START, and the bound on the search
#: that closes the count (results 225 step 0 carries the census itself):
#:
#:   * the sink leaves `build_stages` in exactly SEVEN places -- an AST census
#:     of Load uses of the local name `sink` in that function -- of which two
#:     are `getattr(sink, ...)` and five hand it the object;
#:   * `getattr` over a sink/store/ledger name appears TWELVE times in
#:     `perception/src`, of which four take `query` or `get`;
#:   * exactly ONE attribute of a sink/store/ledger name is captured without
#:     being called anywhere in `perception/src`: `sink.query` at the
#:     `StoreIdleProbe` in `main`.
#:
#: `RoomStage` takes the sink and writes with `set`/`append`; its one read is
#: `seed_last_present` at start (652d, `room_seed` below);
#: `people`/`persons_store`'s many `ledger.` reads are the `AnonLedger`, a
#: different object that shares the word.
READ_LEGS: tuple[ReadLeg, ...] = (
    ReadLeg("pose", "get", "body_pose.PoseReader",
            "pose.absent / pose.errors on tick_summary.stage_counters", True),
    ReadLeg("gallery", "query", "faces_stage.FaceStage",
            "gallery.provenance.queried/error on the tick_started row", True),
    ReadLeg("gist_speech", "query", "gist.SpeechProbe",
            "gist.yield.read_errors on the tick_started row", True),
    ReadLeg("sev_speech", "query", "sev.SpeechProbe",
            "sev.yield.read_errors on the tick_started row", True),
    ReadLeg("idle_probe", "query", "ingest_head.StoreIdleProbe",
            "AppRestarter's own idle reason; a refused read is NOT idle", True),
    ReadLeg("anon_ledger", "query", "persons_store.LedgerStore",
            "persons_store.load.error and .failures (ONE read, at start)", False),
    ReadLeg("objects_rehydrate", "query", "objects.ObjectsStage",
            "objects.rehydrate.error (ONE read, on the first tick)", False),
    ReadLeg("room_seed", "query", "room.RoomStage.seed_last_present",
            "tick_started.room_seed.error (ONE read, at start; 652d)", False),
)


def read_leg_binding(sink: Any) -> dict[str, Any]:
    """`tick_summary.read_legs` and the `tick_started` row: is every read leg
    on the store?

    TASK 225 STEP 2. The startup line already names the sink class it chose
    (`ledger -> store socket ...` against `log (...); retrying ...`), and that
    line is in a log file. This is the same fact on the row a reader already
    has, so a publish step line reads it instead of inferring it from
    `targets_built` an hour later -- which is how the 2026-10-18 boot race was
    found, 34 minutes in.

    NO INSTANT AND NO AGE IS PUBLISHED HERE, deliberately. The sink already
    carries both on its `store_upgraded` row (`degraded_s`, stamped once, by
    the writer, at the upgrade) and on `tick_summary.store.last_ok_ts`. A
    second derivation of the same quantity on a sibling key is how a reader
    ends up asserting "this published instant plus this published age is now",
    which is the shape that cost task 229 a whole receipt the same night.
    These are flags, names and counts.

    `store_bound` has THREE states and the third one matters: `None` means
    this sink does not declare the property at all -- a replay's injected
    ledger, a test fake -- which reads differently from a sink that says no.
    A `getattr(sink, "store_bound", False)` could not tell those apart, and
    that is this task's own subject turned on its instrument.
    """
    bound = sink.store_bound if hasattr(sink, "store_bound") else None
    resolves = {leg.name: callable(getattr(sink, leg.method, None))
                for leg in READ_LEGS}
    on_store = [n for n, ok in resolves.items() if ok and bound is True]
    return {
        READ_LEGS_STORE_BOUND: bound,
        READ_LEGS_SINK: type(sink).__name__,
        READ_LEGS_N: len(READ_LEGS),
        READ_LEGS_BOUND: len(on_store),
        #: Legs whose method does not resolve on this sink AT ALL, by name.
        #: On a plain `LogLedger` that is every one of them, which is the
        #: documented degradation and not a fault.
        READ_LEGS_UNBOUND: sorted(n for n, ok in resolves.items() if not ok),
        #: Declared legs that read ONCE, at start. An upgrade does not repair
        #: these, so `bound` must not be read as "every leg has the store's
        #: answer" -- it is "every leg's method reaches the store now".
        READ_LEGS_ONCE: sorted(leg.name for leg in READ_LEGS if not leg.follows),
        #: The sink's own two read counters, or None when it keeps none.
        READ_LEGS_REFUSED: getattr(sink, "reads_refused", None),
        READ_LEGS_SERVED: getattr(sink, "reads_served", None),
        #: Why this sink is not the socket, verbatim from `open_ledger`.
        READ_LEGS_WHY: (getattr(sink, "why", None) or None) if bound is not True else None,
    }


def open_ledger(path: str | None = None) -> tuple[LedgerSink, str]:
    """The store socket if it is there, the log if it is not. Says which.

    TWO `LogLedger`s WITH TWO DIFFERENT CAUSES, AND ONLY ONE OF THEM RETRIES.
    The cause is the reason string this function already returned, and the two
    causes are two classes, so the disabled one has no retry code to reach
    rather than a flag that could be set wrong:

      * `PERCEPTION_STORE_SOCKET` EMPTY is the socket DELIBERATELY DISABLED --
        every `--record` and `--replay` cell forces it (results 31 Part C, "why
        the tick's store sink is OFF for every cell"), `bench/31/.../run_partd.py`
        and `partC2/run_c2.py` set it empty on purpose, and a box with no brain
        on it runs this way for ever. A sink that started polling a path nobody
        asked for would spend a connect every cadence for the life of those
        runs, and on this box -- where the env file points at the LIVE socket --
        a replay could end up writing a person into the live room. It stays a
        plain `LogLedger`.

      * A SOCKET THAT WAS ASKED FOR AND DID NOT ANSWER is the 2026-10-17
        outage, and it is the one that retries: `RetryingLogLedger`, which
        upgrades itself the moment the socket answers and writes a counted row
        saying so.
    """
    p = path or os.environ.get("PERCEPTION_STORE_SOCKET", DEFAULT_SOCKET_PATH)
    if not p:
        return LogLedger("PERCEPTION_STORE_SOCKET is empty"), "log (socket disabled)"
    sink = StoreSocketLedger(p)
    try:
        sink._connect()
    except OSError as exc:
        why = f"{p}: {type(exc).__name__}: {exc}"
        log.warning(
            "perception: no store socket at %s (%s); ledger rows go to the log "
            "and THE SOCKET IS RETRIED every %.1f s until it answers, when this "
            "sink upgrades itself and writes a '%s' row. "
            "The brain skips the socket when its parent directory does not exist "
            "(deploy/brain.service, 'No /run/hexapod').",
            p, exc, STORE_RETRY_EVERY_S, STORE_UPGRADED,
        )
        return (RetryingLogLedger(why, path=p),
                f"log ({why}); retrying the socket every {STORE_RETRY_EVERY_S:g}s")
    return sink, f"store socket {p}"


def _span_s(since: str | None, at: str | None) -> float | None:
    """`at` minus `since` in seconds, both store-contract ISO stamps.

    BRIEF 274 STEP 3's ARITHMETIC, AND IT IS THE WRITER'S. `camera_recovered`
    carries both ends already and every reader that wanted the length was
    subtracting them itself -- `brain/console/perception_views.py`'s
    `row_span_s` is that subtraction, named as derived because there was no
    field. Computing it here makes it one formula with one provenance, and the
    field is honest only because step 1 made `at` the first FRESH frame's
    receipt: before that the two ends bounded the fault STATE and not the
    blindness.

    NOT CLAMPED AT ZERO, for the reason `perception_views` gives for its own
    span: `since` is derived from a monotonic delta against `time.time()` and
    `at` is a direct `utcnow()`, so a wall-clock step between them can order
    the outage's own ends wrongly. That is a defect to SEE on the row, and
    `max(0.0, ...)` would publish it as an instantaneous outage. `None` means
    the span could not be taken -- an absent `since` or a stamp that does not
    parse -- and never 0.0.
    """
    if not since or not at:
        return None
    try:
        t0 = _dt.datetime.fromisoformat(since.replace("Z", "+00:00"))
        t1 = _dt.datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        return None
    return round(t1.timestamp() - t0.timestamp(), 3)


# -------------------------------------------------------------------- counters


@dataclass
class WindowCounters:
    """What one summary window counted. Reset when the row is written."""

    started_ts: str = field(default_factory=utcnow)
    started_mono: float = field(default_factory=time.monotonic)
    ticks: int = 0
    frames_in: int = 0          # responses that carried or confirmed a frame (200 + 304)
    frames_fresh: int = 0       # a new ETag, decoded
    frames_unchanged: int = 0   # 304, or a 200 repeating the ETag
    frames_dark: int = 0        # HTTP 503
    frames_errors: int = 0      # the transport: the link, a timeout, a decode failure
    fault_reports: int = 0
    restart_requests: int = 0
    restart_suppressions: int = 0
    #: BRIEF 275. `camera_recovery` ROWS written in this window, which is a
    #: count of DECISIONS and not of actuations: a refusal, an UNAVAILABLE
    #: rung and a firing each write one. The actuation count is derivable from
    #: the rows themselves (`$.outcome` in the two `fired-...` words), so a
    #: second counter here would be a number nobody could check against the
    #: rows -- and a counter named for the attempt where the result is what
    #: matters is this repo's oldest instrument fault.
    recovery_rows: int = 0
    overruns: int = 0           # ticks that finished after their own deadline
    #: THE LAST FRAME OF THE WINDOW, NOT THE FIRST. Both are overwritten on
    #: every response that names a frame (200 and 304 alike -- a 304 confirms
    #: the same ETag, so a frozen camera's last frame is still the last frame
    #: the window saw). `last_etag` is the Pi's raw header value, quotes and
    #: all; `last_seq` is the integer the hardware encoder's capture counter
    #: put in it (`"<salt>-j<seq>"`, rules 10). Added 2026-09-12 because Part
    #: B.6's live check could not put perception's frame sequence beside the
    #: camera tool's -- the tool logs its ETag and the summary logged none, so
    #: "which frame did each path look at" was unanswerable from the rows.
    last_etag: str | None = None
    last_seq: int | None = None


# ----------------------------------------------------------------- the tick


class PerceptionTick:
    """Fetch, decode, the stages, publish. One object, one loop, one clock."""

    def __init__(
        self,
        config: Config | None = None,
        *,
        ingest: HeadIngest | None = None,
        stages: Iterable[Stage] = (),
        ledger: LedgerSink | None = None,
        restarter: AppRestarter | None = None,
        recovery: CameraRecoveryLadder | None = None,
        ring: StageRing | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        summary_every_s: float = SUMMARY_EVERY_S,
        stages_info: dict[str, Any] | None = None,
        on_stop: Callable[[float], None] | None = None,
        swallow_recorder: Any = None,
        stage_builder: StageBuilder | None = None,
        capture: Any = None,
    ) -> None:
        #: BRIEF 802 Part A: the guided gesture session's capture
        #: (`gestures_kept.GestureCapture`), offered every FRESH frame right
        #: after the poll and before the stages, independent of whether the
        #: stage set built. Its `offer` is one ring append and, during a
        #: session, one `put_nowait`; it never raises and never waits.
        self.capture = capture
        #: BRIEF 745 (2): the stage set's builder, asked again between ticks
        #: until it builds (`_retry_stages`). None: the stages are fixed.
        self._stage_builder = stage_builder
        #: TASK 113. Held only so `run()` can mark its zero at `tick_started`;
        #: the stages already hold it directly, injected at construction.
        self._swallow_recorder = swallow_recorder
        self.config = config or Config.from_env()
        self.ingest = ingest or HeadIngest(self.config, clock=clock,
                                           swallowed=swallow_recorder)
        self.stages: list[Stage] = list(stages)
        self.ledger = ledger if ledger is not None else open_ledger()[0]
        self.restarter = restarter or AppRestarter(self.config, NeverIdle(), clock=clock)
        #: BRIEF 275 STEP 2: the camera recovery ladder, beside the retired
        #: dark-only restarter and NOT replacing it. Constructed
        #: unconditionally and DISARMED unless `PERCEPTION_ALLOW_CAMERA_RECOVERY`
        #: says yes -- read at decision time, not here, for the reason
        #: `ingest_head.restart_block_reason` gives: a long-running process must
        #: not carry an arming decision taken minutes earlier. Its store read
        #: leg is `_recovery_query` below, which REFUSES rather than answering
        #: an unbound sink with an empty list.
        self.recovery = recovery or CameraRecoveryLadder(
            self.config, clock=clock, query=self._recovery_query)
        self.ring = ring or StageRing()
        #: Dropped `counters` paths already logged, so the warning is once per
        #: process per path rather than once a minute for ever (Part I).
        self._counter_drops_logged: set[str] = set()
        #: TASK 229: once per process, not once per summary row -- a warning on
        #: every row for the life of a replay is a log nobody reads.
        self._head_snapshot_warned = False
        self._clock = clock
        self._sleep = sleep
        self._summary_every_s = summary_every_s
        #: What built the stages, recorded on `tick_started` so a run's own
        #: record names its inference runtime instead of leaving it to be
        #: inferred from timings (`build_stages`).
        self.stages_info: dict[str, Any] = dict(stages_info or {})
        #: Called once with this tick's clock when the loop ends, BEFORE the
        #: `tick_stopped` row and before the ledger sink is closed. Task 32
        #: Part A.2 hangs the anonymous ledger's save-at-stop here: the socket
        #: has to still be open for it, and "saved at stop" has to mean before
        #: the run says it stopped, or a crash-free shutdown loses the minute
        #: since the last consolidate pass.
        self._on_stop = on_stop
        self.counters = WindowCounters(started_mono=clock())
        self._camera_was = CAMERA_OK
        self._fault_started_ts: str | None = None
        #: BRIEF 282 STEP 1: the close THIS PROCESS last wrote, as live state.
        #: `{"was": ..., "since": ...}`, set when the recovery row goes out and
        #: cleared when a new fault opens, so it always names the camera's
        #: current standing rather than a row's history. It is NOT a buffered
        #: row and reading it is not a replay (219 stands): it holds the two
        #: facts the state machine itself decided -- which outage closed and
        #: what it had been -- and `camera_state_after_store_upgrade` restates
        #: them with its OWN stamp. It is only ever read at an upgrade, and at
        #: an upgrade every row this process wrote went to the log, which is
        #: why no "did it land" test is needed or possible here.
        self._last_close: dict[str, Any] | None = None
        self._last_suppression: str | None = None
        self.ticks = 0
        #: `faults.store_writes`' epoch: `StoreSocketLedger.failures` as it
        #: read when the last summary row was written (task 39 Part F.3).
        self._store_failures_mark = 0
        #: BRIEF 282 STEP 1: THE WRITER OF THE ROW AT THE UPGRADE IS THIS
        #: STATE MACHINE, and the sink only calls it. Registered LAST, after
        #: every attribute the callback reads exists, and by `hasattr` because
        #: three sink classes reach this line and only `RetryingLogLedger` can
        #: ever upgrade -- a plain `LogLedger` or a live `StoreSocketLedger`
        #: has no window to report and no hook to hang this on.
        if hasattr(self.ledger, "on_upgraded"):
            self.ledger.on_upgraded = self.camera_state_after_store_upgrade

    def _retry_stages(self) -> bool:
        """BRIEF 745 (2): NO SILENT INGEST-ONLY. While the stage set has not
        built, ask the builder again on its cadence; when it builds, the tick
        runs the new stages from this tick on. True when stages were taken."""
        builder = self._stage_builder
        if builder is None or builder.built or not builder.due():
            return False
        if not builder.attempt():
            return False
        self.stages = list(builder.stages)
        self.stages_info = dict(builder.info)
        log.info("perception tick: stages built on attempt %d: %s",
                 builder.attempts, json.dumps(self.stages_info.get("stages")))
        return True

    def _recovery_query(self, table: str, where: dict | None = None,
                        order: str | None = None, limit: int | None = None) -> list[dict]:
        """The ladder's store read leg, and it RAISES rather than guessing.

        BRIEF 275's second-actuator interlock reads the brain's own
        `camera_heal` rows through this. The sink is asked for its own binding
        on every call rather than once at construction, because
        `RetryingLogLedger.store_bound` is the one of the three that MOVES: a
        tick that started before the brain did gets the socket later, and a
        binding frozen at construction would leave the interlock blind for the
        life of the process.

        `StoreNotYet` and not `[]`, for the reason that class carries in its own
        docstring: `[]` from `query` is a legitimate answer -- no brain-side
        heal -- so a degraded sink answering it would turn "I could not ask"
        into "I asked and there was none", which is the false ZERO, and here it
        would let BOTH actuators fire at once.
        """
        sink = self.ledger
        bound = sink.store_bound if hasattr(sink, "store_bound") else None
        if not bound:
            raise StoreNotYet(STORE_NOT_YET)
        return sink.query(table, where=where, order=order, limit=limit)

    # ---- one tick ----------------------------------------------------------

    def tick(self) -> FrameSlot:
        """One pass. No early return on any camera state -- that is caveat 8."""
        t_tick = time.perf_counter()
        sample: dict[str, float] = {}

        slot, result = self.ingest.poll()
        sample["fetch"] = result.fetch_ms
        if self.capture is not None and slot.fresh and slot.frame is not None:
            self.capture.offer(slot.frame)
        if slot.frame is not None and slot.fresh:
            sample["decode"] = slot.frame.decode_ms

        for stage in self.stages:
            t0 = time.perf_counter()
            try:
                stage(slot)
            except Exception:  # noqa: BLE001 -- a broken stage costs its own stage, not the loop
                log.exception("perception: stage %s raised", getattr(stage, "name", stage))
            sample[getattr(stage, "name", stage.__class__.__name__)] = (
                time.perf_counter() - t0
            ) * 1000.0

        t_pub = time.perf_counter()
        self._publish(slot, result)
        sample["publish"] = (time.perf_counter() - t_pub) * 1000.0

        sample["total"] = (time.perf_counter() - t_tick) * 1000.0
        self.ring.add(sample)
        self._count(result)
        self.ticks += 1
        return slot

    def _count(self, result: Any) -> None:
        c = self.counters
        c.ticks += 1
        if result.kind == FRESH:
            c.frames_in += 1
            c.frames_fresh += 1
        elif result.kind == UNCHANGED:
            c.frames_in += 1
            c.frames_unchanged += 1
        elif result.kind == DARK:
            c.frames_dark += 1
        elif result.kind == ERROR:
            c.frames_errors += 1
        elif result.kind == SKIPPED:
            # TASK 229: a tick the head's backoff declined counts in NEITHER
            # column. `frames_errors` means "an attempt was made and failed"
            # to every reader of `tick_summary.faults.errors`, and counting
            # non-attempts there would inflate the one number a reader uses to
            # size an outage, under its own name. The declined ticks are
            # counted under `head_fetch.skipped`, where they say what they are;
            # `attempts + skipped == ticks` is the identity that keeps them
            # findable.
            pass
        # Last wins, and a 503 or a transport error leaves the previous frame
        # standing rather than blanking it -- the window's newest named frame.
        if result.etag:
            c.last_etag = result.etag
            c.last_seq = result.seq

    # ---- publish: the fault line, the restart, the minute summary ----------

    def _publish(self, slot: FrameSlot, result: Any) -> None:
        health = self.ingest.health

        # 1. the fault line, every 10 s while faulted
        fault = health.due_report()
        if fault is not None:
            self.counters.fault_reports += 1
            self._fault_started_ts = self._fault_started_ts or fault.since_ts
            #: BRIEF 282 STEP 1: a standing fault IS the camera's current
            #: state, so the close this process wrote before it is no longer
            #: what an upgrade should restate.
            self._last_close = None
            self.ledger.append({
                "event": CAMERA_FAULT,
                "state": fault.state,
                "since": fault.since_ts,
                "seconds": round(fault.seconds, 3),
                "camera_url": self.config.camera_url,
                "pull_hz": self.config.pull_hz,
                **fault.detail,
            })

        # 1b. TASK 229: the head fetch's own recovery, once, on the first
        # success after failures. Written HERE and not in the fetcher, so
        # every transition row this module produces goes out of one place in
        # one order (`camera_fault`, this, `camera_recovered`), and the fetcher
        # keeps holding no ledger.
        #
        # WHY IT IS NOT `camera_recovered`, which is ten lines below and looks
        # like the same edge: that row fires only once `dark_after_s` 15 s has
        # elapsed, so an outage shorter than fifteen seconds produces fetch
        # failures and no camera row at all; and it describes the CAMERA's
        # state where this describes the FETCH's exception class and attempt
        # count. Measured on the live store for the 2026-10-19 episode: 679
        # `swallowed_exception` rows beside 15 `camera_fault` and 0
        # `camera_recovered`, all one event. A census that wants outages reads
        # this one; a census that wants the camera's health reads that one; and
        # neither double-counts the other.
        recovery = self.ingest.take_head_fetch_recovery()
        if recovery is not None:
            self.ledger.append({"event": HEAD_FETCH_RECOVERED, **recovery})

        # 2. the recovery, once, on the transition back
        #
        # BRIEF 274 STEP 1 IS WHAT MAKES THIS ROW TRUE, AND IT IS NOT HERE.
        # `health.state == CAMERA_OK` was reachable without a frame -- the
        # initialiser `CameraHealth._recompute` fell through to on a
        # transition between two failure kinds -- so this wrote "the camera
        # came back" carrying `last_fresh_etag`/`last_fresh_seq` from the
        # frame the outage froze on. Step 1 holds the fault until a FRESH
        # frame is observed, so `at` below is the first fresh frame's receipt
        # and the `etag`/`seq` are that frame's. The guard stays exactly as it
        # was: the fix belongs where the state is decided, and a second
        # freshness test here would be a predicate over the same quantity in
        # two places.
        if health.state == CAMERA_OK and self._camera_was != CAMERA_OK:
            at = utcnow()
            was, since = self._camera_was, self._fault_started_ts
            self.ledger.append({
                "event": CAMERA_RECOVERED,
                "was": was,
                "since": since,
                "at": at,
                #: BRIEF 274 STEP 3. How long no frame arrived, subtracted
                #: HERE so no reader has to and so the one formula has one
                #: owner. `None` when `since` is absent, never 0.0.
                "blind_for_s": _span_s(self._fault_started_ts, at),
                "etag": health.last_fresh_etag,
                "seq": health.last_fresh_seq,
            })
            self._fault_started_ts = None
            #: BRIEF 282 STEP 1. The close is now this camera's current
            #: standing, held so that a store that was DEGRADED when this row
            #: went out can be told where the camera stands the moment it
            #: comes back. The row above is not kept and is never re-sent.
            self._last_close = {"was": was, "since": since}
        self._camera_was = health.state

        # 2b. BRIEF 275 STEP 2: THE RECOVERY LADDER, ONE CALL, NO WAIT.
        #
        # Between the recovery row above and the retired restart path below,
        # and that order is the one this module already keeps: every transition
        # row goes out of one place in one order. The ladder is called on EVERY
        # tick, fault or no fault, because its episode bookkeeping and the
        # frame it is waiting for are both read off this tick's own health and
        # fetch result -- a call skipped while the camera is well is a walk
        # that never learns the camera came back.
        #
        # IT CANNOT WAIT HERE. `tick()` runs at `1/pull_hz`, so `consider`
        # takes at most one bounded request per call and holds the rest as
        # state; see `camera_recovery.py`'s docstring.
        recovery_row = self.recovery.consider(health, result)
        if recovery_row is not None:
            self.counters.recovery_rows += 1
            self.ledger.append(recovery_row)

        # 3. the restart path
        outcome = self.restarter.consider(health)
        if outcome is not None:
            if outcome.requested:
                self.counters.restart_requests += 1
                self._last_suppression = None
                self.ledger.append({
                    "event": APP_RESTART_REQUESTED,
                    "url": self.restarter.url,
                    "dark_s": round(health.dark_s, 3),
                    **outcome.as_dict(),
                })
            elif outcome.why != self._last_suppression:
                # Once per distinct reason, not once per tick: the same
                # per-transition shape `state.integration.<name>` uses, and for
                # the same reason (store.md: rule 2 never prunes `ledger`).
                self._last_suppression = outcome.why
                self.counters.restart_suppressions += 1
                self.ledger.append({
                    "event": APP_RESTART_SUPPRESSED,
                    "url": self.restarter.url,
                    "dark_s": round(health.dark_s, 3),
                    **outcome.as_dict(),
                })

        # 4. the minute summary
        if (self._clock() - self.counters.started_mono) >= self._summary_every_s:
            self.write_summary()

    # ---- the camera's state when the store comes back (BRIEF 282 STEP 1) ---

    def camera_state_after_store_upgrade(
            self, window: dict[str, Any]) -> dict[str, Any] | None:
        """Where the camera stands, written ONCE, when the store sink upgrades.

        THE DEFECT THIS ANSWERS, measured on gx10-1's live store (282 step 0,
        2026-10-25, `sqlite3 'file:...?mode=ro'`). Outage
        `$.since 2026-10-19T09:17:01.645Z` (`error`, 9 fault rows, ledger ids
        2200498..2200510, last at 09:18:38.203Z) has NO `camera_recovered` row
        in the store and is still open today, one of 8 such of the 47 distinct
        `$.since` all-time. Its close was written: the next `tick_stopped` is
        +10,016.378 s away, against 0.251 s to 8.441 s for the other seven, so
        the process was alive and saw the camera come back. It went to a
        DEGRADED sink inside `store_upgraded` id 2200514's window
        [09:18:46.491Z, 09:21:36.507Z] (`degraded_s 170.016`, `attempts 28`,
        `logged_rows 22`, `replayed 0`) and no reader of the store can tell
        that outage from one that is still open.

        AND IT IS NOT A REPLAY. 219 stands and this method does not touch
        `self.rows`: the camera's state is a STATE and the state machine knows
        it at every tick, so what goes out is the CURRENT state from
        `_fault_started_ts`, `_last_close` and `ingest.health` -- one row, or
        none. The buffered rows stay in the log, unreplayed, and
        `store_upgraded.replayed` stays 0.

        TWO BRANCHES, AND THE DISCRIMINATOR IS THE CAMERA, NOT THE RECORD:

          * the camera is OK and this process closed an outage -> the close
            the store never saw, `late_close: true`, stamped NOW. `at` IS
            `degraded_until`: one instant, one stamp, and the row says which
            instant it is rather than implying the camera returned at the
            upgrade.
          * a fault still stands -> a fresh `camera_fault` carrying the
            standing `since`, `late_fault: true`. The upgrade is not news
            about the camera, and writing a close here would close an outage
            that is still open.
          * the camera is OK and this process closed nothing -> NO ROW. The
            store missed no camera transition; a row saying so would be a
            reading of nothing.

        WHAT THE LATE CLOSE DOES NOT CARRY, and both omissions are readings:

          * NO `etag`/`seq`. `health.last_fresh_etag/seq` name the frame in
            hand NOW, which is not the frame that ended the outage -- naming
            it would be 274 step 1's own defect (a recovery row carrying a
            frame it did not return on) in a new place. ABSENT beats a frame
            identity that is merely nearby.
          * `blind_for_s` PRESENT AND `None`. The key is always written --
            `brain/console/perception_views.py:camera_outage` reads its
            absence as "an older build" -- and the duration is NOT KNOWN
            here: the camera came back somewhere inside the window and
            nothing recorded where. `at - since` off this row is an UPPER
            BOUND, which is what `late_close` tells its readers.

        The restated fault row carries every detail `CameraHealth` publishes
        and NOT `consecutive`, `http_status` or `error`: those three belong to
        `due_report`'s fault-report cadence, and this is a restatement of
        STATE, not a report. Their absence is the honest reading rather than
        three `None`s that parse.
        """
        at = str(window["degraded_until"])
        health = self.ingest.health
        if health.state == CAMERA_OK:
            close = self._last_close
            if close is None or not close.get("since"):
                return None
            row: dict[str, Any] = {
                "event": CAMERA_RECOVERED,
                "was": close["was"],
                "since": close["since"],
                "at": at,
                "blind_for_s": None,
                "late_close": True,
                **window,
            }
            self._last_close = None
        else:
            since = self._fault_started_ts
            if since is None:
                return None
            row = {
                "event": CAMERA_FAULT,
                "state": health.state,
                "since": since,
                "seconds": _span_s(since, at),
                "camera_url": self.config.camera_url,
                "pull_hz": self.config.pull_hz,
                "dark_s": round(health.dark_s, 3),
                "frozen_s": round(health.frozen_s, 3),
                "last_fresh_ts": health.last_fresh_ts,
                "last_etag": health.last_fresh_etag,
                "last_seq": health.last_fresh_seq,
                "late_fault": True,
                **window,
            }
        self.ledger.append(row)
        return row

    def stage_counters(self) -> dict[str, dict[str, Any]]:
        """Every stage's counters, by the path they live at. TASK 36 PART I.

        **THIS EXISTS BECAUSE THE SAME THING WENT WRONG THREE TIMES.** A stage
        counts something, publishes it in its own `describe()`, and nobody can
        read it live:

          * task 35 Part G added `wakes_withheld_labelled` to say the dwell-wake
            gate had bitten. `describe()` is called at `tick.py`'s `_replay`
            and nowhere else, so it reached the **replay report only** --
            `SELECT COUNT(*) FROM ledger WHERE json LIKE
            '%wakes_withheld_labelled%'` was 0 the night it landed.
          * task 36 Part D went looking for somewhere to put the count of writes
            redirected off a retired row, read `StageRing.summary` (p50, p95,
            max, mean, n -- and nothing else), and had to publish a row of its
            own instead.
          * task 36 Part H's linger counts would have been the third.

        `tick_summary` is the row a reader already has, once a minute, for the
        life of the unit. The timings have always been on it; the counters had
        nowhere to be. Now they are the sibling of `stages`.

        **The shape is a walk, not a list of names.** A stage's `describe()` is
        its own business and gets rearranged; hard-coding paths here would rot
        silently, which is the failure this method exists to end. So: walk each
        stage's `describe()`, and collect every dict called `counters`, keyed by
        the path it was found at -- `room`, `persons.tracker`, `objects`, and so
        on. A stage with no `describe()`, or none with counters in it, simply
        contributes nothing.

        The one thing a stage must do to be visible here is put its counters
        **in a dict called `counters`**. That is the whole contract, and the
        cost of not doing it has now been paid twice in one dict.
        `AnonLedger.describe()` kept `expirations` and `wakes_withheld_labelled`
        at the top level beside its thresholds when this was written, so they
        were not collected; moving them under `counters` was a change in
        `persons.py` alone, with none here. It kept `absorbs` and
        `bank_withheld` -- the two arms of the banking gate -- there for another
        thirteen days, so neither appeared in any ledger row ever written (results 113
        A.3: `json LIKE '%absorbs%'` 0 all-time against 17,701 for
        `wakes_withheld_labelled`, which had moved). Task B.0.1 moved those two
        as well, again with no change here, which is the property this method
        was built to have. A counter this walk cannot see is a counter that does
        not exist to anyone outside the process.

        A NOTE FOR A READER OF THE ROW, because this row carries both kinds: the
        stage counters collected here are whatever the stage holds, which for
        every stage today is CUMULATIVE FOR THE LIFE OF THE PROCESS, while
        `window_s`, `ticks`, `frames_*` and `faults` beside them are this
        window's (`WindowCounters`, replaced in `write_summary`). A rate out of
        a stage counter is the delta between two scrapes of one process, never
        the figure itself over a window.
        """
        out: dict[str, dict[str, Any]] = {}
        dropped: list[str] = []

        def walk(node: Any, path: str, depth: int) -> None:
            # A bound on the walk, because `describe()` is arbitrary nesting
            # written by whoever wrote the stage; four levels reaches
            # `persons.ledger.counters` with room to spare.
            if depth > 4 or not isinstance(node, dict):
                return
            for name, value in node.items():
                if name == "counters" and isinstance(value, dict):
                    # Only the scalars: a counter is a number, and a nested
                    # dict under `counters` is somebody's structured record,
                    # not something to sum or graph -- it belongs under its own
                    # key. BUT THE DROP IS NOT SILENT, which is this part's own
                    # lesson turned on itself: a stage that publishes a dict
                    # under `counters` must see that on the next row rather
                    # than never. Each dropped path is counted in
                    # `stage_counters["dropped"]` and logged once per process.
                    scalars: dict[str, Any] = {}
                    for k, v in value.items():
                        if isinstance(v, (int, float)) and not isinstance(v, bool):
                            scalars[k] = v
                        else:
                            dropped.append(f"{path}.{k}" if path else k)
                    if scalars:
                        out[path] = {**out.get(path, {}), **scalars}
                    continue
                if isinstance(value, dict):
                    walk(value, f"{path}.{name}" if path else name, depth + 1)

        # A STAGE IS SOMETIMES A BOUND METHOD, AND THE FIRST CUT OF THIS METHOD
        # COULD NOT SEE THEM -- which is the fault this whole part exists to
        # close, committed inside the fix for it. `build_stages` puts
        # `*faces.stages(), *persons.stages()` in the list (`tick.py`'s
        # `build_stages`), and those return `[self.assign_stage,
        # self.update_stage]`: bound methods carrying a `.name` for the ring,
        # and no `describe` at all. So `getattr(stage, "describe")` found
        # nothing and `persons` -- the stage with G's withheld wakes, H's
        # linger counts and the ledger's expirations -- reported `{}`.
        #
        # Resolve the owner, and key on the OWNER rather than the method: both
        # `assign` and `update` belong to one `PersonsStage` and would
        # otherwise report the same counters twice under two names, which is
        # its own quiet lie. `seen` is by identity, because two stages of the
        # same class are two stages.
        seen: list[Any] = []
        for stage in self.stages:
            owner = getattr(stage, "__self__", stage)
            if any(o is owner for o in seen):
                continue
            describe = getattr(owner, "describe", None)
            if not callable(describe):
                continue
            seen.append(owner)
            # The path is the owner's name when it has one; otherwise its
            # class, which is how the rest of this row is already keyed:
            # `FaceStage` -> `faces`, `PersonsStage` -> `persons`, matching the
            # `stages` timings beside it. NEVER the bound method's `.name` --
            # that is the ring's label ("assign", "update"), a timing and not an
            # owner, and two of them belong to one object.
            path = getattr(owner, "name", "") or _stage_path(owner)
            try:
                walk(describe(), path, 0)
            except Exception:  # noqa: BLE001 -- a report must never kill a tick
                log.warning("perception: %s.describe() failed for the counter row",
                            path or "?", exc_info=True)

        # WHAT WAS DROPPED, SAID OUT LOUD. Bounded, because this is a row that
        # goes in the ledger every minute for the life of the unit and a stage
        # with a pathological `counters` must not be able to grow it without
        # limit. The log line is once per process per path: the first tick after
        # a deploy says it, and a minute later nobody is reading the log anyway
        # -- which is why the count is on the row as well.
        if dropped:
            unique = sorted(set(dropped))
            out["dropped"] = {"n": len(dropped),
                              "paths": len(unique),
                              **{p: 1 for p in unique[:DROPPED_PATHS_ON_ROW]}}
            for path in unique:
                if path not in self._counter_drops_logged:
                    self._counter_drops_logged.add(path)
                    log.warning(
                        "perception: %s under a `counters` dict is not a scalar "
                        "and is not on the tick_summary row; a structured record "
                        "belongs under its own key (task 36 Part I)", path)
        return out

    def summary_row(self) -> dict[str, Any]:
        c = self.counters
        window = max(1e-9, self._clock() - c.started_mono)
        health = self.ingest.health
        return {
            "event": TICK_SUMMARY,
            "window_s": round(window, 3),
            "from": c.started_ts,
            "to": utcnow(),
            "ticks": c.ticks,
            "frames_in": c.frames_in,
            "frames_fresh": c.frames_fresh,
            "frames_unchanged": c.frames_unchanged,
            "in_hz": round(c.frames_in / window, 3),
            "fresh_hz": round(c.frames_fresh / window, 3),
            "pull_hz": self.config.pull_hz,
            "stages": self.ring.summary(),
            # TASK 36 PART I: the counters, beside the timings, on the row a
            # reader already has. See `stage_counters` for why this exists.
            "stage_counters": self.stage_counters(),
            "faults": {
                "dark": c.frames_dark,
                "errors": c.frames_errors,
                "reports": c.fault_reports,
                "restart_requests": c.restart_requests,
                "restart_suppressions": c.restart_suppressions,
                # BRIEF 275. Under `faults` and not at the top level because
                # this is a fault count beside the other seven, and because a
                # new TOP-LEVEL key has to be added to `TICK_SUMMARY_WRITES` in
                # BOTH key modules and to the fixtures that assert the row's
                # keys EQUAL that set.
                #
                # THE SUB-KEYS ARE A DECLARED SURFACE TOO, and this comment
                # said they were not until brief 275's review retracted the
                # survey behind it: `TICK_FAULT_WRITES`, in both key modules,
                # enumerates exactly these eight -- `recovery_rows` among them
                # since that retraction -- and `TICK_FAULTS` is the constant for
                # the key this dict HANGS ON, not the only constant over it.
                # `tests/rules/test_perception_camera_recovery.py::
                # test_the_faults_sub_keys_are_a_declared_surface_and_the_set_is_equal`
                # holds this dict EQUAL to that set; before it, the only
                # consumer tested non-membership and a 7-of-8 declaration
                # redded nothing.
                "recovery_rows": c.recovery_rows,
                "overruns": c.overruns,
                # TASK 39 PART F.3. Store writes that failed after their retry
                # IN THIS WINDOW, beside the other five faults. A write that
                # does not land is a fault that counts, not a WARNING that
                # carries on: on 2026-09-14/15 this number would have read
                # ~2,800 per 60 s window for seventeen hours while every other
                # field on this row said the camera was healthy, which it was.
                # The row the brain reads to know whether it can see was the
                # one not landing.
                "store_writes": self._store_failures_this_window(),
            },
            "camera": health.state,
            "camera_ok": health.camera_ok,
            "camera_dark_s": round(health.dark_s, 3),
            "camera_frozen_s": round(health.frozen_s, 3),
            "last_fresh_ts": health.last_fresh_ts,
            # WHICH FRAME THIS WINDOW ENDED ON. `last_etag` is the Pi's header
            # verbatim and `last_seq` the encoder's capture counter parsed out
            # of it, so C.5 can put perception's sequence beside the number the
            # brain's camera tool logs for the same instant instead of arguing
            # about it. The window's own last frame when it saw one; the last
            # frame seen at all when every response in the window was a 503 or
            # a transport error, which `camera`/`last_fresh_ts` already date.
            "last_etag": c.last_etag if c.last_etag else health.last_fresh_etag,
            "last_seq": c.last_seq if c.last_etag else health.last_fresh_seq,
            # TASK 39 PART F.3: the tick's own store client. `consecutive_
            # failures` non-zero means the rows perception writes are stale
            # RIGHT NOW -- the reading that did not exist when `state.room_now`
            # froze for seventeen hours. `last_ok_ts` separates "never wrote"
            # from "wrote and stopped".
            "store": self._store_snapshot(),
            # TASK 229: the head fetch's three window counters and four gauges.
            # Lifted off the ingest BY NAME, like `camera`, `camera_ok` and
            # `store` above, because the ingest is NOT in `self.stages` and the
            # `stage_counters` walk cannot see it (see `row_keys`'
            # TICK_HEAD_FETCH note). The window counters are TAKEN here, which
            # is why this is called exactly once per row.
            TICK_HEAD_FETCH: self._head_fetch_snapshot(),
            # TASK 225 STEP 2: whether every read leg off this sink is on the
            # store, on the row a reader already has. Top-level beside `store`
            # and `head_fetch` for the reason `row_keys.TICK_READ_LEGS` gives:
            # the walk under `stage_counters` takes SCALARS ONLY and would drop
            # this object's two name lists, and the legs are not a stage, so
            # there is no `describe()` for it to reach. Read off the LEDGER, so
            # a row written after an upgrade reports the upgrade.
            TICK_READ_LEGS: read_leg_binding(self.ledger),
            "decoder": self.ingest.decoder_info.name,
            "decoder_device": self.ingest.decoder_info.device,
            "connection": self.ingest.connection_mode,
        }

    def _head_fetch_snapshot(self) -> dict[str, Any]:
        """`tick_summary.head_fetch`, or an all-zero shape when the ingest
        cannot answer.

        GUARDED RATHER THAN ASSUMED, for the reason `_store_snapshot` is: a
        replay and a test inject their own ingest (`tick.py`'s `--replay`,
        `tests/rules/test_perception_ingest.py`), and a fake with no
        `head_fetch_snapshot` must not cost the summary row. The fallback is an
        all-zero dict with the declared keys present and the gauges `None`,
        never `{}` and never a missing key: an absent key and a zero counter
        are different claims, and a reader that has to tell "the ingest could
        not answer" from "nothing happened" gets `attempts` 0 with
        `outage_since` None either way -- so the absence is recorded where it
        can be seen, in the log, once.
        """
        snap = getattr(self.ingest, "head_fetch_snapshot", None)
        if callable(snap):
            return snap()
        if not self._head_snapshot_warned:
            self._head_snapshot_warned = True
            log.warning(
                "perception: this ingest has no head_fetch_snapshot(), so "
                "%s on tick_summary is an all-zero placeholder (task 229)",
                TICK_HEAD_FETCH)
        return {
            TICK_HEAD_ATTEMPTS: 0, TICK_HEAD_SKIPPED: 0, TICK_HEAD_FAILURES: 0,
            TICK_HEAD_BACKOFF_S: 0.0, TICK_HEAD_FAIL_CLASS: None,
            TICK_HEAD_OUTAGE_SINCE: None, TICK_HEAD_OUTAGE_S: None,
        }

    def _store_snapshot(self) -> dict[str, Any] | None:
        """The ledger client's health, when the client is one that counts.

        Guarded rather than assumed: replays and tests inject their own ledger
        (`tick.py`'s `--replay`, `tests/rules/test_perception_ingest.py`), and a
        fake with no `snapshot` must not cost the summary row. `None` here means
        "this run has no socket client to report", which reads differently from
        a client reporting zero failures.
        """
        snapshot = getattr(self.ledger, "snapshot", None)
        if not callable(snapshot):
            return None
        try:
            return dict(snapshot())
        except Exception:  # a broken fake never costs the summary row
            log.debug("perception: the ledger's snapshot() raised", exc_info=True)
            return None

    def _store_failures_this_window(self) -> int:
        """`faults.store_writes`: failures since the last summary row.

        `WindowCounters` resets per window and `StoreSocketLedger.failures` is
        a lifetime total, so the window's number is the difference against the
        mark taken when the last row was written. Clamped at 0 so a client
        swapped mid-run reads as no failures rather than as a negative.
        """
        total = int(getattr(self.ledger, "failures", 0) or 0)
        return max(0, total - self._store_failures_mark)

    def write_summary(self) -> dict[str, Any]:
        row = self.summary_row()
        self.ledger.append(row)
        self._store_failures_mark = int(getattr(self.ledger, "failures", 0) or 0)
        self.counters = WindowCounters(started_mono=self._clock())
        # TASK 229, AND IT BELONGS HERE AND NOWHERE ELSE. The head-fetch
        # window counters are reset beside `WindowCounters`, by the same caller
        # at the same instant, which is why `head_fetch.attempts +
        # head_fetch.skipped == ticks` on the row rather than nearly.
        #
        # THE FIRST CUT RESET THEM INSIDE `summary_row()`, which is a pure read
        # with TWO callers: this one and the replay's report assembly at
        # `:2219`. `run()`'s `finally` reaches this one first, so the replay's
        # published report carried `attempts: 0` over a run that attempted on
        # every one of 370 and 682 ticks. Every unit arm was green -- they tick
        # for 21 s against a 60 s summary window, so `write_summary` never ran
        # in them -- and 229's own replay arm is what caught it.
        self._reset_head_fetch_window()
        self.ring.clear()
        return row

    def _reset_head_fetch_window(self) -> None:
        """Start the head fetch's next window, guarded like its reader.

        Same reason `_head_fetch_snapshot` is guarded: a replay and a test
        inject their own ingest, and a fake without the method must not cost
        the summary row. A missing reset makes the counters CUMULATIVE rather
        than per-window, which the row's own declaration would then be wrong
        about -- so the absence is logged once by the reader beside it rather
        than passing in silence."""
        reset = getattr(self.ingest, "reset_head_fetch_window", None)
        if callable(reset):
            reset()

    # ---- the loop ----------------------------------------------------------

    def run(
        self,
        *,
        stop: Callable[[], bool] | None = None,
        max_ticks: int | None = None,
    ) -> None:
        """Fixed period, resync when behind (rules 10, "Tick").

        A tick that overruns its slot does not try to catch up by firing back to
        back -- that is how a slow box starts hammering the Pi -- it drops to the
        next whole slot and counts the overrun.
        """
        period = self.config.period_s
        started = {"event": TICK_STARTED, "at": utcnow(), **describe(self.ingest)}
        if self.stages_info:
            started["stages"] = self.stages_info
        self.ledger.append(started)
        # TASK 113: `swallowed_exception.since_start_s` claims to be "seconds
        # since this process's `tick_started`", so its zero is the instant that
        # row is appended -- not `__init__`, which is however long the stage
        # build took earlier. The gateway's copy takes its zero the same way.
        if self._swallow_recorder is not None:
            self._swallow_recorder.mark_start()
        next_at = self._clock()
        try:
            while True:
                if stop is not None and stop():
                    break
                if max_ticks is not None and self.ticks >= max_ticks:
                    break
                self._retry_stages()
                self.tick()
                next_at += period
                now = self._clock()
                if now > next_at:
                    self.counters.overruns += 1
                    behind = now - next_at
                    next_at += period * (int(behind / period) + 1)
                self._sleep(max(0.0, next_at - self._clock()))
        finally:
            if self.counters.ticks:
                self.write_summary()
            if self._on_stop is not None:
                try:
                    self._on_stop(self._clock())
                except Exception:  # noqa: BLE001 -- a failed save is not a failed shutdown
                    log.exception("perception: on_stop hook failed")
            #: BRIEF 274 STEP 2, AND IT IS WHY 7 OF THE 8 UNCLOSED OUTAGES ARE
            #: UNCLOSED. `camera_recovered.$.since` is the only thing that
            #: closes a `camera_fault.$.since`, and the outage's start lives in
            #: `_fault_started_ts`, in THIS process's memory. Stop the tick
            #: while a fault stands and that start dies here: the next child
            #: opens its own `since` (measured on the live store: 5 ms after
            #: its own `tick_started` on 2026-10-18T02:29:02Z) and nothing ever
            #: writes a row carrying the old one. Read 2026-10-25 over the 8
            #: unclosed `$.since` all-time: 7 have a `tick_stopped` within
            #: 300 s of their last fault row.
            #:
            #: THE OUTAGE WAS GENUINELY OPEN AT THE STOP, so this is not a
            #: missing recovery -- writing one would be the fall-through defect
            #: step 1 removes, in a new place. What was missing is the RECORD
            #: that it was abandoned and by whom, and that is this row's to
            #: carry: it is already the last row the child writes.
            #:
            #: BOTH KEYS ARE ALWAYS PRESENT. `camera_since: null` says this
            #: child stopped with no outage open; the keys ABSENT says the row
            #: was written by a build before 274. A reader cannot tell those
            #: apart from a conditional key, and "absent" and "none" are the
            #: two answers this row exists to separate.
            camera = self.ingest.health.state
            self.ledger.append({
                "event": TICK_STOPPED, "at": utcnow(), "ticks": self.ticks,
                "camera": camera,
                "camera_since": (None if camera == CAMERA_OK
                                 else self._fault_started_ts),
            })
            self.ingest.close()
            closer = getattr(self.ledger, "close", None)
            if callable(closer):
                closer()


# ------------------------------------------------------- the deployed stages


#: What `perception-tick` assembles. `full` is every stage Part B built --
#: `detect`, `identify`, `assign`, `update`, `room`, `faces_feed` -- and is the
#: default, because the deployed unit that runs none of them is an ingest
#: benchmark and not the tick the brief measures. `ingest` is Part A's bare
#: loop, for a box with no models, no GPU runtime, or a deliberate A/B.
STAGES_ENV = "PERCEPTION_STAGES"
INGEST_ONLY = ("ingest", "a", "none", "off")

#: Task 31 Part D's two stages, each its own switch, both ON by default -- the
#: brief puts them in the tick and `build_stages` degrades each to a recorded
#: absence when its model or its engine is missing, so "on" never means "fails
#: to start". `PERCEPTION_OBJECTS=0` / `PERCEPTION_GIST=0` is what an A/B cell
#: and a box with no GPU use.
OBJECTS_ENV = "PERCEPTION_OBJECTS"
GIST_ENV = "PERCEPTION_GIST"

#: TASK 42 PART B's stage, ON by default and built beside the other two. It is
#: on rather than off because the brief's Part D is a night of its events and a
#: stage that ships off produces none; it degrades to a recorded absence -- no
#: Tier A URL, or no cv2 -- exactly as `gist` and `objects` do, so "on" never
#: means "fails to start". `PERCEPTION_SEV=0` is the A/B cell and the box with
#: no engine.
#:
#: TASK 106 PART D.4: IT IS NOT A PAUSE, AND THE NEXT READER MUST NOT REACH
#: FOR IT AS ONE. It is read HERE, once, at `build_tick`, so quieting SEV for
#: a bench window through it costs a perception RESTART -- which resets every
#: SEV counter (the instrument the window is measured with), rebuilds the
#: gallery and the persons bookkeeping, and blinds the robot for the restart.
#: The runtime pause is `perception.sev.set_pause` and
#: `PERCEPTION_SEV_PAUSE_PATH`: a small file the stage re-reads on every tick,
#: checked before the gate, defaulting to RUNNING and bounded so it expires on
#: its own.
SEV_ENV = "PERCEPTION_SEV"

#: Task 33 Part C.3's stage, and the ONE switch in this file that is OFF by
#: default. `FrameSnapshot` writes the console's thumbnail; nothing in the tick
#: reads it back and no decision depends on it, and task 33 Part A gate (a) is
#: about to record that "the deployed tick's `tick_started` row names its SEVEN
#: stages". A stage attached by default would make that row say eight, on a
#: gate this slice does not own. `perception/frame_snapshot.py` carries the
#: whole argument; `deploy/perception.env.example` carries the line that turns
#: it on.
SNAPSHOT_ENV = "PERCEPTION_FRAME_SNAPSHOT"


def _env_on(name: str, default: bool = True) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    """TASK 54 B.6. A setting that cannot be read is the DEFAULT, never a
    crash and never a zero: a typo in `perception.env` must not turn the
    onset watcher into a spin loop, and a stage that will not build is a
    camera that goes blind for a config line."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
    except ValueError:
        log.warning("perception: %s=%r is not a number; using %s",
                    name, raw, default)
        return default
    return value if value > 0.0 else default


def consolidate_hook(ledger_store: Any, ledger: Any, faces: Any, *,
                     persist: bool = True) -> Callable[[float], None]:
    """What `AnonLedger` calls on its 60 s pass: save the bank, re-read the names.

    IN THAT ORDER, and the order is the whole point (task 32 Part B). The save
    is what puts a newly banked person's vectors in `face_prototypes`; the
    reload is what reads back any label `enrol_face` has written on the
    `anon:<pid>` entity row since the last pass. Saving first means the pass
    that banks a person is the pass that can also name them, so someone
    enrolled in their first minute is identifiable one minute later and not two.

    WITHOUT THE RELOAD THE ENROLMENT TOOL IS A NO-OP UNTIL THE NEXT RESTART:
    `load_gallery` ran once, in `FaceStage.__init__`, and never again, so a name
    learned in conversation could not reach `Gallery.match` for the rest of the
    process's life. That is why this is a named function with a test and not a
    lambda inside `build_stages` -- `build_stages` cannot be assembled without
    the detector and the embedder, and this seam must be testable on a box with
    no models at all.

    Neither half may cost a tick: `AnonLedger._maybe_consolidate` already wraps
    the hook, `LedgerStore.save` swallows its own store failures, and
    `FaceStage.reload_gallery` swallows its own.
    """

    def on_consolidate(now: float) -> None:
        if persist:
            ledger_store.save(ledger, now)
        faces.reload_gallery()

    return on_consolidate


def gaze_sink_path(gaze_path: str | None, faces_path: str | None) -> str | None:
    """Where the gaze document goes: explicit, else beside `faces_path`, else None.

    **TASK 149 ITEM 1 CREATED THIS HAZARD AND THIS IS THE GUARD.** The gaze
    sink now has a default path, which is what makes the producer and the
    consumer agree with no env line to forget -- and it means a run that is NOT
    the live robot would write the LIVE document unless something stopped it. A
    replay feeding recorded pixels into the live gaze document would command
    the robot's head from a room that is minutes old, which is the same fault
    the `faces_path`/`frame_path` parameters beside it already exist to
    prevent: "writing a recorded frame's faces into the live `faces.json`
    would hand the robot a ROI hint for a room that is minutes old".

    So the rule is derived rather than declared at each call site, because a
    call site is a thing that can be forgotten and `bench/35`'s two already
    were: **a run that gives a `faces_path` is not the live robot, and its gaze
    document goes beside that file.** `None` back means "the deployed path":
    the env, then `gaze.default_gaze_path()`.
    """
    if gaze_path is not None:
        return gaze_path
    if faces_path is None:
        return None
    # `os.path` and not `pathlib`: this module imports `pathlib` locally, in
    # one function, and a module-level name that only exists there is a
    # NameError the type checker does not see and `py_compile` does not either.
    return os.path.join(os.path.dirname(faces_path) or ".", "gaze-replay.json")


def build_stages(
    sink: LedgerSink | None = None,
    *,
    mode: str | None = None,
    clock: Callable[[], float] = time.monotonic,
    wall: Callable[[], float] = time.time,
    wakes: Any = None,
    faces_path: str | None = None,
    frame_path: str | None = None,
    gaze_path: str | None = None,
    persist: bool = True,
    crops: bool = True,
    swallowed: Any = None,
) -> tuple[list[Stage], dict[str, Any], Callable[[], None], Callable[[float], None]]:
    """Part B's stages, in rules 10's phase order, with what they are built on.

    WHY THIS EXISTS AT ALL. Until 2026-09-12 the only place the whole pipeline
    was assembled was `bench/31/gx10-1/tick_smoke_b*.py`, so `perception-tick`
    -- the console the unit actually runs -- pulled frames, decoded them and
    did nothing else. Every number that had a detector in it came from a bench
    script, and the deployed path could not be proved to be running the same
    code, on the same runtime, at all. It is assembled here now, once, and both
    the unit and a smoke run get it.

    The order is `docs/rules/perception.md` section 10's phase list, and it is
    not arbitrary: `faces_feed` is last because `tracker.detected()` is only
    this tick's `misses == 0` set after `assign_stage` has run.

    The returned dict is what proves the runtime. It carries
    `FaceStage.describe()`, whose `runtime` block names the runner that built
    (`tensorrt` / `cuda-ep` / `cpu-ep`), its version and, for TensorRT, the
    plan file and its size -- and `runtime_attempts`, which records every
    runtime that did NOT build and why. It goes to the log and onto the
    `tick_started` ledger row, so "which provider did this run use" is answered
    by the run's own record rather than by inference.
    """
    mode = (mode or os.environ.get(STAGES_ENV, "full") or "full").strip().lower()
    if mode in INGEST_ONLY:
        return [], {"mode": mode, "stages": []}, lambda: None, lambda _now: None
    if mode != "full":
        raise ValueError(f"{STAGES_ENV}={mode!r}: expected 'full' or 'ingest'")

    from .body_pose import HeadPoseMotion
    from .faces_feed import FacesFeed
    from .faces_stage import FaceStage
    from .gaze import GazeStage, open_sink
    from .gist import ONSET_ENV as GIST_ONSET_ENV
    from .gist import GistStage, TierBClient
    from .gist import tier_a_client as gist_tier_a_client
    from .objects import ObjectsStage
    from .people import PersonsStage
    from .persons_store import LedgerStore
    from .room import RoomStage
    from .sev import (
        LOWFIRE_NEEDS_PRESENCE,
        LOWFIRE_PRESENCE_ENV,
        MOTIONFIRE_ABSENT_GRACE_S,
        MOTIONFIRE_GRACE_ENV,
        ONSET_ENV,
        ONSET_WATCH_ENV,
        ONSET_WATCH_S,
        SevStage,
        TierAClient,
    )
    from .track import TrackManager

    # THE STORE'S READ LEG, THREADED IN. `FaceStage` used to call
    # `load_gallery()` with no argument, so the gallery was empty by
    # construction on every run this repo has ever made and nobody had asked
    # the store anything (task 32 Part A.2). A sink with no `query` -- the log
    # fallback -- passes None and the reason lands on the gallery's provenance.
    #
    # TASK 225, AND THE LINE IS UNCHANGED BECAUSE THE SINK IS WHAT CHANGED.
    # `getattr` here returns a BOUND METHOD of the sink, so on a
    # `RetryingLogLedger` -- the socket wanted and not yet there -- this is
    # `RetryingLogLedger.query`, which resolves `self.sock` at every call and
    # therefore follows the sink into the store: the 60 s
    # `FaceStage.reload_gallery` off the consolidate pass reads the real
    # gallery within one minute of the socket answering, with no restart. While
    # degraded it raises `StoreNotYet` and `load_gallery` records
    # `provenance["queried"] = False` with the error, which is what it has
    # always done for an unreachable store. The `callable` guard still matters
    # for the plain `LogLedger` (the socket DELIBERATELY disabled), which has
    # no `query` at all and must go on reporting `queried: False`.
    #
    # WHAT THE COMMENT ABOVE CLAIMS AND WHERE IT LANDS, re-read 2026-10-19:
    # `Gallery.provenance` DOES exist (`gallery.py`'s `load_gallery` builds it
    # with `source`, `reason`, `queried` and on failure `error`) and
    # `Gallery.describe()` splats it, so `FaceStage.describe()["gallery"]`
    # carries it onto the `tick_started` row. It is NOT on `tick_summary`:
    # `stage_counters` collects dicts named `counters` and `FaceStage.counters()`
    # holds none of it, so a gallery leg that never asked says so ONCE, at
    # start, and is silent on the row a reader has every minute. That is what
    # `read_leg_binding` is for.
    #
    # AMENDED BY TASK 241 STEP 3, because half of the paragraph above has
    # changed and a reader must not take the other half on trust.
    # `FaceStage.describe()` now publishes a dict named `counters`, so the six
    # counters DO reach `tick_summary` at `$.stage_counters.faces`. What is
    # still true, and is the sentence that mattered, is the clause about the
    # GALLERY PROVENANCE: it is not under `counters` and still reaches only
    # the `tick_started` row.
    #
    # TASK 241 STEP 3: `store` AND `clock`, AND THE SINK IS THE SAME OBJECT
    # `PersonsStage` AND `RoomStage` ALREADY TAKE. The faces stage had no way
    # to write a row at all, which is the other half of why a zero-face tick
    # on a fresh frame left nothing behind; it now writes two LATCHED edge rows
    # (`faces.zero_face` and `faces.embed_divergence`) through
    # `perception/faces_instruments.py`. `store=sink` on purpose, the log
    # fallback included, for the reason the `PersonsStage` line below gives:
    # the rows stay visible on a box with no store socket. `clock` is the
    # tick's own monotonic clock, so a replay's episode durations come off the
    # recorded receive times exactly as the tracker's and the room model's
    # ages do.
    query = getattr(sink, "query", None)
    faces = FaceStage(query=query if callable(query) else None,
                      store=sink, clock=clock)
    # TASK 35 PART D: THE MINT'S CROP, AND IT IS NOT A STAGE. `MintCrops` is
    # handed to `PersonsStage` because that is the one object holding the
    # frame, the track's box and the ledger's answer in the same tick; it adds
    # nothing to the ring's stage table, which task 33 Part A's gate counts.
    # ON BY DEFAULT (`mint_crops.ENABLE_ENV`), unlike the console thumbnail,
    # and OFF for a replay for the reason `--replay` forces the log sink: a
    # replay's crops would land in the live archive under pids minted from
    # pixels that are minutes or days old, and results 35 is to show "the
    # first one caught after the restart".
    mint_crops = None
    crops_record: dict[str, Any] = {"attached": False, "why": "crops=False"}
    if crops:
        from .mint_crops import MintCrops, enabled_from_env

        mint_crops = MintCrops(enabled=enabled_from_env())
        crops_record = {"attached": True, **mint_crops.describe()}
    # TASK 38 PART E: THE POSE COMES FIRST, BECAUSE THREE THINGS BELOW NEED IT.
    # `state.body_pose` is the brain's relay of contract 3.5 and the store
    # socket's read leg is the only direction that exists (`body_pose.py`).
    # With a log sink -- a box with no store socket -- there is nothing to ask,
    # and the reader counts `absent` on every tick rather than being absent
    # itself: a run that never saw a pose must look different from a run that
    # never asked, and both must look different from a healthy one.
    #
    # TASK 225: THIS LINE IS THE ONE THE BOOT RACE COST 34 MINUTES OF. On
    # 2026-10-18T21:14Z the sink was a `RetryingLogLedger` with no `get`, so
    # `pose` was bound to `_no_pose_get` for the life of the process:
    # `pose.absent 24,602 of 24,602`, `poses_seen 0`, `targets_built 0`, the
    # tracker unable to hold a bearing across frames, and the head sweeping its
    # explore pattern with Ryan in front of it. The sink now has `get` and that
    # bound method resolves `self.sock` at every call, so the reader upgrades
    # when the sink does, with no restart. `_no_pose_get` stays for the
    # DISABLED cause, where "never asked" is the truth and `absent` is honest;
    # a retrying sink raises `StoreNotYet` instead, which `PoseReader` counts
    # as `errors` with the words on `last_error` -- the reading that says "the
    # store is not here", as against `absent`'s "there is no pose row".
    #
    # BRIEF 393 (2): the deployed reader has its own client on the sink's
    # path and its own thread, which retries a missing socket every
    # `POSE_READ_RETRY_S` and counts each failure as `errors` the same way --
    # so it follows the socket into the store by itself, with no restart.
    pose = pose_reader_for(sink, faces_path=faces_path, wall=wall)
    # rules 4's camera-motion compensation, re-derived off the pose delta
    # (E.2). `objects` is attached after it is built, below; the tracker cannot
    # wait for it because `PersonsStage` builds on the tracker.
    motion = HeadPoseMotion(pose)
    persons = PersonsStage(faces, tracker=TrackManager(motion=motion),
                           clock=clock, crops=mint_crops)
    # TASK 36 PART G.1: WHAT THIS PROCESS ALREADY KNEW BEFORE IT STARTED.
    # `identity_last_seen` is in memory, so a fresh process cannot tell "never
    # met" from "seen a second ago" and fires `arrival:<name>` on its FIRST
    # sighting of a known person. Both arrival rows in this store's life are
    # that -- `away_s: null`, minutes after a restart -- and since the wake
    # transport went live on 2026-09-13 at 21:35Z they would be SPOKEN. The
    # seed is `entities.last_seen` on the named row, carried out of the join
    # `load_gallery` already runs; both clocks are read HERE, in one breath, so
    # the wall-to-monotonic conversion is consistent.
    # `getattr` and not `faces.gallery`: `Stage` is a seam (a name and a call),
    # and a stage that is not a `FaceStage` has no gallery -- a stub in a test,
    # or an ingest-only build. Reaching through the seam for an attribute it
    # does not promise is how this line failed the deployed-stage-builder test
    # on the run it was written; a build with no gallery seeds nothing and the
    # record says which, rather than the tick dying at start.
    gallery = getattr(faces, "gallery", None)
    wall_seen = getattr(gallery, "last_seen", None) if gallery is not None else None
    if wall_seen is None:
        seed_record = {"seeded": 0, "names": [], "skipped": {},
                       "why": ("no gallery on this face stage, so nothing to seed: "
                               "the first sighting of a known person would be read "
                               "as a return")}
    else:
        seeded = persons.people.seed_identity_last_seen(
            wall_seen, now=clock(), wall_now=time.time())
        seed_record = {"seeded": len(seeded), "names": sorted(seeded),
                       "skipped": dict(getattr(persons.people, "seed_skipped", {})),
                       "why": ("entities.last_seen on the id:<name> rows, so the "
                               "first sighting after a restart is not a return")}
    # `store=sink` on purpose, the log fallback included: `LogLedger.set` keeps
    # the whole room model running and visible on a box with no store socket,
    # which is how the stage is measured without writing into a live brain.
    #
    # `clock` and `wall` are the deployed defaults everywhere except a replay
    # (Part C.3), where both come from the recorded receive times so the run is
    # deterministic: the tracker, the anonymous ledger and the room model age on
    # `clock`, and `state.room_now.ts` is stamped from `wall`. Threading them
    # through here rather than reaching into the stages afterwards is what keeps
    # "the replay runs the deployed stages" true.
    # TASK 31 PART D, THE TWO STAGES, EACH ATTACHED ONLY IF IT CAN DO ITS JOB
    # AND EACH RECORDED EITHER WAY. Both are between `update` and `room` in
    # rules 10's phase order for the same reason `faces_feed` is last: `room`
    # folds what they produce (rules 9, "Gist fold" -- the fold is the
    # PUBLISHER's), so they have to have run.
    #
    # `objects` no-ops with a recorded `build_error` when the YOLO-World plan is
    # missing, exactly as `faces` records a runtime that did not build; `gist`
    # is not attached at all when no Tier B URL is configured, because a stage
    # that cannot reach its engine is a warning every 60 s and not a stage. Both
    # switches are env knobs so a box with no GPU or no engine runs Part A/B's
    # tick unchanged, which is the whole argument for `After=` in the unit.
    # BRIEF 781: the scene collector, ON (`scenes_kept.ENABLE_ENV` ends it),
    # ONE instance for SEV and the gist (one pacing across both), and never
    # for a replay, for `mint_crops`' reason above.
    scenes = None
    scenes_record: dict[str, Any] = {"attached": False, "why": "crops=False"}
    if crops:
        from .scenes_kept import ScenesKept
        from .scenes_kept import enabled_from_env as scenes_on

        scenes = ScenesKept(enabled=scenes_on(), pose=pose)
        scenes_record = {"attached": True, **scenes.describe()}
    objects = None
    gist = None
    object_record: dict[str, Any] = {"attached": False, "why": f"{OBJECTS_ENV}=off"}
    gist_record: dict[str, Any] = {"attached": False, "why": f"{GIST_ENV}=off"}
    if _env_on(OBJECTS_ENV):
        # `pose` is TASK 111 D.1: the object rows carry the bearing through the
        # head pose as well as the camera-frame one, compensated at the write
        # because that is the only moment both numbers exist -- `state.body_pose`
        # is one replaced row with no history. Same reader as `room` and `gaze`
        # take, so one staleness rule serves them all.
        # BRIEF 765: 736's thing crops, ON (`thing_crops.ENABLE_ENV` ends
        # it), and never for a replay, for `mint_crops`' reason above.
        thing_crops = None
        if crops:
            from .thing_crops import ThingCrops
            from .thing_crops import enabled_from_env as things_on

            thing_crops = ThingCrops(enabled=things_on())
        objects = ObjectsStage(faces, store=sink, clock=clock, wall=wall,
                               persons=persons, pose=pose, crops=thing_crops)
        object_record = {"attached": True, **objects.describe()}
    if _env_on(GIST_ENV):
        client = TierBClient()
        if client.url:
            # TASK 36 PART B: `store=sink` is BOTH new legs -- the `query` the
            # yield reads speech from and the `append` its rows go out on -- and
            # it is the same sink `objects` and `room` already take, so the log
            # fallback degrades the same way for all three (the gist simply does
            # not yield, and says so on `describe()["yield"]`). `wall` is the
            # replay's clock as well as the deployed one, so a replay's skip
            # rows are dated by the recording and not by today.
            # TASK 75 PART B.1: the abort on voice onset, switched here and
            # on by default. `gist.ONSET_ENV` is the gist's own knob and NOT
            # SEV's `PERCEPTION_SEV_ONSET`: the two stages read one channel
            # and are switched independently, so one env name for two
            # consumers is how a box ends up with a stage nobody meant to
            # disable.
            # BRIEF 476 (2): and Tier A outside a conversation, SEV's engine,
            # when a Tier A address is set (`gist.tier_for` is the switch).
            gist = GistStage(faces, client=client, persons=persons, clock=clock,
                             store=sink, wall=wall,
                             swallowed=swallowed,
                             onset_enabled=_env_on(GIST_ONSET_ENV, True),
                             client_a=gist_tier_a_client(), scenes=scenes)
            gist_record = {"attached": True, **gist.describe()}
        else:
            gist_record = {"attached": False,
                           "why": "no tier b url (PERCEPTION_GIST_URL / "
                                  "BRAIN_TIER_B_URL is unset)"}
    # TASK 42 PART B: THE SEV DETECTOR, AND IT IS BUILT LIKE THE OTHER TWO.
    # Beside `objects` and `gist` in rules 10's phase order and BEFORE `room`,
    # for the reason already written there: `room` folds what it produces, so
    # it has to have run. Not attached when there is no Tier A URL -- "a stage
    # that cannot reach its engine is a warning every 60 s and not a stage" --
    # and `persons` is handed in for the fail-closed actor, `pose` for the
    # ego-compensation's second witness. `pose` is READ here and never
    # `shift()`-ed: `motion` owns the only `HeadPoseMotion` and a second caller
    # of `shift()` would eat the tracker's delta (`body_pose.py:489-496`).
    sev = None
    sev_record: dict[str, Any] = {"attached": False, "why": f"{SEV_ENV}=off"}
    if _env_on(SEV_ENV):
        sev_client = TierAClient()
        if sev_client.url:
            # TASK 47: THE FIRST TRIGGER ARGUMENT THIS CALL HAS EVER PASSED.
            # Results 42 Part D recorded that the trigger constants were
            # "constructor kwargs, but `tick.py` passes no trigger arguments
            # and no env key exists", so changing one was a code edit and a
            # restart. `PERCEPTION_SEV_LOWFIRE_PRESENCE` is the first of them
            # to become a config line, and it DEFAULTS ON
            # (`sev.LOWFIRE_NEEDS_PRESENCE` True): an absent variable is the
            # gate running, and `=0` is the A/B cell that restores RRRobot's
            # "every 25 s regardless of presence".
            # TASK 54 PART B.6: the two settings the build takes. The
            # behaviour DEFAULTS ON -- an absent variable is the hold and the
            # abort running -- and `PERCEPTION_SEV_ONSET=0` is the cell that
            # restores today's path exactly: no reader, no watcher thread,
            # neither read point taken, and `gist.SpeechProbe`'s gate at
            # assembly left as the only one. The watch period is the abort's
            # latency and is a knob for the same reason the low-fire gate
            # became one: changing it should not be a code edit and a restart.
            sev = SevStage(faces, client=sev_client, swallowed=swallowed,
                           pose=pose, persons=persons,
                           store=sink, clock=clock, wall=wall,
                           lowfire_needs_presence=_env_on(
                               LOWFIRE_PRESENCE_ENV, LOWFIRE_NEEDS_PRESENCE),
                           # TASK 111 E.9: THE MOTION TRIGGER'S PRESENCE GATE,
                           # AND IT DEFAULTS OFF (`MOTIONFIRE_ABSENT_GRACE_S`
                           # 0.0). `_env_float` is the right reader and not
                           # `_env_on`: the knob IS the grace window in
                           # seconds, so there is no way to turn the gate on
                           # without saying how long the grace is, and
                           # `_env_float` already answers the default on an
                           # absent, empty, non-numeric or non-positive value
                           # -- which for this knob is OFF, the behaviour
                           # running today. Ryan's decision on E.9 is this one
                           # line in `perception.env` and a perception
                           # restart; results 106 D.6.2/D.6.3 are the numbers
                           # it is judged by and `sev.MOTIONFIRE_ABSENT_GRACE_S`
                           # carries them.
                           motionfire_absent_grace_s=_env_float(
                               MOTIONFIRE_GRACE_ENV, MOTIONFIRE_ABSENT_GRACE_S),
                           onset_enabled=_env_on(ONSET_ENV, True),
                           onset_watch_s=_env_float(ONSET_WATCH_ENV,
                                                    ONSET_WATCH_S),
                           scenes=scenes)
            sev_record = {"attached": True, **sev.describe()}
        else:
            sev_record = {"attached": False,
                          "why": "no tier a url (PERCEPTION_SEV_URL / "
                                 "BRAIN_TIER_A_URL is unset)"}
    if objects is not None:
        # rules 1: a viewpoint bump increments every object's
        # `head_positions_since_seen`. The model is the thing that holds them,
        # and this is the line that makes the two-viewpoint forget clause
        # satisfiable for the first time (E.2, `objects.bump_viewpoint`).
        motion.objects = getattr(objects, "model", None) or getattr(
            objects, "objects", None)
    room = RoomStage(persons, faces=faces, store=sink, wall=wall, wakes=wakes,
                     gist=gist, objects=objects, pose=pose, sev=sev)
    if scenes is not None:
        # BRIEF 781: the names in view on the room row this tick last
        # published (the occupancy `person.enter` is derived from).
        scenes.names_source = lambda: (room.last_payload or {}).get("names")
    # TASK 38 PART E.1. AFTER `room` and BEFORE `faces_feed`, and the position
    # is the rule `build_stages` already states: `faces_feed` is last because
    # `tracker.detected()` is only this tick's `misses == 0` set after
    # `assign_stage` has run, and this stage picks its target out of the room
    # model that `room` has just published.
    #
    # TASK 149 ITEM 1: the sink is ARMED BY DEFAULT now -- the brain-side relay
    # exists, is live and resolves the same default path -- so the sentence
    # that stood here ("the NULL sink unless PERCEPTION_GAZE_PATH is set ...
    # the reader does not exist yet") is retired. `gaze_sink_path` is what
    # keeps a replay out of the live document.
    #
    # BRIEF 391: THE BEAT IS ON FOR THE DEPLOYED PATH ONLY -- the same test
    # `gaze_sink_path` makes. A replay's clock is the recording's, so a beat
    # thread reading it would be timing a file against a clock that is not
    # running; a replay writes its document from the tick, as before.
    gaze = GazeStage(persons, pose=pose, clock=clock, wall=wall,
                     sink=open_sink(gaze_sink_path(gaze_path, faces_path),
                                    clock=wall),
                     beat=faces_path is None)
    # `faces_path=None` is the deployed behaviour (the env, then
    # $XDG_RUNTIME_DIR). A replay passes its own path instead, because writing a
    # recorded frame's faces into the live `faces.json` would hand the robot a
    # ROI hint for a room that is minutes old.
    feed = FacesFeed(persons, faces, path=faces_path)
    # Task 33 Part C.3, LAST and OFF BY DEFAULT (see `SNAPSHOT_ENV`). After
    # `faces_feed` because it is the cheapest thing in the tick to drop when a
    # frame is late, and because nothing downstream reads what it writes.
    snapshot = None
    snapshot_record: dict[str, Any] = {"attached": False, "why": f"{SNAPSHOT_ENV}=off"}
    if _env_on(SNAPSHOT_ENV, default=False):
        from .frame_snapshot import FrameSnapshot

        snapshot = FrameSnapshot(faces, path=frame_path, clock=clock)
        snapshot_record = {"attached": True, **snapshot.describe()}
    part_d: list[Stage] = [s for s in (objects, gist, sev) if s is not None]
    stages: list[Stage] = [s for s in (pose, *faces.stages(), *persons.stages(),
                                       *part_d, room, gaze, feed, snapshot)
                           if s is not None]

    def close_all() -> None:
        # BRIEF 391: the beat first, so the document stops with the tick.
        try:
            gaze.close()
        except Exception:              # noqa: BLE001 -- a close never fails a stop
            log.exception("perception: closing the gaze beat failed")
        # BRIEF 393 (2): the pose reader's thread and its own socket.
        try:
            pose.close()
        except Exception:              # noqa: BLE001 -- a close never fails a stop
            log.exception("perception: closing the pose reader failed")
        for stage in part_d:
            try:
                stage.close()          # type: ignore[attr-defined]
            except Exception:          # noqa: BLE001 -- a close never fails a stop
                log.exception("perception: closing %s failed",
                              getattr(stage, "name", stage))
        faces.close()
        if scenes is not None:
            try:
                scenes.close()
            except Exception:          # noqa: BLE001 -- a close never fails a stop
                log.exception("perception: closing the scene collector failed")
        if mint_crops is not None:
            # The worker owns a queue of pending writes; a stop that did not
            # drain it would lose the crop of the mint that happened in the
            # last second of the run, which on a restart is the most
            # interesting second there is.
            try:
                mint_crops.close()
            except Exception:          # noqa: BLE001 -- a close never fails a stop
                log.exception("perception: closing the mint crops failed")

    # THE ANONYMOUS LEDGER, LOADED BEFORE THE FIRST TICK AND SAVED ON THE 60 s
    # PASS (task 32 Part A.2, and task 31 Part E's first gate). The load is
    # here and not inside the loop because "loaded at tick start" must mean
    # before tick 1: a person standing in front of the camera when the process
    # comes up is matched against the bank on their first embedded frame, or
    # they mint a second pid and get greeted again.
    ledger_store = LedgerStore(sink, wall=wall)
    load_record: dict[str, Any] = {"loaded": False, "why": "persist=False"}
    room_seed: dict[str, Any] = {"seeded": None, "why": "persist=False"}
    try:
        if persist:
            load_record = ledger_store.load(persons.ledger, clock())
        # BRIEF 652d: the last process's `last_present_ts`, read ONCE here
        # beside the ledger's load -- before tick 1, off the frame loop -- so a
        # restart does not publish "nobody since I started" a moment after he
        # was here.
        if persist:
            room_seed = room.seed_last_present()
    except Exception:
        # BRIEF 745 (2): a build that fails here is tried again, so what it
        # already started (the pose reader, the vocabulary reader, the gaze
        # beat, the gist and SEV threads) is stopped before the next attempt.
        close_all()
        raise

    persons.ledger.on_consolidate = consolidate_hook(
        ledger_store, persons.ledger, faces, persist=persist)

    def save(now: float) -> None:
        if persist:
            ledger_store.save(persons.ledger, now)

    info = {
        "mode": "full",
        "stages": [getattr(s, "name", s.__class__.__name__) for s in stages],
        "faces": faces.describe(),
        "feed": feed.describe(),
        "persons_store": {**ledger_store.describe(), "load": load_record},
        "room_seed": room_seed,
        "identity_seed": seed_record,
        "objects": object_record,
        "gist": gist_record,
        "sev": sev_record,
        "snapshot": snapshot_record,
        "mint_crops": crops_record,
        "scenes_kept": scenes_record,
        # TASK 38 PART E, ON THE `tick_started` ROW. Both halves say what they
        # are attached to and why, so "did this run have a pose" and "did this
        # run publish gaze anywhere" are answered by the run's own record
        # rather than by inference -- the same argument the runtime block
        # already makes for which execution provider built.
        "pose": pose.describe(),
        "gaze": gaze.describe(),
        "motion": motion.describe(),
        # TASK 225 STEP 2, ON THE `tick_started` ROW AS WELL AS ON EVERY
        # `tick_summary`. Here it is the binding AT BUILD TIME, which is the
        # fact the boot race turned on; on the summary row it is live, so the
        # two together say whether the legs started degraded and whether they
        # recovered. Taken from the same function, so the two readings cannot
        # disagree about what a leg is.
        TICK_READ_LEGS: read_leg_binding(sink),
    }

    return stages, info, close_all, save


#: BRIEF 745 (2): seconds between stage-build attempts after a failure. Short
#: enough that a race that broke one build costs the robot half a minute of
#: sight, not the 49, 54 and 20 minutes of 12-02/03 (until a restart).
STAGES_RETRY_S = 30.0


def build_cause(exc: BaseException) -> tuple[str, str | None]:
    """`(the traceback's last line, where it was raised)` of a failed build.

    The last line is `Type: message`, the line a reader of the log would
    quote; `where` is the innermost frame as `file.py:line in function`."""
    import traceback

    last = "".join(traceback.format_exception_only(type(exc), exc)).strip()
    last = last.splitlines()[-1] if last else type(exc).__name__
    frames = traceback.extract_tb(exc.__traceback__)
    where = None
    if frames:
        f = frames[-1]
        where = f"{os.path.basename(f.filename)}:{f.lineno} in {f.name}"
    return last, where


class StageBuilder:
    """BRIEF 745 (2): THE STAGE SET, BUILT UNTIL IT BUILDS.

    Before 745 `main` tried `build_stages` once and, on any exception, ran the
    ingest loop for the life of the process: on 2026-12-02 20:52:27Z, 23:52:03Z
    and 2026-12-03 00:46:10Z no pose, detect, identify, room or snapshot stage
    ran for 49, 54 and 20 minutes, each until the next restart, and nothing but
    one log line and the `tick_started` row said so. Now each failure is an
    ERROR in the log and an ERROR row (`stages.failed`, with the traceback's
    last line and where), the build is tried again every `retry_s` from the
    tick loop (`PerceptionTick._retry_stages`), and every attempt rewrites
    `state.perception.stages` -- the mode `/health.perception.mode` and
    `tools/restart_ordered.py`'s step line read.
    """

    def __init__(self, build: Callable[[], tuple[Any, Any, Any, Any]], *,
                 sink: Any, clock: Callable[[], float] = time.monotonic,
                 retry_s: float = STAGES_RETRY_S) -> None:
        self._build = build
        self.sink = sink
        self._clock = clock
        self.retry_s = float(retry_s)
        self.attempts = 0
        self.built = False
        self.stages: list[Stage] = []
        self.info: dict[str, Any] = {"mode": STAGES_MODE_INGEST, "stages": []}
        self.error: str | None = None
        self.next_at: float | None = None
        self._close: Callable[[], None] = lambda: None
        self._save: Callable[[float], None] = lambda _now: None
        self.started_at = utcnow()
        self.pid = os.getpid()

    def due(self) -> bool:
        return not self.built and (self.next_at is None or self._clock() >= self.next_at)

    def attempt(self) -> bool:
        """One build. True when the stage set is in hand (or deliberately none)."""
        self.attempts += 1
        try:
            stages, info, close, save = self._build()
        except Exception as exc:  # noqa: BLE001 -- a failed build IS the record
            last, where = build_cause(exc)
            self.error = last
            self.next_at = self._clock() + self.retry_s
            log.error("perception tick: stages did not build (attempt %d): %s at %s; "
                      "running the ingest loop, trying again in %gs",
                      self.attempts, last, where, self.retry_s, exc_info=True)
            self.info = {"mode": STAGES_MODE_INGEST, "stages": [], "error": last,
                         "where": where, STAGES_ATTEMPTS: self.attempts,
                         "retry_in_s": self.retry_s}
            self._row({"event": STAGES_FAILED_EVENT, "level": "ERROR",
                       "attempt": self.attempts, "cause": last, "where": where,
                       "retry_in_s": self.retry_s})
            self._publish()
            return False
        self.built = True
        self.stages = list(stages)
        self.info = {**dict(info or {}), STAGES_ATTEMPTS: self.attempts}
        self._close, self._save = close, save
        if self.attempts > 1:
            self._row({"event": STAGES_BUILT_EVENT, "attempt": self.attempts,
                       "after": self.error, "mode": self.info.get("mode")})
        self.error = None
        self._publish()
        return True

    def close(self) -> None:
        self._close()

    def save(self, now: float) -> None:
        self._save(now)

    @property
    def mode(self) -> str:
        return str(self.info.get("mode") or STAGES_MODE_INGEST)

    def state_row(self) -> dict[str, Any]:
        return {STAGES_MODE: self.mode, STAGES_ERROR: self.error,
                STAGES_ATTEMPTS: self.attempts, STAGES_STARTED_AT: self.started_at,
                STAGES_NAMES: list(self.info.get("stages") or []),
                "pid": self.pid, "ts": utcnow()}

    def _row(self, row: dict[str, Any]) -> None:
        try:
            self.sink.append(row)
        except Exception:  # noqa: BLE001 -- the log line above already says it
            log.warning("perception tick: the %s row was not written", row.get("event"),
                        exc_info=True)

    def _publish(self) -> None:
        setter = getattr(self.sink, "set", None)
        if not callable(setter):
            return
        try:
            setter("state", STAGES_STATE_KEY, {"json": self.state_row()}, writer=WRITER)
        except Exception:  # noqa: BLE001 -- a lost mode row is not a lost tick
            log.warning("perception tick: state.%s was not written", STAGES_STATE_KEY,
                        exc_info=True)


# --------------------------------------------------------------- entry point


def main(argv: list[str] | None = None) -> int:
    """`perception-tick`. The deployed entry point, and Part C.3's two flags.

    Three modes, ONE code path. Without a flag this is the loop the unit runs.
    `--record` bolts a recorder to `HeadIngest.poll()` and changes nothing else.
    `--replay` swaps `HeadFetcher` for one that reads a recorded manifest and
    hands the whole stack the recording's clock. Part E's third gate is that
    C.3's sequences "run through the deployed entry point, never a smoke
    assembly", and the cheapest way to be sure of that is for there to be no
    other assembly to run.
    """
    import argparse

    # Imported here, not at module scope: `replay` pulls in `people`, `persons`
    # and `persistence` (and through them numpy), and Part A's promise is that a
    # box with no models and no numpy still runs the fetch, the decode and the
    # fault line. A flag nobody passed costs that box nothing.
    from . import replay as replay_mod

    ap = argparse.ArgumentParser(description="the head-camera perception tick")
    ap.add_argument("--seconds", type=float, default=0.0,
                    help="stop after this many seconds (0 = run until signalled)")
    ap.add_argument("--max-ticks", type=int, default=0)
    ap.add_argument("--log-level", default=os.environ.get("PERCEPTION_LOG_LEVEL", "INFO"))
    ap.add_argument("--record", metavar="NAME",
                    help="record this run as a golden sequence. A bare name lands "
                         f"under {replay_mod.SEQUENCE_ROOT}/<NAME>; a path with a "
                         "slash is used as given. The store sink is forced OFF.")
    ap.add_argument("--record-note", default="",
                    help="what this sequence is, onto its meta.json")
    ap.add_argument("--record-root", default=replay_mod.SEQUENCE_ROOT,
                    help="where a bare --record NAME lands")
    ap.add_argument("--force", action="store_true",
                    help="overwrite an existing sequence directory")
    ap.add_argument("--replay", metavar="DIR",
                    help="replay a recorded sequence through these same stages on "
                         "the recording's clock. The store sink is forced OFF.")
    ap.add_argument("--assert-rules", action="store_true",
                    help="with --replay: assert the rules and exit non-zero on a "
                         "failure")
    ap.add_argument("--expect", metavar="FILE",
                    help="with --replay: the labelled n_present spans "
                         f"(default: {replay_mod.EXPECT_NAME} beside the sequence)")
    ap.add_argument("--report", metavar="FILE",
                    help="with --replay: write the timeline and the assertions here")
    ap.add_argument("--derived-dir", metavar="DIR",
                    help="with --replay: where the replay's own derived output "
                         "goes (its faces document, and its frame thumbnail when "
                         f"{SNAPSHOT_ENV} is on). NEVER inside the recording: a "
                         "recording is read-only input. Default: a per-sequence "
                         "directory under the system temp dir")
    ap.add_argument("--no-verify", action="store_true",
                    help="with --replay: skip re-hashing the frames")
    args = ap.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stdout,
    )
    if args.record and args.replay:
        ap.error("--record and --replay are two different runs; pick one")

    config = Config.from_env()

    # THE STORE SINK IS OFF FOR EVERY RECORDING AND EVERY REPLAY, IN CODE.
    # `docs/results/31-head-perception-slice-1.md`, "Part C: why the tick's
    # store sink is OFF for every cell": a tick writing `unknowns: 1` into the
    # live brain while a person stands in frame re-creates the 02:38Z loop, in
    # which the room render told the model on every voice turn that an
    # unidentified person was present and it asked Ryan his name again after he
    # had answered. A capture with a person in it IS that cell, and a replay of
    # one is the same row with older pixels. Forced here rather than left to an
    # env value, because the env file on this box points at the live socket.
    if args.record or args.replay:
        why = ("--record/--replay: the store sink is OFF (results 31, "
               "'why the tick's store sink is OFF for every cell')")
        sink: LedgerSink = LogLedger(why)
        where = "log (store sink forced off for record/replay)"
        log.warning("perception tick: %s", why)
    else:
        sink, where = open_ledger()
    # TASK 113: one recorder for the process, built where the sink is and handed
    # to each owner at construction. Not a module singleton -- four of the seven
    # instrumented handlers live in objects that hold no store, and a global
    # would need a fixture in every test that builds a stage.
    swallow = SwallowRecorder(
        lambda row: sink.append(row, writer=SWALLOWED_WRITER))
    # TASK 225: A CAPABILITY CHECK, NOT AN `isinstance`. This read
    # `isinstance(sink, StoreSocketLedger)`, so a `RetryingLogLedger` got
    # `NeverIdle()` for the life of the process and the camera self-heal's idle
    # gate could never pass after a boot race -- the one leg results 219 named
    # by name ("the sink's retry cannot help a perception that needs the socket
    # at start for a read leg: `StoreIdleProbe`, the gist's speech probe, the
    # anonymous ledger's load"). `sink.query` is now a bound method that
    # follows the sink, and the direction is SAFE while it is degraded: a
    # raising `query` makes `StoreIdleProbe.idle()` return
    # `(False, "runs query failed (StoreNotYet); not assumed idle")`, which is
    # `NeverIdle`'s own answer -- "a restart that cannot be proved safe is not
    # issued". So this changes nothing before the upgrade and restores the
    # ordinary gate after it. A plain `LogLedger` still has no `query` and
    # still gets `NeverIdle()`.
    idle = (StoreIdleProbe(sink.query, swallowed=swallow)
            if callable(getattr(sink, "query", None)) else NeverIdle())

    if args.replay:
        return _replay(args, config, sink, where)

    recorder = None
    ingest = None
    if args.record:
        recorder = _open_recorder(args, config, ap)
        ingest = replay_mod.RecordingIngest(HeadIngest(config), recorder)

    # A stage set that will not build must not take the fault line down with
    # it: the whole argument for `After=` and not `Requires=` in the unit is
    # that perception keeps pulling and keeps recording when other things are
    # unhealthy, and "the GPU runtime is missing" is exactly such a condition.
    # The failure is loud, it is on the `tick_started` row, and the loop runs.
    # BRIEF 745 (2): AND IT IS TRIED AGAIN UNTIL IT BUILDS. One attempt here,
    # before `tick_started`, so the row names what the first build did; the
    # tick loop asks again every `STAGES_RETRY_S` while it has not built.
    builder = StageBuilder(lambda: build_stages(sink, swallowed=swallow), sink=sink)
    builder.attempt()

    # BRIEF 802 Part A: never for a recording (its sink is forced off, so
    # this answers None there anyway) and never for a replay (returned above).
    capture = None if recorder is not None else gesture_capture_for(sink)
    tick = PerceptionTick(
        config,
        ingest=ingest,
        capture=capture,
        stages=builder.stages,
        ledger=sink,
        restarter=AppRestarter(config, idle),
        stages_info=builder.info,
        on_stop=builder.save,
        swallow_recorder=swallow,
        stage_builder=builder,
    )
    close_stages = builder.close
    stages_info = builder.info
    log.info("perception tick: %s Hz, ledger -> %s", config.pull_hz, where)
    log.info("perception tick: %s", json.dumps(describe(tick.ingest), default=str))
    log.info("perception tick: stages %s", json.dumps(stages_info, default=str))
    log.info("perception tick: gesture capture %s", json.dumps(
        capture.describe() if capture is not None else {"attached": False},
        default=str))
    if recorder is not None:
        log.info("perception tick: RECORDING to %s", recorder.dir)

    stopping = False

    def _stop(_sig: int, _frm: Any) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    deadline = time.monotonic() + args.seconds if args.seconds > 0 else None
    try:
        tick.run(
            stop=lambda: stopping or (deadline is not None and time.monotonic() >= deadline),
            max_ticks=args.max_ticks or None,
        )
    finally:
        # The detector and the embedder hold CUDA device buffers and a stream.
        close_stages()
        if capture is not None:
            try:
                capture.close()
            except Exception:          # noqa: BLE001 -- a close never fails a stop
                log.exception("perception: closing the gesture capture failed")
    if recorder is not None:
        _report_recording(recorder)
    return 0


def _open_recorder(args: Any, config: Config, ap: Any) -> Any:
    """Where a recording lands, and the two guards on it."""
    import pathlib

    from . import replay as replay_mod

    name = args.record
    d = (pathlib.Path(name).expanduser() if ("/" in name or name.startswith("~"))
         else pathlib.Path(args.record_root).expanduser() / name)
    if (d / replay_mod.MANIFEST_NAME).exists() and not args.force:
        ap.error(f"{d} already holds a sequence; --force to overwrite it. "
                 "These are golden sequences and they stay for every later slice.")
    if "bench/" in str(d) or str(d).endswith("/bench"):
        ap.error("a sequence never goes under bench/: it contains a face and it is "
                 "tens of megabytes (CLAUDE.md's large-artefact rule; task 31 C.3). "
                 f"Use {replay_mod.SEQUENCE_ROOT}/<name>.")
    return replay_mod.SequenceRecorder(d, name=d.name, config=config,
                                       note=args.record_note)


def _report_recording(recorder: Any) -> None:
    """What the results file needs: the path, the counts, and the sha256s."""
    from . import replay as replay_mod

    meta = recorder.close()
    print(json.dumps(meta, indent=2, default=str))
    print(f"\nsequence:  {recorder.dir}")
    print(f"manifest:  {meta.get('manifest_sha256')}  {recorder.dir / replay_mod.MANIFEST_NAME}")
    print(f"frames:    {meta.get('frames_fresh')} jpeg, {meta.get('bytes', 0) / 1e6:.1f} MB "
          f"(per-frame sha256 on every manifest row)")
    print("replay it: perception-tick --replay "
          f"{recorder.dir} --assert-rules")


def _replay(args: Any, config: Config, sink: LedgerSink, where: str) -> int:
    """Part C.3's replay: the recorded frames, the recorded clock, the same stages.

    THE CLOCK IS THE FILE TIMES AND NOTHING ELSE. `ReplayClock` is advanced
    once per tick, inside `ReplayFetcher.fetch()`, to the `recv_monotonic` the
    recorder wrote for that tick (rebased to 0 at the first row) and to the wall
    time parsed from its `recv_ts`. It is handed to:

      * `HeadIngest(clock=)`     -- so `CameraHealth` ages dark/frozen on it;
      * `PerceptionTick(clock=)` -- so the cadence and the summary window use it;
      * `build_stages(clock=)`   -- so `TrackManager`, `AnonLedger` and
                                    `PeopleModel` age on it;
      * `build_stages(wall=)`    -- so `state.room_now.ts` is the recording's.

    `sleep` is a no-op, so the replay runs as fast as the decodes and the two
    networks take and gives the same answer every time.
    """
    import pathlib
    import tempfile

    from .replay import (
        RecordingWakeSink,
        ReplayClock,
        ReplayFetcher,
        RunObserver,
        Sequence,
        assert_rules,
        render,
    )
    from .room import LedgerWakeSink

    seq = Sequence.load(args.replay)
    if not args.no_verify:
        bad = seq.verify()
        if bad:
            log.error("perception replay: %s frame(s) do not match the manifest: %s",
                      len(bad), bad[:5])
            return 2
        log.info("perception replay: %s frames re-hashed against the manifest, all match",
                 seq.meta.get("frames_fresh"))

    clock = ReplayClock()
    fetcher = ReplayFetcher(seq, clock)
    ingest = HeadIngest(config, fetcher=fetcher, clock=clock.mono)
    wake_sink = RecordingWakeSink(LedgerWakeSink(sink))
    # NEVER THE LIVE PATH: a replay rebuilds `faces.json` from frames that are
    # minutes or days old, and the document the robot polls must never be handed
    # one of them (rules 12: the Pi turns it into a 2 s ROI hint for its own
    # tracker). The same argument for task 33 C.3's thumbnail: a console showing
    # a frame from a recording made minutes ago, labelled "the camera's last
    # frame", is the same lie in a different window.
    #
    # AND NEVER INSIDE THE RECORDING EITHER, which is where both of these used
    # to go (`seq.dir / "faces-replay.json"`, mode 0600, recreated on every run
    # beside the recording's own manifest.jsonl and meta.json). A recording is
    # READ-ONLY INPUT: a gate whose input its own run mutates is not re-runnable,
    # and each run reads what the last one left. Nothing in `perception/src`
    # reads either file -- they are write-only derived output -- so the only
    # effect of the old path was to dirty the input. The caller names the
    # directory (`--derived-dir`, as `--report` already works: the replay gate
    # passes its `tmp_path`); the default is a per-sequence directory under the
    # system temp dir, deterministic and outside the recording.
    if args.derived_dir:
        derived = pathlib.Path(args.derived_dir).expanduser()
    else:
        derived = pathlib.Path(tempfile.gettempdir()) / f"perception-replay-{seq.dir.name}"
    derived.mkdir(parents=True, exist_ok=True)
    faces_path = str(derived / "faces-replay.json")
    frame_path = str(derived / "frame-replay.jpg")

    # `persist` is left ON and does nothing: `--replay` forces the log sink
    # (see the header), `LedgerStore` refuses a sink with no `query`, and the
    # reason is on the `tick_started` row. A replay that silently wrote a
    # recorded person's bank into the live brain is exactly the 02:38Z fault
    # this flag pair was built to prevent.
    stages, stages_info, close_stages, save_ledger = build_stages(
        sink, clock=clock.mono, wall=clock.wall, wakes=wake_sink,
        faces_path=faces_path, frame_path=frame_path, crops=False)
    room = next((s for s in stages if getattr(s, "name", "") == "room"), None)
    if room is None:
        log.error("perception replay: no room stage built; PERCEPTION_STAGES=%s. "
                  "A replay with no room model asserts nothing.",
                  os.environ.get(STAGES_ENV, "full"))
        close_stages()
        return 2
    observer = RunObserver(room.persons, room, clock)
    stages = [*stages, observer]

    tick = PerceptionTick(
        config,
        ingest=ingest,
        stages=stages,
        ledger=sink,
        restarter=AppRestarter(config, NeverIdle(), clock=clock.mono),
        clock=clock.mono,
        sleep=lambda _s: None,
        stages_info={**stages_info, "replay": str(seq.dir),
                     "clock": "the recording's receive times"},
        on_stop=save_ledger,
    )
    log.info("perception replay: %s -- %s ticks, %.1f s recorded, ledger -> %s",
             seq.dir, len(seq.rows), seq.span_s, where)
    log.info("perception replay: faces feed redirected to %s (never the live path)",
             faces_path)

    wall0 = time.perf_counter()
    try:
        tick.run(stop=lambda: fetcher.exhausted, max_ticks=len(seq.rows))
    finally:
        close_stages()
    elapsed = time.perf_counter() - wall0

    # A REPLAY WHOSE DETECTOR NEVER RAN ASSERTS NOTHING. The workspace venv
    # deliberately carries no cv2, no nvimgcodec and no tensorrt
    # (`perception/pyproject.toml:27-66`: installing them here would put
    # `onnxruntime-gpu` over the CPU `onnxruntime` the LIVE brain's VAD loads
    # from the same directory), so the tick -- live OR replayed -- only ever
    # runs under the unit's `uv run --with` overlay. Without it
    # `detect_faces.preprocess` raises `ModuleNotFoundError: No module named
    # 'cv2'` on EVERY frame; `FaceStage.detect_stage` swallows it per-tick by
    # design ("a bad frame costs its own tick") and the run still produces a
    # full report in which no person ever appears -- R1/R4/R5 read
    # "not-exercised", R3 PASSES vacuously on an all-zero roster, nothing
    # reads `fail`, and the exit code is 0. That is precisely CLAUDE.md's
    # fault: a check that has never been seen to fail. So the run fails here.
    faces = getattr(room.persons, "faces", None)
    detected = (faces.counters().get("frames_detected", 0) if faces is not None else 0)
    fresh = sum(1 for r in observer.rows if r.get("fresh"))
    if fresh and not detected:
        why = getattr(faces, "last_error", None)
        log.error("perception replay: the detector ran on 0 of %s fresh frames "
                  "(last error: %s). A replay whose detector never ran asserts "
                  "nothing. Run it under the overlay the unit runs with "
                  "(deploy/perception.service:187): uv run --with "
                  "nvidia-nvimgcodec-cu13==0.9.0.20 --with "
                  "opencv-python-headless==5.0.0.93 --with tensorrt==11.3.0.99 "
                  "--with cuda-python==13.4.1 perception-tick --replay %s "
                  "--assert-rules",
                  fresh, why or "none recorded", seq.dir)
        return 2

    expect = seq.expectation()
    if args.expect:
        expect = json.loads(pathlib.Path(args.expect).expanduser().read_text("utf-8"))
    checks = assert_rules(observer, wake_sink.wakes, sequence=seq, expect=expect)

    print()
    print(f"replay {seq.dir.name}: {len(seq.rows)} ticks, {seq.span_s:.1f} s recorded, "
          f"replayed in {elapsed:.1f} s ({seq.span_s / elapsed:.1f}x real time)")
    print()
    print(render(checks))
    failed = [c for c in checks if c.status == "fail"]
    print()
    print(f"  pass {sum(1 for c in checks if c.status == 'pass')}   "
          f"fail {len(failed)}   "
          f"not-exercised {sum(1 for c in checks if c.status == 'not-exercised')}   "
          f"cannot-assert {sum(1 for c in checks if c.status == 'cannot-assert')}")

    if args.report:
        report = {
            "sequence": str(seq.dir),
            "sequence_meta": seq.meta,
            "replayed_at": utcnow(),
            "recorded_span_s": round(seq.span_s, 3),
            "replay_wall_s": round(elapsed, 3),
            "speedup": round(seq.span_s / elapsed, 2) if elapsed else None,
            "ticks": len(seq.rows),
            "clock": "the recording's receive times; no wall-clock read decides anything",
            "store_sink": "off",
            "stages": stages_info,
            "summary": tick.summary_row(),
            "summary_note": (
                "A REPLAY IS NOT A LATENCY MEASUREMENT -- C.1 is. In this row "
                "`fetch` is the LIVE fetch time recorded in the manifest (what "
                "the link cost when the sequence was taken) while `total` is "
                "this replay's own wall cost, which reads from a file instead "
                "and therefore excludes it. `decode`, `detect`, `identify`, "
                "`assign`, `update`, `room` and `faces_feed` ARE this box's "
                "real per-stage costs on these exact frames, which is what "
                "makes a decoder A/B on one sequence honest (results 31 C.1: "
                "\"the decoder question therefore moves to C.3's recorded "
                "sequences\"). `overruns` is meaningless in a replay: the "
                "cadence clock is the recording's."),
            "room": room.describe(),
            # Task 35 Part B: the floors as the run actually ran them -- the
            # admission floor and the count it turned away, the banking gate
            # and the absorbs it withheld. `describe()` quotes both from the
            # one place each is defined.
            "persons": room.persons.describe(),
            "wakes": wake_sink.wakes,
            "events": observer.events,
            "checks": [c.as_dict() for c in checks],
            "timeline": observer.rows,
        }
        path = pathlib.Path(args.report).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
        print(f"\nreport: {path}")

    return 1 if (failed and args.assert_rules) else 0


__all__ = [
    "DEFAULT_SOCKET_PATH", "INGEST_ONLY", "RING_TICKS", "SNAPSHOT_ENV",
    "STAGES_ENV",
    "STORE_PROBE_CONNECT_TIMEOUT_S", "STORE_RETRY_EVERY_S", "STORE_UPGRADED",
    "SUMMARY_EVERY_S", "WRITER",
    "LedgerSink", "LogLedger", "PerceptionTick", "RetryingLogLedger", "Stage",
    "StageRing",
    "StageBuilder", "StoreSocketLedger", "WindowCounters", "build_stages", "main",
    "open_ledger",
]

if __name__ == "__main__":
    raise SystemExit(main())
