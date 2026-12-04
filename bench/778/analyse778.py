"""778 summary: per build, timing; and every clip whose text differs from q8's.

usage: python3 -I analyse778.py <raw dir>
"""
import json, os, sys, statistics as st

R = sys.argv[1]
ENDED = sys.argv[2] if len(sys.argv) > 2 else None
import bisect, datetime as dt, re  # noqa: E402

_lt, _lx = [], []
if ENDED:
    for line in open(ENDED):
        m = re.search(r"voice: turn ended \([^)]*\): (['\"])(.*)\1\s*$", line)
        if m:
            _lt.append(dt.datetime.strptime(line[:23], "%Y-%m-%d %H:%M:%S,%f")
                       .replace(tzinfo=dt.timezone.utc).timestamp())
            _lx.append(m.group(2))


def first_of(r):
    """The first listen's text: the row's, else brain.log's nearest `turn ended`
    within 6 s before to 1 s after the turn_marks row."""
    if r.get("first") is not None:
        return r["first"]
    e = dt.datetime.fromisoformat(r["ts"].replace("Z", "+00:00")).timestamp()
    i = bisect.bisect_right(_lt, e + 1.0)
    best = None
    for j in range(max(0, i - 4), i):
        if e - 6.0 <= _lt[j] and (best is None or abs(_lt[j] - e) < abs(_lt[best] - e)):
            best = j
    return None if best is None else _lx[best]


def load(name):
    p = os.path.join(R, name)
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []


def pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))] if v else None


def norm(t):
    return " ".join("".join(c for c in (t or "").lower() if c.isalnum() or c == " ").split())


print("## timing")
for lab in ("para-q8", "para-f16"):
    rows = load(f"second_{lab}.jsonl")
    if rows:
        ms = [r["ms"] for r in rows]
        print(f"{lab}: n={len(ms)} return ms median {st.median(ms):.1f} p95 {pct(ms, 0.95):.1f} max {max(ms):.1f}")
for lab in ("stream-q8", "stream-q8spm", "stream-f16"):
    rows = load(f"stream_{lab}.jsonl")
    if rows:
        fp = [r["first_partial_ms"] for r in rows if r.get("first_partial_ms") is not None]
        cf = [r["commit_to_final_ms"] for r in rows if r.get("commit_to_final_ms") is not None]
        print(f"{lab}: n={len(rows)} first partial ms median {st.median(fp):.0f} p95 {pct(fp, 0.95):.0f} (n={len(fp)}); "
              f"commit-to-final ms median {st.median(cf):.1f} p95 {pct(cf, 0.95):.1f}")

print("\n## second listen: clips whose text differs from q8 (words, case and punctuation ignored)")
q8 = {r["clip"]: r for r in load("second_para-q8.jsonl")}
f16 = {r["clip"]: r for r in load("second_para-f16.jsonl")}
n = 0
for c, r in q8.items():
    if c in f16 and norm(r["text"]) != norm(f16[c]["text"]):
        n += 1
        print(f"- {r['ts']} | first: {first_of(r)!r} | q8: {r['text']!r} | f16: {f16[c]['text']!r}")
print(f"differ: {n}/{len(q8)}; exact-string differ: {sum(1 for c in q8 if c in f16 and q8[c]['text'] != f16[c]['text'])}")

print("\n## streaming: clips whose final differs from the live q8 file's")
s = {lab: {r["clip"]: r for r in load(f"stream_{lab}.jsonl")} for lab in ("stream-q8", "stream-q8spm", "stream-f16")}
n = 0
for c, r in s["stream-q8"].items():
    t = {lab: s[lab].get(c, {}).get("text") for lab in s}
    if any(norm(v) != norm(t["stream-q8"]) for v in t.values() if v is not None):
        n += 1
        print(f"- {r['ts']} | first(live): {first_of(r)!r} | q8: {t['stream-q8']!r} | q8spm: {t['stream-q8spm']!r} | f16: {t['stream-f16']!r}")
print(f"differ: {n}/{len(s['stream-q8'])}")

print("\n## the known-wrong clips, every build")
SAID = {"2026-12-04T04:47:55.387Z": "Hey Robot", "2026-12-04T04:49:06.957Z": "Sleepy",
        "2026-12-04T04:49:36.723Z": "You need a nap", "2026-12-04T04:44:20.448Z": "(unknown)"}
p = {lab: {r["ts"]: r for r in load(f"second_{lab}.jsonl")} for lab in ("para-q8", "para-f16")}
for ts, said in SAID.items():
    r = p["para-q8"].get(ts, {})
    print(f"- {ts} said {said!r} | first(live) {first_of(r) if r else None!r} | "
          + " | ".join(f"{lab} {p[lab].get(ts, {}).get('text')!r}" for lab in p) + " | "
          + " | ".join(f"{lab} {s[lab].get(r.get('clip'), {}).get('text')!r}" for lab in s))
