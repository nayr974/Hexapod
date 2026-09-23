#!/usr/bin/env python3
"""Task 73 Part B.1 -- SECOND ROUTE TO THE INDEPENDENCE VERDICT.
A Mantel-Haenszel odds ratio for (prior outcome) x (this outcome), STRATIFIED
BY BURST.

WHAT THIS PRODUCES
------------------
    $ python3 b1_mh.py
    per population: the crude (pooled) odds ratio, the number of bursts that
    carry any information at all, and the burst-stratified MH odds ratio.

WHY IT EXISTS
-------------
`b1_independence.py` reaches its verdict by permutation.  This reaches the same
verdict by a different statistic and no randomness.  A burst whose turns all
missed, or all kept, contributes NOTHING to the MH estimate -- which is the
point: those pairs say something about the burst and nothing about the prior
turn.  The collapse from the crude OR to the MH OR is the size of the
confound.

READ-ONLY.  No request leaves the box.
"""
import datetime as dt
from collections import Counter
from b1_promise import load
from b1_independence import bursts

def mh(pop, label, gap_min=10.0):
    bs = bursts(pop, gap_min)
    num = den = 0.0
    used = 0
    crude = Counter()
    for b in bs:
        t = Counter()
        for x, y in zip(b, b[1:]):
            t[(bool(x["kept"]), bool(y["kept"]))] += 1
            crude[(bool(x["kept"]), bool(y["kept"]))] += 1
        a, bb = t[(False, False)], t[(False, True)]   # miss/kept after a MISS
        cc, d = t[(True, False)], t[(True, True)]     # miss/kept after a KEPT
        n = a + bb + cc + d
        if n == 0:
            continue
        if (a + bb) == 0 or (cc + d) == 0 or (a + cc) == 0 or (bb + d) == 0:
            continue                                   # no information here
        used += 1
        num += a * d / n
        den += bb * cc / n
    ck = crude[(True, False)] / max(crude[(True, False)] + crude[(True, True)], 1)
    cm = crude[(False, False)] / max(crude[(False, False)] + crude[(False, True)], 1)
    cor = (crude[(False, False)] * crude[(True, True)]) / max(
        crude[(False, True)] * crude[(True, False)], 1e-9)
    print(f"{label}")
    print(f"  crude odds ratio (pooled, ignoring bursts) : {cor:6.2f}   "
          f"miss|kept={ck:.0%}  miss|miss={cm:.0%}")
    print(f"  bursts carrying any information            : {used} of {len(bs)}")
    print(f"  Mantel-Haenszel OR, stratified by burst    : "
          f"{(num/den) if den else float('nan'):6.2f}")
    print()

_, P = load()
pop = [p for p in P if p["has_tl"]]
mh(pop, "all sessions")
mh([p for p in pop if p["sess"] != "bench19-speak"], "bench19-speak excluded")
mh([p for p in pop if p["sess"] == "reachy"], "session 'reachy' only")
mh(pop, "all sessions, burst gap 2 min instead of 10 (sensitivity)", gap_min=2.0)
