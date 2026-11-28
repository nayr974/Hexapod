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
  5. `model_gateway` errors BY TIER inside the window against an EQUAL-LENGTH
     control immediately before it -- clause 3 of the window-cost rule, which
     this file did not answer until 308 and which `window_receipt.sh` had no
     read of either. The `json` column is unwrapped for the double-encoded
     rows and `json_type(json)` is printed as the control for that shape.

**WHAT "193 STEP 7 AS LANDED" MEANT, AND WHAT IT DID NOT (308, 2026-10-29).**
Until this change the tool answered TWO of the window-cost rule's three
clauses -- his turns, and ERROR runs by `runs.gate` and `session_id` -- and
`tools/census.py`'s `window-cost` subcommand delegated here calling that "193
step 7 as landed". `model_gateway` errors by tier had zero reads in this file,
in `census.py` and in `window_receipt.sh`. The phrase named the landing and
was read as naming the rule; the gap is closed here and the wording is not
reused.

Stdlib only; opens the store READ-ONLY through a `file:...?mode=ro` URI; prints
counts and closed names, never a row.
"""
from __future__ import annotations

import argparse
import json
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

#: The ledger source clause 3 of the window-cost rule names (308 step 3).
GATEWAY_SOURCE = "model_gateway"

#: **THE DOUBLE-ENCODING UNWRAP, AND `json_type(json)` IS THE CONTROL FOR IT.**
#: `brain/gateway/ledger.py`'s sink is built with `encode=json.dumps`, so the
#: store is handed a STRING and the column holds a JSON string literal: every
#: `json_extract(json, '$.tier')` over such a row is silently NULL.
#: `json_type(json_extract(json,'$'))` cannot tell the two shapes apart -- it
#: unwraps first and answers `object` for both -- so the discriminator is
#: `json_type(json)` directly, `text` on an encoded row and `object` on a plain
#: one (`brain/body/telemetry.py`, trap 2, 2026-09-24). This expression reads
#: BOTH shapes, because the count of each is not a constant and a reader who
#: picks one spelling gets a zero from the other.
UNWRAPPED = ("CASE WHEN json_type(json) = 'text' "
             "THEN json_extract(json, '$') ELSE json END")

#: **A SPECULATIVE START IS NOT AN ERROR (683).** A request the gateway issued
#: speculatively carries `speculative: true`; one that is not adopted has its
#: stream cancelled and its row recorded WITH an error (`CancelledError`). Read
#: as an error, every early start in a window reads as a tier-a engine fault.
#: `json_type(..., '$.speculative')` is 'true' only for a JSON true, so an
#: absent key, a null and a false are all counted as ordinary calls.
NOT_SPECULATIVE = (f"json_type({UNWRAPPED}, '$.speculative') IS NOT 'true'")

#: **THE CONTROL BOUND, AND WHY IT IS NOT `datetime(?, ? || ' days')` (308).**
#:
#: `datetime()` returns a SPACE-separated stamp (`2026-10-15 21:41:03`) and
#: `' '` (0x20) sorts below `'T'` (0x54), so against this column's ISO `T`
#: stamps the bound admits every row from the START OF THAT DAY. The widening
#: is exactly the TIME-OF-DAY of the true bound: zero for a window anchored at
#: midnight, 23:59:59 for one anchored a second before it -- which is why the
#: defect is invisible on the window a reader is most likely to try by hand,
#: and why it is a function here rather than a line at each call site.
#:
#: **NO TRAILING `Z`, AND THAT IS A DEVIATION FROM BRIEF 308's LITERAL
#: SPELLING.** `strftime('%Y-%m-%dT%H:%M:%SZ', ...)` is CLAUDE.md's cutoff
#: recipe for a column whose stamps carry no fraction. These do (12,378 of
#: 12,378 `turns` rows, results 248 section 8.3(e)), and
#: `'2026-10-15T21:41:03.123Z' >= '2026-10-15T21:41:03Z'` is FALSE -- a `Z`
#: bound drops its own boundary second, the trap `census.bounds()` exists to
#: prevent. `%f` keeps the millisecond the column keeps.
CONTROL_BOUND_SQL = "strftime('%Y-%m-%dT%H:%M:%f', ?, ? || ' days')"


def span_days(conn: sqlite3.Connection, lo: str, hi: str) -> float:
    """The window's length in days, in SQLite's own arithmetic."""
    return conn.execute("SELECT julianday(?) - julianday(?)", (hi, lo)).fetchone()[0]


def control_bound(conn: sqlite3.Connection, anchor: str, days: float) -> str:
    """`anchor` minus `days`, as an ISO `T` stamp this column can be compared to.

    **IT REFUSES RATHER THAN RETURNS A SPACE-SEPARATED STAMP.** Naming a fault
    family does not inoculate; only an assertion at the site does. If the
    spelling above is ever edited back to `datetime()`, or to anything whose
    separator is not `T`, this raises here instead of quietly widening every
    control drawn through it -- which is exactly how the defect 308 repairs
    survived a receipt, a results file and a month of use.
    """
    stamp = conn.execute(f"SELECT {CONTROL_BOUND_SQL}",
                         (anchor, f"-{days}")).fetchone()[0]
    if not isinstance(stamp, str) or "T" not in stamp or " " in stamp:
        raise SystemExit(
            f"window_cost: the control bound is not an ISO T stamp: {stamp!r}. "
            f"A space-separated stamp sorts BELOW every 'T' stamp of the same "
            f"day, so the control would silently span back to that day's 00:00.")
    return stamp


def q(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[tuple]:
    print(f"  query: {sql}")
    if params:
        print(f"  params: {params}")
    return conn.execute(sql, params).fetchall()


def errors_by_tier(conn: sqlite3.Connection, lo: str, hi: str,
                   *, closed: bool) -> tuple[list[tuple], int, list[tuple]]:
    """Clause 3 of the window-cost rule: `model_gateway` errors by tier.

    Returns (errors by tier, all gateway rows in the interval, the
    `json_type(json)` shape census over them).

    **THE UPPER BOUND IS A PARAMETER BECAUSE THE TWO INTERVALS DO NOT SHARE
    ONE.** This tool's window is CLOSED (`ts <= hi`, results 248 section
    8.4(B) against `census.py`'s half-open five); an equal-length control
    written the same way would count a row sitting exactly on `lo` in BOTH
    intervals -- a control population CONTAINING the rows it controls for.
    The control is therefore half-open at its top and says so in the output.

    **THE PREDICATE IS INDEX-USING AND THE PLAN IS PINNED.** `source` and `ts`
    are the two columns of `ledger_source_ts`, and they are compared bare; the
    JSON accessors sit in the SELECT and in a residual clause where they cannot
    cost the index. `tests/test_window_cost.py` reads `EXPLAIN QUERY PLAN` and
    asserts that index by name, because an accessor hoisted into the leading
    predicate would turn this into a scan of the largest table in the store and
    nothing in the output would say so.
    """
    bound = "<=" if closed else "<"
    where = f"source = ? AND ts >= ? AND ts {bound} ?"
    params = (GATEWAY_SOURCE, lo, hi)
    by_tier = q(conn, f"SELECT COALESCE(json_extract({UNWRAPPED}, '$.tier'), "
                      f"'(null or absent)'), COUNT(*) FROM ledger WHERE {where} "
                      f"AND json_extract({UNWRAPPED}, '$.error') IS NOT NULL "
                      f"AND {NOT_SPECULATIVE} "
                      f"GROUP BY 1 ORDER BY 2 DESC, 1", params)
    total = q(conn, f"SELECT COUNT(*) FROM ledger WHERE {where}", params)[0][0]
    shapes = q(conn, f"SELECT json_type(json), COUNT(*) FROM ledger WHERE {where} "
                     f"GROUP BY 1 ORDER BY 2 DESC", params)
    return by_tier, total, shapes


def speculative_not_adopted(conn: sqlite3.Connection, lo: str, hi: str,
                            *, closed: bool) -> int:
    """The errored rows `errors_by_tier` leaves out: speculative starts (683).

    A non-adopted speculation's stream is cancelled and its row carries an
    error (`CancelledError`), but nothing failed -- the turn was answered by
    another call. Counted HERE, on the same bounds and the same index-using
    predicate, so the exclusion is a named line and never a silent drop.
    """
    bound = "<=" if closed else "<"
    return q(conn, f"SELECT COUNT(*) FROM ledger WHERE source = ? AND ts >= ? "
                   f"AND ts {bound} ? "
                   f"AND json_extract({UNWRAPPED}, '$.error') IS NOT NULL "
                   f"AND NOT {NOT_SPECULATIVE}",
             (GATEWAY_SOURCE, lo, hi))[0][0]


def _speculative_line(n: int) -> str:
    return f"{n} speculative start(s) not adopted (not errors)"


def _print_tier_block(label: str, by_tier: list[tuple], total: int,
                      shapes: list[tuple], speculative: int = 0) -> int:
    errors = sum(n for _tier, n in by_tier)
    print(f"    {label}")
    print(f"      all {GATEWAY_SOURCE} rows in the interval: {total}")
    shape_line = ", ".join(f"{t or 'NULL'} {n}" for t, n in shapes)
    print(f"      json_type(json) over them: {shape_line or '(none)'}"
          f"   <- 'text' is a DOUBLE-ENCODED row; the unwrap reads both")
    if not by_tier:
        print("      no errored call in the interval")
    for tier, n in by_tier:
        print(f"      tier {tier}: {n}")
    print(f"      {_speculative_line(speculative)}")
    return errors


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
    print(f"5. {GATEWAY_SOURCE.upper()} ERRORS BY TIER, AND AN EQUAL-LENGTH CONTROL")
    print("=" * 78)
    #: CLAUSE 3 OF THE WINDOW-COST RULE, AND IT WAS NEVER HERE (308; found by
    #: results 248 section 8.3(c) and 8.6.1). The rule reads "his turns inside
    #: [stop, serve line] against ERROR runs by `runs.gate` and `session_id`
    #: AND `model_gateway` errors by tier, with queries and an equal-length
    #: control". Sections 2 and 3 answered the first two; this file and
    #: `window_receipt.sh` had ZERO reads of the third, so `census.py
    #: window-cost` was delegating to a tool that answered two clauses of
    #: three while 248's wording called it "193 step 7 as landed".
    #:
    #: THE CONTROL IS AN INTERVAL, NOT AN ALL-TIME COUNT. Sections 2 to 4 are
    #: controlled against all time, which answers "is this predicate dead".
    #: The rule asks something else of this clause: whether the window's tier
    #: errors are MORE than the same stretch of ordinary time immediately
    #: before it, which only an equal-length interval answers.
    days = span_days(conn, lo, hi)
    before = control_bound(conn, lo, days)
    print(f"    window   [{lo}, {hi}]  (closed)  span {days:.6f} d "
          f"= {days * 86400.0:.1f} s")
    print(f"    control  [{before}, {lo})  (half-open at the top, so no row "
          f"is in both)")
    w_tier, w_total, w_shapes = errors_by_tier(conn, lo, hi, closed=True)
    c_tier, c_total, c_shapes = errors_by_tier(conn, before, lo, closed=False)
    w_spec = speculative_not_adopted(conn, lo, hi, closed=True)
    c_spec = speculative_not_adopted(conn, before, lo, closed=False)
    tier_errors = _print_tier_block("IN THE WINDOW:", w_tier, w_total, w_shapes,
                                    w_spec)
    c_errors = _print_tier_block("IN THE EQUAL-LENGTH CONTROL BEFORE IT:",
                                 c_tier, c_total, c_shapes, c_spec)
    if w_total == 0 and c_total == 0:
        print(f"    *** NO {GATEWAY_SOURCE} ROW IN EITHER INTERVAL: the zero "
              f"above is an ABSENCE of calls, not an absence of errors. ***")
    elif tier_errors == 0 and c_errors == 0:
        print("    neither interval errored: a reading, and the row counts "
              "above are the non-zero control that makes it one")

    print()
    print("=" * 78)
    print("6. THE CONTROLS, so a zero above is a reading and not a dead query")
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
    print("7. THE COST LINE")
    print("=" * 78)
    print(f"    window [{start}, {end}]: {his} of HIS turns, "
          f"{eaten} faculty pass(es) eaten at gate {NOT_VOICE_GATE}"
          + (f" ({by_session[0][0]} {by_session[0][1]})" if by_session else "")
          + f", {tier_errors} {GATEWAY_SOURCE} error(s) by tier"
          + (" (" + ", ".join(f"{t} {n}" for t, n in w_tier) + ")"
             if w_tier else "")
          + f" against {c_errors} in the equal-length control before it")
    print(f"    window: {_speculative_line(w_spec)}; "
          f"control: {_speculative_line(c_spec)}")
    print("    His turns, the faculty's passes and the tier errors are THREE "
          "DIFFERENT populations and all three are the window's cost; a line "
          "naming only the first read '0' while a faculty's whole hourly "
          "budget went into a dead engine.")
    return 0


def self_test() -> int:
    """A seeded store, because this box has none and must never have one.

    Built so a wrong reader and a right one differ: the window holds one of HIS
    turns and two social ones (a bare `role='user'` reads 3), six inner-life
    ERROR passes at the not-voice gate, one voice ERROR at another gate, and
    rows OUTSIDE the window that must not be counted.

    **308 ADDS ONE ERROR PER TIER, AND THE TIER-`a` ONE IS DOUBLE-ENCODED.**
    `model_gateway` rows hold `json` as a JSON-encoded STRING on this box, so a
    fixture of plain objects would agree with a reader that never unwraps --
    the "chosen where the old reader and the new one agree" fault. The errored
    tier-`a` call is written the way the live sink writes it (`json.dumps`
    twice) and the tier-`b` and `embed` ones as plain objects, so the table is
    only right if BOTH shapes are read. A non-errored call sits in the window
    too, and one errored call sits in the equal-length control before it.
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
        conn.execute("CREATE TABLE ledger (id INTEGER PRIMARY KEY, ts TEXT, "
                     "writer TEXT, source TEXT, json TEXT)")
        #: THE LIVE SINK'S OWN SHAPE for the first row: `store_ledger_sink` is
        #: built with `encode=json.dumps` and the store encodes again, so the
        #: column holds a JSON string literal. `json.dumps(json.dumps(...))`
        #: reproduces it exactly rather than approximating it.
        double = json.dumps(json.dumps(
            {"tier": "a", "method": "chat", "error": "TierUnavailable"}))
        plain = [json.dumps(r) for r in (
            {"tier": "b", "method": "chat", "error": "HTTPStatusError"},
            {"tier": "embed", "method": "embed", "error": "DeadlinePassed"},
            {"tier": "a", "method": "chat", "error": None},
        )]
        gateway = [(f"{t}05:00", double),
                   (f"{t}06:00", plain[0]),
                   (f"{t}07:00", plain[1]),
                   (f"{t}08:00", plain[2]),
                   #: the equal-length control interval, [00:00:00, 01:00:00)
                   ("2026-10-16T00:30:00", json.dumps(
                       {"tier": "a", "method": "chat", "error": "TierUnavailable"})),
                   ("2026-10-16T00:31:00", json.dumps(
                       {"tier": "a", "method": "chat", "error": None})),
                   #: and outside both, which neither count may reach
                   ("2026-10-16T09:20:00", json.dumps(
                       {"tier": "b", "method": "chat", "error": "HTTPStatusError"}))]
        conn.executemany("INSERT INTO ledger (ts, writer, source, json) "
                         "VALUES (?, 'model_gateway', 'model_gateway', ?)", gateway)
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
        #: 308, CLAUSE 3. One error per tier in the window, one in the control.
        w_tier, w_total, w_shapes = errors_by_tier(
            c, "2026-10-16T01:00:00", "2026-10-16T02:00:00", closed=True)
        c_tier, c_total, _c_shapes = errors_by_tier(
            c, "2026-10-16T00:00:00", "2026-10-16T01:00:00", closed=False)
        assert dict(w_tier) == {"a": 1, "b": 1, "embed": 1}, w_tier
        #: THE UNWRAP IS LOAD-BEARING: tier `a`'s row is double-encoded, so a
        #: reader that calls `json_extract(json,'$.tier')` straight reads it as
        #: `(null or absent)` and this comparison is how that shows.
        assert "(null or absent)" not in dict(w_tier), w_tier
        assert w_total == 4 and dict(w_shapes) == {"text": 1, "object": 3}, (
            w_total, w_shapes)
        assert dict(c_tier) == {"a": 1} and c_total == 2, (c_tier, c_total)
        #: 308, THE BOUND ITSELF, on an anchor with a time of day -- the
        #: fixture's own window is anchored on the hour, where the defect is
        #: invisible, so the arm that must SEE it carries its own anchor.
        anchor, days = "2026-10-22T21:41:03", 7.0
        fixed = control_bound(c, anchor, days)
        buggy = c.execute("SELECT datetime(?, ? || ' days')",
                          (anchor, f"-{days}")).fetchone()[0]
        assert fixed == "2026-10-15T21:41:03.000", fixed
        assert buggy == "2026-10-15 21:41:03", buggy
        assert "2026-10-15T00:00:00.000Z" >= buggy, "the space bound admits the day"
        assert not ("2026-10-15T00:00:00.000Z" >= fixed), "the T bound does not"

        print("  1 of HIS turns against a bare role='user' of 3 (the discriminator)")
        print("  6 faculty passes eaten in the window, 7 all time (the bound bounds)")
        print("  one model_gateway error per tier (a, b, embed) in the window, "
              "1 in the equal-length control; tier a's row double-encoded")
        print(f"  the control bound is {fixed!r}, where datetime() gives "
              f"{buggy!r} and admits that whole day")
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
