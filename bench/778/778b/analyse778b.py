"""778b summary per arm: names right in (a), names invented in (b), the four
known-wrong clips, first partial and commit-to-final (median, p95).

usage: python3 -I analyse778b.py <raw dir> <sets.json> <arm> [<arm> ...]
"""
import json, os, re, statistics as st, sys

R, SETS, ARMS = sys.argv[1], sys.argv[2], sys.argv[3:]
NAME = re.compile(r"\b(robot|ryan|allison|alison|john|alec|reachy|someone)\b", re.I)
KNOWN = ["2026-12-04T04:47:55.387Z", "2026-12-04T04:49:06.957Z", "2026-12-04T04:49:36.723Z",
         "2026-12-04T04:44:20.448Z"]
sets = json.load(open(SETS))
a_names = {x["clip"]: set(x["names"]) - {"someone"} for x in sets["a"]}
b_stood = {x["clip"]: x["stood"] for x in sets["b"]}


def names(t):
    return {("allison" if m.lower() == "alison" else m.lower()) for m in NAME.findall(t or "")}


def pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]


print("| arm | (a) names right | (b) clips with a name invented | 04:47:55 | 04:49:06 | 04:49:36 | 04:44:20 "
      "| first partial ms median / p95 | commit-to-final ms median / p95 |")
print("|---|---|---|---|---|---|---|---|---|")
inv_lines = []
for arm in ARMS:
    rows = [json.loads(l) for l in open(os.path.join(R, f"arm_{arm}.jsonl"))]
    by = {r["clip"]: r for r in rows}
    exp = sum(len(v) for v in a_names.values())
    got = sum(len(v & names(by[c]["text"])) for c, v in a_names.items() if c in by)
    inv = [(by[c]["ts"], by[c]["text"], sorted(names(by[c]["text"]) - names(s)))
           for c, s in b_stood.items() if c in by and names(by[c]["text"]) - names(s)]
    for ts, t, e in inv:
        inv_lines.append(f"{arm}: {ts} {t!r} adds {e}")
    known = {r["ts"]: r["text"] for r in rows if r["ts"] in KNOWN}
    fp = [r["first_partial_ms"] for r in rows if r.get("first_partial_ms") is not None]
    cf = [r["commit_to_final_ms"] for r in rows if r.get("commit_to_final_ms") is not None]
    print(f"| {arm} | {got}/{exp} | {len(inv)}/{len(b_stood)} | "
          + " | ".join(repr(known.get(k)) for k in KNOWN)
          + f" | {st.median(fp):.0f} / {pct(fp, 0.95):.0f} (n={len(fp)}) | {st.median(cf):.1f} / {pct(cf, 0.95):.1f} |")
print()
for line in inv_lines:
    print("invented", line)
