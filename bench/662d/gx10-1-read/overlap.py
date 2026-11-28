#!/usr/bin/env python3
"""662d p6: clause-0 TTS first byte split by Tier B overlap (method of bench/299, brain-side, one clock: gx10-1)."""
import csv, datetime as dt, statistics as st, sys, collections
D = sys.argv[1]
def iso(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
def rd(n): return list(csv.DictReader(open(f"{D}/{n}.tsv"), delimiter="\t"))
def pct(xs, p):
    xs = sorted(xs); k = (len(xs)-1)*p; f = int(k); c = min(f+1, len(xs)-1)
    return xs[f] + (xs[c]-xs[f])*(k-f)
tts, tb, late = rd("q1_tts"), rd("q2_tierb"), rd("q3_rows")
lc_runs = {r["run_id"] for r in late if r["ev"] == "late_context"}
calls = []
for r in tb:
    e = iso(r["end_ts"]); s = e - dt.timedelta(milliseconds=float(r["total_ms"]))
    calls.append((s, e, r["consumer"] or "(none)", r["for_run"] or r["run_id"]))
rows = []
for r in tts:
    if not r["fb_ms"] or r["err"]: continue
    t0 = iso(r["t0_ts"]); a = t0 + dt.timedelta(milliseconds=float(r["req_ms"])); b = t0 + dt.timedelta(milliseconds=float(r["fb_ms"]))
    fb = float(r["fb_ms"]) - float(r["req_ms"])
    ov = [(c, (min(b, e) - max(a, s)).total_seconds()*1000, s, e, fr) for s, e, c, fr in calls if s < b and e > a]
    rows.append(dict(run=r["run_id"], t0=r["t0_ts"], a=a, b=b, fb=fb, ov=ov, reply=r["run_id"] in lc_runs))
def summ(label, xs):
    if not xs: print(f"  {label}: n=0"); return
    print(f"  {label}: n={len(xs)} p50={pct(xs,.5):.1f} p95={pct(xs,.95):.1f} max={max(xs):.1f}")
for pop, sel in (("all reachy tts_trace", lambda r: True), ("replies to his turn (late_context row)", lambda r: r["reply"])):
    P = [r for r in rows if sel(r)]
    print(f"== {pop}: {len(P)} rows, t0 {min(r['t0'] for r in P)} .. {max(r['t0'] for r in P)}")
    for lab, f in (("any Tier B", lambda o: True), ("late_context (commit-time)", lambda o: o[0]=="late_context"),
                   ("late_context of THIS run", None), ("afterthought", lambda o: o[0]=="afterthought")):
        if f is None:
            yes = [r["fb"] for r in P if any(o[0]=="late_context" and o[4]==r["run"] for o in r["ov"])]
            no = [r["fb"] for r in P if not any(o[0]=="late_context" and o[4]==r["run"] for o in r["ov"])]
        else:
            yes = [r["fb"] for r in P if any(f(o) for o in r["ov"])]
            no = [r["fb"] for r in P if not any(f(o) for o in r["ov"])]
        print(f" split by {lab}:"); summ("overlap   ", yes); summ("no overlap", no)
        if yes and no: print(f"  p50 diff = {pct(yes,.5)-pct(no,.5):+.1f} ms")
    cnt = collections.Counter(o[0] for r in P for o in r["ov"]); print("  overlapping consumers:", dict(cnt))
