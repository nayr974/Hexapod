#!/usr/bin/env python3
"""662d p6 part 2: (a) split by Tier B in flight AT the clause-0 request instant (window-length independent);
(b) the commit-time late_context call's start/end relative to clause-0 request and first byte."""
import csv, datetime as dt, sys, collections
D = sys.argv[1]
def iso(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
def rd(n): return list(csv.DictReader(open(f"{D}/{n}.tsv"), delimiter="\t"))
def pct(xs, p):
    xs = sorted(xs); k = (len(xs)-1)*p; f = int(k); c = min(f+1, len(xs)-1)
    return xs[f] + (xs[c]-xs[f])*(k-f)
def s(xs): return f"n={len(xs)} p50={pct(xs,.5):.1f} p95={pct(xs,.95):.1f}" if xs else "n=0"
tts, tb, late = rd("q1_tts"), rd("q2_tierb"), rd("q3_rows")
lc_runs = {r["run_id"] for r in late if r["ev"] == "late_context"}
calls = []
for r in tb:
    e = iso(r["end_ts"]); st = e - dt.timedelta(milliseconds=float(r["total_ms"]))
    calls.append((st, e, r["consumer"] or "(none)", r["for_run"] or r["run_id"], float(r["total_ms"]), r["err"]))
P = []
for r in tts:
    if not r["fb_ms"] or r["err"] or r["run_id"] not in lc_runs: continue
    t0 = iso(r["t0_ts"]); a = t0 + dt.timedelta(milliseconds=float(r["req_ms"])); b = t0 + dt.timedelta(milliseconds=float(r["fb_ms"]))
    P.append((r, a, b, float(r["fb_ms"]) - float(r["req_ms"])))
print("(a) replies: Tier B in flight at the clause-0 request instant")
for lab, f in (("any", lambda c: True), ("late_context", lambda c: c[2]=="late_context")):
    y = [fb for r,a,b,fb in P if any(f(c) and c[0] <= a < c[1] for c in calls)]
    n = [fb for r,a,b,fb in P if not any(f(c) and c[0] <= a < c[1] for c in calls)]
    print(f"  {lab}: in flight {s(y)} | not {s(n)} | p50 diff {pct(y,.5)-pct(n,.5):+.1f}")
# overlap ms in first 500 ms of window only (equal exposure)
y=[fb for r,a,b,fb in P if any(c[0] < a+dt.timedelta(milliseconds=500) and c[1] > a for c in calls)]
n=[fb for r,a,b,fb in P if not any(c[0] < a+dt.timedelta(milliseconds=500) and c[1] > a for c in calls)]
print(f"  any Tier B in [req, req+500ms]: {s(y)} | not {s(n)} | p50 diff {pct(y,.5)-pct(n,.5):+.1f}")
print("(b) this run's late_context call vs clause-0 (ms, relative to clause-0 request)")
st_rel, en_rel, dur, fb_l, end_minus_fb, shift = [], [], [], [], [], []
for r,a,b,fb in P:
    mine = [c for c in calls if c[2]=="late_context" and c[3]==r["run_id"]]
    if not mine: continue
    c = mine[0]
    st_rel.append((c[0]-a).total_seconds()*1000); en_rel.append((c[1]-a).total_seconds()*1000); dur.append(c[4]); fb_l.append(fb)
    shift.append((b-c[0]).total_seconds()*1000)  # how much later it would start if started at first byte
print("  start-req", s(st_rel)); print("  end-req  ", s(en_rel)); print("  total_ms ", s(dur)); print("  fb (same runs)", s(fb_l))
print("  start delay if moved to first byte (fb_abs - start)", s(shift))
print("  ends after req (overlaps window start):", sum(1 for x in en_rel if x>0), "of", len(en_rel))
lc = [c for c in calls if c[2]=="late_context"]
print("  all late_context calls total_ms", s([c[4] for c in lc]), "errors", sum(1 for c in lc if c[5]))
