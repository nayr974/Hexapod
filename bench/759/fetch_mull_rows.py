# ruff: noqa
"""BRIEF 759: read-only rows off gx10-1, run there as `ssh ryan@192.168.88.1 python3 - [lo] < this`."""
import json
import sqlite3
import sys

c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
now=c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
mx=c.execute("select max(id) from ledger").fetchone()[0]
lo=c.execute("select min(id) from ledger where id>? and ts>=strftime('%Y-%m-%dT%H:%M:%f','now','-20 hours')",(mx-800000,)).fetchone()[0]
req=[];gw=[]
for i,ts,j in c.execute("select id,ts,json from ledger where id>=? and writer='brain.turn' and source='gateway' and json like '%turn_request%' and json like '%reachy-iv%'",(lo,)):
    d=json.loads(j)
    if d.get("event")!="turn_request" or d.get("session_id")!="reachy-iv": continue
    req.append({"id":i,"ts":ts,"run":d["run_id"],"ix":d.get("request_index"),"dchars":d.get("directive_chars"),"dsha":d.get("directive_sha"),"msgs":d["messages"],"hist":d.get("history_row_ids") or [],"fold":d.get("fold"),"room":d.get("room_block"),"tools_sha":d.get("tools_sha")})
for i,ts,j in c.execute("select id,ts,json from ledger where id>=? and writer='model_gateway' and json like '%reachy-iv%'",(lo,)):
    d=json.loads(j)
    if isinstance(d,str): d=json.loads(d)
    t=d.get("tags") or {}
    if t.get("session")!="reachy-iv" or t.get("consumer")!="turn": continue
    gw.append({"id":i,"ts":ts,"run":t.get("run_id"),"p":d.get("prompt_tokens"),"c":d.get("cached_tokens"),"err":d.get("error")})
ids=sorted({h for r in req for h in r["hist"]})
runs=sorted({r["run"] for r in req})
rows={}
for k in range(0,len(ids),500):
    ch=ids[k:k+500]
    for r in c.execute("select id,role,text,run_id,source,speaker from turns where id in (%s)"%",".join("?"*len(ch)),ch):
        rows[r[0]]={"role":r[1],"text":r[2],"run":r[3],"source":r[4],"speaker":r[5]}
own={}
for k in range(0,len(runs),500):
    ch=runs[k:k+500]
    for r in c.execute("select id,role,text,run_id from turns where session_id='reachy-iv' and run_id in (%s)"%",".join("?"*len(ch)),ch):
        own.setdefault(r[3],[]).append({"id":r[0],"role":r[1],"text":r[2]})
json.dump({"now":now,"lo":lo,"req":req,"gw":gw,"rows":rows,"own":own},sys.stdout)
