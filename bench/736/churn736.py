"""Brief 765 for 736's results: the object churn, from rows that exist, no model.

READ-ONLY: the store is opened with a `mode=ro` URI and only `ledger` rows of
`object.re_mint` (and `object.enter`, for the baseline) are read. Stdlib only.
Run on gx10-1, from stdin so nothing is copied there:

    ssh ryan@192.168.88.1 'python3 - --since 2026-12-02T00:00:00Z' < bench/736/churn736.py

A re-mint is a key minted for a name this process already held a key for
(`objects.ObjectModel._mint`). Its CAUSE, from the row's own fields:
  forgot      held=false              the thing was forgotten (persistence under
                                      the forget bar) before it was seen again
  refused     held=true, prior_sighted the matcher refused a row it still holds
  rehydrated  prior_sighted=false     every prior key came from the store
Printed: the window and its query, counts by cause, per UTC hour, and for the
ten most re-minted names: re-mints, enters, re-mints per enter (the baseline a
look-based match is judged against: a re-mint mints a key whether or not it is
ever admitted, so this runs past 1; any value over 0 is a thing that did not
keep its key), and `since_last_seen_s` p50/p90 (the
gap he described: how long the thing was out of sight before it was a new key).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict

DB = os.path.expanduser("~/.local/share/hexapod/hexapod.db")
Q = ("SELECT ts, json FROM ledger WHERE ts >= ? AND ts < ? "
     "AND json_extract(json, '$.event') = ?")


def cause(row: dict) -> str:
    if row.get("prior_sighted") is False:
        return "rehydrated"
    return "refused" if row.get("held") else "forgot"


def q(xs: list[float], p: float) -> str:
    if not xs:
        return "-"
    xs = sorted(xs)
    return f"{xs[min(len(xs) - 1, int(p * len(xs)))]:.0f}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True, help="ISO UTC, e.g. 2026-12-02T00:00:00Z")
    ap.add_argument("--until", help="ISO UTC; default the box's clock now")
    ap.add_argument("--db", default=DB)
    a = ap.parse_args(argv)
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    until = a.until or now
    c = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    print(f"read at {now} (box clock); window {a.since} .. {until}")
    print(f"query: {Q}  params ({a.since!r}, {until!r}, event)")
    re_rows = [(ts, json.loads(j)) for ts, j in c.execute(Q, (a.since, until, "object.re_mint"))]
    enters = Counter(json.loads(j).get("label") for _, j in
                     c.execute(Q, (a.since, until, "object.enter")))
    by_cause = Counter(cause(r) for _, r in re_rows)
    print(f"object.re_mint {len(re_rows)}; object.enter {sum(enters.values())}")
    print("by cause: " + ", ".join(f"{k} {v} ({100 * v / max(1, len(re_rows)):.1f}%)"
                                   for k, v in by_cause.most_common()))
    gaps = defaultdict(list)
    for _, r in re_rows:
        if r.get("since_last_seen_s") is not None:
            gaps[cause(r)].append(float(r["since_last_seen_s"]))
    for k, xs in gaps.items():
        print(f"  {k}: since_last_seen_s n={len(xs)} p50 {q(xs, .5)} p90 {q(xs, .9)}")
    hours = Counter(ts[:13] for ts, _ in re_rows)
    print("per UTC hour (re-mints):")
    for h in sorted(hours):
        print(f"  {h}Z {hours[h]}")
    names = Counter(r.get("label") for _, r in re_rows)
    print("ten most re-minted names: re-mints / enters / re-mints per enter / "
          "causes / since_last_seen_s p50 p90")
    for name, n in names.most_common(10):
        rows = [r for _, r in re_rows if r.get("label") == name]
        xs = [float(r["since_last_seen_s"]) for r in rows if r.get("since_last_seen_s") is not None]
        cs = Counter(cause(r) for r in rows)
        e = enters.get(name, 0)
        share = f"{n / e:.1f}" if e else "-"
        print(f"  {name}: {n} / {e} / {share} / "
              + ",".join(f"{k}:{v}" for k, v in cs.most_common())
              + f" / {q(xs, .5)} {q(xs, .9)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
