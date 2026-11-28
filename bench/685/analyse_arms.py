"""Brief 685, the threshold arm: every arm against v5@0.5, the bar's columns.
`python3 -I bench/685/analyse_arms.py <per-clip.jsonl> <cpu.json>`."""

from __future__ import annotations

import json
import sys

W = 0.032
BASE = "v5@0.5"
FALSE = ("no_speech", "no_speech_297", "own_voice_297", "own_voice_head")
rows = [json.loads(line) for line in open(sys.argv[1])]
cpu = json.load(open(sys.argv[2]))
arms = rows[0]["order"]
arms = [BASE] + sorted(a for a in arms if a != BASE)


def opens(r):
    return [e[1] for e in r["events"] if e[0] == "speech_start"]


def closes(r):
    return [e[1] for e in r["events"] if e[0] in ("speech_end", "turn_timeout")]


def pct(xs, q):
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


sp = [r for r in rows if r["kind"] == "speech"]
print(f"n: speech {len(sp)}, false-open clips {sum(1 for r in rows if r['kind'] in FALSE)}")
hdr = ("arm", "false_opens", "fo@-40", "fo@-50", "misses", "open_p50", "open_p95",
       "close_p50", "close_p95", "pauses", "pause_clips", "cpu_mean_us", "cpu_ratio", "bar")
print(" | ".join(hdr))
base_fo = sum(len(opens(r[BASE])) for r in rows if r["kind"] in FALSE)
base_miss = sum(1 for r in sp if not opens(r[BASE]))
base_p = sum(len(r[BASE]["pauses"]) for r in sp)
for a in arms:
    fo = sum(len(opens(r[a])) for r in rows if r["kind"] in FALSE)
    lv = {d: sum(len(opens(r[a])) for r in rows if r["kind"].startswith("own_voice") and r.get("level") == d)
          for d in (-40, -50)}
    miss = sum(1 for r in sp if not opens(r[a]))
    both = [r for r in sp if opens(r[a]) and opens(r[BASE])]
    do = [opens(r[a])[0] - opens(r[BASE])[0] for r in both]
    dc = [closes(r[a])[-1] - closes(r[BASE])[-1] for r in both if closes(r[a]) and closes(r[BASE])]
    pauses = sum(len(r[a]["pauses"]) for r in sp)
    pclips = sum(1 for r in sp if r[a]["pauses"])
    ratio = cpu[a]["mean_us"] / cpu[BASE]["mean_us"]
    fails = []
    if fo > base_fo:
        fails.append("false_opens")
    if miss > base_miss:
        fails.append("misses")
    if pct(dc, .5) > 1e-9 or pct(dc, .95) > 1e-9:
        fails.append("close")
    if pct(do, .95) > W + 1e-9:
        fails.append("open")
    if ratio > 1.2:
        fails.append("cpu")
    if pauses < base_p:
        fails.append("pauses<377" if base_p == 377 else f"pauses<{base_p}")
    verdict = "base" if a == BASE else ("MEETS" if not fails else "fails: " + ",".join(fails))
    print(" | ".join(str(x) for x in (
        a, fo, lv[-40], lv[-50], miss, f"{pct(do, .5):+.3f}", f"{pct(do, .95):+.3f}",
        f"{pct(dc, .5):+.3f}", f"{pct(dc, .95):+.3f}", pauses, pclips,
        cpu[a]["mean_us"], f"{ratio:.3f}", verdict)) + f"   (paired n={len(both)})")
