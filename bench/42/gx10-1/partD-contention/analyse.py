#!/usr/bin/env python3
"""Post-hoc: cross-check each probe against the SEV stage's own ledger rows."""
import json, re, statistics as st
from datetime import datetime, timedelta, timezone
H = "/home/ryan/Repos/Hexapod/bench/42/gx10-1/partD-contention/"
def P(s): return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)

clips = []
for L in open("/home/ryan/.local/state/hexapod/log/perception.log", errors="replace"):
    i = L.find('{"event": "sev_event"')
    if i < 0: continue
    r = json.loads(L[i:])
    if not r.get("started_at") or r.get("call_ms") is None: continue
    s = P(r["started_at"])
    clips.append({"id": r["id"], "s": s, "e": s + timedelta(milliseconds=r["call_ms"]),
                  "call_ms": r["call_ms"], "ptok": r.get("prompt_tokens"),
                  "ctok": r.get("completion_tokens"), "prio": r.get("priority")})

D = json.load(open(H + "runs.json"))
runs = [r for r in D["runs"] if r["ttft_s"] is not None]
lo, hi = P(runs[0]["t_send"]), P(runs[-1]["t_first"])
win = [c for c in clips if lo - timedelta(seconds=60) <= c["s"] <= hi + timedelta(seconds=60)]

overlapped = set()
for r in runs:
    a, b = P(r["t_send"]), P(r["t_first"])
    hit = [c for c in win if c["s"] < b and c["e"] > a]
    r["ledger_overlap"] = [c["id"] for c in hit]
    r["ledger_confirms"] = bool(hit)
    for c in hit: overlapped.add(c["id"])
    # how much of the clip was left when the probe was sent
    r["clip_remainder_ms"] = round(max((c["e"] - a).total_seconds() * 1000
                                       for c in hit), 1) if hit else None
    # THE PURITY CHECK THAT DOES NOT GO THROUGH THE LEDGER.  A describe that
    # is later filtered writes no sev_event row but still occupies the engine,
    # so a row-based check would mark two-thirds of busy moments idle.  The
    # engine's prefix_cache_queries counter rises by this probe's own ~19,761
    # tokens and by nothing else unless ANOTHER request's prefill was queried
    # inside [t_send, t_first] -- filtered or not, row or no row.
    r["foreign_prefill"] = r["pc_q"] > 20200

def stats(v):
    return (len(v), round(st.median(v) * 1000), round(min(v) * 1000), round(max(v) * 1000)) if v else (0,)*4

print(f"window {lo.strftime('%H:%M:%S')}Z -> {hi.strftime('%H:%M:%S')}Z   "
      f"SEV clips in window: {len(win)}")
print(f"{'arm':4} {'t_send':14} {'ttft_ms':>8} {'run@fire':>8} {'ledger':>7} "
      f"{'remain_ms':>9} {'pc_q':>7}  clip")
for r in runs:
    print(f"{r['arm']:4} {r['t_send'][11:23]:14} {r['ttft_s']*1000:8.0f} "
          f"{r['running_at_fire']:8.0f} {str(r['ledger_confirms']):>7} "
          f"{str(r['clip_remainder_ms']):>9} {r['pc_q']:7.0f}  "
          f"{','.join(r['ledger_overlap'])[:20]}")

out = {}
for arm in "AB":
    v = [r["ttft_s"] for r in runs if r["arm"] == arm]
    c = [r["ttft_s"] for r in runs if r["arm"] == arm and r["ledger_confirms"]]
    u = [r["ttft_s"] for r in runs if r["arm"] == arm and not r["ledger_confirms"]]
    pure = [r["ttft_s"] for r in runs if r["arm"] == arm and not r["foreign_prefill"]]
    dirty = [r["ttft_s"] for r in runs if r["arm"] == arm and r["foreign_prefill"]]
    n, p, mn, mx = stats(v)
    print(f"\narm {arm}: n={n} p50={p} ms span {mn}-{mx} ms  "
          f"(ledger-confirmed overlap {len(c)}/{n})")
    if c: print(f"   ledger-confirmed subset: n={stats(c)[0]} p50={stats(c)[1]} "
                f"span {stats(c)[2]}-{stats(c)[3]}")
    if u: print(f"   no ROW overlap (may still be a filtered describe): "
                f"n={stats(u)[0]} p50={stats(u)[1]} span {stats(u)[2]}-{stats(u)[3]}")
    print(f"   no foreign prefill inside the probe window: n={stats(pure)[0]} "
          f"p50={stats(pure)[1]} span {stats(pure)[2]}-{stats(pure)[3]}")
    if dirty: print(f"   FOREIGN PREFILL inside the probe window (excluded): "
                    f"n={stats(dirty)[0]} p50={stats(dirty)[1]} "
                    f"span {stats(dirty)[2]}-{stats(dirty)[3]}")
    out[arm + "_pure"] = stats(pure); out[arm + "_dirty"] = stats(dirty)
    out[arm] = {"n": n, "p50_ms": p, "min_ms": mn, "max_ms": mx,
                "confirmed": stats(c), "unconfirmed": stats(u)}

ov = [c["call_ms"] for c in win if c["id"] in overlapped]
no = [c["call_ms"] for c in win if c["id"] not in overlapped]
print(f"\nclip-side call_ms  overlapped-by-a-probe: n={len(ov)} "
      f"p50={round(st.median(ov)) if ov else None} span "
      f"{round(min(ov)) if ov else None}-{round(max(ov)) if ov else None}")
print(f"clip-side call_ms  not overlapped:        n={len(no)} "
      f"p50={round(st.median(no)) if no else None} span "
      f"{round(min(no)) if no else None}-{round(max(no)) if no else None}")
print(f"clip prompt_tokens: {sorted(set(c['ptok'] for c in win))}  "
      f"priority: {sorted(set(c['prio'] for c in win))}")
pq = [r["pc_q"] for r in runs if r["arm"] == "B" and not r["ledger_confirms"]]
ph = [r["pc_h"] for r in runs if r["arm"] == "B" and not r["ledger_confirms"]]
print(f"\nprobe prefix-cache delta (clean arm-B calls, n={len(pq)}): "
      f"queried p50={round(st.median(pq)) if pq else None} tok, "
      f"hit p50={round(st.median(ph)) if ph else None} tok")
out["clip_ms"] = {"overlapped": ov, "clean": no}
json.dump({"summary": out, "runs": runs}, open(H + "analysis.json", "w"), indent=1)
