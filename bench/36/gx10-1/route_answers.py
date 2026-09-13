#!/usr/bin/env python3
"""Task 36 Part C.2: what `object_bearing` answers, against a database, at a
stated instant. Read-only; one row of output per ref.

`--now` matters and defaults to `state.room_now`'s own `ts`: every number the
route produces is an age, so asking a snapshot "now" an hour later measures the
hour, not the route. `--no-forget` re-runs the same refs with the C.2 filter
off, which is the answer the task-34 route gave on the same rows -- so the code
change and the data change can be told apart.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "brain" / "src"))

from brain.console import perception_views as pv  # noqa: E402
from brain.store import Store  # noqa: E402

FIELDS = ("found", "located", "ambiguous", "n_matches", "class", "object_id",
          "bearing_conf", "azimuth_deg", "yaw_deg", "last_bearing_age_s")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=pathlib.Path)
    ap.add_argument("--refs", nargs="+", default=["shelf", "bottle", "armchair"])
    ap.add_argument("--now", type=float, default=None)
    ap.add_argument("--no-forget", action="store_true",
                    help="run with the C.2 forget filter disabled, which is "
                         "task 34's behaviour on the same rows")
    ap.add_argument("--report", type=pathlib.Path)
    args = ap.parse_args()

    if args.no_forget:
        pv.OBJECT_FORGET_TH = -1.0        # the filter, off, for the comparison

    # `Store.open` migrates, which is a WRITE. This script therefore refuses
    # the live database outright: read the live store with `sqlite3
    # "file:...?mode=ro"`, and point this at a copy.
    live = pathlib.Path("~/.local/share/hexapod").expanduser().resolve()
    if live in args.db.expanduser().resolve().parents:
        raise SystemExit(f"refusing to open the live store at {args.db}: "
                         "Store.open migrates, and a migration is a write. "
                         "Run this against a VACUUM INTO copy.")

    with Store.open(str(args.db)) as store:
        now = args.now
        if now is None:
            row = store.get("state", "room_now")
            now = pv._epoch(((row or {}).get("json") or {}).get("ts")) or pv._now()
        out = {"db": str(args.db), "now": now,
               "forget_th": pv.OBJECT_FORGET_TH, "answers": {}}
        for ref in args.refs:
            answer = pv.object_bearing(store, ref, now=now)
            out["answers"][ref] = answer
            print(f"{ref:12s} " + "  ".join(
                f"{f}={answer.get(f)}" for f in FIELDS if f in answer))
    if args.report:
        args.report.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
