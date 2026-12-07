"""883: HTTP timings per clip by length, cold start, GPU memory, empties, and the
capped-clip read (3). Usage: python3 -I stats.py <run-dir> <clips-dir>"""
import json, os, re, sys, wave
import collections as C
RUN, CL = sys.argv[1:3]
rows = [json.loads(l) for l in open(os.path.join(RUN, "out.jsonl"))]
def dur(f):
    with wave.open(os.path.join(CL, f)) as w:
        return w.getnframes() / w.getframerate()
for r in rows:
    r["dur"] = dur(r["file"])
def pct(v, p):
    v = sorted(v); return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]
def bucket(s): return "<2s" if s < 2 else ("2-4s" if s <= 4 else ">4s")
print("clips", len(rows), "errors", sum(bool(r["err"]) for r in rows),
      "by length", dict(C.Counter(bucket(r["dur"]) for r in rows)))
for b in ("<2s", "2-4s", ">4s", "all"):
    v = [r["ms"] for r in rows if b == "all" or bucket(r["dur"]) == b]
    print(f"http {b:5} n={len(v)} p50={pct(v,50):.1f} p95={pct(v,95):.1f} max={max(v):.1f} over400={sum(t>400 for t in v)}")
cap = [r for r in rows if r["dur"] >= 9.99]
print("10.0s clips", len(cap), "empty", sum(not r["text"].strip() for r in cap),
      "| all clips empty", sum(not r["text"].strip() for r in rows))
L = json.load(open(os.path.join(RUN, "launch.json")))
print("launch", json.dumps(L))
for l in open(os.path.join(RUN, "server.log")):
    if l.startswith("cohere-asr: ready"):
        print(l.strip())
last = [l for l in open(os.path.join(RUN, "server.log")) if l.startswith("access")][-1]
print("last access peak_reserved_MiB", last.split()[-1])
mx, ma = 0, 99.0
for l in open(os.path.join(RUN, "watch.log")):
    ma = min(ma, float(re.search(r"MemAvailable_GiB ([\d.]+)", l).group(1)))
    for m in re.finditer(r"/opt/venv/bin/python3, (\d+) MiB", l):
        mx = max(mx, int(m.group(1)))
print(f"GPU MiB (nvidia-smi, container python, max of 5 s samples) {mx}; MemAvailable min {ma} GiB")
