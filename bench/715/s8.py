import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
runs=['r7470550cce00','rbd0bbc684b1f','r14f3f4332d23','r4ffbf8eb9c99']
for rid in runs:
    print('##',rid)
    for r in c.execute("select ts,state,gate,prompt_tokens,completion_tokens,total_ms from runs where run_id=?",(rid,)): print(' run',r)
    for r in c.execute("select ts,name,substr(arguments,1,300),substr(result,1,600),error from tool_calls where run_id=?",(rid,)): print(' tool',r)
evs={}
for r in c.execute("select id,ts,source,json from ledger where ts between '2026-11-30T22:24:00' and '2026-11-30T22:25:10' and source in ('model_gateway','gateway','route','memory','social','intent','console','people','episodic','belief') order by id"):
    j=r[3]
    if any(x in j for x in runs):
        print(r[0],r[1],r[2],j[:1500]);print()
