import sys,re; sys.path.insert(0,sys.argv[1])
from moodrep import applied
from recon import *
import importlib.util
spec=importlib.util.spec_from_file_location('smp',sys.argv[1]+'/sample.py')
NOT=json.load(open(D+'noticed_rows.json'))
car=collections.Counter(n['ledger_id'] for n in NOT); usedc=collections.Counter(n['ledger_id'] for n in NOT if n['used'])
sub={a['ref']:a for a in applied if a['src']=='subconscious'}
bins=[l.rstrip('\n').split('\t') for l in open(D+'out/bins.tsv')]
idx={x['idx']:x for x in json.load(open(D+'out/2-sample-index.json'))}
TH_by={r['id']:r for r in TH}
o=open(D+'out/2c-bin-table.txt','w')
def P(*a): print(*a,file=o)
order=['faithful','over-read','wrong','doubtful-perception','non-event','stale','unverifiable']
cnt=collections.Counter(b[1] for b in bins)
pp=collections.defaultdict(collections.Counter)
for b in bins:
    r=TH_by[idx[int(b[0][1:])]['id']]; pp[b[1]]['post' if r['ts']>=CUT687 else 'pre']+=1
P("bin n share pre-687 post-687")
for k in order: P(k,cnt[k],"%.0f%%"%(100*cnt[k]/150),pp[k]['pre'],pp[k]['post'])
P("colour clauses counted inside over-read:",sum(1 for b in bins if b[1]=='over-read' and '[colour]' in b[2]))
P("\nfive verbatim per bin (sample ids; the first five in sample order):")
for k in order:
    P(f"\n[{k}]")
    for b in [b for b in bins if b[1]==k][:5]:
        r=TH_by[idx[int(b[0][1:])]['id']]; P(f"  {b[0]} ({r['j']['kind']} {r['j']['strength'] if not r['j'].get('filed') else 'filed was '+str(r['j'].get('was'))}) \"{r['j']['thought']}\" -- {b[2]}")
o.close()
# the thirty
def moved_score(r):
    j=r['j']; e=j.get('effect') or {}; s=0.0
    if r['id'] in sub: s+=abs(sub[r['id']]['dv'])*10
    elif e.get('feel'): s+=0.5
    if (e.get('attention') or {}).get('opening'): s+=2
    if car.get(r['id']): s+=1
    if usedc.get(r['id']): s+=2
    if e.get('wonder'): s+=1
    if j['kind']=='mull': s+=1
    return s+(j['strength'] or 0)/10
def pick(binset,n,cap=2):
    xs=[(moved_score(TH_by[idx[int(b[0][1:])]['id']]),b) for b in bins if b[1] in binset]
    out=[]; per=collections.Counter()
    for _,b in sorted(xs,key=lambda x:-x[0]):
        key=(b[1],idx[int(b[0][1:])]['stratum'])
        if per[key]>=cap: continue
        per[key]+=1; out.append(b)
        if len(out)==n: break
    return out
best=pick({'faithful'},10); worst=pick({'wrong','over-read','non-event','doubtful-perception'},10); unv=pick({'unverifiable'},10,cap=4)
blocks={}
cur=None
for line in open(D+'out/2-sample-inputs.txt'):
    m=re.match(r'### (S\d{3})',line)
    if m: cur=m.group(1); blocks[cur]=[]
    if cur: blocks[cur].append(line)
o=open(D+'out/thirty.txt','w')
o.write("# 700: THIRTY FOR HIS READING, verbatim, each with what the pass was shown (as the rows keep it) and what it moved.\n# Chosen from the seeded sample of 150 (seed 700) by what they moved: the fast-valence push x10, +2 a gate opening, +1 carried as 'Just noticed', +2 the reply used it, +1 a curiosity or a mull, + strength/10.\n# TEN BEST: faithful. TEN WORST: wrong, over-read, non-event or doubtful perception. TEN UNVERIFIABLE: only an eye could settle them; no frame was looked at.\n# For each: my bin and its reason, then the block. 'R:' is left for his reading.\n")
for title,ls in (("TEN BEST",best),("TEN WORST",worst),("TEN UNVERIFIABLE",unv)):
    o.write(f"\n\n======== {title} ========\n")
    for b in ls:
        o.write(f"\n--- {b[0]}: bin {b[1]}: {b[2]}\nR: \n"); o.write(''.join(blocks[b[0]]))
o.close()
print("best",[b[0] for b in best]); print("worst",[b[0] for b in worst]); print("unv",[b[0] for b in unv])
