"""BRIEF 697c (1): the labelled sample the repeat bar is set from. No engine
call: the embedder is the store's own (bge-small-en-v1.5, in process, CPU).
Uncollected (bench/).

THE POPULATION: 697 B's sort (bench/697b/sort_b.json, `after_items`), its
replayed names of loom, reverie and preoccupation -- the lines to him the
replay minted, in mint order. For each, its NEAREST EARLIER line by cosine
(the open population a new line is compared with at its minting; every
replayed arm lives at least two days, so the earlier lines of the window
stand for it), with 664's own rule-1 verdict on the pair beside it (`rule1`:
the sort's near-duplicate test, 70 % containment of 4+ letter words).

The sample labelled by hand (labels697c.json, the rule written first, in
that file): every pair at cosine >= 0.70, and every pair the sort called a
near-duplicate whatever its cosine.

Usage: pairs697c.py > pairs697c.json
"""
import json
import pathlib
import re
import sys

from brain.gateway.embed import BgeSmallEmbedder

HERE = pathlib.Path(__file__).resolve().parent
FACULTIES = ("loom", "reverie", "preoccupation")


def toks(s):
    return set(re.findall(r"[a-z]{4,}", s.lower()))


def rule1(a, b):
    ta, tb = toks(a), toks(b)
    return a == b or (min(len(ta), len(tb)) >= 4
                      and len(ta & tb) / min(len(ta), len(tb)) >= 0.7)


def main():
    sort = json.load(open(HERE.parent / "697b" / "sort_b.json"))
    rows = sorted((r for r in sort["after_items"]
                   if r.get("replayed") and r["faculty"] in FACULTIES),
                  key=lambda r: r["minted"])
    emb = BgeSmallEmbedder()
    emb.load()
    vecs = emb.encode([r["name"] for r in rows])
    out = []
    for i, r in enumerate(rows):
        if i == 0:
            continue
        best = max(range(i), key=lambda j: sum(a * b for a, b in zip(vecs[i], vecs[j])))
        cos = sum(a * b for a, b in zip(vecs[i], vecs[best]))
        out.append({"i": i, "minted": r["minted"], "faculty": r["faculty"], "line": r["name"],
                    "nearest": rows[best]["name"], "nearest_minted": rows[best]["minted"],
                    "cosine": round(cos, 4), "sort_bin": r["bin"],
                    "rule1": rule1(r["name"], rows[best]["name"])})
    json.dump({"n_lines": len(rows), "pairs": out}, sys.stdout, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
