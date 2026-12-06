"""787 and 802 tables from the raw rows (planning's scoring, 2026-12-05).

  python3 -I bench/787/report787.py ROWS_JSON            -> prints markdown, writes score files

787: per question and per labelled answer, right/n; under 5 labelled items,
"too few to score (n=...)". `doing` labelled `other` is not scored: each arm's
answers on those items are given as a distribution. The blind pair list is
`tools/bakeoff.blind_pairs` over the arms that describe (A0-A3), current A0.
802: per prompt, each arm's answer; the lookalikes' false alarms; times.
"""
from __future__ import annotations

import json
import pathlib
import random
import statistics
import sys
from collections import Counter

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import bakeoff  # noqa: E402

RAW = REPO / "bench/787/raw"
GRAW = REPO / "bench/802/raw"
MIN_N = 5
ARMS_787 = ("recorded", "A0", "A1", "A2", "A3", "A4off", "A4low", "P3a", "P3b")


def cell(right: int, n: int) -> str:
    if n < MIN_N:
        return f"too few to score (n={n})"
    return f"{right}/{n} ({100 * right / n:.0f}%)"


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None


def main(rows_json: str) -> int:
    d = json.load(open(rows_json))
    sample, labels = d["sample"], d["labels"]
    ids = sample["clip_ids"]
    by_arm = {}
    for a in ARMS_787:
        p = RAW / f"{a}.jsonl"
        if p.exists():
            rows = {r["clip"]: r for r in map(json.loads, p.read_text().splitlines())}
            if a == "recorded":   # the recorded clip reading has no closed answers
                rows = {c: r for c, r in rows.items() if r.get("kind") == "gist"}
            by_arm[a] = rows
    out = {}
    print("### 787: right/n per question and labelled answer\n")
    for q, values in (("people", ("0", "1", "2+")),
                      ("doing", ("desk", "idle", "eating", "talking", "moving", "resting")),
                      ("interruptible", ("free", "partly", "occupied"))):
        hdr = "| arm | rows | errors | " + " | ".join(f"{q}={v} (n={sum(labels[c][q] == v for c in ids)})"
                                                   for v in values) + " | all scored |"
        print(hdr)
        print("|" + "---|" * (hdr.count("|") - 1))
        for a, rows in by_arm.items():
            cells, tot_r, tot_n = [], 0, 0
            for v in values:
                cs = [c for c in ids if labels[c][q] == v and c in rows]
                r = sum(rows[c].get(q) == v for c in cs)
                cells.append(cell(r, len(cs)))
                tot_r, tot_n = tot_r + r, tot_n + len(cs)
            errs = sum(1 for r in rows.values() if r.get("error"))
            out.setdefault(a, {})[q] = {"right": tot_r, "n": tot_n}
            print(f"| {a} | {len(rows)} | {errs} | " + " | ".join(cells) + f" | {cell(tot_r, tot_n)} |")
        print()
    other = [c for c in ids if labels[c]["doing"] == "other"]
    print(f"### 787: what each arm calls his `other` (n={len(other)} labelled other)\n")
    print("| arm | answers on the `other` items |")
    print("|---|---|")
    for a, rows in by_arm.items():
        dist = Counter(str(rows[c].get("doing")) for c in other if c in rows)
        out[a]["other_dist"] = dict(dist)
        print(f"| {a} | " + ", ".join(f"{k} {v}" for k, v in dist.most_common()) + " |")
    print()
    print("### 787: by kind (people + interruptible + doing-not-other, right/n)\n")
    print("| arm | clip | gist |")
    print("|---|---|---|")
    for a, rows in by_arm.items():
        cs = []
        for kind in ("clip", "gist"):
            r = n = 0
            for c in ids:
                if sample["clips"][c]["kind"] != kind or c not in rows:
                    continue
                for q in ("people", "interruptible", "doing"):
                    if q == "doing" and labels[c]["doing"] == "other":
                        continue
                    n += 1
                    r += rows[c].get(q) == labels[c][q]
            cs.append(cell(r, n))
        print(f"| {a} | {cs[0]} | {cs[1]} |")
    print()
    print("### 787: wall time per item (s, median / p90) and tokens (median in / out)\n")
    for a, rows in by_arm.items():
        w = [r["wall_s"] for r in rows.values() if r.get("wall_s") and not r.get("error")]
        ti = [r["tokens"]["in"] for r in rows.values() if r.get("tokens") and r["tokens"].get("in")]
        to = [r["tokens"]["out"] for r in rows.values() if r.get("tokens") and r["tokens"].get("out")]
        if w:
            print(f"- {a}: {statistics.median(w):.2f} / {pct(w, 0.9):.2f} s over {len(w)} items; "
                  f"tokens {statistics.median(ti) if ti else '-'} / {statistics.median(to) if to else '-'}")
    (RAW / "score787.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    desc = {a: list(by_arm[a].values()) for a in ("A0", "A1", "A2", "A3") if a in by_arm}
    if "A0" in desc and len(desc) > 1:
        pairs, key = bakeoff.blind_pairs(desc, sample, labels, current="A0",
                                         rng=random.Random(787))
        with open(RAW / bakeoff.PAIRS_FILE, "w") as fh:
            for p in pairs:
                fh.write(json.dumps(p, sort_keys=True) + "\n")
        (RAW / bakeoff.PAIRS_KEY_FILE).write_text(json.dumps(key, indent=1, sort_keys=True) + "\n")
        print(f"\nblind pairs: {len(pairs)} ({', '.join(key['arms'])} against A0)")
    # ---- 802
    gs = {}
    for a in ("G0", "G1", "G2"):
        p = GRAW / f"{a}.jsonl"
        if p.exists():
            gs[a] = [json.loads(x) for x in p.read_text().splitlines()]
    if not gs:
        return 0
    print("\n### 802: per prompt (NEAR, one hold each; FAR not recorded)\n")
    arms = list(gs)
    print("| prompt | truth | " + " | ".join(arms) + " | FAR |")
    print("|---|---|" + "---|" * len(arms) + "---|")
    base = gs[arms[0]]
    ans = {a: {r["row"]: (r.get("answer") if a != "G2" else r["g2"]) for r in gs[a]} for a in arms}
    for r in base:
        print(f"| {r['prompt']} | {r['truth']} | " +
              " | ".join(str(ans[a].get(r["row"])) for a in arms) + " | not recorded |")
    print()
    for a in arms:
        g = [r for r in gs[a] if r["truth"] != "none"]
        lk = [r for r in gs[a] if r["truth"] == "none"]
        right = sum(ans[a][r["row"]] == r["truth"] for r in g)
        fa = sum(ans[a][r["row"]] not in ("none", None) and
                 not str(ans[a][r["row"]]).startswith("unparsed") for r in lk)
        print(f"- {a}: gestures right {right}/{len(g)}; lookalikes called a gesture {fa}/{len(lk)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
