import sqlite3, collections
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
def T(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except (ValueError,TypeError): pass
rows=[(r[0],r[1]) for r in db.execute(
 """select ts,json_extract(json,'$.stage_counters.sev.described') from ledger
  where writer='perception.tick' and json_extract(json,'$.event')='tick_summary'
  and ts>='2026-09-24T08:25:33' and ts<'2026-09-25T06:06:00' order by ts""")]
B=[]
for a,b in zip(rows,rows[1:]):
    if b[1]<a[1]: continue
    B.append((a[0],b[1]-a[1]))
EMPTY=[x for x in B if x[0]<"2026-09-24T15:36:27"]
OCC=[x for x in B if x[0]>="2026-09-24T15:36:27"]
def summ(lab,X):
    n=len(X); d=sum(x[1] for x in X)
    z=sum(1 for x in X if x[1]==0)
    print(f"  {lab:34s} minutes={n:5d} describes={d:5d} mean={d/max(1,n):5.2f}/min  minutes at 0 = {z} ({100*z/max(1,n):.0f}%)  max={max(x[1] for x in X)}/min")
print("=== the two regimes, epoch 09-24T08:25:33Z .. 09-25T06:06Z ===")
summ("room EMPTY (no person row yet)",EMPTY)
summ("room OCCUPIED (from 15:36:27Z)",OCC)
summ("whole epoch",B)
h=collections.Counter()
for ts,n in B: h[n]+=1
print("  describes-per-minute histogram:", sorted(h.items())[:13])
