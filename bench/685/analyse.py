"""Brief 685: read compare.py's per-clip.jsonl; print the tables the results
file quotes. `python3 -I bench/685/analyse.py <per-clip.jsonl> <cpu.json>`."""

from __future__ import annotations

import collections
import json
import statistics
import sys

W = 0.032
rows = [json.loads(line) for line in open(sys.argv[1])]
cpu = json.load(open(sys.argv[2]))


def opens(r):
    return [e[1] for e in r["events"] if e[0] == "speech_start"]


def closes(r):
    return [e[1] for e in r["events"] if e[0] in ("speech_end", "turn_timeout")]


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def dist(name, xs):
    if not xs:
        print(f"{name}: n=0")
        return
    print(f"{name}: n={len(xs)} min={min(xs):+.3f} p05={pct(xs, .05):+.3f} p50={pct(xs, .5):+.3f} "
          f"mean={statistics.mean(xs):+.4f} p95={pct(xs, .95):+.3f} max={max(xs):+.3f} "
          f"zero={sum(1 for x in xs if abs(x) < 1e-9)} v6_later={sum(1 for x in xs if x > 1e-9)} "
          f"v6_earlier={sum(1 for x in xs if x < -1e-9)}")


print("== n by kind")
kinds = collections.Counter(r["kind"] for r in rows)
for k, n in sorted(kinds.items()):
    print(f"  {k}: {n}")
lv = collections.Counter((r["kind"], r.get("level")) for r in rows if r.get("level") is not None)
print("  levels:", dict(sorted((f"{k}@{l}", n) for (k, l), n in lv.items())))

print("\n== opens/closes per model, by kind (clips with >=1 open; total opens; total closes)")
for k in sorted(kinds):
    rs = [r for r in rows if r["kind"] == k]
    for m in ("v5", "v6"):
        print(f"  {k:16s} {m}: clips_opened={sum(1 for r in rs if opens(r[m]))} "
              f"opens={sum(len(opens(r[m])) for r in rs)} closes={sum(len(closes(r[m])) for r in rs)} "
              f"turn_timeouts={sum(1 for r in rs for e in r[m]['events'] if e[0] == 'turn_timeout')}")

print("\n== false opens (any open on a clip with no speech of his)")
for k in ("no_speech", "no_speech_297", "own_voice_297", "own_voice_head"):
    rs = [r for r in rows if r["kind"] == k]
    for lvl in sorted({r.get("level") for r in rs}, key=lambda x: (x is None, x)):
        sub = [r for r in rs if r.get("level") == lvl]
        a = sum(len(opens(r["v5"])) for r in sub)
        b = sum(len(opens(r["v6"])) for r in sub)
        ca = sum(1 for r in sub if opens(r["v5"]))
        cb = sum(1 for r in sub if opens(r["v6"]))
        print(f"  {k}@{lvl}: n={len(sub)} v5 opens={a} (clips {ca}) v6 opens={b} (clips {cb})")
fo = {m: sum(len(opens(r[m])) for r in rows if r["kind"] in ("no_speech", "no_speech_297", "own_voice_297", "own_voice_head")) for m in ("v5", "v6")}
fo_q = {m: sum(len(opens(r[m])) for r in rows if r["kind"] in ("no_speech", "no_speech_297") or (r["kind"].startswith("own_voice") and r["level"] <= -40)) for m in ("v5", "v6")}
print(f"  TOTAL false opens, all own-voice + no-speech: v5={fo['v5']} v6={fo['v6']}")
print(f"  TOTAL, no-speech + own-voice at -40/-50 dB only: v5={fo_q['v5']} v6={fo_q['v6']}")

sp = [r for r in rows if r["kind"] == "speech"]
print(f"\n== misses (speech clip, stored transcript non-empty, zero opens): n={len(sp)}")
for m in ("v5", "v6"):
    miss = [r["id"] for r in sp if not opens(r[m])]
    print(f"  {m}: {len(miss)}")
only5 = [r["id"] for r in sp if not opens(r["v5"]) and opens(r["v6"])]
only6 = [r["id"] for r in sp if opens(r["v5"]) and not opens(r["v6"])]
print(f"  missed by v5 only: {len(only5)}  missed by v6 only: {len(only6)}")
for m in ("v5", "v6"):
    miss = [r for r in sp if not opens(r[m])]
    print(f"  {m} misses by live bound:", dict(collections.Counter(r["bound"] for r in miss)))
print("  v6-only misses:", only6)

both = [r for r in sp if opens(r["v5"]) and opens(r["v6"])]
print(f"\n== v6 minus v5, seconds, speech clips both opened (n={len(both)})")
d_open = [opens(r["v6"])[0] - opens(r["v5"])[0] for r in both]
bc = [r for r in both if closes(r["v5"]) and closes(r["v6"])]
d_close = [closes(r["v6"])[-1] - closes(r["v5"])[-1] for r in bc]
d_close1 = [closes(r["v6"])[0] - closes(r["v5"])[0] for r in bc]
dist("first open", d_open)
dist("last close", d_close)
dist("first close", d_close1)
for m in ("v5", "v6"):
    o = [opens(r[m])[0] for r in both]
    c = [closes(r[m])[-1] for r in bc]
    print(f"  {m} absolute: first open p50={pct(o, .5):.3f} p95={pct(o, .95):.3f}; "
          f"last close p50={pct(c, .5):.3f} p95={pct(c, .95):.3f}")
print(f"  closes with no close inside clip+1.0s pad: v5={sum(1 for r in both if not closes(r['v5']))} "
      f"v6={sum(1 for r in both if not closes(r['v6']))}")
print(f"  closes past the clip end (in the pad): v5={sum(1 for r in bc if closes(r['v5'])[-1] > r['clip_s'])} "
      f"v6={sum(1 for r in bc if closes(r['v6'])[-1] > r['clip_s'])}")
no = {m: sum(len(opens(r[m])) for r in sp) for m in ("v5", "v6")}
print(f"  opens per speech clip, total: v5={no['v5']} v6={no['v6']}; "
      f"clips with >1 open: v5={sum(1 for r in sp if len(opens(r['v5'])) > 1)} v6={sum(1 for r in sp if len(opens(r['v6'])) > 1)}")

print("\n== pauses >= 0.128 s inside an open utterance (speech clips)")
for m in ("v5", "v6"):
    ps = [p for r in sp for p in r[m]["pauses"]]
    clips_with = sum(1 for r in sp if r[m]["pauses"])
    print(f"  {m}: pauses={len(ps)} clips_with={clips_with} "
          f"len_windows p50={pct(ps, .5)} max={max(ps) if ps else None} "
          f"total_s={sum(ps) * W:.3f}")

print("\n== CPU per window (thread_time per 1,024-byte feed = one window)")
for m in ("v5", "v6"):
    c = cpu[m]
    print(f"  {m}: feeds={c['feeds']} mean={c['mean_us']} us p50={c['p50_us']} p95={c['p95_us']} p99={c['p99_us']}")
print(f"  v6/v5 mean = {cpu['v6']['mean_us'] / cpu['v5']['mean_us']:.3f}")

print("\n== disagreements > 3 windows (0.096 s) on first open or last close, speech clips")
dis = []
for r in sp:
    o5, o6 = opens(r["v5"]), opens(r["v6"])
    if bool(o5) != bool(o6):
        dis.append((9.9, r, "one model never opens"))
        continue
    if not o5:
        continue
    do = o6[0] - o5[0]
    c5, c6 = closes(r["v5"]), closes(r["v6"])
    dc = (c6[-1] - c5[-1]) if c5 and c6 else 0.0
    m = max(abs(do), abs(dc))
    if m > 3 * W + 1e-9:
        dis.append((m, r, f"open {do:+.3f} close {dc:+.3f} opens {len(o5)}/{len(o6)}"))
print(f"  n={len(dis)} of {len(sp)}")
dis.sort(key=lambda t: -t[0])
for m, r, why in dis[:10]:
    print(f"  {r['id']}  {why}  v5={r['v5']['events']}  v6={r['v6']['events']}")
