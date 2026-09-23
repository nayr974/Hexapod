#!/usr/bin/env python3
"""Task 73 Part B.1 -- THE INDEPENDENCE TEST.  A within-burst permutation.

WHAT THIS PRODUCES
------------------
    $ python3 b1_independence.py
    per population: the burst count, the observed lag-1 lift, and the null
    distribution of that lift when outcomes are shuffled INSIDE each burst.

THE ASSUMPTION THIS TESTS, STATED
---------------------------------
The four counts of B.1 are a lag-1 autocorrelation.  Reading them as a
conditional rate assumes the draws are exchangeable GIVEN the prior turn's
outcome.  The store denies it: misses come in runs (12 and 9 on 2026-09-12,
6 on 2026-09-14, 5 on 2026-09-23), and any positive serial dependence --
including dependence from a slowly-varying hidden cause that has nothing to do
with the prior turn's CONTENT -- produces the same 2x2.

The null here preserves every burst's own miss count, so ALL clustering and run
structure is preserved; only the ORDER within a burst is randomised.  If the
prior turn's content carries information, the observed lift must sit outside
that null.  It does not.

A burst is a maximal run of promise turns in one session with gaps <= 10 min.

READ-ONLY.  No request leaves the box.
"""
import random, statistics, datetime as dt
from collections import Counter, defaultdict
from b1_promise import load

f = lambda s: dt.datetime.strptime(s[:23], "%Y-%m-%dT%H:%M:%S.%f")
GAP_MIN = 10.0
N_DRAWS = 20000
SEED = 20260923

def bursts(pop, gap_min=GAP_MIN):
    by, out = defaultdict(list), []
    for p in pop:
        by[p["sess"]].append(p)
    for _, rs in by.items():
        rs.sort(key=lambda r: r["ts"])
        cur = [rs[0]]
        for a, b in zip(rs, rs[1:]):
            if (f(b["ts"]) - f(a["ts"])).total_seconds() / 60.0 > gap_min:
                out.append(cur); cur = []
            cur.append(b)
        out.append(cur)
    return out

def lag1(bs):
    t = Counter()
    for b in bs:
        for x, y in zip(b, b[1:]):
            t[(bool(x["kept"]), bool(y["kept"]))] += 1
    return t

def lift(t):
    kk, mk = t[(True, True)], t[(True, False)]
    km, mm = t[(False, True)], t[(False, False)]
    a = mk / (kk + mk) if kk + mk else float("nan")
    b = mm / (km + mm) if km + mm else float("nan")
    return a, b, (b / a if a else float("nan")), (kk, mk, km, mm)

def run(pop, label):
    bs = bursts(pop)
    a, b, l, cells = lift(lag1(bs))
    mixed = sum(1 for x in bs if len(set(bool(p["kept"]) for p in x)) > 1)
    print(f"--- {label}")
    print(f"    bursts={len(bs)}   mixed bursts={mixed}   "
          f"lag-1 pairs={sum(lag1(bs).values())}")
    print(f"    observed: kk={cells[0]} mk={cells[1]} km={cells[2]} mm={cells[3]}   "
          f"miss|kept={a:.0%}  miss|miss={b:.0%}  lift={l:.2f}")
    random.seed(SEED)
    ge, lifts = 0, []
    for _ in range(N_DRAWS):
        perm = []
        for x in bs:
            ks = [bool(p["kept"]) for p in x]
            random.shuffle(ks)
            perm.append([dict(kept=k) for k in ks])
        _, _, ll, _ = lift(lag1(perm))
        if ll == ll:
            lifts.append(ll)
            if ll >= l:
                ge += 1
    lifts.sort()
    print(f"    null (outcomes shuffled INSIDE each burst, {N_DRAWS} draws, "
          f"seed {SEED}):")
    print(f"      median lift={statistics.median(lifts):.2f}   "
          f"95th pct={lifts[int(.95*len(lifts))]:.2f}   "
          f"p(null lift >= observed) = {ge/N_DRAWS:.3f}")
    print()

if __name__ == "__main__":
    _, P = load()
    pop = [p for p in P if p["has_tl"]]
    run(pop, "all sessions")
    run([p for p in pop if p["sess"] != "bench19-speak"], "bench19-speak excluded")
    run([p for p in pop if p["sess"] == "reachy"], "session 'reachy' only")

    bs = bursts(pop)
    pure_m = [x for x in bs if len(x) > 1 and all(not p["kept"] for p in x)]
    pure_k = [x for x in bs if len(x) > 1 and all(p["kept"] for p in x)]
    tot = sum(len(x) - 1 for x in bs if len(x) > 1)
    print(f"bursts of length>1 that are ALL-MISS: {len(pure_m)} "
          f"({sum(len(x)-1 for x in pure_m)} pairs, all missed-after-missed BY CONSTRUCTION)")
    print(f"bursts of length>1 that are ALL-KEPT: {len(pure_k)} "
          f"({sum(len(x)-1 for x in pure_k)} pairs, all kept-after-kept BY CONSTRUCTION)")
    print(f"total lag-1 pairs {tot}; the share sitting inside a PURE burst, and so "
          f"carrying no information about the prior turn at all, is "
          f"{(sum(len(x)-1 for x in pure_m)+sum(len(x)-1 for x in pure_k))/tot:.0%}")
