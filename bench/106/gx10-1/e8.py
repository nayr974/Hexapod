import sqlite3, datetime, statistics
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
def P(s): return datetime.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
print('wake_delivered spoke/why since 09-19:')
for r in c.execute("select json_extract(json,'$.spoke'),json_extract(json,'$.why'),count(*) from ledger where source='perception' and json_extract(json,'$.event')='wake_delivered' and ts>='2026-09-19' group by 1,2 order by 3 desc limit 15"): print('   ',r)
print('\nwake rows by writer/kind since 09-19:')
for r in c.execute("select writer,json_extract(json,'$.kind'),count(*) from ledger where source='perception' and json_extract(json,'$.event')='wake' and ts>='2026-09-19' group by 1,2"): print('   ',r)
print('\nwake row -> wake_delivered lag, and delivered fraction:')
lags=[];undel=0
for wid,wts in c.execute("select id,ts from ledger where source='perception' and json_extract(json,'$.event')='wake' and ts>='2026-09-19'"):
    d=c.execute("select ts,json_extract(json,'$.spoke'),json_extract(json,'$.why') from ledger where source='perception' and json_extract(json,'$.event')='wake_delivered' and json_extract(json,'$.wake_id')=?",(wid,)).fetchone()
    if d: lags.append((P(d[0])-P(wts),d[1],d[2]))
    else: undel+=1
print('   wake rows',len(lags)+undel,'delivered',len(lags),'never delivered',undel)
sp=[l for l,s,w in lags if s]; nsp=[(l,w) for l,s,w in lags if not s]
print('   spoke=1 n=%d lag p50=%.2f p90=%.2f max=%.2f'%(len(sp),statistics.median(sp),sorted(sp)[int(len(sp)*.9)],max(sp)) if sp else '')
print('   spoke=0 n=%d whys=%s'%(len(nsp),{w for _,w in nsp}))
