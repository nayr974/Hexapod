import json,re,collections,sys
R=json.load(open('items.json'))
# goal 'found' names from state: map to title via why
import gzip
A=json.loads(gzip.decompress(open('pull.json.gz','rb').read()))
why={}
for it in A['state']['mind.agenda']['json']['items']:
    m=re.match(r"you looked something up for (.*) and want to tell him",it.get('why',''))
    if m: why[it['subject']]=m.group(1)
for x in R:
    if x['name'].startswith('found ') and x['name'] in why: x['name']='finding of goal: '+why[x['name']]
MOM=r"\s\|\s|\|\s*(noticed|quiet_settled|any|attentive_episode)\b|^(noticed|any|quiet_settled)\s*\||\bquiet_settled\b"
SYS=r"\bthe (robot|user|human|subject)\b|\brobot's\b|speaker_\d|my_curiosity|activity-talking|\(r\d+\)|\bthat row\b|conversation store|recall tool|Relation R|\bloom\b|\banchors\b|retrieval|ASR\b|fact about Ryan|in my record|in the record"
SELF=r"^I (misinterpreted|am misattributing|constructed|have been treating|cannot identify)|\bmy (own )?(internal|dozing|doze|cycles|confusion|failure|brains|clock|score|next obs)|^The robot|^Why did I|speech recognition failed|the mind's drift|^The (persistent|rhythm|way he|doze|relentless|empty desk|shirtless|persistent cycle|ambiguity|correction|conversation|mention|unfinished|phrase)|Ryan's pride in the robot|^He is distracted and not ready"
def toks(s): return set(w for w in re.findall(r"[a-z]{4,}",s.lower().replace("finding of goal:","").replace("for the first time i've seen. what was that about?","")))
def vague(x):
    n=x['name'].strip()
    if x['origin'] in ('notice',): return True
    if x['origin']=='expectation' or n=='(unresolved ref)': return True
    if re.search(r"[A-Za-z']$",n) and x['origin'] in ('topic','curiosity') and len(n)<70 and '?' not in n and not n[0].isupper(): return True
    if n in ('For T?',) or n.endswith(("tool's","the large ones","| next")): return True
    if x['origin']=='topic' and x['faculty']=='subconscious WONDER': return True
    if x['faculty']=='page cards' and '?' not in n: return True
    if x['origin']=='connect' and not re.search(r"\b(I|me|my)\b",n) : return True
    if x['origin']=='preoccupation' or x['faculty']=='preoccupation': return True
    return False
MAP=json.load(open('oldidx_ref.json'))
OV={}
for b,ids in {'vague':[8,59,95,96,187,239,312,340,413,425,427,432,487,512,256,314,319,324,328,330,358,363,482,507,9,39,56,67,82,100,158,159,184,359,440,484,129,479],
 'about itself':[13,11,86,152,238,245,258,343,344,361,368,423,449,453,492,493,381,389,52,174,192,210,91],
 'answerable':[50,63,78,87,106,138,162,166,206,213,226,334,350,353,362,433,434,436,445,460,489,510,523,546,14,253,229],
 'stale':[90,354,394,411,428,467]}.items():
    for i in ids: OV[MAP[str(i)]]=b
STALE=set()
seen=[]
out=[]
for i,x in enumerate(R):
    n=x['name']; t=toks(n); b=None
    for (j,y,ty) in ([] if n=='(unresolved ref)' else seen):
        if y['end_ts'] and x['born'] and y['end_ts']<x['born']-2*86400: continue
        if y['name']=='(unresolved ref)': continue
        if n==y['name'] or (min(len(t),len(ty))>=4 and len(t&ty)/min(len(t),len(ty))>=0.7):
            b='near-duplicate'; x['dup_of']=j; break
    seen.append((i,x,t))
    if b: pass
    elif x['ref'] in OV: b=OV[x['ref']]
    elif re.search(MOM,n) or re.search(SYS,n,re.I): b='system words'
    elif re.search(SELF,n): b='about itself'
    elif vague(x): b='vague'
    elif i in STALE: b='stale'
    else: b='answerable'
    x['bin']=b; x['i']=i
json.dump(R,open('items_binned.json','w'))
c=collections.Counter(x['bin'] for x in R); print(c)
for b in c:
    print('=====',b)
    for x in R:
        if x['bin']==b: print(x['i'],x['origin'][:5],'|',x['name'][:120])
