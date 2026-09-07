#!/usr/bin/env python3
"""task 18 audit (2026-09-07): bracket every vLLM access line in time and
attribute it to the brain's ledger or mark it external.

READ-ONLY. Logs are read from ~/.local/state/hexapod/log; the store is opened
`file:...?mode=ro`.

The engine logs carry NO per-line timestamp on the uvicorn access line
(`INFO:     127.0.0.1:PORT - "POST /v1/chat/completions HTTP/1.1" 200 OK`).
vLLM's own `INFO 09-07 HH:MM:SS [loggers.py:310] Engine 000: ...` heartbeat is
emitted every 10 s whenever the engine is not idle, so each access line is
bracketed between the previous and the next timestamped line in the same file.
That gives a window, not an instant; the window is 10 s wide while the engine
is busy, which is what every access line during speech sits in.

Attribution: the brain's model_gateway ledger rows carry tier/method/ts but no
client port, so the join is by time. A ledger row for the tier is matched to
the first unmatched access line whose bracket contains the row's ts (widened by
the +/-2 s the brief allows). Access lines left over are candidates for
non-brain traffic.
"""
from __future__ import annotations
import json, pathlib, re, sqlite3, sys
from datetime import datetime, timezone

LOGDIR = pathlib.Path.home()/".local/state/hexapod/log"
STORE = pathlib.Path.home()/".local/share/hexapod/hexapod.db"
YEAR = 2026
SLOP = 2.0

TS_RE = re.compile(r"INFO (\d\d)-(\d\d) (\d\d):(\d\d):(\d\d) \[")
ACC_RE = re.compile(r'INFO:\s+(?P<addr>[\d.]+):(?P<port>\d+) - "(?P<method>[A-Z]+) (?P<path>\S+) [^"]*" (?P<code>\d+)')

def dt(mo,dy,h,mi,s):
    return datetime(YEAR,int(mo),int(dy),int(h),int(mi),int(s),tzinfo=timezone.utc)

def bracket(path):
    """[(lineno, addr, port, method, path, code, lo, hi)] for every access line."""
    lines = pathlib.Path(path).read_text(errors="replace").splitlines()
    stamp = [None]*len(lines)
    for i,l in enumerate(lines):
        m = TS_RE.search(l)
        if m: stamp[i] = dt(*m.groups())
    prev=[None]*len(lines); nxt=[None]*len(lines)
    cur=None
    for i in range(len(lines)):
        if stamp[i]: cur=stamp[i]
        prev[i]=cur
    cur=None
    for i in range(len(lines)-1,-1,-1):
        if stamp[i]: cur=stamp[i]
        nxt[i]=cur
    out=[]
    for i,l in enumerate(lines):
        m=ACC_RE.search(l)
        if not m: continue
        out.append(dict(line=i+1, addr=m.group("addr"), port=int(m.group("port")),
                        method=m.group("method"), path=m.group("path"),
                        code=int(m.group("code")), lo=prev[i], hi=nxt[i]))
    return out

def ledger_rows(con, since, until):
    rows=[]
    for ts,j in con.execute("select ts,json from ledger where source='model_gateway' "
                            "and ts>=? and ts<? order by id",(since,until)):
        d=json.loads(j)
        if isinstance(d,str): d=json.loads(d)
        d["_ts"]=datetime.fromisoformat(ts.replace("Z","+00:00"))
        rows.append(d)
    return rows

def attribute(acc, led, tier):
    """Greedy: each ledger row for `tier` claims the earliest unmatched access
    line whose [lo-SLOP, hi+SLOP] window contains its ts."""
    cand=[a for a in acc if a["path"]=="/v1/chat/completions" and a["method"]=="POST"]
    used=set(); pairs=[]; unmatched_led=[]
    for r in led:
        if r.get("tier")!=tier: continue
        t=r["_ts"]
        hit=None
        for k,a in enumerate(cand):
            if k in used: continue
            lo,hi=a["lo"],a["hi"]
            if lo is None or hi is None: continue
            if lo.timestamp()-SLOP <= t.timestamp() <= hi.timestamp()+SLOP:
                hit=k; break
        if hit is None: unmatched_led.append(r)
        else:
            used.add(hit); pairs.append((r,cand[hit]))
    external=[a for k,a in enumerate(cand) if k not in used]
    return pairs, unmatched_led, external

if __name__=="__main__":
    con=sqlite3.connect(f"file:{STORE}?mode=ro",uri=True)
    led=ledger_rows(con,"2026-09-07","2026-09-08")
    for name,tier,port in (("tier-a-vllm","a",8000),("tier-b-vllm","b",8004)):
        acc=[a for a in bracket(LOGDIR/f"{name}.log")
             if a["lo"] and a["lo"]>=datetime(2026,9,7,tzinfo=timezone.utc)]
        pairs,unl,ext=attribute(acc,led,tier)
        nchat=sum(1 for a in acc if a["path"]=="/v1/chat/completions")
        print(f"=== {name} (tier {tier}) 09-07")
        print(f"  access lines today: {len(acc)}  of which POST /v1/chat/completions: {nchat}")
        print(f"  ledger rows tier={tier}: {sum(1 for r in led if r.get('tier')==tier)}")
        print(f"  matched: {len(pairs)}   ledger rows with no access line: {len(unl)}"
              f"   access lines with no ledger row (EXTERNAL candidates): {len(ext)}")
        byp={}
        for a in acc: byp[(a['method'],a['path'])]=byp.get((a['method'],a['path']),0)+1
        print("  paths today:", dict(sorted(byp.items(),key=lambda kv:-kv[1])))
        for a in ext[:60]:
            print(f"    EXT line {a['line']:6d} port {a['port']:<6d} {a['code']} "
                  f"{a['lo']:%H:%M:%S}..{a['hi']:%H:%M:%S}Z")
        if len(ext)>60: print(f"    ... {len(ext)-60} more")
        print()
