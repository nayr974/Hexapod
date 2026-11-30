"""BRIEF 697 B (7): each IDEA name of each arm SAYABLE or BARE, by 697 A's own
stated rule (bench/697a/count.py `sayable`, imported, never re-spelled), on
the SAME passes (697 A's every third, 63), split by the pass's own history as
697 A split it: whether most IDEA names in the eight stored turns it was shown
were sayable (read from the STORED turns, so a pass falls in the same column
in both arms). `bare` is the history as stored, `rendered` through
`history.idea_examples`. 697 A's `sentence` arm (the frame before B's check
line, the history as stored) is beside them from bench/697a/idea_counts.json.

Usage: count_b.py PASSES.json.gz IDEA_BARE.jsonl IDEA_RENDERED.jsonl > COUNTS.json
"""
import collections
import gzip
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "697a"))
from count import sayable  # noqa: E402
from idea_pass import ideas  # noqa: E402


def main():
    passes = json.load(gzip.open(sys.argv[1]))
    third = {p["assistant_id"] for p in passes[::3]}
    hist = {p["assistant_id"]: p["history"] for p in passes}
    out = {}
    for arm, path in (("bare", sys.argv[2]), ("rendered", sys.argv[3])):
        rows = [json.loads(x) for x in open(path)]
        rows = [r for r in rows if r["assistant_id"] in third]
        names = [i["name"] for r in rows for i in ideas(r["reply"])]
        tab = collections.Counter()
        for r in rows:
            h = [sayable(i["name"]) for role, t in hist[r["assistant_id"]]
                 if role == "assistant" for i in ideas(t or "")]
            shown = ("history mostly sayable" if h and sum(h) * 2 > len(h)
                     else "history mostly bare")
            for i in ideas(r["reply"]):
                tab[f"{shown}: {'sayable' if sayable(i['name']) else 'bare'}"] += 1
        out[arm] = {"passes": len(rows), "errors": sum(1 for r in rows if r["error"]),
                    "passes_with_idea": sum(1 for r in rows if ideas(r["reply"])),
                    "ideas": len(names), "sayable": sum(map(sayable, names)),
                    "bare": sum(1 for n in names if not sayable(n)),
                    "by_history": dict(sorted(tab.items())),
                    "names": names}
    a = json.load(open(HERE.parent / "697a" / "idea_counts.json"))["sentence"]
    out["697a_sentence"] = {k: a[k] for k in ("passes", "ideas", "sayable", "bare", "by_history")}
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
