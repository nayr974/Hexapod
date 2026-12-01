"""BRIEF 660's bench, the scoring: run 3's populations on the corrected bench
(each turn's memory only rows older than it), before (c64d5301) and after
(w660), from `arms.py`'s lines; and the first TWENTY additions and questions
of the after run, in the order run, each as he would hear it (`heard_as`:
the tree's own cut and drop). A harness, not a test.

Usage: pairs660.py BEFORE.jsonl AFTER.jsonl [--n 20]"""
import json
import sys
from collections import Counter

try:  #: BRIEF 724 (c): every figure carries its label
    import live_shape
except ImportError:  # pragma: no cover
    from tests.bench645 import live_shape

argv = sys.argv[1:]
n = 20
if "--n" in argv:
    i = argv.index("--n")
    n = int(argv[i + 1])
    del argv[i:i + 2]
runs = {name: [json.loads(x) for x in open(path) if x.strip()]
        for name, path in zip(("before", "after"), argv[:2], strict=True)}
print = live_shape.printer(  # noqa: A001 - BRIEF 724 (c): every figure labelled
    [r for rs in runs.values() for r in rs])
KINDS = ("correction", "addition", "question", "undone_act")


def a_of(r):
    return r.get("afterthought") or {}


def heard(r) -> bool:
    a = a_of(r)
    return a.get("outcome") == "offered" and bool(str(a.get("would_hear") or "").strip())


print("| run | population | n | " + " | ".join(KINDS) + " | any | offered | declined "
      "| heard | drops | cuts |")
print("|---|---|---|" + "---|" * (len(KINDS) + 7))
for name, rows in runs.items():
    for pop in ("search", "ordinary", "followup"):
        rs = [r for r in rows if r["population"] == pop]
        kinds = Counter(a_of(r).get("kind") for r in rs)
        outcomes = Counter(a_of(r).get("outcome") for r in rs)
        drops = Counter(a_of(r).get("drop") for r in rs
                        if a_of(r).get("outcome") == "offered" and a_of(r).get("drop"))
        cuts = Counter(c for r in rs for c in (a_of(r).get("cuts") or ()))
        anyk = sum(kinds[k] for k in KINDS)
        print(f"| {name} | {pop} | {len(rs)} | " + " | ".join(str(kinds[k]) for k in KINDS)
              + f" | {anyk} | {outcomes['offered']} | {outcomes['declined']} | "
              f"{sum(1 for r in rs if heard(r))} | "
              f"{', '.join(f'{k} {v}' for k, v in sorted(drops.items())) or '0'} | "
              f"{', '.join(f'{k} {v}' for k, v in sorted(cuts.items())) or '0'} |")
for name, rows in runs.items():
    out = Counter(a_of(r).get("outcome") for r in rows)
    hidden = [r.get("memory_copy", {}).get("state_hidden") for r in rows]
    print(f"\n{name}: outcomes {dict(out)}; state rows hidden per turn "
          f"min {min(h for h in hidden if h is not None)} max "
          f"{max(h for h in hidden if h is not None)}")

print(f"\n### The first {n} additions and questions of the after run, as he would hear them\n")
k = 0
for r in runs["after"]:
    a = a_of(r)
    if a.get("kind") not in ("addition", "question"):
        continue
    k += 1
    if k > n:
        break
    said = " ".join(str(r.get("reply") or "").split())
    follow = " ".join(str(a.get("follow_up") or "").split())
    hear = " ".join(str(a.get("would_hear") or "").split())
    print(f"**{k}.** {r['population']} {r['i']} (turn {r['turn_id']}): {a['kind']}; "
          f"bears on “{a.get('bears_on', '')}”")
    print(f"- He: {r['text']}")
    print(f"- Reply: {said[:500]}")
    print(f"- Follow-up: {follow[:400] or '(silent)'}")
    if a.get("outcome") != "offered":
        print(f"- He would hear: nothing ({a.get('outcome')})")
    elif a.get("drop"):
        print(f"- He would hear: nothing (dropped: {a['drop']})")
    else:
        cut = f" (cut: {', '.join(a.get('cuts') or [])})" if a.get("cuts") else ""
        print(f"- He would hear: {hear[:400]}{cut}")
    print()
