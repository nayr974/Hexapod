import sys; sys.path.insert(0,sys.argv[1])
from load import *
o=open(D+'out/1-what-there-is.txt','w')
def P(*a): print(*a,file=o)
P("window",W0,"to",W1,"(dump read_at",d1['read_at'],") rows",len(TH))
P("writers",dict(collections.Counter(r['writer'] for r in TH)),"; turns sessions in window",d2['sessions'],"; cited turns off 'reachy': 0 -> bench rows excluded: 0")
def kind(j): return j['kind']+('/filed:'+j['filed'] if j.get('filed') else '')
# strength by kind
sk=collections.defaultdict(collections.Counter)
for r in TH:
    j=r['j']; k=j['kind'] if not j.get('filed') else 'filed('+j['filed']+')'
    s=j['strength'] if not j.get('filed') else j.get('was')
    sk[k][s]+=1
P("\n## strength by kind (filed: the model's own number, `was`)")
for k in sorted(sk): P(k, sum(sk[k].values()), dict(sorted(sk[k].items(), key=lambda x:(x[0] is None, x[0] or 0))))
# starter
PRI=['his_turn','enter','reappear','leave','look','ended','activity','label','deviation','overheard','inner_life','track','soma','sev']
def starter(j):
    ks={c['kind'] for c in j.get('cites') or []}
    for p in PRI:
        if p in ks: return p
    return 'none'
st=collections.defaultdict(collections.Counter)
for r in TH: st[r['ts'][:10]][starter(r['j'])]+=1
allk=[p for p in PRI if any(st[d][p] for d in st)]
P("\n## what started the pass (by the most salient cite kind; his_turn first), per day")
P("day", *allk)
for d in sorted(st): P(d,*[st[d][k] for k in allk])
tot=collections.Counter()
for d in st: tot+=st[d]
P("total",*[tot[k] for k in allk])
# kind x starter
ks=collections.defaultdict(collections.Counter)
for r in TH: ks[starter(r['j'])][r['j']['kind'] if not r['j'].get('filed') else 'filed']+=1
P("\n## kind by starter")
for s in allk: P(s, dict(ks[s]))
# nothing share per day
P("\n## share answering nothing (incl. filed), per day")
for d in sorted(st):
    rr=[r for r in TH if r['ts'][:10]==d]; n=sum(1 for r in rr if r['j']['kind']=='nothing')
    P(d, n, len(rr), "%.1f%%"%(100*n/len(rr)))
n=sum(1 for r in TH if r['j']['kind']=='nothing'); P("all",n,len(TH),"%.1f%%"%(100*n/len(TH)))
# eye
P("\n## eye", dict(collections.Counter(r['j'].get('eye') for r in TH)))
P("feelings carried (any kind, incl. filed)", dict(collections.Counter(r['j'].get('feeling') or '-' for r in TH)))
P("effect.feel true", sum(1 for r in TH if (r['j'].get('effect') or {}).get('feel')), "by kind", dict(collections.Counter(r['j']['kind'] for r in TH if (r['j'].get('effect') or {}).get('feel'))))
# habit replay
P("\n## habituation bar, replayed (lift above the rest bar, per event kind; his_turn is never barred).")
P("Rule: +0.1 per pass of that kind ending nothing/filed, cap 1.0; cleared on strength>=5 unfiled; whole habit cleared after a >=30 min gap with no pass (proxy for the empty-room reset). The 'absent' edge (a kind unread for a whole pass) is NOT replayable from rows, so these are UPPER bounds.")
habit={}; last=None; daily=collections.defaultdict(lambda: collections.defaultdict(list))
for r in TH:
    j=r['j']; at=j['at']
    if last is not None and at-last>=1800: habit={}
    last=at
    kinds={c['kind'] for c in j.get('cites') or []}
    for k in kinds: daily[r['ts'][:10]][k].append(habit.get(k,0.0))
    quiet=j['kind']=='nothing' or bool(j.get('filed'))
    for k in kinds:
        if not quiet and j['strength']>=5: habit.pop(k,None); continue
        if quiet: habit[k]=min(1.0,round(habit.get(k,0)+0.1,6))
kk=['sev','ended','enter','reappear','leave','activity','look','inner_life','label','overheard']
P("day", *["%s(mean/max)"%k for k in kk])
for d in sorted(daily):
    P(d,*[("%.2f/%.2f"%(sum(v)/len(v),max(v)) if (v:=daily[d].get(k)) else "-") for k in kk])
P("live state now: habit", d2['state']['mind.subconscious'].get('habit'), "screened today", d2['state']['mind.subconscious.cursor'].get('screened'))
o.close()
