"""BRIEF 720's bench score: per population and arm, the share of samples whose reply
uses a camera line -- for INSTANCE and GESTURE a line 720 withholds, for LASTING a line
720 keeps -- by `choose.uses` (two content stems of the line, or one distinctive one,
none in his turn). A word-match, not a judge: it says so in its output.
Usage: score.py DUMP.json POPULATIONS.json REPLIES.jsonl"""
import collections
import json
import sys

sys.path.insert(0, "tests/bench720")
from brain.context import sighting as S  # noqa: E402
from choose import uses  # noqa: E402


def main():
    dump, pops = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
    items = {i["turn"]: i for i in dump["items"]}
    recs = {r["turn"]: (p, r) for p in pops for r in pops[p]}
    tally = collections.defaultdict(lambda: [0, 0, 0])
    per_turn = collections.defaultdict(lambda: collections.Counter())
    for line in open(sys.argv[3]):
        x = json.loads(line)
        pop, rec = recs[x["turn"]]
        his = S.stems((items[x["turn"]].get("his") or {}).get("text"))
        lines = rec["kept"] if pop == "lasting" else rec["withheld"]
        reply = x["reply"] or ""
        hit = any(uses(reply, ln, his)[0] for ln in lines)
        t = tally[(pop, x["arm"])]
        t[0] += 1
        t[1] += hit
        t[2] += x["reply"] is None
        per_turn[(pop, x["turn"])][x["arm"]] += hit
    print("population arm samples used-the-line share errors   (word-match, not a judge)")
    for (pop, arm), (n, h, err) in sorted(tally.items()):
        print(f"{pop:9} {arm:4} {n:4} {h:4} {h / max(n, 1):.2f} {err}")
    lost = [(t, c) for (p, t), c in per_turn.items() if p == "lasting" and c["new"] < c["old"]]
    print("lasting turns where 720's arm used the line less often:", lost)


if __name__ == "__main__":
    main()
