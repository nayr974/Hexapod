import sqlite3,json,statistics as st
from collections import Counter
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
c=sqlite3.connect(DB,uri=True)
Q="select id,json from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event' order by id limit 156"
rows=[(i,json.loads(j)) for i,j in c.execute(Q)]
R=[r for _,r in rows]
print("n=%d span %s -> %s"%(len(R),R[0]['at'],R[-1]['at']))
print("trigger",Counter(r['trigger'] for r in R),"compose",Counter(r['compose'] for r in R))
WN,WM,WV,TH=0.25,0.15,0.60,0.30
def terms(r):
    # novelty_term: gated rows contribute 0 (reconstructed from the arithmetic)
    nv,mn,vl,s=r['novelty'],r['motion_norm'],r['vl_score'],r['salience']
    ung=WN*nv+WM*mn+WV*vl
    nt = nv if abs(round(ung,4)-s)<=2e-4 else 0.0
    return nt,mn,vl
for r in R: r['_nt'],r['_mn'],r['_vl']=terms(r)
print("novelty gated (term=0) rows:",sum(1 for r in R if r['_nt']==0.0 and r['novelty']>0))
base=[r['salience'] for r in R]
print("base emits",sum(1 for r in R if r['emitted']), "recomputed",sum(1 for r in R if r['salience']>=TH))

def dropout(drop,renorm):
    w={'novelty':WN,'motion':WM,'vl':WV}; w[drop]=0.0
    tot=sum(w.values())
    up=dn=0; ups=[];dns=[]
    for r in R:
        v=w['novelty']*r['_nt']+w['motion']*r['_mn']+w['vl']*r['_vl']
        if renorm: v=v/tot*(WN+WM+WV)
        new=v>=TH; old=r['salience']>=TH
        if new and not old: up+=1; ups.append(r)
        if old and not new: dn+=1; dns.append(r)
    return up,dn,ups,dns
print()
print("DROP-OUT  (n=156)   no-renorm            renormalised")
print("term      emit->no  no->emit | emit->no  no->emit")
for d in ('novelty','motion','vl'):
    a=dropout(d,False); b=dropout(d,True)
    print("%-8s  %8d  %8d | %8d  %8d"%(d,a[1],a[0],b[1],b[0]))

def dist(name,vals):
    vals=sorted(vals); n=len(vals)
    q=lambda p: vals[min(n-1,int(round(p*(n-1))))]
    print("%-11s n=%d min %.4f p10 %.4f p25 %.4f med %.4f p75 %.4f p90 %.4f max %.4f mean %.4f sd %.4f"%(
        name,n,vals[0],q(.10),q(.25),q(.50),q(.75),q(.90),vals[-1],st.mean(vals),st.pstdev(vals)))
print()
dist("salience",[r['salience'] for r in R])
dist("novelty(raw)",[r['novelty'] for r in R])
dist("novelty_term",[r['_nt'] for r in R])
dist("motion_norm",[r['_mn'] for r in R])
dist("motion(raw)",[r['motion'] for r in R])
dist("vl_score",[r['_vl'] for r in R])
print("vl_score histogram:",sorted(Counter(r['_vl'] for r in R).items()))
print("contribution to salience: novelty %.4f  motion %.4f  vl %.4f (mean weighted term)"%(
    st.mean([WN*r['_nt'] for r in R]),st.mean([WM*r['_mn'] for r in R]),st.mean([WV*r['_vl'] for r in R])))
print("share of mean salience: nov %.1f%% mot %.1f%% vl %.1f%%"%tuple(
    100*st.mean([w*r[k] for r in R])/st.mean(base) for w,k in ((WN,'_nt'),(WM,'_mn'),(WV,'_vl'))))
print("motion_norm>=1.0 (clipped):",sum(1 for r in R if r['_mn']>=1.0),"  motion_norm>=0.30:",sum(1 for r in R if r['_mn']>=0.30))
print("passed_floor True:",sum(1 for r in R if r['passed_floor']))
print("confirmed:",Counter((r['confirmed'],r['confirm_via']) for r in R))
