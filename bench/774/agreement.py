"""Brief 774 step 0: agreement per arm from one run file.

    python3 bench/774/agreement.py bench/774/run-<UTC>.json

A PAIR is calls (2k, 2k+1) on the identical frame; it AGREES when both reads are
equal (results 132's measure, "x of 19"). The CONFIRMED arm is each base arm
read through the two-consecutive confirm: a pair yields its value when it
agrees and `unknown` when it does not; it is scored as the pairs yielding the
modal confirmed value, and the pairs yielding a DIFFERENT non-unknown value
(a wrong confirmed reading) are counted beside it.
"""
import collections, json, sys

run = json.load(open(sys.argv[1]))
print("model", run["model"], "live_head", run["live_head"], "frame", run["frame"]["jpeg_sha256"][:12],
      "sampling", run["sampling"])
for arm, rec in run["arms"].items():
    calls = rec["calls"]
    field = "number" if arm == "number" else "word"
    pairs = [(calls[i], calls[i + 1]) for i in range(0, len(calls) - 1, 2)]
    def score(key):
        agree = sum(1 for a, b in pairs if a[key] == b[key] and a[key] is not None)
        conf = [a[key] if (a[key] == b[key] and a[key] is not None) else "unknown" for a, b in pairs]
        known = collections.Counter(v for v in conf if v != "unknown")
        mode, n = (known.most_common(1)[0] if known else (None, 0))
        wrong = sum(c for v, c in known.items() if v != mode)
        return agree, mode, n, wrong
    vals = collections.Counter(c[field] for c in calls)
    acts = collections.Counter(c["activity"] for c in calls)
    print(f"\n[{arm}] calls={len(calls)} pairs={len(pairs)} stopped={rec.get('stopped')}")
    print(f"  {field} values: {dict(vals)}")
    print(f"  activity values: {dict(acts)}")
    for key in (field, "activity"):
        agree, mode, n, wrong = score(key)
        print(f"  {key}: pairs agreeing {agree} of {len(pairs)}; confirmed modal {mode!r} {n} of {len(pairs)}, wrong-confirmed {wrong}")
    fin = collections.Counter(c["finish_reason"] for c in calls)
    ct = sorted(c["completion_tokens"] for c in calls)
    ms = sorted(c["call_ms"] for c in calls)
    print(f"  finish {dict(fin)} completion_tokens min/p50/max {ct[0]}/{ct[len(ct)//2]}/{ct[-1]} call_ms p50 {ms[len(ms)//2]}")
print("\nquiet_after", run["quiet_after"])
