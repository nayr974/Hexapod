import sqlite3, os, json
from datetime import datetime, timezone
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
def iso(t): return datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]+"Z"
rows=json.load(open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/final_rows.json"))
for r in rows:
    if 't_del' in r and r.get('spoke')!=1:
        a,b=iso(r['t_mint']),iso(r['t_del'])
        pose=c.execute("SELECT COUNT(*) FROM ledger WHERE source='gateway' AND json_extract(json,'$.event')='body.pose' AND ts>? AND ts<?",(a,b)).fetchone()[0]
        anyg=c.execute("SELECT COUNT(*) FROM ledger WHERE source='gateway' AND ts>? AND ts<?",(a,b)).fetchone()[0]
        rest=c.execute("SELECT COUNT(*) FROM ledger WHERE source='gateway' AND json_extract(json,'$.event')='body.rest' AND ts>? AND ts<?",(a,b)).fetchone()[0]
        print("  wake %d %s gap=%6.1fs  gateway rows=%5d (body.pose %d, body.rest %d)"%(r['wake_id'],r['day'],r['t_del']-r['t_mint'],anyg,pose,rest))
