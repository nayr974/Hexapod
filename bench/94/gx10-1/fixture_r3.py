#!/usr/bin/env python3
"""TASK 94 ROUND THREE: a FIXTURE, so `analyse_r3.py` is not published unrun.

!!  NOTHING THIS FILE PRODUCES IS A MEASUREMENT.  !!

It reshapes ARCHIVED rows from rounds one and two into round three's schema so
that every path of `analyse_r3.py` -- the drift band, the null contrasts, the
tool sub-bench, the P11 probe, the hard lines, the descriptive tables -- runs
offline, with gx10-2 down and no arm sent.  The arm labels below are a
RELABELLING of rows that were produced by a different design: they were not
interleaved, they were not four draws inside one unit, and two of the four
"control draws" are the T0 decode, which round three does not use.  Any number
in its output is a property of the archive and of the analyser, and is not a
result about round three.  The round-three file is `rows-r3.json`, written by
`style_bench_r3.py`, and it does not exist yet.

The point of driving it is the one CLAUDE.md makes twice: a check that has
never been run has not been tested, and a reader that returns zero is shown a
window it must find rows in before its zero is believed.
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57"
                   "/scratchpad/t94r3/rows-r3-FIXTURE.json")

# (round, arm, decode) -> the round-three slot it stands in for.
MAP = {("r2", "A", "S"): "A1", ("r1", "A", "S"): "A2",
       ("r2", "A", "T0"): "A3", ("r1", "A", "T0"): "A4",
       ("r2", "D", "S"): "D", ("r2", "X", "S"): "X3"}
TOOL_P = ["P07", "P08", "P09", "P10"]


def load() -> list[dict]:
    out = []
    for f, tag in (("rows.json", "r1"), ("rows-r2.json", "r2")):
        for r in json.load(open(HERE / f))["rows"]:
            if r.get("kept"):
                r = dict(r)
                r["round"] = tag
                out.append(r)
    return out


def main() -> int:
    src = load()
    rows, seen = [], 0
    for r in src:
        slot = MAP.get((r["round"], r["arm"], r["decode"]))
        if not slot:
            continue
        pi = int(r["prompt_id"][1:]) - 1
        q = dict(r)
        q.update({"arm": slot, "kind": "main", "unit": f"main/{r['prompt_id']}",
                  "decode": "S", "seed": 94000 + pi, "slot_position": seen % 6,
                  "rotation": pi % 6, "unit_index": pi, "root": "FIXTURE",
                  "ts": f"2026-09-24T19:{(pi % 50):02d}:00+00:00"})
        rows.append(q)
        seen += 1

    # the tool sub-bench: six pseudo-seeds per arm from the archive's P07-P10
    pool = {"A1": [], "D": [], "X3": []}
    for r in src:
        if r["prompt_id"] not in TOOL_P:
            continue
        a = ({"A": "A1"}.get(r["arm"]) if r["round"] in ("r1", "r2") else None
             ) or ({"D": "D", "X": "X3"}.get(r["arm"]) if r["round"] == "r2" else None)
        if a in pool:
            pool[a].append(r)
    for a, v in pool.items():
        for i, r in enumerate(v[:24]):
            q = dict(r)
            q.update({"arm": a, "kind": "tool",
                      "unit": f"tool/{r['prompt_id']}/{600000 + 1000 * (i // 4)}",
                      "decode": "S", "seed": 600000 + 1000 * (i // 4),
                      "slot_position": i % 3, "rotation": i % 3,
                      "unit_index": 100 + i, "root": "FIXTURE",
                      "ts": "2026-09-24T19:55:00+00:00"})
            rows.append(q)

    # the P11 probe: every archived P11 row, spread across the four slots
    p11 = [r for r in src if r["prompt_id"] == "P11"]
    slots = ["A1", "D", "X3", "X2"]
    for i, r in enumerate(p11):
        q = dict(r)
        q.update({"arm": slots[i % 4], "kind": "p11",
                  "unit": f"p11/{500000 + 1000 * (i // 4)}", "decode": "S",
                  "seed": 500000 + 1000 * (i // 4), "slot_position": i % 4,
                  "rotation": i % 4, "unit_index": 200 + i, "root": "FIXTURE",
                  "ts": "2026-09-24T20:05:00+00:00"})
        rows.append(q)

    # the slow-drift probe: arm A1's own prompts, re-sent "later"
    for pid in [f"P{i:02d}" for i in range(3, 36, 3)]:
        tw = [r for r in rows if r["kind"] == "main" and r["arm"] == "A2"
              and r["prompt_id"] == pid]
        if not tw:
            continue
        q = dict(tw[0])
        pi = int(pid[1:]) - 1
        q.update({"arm": "A1", "kind": "drift", "unit": f"drift/{pid}",
                  "decode": "S", "seed": 94000 + pi, "slot_position": 0,
                  "rotation": 0, "unit_index": 300, "root": "FIXTURE",
                  "ts": "2026-09-24T20:20:00+00:00"})
        rows.append(q)

    out = {"FIXTURE": "NOT A MEASUREMENT -- see fixture_r3.py's docstring",
           "preflight": {}, "preflight_driver": {}, "trees": {},
           "meta": {"decode": "S", "serve_line": "FIXTURE"},
           "gates": [{"open": True, "reachy_max_turn_id": 7510}],
           "dropped_units": [], "rows": rows}
    OUT.write_text(json.dumps(out, indent=0))
    from collections import Counter
    print(f"wrote {OUT}")
    print(f"  {len(rows)} rows  {Counter((r['kind'], r['arm']) for r in rows)}")
    print("  THIS IS A FIXTURE.  Nothing in the analyser's output over it is a")
    print("  result about round three.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
