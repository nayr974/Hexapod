# ruff: noqa
"""BRIEF 759: read-only rows off gx10-1, run there as `ssh ryan@192.168.88.1 python3 - [lo] < this`."""
import json
import sqlite3
import sys

c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
lo=int(sys.argv[1])
il=[];ev={}
for i,ts,w,s,j in c.execute("select id,ts,writer,source,json from ledger where id>=? and writer in ('mind.inner_life','mind.agenda','mind.curiosity')",(lo,)):
    d=json.loads(j)
    if isinstance(d,str): d=json.loads(d)
    e=d.get("event") or d.get("kind") or d.get("type")
    if w=="mind.inner_life":
        il.append({"id":i,"ts":ts,"e":e,"run":d.get("run_id"),"trigger":d.get("trigger"),"research":d.get("research"),"keys":sorted(d.keys())[:40]})
    else:
        ev.setdefault((w,str(e)),[]).append(ts)
print(json.dumps({"il":il,"ev":{f"{k[0]}|{k[1]}":v for k,v in ev.items()}}))
