"""703a (a): tally the hand judgments. Run from the repo root:
python bench/703a/tally.py > bench/703a/tally.txt"""
import collections
import json
import re

B = "bench/703a"
rows = [ln.rstrip("\n").split("\t")[:4] for f in ("judged-faithful-300.tsv", "judged-ablations.tsv")
        for ln in open(f"{B}/{f}") if not ln.startswith("#")]
J = {(i, a, int(s)): b for i, a, s, b in rows}
recs = {(r["id"], r["arm"], r["sample"]) for f in ("faithful-300", "ablation-marks-150",
                                                   "ablation-rule8-bad")
        for r in map(json.loads, open(f"{B}/{f}.jsonl"))}
assert set(J) == recs, len(set(J) ^ recs)
lines = open(f"{B}/ablation-lines.txt").read().strip().split(",")


def tally(arm, ids):
    per = []
    for s in (1, 2, 3):
        c = collections.Counter(J[(i, arm, s)] for i in ids)
        per.append((c["faithful"], sum(v for k, v in c.items() if k not in ("faithful", "nothing")),
                    c["nothing"], c))
    return per


print("703a (a): the faithful 50, three samples per arm, hand-judged "
      "(judged-faithful-300.tsv, judged-ablations.tsv)")
allids = sorted({k[0] for k in J if k[1] == "control"})
for title, ids, arms in (("ALL 50 ITEMS", allids, ("control", "a", "a-no-marks")),
                         (f"THE {len(lines)} LINES THAT WENT WORSE UNDER A", lines,
                          ("control", "a", "a-no-marks", "a-no-rule8", "a-no-bad"))):
    print(f"\n== {title}  (per sample 1/2/3: faithful, worse, nothing; "
          "then worse by bin summed over 3)")
    for arm in arms:
        p = tally(arm, ids)
        tot = collections.Counter()
        for x in p:
            tot.update(x[3])
        f = [x[0] for x in p]
        w = [x[1] for x in p]
        n = [x[2] for x in p]
        bybin = {k: v for k, v in sorted(tot.items()) if k not in ("faithful", "nothing")}
        print(f"  {arm:11s} faithful {f} (range {min(f)}-{max(f)})  worse {w} "
              f"(range {min(w)}-{max(w)})  nothing {n}  worse-by-bin {bybin}")
REV = re.compile(r"after I (already|said|named|counted|answered)|after my|after I repeated", re.I)
print("\n== reads phrased 'after I ...' (the reversal shape), per arm over all its calls")
for f in ("faithful-300", "ablation-marks-150", "ablation-rule8-bad"):
    for r in map(json.loads, open(f"{B}/{f}.jsonl")):
        t = r["got"].get("thought", "")
        if REV.search(t):
            print(f"  {r['arm']:11s} {r['id']}#{r['sample']} "
                  f"[{J[(r['id'], r['arm'], r['sample'])]}] {t}")
