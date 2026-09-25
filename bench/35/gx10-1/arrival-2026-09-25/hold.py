import sqlite3, os, json
from datetime import datetime, timezone
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
def ep(s): return datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
def iso(t): return datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]+"Z"
print("scheduler rows for job='mind_presence', all time:",
  c.execute("SELECT COUNT(*) FROM ledger WHERE source='scheduler' AND json_extract(json,'$.job')='mind_presence'").fetchone()[0])
print("distinct scheduler jobs, all time:", [r[0] for r in c.execute("SELECT DISTINCT json_extract(json,'$.job') FROM ledger WHERE source='scheduler' ORDER BY 1")])
rows=json.load(open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/final_rows.json"))
print()
print("=== what the robot was doing inside each stale gap (session reachy) ===")
for r in rows:
    if 't_del' in r and r.get('spoke')!=1:
        a,b=iso(r['t_mint']),iso(r['t_del'])
        runs=c.execute("SELECT COUNT(DISTINCT run_id) FROM runs WHERE session_id='reachy' AND ts>? AND ts<?",(a,b)).fetchone()[0]
        tm=c.execute("""SELECT COUNT(*) FROM ledger WHERE source='gateway'
          AND json_extract(json,'$.event')='turn_marks' AND json_extract(json,'$.session_id')='reachy'
          AND ts>? AND ts<?""",(a,b)).fetchone()[0]
        wd=c.execute("""SELECT COUNT(*) FROM ledger WHERE source='perception'
          AND json_extract(json,'$.event')='wake_delivered' AND ts>? AND ts<?""",(a,b)).fetchone()[0]
        tk=c.execute("""SELECT COUNT(*) FROM ledger WHERE source='perception'
          AND json_extract(json,'$.event')='tick_summary' AND ts>? AND ts<?""",(a,b)).fetchone()[0]
        print("  wake %d %s gap=%.1fs  reachy runs in gap=%d  turn_marks=%d  wake_delivered=%d  perception ticks=%d"%(
            r['wake_id'],r['day'],r['t_del']-r['t_mint'],runs,tm,wd,tk))
