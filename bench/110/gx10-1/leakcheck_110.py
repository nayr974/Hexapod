#!/usr/bin/env python3
"""TASK 110 A.1: the LEAK CHECK over everything this part writes.

READ ONLY.  Prints turn ids, offsets, file names and counts.  It never prints
the fragment it found, because printing the evidence of a leak is the leak.

WHY.  The highest-priority constraint on this task is that Ryan's words and
the robot's replies never leave the store, and the task is ABOUT his
conversation, so the constraint is under maximum pressure exactly here.  Every
other check in this part is a check on the instrument; this one is a check on
me.  It takes every turn the part touches -- the 25 R's of the set and every
turn of the 56-exchange base-rate population, 189 rows -- and asks whether any
`WINDOW`-character run of any of them appears in any file under
`bench/110/gx10-1/`.

IT HAS ALREADY EARNED ITS PLACE.  On its first run it found the 16:40Z
exchange written verbatim into `classify4.py`'s anchor cases -- an archived
reply of the robot's and a line of Ryan's, copied out of the task brief into a
bench file while I was writing the rule that forbids it.  Both were replaced
with invented analogues of the same shape.  (The brief itself quotes them;
that is the planning session's record, not mine to widen.)

TURNS SHORTER THAN `WINDOW` ARE SKIPPED AND COUNTED, not silently passed: a
three-character turn matches ordinary prose by accident and a checker that
flags it cries wolf on every run until someone stops reading it.  The count of
skipped rows is printed, because a check that quietly examines nothing is the
fault this repo has recorded most often.
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import baserate_110 as BR  # noqa: E402
import build_set_110 as BS  # noqa: E402

WINDOW = 24
STEP = 4


def scan(text: str, blobs: dict[str, str]) -> list[tuple[int, str]]:
    """Offsets of `text` runs found in `blobs`.  Returns offsets and names."""
    t = " ".join((text or "").split())
    if len(t) < WINDOW:
        return []
    out = []
    for i in range(0, len(t) - WINDOW + 1, STEP):
        frag = t[i: i + WINDOW]
        for name, b in blobs.items():
            if frag in b:
                out.append((i, name))
                break
    return out


def selftest(conn) -> int:
    """The check driven BOTH WAYS: it must fire on a planted fragment and stay
    silent on a file that does not carry it.  A leak check that has never been
    seen to fire is a file that prints CLEAN for ever."""
    bad = 0

    def chk(ok: bool, why: str) -> None:
        nonlocal bad
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {why}")

    d = json.loads((HERE / "set-110.json").read_text())
    tid = d["units"][0]["r_turn_id"]
    t = " ".join((conn.execute("SELECT text FROM turns WHERE id=?",
                               (tid,)).fetchone()[0] or "").split())
    planted = {"planted.txt": "some prose " + t[40:40 + WINDOW] + " and more"}
    chk(len(scan(t, planted)) > 0,
        f"a planted {WINDOW}-char run of turn {tid} IS found (the check fires)")
    chk(scan(t, {"innocent.txt": "nothing of his in here at all, "
                                 "just ordinary prose about nothing"}) == [],
        "a file with none of it is silent (the check does not cry wolf)")
    chk(scan("short", planted) == [],
        "a turn shorter than the window is skipped, not matched")
    print(f"\n  {'usable' if not bad else f'BROKEN ({bad})'}")
    return 1 if bad else 0


def main() -> int:
    conn = sqlite3.connect(f"file:{BS.DB}?mode=ro", uri=True)
    conn.execute("PRAGMA query_only=ON")
    if "--selftest" in sys.argv:
        return selftest(conn)
    d = json.loads((HERE / "set-110.json").read_text())
    ids = {u["r_turn_id"] for u in d["units"]}
    for e in BR.exchanges(conn):
        ids |= {e["r_id"], e["u_id"], e["reply_id"]}
    files = sorted(p for p in HERE.iterdir() if p.is_file())
    blobs = {p.name: " ".join(p.read_text(errors="replace").split())
             for p in files}
    print("=" * 78)
    print("TASK 110 A.1 -- LEAK CHECK")
    print("=" * 78)
    print(f"  turns checked: {len(ids)}   files scanned: {len(files)}   "
          f"window: {WINDOW} chars, step {STEP}")
    leaks, skipped, scanned = [], 0, 0
    for tid in sorted(ids):
        row = conn.execute("SELECT text FROM turns WHERE id=?", (tid,)).fetchone()
        t = " ".join((row[0] or "").split())
        if len(t) < WINDOW:
            skipped += 1
            continue
        scanned += 1
        for i in range(0, len(t) - WINDOW + 1, STEP):
            frag = t[i: i + WINDOW]
            for name, b in blobs.items():
                if frag in b:
                    leaks.append((tid, i, name))
                    break
    print(f"  turns long enough to check: {scanned}   "
          f"skipped as shorter than the window: {skipped}")
    if leaks:
        print(f"\n  LEAKS: {len(leaks)}  (turn id, offset, file) -- the "
              f"fragment itself is NOT printed")
        for tid, off, name in leaks:
            print(f"    turn {tid}  offset {off}  in {name}")
        return 1
    print("\n  CLEAN: no run of any checked turn appears in any file under "
          "bench/110/gx10-1/.")
    print("  The check is not vacuous: it scanned "
          f"{scanned} turns against {len(files)} files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
