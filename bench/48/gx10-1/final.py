import sqlite3,json,datetime as dt,statistics,pickle
def P(s): return dt.datetime.fromisoformat(s.replace('Z','+00:00'))
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
F=json.load(open('/home/ryan/Repos/Hexapod/bench/48/gx10-1/finals.json'))
for f in F:
    f['eos_d']=P(f['eos']); f['commit_d']=P(f['commit_ts']); f['final_d']=P(f['final_ts'])
    f['start_d']= f['eos_d']-dt.timedelta(seconds=f['talk_dur']) if f['talk_dur'] is not None else None
F.sort(key=lambda x:x['final_d'])
# partial text per final via turn_cut turn_marks_id
CUT={}
for ts,j in c.execute("SELECT ts,json FROM ledger WHERE source='gateway' AND json_extract(json,'$.event')='turn_cut'"):
    d=json.loads(j); CUT[d.get('turn_marks_id')]=d.get('partial')
for f in F: f['partial']=CUT.get(f['lid'])
pairs=[]
for a,b in zip(F,F[1:]):
    g_cc=(b['commit_d']-a['commit_d']).total_seconds()
    g_ce=(b['eos_d']-a['commit_d']).total_seconds()
    g_cs=(b['start_d']-a['commit_d']).total_seconds() if b['start_d'] else None
    pairs.append(dict(a=a,b=b,cc=g_cc,ce=g_ce,cs=g_cs))
print("POPULATION: %d final turn_marks (session reachy, 2026-09-18T16:32Z .. 2026-09-19T08:32Z) -> %d adjacent pairs"%(len(F),len(pairs)))
def q(v,name):
    v=sorted(v); n=len(v)
    Q=statistics.quantiles(v,n=100)
    print("  %-28s n=%3d  min %.2f  p5 %.2f p10 %.2f p25 %.2f p50 %.2f p75 %.2f p90 %.2f  max %.0f"%(name,n,min(v),Q[4],Q[9],Q[24],Q[49],Q[74],Q[89],max(v)))
q([p['cc'] for p in pairs],"commit(n)->commit(n+1)")
q([p['ce'] for p in pairs],"commit(n)->eos(n+1)")
q([p['cs'] for p in pairs if p['cs'] is not None],"commit(n)->speechstart(n+1)*")
print("\nCOVERAGE of a continuation window N (on commit->final(n+1), the arrival mark):")
arr=[ (b['final_d']-a['commit_d']).total_seconds() for a,b in zip(F,F[1:])]
for N in (0.5,0.75,1.0,1.25,1.5,2.0,2.5,3.0,4.0,5.0,8.0,12.0):
    k=sum(1 for x in arr if 0<=x<=N)
    print("   N=%4.2fs  catches %3d / %d adjacent pairs (%.1f%%)"%(N,k,len(arr),100*k/len(arr)))
sub=[x for x in arr if 0<=x<=12]
print("   pairs with arrival gap <= 12 s: %d"%len(sub))
for X in (25,50,60,70,75,80,90,95):
    v=sorted(sub); print("   to catch %2d%% of those %d: N = %.2f s"%(X,len(sub),v[int(round(X/100*len(v)))-1]))
pickle.dump(dict(F=F,pairs=pairs),open('/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/f2.pkl','wb'))
