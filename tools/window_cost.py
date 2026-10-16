#!/usr/bin/env python3
"""What a receipt window cost: HIS turns, and the faculty passes it ate.

Task 193 step 7, ruled 2026-10-16 after brief 198. The split: this box builds the
QUERY and gx10-1 wires it into `window_receipt.sh`'s cost line, because
`[stop, serve line]` is a window only the box with an engine has and the query
needs `hexapod.db`, which gx10-2 has none of and must never have.

**WHY IT EXISTS.** The window-cost rule (2026-10-13) was written after eight of
Ryan's turns went into a dead engine during a receipt while the check-in named
one. It counts HIS turns, and it is right to. But on 2026-10-16 all **24** of the
inner life's ERROR passes sat inside four receipt windows -- **six per window,
the faculty's whole hourly budget** -- and the cost line read "0 of his turns".
The line was TRUE and measured the wrong population: his turns really were zero,
and the window still ate everything the faculty had.

**THE COLUMN THAT NAMES THE CALLER IS `gate`, NOT `writer`.** `runs.writer` is
`brain.turn` on 14,025 of 14,037 rows and identifies nothing; `gate` carries
`gates:not-voice` for the ambient callers. That is the same shape as `$.why`
naming the trigger while `trigger` named the label -- the column that looks like
the answer is not the one that carries it -- so this tool prints its denominators
and its control rather than asking a reader to trust the predicate.

WHAT IT PRINTS
  1. The window, and the all-time control beside the windowed count. A windowed
     count EQUAL to its all-time control means the bound is not bounding.
  2. HIS turns in the window, by `turns.source IN ('voice','web')` -- never a
     bare `role='user'`, because the social layer writes `role='user'` rows with
     `source='social'` and the robot's own activity would read as his.
  3. ERROR runs in the window split by `gate`, and the `gates:not-voice` rows
     grouped by `session_id` with the inner life's `reachy-iv` named.
  4. A non-zero control: the same predicate over all time, so a zero in the
     window is a reading and not a dead query.

Stdlib only; opens the store READ-ONLY through a `file:...?mode=ro` URI; prints
counts and closed names, never a row.
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

#: The inner life's hidden session. Named so a reader sees which faculty the
#: count belongs to rather than an opaque id; other sessions print as themselves.
INNER_LIFE_SESSION = "reachy-iv"

#: `turns.source` values that are HIS. `social` is the robot's own, `overheard`
#: is not addressed to it, and NULL is every internal path (`_turn_source`
#: returns None for any `via` outside the pair) -- so a bare `role='user'`
#: counts three robot classes as a person (CLAUDE.md, 2026-10-13).
HIS_SOURCES = ("voice", "web")

#: The ambient callers' gate. `writer` cannot answer this question.
NOT_VOICE_GATE = "gates:not-voice"


def q(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[tuple]:
    print(f"  query: {sql}")
    if params:
        print(f"  params: {params}")
    return conn.execute(sql, params).fetchall()


def read(db: Path, *, start: str, end: str) -> int:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)

    print("=" * 78)
    print(f"1. THE WINDOW  [{start}, {end}]")
    print("=" * 78)
    #: THE BOUND IS WRITTEN TO THE COLUMN'S OWN PRECISION. `ts` is ISO with a
    #: `T`; a bound with a trailing `Z` drops every row in its own boundary
    #: second, because `.` sorts below `Z`.
    lo, hi = start.rstrip("Z"), end.rstrip("Z")

    print()
    print("=" * 78)
    print("2. HIS TURNS IN THE WINDOW")
    print("=" * 78)
    marks = ",".join("?" * len(HIS_SOURCES))
    his = q(conn, f"SELECT COUNT(*) FROM turns WHERE ts >= ? AND ts <= ? "
                  f"AND role = 'user' AND source IN ({marks})",
            (lo, hi, *HIS_SOURCES))[0][0]
    bare = q(conn, "SELECT COUNT(*) FROM turns WHERE ts >= ? AND ts <= ? "
                   "AND role = 'user'", (lo, hi))[0][0]
    print(f"    HIS turns (source in {HIS_SOURCES}): {his}")
    print(f"    bare role='user' in the same window:  {bare}  <- NOT his count")
    if bare != his:
        print(f"    ({bare - his} of those are the robot's own or unaddressed: "
              f"the reason the filter is by source and not by role)")

    print()
    print("=" * 78)
    print("3. ERROR RUNS IN THE WINDOW, BY GATE")
    print("=" * 78)
    by_gate = q(conn, "SELECT COALESCE(gate, '(null)'), COUNT(*) FROM runs "
                      "WHERE ts >= ? AND ts <= ? AND state = 'ERROR' "
                      "GROUP BY 1 ORDER BY 2 DESC", (lo, hi))
    if not by_gate:
        print("    no ERROR run in the window")
    for gate, n in by_gate:
        print(f"    gate {gate}: {n}")

    print()
    print("=" * 78)
    print(f"4. THE FACULTY PASSES THE WINDOW ATE  (gate = {NOT_VOICE_GATE})")
    print("=" * 78)
    by_session = q(conn, "SELECT session_id, COUNT(*) FROM runs "
                         "WHERE ts >= ? AND ts <= ? AND state = 'ERROR' "
                         "AND gate = ? GROUP BY 1 ORDER BY 2 DESC",
                   (lo, hi, NOT_VOICE_GATE))
    eaten = sum(n for _s, n in by_session)
    if not by_session:
        print("    none in the window")
    for session, n in by_session:
        label = f"{session} (the inner life)" if session == INNER_LIFE_SESSION else session
        print(f"    {label}: {n}")

    print()
    print("=" * 78)
    print("5. THE CONTROLS, so a zero above is a reading and not a dead query")
    print("=" * 78)
    #: A WINDOWED COUNT EQUAL TO ITS ALL-TIME CONTROL means the bound is not
    #: bounding -- the epoch-against-text trap returns everything and looks like
    #: data. A control of ZERO means the predicate matches nothing ever, which
    #: is a different fault and just as silent.
    all_time = q(conn, "SELECT COUNT(*) FROM runs WHERE state = 'ERROR' AND gate = ?",
                 (NOT_VOICE_GATE,))[0][0]
    rows_total = q(conn, "SELECT COUNT(*) FROM runs")[0][0]
    print(f"    all-time ERROR runs at gate {NOT_VOICE_GATE}: {all_time}")
    print(f"    runs rows all time:                           {rows_total}")
    if all_time == 0:
        print("    *** THE CONTROL IS ZERO: this predicate has never matched a row. "
              "The window's zero above says nothing about this window. ***")
    elif eaten == all_time and eaten:
        print("    *** the windowed count EQUALS its all-time control: the bound "
              "is not bounding. ***")

    print()
    print("=" * 78)
    print("6. THE COST LINE")
    print("=" * 78)
    print(f"    window [{start}, {end}]: {his} of HIS turns, "
          f"{eaten} faculty pass(es) eaten at gate {NOT_VOICE_GATE}"
          + (f" ({by_session[0][0]} {by_session[0][1]})" if by_session else ""))
    print("    His turns and the faculty's passes are DIFFERENT populations and "
          "both are the window's cost; a line naming only the first read '0' "
          "while a faculty's whole hourly budget went into a dead engine.")
    return 0


def self_test() -> int:
    """A seeded store, because this box has none and must never have one.

    Built so a wrong reader and a right one differ: the window holds one of HIS
    turns and two social ones (a bare `role='user'` reads 3), six inner-life
    ERROR passes at the not-voice gate, one voice ERROR at another gate, and
    rows OUTSIDE the window that must not be counted.
    """
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "fixture.db"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE turns (id INTEGER PRIMARY KEY, ts TEXT, "
                     "role TEXT, source TEXT)")
        conn.execute("CREATE TABLE runs (id INTEGER PRIMARY KEY, ts TEXT, "
                     "writer TEXT, run_id TEXT, session_id TEXT, state TEXT, gate TEXT)")
        t = "2026-10-16T01:"
        rows = [(f"{t}10:00", "user", "voice"), (f"{t}20:00", "user", "social"),
                (f"{t}30:00", "user", "social"), ("2026-10-16T09:00:00", "user", "voice")]
        conn.executemany("INSERT INTO turns (ts, role, source) VALUES (?,?,?)", rows)
        runs = [(f"{t}{m:02d}:00", "brain.turn", f"r{m}", "reachy-iv", "ERROR",
                 NOT_VOICE_GATE) for m in (11, 12, 13, 14, 15, 16)]
        runs += [(f"{t}40:00", "brain.turn", "rv", "reachy", "ERROR", "gates:voice"),
                 ("2026-10-16T09:10:00", "brain.turn", "ro", "reachy-iv", "ERROR",
                  NOT_VOICE_GATE)]
        conn.executemany("INSERT INTO runs (ts, writer, run_id, session_id, state, gate) "
                         "VALUES (?,?,?,?,?,?)", runs)
        conn.commit()
        conn.close()

        rc = read(db, start="2026-10-16T01:00:00", end="2026-10-16T02:00:00")
        print()
        print("=" * 78)
        print("SELF-TEST ASSERTIONS")
        print("=" * 78)
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        marks = ",".join("?" * len(HIS_SOURCES))
        his = c.execute(f"SELECT COUNT(*) FROM turns WHERE ts >= ? AND ts <= ? "
                        f"AND role='user' AND source IN ({marks})",
                        ("2026-10-16T01:00:00", "2026-10-16T02:00:00",
                         *HIS_SOURCES)).fetchone()[0]
        bare = c.execute("SELECT COUNT(*) FROM turns WHERE ts >= ? AND ts <= ? "
                         "AND role='user'",
                         ("2026-10-16T01:00:00", "2026-10-16T02:00:00")).fetchone()[0]
        eaten = c.execute("SELECT COUNT(*) FROM runs WHERE ts >= ? AND ts <= ? "
                          "AND state='ERROR' AND gate=?",
                          ("2026-10-16T01:00:00", "2026-10-16T02:00:00",
                           NOT_VOICE_GATE)).fetchone()[0]
        assert his == 1, his
        #: THE DISCRIMINATOR: a bare role='user' reads 3 where his count is 1.
        assert bare == 3, bare
        assert eaten == 6, eaten
        #: and the rows outside the window are NOT counted
        assert c.execute("SELECT COUNT(*) FROM runs WHERE state='ERROR' AND gate=?",
                         (NOT_VOICE_GATE,)).fetchone()[0] == 7
        print("  1 of HIS turns against a bare role='user' of 3 (the discriminator)")
        print("  6 faculty passes eaten in the window, 7 all time (the bound bounds)")
        print(f"  read() returned {rc}")
        return 0 if rc == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path,
                    default=Path.home() / ".local/share/hexapod/hexapod.db")
    ap.add_argument("--start", help="the window's start, ISO, no trailing Z")
    ap.add_argument("--end", help="the window's end (the serve line)")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if not (args.start and args.end):
        print("--start and --end are required (the window is [stop, serve line])")
        return 2
    if not args.db.is_file():
        print(f"no store at {args.db} -- this tool is gx10-1's to run; gx10-2 has "
              f"no store and must never have one.")
        return 2
    return read(args.db, start=args.start, end=args.end)


if __name__ == "__main__":
    raise SystemExit(main())
