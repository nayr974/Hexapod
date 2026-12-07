"""Brief 704b step 2: one row per arm from replay.py's output. Uncollected.

    python3 -I bench/704b2/tally.py <arm.jsonl> ...
"""
import json
import statistics as st
import sys


def pct(xs, q):
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


for path in sys.argv[1:]:
    rows = [json.loads(line) for line in open(path)]
    ok = [r for r in rows if not r.get("empty")]
    first = [r["first_audible_ms"] for r in ok]
    under = [r["underruns"] for r in ok]
    pieces = sum(r["pieces"] for r in ok)
    unfed = sum(r["unfed"] for r in ok)
    arm = path.rsplit("/", 1)[-1].split(".")[0]
    print(f"{arm}: replies {len(ok)}/{len(rows)}; first audible p50 {st.median(first):.1f} ms, "
          f"p90 {pct(first, 0.9):.1f} ms; underruns {sum(under)} in {len(ok)} "
          f"(replies with any: {sum(1 for u in under if u)}; per reply max {max(under)}); "
          f"level feed: {pieces - unfed}/{pieces} pieces fed")
