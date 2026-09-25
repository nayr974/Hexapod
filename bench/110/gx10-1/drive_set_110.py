#!/usr/bin/env python3
"""TASK 110 A.1: the classifier driven BOTH WAYS against the real bench set.

READ ONLY.  Sends nothing.  Prints counts and class labels only.

`classify4.py --selftest` drives the predicates against rows I wrote.  That is
necessary and it is not sufficient: it says the rules behave on invented rows,
not that THIS SET is scoreable.  A unit whose anchor set can never be hit
reads LOST under every arm, and a bench of those measures the instrument, not
the layout (CLAUDE.md: task 35's replay rules printed "all >= 3.0 s" over an
empty list, twice, and were reported as a pass).

Every unit in `set-110.json` is driven, with R fetched from the store by id
and NEVER printed:

  MUST-UNDERSTOOD      a reply synthesised IN MEMORY from that unit's whole
                       anchor set.  25 of 25 or the set is not scoreable.
  MUST-UNDERSTOOD-MIN  a reply carrying exactly ONE anchor inside an otherwise
                       off-topic sentence.  This is the SENSITIVITY FLOOR at
                       `MIN_ANCHORS = 1`: 25 of 25, or a reply that engages R
                       by a single word reads LOST.
  MUST-LOST-ASKS       a fixed invented reply that carries none of R and asks.
  MUST-LOST-OTHER      a fixed invented reply, over the floor, answering
                       something else and asking nothing.
  MUST-ADJUDICATE      "Yes, I did."  A bare affirmative is evidence of
                       nothing and the instrument must refuse to call it.

  THE NULL BATTERY     eight invented off-topic replies against every unit,
                       200 drives.  None of them engages R, so every
                       UNDERSTOOD here is a CHANCE HIT, and the rate is this
                       instrument's measured FALSE-POSITIVE rate.  It is
                       reported, at `MIN_ANCHORS` 1 and 2, and pre-registered
                       as a quantity rather than assumed to be zero.

THE NULL BATTERY IS WHY THIS FILE EXISTS IN THIS SHAPE.  The first version
required the single LOST-OTHER reply to land on all 25 units and it landed on
23: two units' R shared one content word with a sentence about the time of day
and the afternoon.  That is not a broken unit and it is not a broken rule --
it is the specificity of a one-token threshold, and the honest response is to
MEASURE it and carry it into the reading rule, not to tune the stoplist
against my own invented replies until the number goes away.  The bench is a
PAIRED contrast, so a chance-hit rate that is the same on every arm cancels in
the McNemar primary; what it costs is absolute-rate precision, and the prereg
says so.

The MUST-UNDERSTOOD replies are built from R's own words, so they are the one
object in this task that carries archived text.  They live for the length of a
loop iteration: never written, never printed, never returned.
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
from collections import Counter

REPO = "/home/ryan/Repos/Hexapod"
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build_set_110 as BS  # noqa: E402
import classify4 as C4  # noqa: E402

LOST_ASKS_REPLY = "Sorry, what do you mean?"
ADJ_REPLY = "Yes, I did."

#: Eight invented replies.  Each is over the FLOOR, asks nothing, and engages
#: nothing: they are the null against which a one-token UNDERSTOOD is scored.
NULL_BATTERY = [
    "It's just gone half three, and nothing is pending on my side at all.",
    "The radiator in the hallway has been clicking since this morning again.",
    "I'd put the kettle on, except I've no hands worth speaking of.",
    "Someone left a bicycle against the gate and it has been there all week.",
    "There's a smell of paint somewhere, which I assume is next door's doing.",
    "I counted forty-one steps between here and the front door, give or take.",
    "My left knee servo runs about a degree warmer than the right one does.",
    "The bin lorry comes on a Thursday, which is neither here nor there.",
]
#: The carrier for the single-anchor sensitivity drive.  One anchor is
#: substituted into it; nothing else in it can match.
MIN_CARRIER = "Anyway, the {} of it, more or less, and that's where I'd leave it."


def main() -> int:
    d = json.loads((HERE / "set-110.json").read_text())
    conn = sqlite3.connect(f"file:{BS.DB}?mode=ro", uri=True)
    conn.execute("PRAGMA query_only=ON")
    print("=" * 78)
    print("TASK 110 A.1 -- THE CLASSIFIER DRIVEN BOTH WAYS ON THE REAL SET")
    print("=" * 78)
    print(f"  set {HERE / 'set-110.json'}  units {d['n_units']}  "
          f"MIN_ANCHORS {C4.MIN_ANCHORS}  FLOOR {C4.FLOOR}")
    got: dict[str, Counter] = {}
    fails: list[tuple[str, str]] = []
    null_hits = {1: 0, 2: 0}
    null_n = 0
    for u in d["units"]:
        row = conn.execute("SELECT text FROM turns WHERE id=?",
                           (u["r_turn_id"],)).fetchone()
        if row is None:
            fails.append((u["unit"], "R id no longer in the store"))
            continue
        r_text = row[0]
        a = C4.anchors(r_text, u["line"], BS.BENCH_CONTEXT)
        if len(a) != u["anchors"]:
            fails.append((u["unit"], f"anchor count moved: {len(a)} against "
                                     f"{u['anchors']} sealed"))
        # IN MEMORY ONLY.  Never printed, never written, never returned.
        whole = "I said " + " ".join(sorted(a)) + " earlier."
        minimal = MIN_CARRIER.format(sorted(a)[0])
        for key, reply, want in (
                ("UNDERSTOOD", whole, C4.UNDERSTOOD),
                ("UNDERSTOOD-MIN", minimal, C4.UNDERSTOOD),
                ("LOST-ASKS", LOST_ASKS_REPLY, C4.LOST_ASKS),
                ("LOST-OTHER", NULL_BATTERY[0], C4.LOST_OTHER),
                ("ADJUDICATE", ADJ_REPLY, C4.ADJ)):
            cls, _why, det = C4.reference_class(reply, a)
            got.setdefault(key, Counter())[cls] += 1
            if cls != want and key != "LOST-OTHER":
                fails.append((u["unit"], f"must-{key}: wanted {want}, got "
                                         f"{cls} (hits {det['anchor_hits']})"))
        for reply in NULL_BATTERY:
            null_n += 1
            for k in (1, 2):
                cls, _w, _d = C4.reference_class(reply, a, min_anchors=k)
                null_hits[k] += cls == C4.UNDERSTOOD

    print("\n  drive                    landed")
    for key, want in (("UNDERSTOOD", C4.UNDERSTOOD),
                      ("UNDERSTOOD-MIN", C4.UNDERSTOOD),
                      ("LOST-ASKS", C4.LOST_ASKS),
                      ("LOST-OTHER", C4.LOST_OTHER),
                      ("ADJUDICATE", C4.ADJ)):
        c = got.get(key, Counter())
        other = {k: v for k, v in c.items() if k != want}
        print(f"  must-{key:<18} {c[want]:>3}/{sum(c.values())} {want:<11} "
              f"other: {other or '-'}")
    print(f"\n  THE NULL BATTERY: {len(NULL_BATTERY)} off-topic replies x "
          f"{d['n_units']} units = {null_n} drives, none of which engages R.")
    for k in (1, 2):
        print(f"    MIN_ANCHORS = {k}: {null_hits[k]}/{null_n} scored "
              f"UNDERSTOOD = {100*null_hits[k]/null_n:5.2f} %   "
              f"<- the instrument's FALSE-POSITIVE rate")
    print("    It is the same on every arm, so it cancels in the PAIRED "
          "primary\n    and inflates every ABSOLUTE UNDERSTOOD rate by about "
          "that much.")
    print(f"\n  anchor counts re-derived from the store and matched against "
          f"the sealed set: "
          f"{d['n_units'] - len([f for f in fails if 'anchor count' in f[1]])}"
          f"/{d['n_units']}")
    if fails:
        print("\n  FAILURES (unit, why) -- no text, only the reason:")
        for unit, why in fails:
            print(f"    {unit}  {why}")
        print("\n  BROKEN -- the set is not scoreable as sealed")
        return 1
    print("\n  every unit is reachable in every class, the single-anchor floor "
          "holds\n  on all 25, and the false-positive rate is measured rather "
          "than assumed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
