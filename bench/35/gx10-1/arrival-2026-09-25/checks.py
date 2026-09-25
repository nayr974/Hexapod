import sqlite3, os, json, statistics as st
from datetime import datetime, timezone
from collections import Counter, defaultdict
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
def ep(s): return datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
def iso(t): return datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]+"Z"
rows=json.load(open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/final_rows.json"))

print("=== REFERENCE ROW (2026-09-25 16:39:58.426Z) ===")
for r in rows:
    if abs(r['t_mint']-ep("2026-09-25T16:39:58.426Z"))<0.01:
        print(" wake_id",r['wake_id'],"mint",iso(r['t_mint']),"away_s",r['away_s'])
        print(" opener",r.get('opener'),iso(r['t_open']),"A=%.3f"%(r['t_mint']-r['t_open']),"same_epoch",r.get('same_epoch'))
        print(" delivered",iso(r['t_del']),"B=%.3f"%(r['t_del']-r['t_mint']),"spoke",r['spoke'],"admission",r['admission'],"run",r['run'])
        print(" attach",iso(r['t_attach']),"clause",iso(r['t_clause']),"audio",iso(r['t_audio']),"heard",iso(r['t_heard']))
        print(" C=%.3f  D=%.3f  E2E(enter->heard)=%.3f"%(r['t_audio']-r['t_del'], r['fa_heard_ms']/1000, r['t_heard']-r['t_open']))

print()
print("=== LEG B uniformity, spoke=1 (n=72) vs uniform[0,10] ===")
B=sorted(r['t_del']-r['t_mint'] for r in rows if r.get('spoke')==1)
h=[0]*10
for v in B:
    i=min(9,int(v))
    h[i]+=1
print(" decile counts 0-1..9-10:",h," expected 7.2 each")
# KS
n=len(B); dmax=0
for i,v in enumerate(B):
    F=min(1.0,max(0.0,v/10.0))
    dmax=max(dmax, abs((i+1)/n-F), abs(F-i/n))
print(" KS D=%.4f, 5%% crit=%.4f -> %s"%(dmax, 1.36/n**0.5, "reject" if dmax>1.36/n**0.5 else "not rejected"))
print(" mean=%.3f (uniform 5.0), sd=%.3f (uniform 2.887)"%(st.mean(B), st.pstdev(B)))
print(" min=%.3f max=%.3f"%(B[0],B[-1]))

print()
print("=== the six STALE deliveries (spoke=0): what was in the gap ===")
starts=[(r[0],ep(r[1])) for r in c.execute("SELECT id,ts FROM ledger WHERE source='gateway' AND json_extract(json,'$.event')='brain_started' ORDER BY id")]
for r in rows:
    if 't_del' in r and r.get('spoke')!=1:
        g=[s for s in starts if r['t_mint']<s[1]<=r['t_del']]
        print("  wake %d %s gap=%.1fs why=%r brain_started_in_gap=%d"%(r['wake_id'],r['day'],r['t_del']-r['t_mint'],r['why'],len(g)))

print()
print("=== wakes with NO wake_delivered ===")
for r in rows:
    if 't_del' not in r: print("  wake %d %s mint=%s"%(r['wake_id'],r['day'],iso(r['t_mint'])))
print("=== deliveries spoke=1 with NO turn_marks ===")
for r in rows:
    if r.get('spoke')==1 and 't_attach' not in r:
        print("  wake %d %s run=%s"%(r['wake_id'],r['day'],r['run']))
        for x in c.execute("SELECT state, ttft_ms, total_ms, error FROM runs WHERE run_id=? ORDER BY id",(r['run'],)):
            print("     runs:",x)
print("=== wakes with NO opener (leg A undefined) ===")
for r in rows:
    if 't_open' not in r: print("  wake %d %s anchor=%r mint=%s"%(r['wake_id'],r['day'],r.get('anchor'),iso(r['t_mint'])))
print()
print("=== first_heard availability by day (of runs with turn_marks) ===")
d=defaultdict(lambda:[0,0])
for r in rows:
    if 't_attach' in r:
        d[r['day']][1]+=1
        if 't_heard' in r: d[r['day']][0]+=1
for k in sorted(d): print("  ",k,"%d/%d"%tuple(d[k]))
