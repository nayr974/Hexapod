"""902 part 4: replay the repo's own ThinkFilter on each reply's text, fed one word-piece at a time
(leading whitespace + word, the shape tokens arrive in), and record how many pieces it held before
releasing anything. Text is read in-process only; only counts are written. Store mode=ro, ts-bounded."""
import sys, json, re, sqlite3
sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")
from brain.turn.think_filter import ThinkFilter, listener_name, HEAD_STARTERS
T0, T1, HUB, OUT = sys.argv[1:5]
runs = set(json.load(open(HUB))["marks"])
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
L = listener_name(None)
out = {}
for r, txt in db.execute("select run_id,text from turns where role='assistant' and ts>=? and ts<?", (T0, T1)):
    if r not in runs or r in out or not txt: continue
    pieces = re.findall(r"\s*\S+", txt)
    f = ThinkFilter(listener=L); held = None
    for i, p in enumerate(pieces):
        if f.feed(p):
            held = i; break
    m = re.match(r"\s*([A-Za-z][A-Za-z'’]*)", txt)
    out[r] = {"held": held, "n": len(pieces), "starter": bool(m and m.group(1).lower() in HEAD_STARTERS)}
json.dump(out, open(OUT, "w"))
print(len(out))
