# 761: 725's closes (curiosity.answered with answered/closed/settled) since 12-01T11:27:00Z, with his turn; 734's page rows. Read-only.
import sqlite3, json, collections
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
M = 8062067
Q = "select id, ts, json from ledger where id>=8062067 and source='memory' and json like '{\"event\": \"curiosity.answered\"%' order by id"
print(Q)
tot = collections.Counter()
for i, ts, j in c.execute(Q).fetchall():
    d = json.loads(j); tot[d.get("outcome")] += 1
    hit = d.get("answered") or d.get("closed") or d.get("settled") or d.get("voiced")
    if not hit: continue
    t = c.execute("select session_id, source, text from turns where id=?", (d.get("turn"),)).fetchone()
    print(i, ts, "pass", d.get("pass"), "turn", d.get("turn"), t[:2] if t else None, repr((t[2] if t else "")[:160]))
    for k in ("voiced", "answered", "closed", "settled"):
        if d.get(k): print("     ", k, json.dumps(d[k], ensure_ascii=False)[:500])
print("outcomes:", dict(tot))
print("== 734")
cnt = collections.Counter()
for (j,) in c.execute("select json from ledger where id>=8312528 and source in ('becoming','route','people')"):
    cnt[json.loads(j).get("event")] += 1
print("events since 734 live (id>=8312528, becoming/route/people):", dict(cnt))
print("last page.filed:", c.execute("select max(id), max(ts) from ledger where id>=8062067 and source='becoming' and json like '{\"event\": \"page.filed\"%'").fetchone())
for r in c.execute("select id, ts, json from ledger where id>=8312528 and source='route' and json like '{\"event\": \"curiosity.finding\"%' order by id limit 3"): print("  ", r[0], r[1], r[2][:500])
