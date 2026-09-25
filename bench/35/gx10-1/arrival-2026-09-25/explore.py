import sqlite3, json, os
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
Q_WAKE="""
SELECT id, ts, json_extract(json,'$.at_ts'), json_extract(json,'$.key'),
       json_extract(json,'$.identity') IS NOT NULL, json_extract(json,'$.away_s'),
       json_type(json,'$.away_s')
FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='wake'
  AND json_extract(json,'$.kind') LIKE 'arrival:%' ORDER BY id
"""
w=c.execute(Q_WAKE).fetchall()
print("arrival wakes:", len(w))
Q_DEL="""
SELECT json_extract(json,'$.wake_id'), id, ts, json_extract(json,'$.at'),
       json_extract(json,'$.spoke'), json_extract(json,'$.why'),
       json_extract(json,'$.run_id'), json_extract(json,'$.admission')
FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='wake_delivered'
  AND json_extract(json,'$.wake_id') IN (%s)
""" % ",".join(str(r[0]) for r in w)
d=c.execute(Q_DEL).fetchall()
print("deliveries matched:", len(d), "distinct wake_ids:", len({r[0] for r in d}))
dm={r[0]:r for r in d}
missing=[r[0] for r in w if r[0] not in dm]
print("wakes with NO wake_delivered:", len(missing), missing)
# run_id -> session
runids=[dm[r[0]][6] for r in w if r[0] in dm and dm[r[0]][6]]
print("deliveries with run_id:", len(runids))
if runids:
    qs=",".join("?"*len(runids))
    rs=c.execute(f"SELECT session_id, COUNT(DISTINCT run_id) FROM runs WHERE run_id IN ({qs}) GROUP BY session_id", runids).fetchall()
    print("sessions:", rs)
# spoke / why / admission census
from collections import Counter
print("spoke:", Counter(dm[r[0]][4] for r in w if r[0] in dm))
print("why:", Counter(dm[r[0]][5] for r in w if r[0] in dm))
print("admission:", Counter(dm[r[0]][7] for r in w if r[0] in dm))
