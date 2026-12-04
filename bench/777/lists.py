"""Build the step-0 clip sets (a), (b) and the trim arm, from marks/turns/log reads."""
import json, re, random, sys, datetime as dt, bisect
S = sys.argv[1]
u = json.load(open(S + "/usable.json"))["usable"]
NAME = re.compile(r"\b(robot|ryan|allison|alison|john|alec|reachy)\b", re.I)
HOM = re.compile(r"\b(a robot|who's on|done|shame|ron|brian|rain|rian|lion|bryan|alex|alan|alice|ellison|jon|joan|june|gone|robert|rabbit|roberts?|row bot|rowboat|reach|richie|peachy|preachy|reaching|teachy|beachy|ally|alley|sleepy|slippy|nap)\b", re.I)
EXTRA_B = {"2026-12-04T04:49:36.723Z", "2026-12-04T04:49:06.957Z"}
a = [x for x in u if NAME.search(x["stood"])]
for x in a:
    x["names"] = sorted({("allison" if m.lower() == "alison" else m.lower()) for m in NAME.findall(x["stood"])})
a.sort(key=lambda x: (x["ts"] != "2026-12-04T04:47:55.387Z", x["ts"]))
b_h = [x for x in u if not NAME.search(x["stood"]) and (HOM.search(x["stood"]) or x["ts"] in EXTRA_B)]
rest = [x for x in u if not NAME.search(x["stood"]) and x not in b_h and x["stood"].strip()]
random.Random(777).shuffle(rest)
b = b_h + rest[:max(0, len(a) - len(b_h))]
for x in b:
    x["kind"] = "homophone/coordinator" if x in b_h else "random"
b.sort(key=lambda x: x["ts"])

# trim arm: kept clips since 18:55:07Z, texts_differ true, voiced < 1.2 s by brain.log
marks = json.loads(open(S + "/marks.txt").read()[4:])
clips = set(json.loads(open(S + "/turns.txt").read()[4:])["clips"])


def ep(ts):
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def lep(line):
    return dt.datetime.strptime(line[:23], "%Y-%m-%d %H:%M:%S,%f").replace(tzinfo=dt.timezone.utc).timestamp()


vad, ended = [], []
for line in open(S + "/loglines.txt"):
    m = re.search(r"\(end of speech [\d.]+ s, ([\d.]+) s voiced\)", line)
    if m:
        vad.append((lep(line), float(m.group(1))))
    m = re.search(r"voice: turn ended \([^)]*\): (['\"])(.*)\1\s*$", line)
    if m:
        ended.append((lep(line), m.group(2)))
vt = [v[0] for v in vad]
et = [e[0] for e in ended]
stood_by_ts = {x["ts"]: x["stood"] for x in u}


def nearest(ts_list, rows, e, before=6.0, after=1.0):
    i = bisect.bisect_right(ts_list, e + after)
    best = None
    for j in range(max(0, i - 4), i):
        if e - before <= ts_list[j] <= e + after and (best is None or abs(ts_list[j] - e) < abs(ts_list[best] - e)):
            best = j
    return rows[best] if best is not None else None


trim = []
for x in marks:
    if x["ts"] < "2026-12-03T18:55:07Z" or not x["differ"]:
        continue
    if x["clip"].rsplit("/", 1)[1] not in clips:
        continue
    e = ep(x["ts"])
    v = nearest(vt, vad, e)
    if v is None or v[1] >= 1.2:
        continue
    first = x["first"]
    if first is None:
        en = nearest(et, ended, e)
        first = en[1] if en else None
    trim.append(dict(ts=x["ts"], clip=x["clip"], voiced=v[1], first=first,
                     stood=x["second"] if x["second"] is not None else stood_by_ts.get(x["ts"]),
                     echo=x["ts"] == "2026-12-04T04:49:36.723Z"))
must = {"2026-12-04T04:47:55.387Z", "2026-12-04T04:49:06.957Z", "2026-12-04T04:44:20.448Z"}
print("a", len(a), "b", len(b), "(homophone/coordinator", len(b_h), ") trim", len(trim),
      "must-have present", must <= {t["ts"] for t in trim})
for t in trim:
    if t["ts"] in must:
        print(" ", t["ts"], t["voiced"], repr(t["first"]), repr(t["stood"]))
json.dump({"a": a, "b": b, "trim": trim}, open(S + "/sets.json", "w"), indent=0)
paths = sorted({x["clip"] for x in a + b + trim})
open(S + "/copylist.txt", "w").write("\n".join(paths) + "\n")
print("clips to copy", len(paths))
