import sys, collections
rows = [l.rstrip("\n").split("\t") for l in open(sys.argv[1]) if l.strip()]
band = lambda b: "LOW <22 GB/s" if b < 22 else ("MID 22-25" if b < 25 else "HIGH >=25")
agg = collections.defaultdict(lambda: [0, 0])
for r in rows:
    b0 = float(r[8])
    k = band(b0)
    agg[k][0] += 1
    if r[3] == "FAIL":
        agg[k][1] += 1
print(f"{'band':16} {'n':>6} {'fail':>5} {'rate':>8}")
for k in ["LOW <22 GB/s", "MID 22-25", "HIGH >=25"]:
    n, f = agg[k]
    print(f"{k:16} {n:>6} {f:>5} {(f/n*100 if n else 0):>7.2f}%")
tot = sum(v[0] for v in agg.values()); tf = sum(v[1] for v in agg.values())
print(f"{'TOTAL':16} {tot:>6} {tf:>5} {(tf/tot*100):>7.2f}%")
# by GPU power
agg2 = collections.defaultdict(lambda: [0, 0])
for r in rows:
    try:
        p = float(r[10].split("/")[1])
    except Exception:
        continue
    k = "decode >=30 W" if p >= 30 else "coast <30 W"
    agg2[k][0] += 1
    if r[3] == "FAIL":
        agg2[k][1] += 1
print()
for k, (n, f) in sorted(agg2.items()):
    print(f"{k:16} {n:>6} {f:>5} {(f/n*100 if n else 0):>7.2f}%")
