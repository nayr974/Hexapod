import sqlite3, os, json
from datetime import datetime, timezone
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
def ep(s): return datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
def iso(t): return datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]+"Z"
print("=== scheduler row keys (control: no 'event' key) ===")
print(c.execute("""SELECT (SELECT GROUP_CONCAT(key,' ') FROM json_each(l.json)) FROM ledger l
 WHERE source='scheduler' ORDER BY id DESC LIMIT 1""").fetchone())
print("distinct scheduler jobs:", [r[0] for r in c.execute("SELECT DISTINCT json_extract(json,'$.job') FROM ledger WHERE source='scheduler'")][:20])
rows=json.load(open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/final_rows.json"))
print()
print("=== mind_presence scheduler rows inside each stale gap ===")
for r in rows:
    if 't_del' in r and r.get('spoke')!=1:
        n=c.execute("""SELECT COUNT(*), GROUP_CONCAT(DISTINCT json_extract(json,'$.status')) FROM ledger
         WHERE source='scheduler' AND json_extract(json,'$.job')='mind_presence'
         AND ts>? AND ts<?""",(iso(r['t_mint']),iso(r['t_del']))).fetchone()
        tot=c.execute("""SELECT COUNT(*) FROM ledger WHERE source='scheduler' AND ts>? AND ts<?""",
         (iso(r['t_mint']),iso(r['t_del']))).fetchone()[0]
        print("  wake %d %s gap=%.1fs mind_presence rows=%s statuses=%s all_scheduler_rows=%d"%(r['wake_id'],r['day'],r['t_del']-r['t_mint'],n[0],n[1],tot))
print()
print("=== leg C1 (delivered->attach) tail: the worst 6 ===")
C=[r for r in rows if 't_attach' in r]
C.sort(key=lambda r:-(r['t_attach']-r['t_del']))
for r in C[:6]:
    print("  wake %d %s C1=%.2f C=%.2f run=%s"%(r['wake_id'],r['day'],r['t_attach']-r['t_del'],r['t_audio']-r['t_del'],r['run']))
    for x in c.execute("SELECT state, ttft_ms, total_ms, prompt_tokens, cached_tokens, completion_tokens FROM runs WHERE run_id=? ORDER BY id",(r['run'],)):
        print("     runs:",x)
print()
print("=== how many arrivals produced NO sound at all ===")
tot=len(rows)
nosound=[r for r in rows if 't_audio' not in r]
print("  %d of %d arrival wakes produced no first_audio stamp"%(len(nosound),tot))
for r in nosound: print("    wake %d %s spoke=%s why=%r run=%s"%(r['wake_id'],r['day'],r.get('spoke'),r.get('why'),r.get('run')))
