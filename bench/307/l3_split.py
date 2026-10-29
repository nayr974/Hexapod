#!/usr/bin/env python3
"""307 step 2 on gx10-1: his turns' first-clause L3, split by whether the
BRAIN'S OWN TTS client had made a request in the previous 300 s.

Why this pool and not 299's.  299's `first`/`later` split (results 299 s5,
piece a) classifies a turn by the gap to HIS PREVIOUS TURN -- verified, it
reproduces its published n=11/n=19 exactly only under that rule.  What decides
whether the pooled HTTP connection is warm is every request THE BRAIN'S CLIENT
made, which includes each later clause of the robot's own replies and its
unprompted speech, not only the first clause of his turns.  That pool is on
this box, in `tts_trace`.

Clocks: every stamp here is the brain's own (`t0_ts` + `clauses[].t_request_ms`
from one `(now_wall, now_monotonic)` pair in `TtsTrace.row`), so no cross-box
arithmetic happens and the ~3 s gx10-1/gx10-2 skew enters nothing -- 291's
part 1.8 method, handled by elimination.

Store read-only (`?mode=ro`; `Store.open` takes the write lock the live brain
holds).  His turns are `role='user' AND source IN ('voice','web')`.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sqlite3

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
EVENT = "tts_trace"


def P(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def pct(xs: list[float], p: float) -> float:
    if not xs:
        return float("nan")
    ys = sorted(xs)
    if len(ys) == 1:
        return ys[0]
    k = (len(ys) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(ys) - 1)
    return ys[lo] + (ys[hi] - ys[lo]) * (k - lo)


def line(name: str, xs: list[float]) -> str:
    return (f"  {name:<22} n={len(xs):>3} p50={pct(xs,0.50):>8.1f} "
            f"p95={pct(xs,0.95):>8.1f} max={(max(xs) if xs else float('nan')):>8.1f}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-10-26T05:15:36Z")
    ap.add_argument("--gap-seconds", type=float, default=300.0)
    ap.add_argument("--pool-lead-hours", type=float, default=6.0)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()

    conn = sqlite3.connect(DB, uri=True)
    since = P(a.since)
    pool_from = (since - dt.timedelta(hours=a.pool_lead_hours)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # (1) the pool: every request this client put on the wire, wall-stamped.
    rows = conn.execute(
        "SELECT l.ts, l.json FROM ledger l WHERE l.source='gateway'"
        " AND json_extract(l.json,'$.event')=? AND l.ts >= ? ORDER BY l.ts",
        (EVENT, pool_from),
    ).fetchall()
    pool: list[dt.datetime] = []
    by_run: dict[str, dict] = {}
    for ts, raw in rows:
        d = json.loads(raw)
        t0 = d.get("t0_ts")
        if not t0:
            continue
        t0d = P(t0)
        for cl in d.get("clauses") or []:
            tr = cl.get("t_request_ms")
            if tr is None:
                continue
            pool.append(t0d + dt.timedelta(milliseconds=float(tr)))
        rid = d.get("run_id")
        if rid and rid not in by_run:
            by_run[rid] = d
    pool.sort()
    print(f"# tts_trace rows from {pool_from}: {len(rows)}; clause requests in the pool: {len(pool)}")

    # (2) the ARRIVING baseline: does any row carry a connect field today?
    keys: set[str] = set()
    for _ts, raw in rows:
        for cl in (json.loads(raw).get("clauses") or []):
            keys |= set(cl.keys())
    connect = sorted(k for k in keys if "connect" in k or "socket" in k)
    print(f"# clause keys carrying 'connect'/'socket' on those rows: {connect or 'NONE'} "
          f"(of {len(keys)} distinct clause keys)")

    # (3) his turns
    turns = conn.execute(
        "SELECT ts, source, run_id FROM turns WHERE role='user'"
        " AND source IN ('voice','web') AND run_id IS NOT NULL AND ts >= ? ORDER BY ts",
        (a.since,),
    ).fetchall()
    src: dict[str, int] = {}
    for _ts, s, _r in turns:
        src[s] = src.get(s, 0) + 1
    print(f"# his turns with a run_id since {a.since}: {len(turns)}  per-source: {src}")

    out = []
    for ts, source, run_id in turns:
        d = by_run.get(run_id)
        if d is None:
            row = conn.execute(
                "SELECT l.json FROM ledger l WHERE l.source='gateway'"
                " AND json_extract(l.json,'$.event')=?"
                " AND json_extract(l.json,'$.run_id')=? ORDER BY l.ts LIMIT 1",
                (EVENT, run_id),
            ).fetchone()
            d = json.loads(row[0]) if row else None
        if d is None:
            out.append({"turn_ts": ts, "run_id": run_id, "source": source, "why": "no tts_trace row"})
            continue
        cls = [c for c in (d.get("clauses") or []) if c.get("index") == 0]
        if not cls:
            out.append({"turn_ts": ts, "run_id": run_id, "source": source, "why": "no clause 0"})
            continue
        c0 = cls[0]
        tr, fb = c0.get("t_request_ms"), c0.get("t_engine_first_byte_ms")
        if tr is None or fb is None:
            out.append({"turn_ts": ts, "run_id": run_id, "source": source,
                        "why": "clause 0 has no first byte", "error": c0.get("error")})
            continue
        req_wall = P(d["t0_ts"]) + dt.timedelta(milliseconds=float(tr))
        prior = [x for x in pool if x < req_wall - dt.timedelta(milliseconds=1)]
        gap = (req_wall - max(prior)).total_seconds() if prior else float("inf")
        out.append({
            "turn_ts": ts, "run_id": run_id, "source": source,
            "l3_ms": round(float(fb) - float(tr), 3),
            "chars": c0.get("chars"), "emit_reason": c0.get("emit_reason"),
            "req_wall": req_wall.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
            "prev_client_request_gap_s": None if prior == [] else round(gap, 1),
            "class": "first" if gap > a.gap_seconds else "later",
        })

    good = [r for r in out if "l3_ms" in r]
    bad = [r for r in out if "l3_ms" not in r]
    print(f"# turns with a timed first clause: {len(good)}; excluded by absence of the subject: {len(bad)}")
    for r in bad:
        print(f"#   {r['turn_ts']} {r['run_id']}: {r['why']}")
    f = [r["l3_ms"] for r in good if r["class"] == "first"]
    lat = [r["l3_ms"] for r in good if r["class"] == "later"]
    print(f"\nL3 (brain-side first-clause first byte), split on the CLIENT'S OWN pool, gap>{a.gap_seconds:.0f}s:")
    print(line("all", [r["l3_ms"] for r in good]))
    print(line("first", f))
    print(line("later", lat))
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(out, fh, indent=1)
            fh.write("\n")
        print(f"\n# rows -> {a.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
