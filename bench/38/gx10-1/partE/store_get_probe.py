#!/usr/bin/env python3
"""What one `get` over the store socket costs. Task 38 Part E.2, probe-first.

    cd ~/Repos/Hexapod && uv run python bench/38/gx10-1/partE/store_get_probe.py

WHY IT WAS RUN BEFORE THE READER WAS WRITTEN. `perception/faces_feed.py`
records that a `state` row through the store socket was REJECTED as the
transport for `faces.json`: "B.3 measured the `set` round trip at up to
25.4 ms and cut `state.room_now` to 0.23 Hz for exactly this reason: eight
writes a second into the live brain's asyncio loop, each firing the markdown
view hook". Part E.2 polls `state.body_pose` once per tick, which is the same
rate on the same socket, so the cost had to be measured rather than assumed
(the rules file's own lesson: probe before building).

WHAT IT IS NOT. A TEMP store and an otherwise IDLE asyncio loop. It bounds the
cost of the CALL; it does not measure contention with a busy brain, and it
never touches ~/.local/share/hexapod/hexapod.db. The live figure is window 3's.

A `get` differs from the 25.4 ms `set` in two ways that matter: it writes
nothing, and it fires no view hook.
"""
import asyncio
import pathlib
import statistics
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[3].parent
sys.path.insert(0, str(REPO / "brain" / "src"))
sys.path.insert(0, str(REPO / "perception" / "src"))

from brain.body.telemetry import BodyTelemetry       # noqa: E402
from brain.store import Store                         # noqa: E402
from brain.store.server import StoreServer            # noqa: E402
from perception.row_keys import BODY_POSE_STATE_KEY   # noqa: E402
from perception.tick import StoreSocketLedger         # noqa: E402


async def main() -> None:
    tmp = pathlib.Path(tempfile.mkdtemp())
    store = Store.open(tmp / "probe.db")
    sock = tmp / "store.sock"
    server = StoreServer(store, sock)
    await server.start()
    BodyTelemetry(store).pose({
        "ts": "2026-09-14T11:00:00.000Z",
        "yaw_deg": -8.0, "pitch_deg": 2.5, "moving": True,
    })
    client = StoreSocketLedger(str(sock))

    def bench(n, fn, label):
        fn()                                   # one warm call, untimed
        out = []
        for _ in range(n):
            t0 = time.perf_counter()
            fn()
            out.append((time.perf_counter() - t0) * 1000.0)
        out.sort()
        pct = lambda q: out[min(len(out) - 1, int(q * len(out)))]  # noqa: E731
        print(f"{label}: n={n} p50={pct(0.5):.3f} p95={pct(0.95):.3f} "
              f"max={out[-1]:.3f} mean={statistics.fmean(out):.3f} ms")

    def blocking():
        bench(500, lambda: client.get("state", BODY_POSE_STATE_KEY),
              "get state.body_pose")
        bench(200, lambda: client.set("state", "perception.probe",
                                      {"json": {"a": 1}},
                                      writer="perception.tick"),
              "set state.perception.probe")

    await asyncio.get_running_loop().run_in_executor(None, blocking)
    client.close()
    await server.stop()
    store.close()


if __name__ == "__main__":
    asyncio.run(main())
