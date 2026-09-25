import sqlite3, os
from collections import Counter
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
runs=[r[0] for r in c.execute("""
SELECT json_extract(d.json,'$.run_id') FROM ledger d
WHERE d.source='perception' AND json_extract(d.json,'$.event')='wake_delivered'
 AND json_extract(d.json,'$.run_id') IS NOT NULL
 AND json_extract(d.json,'$.wake_id') IN (
   SELECT id FROM ledger WHERE source='perception'
    AND json_extract(json,'$.event')='wake'
    AND json_extract(json,'$.kind') LIKE 'arrival:%')""").fetchall()]
print("runs:",len(runs))
qs=",".join("?"*len(runs))
rows=c.execute(f"""SELECT json_extract(json,'$.run_id'), COUNT(*),
 GROUP_CONCAT(json_extract(json,'$.anchor'),'|'),
 GROUP_CONCAT(json_extract(json,'$.reason'),'|')
 FROM ledger WHERE source='gateway' AND json_extract(json,'$.event')='turn_marks'
 AND json_extract(json,'$.run_id') IN ({qs}) GROUP BY 1""",runs).fetchall()
print("runs with turn_marks:",len(rows))
print("rows per run:",Counter(r[1] for r in rows))
print("anchors:",Counter(r[2] for r in rows))
print("reasons:",Counter(r[3] for r in rows))
have={r[0] for r in rows}
print("runs with NO turn_marks:",[r for r in runs if r not in have])
# which chain keys are populated
ks=c.execute(f"""SELECT je.key, SUM(je.value IS NOT NULL), COUNT(*) FROM ledger l, json_each(l.json,'$.chain') je
 WHERE l.source='gateway' AND json_extract(l.json,'$.event')='turn_marks'
 AND json_extract(l.json,'$.run_id') IN ({qs}) GROUP BY 1""",runs).fetchall()
for k,nn,tot in ks: print(f"  {k}: {nn}/{tot}")
