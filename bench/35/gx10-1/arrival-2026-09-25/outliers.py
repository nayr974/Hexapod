import sqlite3, os, json
from datetime import datetime, timezone
from collections import defaultdict
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
def ep(s): return datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
def iso(t): return datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]+"Z"
rows=json.load(open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/openers.json"))
starts=[ep(r[0]) for r in c.execute("SELECT ts FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='tick_started' ORDER BY id")]
out=[r for r in rows if r.get('t_open') and r['t_mint']-r['t_open']>10]
for r in out:
    n=sum(1 for s in starts if r['t_open']<s<=r['t_mint'])
    # count person rows for that pid between
    seq=c.execute("""SELECT COUNT(*), SUM(json_extract(json,'$.event')='person.enter')
      FROM ledger WHERE source='perception' AND id>? AND id<=?
      AND json_extract(json,'$.event') IN ('person.enter','person.reappear','person.leave','person.identity_resolved')""",
      (r['open_id'], r['anchor_id'])).fetchone()
    print(f"wake {r['wake_id']} {r['day']} leg1={r['t_mint']-r['t_open']:.1f}s open_id={r['open_id']} anchor_id={r['anchor_id']} tick_started_between={n} person_rows_between={seq[0]} open={iso(r['t_open'])}")
print()
print("tick_started count:",len(starts))
