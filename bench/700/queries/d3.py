import sqlite3,json,gzip,base64,sys,time
t0=time.time()
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
c.execute("pragma query_only=1")
EV="json_extract(json,'$.event')"
START='2026-11-15T23:00:00'
out=[]
for i,ts,run,sess,idx,noticed,has in c.execute(f"select id,ts,json_extract(json,'$.run_id'),json_extract(json,'$.session_id'),json_extract(json,'$.request_index'),json_extract(json,'$.noticed'),json_type(json,'$.noticed') from ledger where source='gateway' and {EV}='turn_request' order by id desc"):
    if ts<START: break
    out.append([i,ts,run,sess,idx,noticed,has])
    if time.time()-t0>100: sys.stderr.write("TIMEOUT-ish stop at %s\n"%ts); break
sys.stdout.write(base64.b64encode(gzip.compress(json.dumps(out).encode())).decode())
sys.stderr.write("secs %.1f n %d last %s\n"%(time.time()-t0,len(out),out[-1][1]))
