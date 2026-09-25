import sqlite3, os, json
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
rows=json.load(open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/final_rows.json"))
print("BATCH size in presence.py:", end=" ")
os_=open("/home/ryan/Repos/Hexapod/brain/src/brain/mind_loop/presence.py").read()
import re
print([l for l in os_.splitlines() if l.startswith("BATCH")])
print()
print("=== perception rows between the wake row and its delivery row ===")
print("  (the consumer advances at most BATCH rows per %d s tick)"%10)
for r in sorted(rows,key=lambda r: -(r.get('t_del',0)-r['t_mint']) if 't_del' in r else 0)[:12]:
    if 't_del' not in r: continue
    did=c.execute("""SELECT id FROM ledger WHERE source='perception'
      AND json_extract(json,'$.event')='wake_delivered' AND json_extract(json,'$.wake_id')=?""",(r['wake_id'],)).fetchone()[0]
    n=c.execute("SELECT COUNT(*) FROM ledger WHERE source='perception' AND id>? AND id<?",(r['wake_id'],did)).fetchone()[0]
    gap=r['t_del']-r['t_mint']
    print("  wake %-7d %s gap=%7.1fs  perception rows in between=%5d  ticks available=%5.0f  rows/tick needed=%6.1f  spoke=%s"%(
        r['wake_id'],r['day'],gap,n,gap/10,n/max(gap/10,1e-9),r.get('spoke')))
