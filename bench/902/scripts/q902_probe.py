"""902 probe: key shapes of one turn_marks and one turn_cut row (no text values)."""
import sqlite3, json, sys
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
T0 = sys.argv[1]
print([r[1] for r in db.execute("pragma table_info(ledger)")])
def shape(d):
    return {k: (type(v).__name__ if not isinstance(v, dict) else shape(v)) if not isinstance(v,(int,float)) or isinstance(v,bool) else v for k, v in d.items()}
for ev in ("turn_marks", "turn_cut"):
    n = 0; srcs = {}
    for ts, src, wr, j in db.execute("select ts,source,writer,json from ledger where ts>=? and json like ?", (T0, '%"'+ev+'"%')):
        d = json.loads(j)
        if d.get("event") != ev and d.get("kind") != ev: continue
        srcs[(src, wr)] = srcs.get((src, wr), 0) + 1
        if n == 0:
            s = shape(d)
            for k in ("prob","rms","words","text","partial","partials"):
                if k in d: s[k] = f"{type(d[k]).__name__} len {len(d[k]) if hasattr(d[k],'__len__') else ''}"
            print(ev, ts, json.dumps(s)[:3000])
        n += 1
    print(ev, n, srcs)
