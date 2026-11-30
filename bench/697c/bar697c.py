"""BRIEF 697c (1): the repeat bar, scored on the hand labels
(labels697c.json, its rule written first) over pairs697c.json, at every
hundredth from 0.70 to 0.99. A miss is a labelled repeat under the bar (it
would mint again); a wrong join is a labelled different line at or over it
(a new question lost into an old one). The bar is the fewest errors; a tie
goes to the HIGHER bar, because a wrong join loses a line and a miss only
mints the duplicate 697 B already mints. Uncollected (bench/).

Usage: bar697c.py > bar697c.json
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
pairs = {p["i"]: p for p in json.load(open(HERE / "pairs697c.json"))["pairs"]}
labels = json.load(open(HERE / "labels697c.json"))
rep, diff = set(labels["repeat"]), set(labels["not_repeat"])
rows = []
for h in range(70, 100):
    bar = h / 100
    miss = sorted(i for i in rep if pairs[i]["cosine"] < bar)
    wrong = sorted(i for i in diff if pairs[i]["cosine"] >= bar)
    rows.append({"bar": bar, "misses": len(miss), "wrong_joins": len(wrong),
                 "errors": len(miss) + len(wrong), "missed": miss, "wrongly_joined": wrong})
best = min(rows, key=lambda r: (r["errors"], -r["bar"]))
json.dump({"labelled": len(rep) + len(diff), "repeats": len(rep), "different": len(diff),
           "bar": best["bar"], "at_bar": best, "scores": rows}, sys.stdout, indent=1)
