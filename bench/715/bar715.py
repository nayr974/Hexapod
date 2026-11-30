"""BRIEF 715: the connect-to-want FLOOR (and the bar first tried), from the hand labels (labels715.json,
its rule written first) over the live connect pairs (pull2.json). The
embedder is the store's own (bge-small-en-v1.5, in process, CPU), the same
`want_taste` embeds a connect's thought with; the want is embedded as the
line the subconscious was shown (`question: <words>`, `build_wants`). A miss
is a labelled meet under the bar (the connect meets nothing); a wrong meet is
a labelled non-meet at or over it (an item named on a want it did not meet,
715's fault). Fewest errors; a tie goes to the HIGHER bar. Uncollected.

Usage: bar715.py > bar715.json
"""
import json
import pathlib
import sys

from brain.gateway.embed import BgeSmallEmbedder

HERE = pathlib.Path(__file__).resolve().parent
pairs = {p["id"]: p for p in json.load(open(HERE / "pull2.json"))["pairs"] if p["want"]}
labels = json.load(open(HERE / "labels715.json"))
meets, nots = set(labels["meets"]), set(labels["not_meets"])
assert meets | nots == set(pairs), sorted(set(pairs) ^ (meets | nots))
emb = BgeSmallEmbedder()
ids = sorted(pairs)
a = emb.encode([pairs[i]["thought"] for i in ids])
b = emb.encode([f"question: {pairs[i]['want']}"[:140] for i in ids])
cos = {i: round(sum(x * y for x, y in zip(u, v, strict=True)), 4) for i, u, v in zip(ids, a, b, strict=True)}
rows = []
for h in range(40, 100):
    bar = h / 100
    miss = sorted(i for i in meets if cos[i] < bar)
    wrong = sorted(i for i in nots if cos[i] >= bar)
    rows.append({"bar": bar, "misses": len(miss), "wrong_meets": len(wrong),
                 "errors": len(miss) + len(wrong), "missed": miss, "wrongly_met": wrong})
best = min(rows, key=lambda r: (r["errors"], -r["bar"]))
#: BRIEF 715 (ii), planning's ruling: the embedder is only a FLOOR that refuses
#: the absurd, AT OR UNDER the lowest real meet (two places, rounded down).
import math  # noqa: E402

lowest = min(cos[i] for i in meets)
floor = math.floor(lowest * 100) / 100
refused = sorted(i for i in nots if cos[i] < floor)
#: how each pair was matched, from its own row: the pass's `meets` id (validate
#: admits a connect only with an id among the wants shown), never a word match
matched = {str(i): {"by": "pass id" if str(pairs[i]["meets"]).startswith(("q", "g", "n", "p"))
                    else "other", "meets": pairs[i]["meets"]} for i in ids}
json.dump({"labelled": len(ids), "meets": len(meets), "not_meets": len(nots),
           "floor": floor, "lowest_real_meet": lowest,
           "floor_refuses_wrong": len(refused), "floor_refused": refused,
           "floor_refuses_real": sum(1 for i in meets if cos[i] < floor),
           "matched": matched,
           "bar": best["bar"], "at_bar": best,
           "cosines": {str(i): {"cos": cos[i], "meets": i in meets} for i in ids},
           "scores": rows}, sys.stdout, indent=1)
