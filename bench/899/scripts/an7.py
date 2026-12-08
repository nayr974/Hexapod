import json,collections,bisect
from datetime import datetime
P=lambda s: datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
T={t['run']:t for t in json.load(open('tt.json'))}; A={x['run']:x for x in json.load(open('attr2.json'))}
d=json.load(open('q899_out.json'))
def q(xs,p):
    xs=sorted(x for x in xs if x is not None)
    if not xs: return None
    k=(len(xs)-1)*p; f=int(k); return xs[f]+(xs[min(f+1,len(xs)-1)]-xs[f])*(k-f)
gw=d['gw']
for g in gw: g['end']=P(g['ts']); g['start']=g['end']-(g['tot'] or 0)/1000
warm=sorted([g for g in gw if g['cons']=='warm'],key=lambda g:g['end'])
wend=[g['end'] for g in warm]
turns=sorted(T.values(),key=lambda t:t['start'])
# all his-turn tier-a rows (reachy) for "previous turn end"
his=sorted([g for g in gw if g['cons']=='turn' and g['sess']=='reachy'],key=lambda g:g['end'])
hend=[g['end'] for g in his]
rows=[]
for t in turns:
    a=A.get(t['run']); 
    if not a: continue
    i=bisect.bisect_left(hend,t['start'])-1
    prev_end=hend[i] if i>=0 else None
    j=bisect.bisect_left(wend,t['start'])-1
    lw=warm[j] if j>=0 else None
    ok_warm_after_prev = lw is not None and prev_end is not None and lw['end']>prev_end and lw['err'] is None
    rows.append((a['attr'].get('history_rows',0),ok_warm_after_prev,(t['start']-prev_end) if prev_end else None, lw, t, a))
for flag in (True,False):
    L=[r for r in rows if r[1]==flag]
    print('warm completed since prev his-turn row =',flag,'n',len(L),'hist_unc mean %.0f p50 %.0f p90 %.0f'%(sum(r[0] for r in L)/len(L),q([r[0] for r in L],.5),q([r[0] for r in L],.9)), 'gap_s p50 %.1f'%q([r[2] for r in L],.5))
# head misses: causes
R=[r for r in d['reseeds'] if r.get('session_id')=='reachy']; rts=sorted(P(r['ts']) for r in R)
boots=sorted(P(b['ts']) for b in d['boots'] if b['event']=='brain_started')
prev_tools=None
miss=[]
for _,_,_,lw,t,a in rows:
    hm=a['attr'].get('head_miss(>=1 block)',0)
    if hm:
        k=bisect.bisect_left(rts,t['start'])-1; b=bisect.bisect_left(boots,t['start'])-1
        miss.append(dict(ts=t['ts'],miss=hm,since_reseed_s=round(t['start']-rts[k],1) if k>=0 else None,since_boot_s=round(t['start']-boots[b]) if b>=0 else None,
            warm_sys_same=(lw['sys']==t['sys']) if lw else None, warm_err=lw['err'] if lw else None, warm_age_s=round(t['start']-lw['end'],1) if lw else None, ttft=t['ttft']))
for m in miss: print(m)
# tools changes between consecutive his turns
tc=0; prev=None
for t in sorted(T.values(),key=lambda t:t['start']):
    if prev and t['tools_sha']!=prev: tc+=1
    prev=t['tools_sha']
print('tools_sha changes between consecutive answered turns',tc)
# turns whose sys sha differs from last warm before them
diff=[(a['attr'].get('head_miss(>=1 block)',0)>0, a['attr'].get('head_block_remainder',0)) for _,_,_,lw,t,a in rows if lw and lw['sys']!=t['sys']]
print('turns with sys sha != last warm sys sha:',len(diff),'of',len(rows),'of which head_miss',sum(x[0] for x in diff))
json.dump(miss,open('head_miss.json','w'))
