# 899 adoption, step 1: key shapes only (no values) of the rows the read joins.
import sqlite3, json, collections
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
T0, T1 = '2026-12-01T00:00:00', '2026-12-09T00:00:00'
shape = collections.Counter(); ev = collections.Counter()
for src, wr, j in db.execute("select source, writer, json from ledger where ts>=? and ts<? and source='gateway' and (json like '%\"commit_to_submit\"%' or json like '%\"late_context\"%' or json like '%\"turn_request\"%') limit 20000", (T0, T1)):
    d = json.loads(j); e = d.get('event')
    if e not in ('commit_to_submit', 'late_context', 'turn_request'): continue
    ev[(e, wr)] += 1
    shape[(e, tuple(sorted(d)))] += 1
    if e == 'commit_to_submit' and isinstance(d.get('speculation'), dict):
        shape[('spec', tuple(sorted(d['speculation'])))] += 1
print(ev)
for k, v in shape.most_common(30): print(v, k)
print([r for r in db.execute("select ts from ledger where ts>=? and ts<? and json like '%\"brain_started\"%' and source!='gateway' order by ts limit 3", (T0, T1))])
print([r[0] for r in db.execute("select distinct source from ledger where ts>=? and ts<? and json like '%\"brain_started\"%' limit 5", (T0, T1))])
