import json,collections,datetime,sys
R=json.load(open('items_binned.json'))
T654=datetime.datetime(2026,11,27,1,17,tzinfo=datetime.timezone.utc).timestamp()
out={}
def cnt(f,rows): return dict(collections.Counter(f(x) for x in rows).most_common())
born_after=[x for x in R if x['born'] and x['born']>=T654]
out['n_items']=len(R); out['n_items_born_after_654']=len(born_after)
out['by_kind']=cnt(lambda x:x['kind'],R); out['by_kind_after']=cnt(lambda x:x['kind'],born_after)
out['by_faculty']=cnt(lambda x:x['faculty'],R); out['by_faculty_after']=cnt(lambda x:x['faculty'],born_after)
def endc(x):
    e=x['end']; return 'withdrawn' if e.startswith('withdrawn') else ('merged' if e.startswith('merged') else e)
out['by_end']=cnt(endc,R); out['by_end_after']=cnt(endc,born_after)
out['by_end_detail']=cnt(lambda x:x['end'],R)
out['by_bin']=cnt(lambda x:x['bin'],R)
B=[x for x in R if not x['after654']]; A=[x for x in R if x['after654']]
out['minted_before']=len(B); out['minted_after']=len(A)
bins=['answerable','vague','system words','near-duplicate','about itself','stale']
out['bin_share']={b:{'before':[sum(1 for x in B if x['bin']==b),round(100*sum(1 for x in B if x['bin']==b)/len(B),1)],'after':[sum(1 for x in A if x['bin']==b),round(100*sum(1 for x in A if x['bin']==b)/len(A),1)]} for b in bins}
out['bin_by_faculty']={f:dict(collections.Counter(x['bin'] for x in R if x['faculty']==f)) for f in out['by_faculty']}
ages=collections.defaultdict(list)
for x in R:
    if x['age_h'] is not None: ages[x['kind']].append(x['age_h'])
out['median_age_h_by_kind']={k:sorted(v)[len(v)//2] for k,v in ages.items()}
out['creates_total']=sum(x['creates'] for x in R)
out['items_created_more_than_5x']=sum(1 for x in R if x['creates']>5)
out['loom_stored_subject_is_key']=sum(1 for x in R if x['origin']=='topic' and x['subject'].startswith('curiosity '))
json.dump(out,open('counts.json','w'),indent=1)
print(json.dumps(out,indent=1))
