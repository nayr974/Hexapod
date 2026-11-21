"""The store's unix socket: the same four calls, as JSON lines.

`docs/contracts/store.md`, Scope: "Perception and any other process write
through the brain over a unix socket carrying the same API. There is exactly one
process with the file open for writing." And API: "The socket form is the same
four calls as JSON lines, one request per line, one reply per line, over
`/run/hexapod/store.sock`. Perception is the only planned client."

Wire format, one JSON object per line, UTF-8, no framing but the newline:

    -> {"id": 1, "method": "append", "args": {"table": "ledger",
                                              "value": {...}, "writer": "perception"}}
    <- {"id": 1, "ok": true, "result": 42}
    <- {"id": 1, "ok": false, "error": {"type": "KnobBoundsError", "message": "..."}}

``id`` is echoed and is the client's; a request without one gets ``null`` back.
Errors carry the class name from `brain.store.errors`, and `StoreClient`
re-raises that class, so a caller across the socket catches `KnobBoundsError`
exactly as an in-process caller does.

Bytes (an embedding vector) are not JSON, so they travel as
``{"$b64": "..."}`` in both directions.

**Every write is checked against the client kind's ACL** (`brain/store/acl.py`,
task 31 Part B.6). The socket is the one write path the brain does not own, and
until B.6 it carried no check: a client could `set` `state.mind.proposal.ritual`
and have the robot speak that text within about ten seconds
(`docs/results/31-head-perception-slice-1.md` B.3.9). A refused write is a
WARNING line here and a `WriteRefused` reply the client re-raises -- never a
silent drop, so a perception that hits the ceiling finds out on the call.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import os
from pathlib import Path
from typing import Any

from . import errors as _errors
from .acl import PERCEPTION, ClientAcl
from .read_ahead import awaited_on_own_thread, off_the_loop
from .store import Row, Store

log = logging.getLogger(__name__)

#: The contract names this path.
DEFAULT_SOCKET_PATH = "/run/hexapod/store.sock"

METHODS = ("get", "set", "append", "query")

#: BRIEF 573: the name of the socket's own worker thread
#: (`read_ahead.own_thread`): every call any client makes is made there, one
#: at a time, in the order the lines arrived, as it was on the loop.
SOCKET_THREAD = "store-socket"

#: One line is one request; a store row of turns text is the biggest thing that
#: crosses, and 8 MiB is far past it. A longer line is a broken client.
#:
#: **THIS NUMBER WAS DECLARED HERE AND NEVER GIVEN TO ASYNCIO** (task 39 Part
#: F.1). `asyncio.start_unix_server` defaults its `StreamReader` to a 64 KiB
#: buffer, and `readline()` past that raises `LimitOverrunError`, re-raised as
#: `ValueError` -- which fell straight out of `_serve`, killed the connection,
#: and put nothing on the wire. So the real bound was 64 KiB, 128x smaller than
#: the one written down two lines above, and the `len(line) > MAX_LINE` check
#: below could never fire because `readline()` had already raised. Measured
#: cost, 2026-09-14T04:37:28 to 2026-09-15: 304,957 `ValueError` incidents in
#: `brain.log`, 154,149 `store socket closed mid-call` warnings in
#: `perception.log`, 153,876 of them `state[room_now]`, and `state.room_now`
#: frozen for seventeen hours at `camera_ok: false` while perception's camera
#: ticked at 8 Hz with zero faults. The robot spent an evening telling its
#: owner it was blind.
#:
#: Why 8 MiB and not more: it is the bound this file already chose and
#: documented, so passing it to `limit=` makes the declared bound the real one
#: rather than inventing a second number. It is 4,600x a healthy 1,807-byte
#: `state.room_now` row, 128x the 64 KiB that broke, and 160x the largest row
#: in the live `state` table tonight (`mind.predict`, 52,492 bytes). Planning
#: suggested ~16 MiB; 8 MiB is already far past any legitimate line and a
#: smaller ceiling keeps a runaway writer a bounded allocation per connection
#: rather than an unbounded one. Over it is an error REPLY (`LineTooLong`), not
#: a dropped connection -- see `_serve`.
#:
#: **NOT IMPLEMENTED, ON THE PHASE 4 NEXT-SLICE LIST: this raise is a bound,
#: not a design.** The correct shape for this protocol is a length-prefixed
#: frame (read a fixed-width length, then exactly that many bytes) rather than
#: newline-delimited JSON. A length prefix lets the server refuse an oversized
#: payload *before* buffering it, resynchronise exactly -- an over-long line
#: leaves a newline-delimited reader guessing where the next request starts --
#: and removes the need for any limit constant at all. Whoever raises this
#: number again should change the framing instead.
MAX_LINE = 8 * 1024 * 1024


def _encode(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"$b64": base64.b64encode(value).decode("ascii")}
    if isinstance(value, dict):
        return {k: _encode(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_encode(v) for v in value]
    return value


def _decode(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value) == {"$b64"}:
            return base64.b64decode(value["$b64"])
        return {k: _decode(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_decode(v) for v in value]
    return value


class StoreServer:
    """Serves one `Store` over a unix socket. The brain owns both."""

    def __init__(
        self,
        store: Store,
        path: str | os.PathLike[str] = DEFAULT_SOCKET_PATH,
        *,
        acl: ClientAcl | None = PERCEPTION,
    ) -> None:
        self._store = store
        self._path = Path(path)
        self._server: asyncio.AbstractServer | None = None
        #: Every live client connection's writer (task 36 Part A.1). See
        #: `stop()`: on Python 3.12 `asyncio.Server.wait_closed()` waits for
        #: these handlers to finish, so the shutdown path has to end them
        #: itself rather than wait for a client that has no reason to leave.
        self._clients: set[asyncio.StreamWriter] = set()
        #: The ACL every client of this socket is held to. Defaults to
        #: `acl.PERCEPTION` because the contract says perception is the only
        #: planned client; `acl=None` is an explicit, deliberate opt-out and
        #: nothing in the running brain passes it.
        self._acl = acl
        #: Refusals since start, for `/health` and for a test that counts them.
        self.refused = 0
        #: Request lines over `MAX_LINE` since start (task 39 Part F.1). On
        #: `/health` beside `refused` for the same reason: this counter is the
        #: one that was missing on 2026-09-14, when 304,957 of these were
        #: dropped connections with nothing anywhere to count them.
        self.oversize = 0

    @property
    def path(self) -> Path:
        return self._path

    @property
    def acl(self) -> ClientAcl | None:
        return self._acl

    async def start(self) -> None:
        """Bind the socket. Replaces a stale one left by a crash."""
        if self._path.parent and str(self._path.parent) not in ("", "."):
            self._path.parent.mkdir(parents=True, exist_ok=True)
        if self._path.exists():
            self._path.unlink()
        #: `limit=MAX_LINE` is the whole of task 39 Part F.1's fix: without it
        #: asyncio gives the reader a 64 KiB buffer and `readline()` raises on
        #: anything longer. See `MAX_LINE`.
        self._server = await asyncio.start_unix_server(
            self._serve, str(self._path), limit=MAX_LINE
        )
        os.chmod(self._path, 0o660)
        log.info("store socket listening on %s", self._path)

    async def stop(self) -> None:
        """Stop accepting, end every live client connection, unlink the path.

        **THIS IS WHAT HELD THE EVENT LOOP PAST SIGTERM** (task 36 Part A.1,
        the 2026-09-13T21:34:19.097Z stop, results 35 "The brain does not stop
        cleanly"). `asyncio.Server.wait_closed()` on Python 3.12 waits until
        the server is closed **and every accepted connection has been
        dropped** -- the 3.12.1 fix to the historical bug, and its docstring
        says so in as many words. `close()` only wakes the waiters when
        `_active_count == 0` (`asyncio/base_events.py`, `Server.close`).

        `_serve` sits in `await reader.readline()` for the life of a client,
        and perception's client is a long-lived connection that has no reason
        to leave: it is not being stopped, so it does not close, so
        `_active_count` never reaches 0, so `wait_closed()` never returns.

        THE CLIENT'S HALF IS WRITTEN DOWN BESIDE THIS ONE, because neither side
        can see both: `docs/contracts/store.md`, "Shutdown, and what a client
        may assume" -- the brain closes every client connection at shutdown, a
        client's write retries once on `OSError`, a client's read raises and the
        client reopens (`perception/tick.py`'s `_write_call`). So this close
        costs a client one retry on a write in flight, and that was already the
        cost before -- only paid thirty seconds later, after the kill.
        The brain then never reached `log.info("brain stopped")`, uvicorn
        never finished "Waiting for application shutdown", and systemd killed
        all three processes 30 s later.

        Reproduced with one idle client and no brain at all in
        `bench/36/partA/repro_storeserver.py` (blocked past a 5 s wait_for),
        and end to end against a throwaway brain in
        `bench/36/partA/repro_sigterm.sh` (0.31 s without a client, still
        alive after 61 s with one).

        So the listening socket is closed AND every live connection is ended
        from here. Closing the writer feeds EOF to the handler's reader,
        `readline()` returns `b""`, `_serve` returns, the server detaches the
        connection and `wait_closed()` can finish. A client that goes on
        writing into a closed transport gets what it would get from a brain
        that had exited, which is what every client here has always had to
        survive: until tonight the only way this service ever stopped was
        SIGKILL. Checked rather than assumed -- perception does NOT use the
        `StoreClient` below, it has its own (`perception/src/perception/tick.py`'s
        `LedgerSink`, `StoreNotYet` and `LogLedger`),
        and its `_write_call` retries once, closing and reconnecting on
        `OSError` (`perception/src/perception/tick.py`'s `StoreNotYet`), while a read
        raises on purpose so
        `StoreIdleProbe` never guesses. So a write across a brain stop costs
        one retry, and this fix does not change that; it changes only when
        the close happens, from 30 s late to immediately.
        """
        if self._server is not None:
            self._server.close()
            for writer in list(self._clients):
                with contextlib.suppress(Exception):
                    writer.close()
            await self._server.wait_closed()
            self._server = None
        self._clients.clear()
        if self._path.exists():
            self._path.unlink()

    async def __aenter__(self) -> StoreServer:
        await self.start()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.stop()

    def _too_long(self, detail: str) -> dict[str, Any]:
        """The reply an over-long line gets. Task 39 Part F.1.

        The shape is `_dispatch`'s, not a new one: `{"id", "ok": False,
        "error": {"type", "message"}}` with a class name from
        `brain.store.errors`, so `StoreClient` re-raises `LineTooLong` exactly
        as it re-raises `WriteRefused`. `id` is `null` because the line was
        never parsed and the request's id was never read -- the module
        docstring already says "a request without one gets `null` back".
        """
        self.oversize += 1
        log.warning(
            "store socket: refused a request line over %d bytes (%s); "
            "the connection is kept and the client gets a LineTooLong reply",
            MAX_LINE,
            detail,
        )
        return {
            "id": None,
            "ok": False,
            "error": {
                "type": _errors.LineTooLong.__name__,
                "message": (
                    f"request line exceeds MAX_LINE ({MAX_LINE} bytes); "
                    f"{detail}"
                ),
            },
        }

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._clients.add(writer)
        try:
            while True:
                try:
                    line = await reader.readline()
                except ValueError as exc:
                    # `StreamReader.readline()` re-raises `LimitOverrunError`
                    # as `ValueError`. THIS USED TO FALL OUT OF `_serve` AND
                    # KILL THE CONNECTION WITH NOTHING ON THE WIRE -- the
                    # 304,957-incident fault of 2026-09-14/15 (see `MAX_LINE`).
                    # It is now a reply, and the connection lives.
                    #
                    # Resynchronisation caveat, and the reason the next slice
                    # should move to length-prefixed frames: asyncio consumes
                    # through the newline when the separator was found inside
                    # the buffer (the common case, so the next `readline()`
                    # starts on a fresh request), but clears the buffer when it
                    # was not, in which case the tail of the giant line arrives
                    # as further lines. Those become further `LineTooLong` or
                    # JSON-parse error replies -- noisy, bounded, and answered.
                    # A length prefix removes the guess entirely.
                    writer.write(json.dumps(self._too_long(str(exc))).encode("utf-8") + b"\n")
                    await writer.drain()
                    continue
                if not line:
                    return
                if len(line) > MAX_LINE:
                    # Belt and braces: a line at exactly the limit can come
                    # back from `readline()` rather than raise. Same reply,
                    # same surviving connection -- this branch used to be the
                    # other silent `return`.
                    writer.write(
                        json.dumps(self._too_long(f"{len(line)} bytes")).encode("utf-8") + b"\n"
                    )
                    await writer.drain()
                    continue
                #: BRIEF 573: the call is made on the socket's own worker
                #: thread, in arrival order, and awaited; live 2026-11-21 the
                #: loop watch held the loop 200-300 ms five times in the
                #: store's `get` under this line, on the loop.
                reply = await awaited_on_own_thread(SOCKET_THREAD, self._dispatch_now, line)
                writer.write(json.dumps(reply).encode("utf-8") + b"\n")
                await writer.drain()
        except (ConnectionResetError, BrokenPipeError):
            return
        finally:
            self._clients.discard(writer)
            writer.close()

    def snapshot(self) -> dict[str, Any]:
        """For `/health`. Task 39 Part F.1.

        `refused` and `oversize` are two different failures told apart, the
        same way `body.gaze_relay`'s counters are: a client writing something
        its kind may not write, and a client writing a line the socket will not
        carry. Both used to be invisible from outside the process; `oversize`
        is the one whose silence cost seventeen hours of a frozen
        `state.room_now`. A non-zero `oversize` means a writer is being
        dropped RIGHT NOW and the row it writes is stale, so it is a reading a
        health check can act on rather than a log line nobody greps.
        """
        return {
            "path": str(self._path),
            "clients": len(self._clients),
            "max_line": MAX_LINE,
            "refused": self.refused,
            "oversize": self.oversize,
        }

    def _check(self, method: str, args: dict[str, Any]) -> None:
        """The ACL, and the one line a refusal leaves behind.

        Logged at WARNING and counted before it is re-raised, because "refused
        and logged" is the requirement: a write that vanishes silently is how a
        misconfigured perception spends a week wondering why the room is empty,
        and a write that vanishes silently is also how an attempt on
        `state.mind.*` leaves no trace.
        """
        assert self._acl is not None
        try:
            self._acl.check(method, args)
        except _errors.WriteRefused as refusal:
            self.refused += 1
            log.warning(
                "store acl: refused %s %s.%s from writer %r: %s",
                method,
                args.get("table"),
                args.get("key", ""),
                args.get("writer"),
                refusal,
            )
            raise

    def _dispatch(self, line: bytes) -> dict[str, Any]:
        """One request line, answered. BRIEF 573: through 557's guard, so a
        call made ON the loop raises under test and is said once per site
        live; `_serve` makes it on the socket's own worker thread."""
        return off_the_loop(self._dispatch_now, line)

    def _dispatch_now(self, line: bytes) -> dict[str, Any]:
        request_id: Any = None
        try:
            request = json.loads(line)
            request_id = request.get("id")
            method = request.get("method")
            if method not in METHODS:
                raise _errors.StoreError(f"unknown method {method!r}; one of {', '.join(METHODS)}")
            args = _decode(request.get("args") or {})
            if self._acl is not None:
                self._check(method, args)
            result = getattr(self._store, method)(**args)
            return {"id": request_id, "ok": True, "result": _encode(result)}
        except Exception as exc:  # every failure is a reply, never a dropped line
            return {
                "id": request_id,
                "ok": False,
                "error": {"type": type(exc).__name__, "message": str(exc)},
            }


class StoreClient:
    """The other side: the same four calls, awaited, over the socket."""

    def __init__(self, path: str | os.PathLike[str] = DEFAULT_SOCKET_PATH) -> None:
        self._path = Path(path)
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._next_id = 0
        self._lock = asyncio.Lock()
        #: Calls that ended in a store error since the client was built, and
        #: the last one's text (task 39 Part F.1). Counted here rather than
        #: only raised for the same reason perception's client counts its own
        #: (`perception/tick.py`, `StoreSocketLedger.failures`): a caller that
        #: catches and carries on -- which is the correct thing for a write
        #: that must not cost a tick -- leaves nothing for `/health` to read,
        #: and 153,876 dropped writes with both sides reporting healthy is
        #: what that costs. See `snapshot()`.
        self.failures = 0
        self.last_failure: str | None = None

    async def connect(self) -> None:
        #: `limit=MAX_LINE` on this side too: a `query` result can be as big as
        #: the row that was written, so a client reading back what it wrote
        #: would hit the same 64 KiB default the server just stopped hitting.
        self._reader, self._writer = await asyncio.open_unix_connection(
            str(self._path), limit=MAX_LINE
        )

    async def close(self) -> None:
        if self._writer is not None:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except (ConnectionResetError, BrokenPipeError):
                pass
        self._reader = self._writer = None

    async def __aenter__(self) -> StoreClient:
        await self.connect()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def _call(self, method: str, **args: Any) -> Any:
        if self._writer is None or self._reader is None:
            await self.connect()
        assert self._writer is not None and self._reader is not None
        async with self._lock:
            self._next_id += 1
            request = {"id": self._next_id, "method": method, "args": _encode(args)}
            self._writer.write(json.dumps(request).encode("utf-8") + b"\n")
            await self._writer.drain()
            line = await self._reader.readline()
        if not line:
            raise self._fail(_errors.StoreRemoteError("store socket closed mid-call"))
        reply = json.loads(line)
        if reply.get("ok"):
            return _decode(reply.get("result"))
        error = reply.get("error") or {}
        cls = getattr(_errors, str(error.get("type")), None)
        message = str(error.get("message"))
        if isinstance(cls, type) and issubclass(cls, _errors.StoreError):
            raise self._fail(cls(message))
        raise self._fail(_errors.StoreRemoteError(f"{error.get('type')}: {message}"))

    def _fail(self, exc: _errors.StoreError) -> _errors.StoreError:
        """Count a failure on the way past, then hand it back to be raised."""
        self.failures += 1
        self.last_failure = f"{type(exc).__name__}: {exc}"
        return exc

    def snapshot(self) -> dict[str, Any]:
        """For a `/health` read: calls made, calls that failed, and the last
        failure's text. `failures` climbing while `calls` climbs is a client
        whose writes are not landing, which is the reading that did not exist
        on 2026-09-14."""
        return {
            "path": str(self._path),
            "connected": self._writer is not None,
            "calls": self._next_id,
            "failures": self.failures,
            "last_failure": self.last_failure,
        }

    async def get(self, table: str, key: str) -> Row | None:
        return await self._call("get", table=table, key=key)

    async def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        await self._call("set", table=table, key=key, value=value, writer=writer)

    async def append(self, table: str, value: dict, *, writer: str) -> int:
        return int(await self._call("append", table=table, value=value, writer=writer))

    async def query(
        self,
        table: str,
        where: dict | None = None,
        order: str | None = None,
        limit: int | None = None,
    ) -> list[Row]:
        return await self._call("query", table=table, where=where, order=order, limit=limit)


__all__ = ["DEFAULT_SOCKET_PATH", "METHODS", "ClientAcl", "PERCEPTION",
           "StoreClient", "StoreServer"]
