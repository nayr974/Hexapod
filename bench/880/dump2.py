import sqlite3, json, sys
c = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
out=[]
for i,ts,js in c.execute("select id,ts,json from ledger where source='gateway' and json_extract(json,'$.event') in ('turn_null_run','turn_dropped') and ts>='2026-12-06T02:00'"):
    j=json.loads(js); out.append({k:j.get(k) for k in ('event','client_msg_id','run_id','gate','n_present','n_present_fresh','speaker','session_id')}|{'_id':i,'_ts':ts})
json.dump(out, sys.stdout)
