"""Brief 839: the bench engine's only TCP listener.

  python3 -I bench/839/uds_proxy.py PORT SOCK

Binds 127.0.0.1:PORT (loopback only, never 0.0.0.0) and pipes each
connection byte for byte to the engine's Unix socket SOCK (the engine's
container has no network). Stdlib only, written here; it parses nothing.
"""
from __future__ import annotations

import asyncio
import sys

PORT, SOCK = int(sys.argv[1]), sys.argv[2]


async def pipe(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        try:
            w.close()
        except Exception:  # noqa: BLE001
            pass


async def handle(cr: asyncio.StreamReader, cw: asyncio.StreamWriter) -> None:
    try:
        ur, uw = await asyncio.open_unix_connection(SOCK)
    except OSError:
        cw.close()
        return
    await asyncio.gather(pipe(cr, uw), pipe(ur, cw))


async def main() -> None:
    srv = await asyncio.start_server(handle, "127.0.0.1", PORT)
    async with srv:
        await srv.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
