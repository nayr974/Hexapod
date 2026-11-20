# 565: local summary of main.out (run: python3 bench/565/summarize.py bench/565/main.out > bench/565/summary.out).
# Writes the per-hour table (45 local-hour buckets of his presence) and folds it by hour of day; tabulates the ACT lines.
import json, re, sys, collections
H = []; acts = []
for l in open(sys.argv[1]):
    m = re.match(r"HOUR (\S+) (\d\d) present_min (\d+) awake_min (\d+) (.*)", l.strip())
    if m: H.append((m.group(1), m.group(2), int(m.group(3)), int(m.group(4)), json.loads(m.group(5))))
    if l.startswith("ACT "):
        f = l.split()
        acts.append(dict(hour=f[4], cls=f[5], cause=f[8], reached=f[10] == "True", took=f[12] == "True"))
cols = ["act:spoken", "act:wordless", "act:sound", "act:look", "took", "answer_acts", "cls:acted_visible", "cls:acted_mull_only",
        "cls:want_refused", "cls:no_want", "declined:asleep", "declined:quiet", "declined:speaking", "l4:spoke"]
print("PER_HOUR_BUCKET\tday\thour\tpresent_min\tawake_min\t" + "\t".join(cols))
for d, h, pm, am, c in H: print("\t".join(["B", d, h, str(pm), str(am)] + [str(c.get(k, 0)) for k in cols]))
F = collections.defaultdict(collections.Counter)
for d, h, pm, am, c in H:
    F[h]["present_min"] += pm; F[h]["awake_min"] += am; F[h]["days"] += 1
    for k in cols: F[h][k] += c.get(k, 0)
    for k, v in c.items():
        if k.startswith("drain:"): F[h][k] += v
print("\nBY_HOUR_OF_DAY (three days folded)")
order = sorted(F, key=lambda h: (int(h) < 8, int(h)))
dc = ["drain:agenda", "drain:curiosity", "drain:mull", "drain:rhythm", "drain:attention"]
print("hour\tdays\tpresent_min\tawake_min\t" + "\t".join(cols + dc))
for h in order: print("\t".join([h, str(F[h]["days"]), str(F[h]["present_min"]), str(F[h]["awake_min"])] + [str(F[h][k]) for k in cols + dc]))
print("\nACTS reached, by class and cause (unprompted: cause.kind != answer)")
c = collections.Counter(); t = collections.Counter()
for a in acts:
    if not a["reached"]: c[("NOT_REACHED", a["cls"], a["cause"].split("/")[0])] += 1; continue
    cause = a["cause"].split("/")[0]
    c[(a["cls"], cause)] += 1; t[(a["cls"], cause)] += a["took"]
for k in sorted(c): print(k, "n", c[k], "took_up", t.get(k, ""))
