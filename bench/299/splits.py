#!/usr/bin/env python3
"""299: the derived splits, from `overlap_read.py`'s per-turn JSON and the
639-clause control `chunk_read.py` writes.

Every figure quoted in `docs/results/299-...` that is not a raw log line comes
out of here, so the results file can be re-derived in one command. Short by
design.

Usage: splits.py --turns bench/299/turns.json --control <before-639.json>
"""
import argparse
import csv
import datetime as dt
import json
from math import comb


def iso(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    i = (len(xs) - 1) * q
    lo = int(i)
    hi = min(lo + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (i - lo), 1)


def line(label, xs):
    print("%-40s n=%3d p50=%7s p95=%7s max=%7s"
          % (label, len(xs), pct(xs, .5), pct(xs, .95),
             round(max(xs), 1) if xs else None))


def fisher(a, b, c, d):
    """Two-sided Fisher exact on the 2x2 [[a,b],[c,d]]."""
    def p(i, j, k, l):
        return comb(i + j, i) * comb(k + l, k) / comb(i + j + k + l, i + k)
    obs, tot = p(a, b, c, d), 0.0
    for i in range(0, min(a + b, a + c) + 1):
        j, k, l = a + b - i, a + c - i, c + d - (a + c - i)
        if j < 0 or k < 0 or l < 0:
            continue
        q = p(i, j, k, l)
        if q <= obs + 1e-12:
            tot += q
    return tot


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--turns", required=True)
    ap.add_argument("--control", required=True)
    ap.add_argument("--block-gap-s", type=float, default=300.0)
    ap.add_argument("--threshold-ms", type=float, default=602.3,
                    help="the control's own p95, from results 291")
    a = ap.parse_args()

    T = sorted(json.load(open(a.turns))["turns"], key=lambda t: t["acc"])
    C = json.load(open(a.control))
    his = {t["rid"] for t in T}
    ctl = [r["first_chunk_ms"] for r in C if r["rid"] not in his]
    inside = [r["first_chunk_ms"] for r in C if r["rid"] in his]

    print("# the two populations")
    line("control, 639 clauses as 291 read it", [r["first_chunk_ms"] for r in C])
    line("control MINUS his 30 (service-side)", ctl)
    line("his 30, service-side first chunk", inside)
    line("his 30, brain-side L3", [t["L3_ms"] for t in T])
    print("his 30 are %d of the control's %d clauses: the control CONTAINS them"
          % (len(inside), len(C)))

    print("\n# where his 30 ms sit: inside the service, or outside it")
    line("service first chunk (since_accept idx0)",
         [t["since_accept_ms"] for t in T])
    line("outside the service (L3 - since_accept)",
         [round(t["L3_ms"] - t["since_accept_ms"], 1) for t in T])
    line("service lock wait", [t["lock_wait_ms"] for t in T])
    line("chunk-0 prefill", [t["prefill_ms"] for t in T])
    line("chunk-0 decode", [t["decode_ms"] for t in T])

    print("\n# the brief's splits (overlap against no overlap, on L3)")
    for key, label in (("gran_ms", "Granite second pass"),
                       ("dec_ms", "decision service"),
                       ("tierb_ms", "Tier B (journal, end-stamp only)"),
                       ("tierb_running_max", "Tier B (1 Hz record)")):
        on = [t["L3_ms"] for t in T if (t.get(key) or 0) > 0]
        off = [t["L3_ms"] for t in T if (t.get(key) or 0) == 0]
        print("%-34s overlap n=%2d p50=%7s p95=%7s | none n=%2d p50=%7s p95=%7s"
              % (label, len(on), pct(on, .5), pct(on, .95),
                 len(off), pct(off, .5), pct(off, .95)))
    print("Granite requests ENDING inside a TTS first-chunk window: %d of 30"
          % sum(1 for t in T if t.get("gran_end_in")))

    print("\n# first clause of a conversation block against a later one")
    prev, groups = None, {"first": [], "later": []}
    for t in T:
        w = iso(t["acc"])
        k = "first" if prev is None or (w - prev).total_seconds() > a.block_gap_s else "later"
        groups[k].append(t)
        prev = w
    for k in ("first", "later"):
        line("outside-service, %s clause of a block" % k,
             [round(t["L3_ms"] - t["since_accept_ms"], 1) for t in groups[k]])

    print("\n# the tail as a RATE, which n=30 can carry and a p95 cannot")
    hi_his = sum(1 for v in inside if v > a.threshold_ms)
    hi_ctl = sum(1 for v in ctl if v > a.threshold_ms)
    p = fisher(hi_his, len(inside) - hi_his, hi_ctl, len(ctl) - hi_ctl)
    print("service first chunk > %.1f ms: his %d/%d = %.1f%%, "
          "the other clauses %d/%d = %.1f%%, Fisher two-sided p=%.3f"
          % (a.threshold_ms, hi_his, len(inside), 100 * hi_his / len(inside),
             hi_ctl, len(ctl), 100 * hi_ctl / len(ctl), p))
    print("his p95 is interpolated between ranks %d and %d of %d: "
          "the two slowest clauses ARE the p95"
          % (int((len(inside) - 1) * .95) + 1, int((len(inside) - 1) * .95) + 2,
             len(inside)))


if __name__ == "__main__":
    main()
