import json,collections,bisect
from datetime import datetime
T=json.load(open('tt.json')); d=json.load(open('q899_out.json'))
P=lambda s: datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
def q(xs,p):
    xs=sorted(x for x in xs if x is not None)
    if not xs: return None
    k=(len(xs)-1)*p; f=int(k); return xs[f]+(xs[min(f+1,len(xs)-1)]-xs[f])*(k-f)
SL=0.5014
def norm(k): return 'now(time slot)' if k.startswith('hdr:Now') else k
rows=[]
for t in T:
    if t['unc'] is None or t['ttft'] is None: continue
    p,c=t['p'],t['c']; r=d['reqs'][t['run']]
    parts=r['parts']; keys=list(parts)
    pre=[k for k in keys if k not in('directive','his_words')]
    seq=[]  # (name,tokens) in prompt order for the tail
    for i,h in enumerate(r['hist_tok']): seq.append(('history_rows',h or 0))
    for k in pre: seq.append((norm(k),parts[k]))
    if 'directive' in parts: seq.append(('directive',parts['directive']))
    seq.append(('his_words',parts.get('his_words',0)))
    ovh=r['last_total']-sum(parts.values())
    seq.append(('template/separators',ovh+r['gen']))
    tail=sum(x for _,x in seq)
    head_end=p-tail
    attr=collections.Counter()
    if c<head_end:
        miss=head_end-c
        attr['head_block_remainder' if miss<1600 else 'head_miss(>=1 block)']+=miss
    pos=head_end
    for name,n in seq:
        lo,hi=pos,pos+n; pos=hi
        u=max(0,hi-max(lo,c)); 
        if u: attr[name]+=u
    present=collections.Counter()
    for name,n in seq: present[name]+=n
    rows.append(dict(run=t['run'],ts=t['ts'],unc=p-c,attr=dict(attr),present=dict(present),tail=tail,head_end=head_end,c=c,p=p,ttft=t['ttft'],ov=bool(t['ov']),hist_n=len(r['hist_tok']),sum_attr=sum(attr.values())))
json.dump(rows,open('attr.json','w'))
print('n',len(rows),'check sum==unc',sum(1 for x in rows if x['sum_attr']==x['unc']))
names=sorted({k for x in rows for k in list(x['attr'])+list(x['present'])})
print('%-26s %9s %9s %9s %9s %9s %8s'%('part','pres_p50','pres_mean','unc_mean','unc_p50','unc_p90','share'))
tot=sum(x['unc'] for x in rows)
for k in names:
    pr=[x['present'].get(k,0) for x in rows]; un=[x['attr'].get(k,0) for x in rows]
    print('%-26s %9.0f %9.1f %9.1f %9.0f %9.0f %7.1f%%'%(k,q(pr,.5),sum(pr)/len(pr),sum(un)/len(un),q(un,.5),q(un,.9),100*sum(un)/tot))
print('unc mean %.1f p50 %.0f p90 %.0f'%(tot/len(rows),q([x['unc'] for x in rows],.5),q([x['unc'] for x in rows],.9)))
print('tail p50',q([x['tail'] for x in rows],.5),'c > head_end (some tail cached):',sum(x['c']>x['head_end'] for x in rows),'head fully cached to block (miss<1600):',sum(x['c']>=x['head_end']-1599 for x in rows))
print('head_miss>=1600 n',sum('head_miss(>=1 block)' in x['attr'] for x in rows))
print('hist rows in tail p50',q([x['hist_n'] for x in rows],.5),'p90',q([x['hist_n'] for x in rows],.9))
