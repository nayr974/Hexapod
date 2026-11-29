import sys; sys.path.insert(0,sys.argv[1])
from moodrep import *
o=open(D+'out/5-per-kind.txt','w')
def P(*a): print(*a,file=o)
NOT=json.load(open(D+'noticed_rows.json'))
car=collections.Counter(n['ledger_id'] for n in NOT); usedc=collections.Counter(n['ledger_id'] for n in NOT if n['used'])
sub={a['ref']:a for a in applied if a['src']=='subconscious'}
def K(j): return 'filed' if j.get('filed') else j['kind']
rows=collections.defaultdict(lambda: collections.Counter())
fv=collections.defaultdict(float); totfv=sum(abs(a['dv']) for a in applied)
for r in TH:
    j=r['j']; k=K(j); e=j.get('effect') or {}
    c=rows[k]; c['n']+=1
    if e.get('feel'): c['feel']+=1
    if (e.get('attention') or {}).get('opening'): c['opening']+=1
    if 'wonder' in e and e['wonder'].get('action') in ('added','reinforced'): c['curiosity']+=1
    if car.get(r['id']): c['carried']+=1; c['carried_runs']+=car[r['id']]
    if usedc.get(r['id']): c['used']+=1
    if r['id'] in sub: fv[k]+=abs(sub[r['id']]['dv'])
bins=[l.rstrip('\n').split('\t') for l in open(D+'out/bins.tsv')]
idx={x['idx']:x for x in json.load(open(D+'out/2-sample-index.json'))}
TH_by={r['id']:r for r in TH}
bk=collections.defaultdict(collections.Counter)
for b in bins:
    i=int(b[0][1:]); r=TH_by[idx[i]['id']]; bk[K(r['j'])][b[1]]+=1
P("kind n share | raised a feeling | |fast valence| moved since 627 (share of all replayed) | openings | curiosities | Just-noticed carried (runs) / used | SAMPLE: faithful / sampled, and the bins")
for k in ('notice','feel','connect','wonder','mull','filed','nothing'):
    c=rows[k]; b=bk[k]; ns=sum(b.values())
    P(f"{k} {c['n']} {100*c['n']/len(TH):.1f}% | {c['feel']} | {fv[k]:.2f} ({100*fv[k]/totfv:.1f}%) | {c['opening']} | {c['curiosity']} | {c['carried']} ({c['carried_runs']}) / {c['used']} | {b['faithful']}/{ns} {dict(b)}")
# strong that moved nothing; weak that moved a lot
P("\n## strong thoughts (strength >= 7, unfiled) that moved nothing: no feeling, no opening, no curiosity, never carried in a reply")
strong=[r for r in TH if r['j']['strength']>=7 and not r['j'].get('filed')]
nm=[r for r in strong if not (r['j'].get('effect') or {}).get('feel') and not ((r['j'].get('effect') or {}).get('attention') or {}).get('opening') and not car.get(r['id'])]
P(len(strong),"strong;",len(nm),"moved nothing", dict(collections.Counter(r['j']['kind'] for r in nm)))
for r in nm[:12]: P("  ",r['ts'][:19],r['j']['kind'],r['j']['strength'],r['j']['thought'], (r['j'].get('effect') or {}).get('attention'))
P("strong that opened the gate:", sum(1 for r in strong if ((r['j'].get('effect') or {}).get('attention') or {}).get('opening')), "; of those, acts:", "see 4b")
P("\n## weak thoughts (strength <= 3, or filed) whose push moved fast valence by 0.10 or more (since 627)")
weak=[(sub[r['id']]['dv'],r) for r in TH if r['id'] in sub and (r['j']['strength']<=3 or r['j'].get('filed')) and abs(sub[r['id']]['dv'])>=0.10]
P(len(weak),"of",sum(1 for r in TH if r['id'] in sub and (r['j']['strength']<=3 or r['j'].get('filed'))),"weak pushes; filed among them:",sum(1 for _,r in weak if r['j'].get('filed')))
for dv,r in sorted(weak,key=lambda x:-abs(x[0]))[:12]: P("   %+.3f %s %s%s %s | %s"%(dv,r['ts'][:19],r['j']['kind'],'/filed:'+r['j']['filed'] if r['j'].get('filed') else '',r['j'].get('feeling'),r['j']['thought']))
P("\n## filed thoughts that still raised a feeling (keep_feeling): %d of %d filed; their |fast valence| since 627: %.2f (%.1f%% of the subconscious's)"%(sum(1 for r in TH if r['j'].get('filed') and (r['j'].get('effect') or {}).get('feel')),sum(1 for r in TH if r['j'].get('filed')),fv['filed'],100*fv['filed']/sum(fv.values())))
o.close()
