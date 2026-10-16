#!/usr/bin/env python3
"""189 step 3: the inner life's REFUSAL DWELL by hour, beside the ENGINE'S LIVENESS.

ONE READ. No design change follows from it in this task -- results 186 section
9b asked whether the engine refuses the inner life most reliably when the
engine is in trouble, which would make the restraint weakest exactly where it
should be strongest, and a design change waits on the answer.

**VERSION 3, 2026-10-16. READ THIS BEFORE BELIEVING ANY HEADER BELOW IT.**
Version 1 measured nothing and said so correctly. Version 2 (`e81c9e0b`) made
the three structural repairs recorded below -- they are KEPT VERBATIM because
they are the diagnosis, not a plan -- and version 3 adds only what version 2
still left implicit:

  a. **THE SWITCH IS NOW PROVED IN THE OUTPUT, NOT ASSERTED IN A COMMENT.**
     Version 2 censused `$.capped` and `$.admission` in two separate GROUP BY
     blocks, each with its own implied denominator. Two censuses side by side
     are not a proof that one key replaced the other: section 0 now counts
     both keys OVER ONE EXPLICIT DENOMINATOR, in one query, so the reader sees
     `capped = n of N` and `admission = 0 of N` with the same N.
  b. **THE UNMEASURABILITY IS NOW PRINTED, UNCONDITIONALLY, ABOVE THE RHO.**
     Version 2 put it in this docstring and in a parenthetical after the
     coefficient. A caveat under a number is read after the number. Section 4A
     prints, on every run, that 189 step 3's question AS FRAMED is not
     measurable from these rows, and names which rho is reported instead.
  c. **THE SELF-TEST CAN NOW FAIL.** Version 2's self-test asserted eight true
     things about a fixture it also built, printed one summary line, and had no
     failing variant -- an instrument nobody had watched report a fault. It
     now prints the fixture's ROW COUNT, prints EVERY assertion with PASS or
     FAIL and a measured-vs-expected pair, returns non-zero on any failure,
     and takes `--break-fixture` with five deliberately wrong fixtures, each
     of which MUST fail. See `BREAKS`.

**WHAT VERSION 3 MEASURED, 2026-10-16, gx10-1, `--periodic-only --min-hours 6`.**
n = 14 hours carrying an inner-life tick, and the dwell-vs-liveness rho is
**+0.291** -- POSITIVE, the OPPOSITE SIGN to the shape 186 section 9b
suspected. Read it with the whole of section 4A in front of it. It is not an
answer to 189 step 3's question, and there is a confound IN THE X-AXIS that is
on its own enough to withhold the sign: three hours (06Z with 50 edges, 07Z
with 15, 15Z with 17) carry episode STARTS with no matching close, so they
contribute a dwell of 0.0 while being the most-refused hours in the window.
`_cap_cleared` keeps `_capped_since` on the task and says it loses the tail
across a restart, and the brain restarted at 2026-10-16T02:11:48Z. The dwell
series is therefore biased DOWNWARD exactly where a restart or a long-running
episode landed -- 33 `cleared` rows close 116 `passes` episodes, so 83 of 149
edges have no measured length at all. A sign read off this run must not be
published as a finding.

**THE VERSION 2 DIAGNOSIS, KEPT.** gx10-1 ran version 1 against the live
store: clean, safe, exit 0, `rho = undefined (no spread)` on both, n = 8. The
refusal is not the result -- it did not hit `--min-hours`. Three structural
causes, none of them an absent population:

  1. **`$.admission` IS WRITTEN BY NO LIVE PATH: 0 of 222 inner-life rows**
     (gx10-1, 2026-10-16; it was 0 of 167 when version 2 measured it on
     2026-10-15, and the DENOMINATOR has moved while the numerator has not --
     which is the only reading that makes the zero mean anything).
     The key is not a misspelling and it is not missing from the writer --
     `inner_life.py:1002` sets it, on the branch where `engine.submit` returns
     `run_id is None`. That branch has never been taken on this store. The
     key exists in the CODE and has no rows, which reads identically to a
     misspelling and is a different fact: it is the ENGINE-refused path, and
     the engine has never refused this faculty. `$.admission` also exists with
     rows on other sources (perception 310, social 142, console 1), which is
     why a census of the WRONG source would have reassured.
     The refusal-bearing key here is **`$.capped`**, present on the rows with
     no `run_id`: **149 of 222** (`'passes'` 116, `'cleared'` 33) beside 73
     with a `run_id`. The two keys PARTITION the population -- **measured as a
     cross-tab and not inferred from the sum**, because 149 + 73 = 222 would
     hold just as well with one row carrying both keys and one carrying
     neither: `GROUP BY (capped IS NOT NULL), (run_id IS NOT NULL)` returns
     exactly TWO cells, `(1,0) 149` and `(0,1) 73`, so no row is in both and
     none in neither (gx10-1,
     2026-10-16; version 2 measured 119 = 101 + 18 against 167 on 2026-10-15,
     which was right when it was written). Version 1 therefore computed a
     refusal rate of 0.0 for every hour and correlated a constant.

  2. **AN HOURLY REFUSAL COUNT IS NOT RECOVERABLE FROM THESE ROWS AT ALL**,
     and the writer says so in capitals: `inner_life.py:956-964` puts
     `self._row(..., capped="passes")` inside `if self._capped_since is None`
     (`:962`) -- ONE ROW PER EPISODE, NOT PER TICK. So 101 episode-starts and
     18 closes describe an unknown number of refused ticks. The counts live in
     `ticks` on the 18 `cleared` rows, written by `_cap_cleared`
     (`inner_life.py:983-990`), and the dwell in its `for_s`. **A per-hour
     COUNT over an edge-driven writer measures CHURN, not refusals** -- the "a
     per-hour rate of an event a detector loop produces is a rate of the loop"
     family. The instrument is DWELL: how many seconds of this hour the
     faculty spent refused.

  3. **`errors` IS STRUCTURALLY ZERO ON THIS STORE AND ALWAYS WILL BE.** tier-a
     `finish_reason` has exactly four values -- `length` 15,945, `stop` 9,932,
     NULL 4,968, `tool_calls` 701 -- and all four are in `HEALTHY_FINISH`. The
     column cannot discriminate, so it is printed with that stated rather than
     left to look like a measured zero.

WHO RUNS THIS. gx10-1, against `~/.local/share/hexapod/hexapod.db`. gx10-2
wrote it and has NO store and must never have one, so it is driven there only
against a SEEDED fixture (`--self-test`). A script published unrun is a claim;
this one is published run-against-a-fixture AND run-against-the-store, whose
findings are folded back in above.

WHAT IT WILL NOT DO
  * **It selects NAMED KEYS, never `json` whole.** Version 1's docstring
    claimed this and version 1's `rows()` was `SELECT ts, json FROM ledger`,
    pulling 27.9 MB of `model_gateway` and 2.8 MB of `route` into Python.
    Nothing printed derived from the payload, so it was not a leak -- but the
    rule is about the SELECT, and a docstring that overstates its script is
    the fault this repo keeps paying for. The projection is
    `json_extract(json_extract(json,'$'), '$.key')`, which resolves BOTH the
    plain and the double-encoded shapes (measured, both ways, offline).
  * Every output is a COUNT, a DURATION or a NAME matched against a closed
    vocabulary. A `capped` or `admission` value that is not in the declared
    set is printed as `<unprintable>` with its length, never verbatim. No
    fixture value is copied from a live row.
  * It opens the database READ-ONLY through a `file:...?mode=ro` URI, alone.
  * It is stdlib only.

WHAT IT PRINTS, IN ORDER
  0. THE SWITCH, PROVED: both keys over one denominator (version 3).
  1. THE CENSUS, NULL BUCKET FIRST, on both sources and both keys, with the
     query PLAN of each read beside it.
  2. THE DENOMINATORS, windowed beside all-time.
  3. THE TABLE, one row per UTC hour THAT CARRIES AN INNER-LIFE TICK -- which
     is not the same as an hour carrying a pass or a cap edge, and version 1
     dropped exactly those hours (live, 07Z had 15 ticks, 0 passes and the
     day's lowest liveness, and did not appear).
  4A. WHAT IS NOT MEASURABLE, unconditionally (version 3).
  4B. THE VERDICT, with n and an explicit refusal below `--min-hours`.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

INNER_LIFE_SOURCE = "route"
INNER_LIFE_EVENT = "mind.inner_life"
GATEWAY_SOURCE = "model_gateway"

#: `finish_reason` values a healthy call ends on. **ALL FOUR VALUES THIS STORE
#: HAS ARE IN HERE** (measured by gx10-1, 2026-10-15), so the error column is
#: structurally zero; it is kept because a NEW value appearing is worth seeing,
#: and the verdict says the column could not discriminate rather than implying
#: a quiet engine.
HEALTHY_FINISH = {"stop", "length", "tool_calls", None}

#: The closed vocabularies. A value outside its set is a NEW shape, printed as
#: its name only if it matches this pattern -- `admission` is not a declared
#: vocabulary anywhere, and version 1 printed `str(payload["admission"])`
#: verbatim. It was absent live so nothing could print, which is luck and not
#: a guard.
CAPPED_VALUES = {"passes", "cleared"}
SAFE_NAME = re.compile(r"^[A-Za-z0-9_.:\-]{1,48}$")

#: The keys each source is read for, BY NAME. This list IS the projection.
IL_KEYS = ("event", "run_id", "capped", "ticks", "for_s", "admission")
GW_KEYS = ("tier", "method", "finish_reason", "periodic")

#: 189 step 3's question, quoted so section 4A cannot drift from it.
THE_QUESTION = ("does the engine refuse the inner life's passes more often in "
                "the hours the engine is itself in trouble?")


def safe(value: object) -> str:
    """A name fit to print, or a shape description. Never the raw value."""
    text = str(value)
    if SAFE_NAME.match(text):
        return text
    return f"<unprintable: {len(text)} chars, not a closed-vocabulary name>"


def projection(keys: tuple[str, ...]) -> str:
    """`json_extract` through the DOUBLE-ENCODED shape, for named keys only.

    `json_extract(json, '$.k')` returns NULL on a row whose `json` column holds
    a JSON-encoded STRING, and **`model_gateway` is now 100 percent that shape
    (53,298 of 53,298, gx10-1, 2026-10-15)**. Results 72's "5.2 percent" was
    5.2 percent OF THE LEDGER when it was written, not of this source, and
    every row written since is double-encoded -- a constant quoted from a
    results file three weeks after it was measured. The inner `json_extract(
    json,'$')` unwraps that; on a plain object row it is the identity.

    **THE PRICE, STATED EXACTLY** (and the first draft of this paragraph
    overstated it, which `plan()` caught on the live run). `ledger_source_event_id`
    is `(source, json_extract(json, '$.event'), id DESC)` -- the OUTER,
    un-unwrapped expression. Its SECOND column is therefore unusable by any
    filter written through this projection, and that is real. Its FIRST column
    is not: the live plan is `SEARCH ledger USING INDEX ledger_source_event_id
    (source=?)` on every read here, so these queries are index SEEKS on
    `source`, not scans of 1.85M rows -- the whole read is 0.89 s wall for
    53,799 gateway rows and 3,406 `route` rows (gx10-1, 2026-10-16).
    The draft said "no filter written through this projection can use it",
    which was wrong about the leading column and would have had a results file
    claim a full scan that never happened. `plan()` prints what actually
    happened rather than leaving this paragraph to be believed.
    """
    return ", ".join(
        f"json_extract(json_extract(json, '$'), '$.{k}') AS {k}" for k in keys)


def plan(conn: sqlite3.Connection, sql: str, params: tuple[object, ...]) -> None:
    """Print the query's PLAN, and FLAG a sort rather than hide one.

    Not an assertion. This script sorts (`ORDER BY id` over a `source`-keyed
    index), so a hard `TEMP B-TREE must be absent` gate here would be a gate
    that fires on correct behaviour -- and a gate that must be disabled is
    worse than no gate. It is printed so a scan of 1.85M rows cannot appear as
    a fast query in a results file.
    """
    try:
        steps = [r[-1] for r in
                 conn.execute("EXPLAIN QUERY PLAN " + sql, params).fetchall()]
    except sqlite3.Error as exc:  # pragma: no cover - a plan is never required
        print(f"    plan: UNAVAILABLE ({exc})")
        return
    for step in steps:
        #: THE NOTE NAMES THE CLAUSE THE PLAN NAMES. The first draft printed
        #: "a SORT, expected here (ORDER BY id over a source index)" against
        #: every TEMP B-TREE, including the GROUP BY ones in `census()`, which
        #: have no `ORDER BY id` in them at all -- an annotation that told the
        #: reader the wrong cause for a line he could read himself.
        note = ""
        if "TEMP B-TREE FOR GROUP BY" in step:
            note = "   <- a SORT for the GROUP BY, expected: the census groups "\
                   "on a json_extract expression, which no index covers"
        elif "TEMP B-TREE FOR ORDER BY" in step:
            note = "   <- a SORT for the ORDER BY, expected: `ORDER BY id` is "\
                   "not the order the source index returns"
        elif "TEMP B-TREE" in step:
            note = "   <- a SORT, cause NOT identified by this annotator"
        elif step.strip().startswith("SCAN ledger"):
            note = "   <- a FULL SCAN of ~1.85M rows, NOT an index seek"
        print(f"    plan: {step}{note}")


def rows(conn: sqlite3.Connection, source: str, keys: tuple[str, ...],
         since: str | None, *, announce: bool = True):
    """Named keys of one source as dicts. `ts` is the store's own column."""
    sql = f"SELECT ts, {projection(keys)} FROM ledger WHERE source = ?"
    params: list[object] = [source]
    if since:
        #: THE BOUND IS WRITTEN TO THE COLUMN'S OWN PRECISION AND WITHOUT A
        #: TRAILING `Z`: `'...41.475Z' < '...41Z'` because `.` sorts below `Z`,
        #: which drops every row in the boundary second.
        #:
        #: **AND IT NOW ACTUALLY EXECUTES.** In version 1 this clause was dead
        #: code: `read()` called `rows(conn, source, None)` and filtered in
        #: Python, so the bound the comment was proud of never ran and the
        #: printed `query:` line never showed it. A comment explaining a clause
        #: that does not execute is worse than no comment.
        sql += " AND ts >= ?"
        params.append(since.rstrip("Z"))
    sql += " ORDER BY id ASC"
    if announce:
        print(f"  query: {sql}   params={tuple(params)}")
        plan(conn, sql, tuple(params))
    for row in conn.execute(sql, params):
        yield str(row[0]), dict(zip(keys, row[1:], strict=True))


def hour(ts: str) -> str:
    return ts[:13].replace(" ", "T") + ":00Z"


def spearman(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3:
        return None

    def rank(vs: list[float]) -> list[float]:
        order = sorted(range(len(vs)), key=lambda i: vs[i])
        out = [0.0] * len(vs)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and vs[order[j + 1]] == vs[order[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                out[order[k]] = avg
            i = j + 1
        return out

    rx, ry = rank(xs), rank(ys)
    n = len(rx)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    dx = sum((a - mx) ** 2 for a in rx) ** 0.5
    dy = sum((b - my) ** 2 for b in ry) ** 0.5
    if dx == 0 or dy == 0:
        return None
    return num / (dx * dy)


def census(conn: sqlite3.Connection, source: str, key: str) -> None:
    sql = (f"SELECT json_extract(json_extract(json, '$'), '{key}') AS k, "
           "COUNT(*) FROM ledger WHERE source = ? "
           "GROUP BY k ORDER BY (k IS NOT NULL), COUNT(*) DESC")
    print(f"  query: {sql}   params=({source!r},)")
    plan(conn, sql, (source,))
    got = conn.execute(sql, (source,)).fetchall()
    if not got:
        print(f"    {source}: NO ROWS AT ALL -- a zero from an empty source, "
              f"not an answer about {key}")
        return
    for k, n in got[:12]:
        label = "NULL (unclassified by this key)" if k is None else safe(k)
        print(f"    {source} {key} = {label}: {n}")
    if got[0][0] is None and got[0][1] > sum(n for _k, n in got[1:]):
        print("    *** THE NULL BUCKET IS THE LARGEST: this census has "
              "classified nothing. A second key is needed. ***")


def prove_the_switch(conn: sqlite3.Connection) -> dict[str, int]:
    """`$.capped` and `$.admission` counted OVER ONE DENOMINATOR, in one query.

    **WHY A SINGLE QUERY AND NOT TWO CENSUSES.** Version 2 printed a GROUP BY
    on each key. Each was correct; neither was a proof, because a reader
    comparing two blocks has to supply the shared denominator himself, and the
    denominator is the whole claim -- `admission = 0` means nothing without the
    N it is 0 of, and `0 of 0` (an absent population) and `0 of 167` (a live
    population that never took that branch) are different findings that print
    the same way.
    """
    j = "json_extract(json, '$')"
    sql = (
        "SELECT COUNT(*) AS n,"
        f" SUM(json_extract({j}, '$.capped') IS NOT NULL) AS capped,"
        f" SUM(json_extract({j}, '$.admission') IS NOT NULL) AS admission,"
        f" SUM(json_extract({j}, '$.run_id') IS NOT NULL) AS run_id,"
        f" SUM(json_extract({j}, '$.for_s') IS NOT NULL) AS for_s"
        " FROM ledger WHERE source = ?"
        f" AND json_extract({j}, '$.event') = ?")
    params = (INNER_LIFE_SOURCE, INNER_LIFE_EVENT)
    print(f"  query: {sql}   params={params}")
    plan(conn, sql, params)
    n, capped, admission, run_id, for_s = conn.execute(sql, params).fetchone()
    got = {"n": n or 0, "capped": capped or 0, "admission": admission or 0,
           "run_id": run_id or 0, "for_s": for_s or 0}
    print(f"    the denominator: {got['n']} rows with "
          f"$.event = {INNER_LIFE_EVENT} on source = {INNER_LIFE_SOURCE}")
    for key in ("capped", "admission", "run_id", "for_s"):
        print(f"    ${key:<10} present on {got[key]:>6} of {got['n']} rows")
    if got["n"] == 0:
        print("    *** THE DENOMINATOR IS ZERO. Every count above is ABSENT, "
              "not zero: there is no population to be present on. ***")
    elif got["admission"] == 0:
        print("    => THE SWITCH IS PROVED: $.admission is on 0 of "
              f"{got['n']} rows, so version 1's refusal rate was a constant "
              "0.0 by construction. $.capped carries the refusals.")
        print("       $.admission is NOT absent from the WRITER -- "
              "inner_life.py:1002 sets it when engine.submit returns "
              "run_id=None. That branch has never been taken here, which is a "
              "fact about the engine, not a typo.")
    else:
        print(f"    => $.admission now has {got['admission']} row(s), which is "
              "NEW on this store: the engine has refused this faculty for the "
              "first time. Read those rows before trusting the table below.")
    return got


def read(db: Path, *, since: str | None, warm_method: str | None,
         periodic_only: bool, min_hours: int) -> int:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)

    print("=" * 78)
    print("0. THE SWITCH, PROVED: BOTH KEYS OVER ONE DENOMINATOR")
    print("=" * 78)
    switch = prove_the_switch(conn)

    print()
    print("=" * 78)
    print("1. THE CENSUS, NULL BUCKET FIRST")
    print("=" * 78)
    #: BOTH KEYS ON THE INNER LIFE, because version 1 censused `$.event` only
    #: and the key that carries the refusal is `$.capped`. A census of the key
    #: you already believe in cannot tell you the key is wrong.
    for source, key in ((INNER_LIFE_SOURCE, "$.event"),
                        (INNER_LIFE_SOURCE, "$.capped"),
                        (INNER_LIFE_SOURCE, "$.admission"),
                        (GATEWAY_SOURCE, "$.method"),
                        (GATEWAY_SOURCE, "$.periodic")):
        census(conn, source, key)

    print()
    print("=" * 78)
    print("2. THE DENOMINATORS")
    print("=" * 78)
    il_all = [(t, p) for t, p in rows(conn, INNER_LIFE_SOURCE, IL_KEYS, None)
              if p.get("event") == INNER_LIFE_EVENT]
    il_win = [(t, p) for t, p in rows(conn, INNER_LIFE_SOURCE, IL_KEYS, since)
              if p.get("event") == INNER_LIFE_EVENT]
    gw_all = sum(1 for _ in rows(conn, GATEWAY_SOURCE, ("tier",), None,
                                 announce=False))
    gw_win = list(rows(conn, GATEWAY_SOURCE, GW_KEYS, since))
    print(f"    inner life:     {len(il_win)} in window / {len(il_all)} all time")
    print(f"    model_gateway:  {len(gw_win)} in window / {gw_all} all time")
    #: THE TWO INSTRUMENTS MUST AGREE. Section 0 counted the same population in
    #: SQL; this one counted it in Python through the projection. A divergence
    #: means the projection and the aggregate disagree about the encoding, and
    #: whichever is wrong, the table below is not trustworthy.
    if len(il_all) != switch["n"]:
        print(f"    *** SECTION 0 COUNTED {switch['n']} INNER-LIFE ROWS AND "
              f"THIS READ COUNTED {len(il_all)}. Two instruments over one "
              "population disagree; do not read the table below. ***")
    else:
        print(f"    (section 0's SQL count and this read's Python count agree "
              f"at {len(il_all)}: the projection and the aggregate read the "
              f"same rows)")
    if il_all and len(il_win) == len(il_all) and since:
        print("    *** the windowed count EQUALS its all-time control: the bound "
              "is not bounding. ***")
    if not il_all:
        print("    NO INNER-LIFE ROWS. There is nothing to correlate; this is "
              "an absent population, not a zero correlation.")
        return 2

    print()
    print("=" * 78)
    print("3. BY HOUR")
    print("=" * 78)
    ticks: Counter[str] = Counter()
    passes: Counter[str] = Counter()
    edges: Counter[str] = Counter()
    dwell: dict[str, float] = defaultdict(float)
    refused_ticks: Counter[str] = Counter()
    kinds: dict[str, Counter[str]] = defaultdict(Counter)
    for ts, payload in il_win:
        h = hour(ts)
        #: EVERY TICK, which is what makes an hour appear at all. Version 1
        #: keyed the table on `refused | passes`, so an hour with ticks and
        #: neither a pass nor a cap EDGE vanished -- live that was 07Z, 15
        #: ticks, 0 passes, the day's lowest liveness, the most informative
        #: hour in the window.
        ticks[h] += 1
        if payload.get("run_id"):
            passes[h] += 1
            continue
        capped = payload.get("capped")
        if capped is not None:
            edges[h] += 1
            kinds[h][safe(capped) if str(capped) in CAPPED_VALUES
                     else f"UNDECLARED:{safe(capped)}"] += 1
            #: THE DWELL, from the CLOSE row's own fields. An episode's start
            #: row cannot know its length, so only `cleared` rows carry it
            #: (`inner_life.py:988` is the only site that writes `for_s`).
            for_s = payload.get("for_s")
            if isinstance(for_s, (int, float)):
                dwell[h] += float(for_s)
            t = payload.get("ticks")
            if isinstance(t, (int, float)):
                refused_ticks[h] += int(t)
        elif payload.get("admission") is not None:
            kinds[h][f"admission:{safe(payload['admission'])}"] += 1

    warm: Counter[str] = Counter()
    bad: Counter[str] = Counter()
    for ts, payload in gw_win:
        if str(payload.get("tier") or "") != "a":
            continue
        if warm_method and str(payload.get("method") or "") != warm_method:
            continue
        #: `$.periodic` AND NOT `$.method` IS THE WARM-PASS DISCRIMINATOR
        #: (gx10-1, 2026-10-15): every warm pass is `method=stream_turn` and is
        #: distinguishable only by this flag. Measured, tier-a by hour: 30/hour
        #: in hours with ZERO conversation, which is the full 2-minute rate.
        #: Three caveats, because the column is good and not clean --
        #:   * SUPPRESSED UNDER LOAD: 30 quiet, 18-20 busy. So it is liveness
        #:     MINUS busyness, and it is ANTI-correlated with conversation,
        #:     which is the opposite bias to the tier-a superset's but a bias.
        #:   * NOT ON EVERY ROW, AND IT IS TRI-STATE, NOT A BOOLEAN. All-time
        #:     tier-a (31,824 rows, gx10-1 2026-10-16): `1` on 14,946, `0` on
        #:     2,864, ABSENT on 14,014. The "absent on 253 of 1,182" figure
        #:     this comment used to carry was a ONE-DAY window, not all time,
        #:     and quoting it unscoped understated the absence by 55x. The `0`
        #:     bucket matters separately: an explicit false is not an absence,
        #:     and only `complete_json` (3,805 of 3,805) and `complete` (228 of
        #:     228) never carry the key at all -- on `stream_turn` it is absent
        #:     on 9,981 of 27,791, so absence there is a WRITER-VERSION
        #:     boundary, not a method that never had it.
        #:     The test below (`not payload.get("periodic")`) deliberately
        #:     treats `0` and ABSENT alike, because both mean "not a warm
        #:     pass"; it must not be read as a census of either.
        #:   * FIRST WRITTEN 2026-09-19T01:47:05.147Z, so an all-time rate over
        #:     it measures when we began looking unless cut at that date.
        if periodic_only and not payload.get("periodic"):
            continue
        h = hour(ts)
        warm[h] += 1
        if payload.get("finish_reason") not in HEALTHY_FINISH:
            bad[h] += 1

    hours = sorted(ticks)
    liveness = "periodic" if periodic_only else "tier-a"
    print(f"    {'hour':<22}{'ticks':>6}{'passes':>7}{'edges':>6}"
          f"{'refused_s':>10}{liveness:>9}{'errors':>7}   kinds")
    for h in hours:
        print(f"    {h:<22}{ticks[h]:>6}{passes[h]:>7}{edges[h]:>6}"
              f"{dwell[h]:>10.1f}{warm[h]:>9}{bad[h]:>7}   {dict(kinds[h]) or ''}")
    #: THE TOTAL SUMS THE SAME POPULATION THE ROWS DO. Version 1 summed
    #: `warm`/`bad` over EVERY hour in the window while the rows above were
    #: inner-life hours only, and live it printed `warm 31547` over a column
    #: summing to 614 -- a 51x discrepancy inside one table.
    print(f"    {'TOTAL (these hours)':<22}{sum(ticks[h] for h in hours):>6}"
          f"{sum(passes[h] for h in hours):>7}{sum(edges[h] for h in hours):>6}"
          f"{sum(dwell[h] for h in hours):>10.1f}"
          f"{sum(warm[h] for h in hours):>9}{sum(bad[h] for h in hours):>7}")
    print(f"    (liveness column = {liveness}; "
          f"all-window {liveness} rows = {sum(warm.values())}, "
          f"which is a DIFFERENT population from the column above)")
    print(f"    (refused ticks summed from the `cleared` rows' own `ticks` "
          f"field: {sum(refused_ticks.values())} over "
          f"{sum(edges[h] for h in hours)} edges -- the per-TICK count the "
          f"table cannot otherwise recover)")

    print()
    print("=" * 78)
    print("4A. WHAT IS NOT MEASURABLE HERE -- PRINTED BEFORE ANY COEFFICIENT")
    print("=" * 78)
    #: UNCONDITIONAL, AND ABOVE THE NUMBER. Version 2 knew all of this and put
    #: it in a docstring and in a parenthetical AFTER the rho. A reader who
    #: quotes a coefficient has already stopped reading by then; the only place
    #: a disclaimer about a number works is above it.
    print(f"    189 step 3 asked: \"{THE_QUESTION}\"")
    print("    THAT QUESTION IS NOT MEASURABLE FROM THESE ROWS. Two reasons,")
    print("    both structural, neither an absent population:")
    print("      (i)  THE REFUSAL SIDE IS AN EPISODE, NOT A TICK. "
          "inner_life.py:962")
    print("           writes one row at an episode's START and "
          "inner_life.py:985 one")
    print("           at its CLOSE. 'how often' has no denominator in these "
          "rows: the")
    print("           refused TICKS are known only for closed episodes, from "
          "`ticks`.")
    print("      (ii) THE ENGINE-TROUBLE SIDE HAS NO SIGNAL. `finish_reason` "
          "takes four")
    print("           values on this store and all four are healthy, so "
          "`errors` is zero")
    print("           by construction. It is not a measurement that the "
          "engine was well.")
    print("    WHAT IS REPORTED INSTEAD, and it is a weaker claim: the "
          "fraction of")
    print("    each hour the faculty spent REFUSED (a dwell, from `for_s`), "
          "against a")
    print("    LIVENESS series that is a proxy for the engine being up -- not "
          "for the")
    print("    engine being in trouble. A rho below is about THAT pair.")
    #: THE X-AXIS'S OWN TRUNCATION, COUNTED. An episode's length is on its
    #: CLOSE row only, and `_cap_cleared` holds `_capped_since` on the task, so
    #: a restart or an episode still open at the read loses the tail entirely.
    #: Those hours score a dwell of 0.0 while being the MOST refused, which
    #: drags the x-axis the wrong way. Printed as a ratio because "some
    #: episodes are unclosed" is prose and "83 of 149" is an instrument.
    starts = sum(k["passes"] for k in kinds.values())
    closes = sum(k["cleared"] for k in kinds.values())
    print(f"    THE X-AXIS IS TRUNCATED, MEASURED: {closes} close rows against "
          f"{starts} episode")
    print(f"    starts, so {starts - closes} of {starts + closes} cap edges "
          f"carry NO measured length")
    print("    and score 0.0 seconds of dwell. The hours that lose a tail are "
          "the hours a")
    print("    restart or a long episode touched, so the bias is DOWNWARD and "
          "it is not")
    print("    random with respect to the y-axis. This alone is a reason not to "
          "publish a")
    print("    sign from this window.")
    if switch["n"] and switch["for_s"] == 0:
        print("    AND EVEN THAT IS UNAVAILABLE THIS RUN: `for_s` is present "
              "on 0 rows,")
        print("    so every hour's dwell is 0.0 and the x-axis is a constant. "
              "ABSENT, not zero.")

    print()
    print("=" * 78)
    print("4B. THE VERDICT")
    print("=" * 78)
    n = len(hours)
    if n < min_hours:
        print(f"    NOT A BASELINE: {n} hour(s) carry an inner-life tick and "
              f"{min_hours} is the floor this read was given. No correlation is "
              f"reported, in either direction. (Ryan's own measure: 0 of 12 "
              f"exposures in a day is not a baseline either.)")
        return 3

    #: THE RATE IS A DWELL FRACTION, NOT A COUNT RATIO. See cause 2 in the
    #: header: a count over an edge-driven writer is a rate of the writer.
    rate = [min(1.0, dwell[h] / 3600.0) for h in hours]
    rho_warm = spearman(rate, [float(warm[h]) for h in hours])
    rho_bad = spearman(rate, [float(bad[h]) for h in hours])
    print(f"    n = {n} hours with a tick.")
    print(f"    refused-dwell fraction vs {liveness:<9} rho = "
          f"{'undefined (no spread)' if rho_warm is None else f'{rho_warm:+.3f}'}")
    print(f"    refused-dwell fraction vs errors    rho = "
          f"{'undefined (no spread)' if rho_bad is None else f'{rho_bad:+.3f}'}")
    if not any(bad.values()):
        print("    (the error column is ZERO BY CONSTRUCTION on this store: all "
              "four tier-a finish_reason values are in HEALTHY_FINISH, so its "
              "rho is undefined for a reason that is not about the engine)")
    print()
    if rho_warm is None:
        print("    THE SENTENCE: no correlation can be computed against "
              "liveness -- one side has no spread across these hours, which is "
              "a statement about the window and not about the mechanism.")
    else:
        print("    THE SENTENCE: read rho against n above before quoting it. A "
              "negative rho against liveness means the faculty spends MORE of "
              "an hour refused as the engine's own liveness FALLS, which is "
              "the shape 186 section 9b suspected: the restraint weakest where "
              "it should be strongest. If the liveness column is `periodic`, "
              "remember it is suppressed by conversation, and the inner life's "
              "own commonest trigger is a conversation ENDING -- so a negative "
              "rho has a confound that must be named before it is believed.")
    return 0


# ------------------------------------------------------------- the self-test

#: THE DELIBERATELY WRONG FIXTURES. Each MUST make `--self-test` exit non-zero.
#: A self-test with no failing variant is an instrument nobody has watched
#: report a fault, and this repo has shipped several: an empty instrument exits
#: 0, so the run that proves a test works is the run where it FAILS.
BREAKS = {
    "two-hours": "drop the 02Z hour -- n=2, spearman returns None for n<3. "
                 "This IS version 1's own fault, reproduced as a variant: a "
                 "two-hour fixture passes without ever reaching the "
                 "correlation.",
    "flat-liveness": "give all three hours 30 periodic rows -- the liveness "
                     "side has no spread, so rho is undefined. Catches a "
                     "fixture that cannot discriminate.",
    "rho-sign": "reverse the liveness ordering -- rho becomes +0.5. Catches a "
                "sign error in the arithmetic, which a 'rho is not None' "
                "assertion would not.",
    "drop-dwell": "omit `for_s` from the close rows -- the dwell is 0.0, so "
                  "the x-axis is constant. Catches a dwell that is never "
                  "actually read.",
    "over-encode": "encode the gateway rows THREE times -- the single unwrap "
                   "leaves a string, every named key reads NULL. Catches the "
                   "double-encoding projection silently failing, which is the "
                   "fault that read `None` for every field.",
}

#: The honest fixture's liveness, per hour, INCLUDING the one double-encoded
#: row that 01Z carries. Every value here is invented; none is copied from a
#: live row.
PERIODIC_PER_HOUR = {"00": 30, "01": 3, "02": 15}

#: What the honest fixture MUST measure. These are fixed expectations, not
#: derived from the seeding parameters -- a break changes the fixture and these
#: do not move, which is the only way a break can fail anything.
EXPECT = {
    "fixture rows": 59,
    "inner-life rows": 10,
    "passes": 2,
    "cap edges": 4,
    "dwell seconds": 2520.0,
    "gateway rows": 49,
    "periodic rows": 48,
    "conversational rows": 1,
    "read() rc": 0,
    "rho": -0.5,
}


def self_test(break_fixture: str | None = None) -> int:
    """Driven against a SEEDED store, because this box has none and must not.

    **THREE hours, not two.** Version 1 seeded two and called `read(...,
    min_hours=2)`, so `spearman` returned None for n < 3 and both rho printed
    `undefined` with rc 0: the self-test asserted the table arithmetic and
    NEVER ONCE EXERCISED THE CORRELATION, which is the part the script exists
    for. A test that cannot reach its subject passes for the wrong reason.

    The three hours are built so a wrong reader and a right one differ:
      00Z  engine healthy (30 periodic), 2 passes, one short cap episode
      01Z  engine quiet (3 periodic), no passes, a long cap episode
      02Z  ticks ONLY -- no pass, no cap edge. Version 1's `refused | passes`
           keying dropped this hour entirely; it is live 07Z in miniature.
    The expected rho over that is EXACTLY -0.5, and version 3 asserts the
    VALUE rather than its existence.

    **AND IT PRINTS WHAT IT MEASURED BESIDE WHAT IT EXPECTED, EVERY TIME,
    PASS OR FAIL**, plus the fixture's own row count first -- an instrument
    that prints only on success fails into silence, and an empty fixture exits
    0 through assertions that never ran.
    """
    import tempfile

    if break_fixture and break_fixture not in BREAKS:
        print(f"unknown --break-fixture {break_fixture!r}; "
              f"choose from {', '.join(sorted(BREAKS))}")
        return 2

    periodic = dict(PERIODIC_PER_HOUR)
    if break_fixture == "flat-liveness":
        periodic = {"00": 30, "01": 30, "02": 30}
    elif break_fixture == "rho-sign":
        periodic = {"00": 3, "01": 30, "02": 15}

    print("=" * 78)
    if break_fixture:
        print(f"SELF-TEST, DELIBERATELY BROKEN FIXTURE: {break_fixture}")
        print("=" * 78)
        print(f"  {BREAKS[break_fixture]}")
        print("  THIS RUN MUST EXIT NON-ZERO. A zero here means the self-test "
              "cannot fail,")
        print("  and a self-test that cannot fail is not one.")
    else:
        print("SELF-TEST, HONEST FIXTURE")
        print("=" * 78)
    print()

    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "fixture.db"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE ledger (id INTEGER PRIMARY KEY, ts TEXT, "
                     "source TEXT, json TEXT)")

        def add(ts, source, payload, *, encodings=1):
            blob = json.dumps(payload)
            for _ in range(encodings - 1):
                blob = json.dumps(blob)
            conn.execute("INSERT INTO ledger (ts, source, json) VALUES (?,?,?)",
                         (ts, source, blob))

        #: `over-encode` wraps the gateway payload three times; the projection
        #: unwraps once, so what it hands `json_extract` is still a STRING.
        gw_enc = 3 if break_fixture == "over-encode" else 1

        def gateway_hour(h: str, *, double_last: bool) -> None:
            want = periodic[h]
            for i in range(want):
                #: the LAST row of a double_last hour is double-encoded, which
                #: is 100 percent of this source live.
                enc = 2 if (double_last and i == want - 1) else 1
                add(f"2026-10-15T{h}:{i:02d}:30.000", GATEWAY_SOURCE,
                    {"method": "stream_turn", "tier": "a", "periodic": True,
                     "finish_reason": "stop"},
                    encodings=max(enc, gw_enc))

        def close_row(ts: str, ticks: int, for_s: float) -> None:
            payload = {"event": INNER_LIFE_EVENT, "capped": "cleared",
                       "ticks": ticks}
            #: `drop-dwell` omits the ONE key the dwell is read from.
            if break_fixture != "drop-dwell":
                payload["for_s"] = for_s
            add(ts, INNER_LIFE_SOURCE, payload)

        # ---- 00Z: engine healthy, two passes, one short cap episode
        for i in range(2):
            add(f"2026-10-15T00:{i:02d}:00.000", INNER_LIFE_SOURCE,
                {"event": INNER_LIFE_EVENT, "run_id": f"r{i}"})
        add("2026-10-15T00:30:00.000", INNER_LIFE_SOURCE,
            {"event": INNER_LIFE_EVENT, "capped": "passes"})
        close_row("2026-10-15T00:40:00.000", 3, 120.0)
        gateway_hour("00", double_last=False)

        # ---- 01Z: engine quiet, no passes, a long cap episode
        add("2026-10-15T01:00:00.000", INNER_LIFE_SOURCE,
            {"event": INNER_LIFE_EVENT, "capped": "passes"})
        close_row("2026-10-15T01:50:00.000", 47, 2400.0)
        gateway_hour("01", double_last=True)
        #: a CONVERSATIONAL tier-a row, which `--periodic-only` must DROP. It
        #: is the row that proves the flag discriminates rather than passing
        #: everything through.
        add("2026-10-15T01:45:00.000", GATEWAY_SOURCE,
            {"method": "stream_turn", "tier": "a", "finish_reason": "stop"},
            encodings=gw_enc)

        # ---- 02Z: ticks and nothing else. The hour version 1 could not see.
        if break_fixture != "two-hours":
            for i in range(4):
                add(f"2026-10-15T02:{i:02d}:00.000", INNER_LIFE_SOURCE,
                    {"event": INNER_LIFE_EVENT})
            gateway_hour("02", double_last=False)
        conn.commit()
        seeded = conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0]
        by_source = dict(conn.execute(
            "SELECT source, COUNT(*) FROM ledger GROUP BY source").fetchall())
        conn.close()

        #: THE FIXTURE'S OWN SIZE, FIRST. An empty fixture runs every assertion
        #: over nothing and exits 0; `e3b0c442` is the sha256 of no bytes. The
        #: count is printed before the read so it cannot be mistaken for a
        #: consequence of it.
        print(f"  FIXTURE: {seeded} rows seeded at {db.name} -- {by_source}")
        print()

        rc = read(db, since=None, warm_method=None, periodic_only=True,
                  min_hours=3)

        print()
        print("=" * 78)
        print("SELF-TEST ASSERTIONS -- measured vs expected, every one printed")
        print("=" * 78)
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        il = [p for _t, p in rows(conn, INNER_LIFE_SOURCE, IL_KEYS, None,
                                  announce=False)]
        gw = [p for _t, p in rows(conn, GATEWAY_SOURCE, GW_KEYS, None,
                                  announce=False)]

        failures: list[str] = []
        #: THE COUNT IS OF THE CHECKS THAT RAN, not of `EXPECT`. The first
        #: version of this summary printed `len(EXPECT)` (10) under eleven
        #: printed assertions, because `tiers readable` shares an expectation
        #: with `gateway rows` -- a count naming a different population from
        #: the one it sits under, which is the fault family this whole file is
        #: about, committed in its own self-test.
        ran: list[str] = []

        def check(label: str, got: object, want: object, why: str = "") -> None:
            ran.append(label)
            ok = got == want
            print(f"  [{'PASS' if ok else 'FAIL'}] {label:<24} "
                  f"got {got!r}  expected {want!r}"
                  f"{'   -- ' + why if why and not ok else ''}")
            if not ok:
                failures.append(label)

        check("fixture rows", seeded, EXPECT["fixture rows"])
        check("inner-life rows", len(il), EXPECT["inner-life rows"])
        check("passes", len([p for p in il if p.get("run_id")]),
              EXPECT["passes"])
        check("cap edges", len([p for p in il if p.get("capped")]),
              EXPECT["cap edges"])
        check("dwell seconds",
              sum(float(p["for_s"]) for p in il if p.get("for_s") is not None),
              EXPECT["dwell seconds"],
              "the dwell is read from `for_s` on the close rows only")
        check("gateway rows", len(gw), EXPECT["gateway rows"])
        #: A ROW WHOSE KEYS READ NULL IS THE DOUBLE-ENCODING DEFEATING THE
        #: PROJECTION -- the whole reason for the nested `json_extract`.
        check("tiers readable", len([p for p in gw if p.get("tier") == "a"]),
              EXPECT["gateway rows"],
              "a NULL tier means the unwrap did not reach the object")
        check("periodic rows", len([p for p in gw if p.get("periodic")]),
              EXPECT["periodic rows"])
        check("conversational rows",
              len([p for p in gw if p.get("tier") == "a"
                   and not p.get("periodic")]),
              EXPECT["conversational rows"],
              "--periodic-only has nothing to discriminate against")
        #: AND THE CORRELATION ITSELF, BY VALUE. `rc == 0` only says a verdict
        #: was reached; the EXACT rho says the arithmetic ran over the right
        #: three hours in the right order. Version 2 asserted neither.
        check("read() rc", rc, EXPECT["read() rc"],
              "rc 3 means n < min_hours: the correlation was never reached")
        dwell_by_hour = defaultdict(float)
        live_by_hour: Counter[str] = Counter()
        for ts, p in rows(conn, INNER_LIFE_SOURCE, IL_KEYS, None,
                          announce=False):
            if p.get("event") == INNER_LIFE_EVENT:
                dwell_by_hour[hour(ts)] += float(p.get("for_s") or 0.0)
        for ts, p in rows(conn, GATEWAY_SOURCE, GW_KEYS, None, announce=False):
            if p.get("tier") == "a" and p.get("periodic"):
                live_by_hour[hour(ts)] += 1
        hs = sorted(dwell_by_hour)
        rho = spearman([dwell_by_hour[h] / 3600.0 for h in hs],
                       [float(live_by_hour[h]) for h in hs])
        check("rho (exact)", None if rho is None else round(rho, 6),
              EXPECT["rho"],
              "undefined = one side had no spread; a different value = the "
              "arithmetic or the ordering moved")
        conn.close()

        print()
        if failures:
            print(f"  {len(failures)} of {len(ran)} ASSERTION(S) FAILED: "
                  f"{', '.join(failures)}")
            if break_fixture:
                print(f"  THIS IS THE EXPECTED OUTCOME for "
                      f"--break-fixture {break_fixture}: the self-test "
                      f"detected a fixture it was built to reject.")
            return 1
        print(f"  ALL {len(ran)} ASSERTIONS PASSED over {seeded} seeded rows.")
        if break_fixture:
            print(f"  *** BUT THIS WAS --break-fixture {break_fixture}, WHICH "
                  f"MUST FAIL. The self-test did not detect a fault it was "
                  f"built to detect: the self-test is the thing that is "
                  f"broken. ***")
            return 1
        return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path,
                    default=Path.home() / ".local/share/hexapod/hexapod.db")
    ap.add_argument("--since", default=None,
                    help="ISO bound on `ledger.ts`, written WITHOUT a trailing Z")
    ap.add_argument("--warm-method", default=None,
                    help="restrict the liveness rows to one `method`, chosen "
                         "from the census this prints first")
    ap.add_argument("--periodic-only", action="store_true",
                    help="count only `$.periodic` tier-a rows as liveness -- the "
                         "2-minute warm pass, 30/hour in a quiet hour. Read the "
                         "three caveats in the source before buying it.")
    ap.add_argument("--min-hours", type=int, default=6,
                    help="refuse to report a correlation below this many hours")
    ap.add_argument("--self-test", action="store_true",
                    help="run against a seeded three-hour fixture, exercise the "
                         "correlation, and print every assertion")
    ap.add_argument("--break-fixture", dest="break_fixture", default=None,
                    choices=sorted(BREAKS),
                    help="seed a DELIBERATELY WRONG fixture with --self-test; "
                         "every one of these must exit non-zero")
    args = ap.parse_args()
    if args.break_fixture and not args.self_test:
        print("--break-fixture is only meaningful with --self-test")
        return 2
    if args.self_test:
        return self_test(args.break_fixture)
    if not args.db.is_file():
        print(f"no store at {args.db} -- this script is gx10-1's to run; "
              f"gx10-2 has no store and must never have one.")
        return 2
    return read(args.db, since=args.since, warm_method=args.warm_method,
                periodic_only=args.periodic_only, min_hours=args.min_hours)


if __name__ == "__main__":
    sys.exit(main())
