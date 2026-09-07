#!/usr/bin/env python3
"""Attribute every Tier A / Tier B access line to the brain or to a test, using
the brain's OWN timestamped httpx log line rather than the ledger.

READ-ONLY.  brain.log carries, for every request the brain makes,
    2026-09-07 03:32:27,624 INFO  httpx: HTTP Request: POST http://127.0.0.1:8004/v1/chat/completions "HTTP/1.1 200 OK"
which is a millisecond-stamped, per-request record of the brain's engine
traffic -- strictly better than the model_gateway ledger, which has no row for
/tokenize and no client identity.  The engine access line still has no
timestamp of its own, so it keeps its 10 s heartbeat bracket; a brain httpx
line claims an access line when its stamp falls in that bracket widened by
+/-SLOP.  Access lines nothing claims are EXTERNAL (a test, a curl, an agent).
"""
from __future__ import annotations
import bisect, json, pathlib, re, sys
from datetime import datetime, timezone, timedelta

REPO=pathlib.Path(__file__).resolve().parents[3]
LOGDIR=pathlib.Path.home()/".local/state/hexapod/log"
D0=datetime(2026,9,7,tzinfo=timezone.utc); D1=datetime(2026,9,8,tzinfo=timezone.utc)
SLOP=2.0
TS_RE=re.compile(r"INFO (\d\d)-(\d\d) (\d\d):(\d\d):(\d\d) \[")
ACC_RE=re.compile(r'INFO:\s+([\d.]+):(\d+) - "([A-Z]+) (\S+) [^"]*" (\d+)')
HX_RE=re.compile(r"^(2026-\d\d-\d\d [\d:,]+) INFO\s+httpx: HTTP Request: "
                 r"([A-Z]+) http://([\d.]+):(\d+)(\S*)")

def access(path):
    lines=pathlib.Path(path).read_text(errors="replace").splitlines()
    st=[None]*len(lines)
    for i,l in enumerate(lines):
        m=TS_RE.search(l)
        if m: st[i]=datetime(2026,*(int(x) for x in m.groups()),tzinfo=timezone.utc)
    prev=[None]*len(lines);nxt=[None]*len(lines);c=None
    for i in range(len(lines)):
        if st[i]: c=st[i]
        prev[i]=c
    c=None
    for i in range(len(lines)-1,-1,-1):
        if st[i]: c=st[i]
        nxt[i]=c
    out=[]
    for i,l in enumerate(lines):
        a=ACC_RE.search(l)
        if not a or prev[i] is None or nxt[i] is None: continue
        if not (D0<=prev[i]<D1): continue
        out.append(dict(line=i+1,port=int(a.group(2)),method=a.group(3),
                        path=a.group(4),code=int(a.group(5)),lo=prev[i],hi=nxt[i]))
    return out

hx=[]
for l in (LOGDIR/"brain.log").read_text(errors="replace").splitlines():
    m=HX_RE.match(l)
    if not m: continue
    t=datetime.strptime(m.group(1),"%Y-%m-%d %H:%M:%S,%f").replace(tzinfo=timezone.utc)
    if not (D0<=t<D1): continue
    hx.append((t,m.group(2),int(m.group(4)),m.group(5)))

def attribute(acc, port, path, method="POST"):
    a=sorted([x for x in acc if x["method"]==method and x["path"]==path],
             key=lambda x:(x["hi"],x["lo"]))
    pts=sorted(t for t,mm,p,pa in hx if p==port and pa==path and mm==method)
    used=[False]*len(pts); ext=[]
    for x in a:
        L=x["lo"].timestamp()-SLOP; H=x["hi"].timestamp()+SLOP
        i=bisect.bisect_left(pts,datetime.fromtimestamp(L,timezone.utc)); hit=None
        while i<len(pts) and pts[i].timestamp()<=H:
            if not used[i]: hit=i; break
            i+=1
        if hit is None: ext.append(x)
        else: used[hit]=True
    return a, ext, [p for k,p in enumerate(pts) if not used[k]]

ACC={"a":access(LOGDIR/"tier-a-vllm.log"),"b":access(LOGDIR/"tier-b-vllm.log")}
out=[];W=out.append
W("# Tier A / Tier B access lines attributed against the brain's own httpx log")
W(f"# generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}; SLOP={SLOP}s")
W("")
RES={}
for tier,port,paths in (("a",8000,["/v1/chat/completions","/tokenize"]),
                        ("b",8004,["/v1/chat/completions"])):
    for path in paths:
        a,ext,orph=attribute(ACC[tier],port,path)
        RES[(tier,path)]=(a,ext,orph)
        W(f"tier {tier} {path}: engine access lines {len(a)}, brain httpx lines "
          f"{sum(1 for t,m,p,pa in hx if p==port and pa==path)}, "
          f"EXTERNAL {len(ext)}, brain lines with no access line {len(orph)}")
W("")
W("## EXTERNAL Tier A POST /v1/chat/completions (grouped into bursts, gap > 60 s)")
def bursts(ext):
    out=[];cur=[]
    for x in sorted(ext,key=lambda x:x["lo"]):
        if cur and (x["lo"]-cur[-1]["lo"]).total_seconds()>60: out.append(cur);cur=[]
        cur.append(x)
    if cur: out.append(cur)
    return out
LIVE=[]
for p in sorted((REPO/"bench/08/live").glob("20260907T*")):
    n=p.name
    LIVE.append((datetime(int(n[0:4]),int(n[4:6]),int(n[6:8]),int(n[9:11]),int(n[11:13]),
                          int(n[13:15]),tzinfo=timezone.utc),
                 "test_live_smoke" if [f.name for f in p.iterdir()]==["gateway-live.txt"]
                 else "tests/rules/test_context.py::test_live_*"))
def near(t0,t1):
    return [f"{t:%H:%M:%S}Z {k}" for t,k in LIVE if t0-timedelta(seconds=90)<=t<=t1+timedelta(seconds=90)]
for what,(tier,path) in (("Tier A chat",("a","/v1/chat/completions")),
                         ("Tier A tokenize",("a","/tokenize")),
                         ("Tier B chat",("b","/v1/chat/completions"))):
    a,ext,orph=RES[(tier,path)]
    W("");W(f"### EXTERNAL {what}: {len(ext)} lines in {len(bursts(ext))} bursts")
    for bl in bursts(ext):
        W(f"   {bl[0]['lo']:%H:%M:%S}..{bl[-1]['hi']:%H:%M:%S}Z  n={len(bl)}  "
          f"ports {[x['port'] for x in bl][:8]}{'...' if len(bl)>8 else ''}")
        for s in near(bl[0]['lo'],bl[-1]['hi']): W(f"        <- {s}")
        if not near(bl[0]['lo'],bl[-1]['hi']): W("        <- NO bench/08/live run within 90 s: unattributed")
json.dump({f"{t}|{p}":[[x["lo"].isoformat(),x["hi"].isoformat(),x["port"]] for x in e]
           for (t,p),(a,e,o) in RES.items()},
          open(REPO/"bench/18/audit/62-external-hits.json","w"),indent=1)
pathlib.Path(REPO/"bench/18/audit/61-httpx-attribution.txt").write_text("\n".join(out))
print("\n".join(out))
