import sys,re; sys.path.insert(0,sys.argv[1])
from recon import *
SPK=re.compile(r"\b(repeat\w*|twice|three times|four times|five times|same (sentence|phrase|line|words|question|greeting)|(says?|asks?|said|asked|calls?|tells?)\b.*\bagain|in a row|stutter\w*|echo\w*)\b",re.I)
REP=re.compile(r"\b(again|repeat\w*|twice|three times|four times|five times|same (phrase|line|words|question|greeting|sentence)|keeps? (saying|asking)|in a row|echo\w*|stutter\w*|trails? off|cut(s|ting)? (himself )?off|unfinished|half[- ]sentence|mid-sentence|doubl\w*)\b",re.I)
def norm(s): return re.sub(r'[^a-z ]','',(s or '').lower()).strip()
o=open(D+'out/2b-non-events.txt','w')
def P(*a): print(*a,file=o)
res=collections.defaultdict(collections.Counter); ex=collections.defaultdict(list)
for r in TH:
    j=r['j']; per='post' if r['ts']>=CUT687 else 'pre'
    res[per]['passes']+=1
    cites=j.get('cites') or []
    sup_cited=[c for c in cites if c['table']=='turns' and TBYID.get(c['id'],{}).get('superseded_by') is not None]
    if sup_cited: res[per]['a pass started by a superseded fragment']+=1
    # repetition claim with a fragment pair in the exchange the pass saw
    if j.get('thought') and REP.search(j['thought']):
        res[per]['thoughts claiming a repeat/cut']+=1
        k=bisect.bisect_right(TEP,j['at'])
        win=[t for t in TS[max(0,k-32):k] if j['at']-ep(t['ts'])<=1800 and t['role']=='user' and t['source'] in ('voice','web')]
        frag=[t for t in win if t['superseded_by'] is not None]
        fragtxt=[norm(f['text']) for f in frag]
        pair=[f for f in frag if j['at']-ep(f['ts'])<=300 and f['superseded_by'] in TBYID and norm(f['text']) and norm(f['text']) in norm(TBYID[f['superseded_by']]['text'])]
        if pair and SPK.search(j['thought']) and per=='pre':
            res[per]['NON-EVENT CANDIDATES: a speech-repeat claim with a fragment and the row that replaced it, both shown, the fragment under 5 min old']+=1; ex[per].append((r['ts'][:19],j['kind'],j['strength'],j['thought'],[trunc(f['text'],60) for f in frag][:2]))
        if per=='post' and frag and SPK.search(j['thought']):
            res[per]['... with a fragment pair in its 30 min (filtered out of what it saw)']+=1; ex[per].append((r['ts'][:19],j['kind'],j['strength'],j['thought'],[trunc(f['text'],60) for f in frag][:2]))
    # overheard partials of the same utterance that is also his turn, in one pass
    his=[norm(TBYID[c['id']]['text']) for c in cites if c['table']=='turns' and c['kind']=='his_turn' and c['id'] in TBYID]
    ov=[norm(TBYID[c['id']]['text']) for c in cites if c['table']=='turns' and c['kind']=='overheard' and c['id'] in TBYID]
    if his and any(o_ and any(o_ in h or h in o_ for h in his) for o_ in ov):
        res[per]['a pass shown one utterance as both overheard and his turn (687 does not cover)']+=1
        if j.get('thought') and REP.search(j['thought']): res[per]['... and the thought claims a repeat']+=1; ex[per+'-ov'].append((r['ts'][:19],j['kind'],j['strength'],j['thought']))
for per in ('pre','post'):
    P(f"## {per}-687 (687 live {CUT687}Z)"); 
    for k,v in res[per].items(): P(f"  {k}: {v}" + (f" ({100*v/res[per]['passes']:.1f}% of passes)" if k!='passes' else ''))
    for e in ex[per][:60]: P("   ",e)
    P("  distinct thought texts among them:", len({e[3] for e in ex[per]}), "; of kind notice/feel/connect (not nothing):", sum(1 for e in ex[per] if e[1]!='nothing'))
    for e in ex[per+'-ov'][:8]: P("   ov:",e)
o.close()
