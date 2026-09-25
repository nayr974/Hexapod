import sqlite3, datetime, statistics, bisect, random
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
def P(s): return datetime.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
ERA='2026-09-19T05:35:08Z'; ABORT=P('2026-09-20T21:44:45Z')
des=sorted((P(a),P(a)+ms/1000.0) for a,ms in c.execute(
  "select json_extract(json,'$.started_at'),json_extract(json,'$.call_ms') from ledger "
  "where source='perception' and json_extract(json,'$.event')='sev_event' and ts>=?",(ERA,)) if a and ms)
starts=[d[0] for d in des]
def inflight(t):
    i=bisect.bisect_right(starts,t)
    for j in range(max(0,i-8),i):
        if des[j][1]>t: return des[j]
def near(t,w=10.0):
    i=bisect.bisect_right(starts,t+w)
    for j in range(max(0,i-40),i):
        if des[j][1]>t-w: return True
    return False
rows=c.execute("select p.ts,p.gate,p.admission_priority,s.ttft_ms from runs p join runs s on s.run_id=p.run_id and s.state='STREAMING' "
  "where p.state='PENDING' and p.writer='brain.turn' and p.session_id='reachy' and p.ts>=? and s.ttft_ms is not null order by p.ts",(ERA,)).fetchall()
A=[r for r in rows if inflight(P(r[0]))]
print('the 25 in-flight arm, split:')
print('  voice prio100:', sum(1 for r in A if r[2]==100), ' pre-abort:', sum(1 for r in A if r[2]==100 and P(r[0])<ABORT))
print('  not-voice   :', sum(1 for r in A if r[1]=='gates:not-voice'), ' pre-abort:', sum(1 for r in A if r[1]=='gates:not-voice' and P(r[0])<ABORT))
def mwu(x,y):
    n1,n2=len(x),len(y); allv=sorted([(v,0) for v in x]+[(v,1) for v in y])
    ranks={}; i=0
    while i<len(allv):
        j=i
        while j+1<len(allv) and allv[j+1][0]==allv[i][0]: j+=1
        r=(i+j)/2+1
        for k in range(i,j+1): ranks[k]=r
        i=j+1
    R1=sum(ranks[k] for k,(v,g) in enumerate(allv) if g==0)
    U=R1-n1*(n1+1)/2; mu=n1*n2/2; sd=(n1*n2*(n1+n2+1)/12)**.5
    return (U-mu)/sd
def boot(x,y,n=20000,seed=20260925):
    rnd=random.Random(seed); out=[]
    for _ in range(n):
        out.append(statistics.median(rnd.choices(x))-statistics.median(rnd.choices(y)))
    out.sort(); return out[int(n*.025)],out[int(n*.975)]
nv=[r for r in rows if r[1]=='gates:not-voice']
Anv=[r[3] for r in nv if inflight(P(r[0]))]
Cnv=[r[3] for r in nv if not near(P(r[0]))]
print('\nnot-voice arm: A n=%d p50=%.0f mean=%.0f | C n=%d p50=%.0f mean=%.0f'%(len(Anv),statistics.median(Anv),statistics.mean(Anv),len(Cnv),statistics.median(Cnv),statistics.mean(Cnv)))
print('  median diff = %+.0f ms  CI %s  z=%.2f'%(statistics.median(Anv)-statistics.median(Cnv),boot(Anv,Cnv),mwu(Anv,Cnv)))
print('  sd(C)=%.0f  MDE(means,80%%/0.05)=%.0f ms'%(statistics.stdev(Cnv), 2.8*statistics.stdev(Cnv)*((1/len(Anv)+1/len(Cnv))**.5)))
v=[r for r in rows if r[2]==100]
Av=[r[3] for r in v if inflight(P(r[0]))]; Cv=[r[3] for r in v if not near(P(r[0]))]
print('\nvoice arm: A n=%d p50=%.0f | C n=%d p50=%.0f  diff %+0.0f  z=%.2f'%(len(Av),statistics.median(Av),len(Cv),statistics.median(Cv),statistics.median(Av)-statistics.median(Cv),mwu(Av,Cv)))
