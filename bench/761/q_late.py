# 761: rows for 734, 738, 739, 740 and 730's producers, each bounded by its landing's min ledger id. Read-only.
import sqlite3, json
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
def min_id(ts):
    lo, hi = 8062067, c.execute("select max(id) from ledger").fetchone()[0]
    while lo < hi:
        mid = (lo + hi) // 2
        if c.execute("select ts from ledger where id>=? order by id limit 1", (mid,)).fetchone()[0] < ts: lo = mid + 1
        else: hi = mid
    return lo
L = {"730found": "2026-12-02T08:39:04Z", "730fu": "2026-12-02T13:13:59Z", "730feed": "2026-12-02T14:39:00Z",
     "734": "2026-12-02T19:35:57Z", "738": "2026-12-02T22:49:11Z", "739": "2026-12-02T23:52:03Z",
     "741": "2026-12-03T00:46:09Z", "740": "2026-12-03T02:26:59Z"}
I = {k: min_id(v) for k, v in L.items()}
print("min ids:", I)
def rows(lo, where, n=None):
    q = "select id, ts, source, json from ledger where id>=? and " + where + " order by id"
    out = c.execute(q, (lo,)).fetchall()
    print("--", q.replace("?", str(lo)), "->", len(out))
    return out if n is None else out[:n]
def show(r, k=900): print("  ", r[0], r[1], r[2], r[3][:k])
print("== 730: agenda rows with origin feed/followup/found")
for r in rows(I["730found"], "source in ('social','appraiser') and (json like '%\"origin\": \"feed\"%' or json like '%\"origin\": \"followup\"%' or json like '%\"origin\": \"found\"%')"): show(r)
print("== 730: inner_life.resolved/detailed since FOUND (the harvester's input)")
for r in rows(I["730found"], "source='route' and (json like '{\"event\": \"inner_life.resolved\"%' or json like '{\"event\": \"inner_life.detailed\"%')", 6): show(r, 400)
print("== 734: page rows naming a new page since 734 (page.filed with a subject not seen before 734)")
old = set()
for (j,) in c.execute("select json from ledger where id>=8062067 and id<? and source='becoming' and json like '{\"event\": \"page.%'", (I["734"],)):
    d = json.loads(j); old.add(d.get("page") or d.get("slug"))
new = {}
for r in rows(I["734"], "source='becoming' and json like '{\"event\": \"page.%'"):
    d = json.loads(r[3]); p = d.get("page") or d.get("slug")
    if p and p not in old and p not in new: new[p] = r
print("  new pages:", len(new))
for p, r in list(new.items())[:12]: show(r, 500)
print("== 738: replay passes, held, paused, mull rows since 738")
for r in rows(I["738"], "source='replay'", 3): show(r, 1200)
for r in rows(I["738"], "source='route' and json like '{\"event\": \"mind.inner_life.held\"%'"): show(r, 400)
for r in rows(I["738"], "source='appraiser' and json like '{\"event\": \"subconscious.paused\"%'"): show(r, 400)
m = rows(I["738"], "source='route' and json like '{\"event\": \"mind.inner_life.mull\"%'")
print("   mull rows with a cite-ish field:", [r[0] for r in m if any(k in json.loads(r[3]) for k in ("cites", "cited", "cite", "grounds"))])
for r in m[:2]: show(r, 900)
print("== 739: belief rows since 739")
for r in rows(I["739"], "source='belief' and json not like '%reflective_pass%'"): show(r, 500)
print("== 740: reflective passes since 740 (all faculties)")
for r in rows(I["740"], "source in ('reverie','loom','preoccupation','replay','belief') and json like '{\"event\": \"reflective_pass\"%'"): show(r, 900)
print("== 740: rows naming price since 740")
for r in rows(I["740"], "json like '%price%' and source not in ('model_gateway','perception')", 8): show(r, 600)
