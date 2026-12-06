"""Task 307: the brain's TTS client, its connection pool, and the four stamps
that can now see which side of the wire a clause's first byte waited on.

**What 307 measured, because these arms assert it and not the brief's story.**
Brief 307's candidate was that httpx's default `Limits` lets an idle pooled
connection expire, so the first clause of a conversation block reopens TCP and
pays for it. Half of that is true and pinned here: httpx 0.28.1's
`keepalive_expiry` default is **5.0 s**, the brain's client passes no `limits=`,
and two requests ten seconds apart therefore use **two** TCP connections. The
other half is refuted on his own turns (results 307 section 3): a cold open on
this path costs single-digit milliseconds, so it is not the 134.7 ms p95 or the
544.6 ms worst turn results 299 found outside the service, and **no keep-alive
fix is shipped**. What is shipped is the instrument -- `t_connect_start_ms`,
`t_connect_done_ms`, `t_send_headers_ms`, `t_response_headers_ms` on the clause
row -- so the next reading attributes that tail instead of arguing it.

**BRIEF 834 made that change** (turn 53350 lost to a reused connection the
server had closed): the client now sets `keepalive_expiry` below the server's
5 s, and `test_the_client_carries_the_834_expiry_not_httpx_s_default` and the
reuse arm's gap were edited with it. The paragraph below is 307's, kept as the
history of why the expiry was first left alone. Two arms were a deliberate pin
on the then-current behaviour: `test_two_requests_ten_seconds_apart_open_two_connections` and
`test_the_client_carries_httpx_s_own_default_limits` went red the moment someone
set `keepalive_expiry` on that client. That is the point. Results 307
section 5 says what such a change would also need -- a poll under the SERVER's
own 5 s `timeout_keep_alive`, measured against real uvicorn in
`bench/307/connection_probe.json` arm C, because the server closes the idle
connection too -- and whoever makes the change edits these two arms in the same
commit.

**Where the connections are counted, and why not over a socket.** The count
comes from a stub at httpcore's network boundary (`CountingBackend` below,
built from `httpcore.AsyncMockBackend`) swapped into the pool the PRODUCTION
client built, so the pool, its expiry arithmetic, the connection's re-creation
path and httpcore's own `connection.connect_tcp.*` trace names are all the real
ones and only the socket is not. The real-socket form of the same measurement
is `bench/307/connection_probe.py` arm A, run and its output committed; it is
not a test because talking to a local server from the suite needs an entry in
`tests/conftest.py`'s `NET_ALLOWLIST`, and editing that file makes every
landing in this span a FULL receipt (`tools/receipt_mode.py`: "shared test
infrastructure ... reaches tests this span does not name"). Recorded as a
deviation from brief 307 step 3 in results 307 section 6.

Seen to fail: on the pre-307 client every arm here that reads a connect stamp
fails -- `ClauseMark` has no such attribute and `as_row` no such key. The
mutation that reds them after the change is dropping the `extensions=` argument
from `Qwen3TtsEngine.stream`, or removing an entry from `ENGINE_TRACE_FIELDS`;
both were run and are recorded in results 307 section 6.

No key is used anywhere here: the engine is built with `api_key=""`, the
keyless arm of task 22, so nothing in this file can hold or print the service's
bearer token.
"""

from __future__ import annotations

import time
from typing import Any

import httpcore
import pytest
from brain.gateway_voice.tts import (
    ENGINE_TRACE_FIELDS,
    Qwen3TtsEngine,
    TtsTrace,
    current_trace,
)

#: Two PCM frames, enough that the adapter yields a chunk and the odd-byte
#: carry has nothing to carry.
BODY = b"\x00\x01" * 2048


def _response() -> bytes:
    return (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: audio/pcm\r\n"
        b"Content-Length: " + str(len(BODY)).encode() + b"\r\n"
        b"\r\n" + BODY
    )


class CountingBackend(httpcore.AsyncMockBackend):
    """One accept counted per TCP connection the pool decides to open.

    `AsyncMockBackend` hands each connection its own copy of the buffer, one
    element read per `read()`, so a buffer of two canned responses serves two
    requests on one kept-alive connection -- and a connection the pool
    re-creates starts at the first element again, exactly as a fresh socket to
    the same server would.
    """

    def __init__(self, responses: int = 4) -> None:
        super().__init__([_response() for _ in range(responses)])
        self.conns = 0

    async def connect_tcp(self, *args: Any, **kwargs: Any):  # type: ignore[override]
        self.conns += 1
        return await super().connect_tcp(*args, **kwargs)


class _MonotonicShift:
    """Advance ONLY the clock httpcore reads for keep-alive expiry.

    `httpcore/_async/http11.py` sets `self._expire_at = time.monotonic() +
    keepalive_expiry` when a response closes and compares `time.monotonic()`
    against it in `has_expired()`. Replacing that module's `time` is how a
    ten-second gap is driven in no wall time at all; nothing else in the
    process sees a shifted clock, so no other timing in the suite moves.
    """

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


def _engine_on(backend: CountingBackend) -> Qwen3TtsEngine:
    """The PRODUCTION client, with only its network boundary replaced.

    `_http()` is the constructor under test -- the limits it does not pass are
    the subject -- so it is called first and the backend is swapped into the
    pool it built, before any connection exists.
    """
    engine = Qwen3TtsEngine(url="http://127.0.0.1:8013", api_key="")
    pool = engine._http()._transport._pool
    assert pool._network_backend is not None
    pool._network_backend = backend
    return engine


async def _one_clause(engine: Qwen3TtsEngine, trace: TtsTrace, text: str) -> int:
    """Drive one clause the way `VoiceSession._speak` does: open the clause on
    the trace, then consume the engine's stream to the end."""
    trace.clause_start(text)
    total = 0
    async for chunk in engine.stream(text):
        total += len(chunk)
    return total


def _rows(trace: TtsTrace) -> list[dict[str, Any]]:
    return [clause.as_row(trace.sample_rate) for clause in trace.clauses]


@pytest.mark.asyncio
async def test_the_client_carries_the_834_expiry_not_httpx_s_default() -> None:
    """The premise of brief 307, read off the installed package, and brief
    834's change to the client, read off the pool it builds.

    httpx's default is still 5.0 s -- the same number as the TTS server's own
    `timeout_keep_alive` -- and that tie is what lost turn 53350: the client
    reused a connection the server had just closed. Since 834 the client
    passes `limits=` with `TTS_CLIENT_KEEPALIVE_EXPIRY_S`, below the server's
    (`tests/rules/test_834_a_dropped_tts_connection_is_retried.py`).
    """
    import httpx
    from brain.gateway_voice.tts import (
        TTS_CLIENT_KEEPALIVE_EXPIRY_S,
        TTS_SERVER_KEEPALIVE_S,
    )

    assert httpx._config.DEFAULT_LIMITS.keepalive_expiry == 5.0
    engine = Qwen3TtsEngine(url="http://127.0.0.1:8013", api_key="")
    try:
        pool = engine._http()._transport._pool
        assert pool._keepalive_expiry == TTS_CLIENT_KEEPALIVE_EXPIRY_S, (
            "brief 834: the TTS client expires idle connections below the "
            "server's keep-alive, so a connection about to be closed is not reused"
        )
        assert pool._keepalive_expiry < TTS_SERVER_KEEPALIVE_S
    finally:
        await engine.aclose()


@pytest.mark.asyncio
async def test_two_requests_ten_seconds_apart_open_two_connections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The brief's measurement, counted by the stub, and the stamps that see it.

    Two requests 10 s apart on one `AsyncClient`: the pool expires the idle
    connection at 5.0 s, the stub counts a second one, and BOTH clause rows
    carry a connect pair whose stamps are ordered connect -> headers out ->
    response headers -> first byte.
    """
    backend = CountingBackend()
    shift = _MonotonicShift(monkeypatch)
    engine = _engine_on(backend)
    trace = TtsTrace()
    token = current_trace.set(trace)
    try:
        assert await _one_clause(engine, trace, "First clause, cold.") == len(BODY)
        assert backend.conns == 1
        shift.advance(10.0)
        assert await _one_clause(
            engine, trace, "Second clause, ten seconds on.") == len(BODY)
        assert backend.conns == 2, "an idle pooled connection past 5.0 s is not reused"
    finally:
        current_trace.reset(token)
        await engine.aclose()

    rows = _rows(trace)
    assert len(rows) == 2
    for index, row in enumerate(rows):
        assert row["t_send_headers_ms"] is not None, index
        assert row["t_connect_start_ms"] is not None, (
            f"clause {index} opened a TCP connection and the row has to say so")
        assert row["t_connect_done_ms"] >= row["t_connect_start_ms"], index
        assert row["t_send_headers_ms"] >= row["t_connect_done_ms"], index
        assert row["t_response_headers_ms"] >= row["t_send_headers_ms"], index
        assert row["t_engine_first_byte_ms"] >= row["t_response_headers_ms"], index


@pytest.mark.asyncio
async def test_a_reused_connection_leaves_the_connect_pair_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ONE connection over two requests inside the expiry, and -- the half of
    this that is an instrument rather than a count -- `None` connect stamps
    that mean REUSED and not "not measured", because `t_send_headers_ms` on
    the same row proves the hook ran.
    """
    backend = CountingBackend()
    shift = _MonotonicShift(monkeypatch)
    engine = _engine_on(backend)
    trace = TtsTrace()
    token = current_trace.set(trace)
    try:
        await _one_clause(engine, trace, "First clause.")
        shift.advance(2.0)                      # inside 834's 3.0 s expiry
        await _one_clause(engine, trace, "Second clause, two seconds on.")
        assert backend.conns == 1, "a connection idle 2 s is still in the pool"
    finally:
        current_trace.reset(token)
        await engine.aclose()

    first, second = _rows(trace)
    assert first["t_connect_start_ms"] is not None
    assert second["t_connect_start_ms"] is None
    assert second["t_connect_done_ms"] is None
    assert second["t_send_headers_ms"] is not None, (
        "no connect stamp AND no headers stamp would mean the hook never ran, "
        "which is a different answer from 'the connection was reused'")
    assert second["t_engine_first_byte_ms"] is not None


@pytest.mark.asyncio
async def test_the_extension_is_installed_only_while_a_trace_is_open() -> None:
    """With `BRAIN_TTS_TRACE` off nothing sets `current_trace`, so the engine
    passes no `extensions` and the deployed call is the call it always was.

    The assertion is on the REQUEST the client actually saw, through a
    transport double, because "it passes None" is only worth asserting where
    httpx reads it.
    """
    import httpx

    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.extensions))
        return httpx.Response(200, content=BODY)

    engine = Qwen3TtsEngine(url="http://127.0.0.1:8013", api_key="")
    engine._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        assert current_trace.get() is None
        async for _chunk in engine.stream("No trace is open."):
            pass
    finally:
        await engine.aclose()

    assert len(seen) == 1
    assert "trace" not in seen[0]


def test_every_trace_field_this_module_stamps_exists_on_the_row() -> None:
    """The mapping is the one owner of these names (CLAUDE.md: reader and
    writer share the key as one constant), so a typo in it would otherwise
    stamp an attribute nothing reads. Driven against `as_row`'s OUTPUT, which
    is what the store gets.
    """
    trace = TtsTrace()
    clause = trace.clause_start("One clause.")
    row = clause.as_row(trace.sample_rate)
    assert set(ENGINE_TRACE_FIELDS.values()) == {
        "t_connect_start_ms", "t_connect_done_ms",
        "t_send_headers_ms", "t_response_headers_ms",
    }
    for field in ENGINE_TRACE_FIELDS.values():
        assert field in row, field
        assert row[field] is None, "nothing has happened on the wire yet"
    trace.engine_trace("connection.connect_tcp.started")
    first = clause.as_row(trace.sample_rate)["t_connect_start_ms"]
    assert first is not None
    trace.engine_trace("connection.connect_tcp.started")
    assert clause.as_row(trace.sample_rate)["t_connect_start_ms"] == first, (
        "first one wins, so a retry inside a clause cannot overwrite the "
        "connect that clause actually paid for")
    trace.engine_trace("http11.not_an_event_httpcore_emits")  # ignored, not an error
