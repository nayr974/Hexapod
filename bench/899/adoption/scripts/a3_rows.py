# 899 adoption, step 3: one line per Tier A voice turn that met a speculation (commit_to_submit.speculation),
# joined by run_id to its late_context row (counts and states only, no text), plus brain_started times.
# Read only: mode=ro, every query bounded by ts.
import sqlite3, json, collections, sys
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
T0, T1 = '2026-12-01T00:00:00', '2026-12-09T00:00:00'
late = {}
for ts, j in db.execute("select ts,json from ledger where ts>=? and ts<? and source='gateway' and writer='brain.turn' and json like '%\"late_context\"%'", (T0, T1)):
    d = json.loads(j)
    if d.get('event') != 'late_context': continue
    lk = d.get('lookups') or []
    late[d.get('run_id')] = {
        'tail_tokens': d.get('tail_tokens') or 0,
        'memory': (None if d.get('memory') is None else ('in_first' if d['memory'] == 'in the first request' else ('late' if str(d['memory']).startswith('late') else 'other'))),
        'riding': d.get('riding') or 0, 'in_flight_line': bool(d.get('in_flight_line')),
        'wanted_web': bool(d.get('wanted_web')), 'wanted_memory': bool(d.get('wanted_memory')),
        'in_tail': sorted(f"{x.get('source')}/{x.get('origin')}" for x in lk if x.get('used_by') in ('tail', 'in_tail') or x.get('state') == 'in_tail'),
        'views_rode': len(d.get('views_rode') or []), 'pages_rode': len(d.get('pages_rode') or []),
    }
out = []
for ts, j in db.execute("select ts,json from ledger where ts>=? and ts<? and source='gateway' and writer='brain.turn' and json like '%\"commit_to_submit\"%'", (T0, T1)):
    d = json.loads(j)
    if d.get('event') != 'commit_to_submit': continue
    s = d.get('speculation')
    if not isinstance(s, dict): continue
    r = {'ts': ts, 'run_id': d.get('run_id'), 'session': d.get('session_id'), 'outcome': s.get('outcome'),
         'cause': s.get('cause'), 'differs': s.get('differs'), 'block': s.get('block'),
         'recall_reused': s.get('recall_reused'), 'legs': sorted((d.get('legs') or {}).keys()) if isinstance(d.get('legs'), dict) else None}
    r['late'] = late.get(d.get('run_id'))
    out.append(r)
boots = [ts for ts, j in db.execute("select ts,json from ledger where ts>=? and ts<? and source='gateway' and json like '%\"brain_started\"%'", (T0, T1)) if json.loads(j).get('event') == 'brain_started']
json.dump({'rows': out, 'boots': boots}, open(sys.argv[1], 'w'))
print(len(out), len(late), len(boots))
