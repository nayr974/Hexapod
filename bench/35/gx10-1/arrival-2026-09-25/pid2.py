import sqlite3, os
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
for wid in (50177,69084,350884,419109,486573,596812):
    key=c.execute("SELECT json_extract(json,'$.key') FROM ledger WHERE id=?",(wid,)).fetchone()[0]
    anc=c.execute("""SELECT id,ts,json_extract(json,'$.pid'),json_extract(json,'$.was_key') FROM ledger WHERE source='perception'
      AND json_extract(json,'$.event')='person.identity_resolved' AND json_extract(json,'$.key')=?
      AND id<? ORDER BY id DESC LIMIT 1""",(key,wid)).fetchone()
    wk=anc[3]; apid=wk.split(':',1)[1] if wk else None
    prev=c.execute("""SELECT id,ts,json_extract(json,'$.event'),
        CASE WHEN json_extract(json,'$.key') LIKE 'id:%' THEN 'id:<name>' ELSE json_extract(json,'$.key') END
      FROM ledger WHERE source='perception' AND json_extract(json,'$.pid')=? AND id<=?
      AND json_extract(json,'$.event') IN ('person.enter','person.reappear','person.leave')
      ORDER BY id DESC LIMIT 4""",(apid,anc[0])).fetchall()
    print(f"wake {wid} anchor {anc[0]} {anc[1]} pid={anc[2]} anon_pid={apid}")
    for p in prev: print("    ",p)
