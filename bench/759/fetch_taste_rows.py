# ruff: noqa
"""BRIEF 759: read-only rows off gx10-1, run there as `ssh ryan@192.168.88.1 python3 - [lo] < this`."""
import json
import sqlite3
import sys

c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
lo=int(sys.argv[1])
sh=[]
for i,ts,j in c.execute("select id,ts,json from ledger where id>=? and source='taste' order by id desc limit 4000",(lo,)):
    d=json.loads(j)
    if isinstance(d,str): d=json.loads(d)
    if d.get("event")=="verdict_shadow": sh.append({"lid":i,"ts":ts,"turn":d.get("id"),"answer":d.get("answer")})
    if len(sh)>=50: break
txt={}
for s in sh:
    r=c.execute("select text from turns where id=?",(s["turn"],)).fetchone()
    s["text"]=r[0] if r else None
gw=[]
for i,ts,j in c.execute("select id,ts,json from ledger where id>=? and writer='model_gateway' and json like '%mind.taste_verdict%' order by id desc limit 200",(lo,)):
    d=json.loads(j)
    if isinstance(d,str): d=json.loads(d)
    gw.append({"id":i,"p":d.get("prompt_tokens"),"c":d.get("cached_tokens"),"o":d.get("completion_tokens"),"err":d.get("error")})
st=c.execute("select json from state where key='mind.taste'").fetchone()
print(json.dumps({"shadows":sh,"gw":gw,"taste_state_chars":len(st[0]) if st else None}))
