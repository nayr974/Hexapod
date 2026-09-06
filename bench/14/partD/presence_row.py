#!/usr/bin/env python3
"""Write one `state.room_now` row that says someone is present, with a fresh ts.

Task 14 Part D measures three arms "with the appraiser job running at its real
cadence and a presence row saying someone is present". Without such a row the
loop's presence gate is closed and **no appraisal happens at all** -- which is
exactly the live state task 14 Part C recorded (`mind.loop.why = "room row
6753s old"`), and would make all three arms identical.

WHAT IT WRITES, and why exactly this shape:

    {"ts": <now>, "camera_ok": true, "people": 1, "unknowns": 0,
     "names": ["Ryan"], "last_present_ts": <now>}

* `people: 1` clears the loop's presence gate: `present_now` wants a row
  younger than `ROOM_FRESH_S = 360 s` with `camera_ok` and at least one person
  or unknown (`brain/mind_loop/residents.py:118`).
* `people: 1, unknowns: 0` ALSO keeps the floor gate on its solo bypass:
  `n_present_from` = people + unknowns = 1, and one person present is
  `floor:solo`, so the Tier B classifier is never called
  (`brain/turn/gates.py:480`, `FLOOR_N_PRESENT_FRESH_S = 90 s`). That is "the
  brain as it will actually run" -- task 13's addendum check 1 -- and it keeps
  the three arms comparable to that baseline rather than to check 2's
  two-occupant fixture. `--people 2` is there if an arm wants the classifier in
  the picture; say so in the results if it is used.
* It is the ONLY row written. `bench/11/partD/fixture_rows.py` writes eighteen
  (the whole Self block and four entities) and would change the volatile tail's
  token count under the arms; this one changes presence and nothing else.

THE FRESHNESS WINDOWS this has to stay inside, and why the keepalive is 30 s:

    | window | seconds | source |
    |---|---|---|
    | the loop's presence gate | 360 | `residents.ROOM_FRESH_S` |
    | the floor gate's `n_present` | 90 | `gates.FLOOR_N_PRESENT_FRESH_S` |
    | the voice-presence gate | 60 | `gates.VOICE_PRESENCE_FRESH_S` |

    30 s is under half of the tightest of the three, so no arm ever crosses a
    boundary partway through and no turn is decided by a different room than
    the turn before it. `bench/11/partF/fixture_keepalive.sh`'s 120 s was
    inside the 360 s window only, which is why this one is not it.

    uv run python bench/14/partD/presence_row.py            # write it once
    uv run python bench/14/partD/presence_row.py --show     # print, write nothing
    uv run python bench/14/partD/presence_row.py --clear    # blank it again

The store is the live database file, opened through `brain.store.Store`, which
is what `bench/11/partD/fixture_rows.py --store` does under a running brain
(WAL; tasks 11, 12 and 13 all wrote fixture rows this way while `brain.service`
was up). Nothing is restarted and nothing else in the store is touched.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import pathlib
import sys

WRITER = "bench.14.partD.presence"
DEFAULT_STORE = "~/.local/share/hexapod/hexapod.db"


def iso(offset_s: float = 0.0) -> str:
    """UTC ISO 8601 with milliseconds, `offset_s` seconds ago (the store's form)."""
    when = _dt.datetime.now(_dt.UTC) - _dt.timedelta(seconds=offset_s)
    return when.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def row(people: int, unknowns: int, age_s: float) -> dict[str, object]:
    stamp = iso(age_s)
    return {
        "ts": stamp,
        "camera_ok": True,
        "people": int(people),
        "unknowns": int(unknowns),
        "names": ["Ryan"] if people else [],
        "last_present_ts": stamp,
    }


def open_store(path: str):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "brain" / "src"))
    from brain.store import Store

    return Store.open(pathlib.Path(path).expanduser())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--store", default=DEFAULT_STORE)
    ap.add_argument("--people", type=int, default=1,
                    help="1 keeps the floor gate on its solo bypass (default)")
    ap.add_argument("--unknowns", type=int, default=0)
    ap.add_argument("--age-s", type=float, default=2.0,
                    help="how old to stamp the row; 2 s is a plausible perception lag")
    ap.add_argument("--clear", action="store_true", help="blank the row again")
    ap.add_argument("--show", action="store_true", help="print the row, write nothing")
    a = ap.parse_args(argv)

    payload: dict[str, object] = {} if a.clear else row(a.people, a.unknowns, a.age_s)
    if a.show:
        print(json.dumps(payload, indent=2))
        return 0
    store = open_store(a.store)
    try:
        store.set("state", "room_now", {"json": payload}, writer=WRITER)
    finally:
        store.close()
    verb = "cleared" if a.clear else "wrote"
    print(f"{verb} state.room_now as writer {WRITER!r}: {json.dumps(payload)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
