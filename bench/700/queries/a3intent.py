import sys,re; sys.path.insert(0,sys.argv[1])
from recon import *
from intent import intent, NEG
rng=random.Random(700)
X=[(intent(r['j']['thought']),r) for r in TH if r['j']['thought']]
X=[(i,r) for i,r in X if i]
neg=[r for i,r in X if i=='negative']; oth=[r for i,r in X if i not in ('negative',)]
o=open(D+'out/3-intent.txt','w')
def P(*a): print(*a,file=o)
P("reads of his intent toward the robot (rule in py/intent.py: a social act of his aimed at me, not a gaze):",len(X),dict(collections.Counter(i for i,_ in X)))
P("by kind",dict(collections.Counter((i,r['j']['kind']+('/filed' if r['j'].get('filed') else '')) for i,r in X)))
P("negative, by the word that made it negative", dict(collections.Counter(NEG.search(r['j']['thought']).group(1).lower() for r in neg).most_common(15)))
P("negative with a feeling raised:", sum(1 for r in neg if (r['j'].get('effect') or {}).get('feel')), dict(collections.Counter(r['j'].get('feeling') for r in neg if (r['j'].get('effect') or {}).get('feel'))))
P("pre/post 687: negative %d/%d, all %d/%d"%(sum(1 for r in neg if r['ts']<CUT687),sum(1 for r in neg if r['ts']>=CUT687),sum(1 for _,r in X if r['ts']<CUT687),sum(1 for _,r in X if r['ts']>=CUT687)))
sn=sorted(rng.sample(neg,40),key=lambda r:r['id']); so=sorted(rng.sample(oth,20),key=lambda r:r['id'])
for tag,ss in (('NEG',sn),('OTH',so)):
    for k,r in enumerate(ss,1):
        j=r['j']; ex=exchange(j['at'], r['ts']<CUT687)
        P(f"\n### I{tag}{k:02d} ledger {r['id']} {r['ts'][:19]} ({j['kind']} {j['strength']}{' filed' if j.get('filed') else ''}) feeling={j.get('feeling') or '-'}: \"{j['thought']}\"")
        for c in j.get('cites') or []: P("  EV:",event_text(c)[:200])
        for x in ex[-6:]: P("  ",x[:200])
        P("  NEXT:",next_his(j['at']) or '-')
o.close()
