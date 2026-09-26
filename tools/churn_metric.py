#!/usr/bin/env python3
"""Task 113 C.1: the acceptance instrument for person churn.

**What it answers.** Of the visits in a stated window, how many were one human
under more than one key. That is the number Ryan's decision is judged on, so
this exists as a repo tool rather than a bench script: the seven-days-after
read is one command, run the same way by whoever runs it, and the command is in
git beside the code it measures.

Promoted from `bench/111/gx10-1/churn_per_visit.py`, which produced the
headline "at GAP_S 30, 201 of 1,187 visits all-time (16.9 %) carry more than
one person key". The arithmetic is that script's; what is new is everything
that makes a number quotable afterwards.

FOUR RULES IT KEEPS, AND EACH ONE IS A MISTAKE THIS PROJECT HAS ALREADY MADE.

1. **THE WINDOW IS REQUIRED AND HAS NO DEFAULT.** A default window is a number
   nobody chose, and an acceptance read whose span was picked by the tool is
   not an acceptance read. `--days` must be stated, and the window's own bounds
   are printed with the answer.

2. **THE ALL-TIME CONTROL RUNS IN THE SAME INVOCATION.** A window that moved
   and a rate that moved look identical if the control was taken on another
   day, by another command, against another store.

3. **THE STORE IS OPENED READ-ONLY.** `mode=ro` on the URI, and no statement
   here writes. This is an instrument; instruments do not change what they
   measure.

4. **NO NAME IS EVER PRINTED.** Identities reduce to counts -- `id:<n>` for n
   distinct identities -- and keys to prefix tallies. Who was in the room is
   Ryan's; how many keys they wore is the measurement.

THE TEST IT REPORTS. A two-proportion z-test of the window's multi-key rate
against a **stated** base rate (`--base-rate`, also required, for rule 1's
reason). It answers "is this different from the number we agreed to beat", not
"is this different from something", and it prints n, the two rates and the
interval rather than a verdict alone -- a p-value with no n behind it is the
kind of number this project keeps finding.
"""
from __future__ import annotations

import argparse
import math
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

#: rules 5's visit rule, and the value Part A reported at. Other values are
#: swept beside it so a reader can see whether the answer turns on the choice.
GAP_S = 30.0
GAPS_S = (10.0, 20.0, GAP_S, 60.0)

#: The grace added to an episode still open at the end of the read, so a person
#: in frame right now is not counted as having left at their last event.
GRACE_S = 4.0

PRESENCE_EVENTS = ("person.enter", "person.reappear", "person.leave",
                   "person.identity_resolved")

SQL = """
SELECT id, ts,
       json_extract(json,'$.at')           AS at,
       json_extract(json,'$.event')        AS ev,
       json_extract(json,'$.key')          AS key,
       json_extract(json,'$.pid')          AS pid,
       json_extract(json,'$.identity')     AS identity,
       json_extract(json,'$.was_key')      AS was_key,
       json_extract(json,'$.retired_from') AS retired_from
  FROM ledger
 WHERE source='perception'
   AND json_extract(json,'$.event') IN (?, ?, ?, ?)
 ORDER BY ts, id;
"""


def parse_ts(value: str) -> datetime:
    """The store's ISO stamp with its trailing `Z`, stripped explicitly.

    CLAUDE.md's ts traps: a bound that lets a parser drop its own boundary
    second is a bound that silently moves.
    """
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def event_time(row: dict[str, Any]) -> datetime:
    """**The event's own `at`, and the row's `ts` only when there is none.**

    `ts` is when the ROW landed; `at` is when the thing happened. They agree to
    within milliseconds in service and do NOT agree under a replay or a
    backfill, where every row lands at once. A visit rule is about when people
    were in the room, so it reads the writer's stamp -- and reading `ts`
    instead collapses a replayed day into one visit, which is how this was
    found.
    """
    return parse_ts(row["at"] or row["ts"])


class Union:
    """The migration edges the store records, collapsed."""

    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, a: str) -> str:
        self.parent.setdefault(a, a)
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def join(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[ra] = rb


def read_rows(db_path: str) -> list[dict[str, Any]]:
    """Every presence row, read-only. Nothing here writes."""
    uri = f"file:{Path(db_path).expanduser()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        cols = ("id", "ts", "at", "ev", "key", "pid", "identity", "was_key",
                "retired_from")
        return [dict(zip(cols, r, strict=True))
                for r in conn.execute(SQL, PRESENCE_EVENTS)]
    finally:
        conn.close()


def episodes_and_edges(recs: list[dict[str, Any]]):
    """Per-key episodes, the recorded edges, and the identity sets per key."""
    edges = Union()
    ident_of: dict[str, set[str]] = defaultdict(set)
    for r in recs:
        if r["was_key"] and r["key"]:
            edges.join(r["was_key"], r["key"])
        if r["retired_from"] and r["key"]:
            edges.join(r["retired_from"], r["key"])
    open_ep: dict[str, list[datetime]] = {}
    episodes: list[tuple[str, datetime, datetime]] = []
    for r in recs:
        if r["ev"] == "person.identity_resolved":
            continue
        key, at = r["key"], event_time(r)
        if not key:
            continue
        if r["identity"]:
            ident_of[key].add(r["identity"])
        if r["ev"] in ("person.enter", "person.reappear"):
            if key in open_ep:                 # an enter with no leave
                episodes.append((key, open_ep[key][0], open_ep[key][1]))
            open_ep[key] = [at, at]
        else:
            start = open_ep.pop(key, [at, at])[0]
            episodes.append((key, start, at))
        if key in open_ep:
            open_ep[key][1] = at
    for key, (start, end) in open_ep.items():
        episodes.append((key, start, end + timedelta(seconds=GRACE_S)))
    episodes.sort(key=lambda e: e[1])
    return episodes, edges, ident_of


def visits(episodes, gap_s: float) -> list[dict[str, Any]]:
    """Episodes gathered into visits: less than `gap_s` of nobody present."""
    out: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for key, start, end in episodes:
        if cur is None or start > cur["end"] + timedelta(seconds=gap_s):
            cur = {"start": start, "end": end, "keys": set()}
            out.append(cur)
        cur["end"] = max(cur["end"], end)
        cur["keys"].add(key)
    return out


def measure(vs, edges, ident_of) -> dict[str, Any]:
    """One arm's numbers. `multi` is the acceptance metric.

    A multi-key visit counts as churn only when it resolved to at most ONE
    identity: without that clause a crowd reads as churn, which is the reading
    Part A's brief was written to avoid.
    """
    if not vs:
        return {"visits": 0, "multi": 0, "rate": None, "one_identity": 0,
                "residual_multi": 0, "mean_keys": None, "max_keys": 0}
    raw = [len(v["keys"]) for v in vs]
    residual = [len({edges.find(k) for k in v["keys"]}) for v in vs]
    multi = [v for v in vs if len(v["keys"]) > 1]
    one_identity = 0
    for v in multi:
        ids: set[str] = set()
        for key in v["keys"]:
            ids |= ident_of[key]
        if len(ids) <= 1:
            one_identity += 1
    return {
        "visits": len(vs),
        "multi": len(multi),
        "rate": len(multi) / len(vs),
        "one_identity": one_identity,
        "residual_multi": sum(1 for n in residual if n > 1),
        "mean_keys": sum(raw) / len(raw),
        "max_keys": max(raw),
    }


def two_proportion_z(k: int, n: int, base_rate: float):
    """A two-proportion z-test of `k/n` against a STATED base rate.

    Returns `(z, p, lo, hi)` with a 95 % Wald interval on the observed rate, or
    `None` when `n` is 0. The interval is returned WITH the p-value because a
    p with no n behind it is the kind of number this project keeps finding.
    """
    if n <= 0:
        return None
    p_hat = k / n
    if not 0.0 < base_rate < 1.0:
        raise ValueError("the base rate must be strictly between 0 and 1")
    se_null = math.sqrt(base_rate * (1 - base_rate) / n)
    z = (p_hat - base_rate) / se_null if se_null else 0.0
    p = math.erfc(abs(z) / math.sqrt(2.0))          # two-sided
    se_obs = math.sqrt(max(p_hat * (1 - p_hat), 0.0) / n)
    return z, p, max(0.0, p_hat - 1.96 * se_obs), min(1.0, p_hat + 1.96 * se_obs)


def prefix_counts(episodes) -> dict[str, int]:
    """Key prefixes only. **No name is printed**: `id:` rows are counted, never
    named, and who was in the room stays Ryan's."""
    out: dict[str, int] = defaultdict(int)
    for key, _, _ in episodes:
        out[key.split(":", 1)[0] if ":" in key else "<noprefix>"] += 1
    return dict(sorted(out.items()))


def report(db_path: str, days: float, base_rate: float, *,
           out=sys.stdout) -> int:
    recs = read_rows(db_path)
    if not recs:
        print("no presence rows: nothing to measure", file=out)
        return 2
    episodes, edges, ident_of = episodes_and_edges(recs)
    now = max(event_time(r) for r in recs)
    start = now - timedelta(days=days)

    print(f"store          {db_path} (read-only)", file=out)
    print(f"rows           {len(recs)} presence rows, "
          f"{len(episodes)} episodes", file=out)
    print(f"key prefixes   {prefix_counts(episodes)}", file=out)
    print(f"identities     id:<{len({i for s in ident_of.values() for i in s})}>"
          "   (counted, never named)", file=out)
    print(f"window         {start.isoformat()} .. {now.isoformat()} "
          f"({days:g} days, STATED)", file=out)
    print(f"base rate      {base_rate:.4f} (STATED)", file=out)
    print(file=out)

    print(f"{'GAP_S':>7} {'arm':>10} {'visits':>7} {'multi':>6} {'rate':>8} "
          f"{'1 ident':>8} {'resid':>6} {'mean':>6} {'max':>4}", file=out)
    headline = None
    for gap in GAPS_S:
        vs = visits(episodes, gap)
        for label, arm in (("window", [v for v in vs if v["start"] >= start]),
                           ("all-time", vs)):
            m = measure(arm, edges, ident_of)
            rate = "-" if m["rate"] is None else f"{m['rate']:.4f}"
            mean = "-" if m["mean_keys"] is None else f"{m['mean_keys']:.2f}"
            print(f"{gap:>7g} {label:>10} {m['visits']:>7} {m['multi']:>6} "
                  f"{rate:>8} {m['one_identity']:>8} {m['residual_multi']:>6} "
                  f"{mean:>6} {m['max_keys']:>4}", file=out)
            if gap == GAP_S and label == "window":
                headline = m
    print(file=out)

    if headline is None or not headline["visits"]:
        print(f"no visits in the stated window at GAP_S {GAP_S:g}: "
              "the acceptance metric has no value, which is not the same as "
              "a value of zero", file=out)
        return 2
    test = two_proportion_z(headline["multi"], headline["visits"], base_rate)
    z, p, lo, hi = test
    print(f"ACCEPTANCE at GAP_S {GAP_S:g}, over the stated window:", file=out)
    print(f"  {headline['multi']} of {headline['visits']} visits carry more "
          f"than one key  ({headline['rate']:.4f})", file=out)
    print(f"  95% interval  [{lo:.4f}, {hi:.4f}]", file=out)
    print(f"  vs base rate  {base_rate:.4f}   z = {z:+.3f}   p = {p:.4g}",
          file=out)
    print(f"  of the {headline['multi']} multi-key visits, "
          f"{headline['one_identity']} resolved to at most one identity",
          file=out)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Task 113's acceptance metric: multi-key visits per visit.")
    ap.add_argument("--db", required=True, help="the store, opened READ-ONLY")
    ap.add_argument("--days", required=True, type=float,
                    help="the window, in days. REQUIRED: a default window is a "
                         "number nobody chose")
    ap.add_argument("--base-rate", required=True, type=float,
                    help="the rate to test against, 0..1. REQUIRED, for the "
                         "reason --days is")
    a = ap.parse_args(argv)
    if a.days <= 0:
        ap.error("--days must be positive")
    if not 0.0 < a.base_rate < 1.0:
        ap.error("--base-rate must be strictly between 0 and 1")
    return report(a.db, a.days, a.base_rate)


if __name__ == "__main__":
    sys.exit(main())
