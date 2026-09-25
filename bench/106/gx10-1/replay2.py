#!/usr/bin/env python3
"""106 B.1 lever L3': extend the presence gate to the MOTION path. Exact replay."""
import sqlite3, bisect, collections
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
def T(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except (ValueError,TypeError): pass
def run(T0,T1,label):
    # presence timeline by KEY SET
    ev=list(db.execute("""select ts,json_extract(json,'$.event'),json_extract(json,'$.key')
      from ledger where writer='perception.room'
      and json_extract(json,'$.event') in ('person.enter','person.leave','person.reappear')
      and ts>=? and ts<? order by ts""",(T0,T1)))
    present=set(); tl=[]
    for ts,e,k in ev:
        if e in ("person.enter","person.reappear"): present.add(k)
        else: present.discard(k)
        tl.append((T(ts),len(present)))
    TLT=[x[0] for x in tl]
    def n_present(t):
        i=bisect.bisect_right(TLT,t)-1
        return tl[i][1] if i>=0 else 0     # before the first row in the window: 0 seen
    # per-minute describes
    K=["described","events","emitted"]
    sel=",".join(f"json_extract(json,'$.stage_counters.sev.{k}')" for k in K)
    rows=[dict(zip(["ts"]+K,r)) for r in db.execute(
      f"""select ts,{sel} from ledger where writer='perception.tick'
      and json_extract(json,'$.event')='tick_summary' and ts>=? and ts<? order by ts""",(T0,T1))]
    B=[]
    for a,b in zip(rows,rows[1:]):
        if a["described"] is None or b["described"] is None or b["described"]<a["described"]: continue
        B.append((T(a["ts"]),b["described"]-a["described"],b["events"]-a["events"]))
    ND=sum(x[1] for x in B); NE=sum(x[2] for x in B)
    # events, exact times
    EVR=[(T(r[0]), r[1]) for r in db.execute(
      """select ts, json_extract(json,'$.emitted') from ledger where writer='perception.sev'
       and json_extract(json,'$.event')='sev_event' and ts>=? and ts<? order by ts""",(T0,T1))]
    dec=sum(n for t,n,_ in B if n_present(t)==0)
    miss=[e for e in EVR if n_present(e[0])==0]
    em=sum(1 for e in miss if e[1])
    print(f"{label:26s} describes {ND:5d}  declined {dec:5d} ({100*dec/max(1,ND):5.1f}%)  events {len(EVR):5d}  MISSED {len(miss):4d} ({100*len(miss)/max(1,len(EVR)):5.1f}%)  emitted missed {em:4d}")
    return ND,dec,len(EVR),len(miss),em
print("=== L3' presence gate on the MOTION path (presence = room's own person.enter/leave set) ===")
tot=[0]*5
for d0,d1,lab in [("2026-09-24T08:25:33","2026-09-25T06:06:00","EPOCH 09-24 08:25->now"),
                  ("2026-09-19T00:00:00","2026-09-20T00:00:00","09-19"),
                  ("2026-09-20T00:00:00","2026-09-21T00:00:00","09-20"),
                  ("2026-09-21T00:00:00","2026-09-22T00:00:00","09-21"),
                  ("2026-09-22T00:00:00","2026-09-23T00:00:00","09-22"),
                  ("2026-09-23T00:00:00","2026-09-24T00:00:00","09-23"),
                  ("2026-09-24T00:00:00","2026-09-25T00:00:00","09-24"),
                  ("2026-09-25T00:00:00","2026-09-25T06:06:00","09-25 to 06:06")]:
    run(d0,d1,lab)
print("\n=== the arrival lag: events that land BEFORE the room's first person row of an episode ===")
T0,T1="2026-09-19T00:00:00","2026-09-25T06:06:00"
ev=list(db.execute("""select ts,json_extract(json,'$.event'),json_extract(json,'$.key')
  from ledger where writer='perception.room'
  and json_extract(json,'$.event') in ('person.enter','person.leave','person.reappear')
  and ts>=? and ts<? order by ts""",(T0,T1)))
present=set(); episodes=[]; start=None
for ts,e,k in ev:
    was=len(present)
    if e in ("person.enter","person.reappear"): present.add(k)
    else: present.discard(k)
    if was==0 and len(present)>0: start=T(ts)
    if was>0 and len(present)==0 and start is not None:
        episodes.append((start,T(ts))); start=None
if start is not None: episodes.append((start,T(T1+"Z")))
print(f"  presence episodes: {len(episodes)}")
EVR=[(T(r[0]),r[1]) for r in db.execute(
  """select ts,json_extract(json,'$.emitted') from ledger where writer='perception.sev'
   and json_extract(json,'$.event')='sev_event' and ts>=? and ts<? order by ts""",(T0,T1))]
# events in the 30 s BEFORE each episode start = what a presence gate on motion would lose at arrival
lost=0; lostem=0
for s,e in episodes:
    for t,emi in EVR:
        if s-30<=t<s:
            lost+=1; lostem+= 1 if emi else 0
print(f"  events in the 30 s before an episode's first person row: {lost} (emitted {lostem}) of {len(EVR)} events")
