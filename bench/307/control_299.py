#!/usr/bin/env python3
"""307 step 2's CONTROL: recompute results 299's section 5 piece (a) figures
from 299's own committed raw material, before any new row is read.

Inputs (both on origin, written by gx10-2 for results 299):
  bench/299/turns.json       his 30 turns, L3_ms (brain) + since_accept_ms (service)
  bench/299/control-639.json every accepted TTS request in the window, `at` on
                             the SERVICE's clock

Quantities
  outside  = L3_ms - since_accept_ms      (299 section 1's third table row)
  first    = no accepted TTS request in the 300 s before this turn's own accept,
             computed ENTIRELY in the service's clock (the `at`/`acc` stamps),
             so the ~3 s inter-box skew enters nothing -- 291's part 1.8 method
             (handled by elimination: neither box's stamp is subtracted from the
             other's).  `outside` itself is L3, a difference of two BRAIN
             stamps, minus a duration internal to the SERVICE, so a constant
             offset between the boxes cancels exactly.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import statistics


def _parse(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def pct(xs: list[float], p: float) -> float:
    """Linear interpolation on the sorted sample, numpy's default -- the method
    299 used (its p95 is 'interpolated between his second and third slowest')."""
    if not xs:
        return float("nan")
    ys = sorted(xs)
    if len(ys) == 1:
        return ys[0]
    k = (len(ys) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(ys) - 1)
    return ys[lo] + (ys[hi] - ys[lo]) * (k - lo)


def line(name: str, xs: list[float]) -> str:
    return (f"{name:<10} n={len(xs):>3} p50={pct(xs,0.50):>8.1f} "
            f"p95={pct(xs,0.95):>8.1f} max={max(xs) if xs else float('nan'):>8.1f}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--turns", required=True)
    ap.add_argument("--control", required=True)
    ap.add_argument("--gap-seconds", type=float, default=300.0)
    a = ap.parse_args()

    turns = json.loads(pathlib.Path(a.turns).read_text())["turns"]
    ctl = json.loads(pathlib.Path(a.control).read_text())
    accepts = sorted(_parse(r["at"]) for r in ctl)

    out_all: list[float] = []
    out_first: list[float] = []
    out_later: list[float] = []
    rows = []
    for t in turns:
        outside = round(t["L3_ms"] - t["since_accept_ms"], 1)
        acc = _parse(t["acc"])
        prior = [x for x in accepts if x < acc]
        prev = max(prior) if prior else None
        gap_s = (acc - prev).total_seconds() if prev else float("inf")
        is_first = gap_s > a.gap_seconds
        out_all.append(outside)
        (out_first if is_first else out_later).append(outside)
        rows.append({"rid": t["rid"], "run_id": t["run_id"], "turn_ts": t["turn_ts"],
                     "L3_ms": t["L3_ms"], "since_accept_ms": t["since_accept_ms"],
                     "outside_ms": outside, "prev_accept_gap_s": None if prev is None else round(gap_s, 1),
                     "class": "first" if is_first else "later"})

    print(f"turns={len(turns)}  control accepts={len(accepts)}  gap rule={a.gap_seconds:.0f} s")
    print(line("outside", out_all))
    print(line("first", out_first))
    print(line("later", out_later))
    print(f"over 50 ms: {sum(1 for x in out_all if x > 50)} of {len(out_all)}; "
          f"of those first={sum(1 for x in out_first if x > 50)}")
    print("\nthe five over 50 ms:")
    for r in sorted(rows, key=lambda r: -r["outside_ms"])[:6]:
        print(f"  {r['rid']} {r['turn_ts']} outside={r['outside_ms']:>7.1f} "
              f"L3={r['L3_ms']:>7.1f} service={r['since_accept_ms']:>8.3f} "
              f"gap={r['prev_accept_gap_s']} {r['class']}")
    pathlib.Path("bench/307/control_299_rows.json").write_text(json.dumps(rows, indent=1) + "\n")
    print(f"\nmedian of outside, raw: {statistics.median(out_all):.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
