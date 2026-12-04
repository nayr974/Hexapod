"""777 step 0 analysis: per arm, names right in (a), names invented in (b), changed (b) transcripts.

usage: analyse.py <rows.jsonl>
"""
import json, re, sys, collections

NAME = re.compile(r"\b(robot|ryan|allison|alison|john|alec|reachy|someone)\b", re.I)


def names(t):
    return {("allison" if m.lower() == "alison" else m.lower()) for m in NAME.findall(t or "")}


rows = [json.loads(l) for l in open(sys.argv[1])]
by = collections.defaultdict(dict)
for r in rows:
    by[(r["set"], r["ts"])][r["boost"]] = r["text"]
boosts = sorted({r["boost"] for r in rows})
meta = {(r["set"], r["ts"]): r for r in rows}
mode = rows[0]["mode"]
print(f"## {mode}: {len([k for k in by if k[0] == 'a'])} (a) clips, {len([k for k in by if k[0] == 'b'])} (b) clips")
print("| boost | (a) names right / expected | (a) 'robot' right | (b) names invented (clips) | (b) transcripts changed vs boost 0 |")
print("|---|---|---|---|---|")
for bst in boosts:
    exp = got = rexp = rgot = 0
    inv = []
    chg = []
    for (s, ts), arms in sorted(by.items()):
        m = meta[(s, ts)]
        t = arms.get(bst, "")
        if s == "a":
            want = set(m["names"]) - {"someone"}
            exp += len(want)
            got += len(want & names(t))
            if "robot" in want:
                rexp += 1
                rgot += "robot" in names(t)
        else:
            extra = names(t) - names(m["stood"])
            if extra:
                inv.append((ts, t, sorted(extra)))
            if bst and t != arms.get(0, ""):
                chg.append((ts, arms.get(0, ""), t))
    print(f"| {bst} | {got}/{exp} | {rgot}/{rexp} | {len(inv)} | {len(chg) if bst else '-'} |")
    for ts, t, e in inv:
        print(f"    invented @ {ts}: {t!r} adds {e}")
    for ts, t0, t in chg:
        print(f"    changed  @ {ts}: {t0!r} -> {t!r}")
k = ("a", "2026-12-04T04:47:55.387Z")
if k in by:
    print("04:47:55Z (he said 'Hey Robot'):", {b: by[k].get(b) for b in boosts})
# (a) transcripts changed by any boost
print("(a) clips whose text changed with boost:")
for (s, ts), arms in sorted(by.items()):
    if s == "a" and len({arms.get(b) for b in boosts}) > 1:
        print(f"    {ts}: " + " | ".join(f"{b}: {arms.get(b)!r}" for b in boosts))
