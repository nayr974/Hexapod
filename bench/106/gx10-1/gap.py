import sqlite3, bisect
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
def T(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except (ValueError,TypeError): pass
W=[]
for s,c in db.execute("""select json_extract(json,'$.started_at'),json_extract(json,'$.call_ms')
  from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event'
  and ts>='2026-09-20T21:44:45'"""):
    t=T(s)
    if t and c: W.append((t,t+c/1000.0))
W.sort(); S=[w[0] for w in W]
print("turns (since the abort shipped) whose PENDING landed inside an event describe:")
print(f"{'PENDING ts':28} {'ttft':>6} {'describe started BEFORE pending (s)':>36} {'remaining (s)':>14}")
n=0
for ts,ttft in db.execute("""select p.ts,s.ttft_ms from runs p
   join runs s on s.run_id=p.run_id and s.state='STREAMING'
   where p.session_id='reachy' and p.state='PENDING' and p.ts>='2026-09-20T21:44:45' order by p.ts"""):
    t=T(ts); i=bisect.bisect_right(S,t)-1
    while i>=0 and S[i]>t-30:
        if W[i][1]>=t:
            n+=1
            print(f"{ts:28} {ttft:6d} {t-W[i][0]:36.2f} {W[i][1]-t:14.2f}")
            break
        i-=1
print(f"  n = {n}")
