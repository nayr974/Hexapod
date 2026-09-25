import sqlite3, datetime, statistics, bisect
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
def P(s): return datetime.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
ts8=['2026-09-21T03:15:12.135','2026-09-22T00:32:51.825','2026-09-23T20:34:35.408',
     '2026-09-24T00:59:12.449','2026-09-24T01:11:52.815','2026-09-24T03:10:00.163',
     '2026-09-24T15:36:30.650','2026-09-25T01:43:33.672']
# person rows
pers=sorted(P(r[0]) for r in c.execute(
  "select ts from ledger where source='perception' and json_extract(json,'$.event') in ('person.enter','person.reappear') and ts>='2026-09-19'"))
print('turn -> seconds since last person.enter/reappear, and the wake trigger')
for t in ts8:
    tt=P(t+'Z')
    i=bisect.bisect_right(pers,tt)
    prev = tt-pers[i-1] if i else None
    nxt = pers[i]-tt if i<len(pers) else None
    print(f"  {t}  since_person={prev:.1f}s" if prev is not None else t, f" next_person_in={nxt:.1f}s" if nxt is not None else '')
# uncached tokens for arms
q=("select p.ts,p.gate,p.admission_priority,s.ttft_ms,f.prompt_tokens,f.cached_tokens "
   "from runs p join runs s on s.run_id=p.run_id and s.state='STREAMING' "
   "left join runs f on f.run_id=p.run_id and f.state in ('FINAL','SILENT','ABORTED','ERROR') "
   "where p.state='PENDING' and p.writer='brain.turn' and p.session_id='reachy' and p.ts>='2026-09-19T05:35:08Z' and s.ttft_ms is not null")
rows=c.execute(q).fetchall()
for lab,f in (('voice(prio100)',lambda r:r[2]==100),('not-voice',lambda r:r[1]=='gates:not-voice')):
    sel=[r for r in rows if f(r)]
    unc=[ (r[4] or 0)-(r[5] or 0) for r in sel if r[4] is not None]
    tt=[r[3] for r in sel]
    print(lab,'n=',len(sel),'ttft p50=',statistics.median(tt),'uncached p50=',statistics.median(unc) if unc else None,'prompt p50=',statistics.median([r[4] for r in sel if r[4]]))
