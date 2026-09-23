#!/usr/bin/env python3
"""Task 73 Part B.1 -- SPLIT (b): ENGINE ERA.

WHAT THIS PRODUCES
------------------
    $ python3 b1_era.py
    the four conditional counts and the base rate, per engine era.

(X) THE ERA IS A PROXY, NOT A RECORD.  The engine's own serve line is nowhere
in the store.  The closest the store has is `engine.root` + `max_model_len` as
the brain PROBED them at boot (`brain_started`), and that is what is used here.

Two limits worth more than the numbers: `brain_started` rows only begin at
2026-09-13T23:19:51Z, so 98 of 164 promise turns predate ANY boot row and have
no recorded era at all; and eras E2-E5 (EXL3-K4.25, nvidia NVFP4, the first
`local-inference-lab` line) contain ZERO promise turns.  Three populated cells,
one of them with eight turns.

READ-ONLY.  No request leaves the box.
"""
import json as J
from collections import Counter, defaultdict
from b1_promise import load

c, P = load()

eras, prev = [], None
for ts, j in [(t, J.loads(s)) for t, s in c.execute(
        "select ts,json from ledger where json_extract(json,'$.event')='brain_started' "
        "order by ts")]:
    e = j.get("engine") or {}
    k = (e.get("root"), e.get("max_model_len"))
    if k != prev:
        eras.append((ts, k)); prev = k

def era_of(ts):
    if ts < eras[0][0]:
        return "E0 -- no brain_started row exists (before 2026-09-13T23:19Z)"
    lab = None
    for i, (a, k) in enumerate(eras):
        if a <= ts:
            lab = f"E{i+1} {str(k[0]).split('/')[-1][:44]} maxlen={k[1]}"
        else:
            break
    return lab

pop = [p for p in P if p["has_tl"]]
by = defaultdict(list)
for p in pop:
    by[era_of(p["ts"])].append(p)

for lab in sorted(by, key=lambda l: min(x["ts"] for x in by[l])):
    sub = by[lab]
    bysess = defaultdict(list)
    for p in sub:
        bysess[p["sess"]].append(p)
    t, first = Counter(), 0
    for _, rs in bysess.items():
        rs.sort(key=lambda r: r["ts"])
        prev = None
        for p in rs:
            if prev is None:
                first += 1
            else:
                t[("kept" if prev["kept"] else "missed",
                   "kept" if p["kept"] else "missed")] += 1
            prev = p
    kk, mk = t[("kept", "kept")], t[("kept", "missed")]
    km, mm = t[("missed", "kept")], t[("missed", "missed")]
    kept = sum(1 for p in sub if p["kept"])
    print(lab)
    print(f"   {min(x['ts'] for x in sub)[:16]} .. {max(x['ts'] for x in sub)[:16]}   "
          f"{len(sub)} promise turns, {kept} kept ({kept/len(sub):.0%} base rate)")
    print(f"   kk={kk:3} mk={mk:3} km={km:3} mm={mm:3}   "
          f"miss|kept={mk/max(kk+mk,1):.0%} (n={kk+mk})   "
          f"miss|miss={mm/max(km+mm,1):.0%} (n={km+mm})   (no prior: {first})")
print()
print("eras E2-E5 (2026-09-21 .. 2026-09-22) contain ZERO promise turns and so "
      "print no row at all.")
