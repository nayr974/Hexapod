#!/usr/bin/env python3
"""307 step 1/3: what a cold HTTP open actually costs, which side closes an
idle keep-alive, and the trace events that can see it.

Three arms, all on gx10-1 against LOCAL stubs. Nothing is sent to gx10-2's TTS
service and no key is read or printed.

  A  an accept-counting raw HTTP/1.1 stub + httpx with the PRODUCTION default
     limits: how many TCP connections two requests use when the client's own
     monotonic clock is advanced past httpx's keepalive_expiry between them.
  B  cold-open versus warm-request cost on loopback, n samples each.
  C  REAL uvicorn with REAL defaults (no timeout_keep_alive passed, exactly
     openai_server.py:618's `uvicorn.run(app, host=..., port=...)`): with the
     client told never to expire the connection, does the SERVER close an idle
     one, and what does httpx do with the stale socket?
"""
from __future__ import annotations

import asyncio
import json
import statistics
import sys
import time

import httpx

BODY = b"\x00\x01" * 8192


class CountingStub:
    """Raw HTTP/1.1, keep-alive, one accept counted per TCP connection."""

    def __init__(self) -> None:
        self.conns = 0
        self.requests = 0
        self.server: asyncio.AbstractServer | None = None

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.conns += 1
        try:
            while True:
                head = await reader.readuntil(b"\r\n\r\n")
                clen = 0
                for raw in head.split(b"\r\n"):
                    if raw.lower().startswith(b"content-length:"):
                        clen = int(raw.split(b":", 1)[1])
                if clen:
                    await reader.readexactly(clen)
                self.requests += 1
                writer.write(
                    b"HTTP/1.1 200 OK\r\nContent-Type: audio/pcm\r\n"
                    b"Content-Length: %d\r\n\r\n" % len(BODY) + BODY
                )
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            writer.close()

    async def start(self) -> int:
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        return int(self.server.sockets[0].getsockname()[1])

    async def stop(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()


class Shift:
    """Advance only the clock httpcore reads for keep-alive expiry."""

    def __init__(self) -> None:
        self.delta = 0.0

    def install(self) -> None:
        import httpcore._async.http11 as h11

        real = time.monotonic
        shift = self

        class _T:
            @staticmethod
            def monotonic() -> float:
                return real() + shift.delta

        self._mod = h11
        self._saved = h11.time
        h11.time = _T  # type: ignore[assignment]

    def restore(self) -> None:
        self._mod.time = self._saved


async def arm_a() -> dict:
    stub = CountingStub()
    port = await stub.start()
    events: list[str] = []

    async def hook(name: str, info: dict) -> None:
        events.append(name)

    shift = Shift()
    shift.install()
    try:
        async with httpx.AsyncClient() as c:   # PRODUCTION defaults, no limits=
            r1 = await c.post(f"http://127.0.0.1:{port}/v1/audio/speech",
                              json={"input": "one"}, extensions={"trace": hook})
            after_first = stub.conns
            ev1 = list(events)
            events.clear()
            shift.delta += 10.0                # the brief's "two requests 10 s apart"
            r2 = await c.post(f"http://127.0.0.1:{port}/v1/audio/speech",
                              json={"input": "two"}, extensions={"trace": hook})
            cold = stub.conns
            ev2 = list(events)
            events.clear()
            r3 = await c.post(f"http://127.0.0.1:{port}/v1/audio/speech",
                              json={"input": "three"}, extensions={"trace": hook})
            warm = stub.conns
            ev3 = list(events)
    finally:
        shift.restore()
        await stub.stop()
    return {"status": [r1.status_code, r2.status_code, r3.status_code],
            "conns_after_1st": after_first, "conns_after_10s_gap": cold,
            "conns_after_no_gap": warm, "requests": stub.requests,
            "events_1st": ev1, "events_after_gap": ev2, "events_no_gap": ev3}


async def arm_b(n: int = 25) -> dict:
    stub = CountingStub()
    port = await stub.start()
    url = f"http://127.0.0.1:{port}/v1/audio/speech"
    cold: list[float] = []
    warm: list[float] = []
    connect: list[float] = []
    try:
        for _ in range(n):
            async with httpx.AsyncClient() as c:      # a fresh pool: cold
                marks: dict[str, float] = {}

                async def hook(name: str, info: dict, _m: dict = marks) -> None:
                    _m[name] = time.perf_counter()

                t0 = time.perf_counter()
                await c.post(url, json={"input": "x"}, extensions={"trace": hook})
                cold.append((time.perf_counter() - t0) * 1000.0)
                s = marks.get("connection.connect_tcp.started")
                e = marks.get("connection.connect_tcp.complete")
                if s is not None and e is not None:
                    connect.append((e - s) * 1000.0)
                t0 = time.perf_counter()
                await c.post(url, json={"input": "x"})  # same pool: warm
                warm.append((time.perf_counter() - t0) * 1000.0)
    finally:
        await stub.stop()

    def q(xs: list[float]) -> dict:
        return {"n": len(xs), "p50": round(statistics.median(xs), 3),
                "min": round(min(xs), 3), "max": round(max(xs), 3)}
    return {"cold_request_ms": q(cold), "warm_request_ms": q(warm),
            "connect_tcp_ms": q(connect),
            "cold_minus_warm_median_ms": round(statistics.median(cold) - statistics.median(warm), 3)}


async def arm_c(idle_s: float = 6.0) -> dict:
    """REAL uvicorn, REAL defaults. Does the server close an idle keep-alive?"""
    import uvicorn

    async def app(scope, receive, send):
        if scope["type"] == "lifespan":
            while True:
                m = await receive()
                if m["type"] == "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                elif m["type"] == "lifespan.shutdown":
                    await send({"type": "lifespan.shutdown.complete"})
                    return
            return
        await send({"type": "http.response.start", "status": 200,
                    "headers": [(b"content-type", b"audio/pcm"),
                                (b"content-length", str(len(BODY)).encode())]})
        await send({"type": "http.response.body", "body": BODY})

    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    for _ in range(200):
        if server.started:
            break
        await asyncio.sleep(0.05)
    port = int(server.servers[0].sockets[0].getsockname()[1])
    url = f"http://127.0.0.1:{port}/v1/audio/speech"
    out: dict = {"uvicorn": uvicorn.__version__,
                 "config_timeout_keep_alive": config.timeout_keep_alive,
                 "idle_s": idle_s}
    try:
        # keepalive_expiry=None: the CLIENT will never expire it, so anything
        # that happens after the idle wait is the SERVER's doing.
        async with httpx.AsyncClient(limits=httpx.Limits(keepalive_expiry=None)) as c:
            events: list[str] = []

            async def hook(name: str, info: dict) -> None:
                events.append(name)

            r1 = await c.post(url, json={"input": "one"})
            out["first_status"] = r1.status_code
            await asyncio.sleep(idle_s)
            try:
                r2 = await c.post(url, json={"input": "two"}, extensions={"trace": hook})
                out["second_status"] = r2.status_code
                out["second_reconnected"] = any("connect_tcp" in e for e in events)
                out["second_events"] = events
            except Exception as exc:
                out["second_error"] = f"{type(exc).__name__}: {exc}"
    finally:
        server.should_exit = True
        await task
    return out


async def main() -> int:
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    res: dict = {}
    if which in ("all", "a"):
        res["A_connection_count"] = await arm_a()
    if which in ("all", "b"):
        res["B_cost"] = await arm_b()
    if which in ("all", "c"):
        res["C_uvicorn_default_idle"] = await arm_c()
    res["httpx"] = httpx.__version__
    import httpcore
    res["httpcore"] = httpcore.__version__
    res["default_keepalive_expiry"] = httpx._config.DEFAULT_LIMITS.keepalive_expiry
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
