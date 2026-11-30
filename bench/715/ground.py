import sqlite3
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
qs={'hard manager':'"hard manager"','unpleasantly hot':'unpleasantly OR "it\'s fine"','awful':'awful OR "little bit of pain"','coastal animal':'coastal','goose':'goose','good morning':'"good morning"','funk':'funk','meet yourself':'"meet yourself"','chest':'chest AND hand','believe/experiment':'experiment','wobble':'wobble OR wobbles OR earthquakes'}
for k,q in qs.items():
    rows=c.execute("select t.id,t.ts,t.source,substr(t.text,1,160) from turns_fts f join turns t on t.id=f.rowid where turns_fts match ? and t.session_id='reachy' and t.role='user' and t.source in ('voice','web') order by t.ts desc limit 4",(q,)).fetchall()
    print('##',k,len(rows))
    for r in rows: print('  ',r)
