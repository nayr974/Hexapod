#!/usr/bin/env python3
"""189 step 3: the inner life's REFUSAL DWELL by hour, beside the ENGINE'S LIVENESS.

ONE READ. No design change follows from it in this task -- results 186 section
9b asked whether the engine refuses the inner life most reliably when the
engine is in trouble, which would make the restraint weakest exactly where it
should be strongest, and a design change waits on the answer.

**REVISED 2026-10-15 AFTER THE FIRST LIVE RUN, WHICH MEASURED NOTHING AND SAID
SO CORRECTLY.** gx10-1 ran version 1 against the live store: clean, safe, exit
0, `rho = undefined (no spread)` on both, n = 8. The refusal is not the result
-- it did not hit `--min-hours`. Three structural causes, none of them an
absent population, and all three are repaired here:

  1. **`$.admission` DOES NOT EXIST on `mind.inner_life` rows: 0 of 167.** It
     exists on other sources (perception 310, social 142, console 1), which is
     why a census of the WRONG source would have reassured. The refusal-bearing
     key is **`$.capped`**, present on exactly the 119 rows with no `run_id`
     (`'passes'` 101, `'cleared'` 18). Version 1 therefore computed a refusal
     rate of 0.0 for every hour and correlated a constant.

  2. **AN HOURLY REFUSAL COUNT IS NOT RECOVERABLE FROM THESE ROWS AT ALL**, and
     the writer says so in capitals: `inner_life.py`'s `self._row(...)` sits
     inside `if self._capped_since is None` -- ONE ROW PER EPISODE, NOT PER
     TICK. So 101 episode-starts and 18 closes describe an unknown number of
     refused ticks. The counts live in `ticks` on the 18 `cleared` rows
     (observed 1, 3, 4, 27, 34, 42, 47, 49) and the dwell in `for_s` (60.0 to
     2941.1 s). **A per-hour COUNT over an edge-driven writer measures CHURN,
     not refusals** -- the "a per-hour rate of an event a detector loop
     produces is a rate of the loop" family. The instrument is DWELL: how many
     seconds of this hour the faculty spent refused.

  3. **`errors` IS STRUCTURALLY ZERO ON THIS STORE AND ALWAYS WILL BE.** tier-a
     `finish_reason` has exactly four values -- `length` 15,945, `stop` 9,932,
     NULL 4,968, `tool_calls` 701 -- and all four are in `HEALTHY_FINISH`. The
     column cannot discriminate, so it is printed with that stated rather than
     left to look like a measured zero.

WHO RUNS THIS. gx10-1, against `~/.local/share/hexapod/hexapod.db`. gx10-2
wrote it and has NO store and must never have one, so it is driven here only
against a SEEDED fixture (`--self-test`). A script published unrun is a claim;
this one is published run-against-a-fixture AND, now, run-against-the-store
once by its reader, whose findings are folded back in above.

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
    set is printed as `<unprintable>` with its length, never verbatim.
  * It opens the database READ-ONLY through a `file:...?mode=ro` URI.
  * It is stdlib only.

WHAT IT PRINTS, IN ORDER
  1. THE CENSUS, NULL BUCKET FIRST, on both sources and both keys.
  2. THE DENOMINATORS, windowed beside all-time.
  3. THE TABLE, one row per UTC hour THAT CARRIES AN INNER-LIFE TICK -- which
     is not the same as an hour carrying a pass or a cap edge, and version 1
     dropped exactly those hours (live, 07Z had 15 ticks, 0 passes and the
     day's lowest liveness, and did not appear).
  4. THE VERDICT, with n and an explicit refusal below `--min-hours`.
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
    """
    return ", ".join(
        f"json_extract(json_extract(json, '$'), '$.{k}') AS {k}" for k in keys)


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


def read(db: Path, *, since: str | None, warm_method: str | None,
         periodic_only: bool, min_hours: int) -> int:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)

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
            #: row cannot know its length, so only `cleared` rows carry it.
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
        #:   * NOT ON EVERY ROW: absent on 253 of 1,182 tier-a rows;
        #:     `complete_json` and `complete` never carry it.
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

    print()
    print("=" * 78)
    print("4. THE VERDICT")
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


def self_test() -> int:
    """Driven against a SEEDED store, because this box has none and must not.

    **THREE hours, not two.** Version 1 seeded two and called `read(...,
    min_hours=2)`, so `spearman` returned None for n < 3 and both rho printed
    `undefined` with rc 0: the self-test asserted the table arithmetic and
    NEVER ONCE EXERCISED THE CORRELATION, which is the part the script exists
    for. A test that cannot reach its subject passes for the wrong reason.

    The three hours are built so a wrong reader and a right one differ:
      00Z  engine healthy (30 periodic), 2 passes, one short cap episode
      01Z  engine quiet (2 periodic), no passes, a long cap episode
      02Z  ticks ONLY -- no pass, no cap edge. Version 1's `refused | passes`
           keying dropped this hour entirely; it is live 07Z in miniature.
    """
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "fixture.db"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE ledger (id INTEGER PRIMARY KEY, ts TEXT, "
                     "source TEXT, json TEXT)")

        def add(ts, source, payload, *, double=False):
            blob = json.dumps(payload)
            conn.execute("INSERT INTO ledger (ts, source, json) VALUES (?,?,?)",
                         (ts, source, json.dumps(blob) if double else blob))

        for i in range(2):
            add(f"2026-10-15T00:{i:02d}:00.000", INNER_LIFE_SOURCE,
                {"event": INNER_LIFE_EVENT, "run_id": f"r{i}"})
        add("2026-10-15T00:30:00.000", INNER_LIFE_SOURCE,
            {"event": INNER_LIFE_EVENT, "capped": "passes"})
        add("2026-10-15T00:40:00.000", INNER_LIFE_SOURCE,
            {"event": INNER_LIFE_EVENT, "capped": "cleared",
             "ticks": 3, "for_s": 120.0})
        for i in range(30):
            add(f"2026-10-15T00:{i:02d}:30.000", GATEWAY_SOURCE,
                {"method": "stream_turn", "tier": "a", "periodic": True,
                 "finish_reason": "stop"})

        add("2026-10-15T01:00:00.000", INNER_LIFE_SOURCE,
            {"event": INNER_LIFE_EVENT, "capped": "passes"})
        add("2026-10-15T01:50:00.000", INNER_LIFE_SOURCE,
            {"event": INNER_LIFE_EVENT, "capped": "cleared",
             "ticks": 47, "for_s": 2400.0})
        for i in range(2):
            add(f"2026-10-15T01:{i:02d}:30.000", GATEWAY_SOURCE,
                {"method": "stream_turn", "tier": "a", "periodic": True,
                 "finish_reason": "stop"})
        #: a DOUBLE-ENCODED gateway row -- now 100 percent of this source live.
        add("2026-10-15T01:40:00.000", GATEWAY_SOURCE,
            {"method": "stream_turn", "tier": "a", "periodic": True,
             "finish_reason": "stop"}, double=True)
        #: and a CONVERSATIONAL tier-a row, which `--periodic-only` must drop
        add("2026-10-15T01:45:00.000", GATEWAY_SOURCE,
            {"method": "stream_turn", "tier": "a", "finish_reason": "stop"})

        #: 02Z: ticks and nothing else. The hour version 1 could not see.
        for i in range(4):
            add(f"2026-10-15T02:{i:02d}:00.000", INNER_LIFE_SOURCE,
                {"event": INNER_LIFE_EVENT})
        for i in range(15):
            add(f"2026-10-15T02:{i:02d}:30.000", GATEWAY_SOURCE,
                {"method": "stream_turn", "tier": "a", "periodic": True,
                 "finish_reason": "stop"})
        conn.commit()
        conn.close()

        rc = read(db, since=None, warm_method=None, periodic_only=True,
                  min_hours=3)
        print()
        print("=" * 78)
        print("SELF-TEST ASSERTIONS")
        print("=" * 78)
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        il = [p for _t, p in rows(conn, INNER_LIFE_SOURCE, IL_KEYS, None,
                                  announce=False)]
        gw = [p for _t, p in rows(conn, GATEWAY_SOURCE, GW_KEYS, None,
                                  announce=False)]
        assert len([p for p in il if p.get("run_id")]) == 2, "passes"
        assert len([p for p in il if p.get("capped")]) == 4, "cap edges"
        assert sum(float(p["for_s"]) for p in il
                   if p.get("for_s") is not None) == 2520.0, "dwell"
        #: THE DOUBLE-ENCODED ROW IS COUNTED BY THE PROJECTION, which is the
        #: claim: 34 rows and every one with a readable `tier`.
        assert len(gw) == 49, f"gateway rows: {len(gw)}"
        assert all(p["tier"] == "a" for p in gw), (
            "a row whose keys read NULL is the double-encoding defeating the "
            "projection -- the whole reason for the nested json_extract")
        #: 48 periodic and ONE conversational, which is the row that proves
        #: `--periodic-only` discriminates rather than passing everything.
        assert len([p for p in gw if p.get("periodic")]) == 48, "periodic"
        assert len([p for p in gw if not p.get("periodic")]) == 1, "conversational"
        print("  2 passes, 4 cap edges, 2520.0 s dwell, 49 gateway rows "
              "(48 periodic + 1 conversational), all tiers readable")
        print(f"  read() returned {rc} (0 = a verdict was reported)")
        #: AND THE CORRELATION WAS ACTUALLY COMPUTED, which version 1's
        #: two-hour fixture could never do.
        assert rc == 0, "the three-hour fixture must reach a verdict"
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
                    help="run against a seeded fixture and assert the arithmetic")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if not args.db.is_file():
        print(f"no store at {args.db} -- this script is gx10-1's to run; "
              f"gx10-2 has no store and must never have one.")
        return 2
    return read(args.db, since=args.since, warm_method=args.warm_method,
                periodic_only=args.periodic_only, min_hours=args.min_hours)


if __name__ == "__main__":
    sys.exit(main())
