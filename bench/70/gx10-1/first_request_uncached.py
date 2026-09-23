#!/usr/bin/env python3
"""Ryan's first request's UNCACHED token count, per genuine voice turn.

READ-ONLY: opens the store `mode=ro` with `PRAGMA query_only = ON` and issues
one SELECT. Nothing here writes to the store and nothing is sent to the engine.

WHY THE OBVIOUS METRIC IS WRONG
-------------------------------
Request 1 is the aborted first-clause request. An aborted request returns no
usage block, so ITS OWN `cached_tokens` is NULL. `prompt - COALESCE(cached, 0)`
on that row returns the whole prompt (about 22,000 at the median), which is not
an uncached count. The uncached figure is

    request 1's prompt_tokens  -  the run's cached_tokens from the COMPLETED sibling

which is `docs/rules/turn-latency-invariants.md`'s own instrument caveat
applied. On turn 7233 that is 26,086 - 25,600 = 486, the number results 70
Part A.1 decomposes segment by segment.

`model_gateway` rows are DOUBLE-DECODED, hence json_extract(json_extract(...)).
`turns` carries its own indexed `run_id`, so the turn->request join is exact.
"""

from __future__ import annotations

import argparse
import pathlib
import sqlite3
import statistics

DEFAULT_STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"

GW_SQL = """
SELECT json_extract(json_extract(l.json,'$'),'$.tags.consumer'),
       json_extract(json_extract(l.json,'$'),'$.tags.run_id'),
       json_extract(json_extract(l.json,'$'),'$.prompt_tokens'),
       json_extract(json_extract(l.json,'$'),'$.cached_tokens'),
       l.ts
FROM ledger l WHERE l.source='model_gateway' AND l.ts >= ?
"""

TURNS_SQL = """
SELECT id, ts, run_id FROM turns
 WHERE session_id='reachy' AND role='user' AND source='voice'
   AND {spk} AND ts >= ? AND ts < ?
 ORDER BY ts
"""


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--store", type=pathlib.Path, default=DEFAULT_STORE)
    p.add_argument("--since", default="2026-09-21")
    p.add_argument("--until", default="2100-01-01")
    a = p.parse_args()

    uri = f"file:{a.store}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.execute("PRAGMA query_only = ON")
    try:
        by_run: dict[str, list] = {}
        for consumer, run_id, pt, ct, ts in con.execute(GW_SQL, (a.since,)):
            if consumer == "turn" and run_id:
                by_run.setdefault(run_id, []).append((ts, pt, ct))

        print(f"store    file:{a.store}?mode=ro  (read-only; PRAGMA query_only)")
        print(f"filters  since={a.since}  until={a.until}")
        print()
        for label, spk in (
            ("speaker='speaker_1'", "speaker='speaker_1'"),
            ("speaker IS NULL OR 'speaker_1'", "(speaker IS NULL OR speaker='speaker_1')"),
        ):
            vals = []
            for _tid, _tts, run_id in con.execute(
                TURNS_SQL.format(spk=spk), (a.since, a.until)
            ):
                rs = sorted(by_run.get(run_id, []))
                if not rs or rs[0][1] is None:
                    continue
                sealed = next((r[2] for r in rs if r[2] is not None), None)
                if sealed is None:
                    continue
                vals.append(rs[0][1] - sealed)
            if not vals:
                print(f"  {label:34} no rows")
                continue
            u = sorted(vals)
            print(
                f"  {label:34} n={len(u):4d}  p50={statistics.median(u):7.1f}"
                f"  mean={statistics.fmean(u):7.1f}  min={min(u)}  max={max(u)}"
                f"  <800={sum(1 for x in u if x < 800)}"
            )
        print()
        print("  Nothing here writes to the store.")
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
