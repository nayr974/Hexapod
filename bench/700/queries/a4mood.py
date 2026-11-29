import sys; sys.path.insert(0,sys.argv[1])
from moodrep import *
o=open(D+'out/4a-mood.txt','w')
def day(t): return datetime.datetime.fromtimestamp(t,datetime.timezone.utc).strftime('%Y-%m-%d')
def P(*a): print(*a,file=o)
# episodes raised, all 14 days
fe=[r for r in TH if (r['j'].get('effect') or {}).get('feel')]
P("## subconscious feelings raised as mood episodes, 11-16..11-29:", len(fe), "of", len(TH), "passes")
P("by kind of thought", dict(collections.Counter(r['j']['kind']+('/filed' if r['j'].get('filed') else '') for r in fe)))
P("by tag", dict(collections.Counter(r['j']['feeling'] for r in fe).most_common()))
P("intensity (0.2+0.04*strength) distribution", dict(sorted(collections.Counter(round(0.2+0.04*r['j']['strength'],2) for r in fe).items())))
P("raised but not taken (apply_emotion False)", sum(1 for r in TH if r['j'].get('feeling') and (r['j'].get('effect') or {}).get('feel') is False))
P("\n## fast-layer replay from", T627, "(627 live) to", W1, "with this tree's mind.mood.push (momentum and traces), sources replayable from rows:")
P("subconscious (effect.feel), exchange (628 mood.exchange pushed), inner life FEEL lines (parsed from its run text), arrivals (named enter/reappear, 30-min debounce, warm preset). NOT replayed: engagement, goals, curiosity, objects, self:rested, the tick's own appraisals (their traces exist on the live row).")
P("pushes replayed", collections.Counter(a['src'] for a in applied))
tot=collections.defaultdict(lambda:[0,0.0,0.0,0.0,0.0,0.0])
for a in applied:
    t=tot[a['src']]; t[0]+=1; t[1]+=abs(a['dv']); t[2]+=abs(a['da']); t[3]+=abs(a['dv0']); t[4]=max(t[4],abs(a['dv'])); t[5]+=abs(a['dvm'])
allv=sum(t[1] for t in tot.values()); alla=sum(t[2] for t in tot.values())
P("dv_applied = the fast valence actually moved (after the room clamp against the slow layer read from the nearest mood_history row); momentum_x = sum|push before clamp| / sum|nominal|")
P("source n sum|dv_applied| share_v sum|da| share_a sum|dv_nominal| momentum_x max|dv| mean|dv|")
for s,t in sorted(tot.items(),key=lambda x:-x[1][1]):
    P(s,t[0],"%.3f"%t[1],"%.1f%%"%(100*t[1]/allv),"%.3f"%t[2],"%.1f%%"%(100*t[2]/alla),"%.3f"%t[3],"%.2f"%(t[5]/t[3] if t[3] else 0),"%.3f"%t[4],"%.4f"%(t[1]/t[0]))
# check vs recorded exchange dv
rec={x['id']:x['j'].get('dv') for x in d2['mood_exchange']}
ex=[(a['dvm'],rec.get(a['ref'])) for a in applied if a['src']=='exchange' and rec.get(a['ref']) is not None]
err=[abs(a-b) for a,b in ex]
P("check: replayed vs recorded exchange dv, n=%d, mean abs diff %.4f, max %.4f (recorded has the unreplayed sources' traces in its cross term)"%(len(ex),sum(err)/len(err),max(err)))
# how far, how long, subconscious
sub=[a for a in applied if a['src']=='subconscious']
import math
def life(dv): return 0 if abs(dv)<0.01 else 10*math.log2(abs(dv)/0.01)
P("\n## one subconscious push: |dv| applied  p50 %.4f p90 %.4f max %.4f; minutes until under 0.01 valence (HL 10 min): p50 %.1f p90 %.1f max %.1f"%(
    sorted(abs(a['dv']) for a in sub)[len(sub)//2], sorted(abs(a['dv']) for a in sub)[int(len(sub)*.9)], max(abs(a['dv']) for a in sub),
    sorted(life(a['dv']) for a in sub)[len(sub)//2], sorted(life(a['dv']) for a in sub)[int(len(sub)*.9)], max(life(a['dv']) for a in sub)))
P("one exchange push for scale: LIKE strength 1 = +0.060 valence nominal")
# signed per day per source
P("\n## signed valence moved per day, by source (sum of applied dv)")
days=sorted({ts for ts in (day(a['at']) for a in applied)})
srcs=sorted(tot)
P("day",*srcs,"| subconscious negative-intent reads")
TH_by={r['id']:r for r in TH}
for d in days:
    row=[]
    for s in srcs: row.append("%+.3f"%sum(a['dv'] for a in applied if a['src']==s and day(a['at'])==d))
    neg=[a for a in sub if day(a['at'])==d and intent(TH_by[a['ref']]['j']['thought'])=='negative']
    row.append("n=%d %+.3f"%(len(neg),sum(a['dv'] for a in neg)))
    P(d,*row)
neg=[a for a in sub if intent(TH_by[a['ref']]['j']['thought'])=='negative']
P("negative-intent reads in the replay: %d pushes, sum dv %+.3f; all subconscious sum dv %+.3f; all sources %+.3f"%(len(neg),sum(a['dv'] for a in neg),sum(a['dv'] for a in sub),sum(a['dv'] for a in applied)))
P("negative-intent reads by feeling", dict(collections.Counter(TH_by[a['ref']]['j']['feeling'] for a in neg)))
# biggest single subconscious pushes
P("\n## the ten largest subconscious pushes")
for a in sorted(sub,key=lambda a:-abs(a['dv']))[:10]:
    j=TH_by[a['ref']]['j']; P("%+.4f (nominal %+.4f) %s %s %s %d | %s"%(a['dv'],a['dv0'],TH_by[a['ref']]['ts'][:19],j['feeling'],j['kind'],j['strength'],j['thought']))
# felt valence day means
mh=[x for x in d2['mood_history'] if x['ts']>=W0]
P("\n## felt valence (mood_history v), day mean, and v_fast day mean where present")
for d in sorted({x['ts'][:10] for x in mh}):
    xs=[x['j'] for x in mh if x['ts'][:10]==d]
    vf=[x['v_fast'] for x in xs if 'v_fast' in x]
    P(d,"v %.3f"%(sum(x['v'] for x in xs)/len(xs)),("v_fast %.3f (min %.3f max %.3f)"%(sum(vf)/len(vf),min(vf),max(vf)) if vf else ""))
o.close()
# the lowest point of the replayed fast layer, and what pushed it there
o=open(D+'out/4a-mood.txt','a')
import math
M2=__import__('mind.mood',fromlist=['x'])
st={'slow_valence':M.BASE_V,'slow_arousal':0.5,'fast_valence':0.0,'fast_arousal':0.0,'traces':{},'fast_at':pushes[0][0]}
path=[]
for at,src,cause,dv,da,ref in pushes:
    k=bisect.bisect_right(MHT,at)-1
    if k>=0: st['slow_valence']=MH[k][1]['v_slow']; st['slow_arousal']=MH[k][1]['a_slow']
    M.push(st,dv,da,cause=cause,now=at); path.append((st['fast_valence'],at,src,cause,ref))
lo=sorted(path)[:1][0]
P=lambda *a: print(*a,file=o)
P("\n## the replayed fast valence's lowest point: %+.3f at %s (%s, %s)"%(lo[0],datetime.datetime.fromtimestamp(lo[1],datetime.timezone.utc).isoformat()[:19],lo[2],lo[3]))
win=[p for p in path if lo[1]-1800<=p[1]<=lo[1]]
P("the 30 min before it:", dict(collections.Counter((p[2],p[3]) for p in win)))
for p in win:
    if p[2]=='subconscious': P("   %+.3f %s %s"%(p[0],datetime.datetime.fromtimestamp(p[1],datetime.timezone.utc).isoformat()[11:19],TH_by[p[4]]['j']['thought']))
neg_days=collections.Counter()
P("share of the replayed fast valence time spent below zero: %.1f%% of pushes"%(100*sum(1 for p in path if p[0]<0)/len(path)))
o.close()
