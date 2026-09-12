"""Task 31 Part B.5: the whole tick with the faces feed attached, live.

`FaceStage.stages()` + `PersonsStage.stages()` + `RoomStage` + `FacesFeed`
handed to Part A's `PerceptionTick(stages=...)`. The feed is the last stage, so
`tracker.detected()` is already this tick's `misses == 0` set when it runs.

  PERCEPTION_FACES_PATH=/run/user/1000/hexapod/faces-bench.json \
    ~/venvs/perception-faces/bin/python bench/31/gx10-1/tick_smoke_b5.py --seconds 60

**The store is OFF by default here**, unlike `tick_smoke_b3.py`: B.5 measures
the feed, and the feed needs no store. `--store` opts into the live socket if a
run wants `state.room_now` written as well. Nothing is ever written to the
robot: one `GET /camera/latest.jpg` at the configured rate and nothing else.
"""

from __future__ import annotations

import argparse
import json
import logging
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "perception" / "src"))

from perception.faces_feed import FacesFeed, faces_path_from_env  # noqa: E402
from perception.faces_stage import FaceStage  # noqa: E402
from perception.ingest_head import Config, utcnow  # noqa: E402
from perception.people import PersonsStage  # noqa: E402
from perception.room import RoomStage  # noqa: E402
from perception.tick import LogLedger, PerceptionTick, open_ledger  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--store", action="store_true",
                    help="also write state.room_now through the live store socket")
    ap.add_argument("--path", default=None, help="where faces.json is written")
    ap.add_argument("--log-level", default="WARNING")
    args = ap.parse_args()
    logging.basicConfig(level=args.log_level, stream=sys.stderr,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    print(f"at {utcnow()}")
    config = Config.from_env()
    if args.store:
        sink, where = open_ledger()
    else:
        sink, where = LogLedger("B.5: the feed needs no store"), "log (no store)"
    print(f"ledger/store -> {where}")

    path = args.path or faces_path_from_env()
    faces = FaceStage()
    persons = PersonsStage(faces, clock=time.monotonic)
    room = RoomStage(persons, faces=faces, store=sink if args.store else None)
    feed = FacesFeed(persons, faces, path=path)
    tick = PerceptionTick(
        config,
        stages=[*faces.stages(), *persons.stages(), room, feed],
        ledger=sink,
        summary_every_s=args.seconds,
    )
    print("feed   :", json.dumps(feed.describe(), default=str))
    print()

    # The producer's own freshness sample: the age of the document AFTER the
    # feed stage has run, on every tick. That is the part of the served
    # staleness that is ours -- zero on a fresh tick, the 304 gap on a stale
    # one -- and the probe measures the rest at the far end.
    ages: list[float] = []

    def sample(_slot) -> None:
        ages.append(feed.age_s())

    sample.name = "feed_age"
    tick.stages.append(sample)

    t0 = time.monotonic()
    try:
        tick.run(stop=lambda: (time.monotonic() - t0) >= args.seconds)
    except KeyboardInterrupt:
        pass
    finally:
        faces.close()

    rows = getattr(sink, "rows", [])
    row = next((r for r in reversed(rows) if r.get("event") == "tick_summary"), None)
    print("SUMMARY:", json.dumps(row, indent=2, default=str))
    print("feed   :", json.dumps(feed.describe(), indent=2, default=str))
    if ages:
        ordered = sorted(a for a in ages if a < float("inf"))
        print("producer age_s:", json.dumps({
            "n": len(ordered),
            "p50": round(statistics.median(ordered), 4),
            "p95": round(ordered[int(0.95 * (len(ordered) - 1))], 4),
            "max": round(ordered[-1], 4),
        }))
    print("document:", json.dumps(feed.document, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
