import json, re, bisect, datetime as dt, sys, collections
S = sys.argv[1]
o = json.loads(open(S + "/marks.txt").read()[4:])
d = json.loads(open(S + "/turns.txt").read()[4:])
clips = set(d["clips"])


def ep(ts):
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


turns = [t for t in d["turns"] if t[2] in ("voice", "overheard")]
tt = [ep(t[0]) for t in turns]
for x in o:
    e = ep(x["ts"])
    i = bisect.bisect_left(tt, e)
    best = None
    for j in (i - 1, i, i + 1):
        if 0 <= j < len(tt) and abs(tt[j] - e) < 2.0 and (best is None or abs(tt[j] - e) < abs(tt[best] - e)):
            best = j
    x["stood"] = turns[best][1] if best is not None else None
    x["source"] = turns[best][2] if best is not None else None
    x["on_disk"] = x["clip"].rsplit("/", 1)[1] in clips
print("marks", len(o), "matched", sum(x["stood"] is not None for x in o),
      "on disk", sum(x["on_disk"] for x in o))
NAME = re.compile(r"\b(robot|ryan|allison|john|alec|reachy)\b", re.I)
usable = [x for x in o if x["on_disk"] and x["stood"]]
a = [x for x in usable if NAME.search(x["stood"])]
print("a on disk", len(a), collections.Counter(m.lower() for x in a for m in NAME.findall(x["stood"])))
allA = [x for x in o if x["stood"] and NAME.search(x["stood"])]
print("a incl. deleted clips", len(allA))
print("disk span", min(x["ts"] for x in o if x["on_disk"]), max(x["ts"] for x in o if x["on_disk"]))
for x in a:
    print(" A", x["ts"], x["source"], repr(x["stood"])[:80], "| first:", repr(x["first"])[:40])
HOM = re.compile(r"\b(a robot|who's on|done|shame|ron|brian|rain|rian|lion|bryan|alex|alan|alice|ellison|alison|jon|joan|june|gone|robert|rabbit|roberts?|row bot|rowboat|reach|richie|peachy|preachy|reaching|teachy|beachy|ally|alley)\b", re.I)
h = [x for x in usable if not NAME.search(x["stood"]) and HOM.search(x["stood"])]
print("homophones on disk", len(h))
for x in h:
    print(" H", x["ts"], x["source"], repr(x["stood"])[:90])
json.dump({"usable": usable}, open(S + "/usable.json", "w"))
