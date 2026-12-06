"""BRIEF 834: a reply is not lost to a pooled connection the TTS server closed.

Turn 53350 (12-06 01:09:59Z) was written and never spoken. The brain reused a
pooled connection to the TTS server 5.08 s after its last request; uvicorn's
5 s keep-alive (`timeout_keep_alive`, the image's default) had already closed
it, the request never reached the server ("Server disconnected without sending
a response"), and on that one error the reply was abandoned. The request that
failed was `GET /health`, which `VoiceSession._open_tts` makes before every
reply, so the whole reply went with it.

Two fixes in the brain's client, both pinned here:

1. the pooled client expires an idle connection at
   `TTS_CLIENT_KEEPALIVE_EXPIRY_S`, below the server's 5 s, so the connection
   the server is about to close is not reused;
2. a request dropped before any response byte (server closed, connection
   refused or reset) is sent again once, at once, on a fresh connection; a
   failure after the response began is never retried.

**The stub server.** `IdleClosingServer` is an httpcore network backend that
answers HTTP/1.1 the way uvicorn does on the points under test: it keeps a
connection alive after a response, and when a request arrives on a connection
that has been idle longer than its keep-alive it closes it without a byte --
which is exactly what the client sees when the server's close crosses its
request on the wire. Its idle time runs on an INJECTED clock (`server.now`),
and httpcore's expiry clock is shifted by `_MonotonicShift`, so a 5 s gap
costs no wall time and nothing is ordered by a sleep. It sits at httpcore's
network boundary, as `test_tts_connection_reuse.py`'s `CountingBackend` does,
so the pool and its expiry arithmetic are the production ones and no socket
is opened (no `NET_ALLOWLIST` entry, which would make the receipt FULL).

**Why the two clocks differ in the idle test.** The server's idle timer starts
when it writes a response's last byte; the client's when it has read that byte
and released the connection, which is later. So at the instant of the next
request the server has always been idle LONGER than the client thinks. The
test puts the client at 4.95 s (inside httpx's 5.0 s default, so the pre-834
client reuses) and the server at 5.08 s (the incident's figure, past its 5 s).

No key is used: every engine here is built with `api_key=""`.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import httpcore
import pytest
from brain.gateway_voice import StubSttEngine, VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import Qwen3TtsEngine, TtsError

#: uvicorn's `timeout_keep_alive` default, which the TTS unit runs with. The
#: stub's own number, written out so the stub does not borrow the constant the
#: fix introduces (and so the file still collects against pre-834 code).
SERVER_IDLE_S = 5.0

SPEECH = "/v1/audio/speech"
HEALTH = "/health"

#: Two PCM frames' worth: even, so the adapter's odd-byte carry holds nothing.
BODY = b"\x00\x01" * 2048


class _ServerConn(httpcore.AsyncNetworkStream):
    """One accepted TCP connection on the stub server."""

    def __init__(self, server: IdleClosingServer, conn_id: int) -> None:
        self.server = server
        self.conn_id = conn_id
        self.inbox = b""
        self.outbox: list[bytes] = []
        self.closed = False
        #: The server's idle clock: since the last byte it wrote.
        self.idle_since = server.now

    async def write(self, buffer: bytes, timeout: float | None = None) -> None:
        if self.closed:
            return
        self.inbox += buffer
        self._answer_if_complete()

    def _answer_if_complete(self) -> None:
        head, sep, rest = self.inbox.partition(b"\r\n\r\n")
        if not sep:
            return
        lines = head.decode("latin-1").split("\r\n")
        method, path, _version = lines[0].split(" ", 2)
        length = 0
        for line in lines[1:]:
            name, _, value = line.partition(":")
            if name.strip().lower() == "content-length":
                length = int(value.strip())
        if len(rest) < length:
            return
        self.inbox = rest[length:]
        server = self.server
        if server.now - self.idle_since > SERVER_IDLE_S:
            # uvicorn's keep-alive fired: the connection is closed, the
            # request is never read, and not one byte goes back.
            server.idle_closed.append(self.conn_id)
            self.closed = True
            return
        if server.drop_next:
            server.drop_next -= 1
            server.dropped.append(self.conn_id)
            self.closed = True
            return
        server.accepted.append((path, self.conn_id))
        if path == HEALTH:
            body = json.dumps({"status": "ok"}).encode()
            self.outbox.append(_response(body, "application/json"))
        elif server.cut_after_first_byte:
            # Headers promising the whole body, the first audio bytes, then a
            # close: a failure AFTER the response began.
            self.outbox.append(_head(len(BODY), "audio/pcm"))
            self.outbox.append(BODY[:512])
            self.outbox.append(b"")
        else:
            self.outbox.append(_response(BODY, "audio/pcm"))
        self.idle_since = server.now

    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        if not self.outbox:
            return b""
        piece = self.outbox[0]
        if piece == b"":
            self.outbox.pop(0)
            self.closed = True
            return b""
        if len(piece) > max_bytes:
            self.outbox[0] = piece[max_bytes:]
            return piece[:max_bytes]
        self.outbox.pop(0)
        return piece

    async def aclose(self) -> None:
        self.closed = True

    def get_extra_info(self, info: str) -> Any:
        # `is_readable` -> None: the client cannot see the close coming before
        # it sends, which is the race the incident lost.
        return None


def _head(length: int, content_type: str) -> bytes:
    return (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: " + content_type.encode() + b"\r\n"
        b"Content-Length: " + str(length).encode() + b"\r\n"
        b"\r\n"
    )


def _response(body: bytes, content_type: str) -> bytes:
    return _head(len(body), content_type) + body


class IdleClosingServer(httpcore.AsyncNetworkBackend):
    """The TTS server as the client sees it, with an injected idle clock."""

    def __init__(self) -> None:
        self.now = 0.0
        self.connects = 0
        self.refuse_next = 0
        self.drop_next = 0
        self.cut_after_first_byte = False
        #: (path, conn_id) of every request the server actually served.
        self.accepted: list[tuple[str, int]] = []
        #: conn_id of every request closed unanswered, by cause.
        self.idle_closed: list[int] = []
        self.dropped: list[int] = []

    async def connect_tcp(self, host: str, port: int, timeout: float | None = None,
                          local_address: str | None = None,
                          socket_options: Any = None) -> httpcore.AsyncNetworkStream:
        if self.refuse_next:
            self.refuse_next -= 1
            raise httpcore.ConnectError("[Errno 111] Connection refused")
        self.connects += 1
        return _ServerConn(self, self.connects)

    async def connect_unix_socket(self, *args: Any, **kwargs: Any):  # pragma: no cover
        raise NotImplementedError

    async def sleep(self, seconds: float) -> None:  # pragma: no cover - never awaited
        return None

    def served(self, path: str) -> list[int]:
        return [conn for p, conn in self.accepted if p == path]


class _MonotonicShift:
    """Advance ONLY the clock httpcore reads for keep-alive expiry (the same
    seam as `test_tts_connection_reuse.py`): `httpcore/_async/http11.py` sets
    `_expire_at = time.monotonic() + keepalive_expiry` and compares against it
    in `has_expired()`. Nothing else in the process sees a shifted clock."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import httpcore._async.http11 as http11

        self.delta = 0.0
        real = time.monotonic
        shift = self

        class _Time:
            @staticmethod
            def monotonic() -> float:
                return real() + shift.delta

        monkeypatch.setattr(http11, "time", _Time)

    def advance(self, seconds: float) -> None:
        self.delta += float(seconds)


def _engine_on(server: IdleClosingServer) -> Qwen3TtsEngine:
    """The PRODUCTION engine with only the network boundary replaced -- on
    every client it builds, the pooled one and (after 834) the retry's."""
    engine = Qwen3TtsEngine(url="http://192.168.88.3:8013", api_key="")

    def swap(client: Any) -> Any:
        pool = client._transport._pool
        assert pool._network_backend is not None
        pool._network_backend = server
        return client

    built = getattr(engine, "_new_client", None)
    if built is None:
        # Pre-834: one client, built by `_http()`.
        swap(engine._http())
    else:
        engine._new_client = lambda *, pooled: swap(built(pooled=pooled))  # type: ignore[method-assign]
    return engine


async def _speak(engine: Qwen3TtsEngine, text: str) -> int:
    total = 0
    async for chunk in engine.stream(text):
        total += len(chunk)
    return total


def _idle(shift: _MonotonicShift, server: IdleClosingServer) -> None:
    """The incident's gap, as each side measures it (module docstring)."""
    shift.advance(4.95)
    server.now += 5.08


@pytest.mark.asyncio
async def test_the_client_expires_an_idle_connection_before_the_server_does() -> None:
    """The constant, on the client the engine actually builds."""
    from brain.gateway_voice.tts import (
        TTS_CLIENT_KEEPALIVE_EXPIRY_S,
        TTS_SERVER_KEEPALIVE_S,
    )

    assert TTS_SERVER_KEEPALIVE_S == SERVER_IDLE_S
    assert TTS_CLIENT_KEEPALIVE_EXPIRY_S < TTS_SERVER_KEEPALIVE_S
    engine = Qwen3TtsEngine(url="http://192.168.88.3:8013", api_key="")
    try:
        assert engine._http()._transport._pool._keepalive_expiry == TTS_CLIENT_KEEPALIVE_EXPIRY_S
    finally:
        await engine.aclose()


@pytest.mark.asyncio
async def test_a_clause_sent_after_the_servers_idle_limit_is_spoken(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Red on main: the pooled connection is reused, the server closes it,
    `TtsError` -- silent. Green because the client expired it first: the
    server closed NOTHING unanswered, so this is the expiry, not the retry."""
    server = IdleClosingServer()
    shift = _MonotonicShift(monkeypatch)
    engine = _engine_on(server)
    try:
        assert await _speak(engine, "First clause.") == len(BODY)
        _idle(shift, server)
        assert await _speak(engine, "Five seconds on.") == len(BODY)
    finally:
        await engine.aclose()
    assert server.idle_closed == []
    assert server.dropped == []
    assert server.served(SPEECH) == [1, 2], "the second clause went on a new connection"


@pytest.mark.asyncio
async def test_the_health_check_after_the_servers_idle_limit_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Turn 53350's own request: `GET /health` before the reply, 5.08 s after
    the last speech request. Red on main: "Server disconnected without
    sending a response"."""
    server = IdleClosingServer()
    shift = _MonotonicShift(monkeypatch)
    engine = _engine_on(server)
    try:
        assert await _speak(engine, "The reply before.") == len(BODY)
        _idle(shift, server)
        assert await engine.health() == {"status": "ok"}
    finally:
        await engine.aclose()
    assert server.idle_closed == []
    assert server.served(HEALTH) == [2]


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["dropped", "refused"])
async def test_a_clause_dropped_before_any_byte_is_retried_once_and_spoken(
    failure: str,
) -> None:
    """The first attempt gets no response byte; the retry, on a FRESH
    connection, is spoken -- and the stub counts ONE speech request served."""
    server = IdleClosingServer()
    if failure == "dropped":
        server.drop_next = 1
    else:
        server.refuse_next = 1
    engine = _engine_on(server)
    try:
        assert await _speak(engine, "Dropped once, then spoken.") == len(BODY)
    finally:
        await engine.aclose()
    served = server.served(SPEECH)
    assert len(served) == 1, "one tts request reached the server: the retry"
    if failure == "dropped":
        assert server.dropped == [1]
        assert served == [2], "the retry went on a fresh connection"
    else:
        assert served == [1], "the refused dial never became a connection"


@pytest.mark.asyncio
async def test_a_health_check_dropped_before_any_byte_is_retried_once() -> None:
    server = IdleClosingServer()
    server.drop_next = 1
    engine = _engine_on(server)
    try:
        assert await engine.health() == {"status": "ok"}
    finally:
        await engine.aclose()
    assert server.dropped == [1]
    assert server.served(HEALTH) == [2]


@pytest.mark.asyncio
async def test_a_second_drop_is_not_retried_again_and_the_error_says_retried() -> None:
    """Once, not a loop: two drops, two attempts, then `TtsError(retried=True)`."""
    server = IdleClosingServer()
    server.drop_next = 2
    engine = _engine_on(server)
    try:
        with pytest.raises(TtsError) as caught:
            await _speak(engine, "Dropped twice.")
    finally:
        await engine.aclose()
    assert getattr(caught.value, "retried", False) is True
    assert "retry" in str(caught.value)
    assert "Server disconnected" in str(caught.value)
    assert server.dropped == [1, 2]
    assert server.accepted == []


@pytest.mark.asyncio
async def test_a_failure_after_the_first_audio_byte_is_not_retried() -> None:
    """Bytes already on their way to the speaker: a retry would say the clause
    twice. One request served, one connection, the error raised as it was."""
    server = IdleClosingServer()
    server.cut_after_first_byte = True
    engine = _engine_on(server)
    got = 0
    try:
        with pytest.raises(TtsError) as caught:
            async for chunk in engine.stream("Cut after the first byte."):
                got += len(chunk)
    finally:
        await engine.aclose()
    assert got == 512, "the first audio bytes were yielded before the failure"
    assert getattr(caught.value, "retried", False) is False
    assert server.served(SPEECH) == [1]
    assert server.connects == 1


@pytest.mark.asyncio
async def test_the_unspoken_reply_warning_says_it_was_retried(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`_open_tts` on a health check dropped twice: the reply is not spoken
    and the WARNING says the request was retried. The prefix the 7-day count
    greps for ("TTS engine not reachable (Server disconnected") is kept."""
    server = IdleClosingServer()
    server.drop_next = 2
    engine = _engine_on(server)
    frames: list[dict] = []

    async def send_json(frame: dict) -> None:
        frames.append(frame)

    async def send_bytes(_data: bytes) -> None:
        return None

    session = VoiceSession(
        send_json=send_json,
        send_bytes=send_bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=engine,
    )
    try:
        with caplog.at_level(logging.WARNING, logger="brain.gateway_voice.session"):
            assert await session._open_tts() is False
    finally:
        await session.aclose()
        await engine.aclose()
    lines = [r.getMessage() for r in caplog.records
             if "TTS engine not reachable" in r.getMessage()]
    assert len(lines) == 1, lines
    assert lines[0].startswith("voice: TTS engine not reachable (Server disconnected")
    assert "after one retry on a fresh connection" in lines[0]
    assert server.dropped == [1, 2]
