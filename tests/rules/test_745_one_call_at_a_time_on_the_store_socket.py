"""BRIEF 745 (1): one call at a time on a store socket, and every reply checked
against its own request's id.

THE DEFECT (gx10-1, 2026-12-02 20:52:27Z, 23:52:03Z and 2026-12-03 00:46:10Z):
three restarts left perception ingest-only for 49, 54 and 20 minutes. In the
same millisecond `build_stages` died in `persons_store.load` on a reply that was
another call's (`vector_from_bytes(row.get("embedding"))`: AttributeError,
'str' object has no attribute 'get'), the vocabulary reader's
`_read_standing` failed on base64 "Incorrect padding", and a third read hit "I/O
operation on closed file". The vocabulary pump (its own thread) and the stage
build (the main thread) share ONE `StoreSocketLedger`, and `_call` wrote a
request and read "the next line" with no lock and never looked at the reply's
`id`. Two callers at once each read whichever reply came first.

The tests here run a real unix socket that answers each request with its own
args, so a reply handed to the wrong caller is seen as a wrong answer.
"""

from __future__ import annotations

import contextlib
import json
import pathlib
import socket
import tempfile
import threading

import pytest

from perception.tick import StoreSocketLedger

ROUNDS = 1000


class EchoStore:
    """The store's wire (`brain/store/server.py`): one JSON line each way.

    A `get` answers `{"key": <the key it was asked>}` under the request's own
    id. `foreign_first` > 0 makes the next that many replies carry an id that
    is not the request's, with a poisoned result, before the true one.
    """

    def __init__(self, path: pathlib.Path) -> None:
        self.path = str(path)
        self.foreign_first = 0
        self.served = 0
        self._done = threading.Event()
        self._held: list[socket.socket] = []
        self._listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._listener.bind(self.path)
        self._listener.listen(8)
        self._listener.settimeout(0.1)
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def _accept(self) -> None:
        while not self._done.is_set():
            try:
                conn, _ = self._listener.accept()
            except OSError:
                continue
            self._held.append(conn)
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        with contextlib.suppress(OSError, ValueError):
            fh = conn.makefile("rwb")
            for line in fh:
                request = json.loads(line)
                args = request.get("args") or {}
                if self.foreign_first > 0:
                    self.foreign_first -= 1
                    fh.write(json.dumps({
                        "id": int(request.get("id") or 0) + 1000, "ok": True,
                        "result": {"poison": True, "$b64": "!!"}}).encode() + b"\n")
                self.served += 1
                fh.write(json.dumps({"id": request.get("id"), "ok": True,
                                     "result": {"key": args.get("key")}}).encode()
                         + b"\n")
                fh.flush()

    def close(self) -> None:
        self._done.set()
        self._thread.join(2.0)
        for conn in self._held:
            with contextlib.suppress(OSError):
                conn.close()
        self._listener.close()


@pytest.fixture
def store():
    # A short directory: a unix socket path is limited to 108 bytes.
    d = pathlib.Path(tempfile.mkdtemp(prefix="745s-"))
    server = EchoStore(d / "s.sock")
    try:
        yield server
    finally:
        server.close()
        with contextlib.suppress(OSError):
            (d / "s.sock").unlink()
        with contextlib.suppress(OSError):
            d.rmdir()


def test_two_threads_calling_at_once_each_get_their_own_reply(store):
    """RED before 745: with no lock the two callers interleave on one file
    object and read each other's replies (or a torn line)."""
    client = StoreSocketLedger(store.path, timeout=5.0)
    wrong: list[str] = []
    errors: list[str] = []
    start = threading.Barrier(2)

    def caller(name: str) -> None:
        start.wait()
        for i in range(ROUNDS):
            key = f"{name}-{i}"
            try:
                got = client.get("state", key)
            except Exception as exc:  # noqa: BLE001 - the test counts them
                errors.append(f"{key}: {type(exc).__name__}: {exc}")
                continue
            if got != {"key": key}:
                wrong.append(f"{key} got {got!r}")

    threads = [threading.Thread(target=caller, args=(n,)) for n in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60.0)
    client.close()
    assert not errors, f"{len(errors)} calls raised, first: {errors[:3]}"
    assert not wrong, f"{len(wrong)} replies went to the wrong caller: {wrong[:3]}"
    assert store.served == 2 * ROUNDS


def test_a_reply_with_a_foreign_id_is_refused_and_never_parsed(store):
    """RED before 745: `_call` read the first line back and returned its result
    whatever its id, so the poisoned reply came back as the answer."""
    client = StoreSocketLedger(store.path, timeout=5.0)
    store.foreign_first = 1
    got = client.get("state", "mine")
    assert got == {"key": "mine"}, "the reply carrying this request's id"
    assert client.foreign_replies == 1, "the refused reply is counted"
    # The connection is still good for the next call.
    assert client.get("state", "next") == {"key": "next"}
    client.close()


def test_a_write_meeting_a_foreign_reply_lands_once(store):
    """A write is not sent twice for a refused reply: the foreign line is
    discarded and its own reply read, so an append is never doubled."""
    client = StoreSocketLedger(store.path, timeout=5.0)
    store.foreign_first = 1
    client.set("state", "perception.x", {"json": {}}, writer="perception.test")
    assert store.served == 1
    assert client.failures == 0 and client.foreign_replies == 1
    client.close()
