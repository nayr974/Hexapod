import sqlite3, os
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
print("distinct pid on person rows:", c.execute("""SELECT COUNT(DISTINCT json_extract(json,'$.pid')) FROM ledger
 WHERE source='perception' AND json_extract(json,'$.event') IN ('person.enter','person.reappear','person.leave','person.identity_resolved')""").fetchone())
print("top pid freq:", c.execute("""SELECT COUNT(*) n FROM ledger
 WHERE source='perception' AND json_extract(json,'$.event') IN ('person.enter','person.reappear')
 GROUP BY json_extract(json,'$.pid') ORDER BY n DESC LIMIT 5""").fetchall())
for wid in (50177, 596812):
    key=c.execute("SELECT json_extract(json,'$.key') FROM ledger WHERE id=?",(wid,)).fetchone()[0]
    anc=c.execute("""SELECT id,ts,json_extract(json,'$.pid') FROM ledger WHERE source='perception'
      AND json_extract(json,'$.event')='person.identity_resolved' AND json_extract(json,'$.key')=?
      AND id<? ORDER BY id DESC LIMIT 1""",(key,wid)).fetchone()
    print(f"\n--- wake {wid}, anchor id {anc[0]} {anc[1]} pid={anc[2]} ---")
    for r in c.execute("""SELECT id, ts, json_extract(json,'$.event'),
        CASE WHEN json_extract(json,'$.key') LIKE 'id:%' THEN 'id:<name>' ELSE json_extract(json,'$.key') END
      FROM ledger WHERE source='perception' AND json_extract(json,'$.pid')=? AND id<=? AND id>=?
      AND json_extract(json,'$.event') IN ('person.enter','person.reappear','person.leave','person.identity_resolved')
      ORDER BY id DESC LIMIT 8""",(anc[2],anc[0],anc[0]-20000)):
        print("   ",r)
