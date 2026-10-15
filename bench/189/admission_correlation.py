#!/usr/bin/env python3
"""189 step 3: inner-life ADMISSION REFUSALS by hour, beside the ENGINE'S STATE.

ONE READ. No design change follows from it in this task -- results 186 section
9b asked whether the engine refuses the inner life most reliably when the
engine is in trouble, which would make the restraint weakest exactly where it
should be strongest, and a design change waits on the answer.

WHO RUNS THIS. gx10-1, against `~/.local/share/hexapod/hexapod.db`. gx10-2
wrote it and has NO store and must never have one, so this script was driven
here only against a SEEDED fixture (`--self-test`, which builds its own
throwaway database and asserts the arithmetic). That is stated rather than
implied: a script published unrun is a claim, and this one is published
run-against-a-fixture, which is not the same as run-against-the-live-store.

WHAT IT WILL NOT DO
  * It never selects `json` whole and never prints a row. Every output is a
    COUNT or a NAME from a closed vocabulary (`method`, `tier`, `admission`,
    an hour bucket). The inner life's rows carry no text by construction and
    the gateway's carry none either, but the rule is the reader's, not the
    writer's.
  * It opens the database READ-ONLY, through a `file:...?mode=ro` URI, so it
    cannot write a page into a store the live brain holds open.
  * It is stdlib only.

WHAT IT PRINTS, IN ORDER, AND WHY EACH PART IS THERE

  1. A CENSUS FIRST, with its NULL bucket on the first line. The warm pass is
     identified by `method` on `source='model_gateway'` rows and this box
     could not read that vocabulary from a store, so the script does not
     GUESS a method name -- it prints the distinct values with counts and
     then lets `--warm-method` name one (default: every tier-a row, which is
     a superset and errs toward over-counting the engine's liveness, the safe
     direction for a question about outages). A group-by over a JSON key that
     does not print its NULL bucket is how results 170 reported "no
     `briefing_fetch` row at all" over 263 of them.

  2. THE DENOMINATORS. Total rows per source, the window's own bounds, and
     the all-time count beside the windowed one. A windowed count equal to
     its all-time control is the instrument, not the answer.

  3. THE TABLE, one row per UTC hour:
       refused   inner-life rows with an `admission` and no `run_id`
       passes    inner-life rows with a `run_id` (the control: a refusal
                 rate needs the passes beside it or it is a count of ticks)
       warm      tier-a gateway rows in the hour -- the engine's own
                 liveness, which ticks whether or not anyone is present and
                 bounds an outage to about +-2 minutes
       errors    tier-a rows with a `finish_reason` outside the healthy set,
                 printed because an engine that answers badly and an engine
                 that does not answer are different troubles

  4. THE VERDICT, AS A SENTENCE WITH ITS OWN POWER LINE. Spearman over the
     hours that HAVE inner-life ticks, with n printed, and an explicit refusal
     to call anything a correlation below `--min-hours`. Ryan's own standing
     measure applies: 0 of 12 exposures in a day is not a baseline, and
     neither is a rank correlation over four hours.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

INNER_LIFE_SOURCE = "route"
INNER_LIFE_EVENT = "mind.inner_life"
GATEWAY_SOURCE = "model_gateway"
#: `finish_reason` values a healthy call ends on. Anything else is counted as
#: an error and NAMED in the output rather than pooled, because "length" on a
#: thinking model is not a fault (an 8-token probe returns it) and lumping it
#: with a connection drop would manufacture an outage.
HEALTHY_FINISH = {"stop", "length", "tool_calls", None}


def rows(conn: sqlite3.Connection, source: str, since: str | None):
    """Rows of one source as parsed payloads. `ts` is the store's column."""
    sql = "SELECT ts, json FROM ledger WHERE source = ?"
    params: list[object] = [source]
    if since:
        #: THE BOUND IS WRITTEN TO THE COLUMN'S OWN PRECISION AND WITHOUT A
        #: TRAILING `Z`: `'...41.475Z' < '...41Z'` because `.` sorts below
        #: `Z`, which drops every row in the boundary second. Three traps in
        #: three directions (T against space, epoch against text, the `Z`),
        #: and this is the quiet one.
        sql += " AND ts >= ?"
        params.append(since.rstrip("Z"))
    sql += " ORDER BY id ASC"
    print(f"  query: {sql}   params={tuple(params)}")
    for ts, raw in conn.execute(sql, params):
        payload = raw
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except ValueError:
                continue
        #: THE DOUBLE-ENCODED SHAPE: 5.2 percent of `model_gateway` rows hold
        #: `json` as a JSON-encoded STRING, so one `json.loads` leaves a
        #: string and every field read on it is silently None. Unwrapping
        #: twice is idempotent on the rest.
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except ValueError:
                continue
        if isinstance(payload, dict):
            yield str(ts), payload


def hour(ts: str) -> str:
    return ts[:13].replace(" ", "T") + ":00Z"


def spearman(xs: list[float], ys: list[float]) -> float | None:
    """Rank correlation, ties averaged. None below three points."""
    n = len(xs)
    if n < 3:
        return None

    def rank(vs: list[float]) -> list[float]:
        order = sorted(range(n), key=lambda i: vs[i])
        out = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and vs[order[j + 1]] == vs[order[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                out[order[k]] = avg
            i = j + 1
        return out

    rx, ry = rank(xs), rank(ys)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    dx = sum((a - mx) ** 2 for a in rx) ** 0.5
    dy = sum((b - my) ** 2 for b in ry) ** 0.5
    if dx == 0 or dy == 0:
        return None
    return num / (dx * dy)


def read(db: Path, *, since: str | None, warm_method: str | None,
         min_hours: int) -> int:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    conn.row_factory = None

    print("=" * 78)
    print("1. THE CENSUS, NULL BUCKET FIRST")
    print("=" * 78)
    for source, key in ((INNER_LIFE_SOURCE, "$.event"),
                        (GATEWAY_SOURCE, "$.method")):
        sql = ("SELECT json_extract(json, ?) AS k, COUNT(*) FROM ledger "
               "WHERE source = ? GROUP BY k ORDER BY (k IS NOT NULL), COUNT(*) DESC")
        print(f"  query: {sql}   params=({key!r}, {source!r})")
        got = conn.execute(sql, (key, source)).fetchall()
        if not got:
            print(f"    {source}: NO ROWS AT ALL -- a zero from an empty source, "
                  f"not an answer about {key}")
        for k, n in got[:12]:
            label = "NULL (unclassified by this key)" if k is None else repr(k)
            print(f"    {source} {key} = {label}: {n}")
        if got and got[0][0] is None and got[0][1] > sum(n for _k, n in got[1:]):
            print(f"    *** THE NULL BUCKET IS THE LARGEST: this census has "
                  f"classified nothing. A second key is needed for {source}. ***")
        if source == GATEWAY_SOURCE and got and got[0][0] is None:
            #: AND ON THIS SOURCE THE NULL BUCKET HAS A KNOWN CAUSE: about
            #: 5.2 percent of `model_gateway` rows hold `json` as a
            #: JSON-encoded STRING, and `json_extract` on one returns NULL
            #: for every path. So the census's own NULL bucket IS the
            #: double-encoded population here, and a reader who censused and
            #: stopped would conclude those rows carry no method. The body
            #: below unwraps twice, so the TABLE counts them and the CENSUS
            #: does not -- the two disagree on purpose and this says so.
            print(f"    (on {source} the NULL bucket is the double-encoded "
                  f"shape: `json_extract` returns NULL on a row whose json is "
                  f"a STRING. The hourly table below unwraps twice and counts "
                  f"them; this census line does not.)")

    print()
    print("=" * 78)
    print("2. THE DENOMINATORS")
    print("=" * 78)
    il_all = list(rows(conn, INNER_LIFE_SOURCE, None))
    il_all = [(t, p) for t, p in il_all if p.get("event") == INNER_LIFE_EVENT]
    gw_all = list(rows(conn, GATEWAY_SOURCE, None))
    il_win = [(t, p) for t, p in il_all if not since or t >= since.rstrip("Z")]
    gw_win = [(t, p) for t, p in gw_all if not since or t >= since.rstrip("Z")]
    print(f"    inner life:     {len(il_win)} in window / {len(il_all)} all time")
    print(f"    model_gateway:  {len(gw_win)} in window / {len(gw_all)} all time")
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
    refused: Counter[str] = Counter()
    passes: Counter[str] = Counter()
    reasons: dict[str, Counter[str]] = defaultdict(Counter)
    for ts, payload in il_win:
        h = hour(ts)
        if payload.get("run_id"):
            passes[h] += 1
        elif payload.get("admission"):
            refused[h] += 1
            reasons[h][str(payload["admission"])] += 1

    warm: Counter[str] = Counter()
    bad: Counter[str] = Counter()
    for ts, payload in gw_win:
        if str(payload.get("tier") or "") != "a":
            continue
        if warm_method and str(payload.get("method") or "") != warm_method:
            continue
        h = hour(ts)
        warm[h] += 1
        if payload.get("finish_reason") not in HEALTHY_FINISH:
            bad[h] += 1

    hours = sorted(set(refused) | set(passes))
    print(f"    {'hour':<22}{'refused':>9}{'passes':>8}{'warm':>7}{'errors':>8}   reasons")
    for h in hours:
        print(f"    {h:<22}{refused[h]:>9}{passes[h]:>8}{warm[h]:>7}{bad[h]:>8}   "
              f"{dict(reasons[h]) or ''}")
    print(f"    {'TOTAL':<22}{sum(refused.values()):>9}{sum(passes.values()):>8}"
          f"{sum(warm.values()):>7}{sum(bad.values()):>8}")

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
    rate = [refused[h] / max(1, refused[h] + passes[h]) for h in hours]
    rho_warm = spearman(rate, [float(warm[h]) for h in hours])
    rho_bad = spearman(rate, [float(bad[h]) for h in hours])
    print(f"    n = {n} hours with a tick.")
    print(f"    refusal rate vs warm rows   rho = "
          f"{'undefined (no spread)' if rho_warm is None else f'{rho_warm:+.3f}'}")
    print(f"    refusal rate vs error rows  rho = "
          f"{'undefined (no spread)' if rho_bad is None else f'{rho_bad:+.3f}'}")
    print()
    if rho_warm is None and rho_bad is None:
        print("    THE SENTENCE: no correlation can be computed -- one side has "
              "no spread across these hours, which is a statement about the "
              "window and not about the mechanism.")
    else:
        print("    THE SENTENCE: read the two rho values against n above before "
              "quoting either. A negative rho against `warm` means refusals "
              "rise as the engine's own liveness ticks FALL, which is the "
              "shape 186 section 9b suspected: the restraint weakest where it "
              "should be strongest.")
    return 0


def self_test() -> int:
    """Driven against a SEEDED store, because this box has none and must not.

    Two hours, built so a wrong reader and a right one differ: hour 00 has
    the engine healthy and few refusals, hour 01 has the engine quiet and
    mostly refusals. A reader that pooled the hours, or that counted the
    refusals as passes, gives a different table.
    """
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "fixture.db"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE ledger (id INTEGER PRIMARY KEY, ts TEXT, "
                     "source TEXT, json TEXT)")

        def add(ts, source, payload):
            conn.execute("INSERT INTO ledger (ts, source, json) VALUES (?,?,?)",
                         (ts, source, json.dumps(payload)))

        for i in range(2):
            add(f"2026-10-15T00:{i:02d}:00.000", INNER_LIFE_SOURCE,
                {"event": INNER_LIFE_EVENT, "run_id": f"r{i}"})
        add("2026-10-15T00:30:00.000", INNER_LIFE_SOURCE,
            {"event": INNER_LIFE_EVENT, "admission": "dropped"})
        for i in range(30):
            add(f"2026-10-15T00:{i:02d}:30.000", GATEWAY_SOURCE,
                {"method": "warm", "tier": "a", "finish_reason": "stop"})
        for i in range(8):
            add(f"2026-10-15T01:{i:02d}:00.000", INNER_LIFE_SOURCE,
                {"event": INNER_LIFE_EVENT, "admission": "dropped"})
        for i in range(2):
            add(f"2026-10-15T01:{i:02d}:30.000", GATEWAY_SOURCE,
                {"method": "warm", "tier": "a", "finish_reason": "error"})
        #: a DOUBLE-ENCODED gateway row, the 5.2 percent shape, which a
        #: single `json.loads` reads as a string and silently skips.
        conn.execute("INSERT INTO ledger (ts, source, json) VALUES (?,?,?)",
                     ("2026-10-15T01:40:00.000", GATEWAY_SOURCE,
                      json.dumps(json.dumps(
                          {"method": "warm", "tier": "a",
                           "finish_reason": "stop"}))))
        conn.commit()
        conn.close()

        rc = read(db, since=None, warm_method=None, min_hours=2)
        print()
        print("=" * 78)
        print("SELF-TEST ASSERTIONS")
        print("=" * 78)
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        il = [p for _t, p in rows(conn, INNER_LIFE_SOURCE, None)]
        gw = [p for _t, p in rows(conn, GATEWAY_SOURCE, None)]
        assert len([p for p in il if p.get("run_id")]) == 2
        assert len([p for p in il if p.get("admission")]) == 9
        #: 33 and not 32: the double-encoded row is the thirty-third, and a
        #: reader that unwrapped once would silently report 32.
        assert len(gw) == 33, f"double-encoded row not unwrapped: {len(gw)}"
        print("  2 passes, 9 refusals, 33 gateway rows (32 plain + 1 "
              "double-encoded, unwrapped)")
        print(f"  read() returned {rc} (0 = a verdict was reported)")
        return 0 if rc == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path,
                    default=Path.home() / ".local/share/hexapod/hexapod.db")
    ap.add_argument("--since", default=None,
                    help="ISO bound on `ledger.ts`, written WITHOUT a trailing Z")
    ap.add_argument("--warm-method", default=None,
                    help="restrict the engine-liveness rows to one `method`, "
                         "chosen from the census this prints first")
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
                min_hours=args.min_hours)


if __name__ == "__main__":
    sys.exit(main())
