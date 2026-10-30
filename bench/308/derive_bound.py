#!/usr/bin/env python3
"""308: re-derive the control-bound defect from the RECORDED params, not the brief.

gx10-2 has no `hexapod.db` and must never have one, so the row counts 942 and
812 cannot be re-taken here. What CAN be re-derived on this box is the thing
those counts are a consequence of: the interval the bound actually spans. The
inputs are the params `tools/census.py` printed beside its own query in
`bench/248/turns.txt` and `bench/248/turns-291-window.txt` -- this repo's raw
material, read in the same call as the sentence quoting it.

    /usr/bin/python3 -I bench/308/derive_bound.py
"""
import datetime as dt
import sqlite3

#: VERBATIM from the `params:` lines of the two recorded runs.
RUNS = [("bench/248/turns.txt", "2026-10-22T21:41:03", "-7.0",
         "2026-10-29T21:41:03", 942),
        ("bench/248/turns-291-window.txt", "2026-10-29T18:12:15.437",
         "-0.030913460534065962", "2026-10-29T18:56:46.360", 126)]

conn = sqlite3.connect(":memory:")
print(f"sqlite {sqlite3.sqlite_version}")
for source, lo, span, hi, printed in RUNS:
    buggy = conn.execute("select datetime(?, ? || ' days')", (lo, span)).fetchone()[0]
    fixed = conn.execute("select strftime('%Y-%m-%dT%H:%M:%f', ?, ? || ' days')",
                         (lo, span)).fetchone()[0]
    with_z = conn.execute("select strftime('%Y-%m-%dT%H:%M:%SZ', ?, ? || ' days')",
                          (lo, span)).fetchone()[0]
    #: The floor a SPACE-separated bound actually admits against ISO `T`
    #: stamps: 0x20 < 0x54, so every stamp of that DATE passes.
    floor = dt.datetime.fromisoformat(buggy[:10])
    true, anchor, end = (dt.datetime.fromisoformat(fixed),
                         dt.datetime.fromisoformat(lo),
                         dt.datetime.fromisoformat(hi))
    print()
    print(f"{source}")
    print(f"  window              [{lo}, {hi}]   span {end - anchor}")
    print(f"  bound, datetime()   {buggy!r}")
    print(f"  bound, strftime %f  {fixed!r}")
    print(f"  bound, strftime %SZ {with_z!r}   <- drops its own boundary second:")
    print(f"      '{fixed[:19]}.123Z' >= {with_z!r} is "
          f"{fixed[:19] + '.123Z' >= with_z}")
    print(f"  the SPACE bound admits from {floor.isoformat()}: "
          f"'{floor.isoformat()}.000Z' >= {buggy!r} is "
          f"{floor.isoformat() + '.000Z' >= buggy}")
    print(f"  control it NAMES    [{fixed}, {lo})   {anchor - true}")
    print(f"  control it SPANS    [{floor.isoformat()}, {lo})   {anchor - floor}")
    print(f"  widening            {true - floor} = "
          f"{(true - floor).total_seconds():.0f} s, "
          f"{100 * (true - floor) / (anchor - true):.2f}% more TIME, "
          f"{(anchor - floor) / (anchor - true):.1f}x the named interval")
    print(f"  printed control     {printed} rows (a single take on gx10-1's "
          f"store; not re-takeable here)")
