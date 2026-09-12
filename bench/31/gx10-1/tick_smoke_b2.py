"""Task 31 Part B.2: the four stages in the real tick, against the live camera.

The integration the unit tests cannot make -- `FaceStage.stages()` plus
`PersonsStage.stages()` handed to Part A's `PerceptionTick(stages=...)`, timed
by the ring BY NAME with no change to `tick.py`. Nothing is written to the
robot: one `GET /camera/latest.jpg` at the configured rate and nothing else.

  ~/venvs/perception-faces/bin/python bench/31/gx10-1/tick_smoke_b2.py --seconds 20
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "perception" / "src"))

from perception.faces_stage import FaceStage            # noqa: E402
from perception.ingest_head import Config, utcnow       # noqa: E402
from perception.people import PersonsStage              # noqa: E402
from perception.tick import LogLedger, PerceptionTick    # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=20.0)
    ap.add_argument("--log-level", default="WARNING")
    args = ap.parse_args()
    logging.basicConfig(level=args.log_level, stream=sys.stderr,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    print(f"at {utcnow()}")
    config = Config.from_env()
    faces = FaceStage()
    persons = PersonsStage(faces, clock=time.monotonic)
    ledger = LogLedger("bench smoke: the store socket is out of scope here")
    tick = PerceptionTick(config, stages=[*faces.stages(), *persons.stages()],
                          ledger=ledger, summary_every_s=args.seconds)
    print("faces  :", json.dumps(faces.describe(), default=str))
    print("persons:", json.dumps(persons.describe(), default=str))
    print()

    t0 = time.monotonic()
    tick.run(stop=lambda: (time.monotonic() - t0) >= args.seconds)
    faces.close()

    summary = next((r for r in reversed(ledger.rows)
                    if r.get("event") == "tick_summary"), None)
    print("SUMMARY:", json.dumps(summary, indent=2))
    print("faces counters:", json.dumps(faces.counters()))
    print("persons:", json.dumps(persons.describe()["tracker"], default=str))
    print("ledger :", json.dumps(persons.describe()["ledger"], default=str))
    print("room   :", json.dumps(persons.snapshot(), default=str))
    print("wakes  :", json.dumps(persons.take_wakes(), default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
