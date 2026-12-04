"""Brief 685b: the fused arms against THIS run's v5, 685's table lines.
`python3 -I bench/685/analyse_b.py <per-clip.jsonl> <cpu.json>`.

Verdict per planning's ruling (12-04): false opens, the paired close
(p50 and p95) and misses only, each against this run's v5@0.5. The open,
pauses and CPU lines are reported, not judged."""

from __future__ import annotations

import collections
import json
import sys

BASE = "v5@0.5"
FALSE = ("no_speech", "no_speech_297", "own_voice_297", "own_voice_head")
rows = [json.loads(line) for line in open(sys.argv[1])]
cpu = json.load(open(sys.argv[2]))
ORDER = ["v5@0.5", "v6@0.5", "mean@0.5", "min@0.5", "v6min@0.5", "max@0.5", "max@0.6"]
arms = [a for a in ORDER if a in rows[0]["order"]]


def opens(r):
    return [e[1] for e in r["events"] if e[0] == "speech_start"]


def closes(r):
    return [e[1] for e in r["events"] if e[0] in ("speech_end", "turn_timeout")]


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


counts = collections.Counter((r["kind"], r.get("level")) for r in rows)
print("clips per class:", ", ".join(f"{k}{'' if lv is None else '@' + str(lv)}={n}"
                                    for (k, lv), n in sorted(counts.items(), key=str)))
sp = [r for r in rows if r["kind"] == "speech"]
fa = [r for r in rows if r["kind"] in FALSE]
print(f"n: speech {len(sp)}, false-open clips {len(fa)}")

SETS = [("kept no-speech + 297 room + 297 robot -50",
         lambda r: r["kind"] in ("no_speech", "no_speech_297")
         or (r["kind"] == "own_voice_297" and r.get("level") == -50)),
        ("297 robot -20", lambda r: r["kind"] == "own_voice_297" and r.get("level") == -20)]
SETS += [(f"heads {d}", (lambda d: lambda r: r["kind"] == "own_voice_head" and r.get("level") == d)(d))
         for d in (-50, -40, -30, -20)]

print("\nFALSE OPENS (opens / clips) per set")
print("set | n | " + " | ".join(arms))
for name, f in SETS:
    rs = [r for r in fa if f(r)]
    cells = [f"{sum(len(opens(r[a])) for r in rs)} ({sum(1 for r in rs if opens(r[a]))})" for a in arms]
    print(f"{name} | {len(rs)} | " + " | ".join(cells))

base = {"fo": sum(len(opens(r[BASE])) for r in fa),
        "miss": sum(1 for r in sp if not opens(r[BASE]))}
print("\nARMS")
hdr = ("arm", "false_opens", "fo_clips", "fo@-40", "fo@-50", "misses", "only_this_misses",
       "open_d_p50", "open_d_p95", "close_d_p50", "close_d_p95", "open_abs_p50/p95",
       "close_abs_p50/p95", "pauses", "pause_clips", "cpu_mean/p50/p95/p99_us", "cpu_ratio", "verdict")
print(" | ".join(hdr))
for a in arms:
    fo = sum(len(opens(r[a])) for r in fa)
    foc = sum(1 for r in fa if opens(r[a]))
    lv = {d: sum(len(opens(r[a])) for r in fa if r["kind"].startswith("own_voice") and r.get("level") == d)
          for d in (-40, -50)}
    miss = sum(1 for r in sp if not opens(r[a]))
    only = sum(1 for r in sp if not opens(r[a]) and opens(r[BASE]))
    both = [r for r in sp if opens(r[a]) and opens(r[BASE])]
    do = [opens(r[a])[0] - opens(r[BASE])[0] for r in both]
    dc = [closes(r[a])[-1] - closes(r[BASE])[-1] for r in both if closes(r[a]) and closes(r[BASE])]
    oa = [opens(r[a])[0] for r in sp if opens(r[a])]
    ca = [closes(r[a])[-1] for r in sp if closes(r[a])]
    pauses = sum(len(r[a]["pauses"]) for r in sp)
    pclips = sum(1 for r in sp if r[a]["pauses"])
    c = cpu[a]
    ratio = c["mean_us"] / cpu[BASE]["mean_us"]
    fails = []
    if fo > base["fo"]:
        fails.append("false_opens")
    if miss > base["miss"]:
        fails.append("misses")
    if pct(dc, .5) > 1e-9 or pct(dc, .95) > 1e-9:
        fails.append("close")
    verdict = "base" if a == BASE else ("MEETS" if not fails else "fails: " + ",".join(fails))
    print(" | ".join(str(x) for x in (
        a, fo, foc, lv[-40], lv[-50], miss, only, f"{pct(do, .5):+.3f}", f"{pct(do, .95):+.3f}",
        f"{pct(dc, .5):+.3f}", f"{pct(dc, .95):+.3f}", f"{pct(oa, .5):.3f}/{pct(oa, .95):.3f}",
        f"{pct(ca, .5):.3f}/{pct(ca, .95):.3f}", pauses, pclips,
        f"{c['mean_us']}/{c['p50_us']}/{c['p95_us']}/{c['p99_us']}", f"{ratio:.3f}", verdict))
        + f"   (paired n={len(both)}, closes n={len(dc)})")

# Planning's expectation: MAX cannot have fewer own-voice false opens than v6.
print("\nMAX against v6 on own-voice + no-speech clips (per clip)")
for m in ("max@0.5", "max@0.6"):
    if m not in arms:
        continue
    fewer = [r["id"] for r in fa if len(opens(r[m])) < len(opens(r["v6@0.5"]))]
    more = sum(1 for r in fa if len(opens(r[m])) > len(opens(r["v6@0.5"])))
    clip_fewer = sum(1 for r in fa if opens(r["v6@0.5"]) and not opens(r[m]))
    print(f"{m}: clips with fewer opens than v6 {len(fewer)}, more {more}; "
          f"v6 opens but {m} never {clip_fewer}; first ids {fewer[:5]}")
