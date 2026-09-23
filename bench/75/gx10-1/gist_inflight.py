#!/usr/bin/env python3
"""Task 75 Part A: was a perception.gist call IN FLIGHT at the first synthesis
request of Ryan's replies, and did it cost the first clause?

Reads only. Store opened read-only. No request to any service.

Both sides of the join are gx10-1 wall clock (brain and perception both run
here), so no cross-box window is used anywhere in this file.
"""
import sqlite3, json, math, statistics as st
from datetime import datetime, timezone

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
SESSION = "reachy"

def iso(s):
    if s is None: return None
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()

db = sqlite3.connect(DB, uri=True)

# ---------------------------------------------------------------- controls
print("== CONTROLS (a reader returning zero must first be shown rows it MUST find) ==")
for label, q in [
    ("ledger rows all-time",
     "SELECT count(*) FROM ledger"),
    ("tts_trace rows all-time",
     "SELECT count(*) FROM ledger WHERE json_extract(json,'$.event')='tts_trace'"),
    ("tts_trace audio_end session=reachy",
     "SELECT count(*) FROM ledger WHERE json_extract(json,'$.event')='tts_trace'"
     " AND json_extract(json,'$.reason')='audio_end'"
     " AND json_extract(json,'$.session_id')='reachy'"),
    ("gist_call rows all-time",
     "SELECT count(*) FROM ledger WHERE writer='perception.gist'"
     " AND json_extract(json,'$.event')='gist_call'"),
    ("gist_call rows with started_at AND call_ms>0",
     "SELECT count(*) FROM ledger WHERE writer='perception.gist'"
     " AND json_extract(json,'$.event')='gist_call'"
     " AND json_extract(json,'$.started_at') IS NOT NULL"
     " AND json_extract(json,'$.call_ms')>0"),
    ("gist_skipped rows all-time",
     "SELECT count(*) FROM ledger WHERE writer='perception.gist'"
     " AND json_extract(json,'$.event')='gist_skipped'"),
]:
    print(f"  {label:44s} {db.execute(q).fetchone()[0]}")

print("  gist_call span:",
      db.execute("SELECT min(ts),max(ts) FROM ledger WHERE writer='perception.gist'"
                 " AND json_extract(json,'$.event')='gist_call'").fetchone())

# ---------------------------------------------------------------- gist calls
GQ = """SELECT ts, json FROM ledger
        WHERE writer='perception.gist'
          AND json_extract(json,'$.event')='gist_call'
        ORDER BY ts"""
gists = []
for ts, j in db.execute(GQ):
    d = json.loads(j)
    s = iso(d.get("started_at"))
    if s is None or not d.get("call_ms"):
        continue
    gists.append((s, s + d["call_ms"] / 1000.0, d))
gists.sort()
print(f"\ngist call windows usable: {len(gists)}")
GS = [g[0] for g in gists]
GE_MAX = max(g[1] for g in gists)
GS_MIN = min(g[0] for g in gists)

import bisect
def overlapping(a, b):
    """gist windows overlapping [a,b] (closed)."""
    i = bisect.bisect_right(GS, b)
    out = []
    j = i - 1
    while j >= 0 and GS[j] > a - 60.0:   # no call is near 60 s long
        if gists[j][1] >= a:
            out.append(gists[j])
        j -= 1
    return out

def nearest_gist_gap(t):
    """seconds from t to the nearest gist call START (either side)."""
    i = bisect.bisect_left(GS, t)
    best = 1e9
    for k in (i - 1, i):
        if 0 <= k < len(GS):
            best = min(best, abs(GS[k] - t))
    return best

# ---------------------------------------------------------------- traces
TQ = """SELECT ts, json FROM ledger
        WHERE json_extract(json,'$.event')='tts_trace'
          AND json_extract(json,'$.reason')='audio_end'
          AND json_extract(json,'$.session_id')=?
        ORDER BY ts"""
recs = []
skipped = {"no_t0": 0, "no_clause0": 0, "no_stamps": 0, "outside_gist_era": 0,
           "no_gist_nearby": 0}
for ts, j in db.execute(TQ, (SESSION,)):
    d = json.loads(j)
    t0 = iso(d.get("t0_ts"))
    if t0 is None:
        skipped["no_t0"] += 1; continue
    cl = sorted(d.get("clauses", []), key=lambda c: c["index"])
    c0 = next((c for c in cl if c["index"] == 0), None)
    if c0 is None:
        skipped["no_clause0"] += 1; continue
    if c0.get("t_request_ms") is None or c0.get("t_engine_first_byte_ms") is None \
       or c0.get("t_first_chunk_ms") is None:
        skipped["no_stamps"] += 1; continue
    t_req = t0 + c0["t_request_ms"] / 1000.0
    t_fb = t0 + c0["t_engine_first_byte_ms"] / 1000.0
    t_fc = t0 + c0["t_first_chunk_ms"] / 1000.0
    if not (GS_MIN <= t_req <= GE_MAX):
        skipped["outside_gist_era"] += 1; continue
    gap = nearest_gist_gap(t_req)
    if gap > 180.0:                      # perception's gist not running here
        skipped["no_gist_nearby"] += 1; continue
    inst = [g for g in overlapping(t_req, t_req)]
    ovl = [g for g in overlapping(t_req, t_fc)]
    # boundary margin into clause 1 (results 71 §6 rule, unchanged)
    margin = None; pair_kind = None
    c1 = next((c for c in cl if c["index"] == 1), None)
    if c1 is not None and c1.get("t_first_chunk_ms") is not None \
       and c0.get("audio_seconds") is not None and c1.get("t_request_ms") is not None:
        cover = c0["audio_seconds"] + (c0.get("pause_ms") or 0) / 1000.0
        g = (c1["t_first_chunk_ms"] - c0["t_first_chunk_ms"]) / 1000.0
        rd = (c1["t_request_ms"] - c0["t_request_ms"]) / 1000.0
        margin = cover - g
        pair_kind = "stall" if rd > c0["audio_seconds"] else "boundary"
    recs.append(dict(
        ts=ts, t_req=t_req,
        fb_ms=c0["t_engine_first_byte_ms"] - c0["t_request_ms"],
        fc_ms=c0["t_first_chunk_ms"] - c0["t_request_ms"],
        inflight_instant=bool(inst), inflight_overlap=bool(ovl),
        n_ovl=len(ovl),
        remain_ms=(max(g[1] for g in inst) - t_req) * 1000.0 if inst else None,
        margin=margin, pair_kind=pair_kind,
        trimmed=(c0.get("head_trim_ms") is not None),
        run_id=d.get("run_id"),
        emit=c0.get("emit_reason"),
    ))

print("\n== POPULATION ==")
print(f"  usable first-clause replies: {len(recs)}")
print(f"  dropped: {skipped}")
print(f"  span: {recs[0]['ts']} .. {recs[-1]['ts']}")
print(f"  head-trim ON (head_trim_ms not None): {sum(1 for r in recs if r['trimmed'])}"
      f"   OFF: {sum(1 for r in recs if not r['trimmed'])}")

def arms(key):
    a = [r for r in recs if r[key]]
    b = [r for r in recs if not r[key]]
    return a, b

for key, name in (("inflight_instant", "IN FLIGHT AT THE REQUEST INSTANT"),
                  ("inflight_overlap", "OVERLAPPING [t_request, t_first_chunk]")):
    a, b = arms(key)
    print(f"\n  {name}: in-flight n={len(a)}  clear n={len(b)}"
          f"   rate 1 in {len(recs)/len(a):.1f}" if a else
          f"\n  {name}: in-flight n=0  clear n={len(b)}")

# ---------------------------------------------------------------- power FIRST
def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p))]

print("\n== POWER LINE (written before the arm values are read) ==")
KEY = "inflight_instant"
a, b = arms(KEY)
base = [r["fb_ms"] for r in b]
sd = st.pstdev(base) if len(base) > 1 else float("nan")
print(f"  metric: first clause t_engine_first_byte_ms - t_request_ms (ms)")
print(f"  clear-arm n={len(b)}  sd={sd:.1f} ms  p50={pct(base,.5):.1f}  p90={pct(base,.9):.1f}")
n1 = len(a); n2 = len(b)
if n1 > 0:
    mde = 2.8016 * sd * math.sqrt(1.0 / n1 + 1.0 / n2)   # two-sided a=.05, power .80
    print(f"  in-flight n={n1}: minimum detectable difference in MEANS "
          f"(two-sided alpha=0.05, power 0.80) = {mde:.0f} ms")
    print(f"  n needed per arm to detect A.2's 100 ms threshold at this sd: "
          f"{math.ceil(2 * (2.8016 * sd / 100.0) ** 2)} in-flight replies")
else:
    print("  in-flight n=0: no effect of any size is detectable. Report as such.")

# ---------------------------------------------------------------- comparison
def line(name, v):
    if not v:
        print(f"  {name:34s} n=0")
        return
    print(f"  {name:34s} n={len(v):4d}  p50 {pct(v,.5):8.1f}  p90 {pct(v,.9):8.1f}"
          f"  max {max(v):8.1f}  mean {st.mean(v):8.1f}")

for KEY, name in (("inflight_instant", "instant"), ("inflight_overlap", "overlap")):
    a, b = arms(KEY)
    print(f"\n== A.2 first-byte cost, ms  [{name} rule] ==")
    line("IN FLIGHT", [r["fb_ms"] for r in a])
    line("CLEAR", [r["fb_ms"] for r in b])
    print(f"== A.2 t_first_chunk - t_request, ms  [{name} rule] ==")
    line("IN FLIGHT", [r["fc_ms"] for r in a])
    line("CLEAR", [r["fc_ms"] for r in b])
    print(f"== A.2 boundary margin into clause 1, s  [{name} rule] ==")
    line("IN FLIGHT boundary", [r["margin"] for r in a if r["pair_kind"] == "boundary"])
    line("CLEAR boundary", [r["margin"] for r in b if r["pair_kind"] == "boundary"])
    line("IN FLIGHT stall", [r["margin"] for r in a if r["pair_kind"] == "stall"])
    line("CLEAR stall", [r["margin"] for r in b if r["pair_kind"] == "stall"])

# split by head-trim era, since bytes/audio_seconds (and so margin) change meaning
print("\n== the same, split by head_trim_ms (post-trim audio_seconds from 21d6232a) ==")
for trimmed in (False, True):
    sub = [r for r in recs if r["trimmed"] == trimmed]
    if not sub: continue
    a = [r for r in sub if r["inflight_instant"]]
    b = [r for r in sub if not r["inflight_instant"]]
    print(f"  head_trim {'ON ' if trimmed else 'OFF'} n={len(sub)}: in-flight {len(a)} / clear {len(b)}")
    line("    first byte IN FLIGHT", [r["fb_ms"] for r in a])
    line("    first byte CLEAR", [r["fb_ms"] for r in b])
    line("    margin boundary IN FLIGHT", [r["margin"] for r in a if r["pair_kind"] == "boundary"])
    line("    margin boundary CLEAR", [r["margin"] for r in b if r["pair_kind"] == "boundary"])

# ---------------------------------------------------------------- A.3
print("\n== A.3 gist calls that overlapped a reply at all ==")
# a reply's speaking window: t0 .. t0 + totals.t_last_sent_ms (or t_last_chunk)
windows = []
for ts, j in db.execute(TQ, (SESSION,)):
    d = json.loads(j)
    t0 = iso(d.get("t0_ts"))
    tot = d.get("totals") or {}
    end = tot.get("t_last_sent_ms") or tot.get("t_last_chunk_ms")
    if t0 is None or end is None: continue
    windows.append((t0, t0 + end / 1000.0))
windows.sort()
ws = [w[0] for w in windows]
n_ovl = 0; started_during = 0
for s, e, d in gists:
    i = bisect.bisect_right(ws, e)
    hit = False; sd_ = False
    j = i - 1
    while j >= 0 and ws[j] > s - 300.0:
        if windows[j][1] >= s:
            hit = True
            if windows[j][0] <= s <= windows[j][1]:
                sd_ = True
        j -= 1
    n_ovl += hit; started_during += sd_
print(f"  gist calls overlapping any reply window: {n_ovl} / {len(gists)}")
print(f"  of those, gist calls that STARTED inside a reply window: {started_during}")

# the in-flight replies, listed
print("\n== the in-flight replies (instant rule), one line each ==")
for r in recs:
    if r["inflight_instant"]:
        print(f"  {r['ts']}  run={r['run_id']}  fb={r['fb_ms']:.1f}ms "
              f"fc={r['fc_ms']:.1f}ms  gist had {r['remain_ms']:.0f} ms left  "
              f"margin={r['margin']}  {r['pair_kind']}  emit={r['emit']}")
