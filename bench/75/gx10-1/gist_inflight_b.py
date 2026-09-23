#!/usr/bin/env python3
"""Task 75 Part A, SECOND ROUTE. Three independent checks on route A's result:

  R1. the gist window rebuilt from the row's OTHER two stamps (`at` - call_ms)
      instead of `started_at` + call_ms -- a different pair of fields.
  R2. a PLACEBO: the same test with every gist window shifted by +-N seconds.
      If "in flight" is really doing the work, the placebo must be null.
  R3. THE CONFOUND. The SpeechProbe yield means a gist call can only be in
      flight if the robot has been quiet for a while, so the in-flight arm is
      made of CONVERSATION-OPENING replies. Matched on silence-before, does
      the difference survive?

Reads only, store read-only, one box's clock throughout.
"""
import sqlite3, json, math, bisect, statistics as st
from datetime import datetime, timezone

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
SESSION = "reachy"

def iso(s):
    if s is None: return None
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()

db = sqlite3.connect(DB, uri=True)

# --- gist windows, BOTH ways ------------------------------------------------
GQ = """SELECT json FROM ledger WHERE writer='perception.gist'
        AND json_extract(json,'$.event')='gist_call' ORDER BY ts"""
w_start, w_at, disagree = [], [], []
for (j,) in db.execute(GQ):
    d = json.loads(j)
    s, a, ms = iso(d.get("started_at")), iso(d.get("at")), d.get("call_ms")
    if not ms: continue
    if s is not None:
        w_start.append((s, s + ms / 1000.0))
    if a is not None:
        w_at.append((a - ms / 1000.0, a))
    if s is not None and a is not None:
        disagree.append(abs((a - ms / 1000.0) - s))
w_start.sort(); w_at.sort()
print("R1 field cross-check")
print(f"  windows from started_at+call_ms : {len(w_start)}")
print(f"  windows from at-call_ms         : {len(w_at)}")
print(f"  |start_from_at - started_at|  p50 {st.median(disagree)*1000:.1f} ms  "
      f"max {max(disagree)*1000:.1f} ms  n={len(disagree)}")

# --- replies ----------------------------------------------------------------
TQ = """SELECT json FROM ledger
        WHERE json_extract(json,'$.event')='tts_trace'
          AND json_extract(json,'$.reason')='audio_end'
          AND json_extract(json,'$.session_id')=?
        ORDER BY ts"""
traces = []
for (j,) in db.execute(TQ, (SESSION,)):
    d = json.loads(j)
    t0 = iso(d.get("t0_ts"))
    cl = sorted(d.get("clauses", []), key=lambda c: c["index"])
    c0 = next((c for c in cl if c["index"] == 0), None)
    if t0 is None or c0 is None: continue
    if c0.get("t_request_ms") is None or c0.get("t_engine_first_byte_ms") is None: continue
    tot = d.get("totals") or {}
    end = tot.get("t_last_sent_ms") or tot.get("t_last_chunk_ms") or c0.get("t_end_ms") or 0
    traces.append(dict(t0=t0,
                       t_req=t0 + c0["t_request_ms"] / 1000.0,
                       t_end=t0 + end / 1000.0,
                       fb=c0["t_engine_first_byte_ms"] - c0["t_request_ms"],
                       emit=c0.get("emit_reason"),
                       chars=c0.get("chars")))
traces.sort(key=lambda r: r["t_req"])
# silence before: seconds from the PREVIOUS reply's audio end to this request
prev_end = None
for r in traces:
    r["silence_before"] = None if prev_end is None else r["t_req"] - prev_end
    prev_end = max(prev_end or 0, r["t_end"])

GS_MIN = min(s for s, e in w_start); GE_MAX = max(e for s, e in w_start)
starts = [s for s, e in w_start]
def nearest(t):
    i = bisect.bisect_left(starts, t); best = 1e9
    for k in (i - 1, i):
        if 0 <= k < len(starts): best = min(best, abs(starts[k] - t))
    return best

pop = [r for r in traces
       if GS_MIN <= r["t_req"] <= GE_MAX and nearest(r["t_req"]) <= 180.0]
print(f"\npopulation (same as route A): {len(pop)}")

def inflight(t, windows):
    ss = [s for s, e in windows]
    i = bisect.bisect_right(ss, t) - 1
    return i >= 0 and windows[i][1] >= t

def pct(v, p):
    v = sorted(v); return v[min(len(v) - 1, int(len(v) * p))]

def report(tag, windows, shift=0.0):
    W = [(s + shift, e + shift) for s, e in windows]
    a = [r for r in pop if inflight(r["t_req"], W)]
    b = [r for r in pop if not inflight(r["t_req"], W)]
    fa, fb_ = [r["fb"] for r in a], [r["fb"] for r in b]
    da = (pct(fa, .5) - pct(fb_, .5)) if fa else float("nan")
    print(f"  {tag:34s} in-flight n={len(a):3d} p50 {pct(fa,.5) if fa else float('nan'):8.1f} "
          f"| clear n={len(b):3d} p50 {pct(fb_,.5):8.1f} | delta p50 {da:+8.1f} ms")
    return a, b

print("\nR1 the same test off each field pair")
a1, b1 = report("started_at + call_ms", w_start)
a2, b2 = report("at - call_ms", w_at)

print("\nR2 PLACEBO: the gist grid shifted (the effect must vanish)")
for sh in (-40, -20, -10, +10, +20, +30, +40, +180, +3600):
    report(f"shift {sh:+5d} s", w_start, sh)

print("\nR3 THE CONFOUND: silence before the reply")
sb_a = [r["silence_before"] for r in a1 if r["silence_before"] is not None]
sb_b = [r["silence_before"] for r in b1 if r["silence_before"] is not None]
print(f"  in-flight: n={len(sb_a)} p10 {pct(sb_a,.1):.1f}s p50 {pct(sb_a,.5):.1f}s")
print(f"  clear    : n={len(sb_b)} p10 {pct(sb_b,.1):.1f}s p50 {pct(sb_b,.5):.1f}s")
print(f"  clear with silence_before >= 120 s: {sum(1 for x in sb_b if x>=120)}")

for floor in (60, 120, 300):
    A = [r for r in a1 if (r["silence_before"] or 1e9) >= floor]
    B = [r for r in b1 if (r["silence_before"] or 1e9) >= floor]
    fa, fbb = [r["fb"] for r in A], [r["fb"] for r in B]
    if not fa or not fbb:
        print(f"  matched silence>={floor}s: n={len(fa)}/{len(fbb)} -- too few"); continue
    print(f"  matched silence>={floor:4d}s: IN FLIGHT n={len(fa):3d} p50 {pct(fa,.5):8.1f} p90 {pct(fa,.9):8.1f}"
          f" | CLEAR n={len(fbb):3d} p50 {pct(fbb,.5):8.1f} p90 {pct(fbb,.9):8.1f}"
          f" | delta p50 {pct(fa,.5)-pct(fbb,.5):+8.1f} ms")
    sd = st.pstdev(fbb)
    mde = 2.8016 * sd * math.sqrt(1/len(fa) + 1/len(fbb))
    print(f"      matched-arm sd(clear)={sd:.0f} ms  MDE(0.05,0.80)={mde:.0f} ms")

# exact rank test on the matched set, since n is small and the tail is fat
def mwu_p(x, y):
    """Mann-Whitney U, normal approximation with tie correction."""
    import collections
    all_v = sorted(x + y)
    rank = {}
    i = 0
    while i < len(all_v):
        j = i
        while j + 1 < len(all_v) and all_v[j + 1] == all_v[i]: j += 1
        r = (i + j) / 2.0 + 1
        for k in range(i, j + 1): rank[all_v[k]] = r
        i = j + 1
    n1, n2 = len(x), len(y)
    R1 = sum(rank[v] for v in x)
    U = R1 - n1 * (n1 + 1) / 2.0
    mu = n1 * n2 / 2.0
    sigma = math.sqrt(n1 * n2 * (n1 + n2 + 1) / 12.0)
    z = (U - mu) / sigma
    return z, math.erfc(abs(z) / math.sqrt(2))

for floor in (0, 120):
    A = [r["fb"] for r in a1 if (r["silence_before"] or 1e9) >= floor]
    B = [r["fb"] for r in b1 if (r["silence_before"] or 1e9) >= floor]
    z, p = mwu_p(A, B)
    print(f"  Mann-Whitney (silence>={floor}s): n={len(A)}/{len(B)}  z={z:+.2f}  p={p:.4g}")

# --- R4: what is the first clause's first byte made of when clear? ----------
fbb = [r["fb"] for r in pop]
print(f"\ncontrol on the metric itself: whole population n={len(fbb)} "
      f"p50 {pct(fbb,.5):.1f} p90 {pct(fbb,.9):.1f} max {max(fbb):.1f}")
print(f"  replies over 1000 ms first byte: {sum(1 for v in fbb if v>1000)}; "
      f"of those in flight: {sum(1 for r in pop if r['fb']>1000 and inflight(r['t_req'], w_start))}")
