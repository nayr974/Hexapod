#!/usr/bin/env python3
"""The 20-file VOiCES subset for Part F's paced-vs-unpaced check.

Seed 20260905, balanced over room, distractor and mic as far as 20 rows
allow. The full manifest is 4 rooms x 4 distractors x 2 mics = 32 cells over
200 rows, so 20 rows cannot cover every cell; the quotas that *are*
achievable are 5 per room, 5 per distractor and 10 per mic, and this draw
hits all three exactly.

Method, deterministic given the seed: shuffle the 200 manifest rows with
random.Random(20260905), then walk the shuffled list once and take a row only
if none of its three group values is already at quota. That is a greedy
balanced draw, not a stratified one; it is reproducible and it is checked
below (the script asserts the quotas came out right).

    python3 bench/04/runs/partF/select_subset20.py \
        --manifest bench/04/corpus-far/voices/manifest.tsv \
        --out bench/04/runs/partF/voices-subset20.ids
"""
import argparse, collections, random, sys

SEED = 20260905
QUOTA = {"room": 5, "distractor": 5, "mic": 10}
N = 20


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=N)
    a = ap.parse_args()

    with open(a.manifest, encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n").split("\t")
        rows = [dict(zip(header, l.rstrip("\n").split("\t")))
                for l in fh if l.strip()]
    order = {r["id"]: i for i, r in enumerate(rows)}

    shuffled = list(rows)
    random.Random(SEED).shuffle(shuffled)

    used = collections.Counter()
    picked = []
    for r in shuffled:
        if len(picked) >= a.n:
            break
        keys = [(c, r[c]) for c in QUOTA]
        if any(used[k] >= QUOTA[k[0]] for k in keys):
            continue
        used.update(keys)
        picked.append(r)
    if len(picked) < a.n:
        raise SystemExit("only %d rows satisfy the quotas" % len(picked))

    picked.sort(key=lambda r: order[r["id"]])       # manifest order
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write("# VOiCES 20-file subset for Part F's paced-vs-unpaced "
                 "check. seed=%d, quotas room<=5 distractor<=5 mic<=10.\n"
                 % SEED)
        for r in picked:
            fh.write("%s\n" % r["id"])

    for col in QUOTA:
        c = collections.Counter(r[col] for r in picked)
        print("%-11s %s" % (col, dict(sorted(c.items()))))
    dur = sum(float(r["duration_s"]) for r in picked)
    print("rows %d, audio %.1f s (%.1f min)" % (len(picked), dur, dur / 60))
    print("-> %s" % a.out)


if __name__ == "__main__":
    sys.exit(main())
