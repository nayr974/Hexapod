import sqlite3,json,sys,gzip
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
W0="2026-11-15T02:46:00"
out=[]
for i,ts,w,j in c.execute("select id,ts,writer,json from ledger where source='appraiser' and json_extract(json,'$.event')='subconscious.thought' and ts>=? and instr(json,'agenda_ref')>0",(W0,)):
    out.append({"id":i,"ts":ts,"writer":w,"source":"appraiser","j":json.loads(j)})
sys.stdout.buffer.write(gzip.compress(json.dumps(out).encode()))
