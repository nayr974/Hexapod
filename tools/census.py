#!/usr/bin/env python3
"""248: one census tool for the reads every task repeats.

Both boxes have been spawning an agent for reads that are a handful of SQL
queries, and each agent re-derives the filters from the rules file. Each
re-derivation is a chance to retype a filter a tracked tool already holds
(the 2026-10-14 rule: **a check a tracked tool can already answer is not
retyped**), and each agent costs a context. This is that tool.

WHAT THIS FILE DOES NOT SPELL, AND WHY THAT IS THE POINT
--------------------------------------------------------
Two of the six reads already exist in tracked tools, and this file CALLS
them rather than re-deriving them:

* the turn-source classification is `tools/quiet_gate.py`'s
  `source_bucket`, with its `TURN_SOURCES` / `RYAN_SOURCES` /
  `OVERHEARD_SOURCES` / `ROBOT_SOURCES`. A value a later migration appends
  to the schema CHECK lands in NO bucket and reads `UNCLASSIFIED` here, by
  that module's own design.
* `window-cost` is `tools/window_cost.py`'s `read()`, which is 193 step 7 as
  landed. **The brief asked for this read "as landed"; it is landed as a
  tool, so the subcommand is a delegation and not a re-implementation.**
  Re-typing its SQL here would have been exactly the fault 248 exists to
  end, committed by 248 itself.

**A NAME THREE COMPONENTS SPELL IS SPELLED THREE WAYS, AND THIS FILE ADDS NO
FOURTH.** `("voice", "web")` -- his channels -- is independently spelled at
`brain/src/brain/row_keys.py` (`HIS_TURN_SOURCES`), at `tools/quiet_gate.py`
(`RYAN_SOURCES`, a slice of `TURN_SOURCES`, whose own comment says "there is
no second copy anywhere") and at `tools/window_cost.py` (`HIS_SOURCES`, a
bare literal). Recorded in results 248 rather than repaired here: two of the
three are outside this brief's named files. `tests/test_census.py` pins all
three equal, so the next divergence is loud instead of silent.

WHAT IT NEVER PRINTS
--------------------
Keys are selected BY NAME. No subcommand selects a `json` column whole, a
transcript, a `turn_cut.partial`, a `tts_trace.$.clauses`, or a `state` key
under `curiosity.` -- CLAUDE.md's text-bearing list, and its rule that a
`state` census counts BY PREFIX. There is no redaction helper in the tree to
reuse (looked for, 2026-10-25: none exists), so the discipline here is
selection by name at every call site, and a test that scans this tool's own
output for a text-bearing value.

Counts print with their `json_type` wherever a JSON accessor is involved, so
an absent key and a JSON null are never folded together -- 281's census found
`last_noted` null on 12 of 12 where "absent" would have been a different
finding, and 249's `attempts` reads 0 when absent.

Read-only (`?mode=ro`), stdlib only, `/usr/bin/python3`. It never writes, and
it cannot create the store it is pointed at.

    tools/census.py --store PATH turns --start ISO --end ISO
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import quiet_gate as qg  # noqa: E402
import window_cost as wc  # noqa: E402

#: CLAUDE.md's text-bearing list, for the test that scans this tool's output.
#: Named here so the list has one home a test can import.
TEXT_BEARING = ("turn_cut.partial", "tts_trace.$.clauses")

#: The `state` key prefix whose KEYS carry his content: a census counts by
#: prefix, never by key (CLAUDE.md; decision 107 withdrew the privacy reading
#: and the token reading stands).
STATE_CONTENT_PREFIX = "curiosity."


def connect(store: Path) -> sqlite3.Connection:
    """Read-only, by URI, so this can never create what it is looking for."""
    path = Path(store).expanduser()
    if not path.is_file():
        raise SystemExit(f"census: no store at {path}")
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def q(db: sqlite3.Connection, sql: str, params: tuple = ()) -> list[tuple]:
    """Run it and PRINT it. Every figure this tool prints shows its query."""
    print(f"  query: {' '.join(sql.split())}")
    if params:
        print(f"  params: {params}")
    return db.execute(sql, params).fetchall()


def bounds(start: str, end: str) -> tuple[str, str]:
    """**THE TRAILING `Z` IS STRIPPED, and that is not cosmetic.**

    `ts` is ISO with a `T` and no zone suffix, so a bound written `...:00Z`
    drops every row in its own boundary second: `.` sorts below `Z`, so
    `'2026-10-25T10:00:00.123' < '2026-10-25T10:00:00Z'` is true and the row
    is excluded from a window that names it. `window_cost.py` strips for the
    same reason and says so; this is the second place that rule has to hold,
    which is why it is a named function and not two `.rstrip()` calls.
    """
    return start.rstrip("Z"), end.rstrip("Z")


def table(rows: list[tuple], headers: tuple[str, ...]) -> None:
    if not rows:
        print("    (no rows)")
        return
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows))
              for i, h in enumerate(headers)]
    #: `strict=True` DELIBERATELY. A query whose column count stops matching
    #: its headers is a bug in this file, and the loud failure is the one
    #: worth having: silent truncation would print a table whose columns are
    #: labelled with somebody else's names.
    print("    " + "  ".join(str(h).ljust(w)
                             for h, w in zip(headers, widths, strict=True)))
    for row in rows:
        print("    " + "  ".join(str(c).ljust(w)
                                 for c, w in zip(row, widths, strict=True)))


def denominator(db: sqlite3.Connection, sql: str, params: tuple, label: str) -> int:
    """The population the figure above is a part of, printed as its own query.

    A count with no denominator is the shape 269 found four times in one
    console: a numerator presented as if it were a rate.
    """
    total = q(db, sql, params)[0][0]
    print(f"  denominator ({label}): {total}")
    return total


# ------------------------------------------------------------------- turns


def turns(db: sqlite3.Connection, start: str, end: str) -> None:
    lo, hi = bounds(start, end)
    print(f"TURNS by day and source  [{lo}, {hi}]")
    print(f"  buckets from quiet_gate: his={qg.RYAN_SOURCES} "
          f"overheard={qg.OVERHEARD_SOURCES} robot={qg.ROBOT_SOURCES}")
    rows = q(db, """
        select substr(ts, 1, 10) as day, source, count(*)
        from turns where role='user' and ts >= ? and ts < ?
        group by day, source order by day, source
    """, (lo, hi))
    #: The bucket is the CLASSIFIER'S answer, not a re-derivation: an
    #: UNCLASSIFIED row here means a migration appended a source and nobody
    #: widened `quiet_gate`'s slices, which is that module's loud failure.
    table([(day, src if src is not None else "NULL",
            qg.source_bucket(src), n) for day, src, n in rows],
          ("day", "source", "bucket", "rows"))
    denominator(db, "select count(*) from turns where role='user'", (),
                "all role='user' turns, all time")
    #: THE CONTROL: the same query one window-length earlier. A zero in the
    #: window is only a finding beside a non-zero somewhere.
    print("  control (the equal-length interval before this one):")
    span = q(db, "select julianday(?) - julianday(?)", (hi, lo))[0][0]
    prior = q(db, """
        select count(*) from turns where role='user'
        and ts >= datetime(?, ? || ' days') and ts < ?
    """, (lo, f"-{span}", lo))[0][0]
    print(f"    role='user' turns in the preceding equal interval: {prior}")


# ------------------------------------------------------------------- gates


def gates(db: sqlite3.Connection, start: str, end: str) -> None:
    lo, hi = bounds(start, end)
    print(f"GATES  source='gateway', $.kind='gate'  [{lo}, {hi}]")
    #: **THE KEY LIST FIRST**, as the brief asks: names only, never values,
    #: so a reader knows what is countable before a count is quoted at them.
    #: EVERY COLUMN IS QUALIFIED, because `json_each` exposes a `json`
    #: column of its own and an unqualified `json` here is ambiguous --
    #: sqlite says so rather than guessing, which is the good case.
    keys = q(db, """
        select distinct k.key from ledger, json_each(ledger.json) as k
        where ledger.source='gateway'
          and json_extract(ledger.json, '$.kind')='gate'
          and ledger.ts >= ? and ledger.ts < ? order by k.key
    """, (lo, hi))
    print(f"  keys present ({len(keys)}): {', '.join(k[0] for k in keys) or '(none)'}")
    rows = q(db, """
        select json_extract(json, '$.gate'),
               json_extract(json, '$.admit'),
               json_extract(json, '$.reason'),
               json_type(json, '$.modes'),
               count(*)
        from ledger where source='gateway'
          and json_extract(json, '$.kind')='gate' and ts >= ? and ts < ?
        group by 1, 2, 3, 4 order by 5 desc
    """, (lo, hi))
    table(rows, ("gate", "admit", "reason", "json_type($.modes)", "rows"))
    denominator(db, """
        select count(*) from ledger where source='gateway' and ts >= ? and ts < ?
    """, (lo, hi), "all gateway rows in the window")


# ---------------------------------------------------------------- presence


def presence(db: sqlite3.Connection, start: str, end: str) -> None:
    lo, hi = bounds(start, end)
    print(f"PRESENCE  person.enter / person.leave per hour  [{lo}, {hi}]")
    rows = q(db, """
        select substr(ts, 1, 13) as hour,
               json_extract(json, '$.event'),
               json_extract(json, '$.rung'),
               json_type(json, '$.rung'),
               count(*)
        from ledger where source='perception'
          and json_extract(json, '$.event') in ('person.enter', 'person.leave')
          and ts >= ? and ts < ?
        group by 1, 2, 3, 4 order by 1, 2
    """, (lo, hi))
    table(rows, ("hour", "event", "rung", "json_type($.rung)", "rows"))
    denominator(db, """
        select count(*) from ledger where source='perception' and ts >= ? and ts < ?
    """, (lo, hi), "all perception rows in the window")


# ------------------------------------------------------------------ nightly


def nightly(db: sqlite3.Connection, start: str, end: str) -> None:
    lo, hi = bounds(start, end)
    print(f"NIGHTLY  jobs legs by last_status  [{lo}, {hi}]")
    #: `jobs` is KEYED, one row per job, NOT a run history
    #: (`brain/src/brain/scheduler/ledger.py`), so this counts the CURRENT
    #: state of each leg and cannot look further back than its last run.
    #: Said on the output, because a reader who thinks this is a history
    #: will read "2 error" as two failures rather than two legs currently
    #: holding an error.
    print("  NOTE: `jobs` is keyed, one row per job, not a run history --")
    print("        each count is a leg's CURRENT state, not an event count.")
    rows = q(db, """
        select last_status, count(*) from jobs
        where key like 'nightly:%' and substr(key, -10) >= ? and substr(key, -10) <= ?
        group by last_status order by 2 desc
    """, (lo[:10], hi[:10]))
    table(rows, ("last_status", "legs"))
    denominator(db, "select count(*) from jobs where key like 'nightly:%'", (),
                "all nightly legs, all dates")


# ------------------------------------------------------------------- events


def events(db: sqlite3.Connection, start: str, end: str, source: str) -> None:
    lo, hi = bounds(start, end)
    print(f"EVENTS  $.event census over source={source!r}  [{lo}, {hi}]")
    #: **THE NULL BUCKET PRINTS FIRST**, as the brief asks, and with its
    #: `json_type` beside it so an ABSENT key and a JSON null are two rows
    #: and not one. A census that folds them reports a shape the store does
    #: not have.
    rows = q(db, """
        select coalesce(json_extract(json, '$.event'), '(NULL or absent)'),
               json_type(json, '$.event'), count(*)
        from ledger where source=? and ts >= ? and ts < ?
        group by 1, 2
        order by (json_type(json, '$.event') is null) desc, 3 desc
    """, (source, lo, hi))
    table(rows, ("$.event", "json_type", "rows"))
    print("  beside it, the $.kind census on the same rows:")
    kinds = q(db, """
        select coalesce(json_extract(json, '$.kind'), '(NULL or absent)'),
               json_type(json, '$.kind'), count(*)
        from ledger where source=? and ts >= ? and ts < ?
        group by 1, 2
        order by (json_type(json, '$.kind') is null) desc, 3 desc
    """, (source, lo, hi))
    table(kinds, ("$.kind", "json_type", "rows"))
    denominator(db, "select count(*) from ledger where source=? and ts >= ? and ts < ?",
                (source, lo, hi), f"all {source} rows in the window")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="census.py",
        description="the reads every task repeats, each with its query, "
                    "its denominator and a control")
    ap.add_argument("--store", required=True,
                    help="the brain's store (read-only; required, never derived)")
    ap.add_argument("--start", required=True, help="window start, ISO")
    ap.add_argument("--end", required=True, help="window end, ISO")
    ap.add_argument("subcommand",
                    choices=("turns", "gates", "presence", "window-cost",
                             "nightly", "events"))
    ap.add_argument("--source", default="perception",
                    help="for `events`: the ledger source to census")
    a = ap.parse_args(argv)

    if a.subcommand == "window-cost":
        #: DELEGATED, NOT RE-IMPLEMENTED. `window_cost.read` prints its own
        #: queries and returns an exit code; 193 step 7 has one owner.
        print("WINDOW-COST: delegating to tools/window_cost.py (193 step 7 "
              "as landed; this file does not re-spell its SQL)")
        return wc.read(Path(a.store).expanduser(), start=a.start, end=a.end)

    db = connect(Path(a.store))
    try:
        if a.subcommand == "turns":
            turns(db, a.start, a.end)
        elif a.subcommand == "gates":
            gates(db, a.start, a.end)
        elif a.subcommand == "presence":
            presence(db, a.start, a.end)
        elif a.subcommand == "nightly":
            nightly(db, a.start, a.end)
        elif a.subcommand == "events":
            events(db, a.start, a.end, a.source)
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
