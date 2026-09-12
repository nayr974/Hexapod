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
import json
import logging
import os
from pathlib import Path
from typing import Any

from . import errors as _errors
from .acl import PERCEPTION, ClientAcl
from .store import Row, Store

log = logging.getLogger(__name__)

#: The contract names this path.
DEFAULT_SOCKET_PATH = "/run/hexapod/store.sock"

METHODS = ("get", "set", "append", "query")

#: One line is one request; a store row of turns text is the biggest thing that
#: crosses, and 8 MiB is far past it. A longer line is a broken client.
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
        #: The ACL every client of this socket is held to. Defaults to
        #: `acl.PERCEPTION` because the contract says perception is the only
        #: planned client; `acl=None` is an explicit, deliberate opt-out and
        #: nothing in the running brain passes it.
        self._acl = acl
        #: Refusals since start, for `/health` and for a test that counts them.
        self.refused = 0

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
        self._server = await asyncio.start_unix_server(self._serve, str(self._path))
        os.chmod(self._path, 0o660)
        log.info("store socket listening on %s", self._path)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        if self._path.exists():
            self._path.unlink()

    async def __aenter__(self) -> StoreServer:
        await self.start()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.stop()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                line = await reader.readline()
                if not line:
                    return
                if len(line) > MAX_LINE:
                    return
                reply = self._dispatch(line)
                writer.write(json.dumps(reply).encode("utf-8") + b"\n")
                await writer.drain()
        except (ConnectionResetError, BrokenPipeError):
            return
        finally:
            writer.close()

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

    async def connect(self) -> None:
        self._reader, self._writer = await asyncio.open_unix_connection(str(self._path))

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
            raise _errors.StoreRemoteError("store socket closed mid-call")
        reply = json.loads(line)
        if reply.get("ok"):
            return _decode(reply.get("result"))
        error = reply.get("error") or {}
        cls = getattr(_errors, str(error.get("type")), None)
        message = str(error.get("message"))
        if isinstance(cls, type) and issubclass(cls, _errors.StoreError):
            raise cls(message)
        raise _errors.StoreRemoteError(f"{error.get('type')}: {message}")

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
