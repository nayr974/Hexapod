"""A.1 reproduction: StoreServer.stop() with one idle client connected."""
import asyncio, pathlib, sys, tempfile, time
from brain.store.store import Store
from brain.store.server import StoreServer

async def main() -> int:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="a1-"))
    store = Store.open(tmp / "throwaway.db")
    sock = tmp / "store.sock"
    srv = StoreServer(store, sock)
    await srv.start()
    # one idle client, exactly what perception holds: connected, saying nothing
    reader, writer = await asyncio.open_unix_connection(str(sock))
    await asyncio.sleep(0.1)
    t0 = time.monotonic()
    try:
        await asyncio.wait_for(srv.stop(), timeout=5.0)
        print(f"RESULT stop() returned in {time.monotonic()-t0:.3f} s")
        rc = 0
    except asyncio.TimeoutError:
        print(f"RESULT stop() STILL BLOCKED after {time.monotonic()-t0:.3f} s "
              f"(one idle client connected)")
        rc = 1
    writer.close()
    store.close()
    return rc

sys.exit(asyncio.run(main()))
