import sys; sys.path.insert(0,sys.argv[1])
from recon import *
from moodrep import applied
SEED=700
STRATA=[('feel',40,lambda j:j['kind']=='feel'),('notice',40,lambda j:j['kind']=='notice'),
        ('connect',15,lambda j:j['kind']=='connect'),('wonder',15,lambda j:j['kind']=='wonder'),
        ('mull',10,lambda j:j['kind']=='mull'),
        ('filed',15,lambda j:j['kind']=='nothing' and j.get('filed') and j.get('thought')),
        ('nothing',15,lambda j:j['kind']=='nothing' and not j.get('filed') and j.get('thought'))]
rng=random.Random(SEED)
APPL={a['ref']:a for a in applied if a['src']=='subconscious'}
INI={x['j']['occasion']:x for x in d1['initiate']}
NOT=json.load(open(D+'noticed_rows.json')); NOTBY=collections.defaultdict(list)
for n in NOT: NOTBY[n['ledger_id']].append(n)
def moved(r):
    j=r['j']; e=j.get('effect') or {}; out=[]
    if e.get('feel'):
        I=0.2+0.04*j['strength']; a=APPL.get(r['id'])
        out.append(f"mood: {j['feeling']} episode at {I:.2f}"+(f", fast valence {a['dv']:+.3f} (nominal {a['dv0']:+.3f})" if a else " (before 627: episode only, no fast push)"))
    if 'attention' in e:
        at=e['attention']; s=f"attention: {at.get('target') or '-'} ok={at.get('ok')} {at.get('why') or ''}"
        if at.get('touched'): s+=f" touched {at['touched']}"
        if at.get('opening'):
            x=INI.get('op%d'%at['opening']); ch=(x or {}).get('j',{}).get('chosen')
            s+=f"; OPENING {at['opening']} -> gate: "+(f"act rung {ch.get('rung')} {ch.get('source')}" if ch and ch.get('why')=='act' else f"no act {((x or {}).get('j') or {}).get('refused')}")
        out.append(s)
    if 'wonder' in e:
        w=e['wonder']; c=CUR.get(w.get('key')) or {}
        out.append(f"curiosity: {w.get('action')} -> now {c.get('status') or ('-' if not c else 'open')} {c.get('archived_why') or ''}")
    if j['kind']=='mull':
        nxt=[x for x in d2['inner_life'] if x['j'].get('trigger')=='subconscious' and 0<=x['j']['at']-j['at']<=2400]
        out.append("mull pass: "+(f"ran, {nxt[0]['j'].get('state')}, effects {dict((k,v) for k,v in (nxt[0]['j'].get('effects') or {}).items() if isinstance(v,int))}, gist: {trunc(nxt[0]['j'].get('gist') or '-',140)}" if nxt else "none within 40 min"))
    for n in NOTBY.get(r['id'],[]):
        out.append(f"Just noticed carried in run {n['run']} (used={n['used']}); reply: {trunc(n['reply'],120)}; he next: {trunc(n['next'],100) if n['next'] else '-'}")
    return out or ['nothing moved']
def block(r, idx, stratum):
    j=r['j']; at=j['at']; pre=r['ts']<CUT687
    L=[f"### S{idx:03d} [{stratum}] ledger {r['id']} {r['ts'][:19]}Z {'pre' if pre else 'post'}-687",
       f"THOUGHT: ({j['kind']}{'/filed:'+j['filed']+' was '+str(j.get('was')) if j.get('filed') else ''} {j['strength']}) feeling={j.get('feeling') or '-'} touches={j.get('touches') or '-'} meets={j.get('meets') or '-'} eye={j.get('eye')}",
       f"  \"{j['thought']}\"",
       "EVENTS:"]+[f"  - {event_text(c)}" for c in j.get('cites') or []]
    lk=LOOKS.get(round(at,3))
    if lk: L.append(f"SEEN (Tier A look): {trunc(lk['j'].get('text') or ('(no text: '+str(lk['j'].get('cancelled') or lk['j'].get('error'))+')'),600)}")
    elif j.get('eye')=='b': L.append("FRAME: attached (image to Tier B; no record of what it showed)")
    ex=exchange(at,pre)
    L.append("HE SAID (reconstructed):"+("" if ex else " (none in 30 min)"))
    L+=[f"  {x}" for x in ex[-10:]]
    pr=prior(r)
    if pr: L.append("DAY SO FAR (prior passes, 30 min):"); L+=pr
    if j.get('meets'):
        ab=(j.get('effect') or {}).get('attention',{}).get('about')
        if ab and ab in CUR: L.append(f"MEETS want: {ab}: {trunc(CUR[ab].get('question') or CUR[ab].get('topic'),160)}")
        else: L.append(f"MEETS want: {ab or '?'} (row text not in dump)")
    nh=next_his(at)
    L.append(f"HE NEXT: {nh or '-'}")
    L.append("MOVED: "+" | ".join(moved(r)))
    return "\n".join(L)
picked=[]
for name,n,f in STRATA:
    pool=[r for r in TH if f(r['j'])]
    s=sorted(rng.sample(pool,n),key=lambda r:r['id'])
    picked+= [(name,r,len(pool)) for r in s]
o=open(D+'out/2-sample-inputs.txt','w')
print(f"# 700 sample: seed {SEED}, random.Random(seed).sample per stratum in this order: "+", ".join(f"{n} {k}" for n,k,_ in STRATA),file=o)
print("# strata populations: "+", ".join(f"{name} {len([r for r in TH if f(r['j'])])}" for name,_,f in STRATA),file=o)
print("# ROOM / HERE / EXPECTED BUT NOT / ME / WANTS are NOT stored by the pass and are not reconstructed; HE SAID is rebuilt from turns as exchange() does (pre-687: superseded fragments included, marked).",file=o)
for i,(name,r,_) in enumerate(picked,1):
    print(block(r,i,name)+"\n",file=o)
json.dump([{"idx":i,"stratum":name,"id":r['id']} for i,(name,r,_) in enumerate(picked,1)],open(D+'out/2-sample-index.json','w'))
o.close()
