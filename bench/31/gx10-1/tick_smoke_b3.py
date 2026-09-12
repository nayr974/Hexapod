"""Task 31 Part B.3: the room model's writes, live, through the real store socket.

The integration the unit tests cannot make -- `FaceStage.stages()` +
`PersonsStage.stages()` + `RoomStage` handed to Part A's
`PerceptionTick(stages=...)`, with the sink pointed at the brain's live store
socket, so `state.room_now` and the `entities` rows land in the store the live
brain reads. Nothing is written to the robot: one `GET /camera/latest.jpg` at
the configured rate and nothing else.

  PERCEPTION_STORE_SOCKET=/run/user/1000/hexapod/store.sock \
    ~/venvs/perception-faces/bin/python bench/31/gx10-1/tick_smoke_b3.py --seconds 30

`--no-store` runs the whole thing against `LogLedger` instead, which writes
nothing anywhere and is how the stage is timed without touching the live brain.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "perception" / "src"))

from perception.faces_stage import FaceStage                        # noqa: E402
from perception.ingest_head import Config, utcnow                   # noqa: E402
from perception.people import PersonsStage                          # noqa: E402
from perception.room import ROOM_STATE_KEY, RoomStage               # noqa: E402
from perception.tick import (                                       # noqa: E402
    LogLedger,
    PerceptionTick,
    StoreSocketLedger,
    open_ledger,
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--no-store", action="store_true",
                    help="LogLedger instead of the socket: write nothing anywhere")
    ap.add_argument("--log-level", default="WARNING")
    args = ap.parse_args()
    logging.basicConfig(level=args.log_level, stream=sys.stderr,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    print(f"at {utcnow()}")
    config = Config.from_env()
    if args.no_store:
        sink, where = LogLedger("--no-store"), "log (--no-store)"
    else:
        sink, where = open_ledger()
    print(f"ledger/store -> {where}")

    faces = FaceStage()
    persons = PersonsStage(faces, clock=time.monotonic)
    room = RoomStage(persons, faces=faces, store=sink)
    tick = PerceptionTick(
        config,
        stages=[*faces.stages(), *persons.stages(), room],
        ledger=sink,
        summary_every_s=args.seconds,
    )
    print("room   :", json.dumps(room.describe(), default=str))
    print()

    t0 = time.monotonic()
    try:
        tick.run(stop=lambda: (time.monotonic() - t0) >= args.seconds)
    finally:
        faces.close()

    rows = getattr(sink, "rows", [])
    summary = next((r for r in reversed(rows) if r.get("event") == "tick_summary"), None)
    print("SUMMARY:", json.dumps(summary, indent=2))
    print("faces  :", json.dumps(faces.counters()))
    print("room   :", json.dumps(room.describe()["counters"]))
    print("payload:", json.dumps(room.last_payload, indent=2, default=str))
    print("wakes  :", json.dumps([r for r in rows if r.get("event") == "wake"], default=str))

    # The round trip, read back the way the brain reads it -- over the same
    # socket, with the same `get`, before the connection is dropped.
    if isinstance(sink, StoreSocketLedger):
        try:
            back = sink.get("state", ROOM_STATE_KEY)
            print("READBACK state.room_now:", json.dumps(back, indent=2, default=str))
            ents = sink.query("entities", None, "last_seen desc", 10)
            print("READBACK entities:", json.dumps(ents, indent=2, default=str))
        except OSError as exc:
            print("READBACK failed:", exc)
        finally:
            sink.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
