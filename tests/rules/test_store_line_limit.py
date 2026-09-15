"""The store socket's line limit: task 39 Part F.1.

**THE FAULT THESE TESTS ARE THE RECORD OF.** `brain/store/server.py` declared
`MAX_LINE = 8 * 1024 * 1024` and never gave it to asyncio.
`asyncio.start_unix_server` defaults its `StreamReader` to a 64 KiB buffer, so
`readline()` on a longer line raised `LimitOverrunError`, re-raised as
`ValueError`, which fell out of `_serve` past its
`except (ConnectionResetError, BrokenPipeError)` and killed the connection with
nothing on the wire. The real bound was 64 KiB, 128x smaller than the one
written down, and the `len(line) > MAX_LINE` check could never fire.

Measured cost, 2026-09-14T04:37:28 to 2026-09-15:

* 304,957 `ValueError` incidents in `~/.local/state/hexapod/log/brain.log`
  (149,952 on the 14th, 155,001 on the 15th);
* 154,149 `store[perception] set failed: store socket closed mid-call` warnings
  in `perception.log`, 153,876 of them `state[room_now]`;
* `state.room_now` frozen from 2026-09-15T03:22:16.650Z -- seventeen hours --
  at `camera_ok: false, camera: "error", people: 0`, while perception's camera
  ticked 481 times per 60 s at 8 Hz with zero camera faults.

The brain reads that row to know whether it can see, so the robot spent an
evening telling its owner it was blind. Both sides reported healthy the whole
time. That is the rule in `CLAUDE.md` -- "a run that could not do its work
fails loudly instead of reporting zero" -- broken in both directions at once.

**Seen to fail before it was trusted** (`CLAUDE.md`: "A check is seen to fail
before it is trusted"): `bench/39/gx10-1/partF1/03-store-limit-seen-to-fail.txt`
carries this file run against the pre-fix `server.py` from `git show
HEAD:...`, where `test_a_70_kib_line_lands` fails with the exact
`LimitOverrunError`/`ValueError` above, and the same run against the fix.
"""

from __future__ import annotations

import asyncio
import json
import socket
from pathlib import Path

import pytest
from brain.store import Store, StoreClient, StoreServer
from brain.store.errors import LineTooLong
from brain.store.server import MAX_LINE

#: Comfortably past the 64 KiB that broke, and the size the live fault was
#: about: a `state.room_now` row carrying ~540 admitted objects. The healthy
#: row is 1,807 bytes; the refused ones were at least 35x that.
SEVENTY_KIB = 70 * 1024


@pytest.mark.asyncio
async def test_a_70_kib_line_lands(tmp_path: Path) -> None:
    """THE REGRESSION. A 70 KiB request crosses the socket and is stored.

    Against the pre-fix server this raises `StoreRemoteError: store socket
    closed mid-call` -- the client's read gets EOF because `_serve` died on the
    `ValueError` -- and the brain logs
    `ValueError: Separator is found, but chunk is longer than limit`.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        sock = tmp_path / "s.sock"
        payload = {"json": {"objects": ["x" * 100 for _ in range(SEVENTY_KIB // 100)]}}
        assert len(json.dumps(payload)) > 64 * 1024, "the line must exceed the old default"
        async with StoreServer(store, sock, acl=None), StoreClient(sock) as client:
            await client.set("state", "room_now", payload, writer="perception.room")
            row = await client.get("state", "room_now")
        assert row is not None
        assert len(row["json"]["objects"]) == SEVENTY_KIB // 100


@pytest.mark.asyncio
async def test_the_limit_is_the_declared_one_not_asyncio_s_default(tmp_path: Path) -> None:
    """The bound in force is `MAX_LINE`, and `/health` can read it.

    This is the assertion that would have failed on 2026-09-14 while the
    constant above it read 8 MiB, because the number that mattered lived in
    asyncio's default argument rather than in this module.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        sock = tmp_path / "s.sock"
        async with StoreServer(store, sock, acl=None) as server:
            snapshot = server.snapshot()
        assert MAX_LINE == 8 * 1024 * 1024
        assert snapshot["max_line"] == MAX_LINE
        assert snapshot["oversize"] == 0
        assert snapshot["refused"] == 0


def _drain_for(file_obj, want_id: int, *, budget: int = 64) -> dict:
    """Read replies until the one that answers `want_id`.

    An over-long line that asyncio could not resynchronise on leaves its tail
    to arrive as further lines, each answered with its own error reply. That is
    noise, not a lost connection, and it is exactly why the next slice should
    move to length-prefixed frames (see `MAX_LINE`). This loop is the test
    admitting the noise rather than pretending it is not there.
    """
    seen = []
    for _ in range(budget):
        line = file_obj.readline()
        if not line:
            raise AssertionError(f"the connection was dropped; replies seen: {seen}")
        reply = json.loads(line)
        seen.append(reply)
        if reply.get("id") == want_id:
            return reply
    raise AssertionError(f"no reply for id {want_id}; replies seen: {seen}")


@pytest.mark.asyncio
async def test_a_line_over_the_limit_is_an_error_reply_and_the_connection_lives(
    tmp_path: Path,
) -> None:
    """Over the bound is `LineTooLong` ON THE WIRE, not a dropped connection.

    This is the half that made the fault invisible for a day and a half: the
    server said nothing and the client only ever saw EOF, which is
    indistinguishable from a brain restart -- so perception's `_write_call`
    retried once, shrugged, and logged a WARNING 153,876 times.

    A raw socket rather than `StoreClient` because the point is what crosses
    the wire, and because the client's one-reply-per-call contract cannot
    express the resynchronisation noise a giant line leaves behind.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        sock = tmp_path / "s.sock"
        async with StoreServer(store, sock, acl=None) as server:

            def _talk() -> dict:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(30.0)
                s.connect(str(sock))
                f = s.makefile("rwb")
                try:
                    giant = "y" * (MAX_LINE + 4096)
                    f.write(json.dumps(
                        {"id": 1, "method": "set",
                         "args": {"table": "state", "key": "room_now",
                                  "value": {"json": giant}, "writer": "perception.room"}},
                    ).encode("utf-8") + b"\n")
                    f.flush()
                    first = json.loads(f.readline())
                    # The connection is still here: a normal request, answered.
                    f.write(json.dumps(
                        {"id": 2, "method": "get",
                         "args": {"table": "state", "key": "room_now"}},
                    ).encode("utf-8") + b"\n")
                    f.flush()
                    return {"first": first, "after": _drain_for(f, 2)}
                finally:
                    f.close()
                    s.close()

            out = await asyncio.to_thread(_talk)

        first = out["first"]
        assert first["ok"] is False
        assert first["error"]["type"] == LineTooLong.__name__
        assert "MAX_LINE" in first["error"]["message"]
        # The id is null because the line was never parsed -- the module
        # docstring's "a request without one gets `null` back".
        assert first["id"] is None
        # AND THE CONNECTION SURVIVED IT. This is the whole point.
        assert out["after"]["ok"] is True
        assert server.snapshot()["oversize"] >= 1


@pytest.mark.asyncio
async def test_the_client_re_raises_line_too_long(tmp_path: Path) -> None:
    """`StoreClient` raises `LineTooLong`, so a caller finds out on the call.

    The same contract `WriteRefused` already had: the class name crosses the
    wire and the client re-raises it, so a caller across the socket catches it
    exactly as an in-process caller would. Before this the caller got
    `StoreRemoteError: store socket closed mid-call`, which says nothing about
    why and is what a brain restart looks like too.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        sock = tmp_path / "s.sock"
        async with StoreServer(store, sock, acl=None), StoreClient(sock) as client:
            with pytest.raises(LineTooLong) as excinfo:
                await client.set(
                    "state", "room_now",
                    {"json": "z" * (MAX_LINE + 4096)},
                    writer="perception.room",
                )
            assert "MAX_LINE" in str(excinfo.value)
            assert client.snapshot()["failures"] == 1
            assert "LineTooLong" in (client.snapshot()["last_failure"] or "")
