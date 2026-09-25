#!/usr/bin/env python3
"""106 B.1: OFFLINE REPLAY of candidate pre-filters against the day's real
triggers. Scratch script, not a repo file. READ ONLY, no text selected."""
import sqlite3, json, bisect, statistics as st
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB, uri=True)
T0,T1="2026-09-24T08:25:33","2026-09-25T06:06:00"
def T(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except (ValueError,TypeError): pass
    return None
def pct(xs,p):
    xs=sorted(xs)
    if not xs: return None
    k=(len(xs)-1)*p/100.0; f=int(k)
    return xs[f] if f+1>=len(xs) else xs[f]+(xs[f+1]-xs[f])*(k-f)

# ---- the day's describes, per minute bucket (full population) --------
KEYS=["described","events","emitted","filtered_non_event"]
sel=",".join(f"json_extract(json,'$.stage_counters.sev.{k}')" for k in KEYS)
rows=[dict(zip(["ts"]+KEYS,r)) for r in db.execute(
 f"""select ts,{sel} from ledger where writer='perception.tick'
   and json_extract(json,'$.event')='tick_summary' and ts>=? and ts<? order by ts""",(T0,T1))]
BUCK=[]
for a,b in zip(rows,rows[1:]):
    if b["described"]<a["described"]: continue
    BUCK.append(dict(t0=T(a["ts"]),t1=T(b["ts"]),
                     described=b["described"]-a["described"],
                     events=b["events"]-a["events"],
                     emitted=b["emitted"]-a["emitted"]))
NDESC=sum(x["described"] for x in BUCK); NEV=sum(x["events"] for x in BUCK)
print(f"replay population: {len(BUCK)} one-minute buckets, {NDESC} describes, {NEV} events")

# ---- the day's EVENTS, exact times -----------------------------------
EV=[]
for ts,st_,cm,mot,nov,vl,emi,sal,conf,frm in db.execute(
 """select ts,json_extract(json,'$.started_at'),json_extract(json,'$.call_ms'),
     json_extract(json,'$.motion'),json_extract(json,'$.novelty'),json_extract(json,'$.vl_score'),
     json_extract(json,'$.emitted'),json_extract(json,'$.salience'),json_extract(json,'$.confirmed'),
     json_extract(json,'$.interval.fired_at')
     from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event'
     and ts>=? and ts<? order by ts""",(T0,T1)):
    EV.append(dict(ts=ts,t=T(ts),fire=T(frm) if frm else T(st_),start=T(st_),call_ms=cm,
                   motion=mot,novelty=nov,vl=vl,emitted=emi,sal=sal,conf=conf))
print(f"sev_event rows in window: {len(EV)}  (counter said {NEV}); emitted={sum(1 for e in EV if e['emitted'])}")

# ---- external signals ------------------------------------------------
OBJ=[T(r[0]) for r in db.execute(
 "select ts from ledger where writer='perception.objects' and ts>=? and ts<? order by ts",(T0,T1))]
PRES=[(T(r[0]),r[1]) for r in db.execute(
 """select ts,json_extract(json,'$.event') from ledger where writer='perception.room'
    and json_extract(json,'$.event') in ('person.enter','person.reappear','person.leave')
    and ts>=? and ts<? order by ts""",(T0,T1))]
GIST=[T(r[0]) for r in db.execute(
 """select ts from ledger where writer='perception.gist' and json_extract(json,'$.event')='gist_call'
    and ts>=? and ts<? order by ts""",(T0,T1))]
print(f"signals: objects rows {len(OBJ)}, person enter/leave/reappear {len(PRES)}, gist calls {len(GIST)}")

def in_any_minute(times):
    s=set()
    for t in times: s.add(int(t//60))
    return s
OBJ_M=in_any_minute(OBJ)
# presence intervals from the person rows (enter/reappear -> present, leave -> maybe absent)
present=set()
timeline=[]
cur=0
for t,e in PRES:
    if e in ("person.enter","person.reappear"): cur+=1
    else: cur=max(0,cur-1)
    timeline.append((t,cur))
def present_at(t):
    i=bisect.bisect_right([x[0] for x in timeline],t)-1
    return timeline[i][1]>0 if i>=0 else None

print("\n=== REPLAY TABLE: saving and misses per lever (epoch 09-24T08:25:33Z .. 09-25T06:06Z) ===")
print(f"{'lever':44s} {'kept':>7} {'declined':>9} {'save%':>7} {'events kept':>12} {'MISSED':>7} {'miss%':>7} {'emitted missed':>15}")
def report(name, keep_bucket=None, keep_event=None, kept_desc=None, missed_ev=None, note=""):
    if kept_desc is None:
        kept_desc=sum(b["described"] for b in BUCK if keep_bucket(b))
    if missed_ev is None:
        missed_ev=[e for e in EV if not keep_event(e)]
    dec=NDESC-kept_desc
    kept_ev=len(EV)-len(missed_ev)
    em=sum(1 for e in missed_ev if e["emitted"])
    print(f"{name:44s} {kept_desc:7d} {dec:9d} {100*dec/NDESC:6.1f}% {kept_ev:12d} {len(missed_ev):7d} "
          f"{100*len(missed_ev)/len(EV):6.1f}% {em:15d}  {note}")
    return missed_ev

# L1: roster changed in this minute or the previous
def l1b(b): return int(b["t0"]//60) in OBJ_M or int(b["t0"]//60)-1 in OBJ_M
def l1e(e): return int(e["fire"]//60) in OBJ_M or int(e["fire"]//60)-1 in OBJ_M
report("L1 roster changed (this or prev minute)", l1b, l1e)
def l2b(b): return int(b["t0"]//60) in OBJ_M
def l2e(e): return int(e["fire"]//60) in OBJ_M
report("L2 roster changed (this minute only)", l2b, l2e)
# L3: a person is present
def l3b(b): return present_at(b["t0"]) is not False
def l3e(e): return present_at(e["fire"]) is not False
report("L3 a person is present (room_now proxy)", l3b, l3e)
# L4: gist cadence -- at most one describe per 60 s
report("L4 gist cadence: <=1 describe / 60 s",
       kept_desc=sum(min(1,b["described"]) for b in BUCK),
       missed_ev=None, keep_event=lambda e: True, note="(miss below: cadence replay)")
# cadence levers replayed on the EVENT timeline (generous = LOWER bound on misses)
print("\n--- cadence levers, replayed on the event timeline (every kept slot spent on an event: LOWER bound on misses) ---")
print(f"{'lever':44s} {'max/min':>8} {'kept':>7} {'save%':>7} {'events kept':>12} {'MISSED':>7} {'miss%':>7} {'emitted missed':>15}")
for label,X in [("L5 cooldown 6 -> 10 s",10.0),("L5 cooldown 6 -> 15 s",15.0),
                ("L5 cooldown 6 -> 25 s",25.0),("L4 gist cadence 60 s",60.0)]:
    last=-1e18; kept=[]; miss=[]
    for e in sorted(EV,key=lambda z:z["fire"]):
        if e["fire"]-last>=X: kept.append(e); last=e["fire"]
        else: miss.append(e)
    kd=sum(min(int(60//X)+ (1 if 60%X else 0), b["described"]) for b in BUCK)
    kd=sum(min(max(1,int(60//X)), b["described"]) for b in BUCK)
    em=sum(1 for e in miss if e["emitted"])
    print(f"{label:44s} {max(1,int(60//X)):8d} {kd:7d} {100*(NDESC-kd)/NDESC:6.1f}% {len(kept):12d} {len(miss):7d} "
          f"{100*len(miss)/len(EV):6.1f}% {em:15d}")

# L6: motion threshold -- misses only, saving UNKNOWABLE
print("\n--- L6 frame-diff (motion) threshold: MISSES computable on the event rows, SAVING NOT ---")
mot=[e["motion"] for e in EV if e["motion"] is not None]
print(f"  clip motion on the day's events: n={len(mot)} min={min(mot)} p10={pct(mot,10):.1f} p25={pct(mot,25):.1f} "
      f"p50={pct(mot,50):.1f} p90={pct(mot,90):.1f} max={max(mot):.1f}")
print(f"{'threshold (clip motion)':44s} {'events kept':>12} {'MISSED':>7} {'miss%':>7} {'emitted missed':>15} {'saving':>10}")
for th in (8.0,10.0,12.0,15.0,20.0,30.0):
    miss=[e for e in EV if e["motion"] is not None and e["motion"]<th]
    em=sum(1 for e in miss if e["emitted"])
    print(f"  motion >= {th:<33.1f} {len(EV)-len(miss):12d} {len(miss):7d} {100*len(miss)/len(EV):6.1f}% {em:15d} {'UNKNOWN':>10}")
