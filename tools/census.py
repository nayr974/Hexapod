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
* `window-cost` is `tools/window_cost.py`'s `read()`. **248's brief asked for
  this read "as landed"; it is landed as a tool, so the subcommand is a
  delegation and not a re-implementation.** Re-typing its SQL here would have
  been exactly the fault 248 exists to end, committed by 248 itself.

  **AND "AS LANDED" WAS TWO CLAUSES SHORT OF THE RULE IT SERVES, UNTIL 308.**
  The window-cost rule names three populations -- his turns, ERROR runs by
  `runs.gate` and `session_id`, and `model_gateway` errors by tier, each with
  an equal-length control. What landed with 193 step 7 answered the first two;
  the third had ZERO reads in `window_cost.py`, in this file and in
  `window_receipt.sh` (results 248 section 8.3(c)). 308 gave the tool the
  third clause, so the delegation now covers the rule; the phrase "193 step 7
  as landed" is not reused, because it named a landing and was read as naming
  the rule.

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
    #:
    #: **ITS BOUND WAS `datetime(?, ? || ' days')` AND THE INTERVAL WAS NOT
    #: EQUAL (308).** That returns a SPACE-separated stamp and `' '` sorts
    #: below `'T'`, so against this column's ISO `T` stamps the bound admitted
    #: every row from the START of that day: on the one run in the record
    #: (`bench/248/turns.txt`, `('2026-10-22T21:41:03', '-7.0')`) "the
    #: preceding equal interval" spanned 7 d 21 h 41 m 03 s. The bound is now
    #: `window_cost.control_bound`, which both tools import so there is ONE
    #: spelling, and which REFUSES a stamp that is not ISO `T`.
    #:
    #: **AND THE TWO BOUNDS PRINT BESIDE THE COUNT** (308 step 2). The count
    #: alone was readable as 7 days for a month because nothing in the output
    #: said which interval produced it; an instrument of record states its
    #: window.
    print("  control (the equal-length interval before this one):")
    span = q(db, "select julianday(?) - julianday(?)", (hi, lo))[0][0]
    before = wc.control_bound(db, lo, span)
    prior = q(db, """
        select count(*) from turns where role='user'
        and ts >= ? and ts < ?
    """, (before, lo))[0][0]
    print(f"    control interval [{before}, {lo})  span {span:.6f} d "
          f"= {span * 86400.0:.1f} s, the window's own span")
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


# ------------------------------------------------------------------- --check


#: The `--check` fixture's shape. A stamp every six hours at a UNIFORM density
#: across both intervals, so "the control equals the window" is a property of
#: the BOUND and not of the data: any difference the check prints is the bound
#: widening, with nothing else that could have produced it.
CHECK_STEP_HOURS = 6
#: ANCHORED OFF MIDNIGHT ON PURPOSE. The widening is exactly the TIME OF DAY of
#: the true control bound, so a window anchored at 00:00:00 reproduces NOTHING
#: and a check built on one would have gone green over the defect. 21:41:03 is
#: the anchor of the one run in the record (`bench/248/turns.txt`).
CHECK_ANCHOR = "21:41:03"


def check() -> int:
    """Prove the control bound on a store built in memory, and PRINT ITS TWO
    BOUNDS AS ISO BESIDE THE COUNT (308 step 2).

    **IT NEEDS NO STORE, WHICH IS THE POINT ON THIS BOX.** gx10-2 has no
    `hexapod.db` and must never have one, so until 308 nothing here could be
    exercised where the tool is maintained: the defect was found on gx10-1's
    live store and could only have been found there. This builds its own
    subject, in memory, and prints the pre-fix count beside the fixed one so a
    reader sees the overstatement rather than being told about it.
    """
    import datetime as _dt

    #: THE DATES ARE DERIVED FROM THE ROWS THIS SEEDS, never from the calendar:
    #: a date literal in a check that `make test` drives is a fuse (248, and the
    #: four calendar findings `tests/test_census.py` already carries).
    end = _dt.datetime.fromisoformat(f"2026-10-29T{CHECK_ANCHOR}")
    lo = end - _dt.timedelta(days=7)
    first = (lo - _dt.timedelta(days=7)).replace(hour=0, minute=0, second=0)
    db = sqlite3.connect(":memory:")
    db.execute("create table turns (id integer primary key, ts text, "
               "role text, source text)")
    at, rows = first, []
    while at <= end:
        rows.append((at.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "user", "voice"))
        at += _dt.timedelta(hours=CHECK_STEP_HOURS)
    db.executemany("insert into turns (ts, role, source) values (?,?,?)", rows)
    db.commit()
    start_iso, end_iso = lo.isoformat(), end.isoformat()
    print(f"CHECK: {len(rows)} role='user' rows, one every {CHECK_STEP_HOURS} h, "
          f"from {rows[0][0]} -- a UNIFORM density across both intervals")
    turns(db, start_iso, end_iso)

    span = db.execute("select julianday(?) - julianday(?)",
                      (end_iso, start_iso)).fetchone()[0]
    before = wc.control_bound(db, start_iso, span)
    fixed = db.execute("select count(*) from turns where role='user' "
                       "and ts >= ? and ts < ?", (before, start_iso)).fetchone()[0]
    window = db.execute("select count(*) from turns where role='user' "
                        "and ts >= ? and ts < ?", (start_iso, end_iso)).fetchone()[0]
    #: THE PRE-FIX SPELLING, RUN HERE ON PURPOSE. A fix whose test never drives
    #: the broken branch pins nothing; this is the one place the old bound still
    #: executes, and it executes so the two numbers can be printed together.
    stale = db.execute("select datetime(?, ? || ' days')",
                       (start_iso, f"-{span}")).fetchone()[0]
    over = db.execute("select count(*) from turns where role='user' "
                      "and ts >= ? and ts < ?", (stale, start_iso)).fetchone()[0]
    print()
    print("  THE BOUND, BOTH SPELLINGS, ON THE SAME SEEDED ROWS:")
    print(f"    window            [{start_iso}, {end_iso})            {window}")
    print(f"    control (fixed)   [{before}, {start_iso})    {fixed}")
    print(f"    control (pre-fix) [{stale}, {start_iso})     {over}"
          f"   <- a SPACE, so it reaches back to that day's 00:00")
    pct = 100.0 * (over - fixed) / fixed if fixed else float("nan")
    print(f"    the pre-fix control overstates by {over - fixed} rows, {pct:.1f}%")
    ok = (fixed == window) and (over > fixed) and ("T" in before) and (" " not in before)
    print(f"  {'OK' if ok else 'FAILED'}: the control equals the window at an "
          f"equal seeded density, and the pre-fix bound does not")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="census.py",
        description="the reads every task repeats, each with its query, "
                    "its denominator and a control")
    ap.add_argument("--store",
                    help="the brain's store (read-only; required, never derived)")
    ap.add_argument("--start", help="window start, ISO")
    ap.add_argument("--end", help="window end, ISO")
    ap.add_argument("subcommand", nargs="?",
                    choices=("turns", "gates", "presence", "window-cost",
                             "nightly", "events"))
    ap.add_argument("--source", default="perception",
                    help="for `events`: the ledger source to census")
    ap.add_argument("--check", action="store_true",
                    help="prove the control bound on a store built in memory, "
                         "printing the control interval's two ISO bounds "
                         "beside its count; needs no store")
    a = ap.parse_args(argv)

    if a.check:
        return check()
    #: THE THREE ARE REQUIRED FOR EVERY SUBCOMMAND and are checked here rather
    #: than by `required=True`, so `--check` can run on a box with no store.
    missing = [n for n in ("store", "start", "end") if not getattr(a, n)]
    if missing or not a.subcommand:
        print("census: --store, --start, --end and a subcommand are required "
              "(or --check alone); missing: "
              + ", ".join(["--" + m for m in missing]
                          + ([] if a.subcommand else ["subcommand"])))
        return 2

    if a.subcommand == "window-cost":
        #: DELEGATED, NOT RE-IMPLEMENTED. `window_cost.read` prints its own
        #: queries and returns an exit code; 193 step 7 has one owner.
        print("WINDOW-COST: delegating to tools/window_cost.py (the window-cost "
              "rule's three clauses -- his turns, ERROR runs by gate and "
              "session_id, and model_gateway errors by tier, each with a "
              "control; the third landed with 308, 2026-10-29. This file does "
              "not re-spell its SQL)")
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
