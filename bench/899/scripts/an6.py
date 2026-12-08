import json,collections
T={t['run']:t for t in json.load(open('tt.json'))}; A=json.load(open('attr.json'))
def q(xs,p):
    xs=sorted(x for x in xs if x is not None)
    if not xs: return None
    k=(len(xs)-1)*p; f=int(k); return xs[f]+(xs[min(f+1,len(xs)-1)]-xs[f])*(k-f)
a,b=345.4,0.5014
for x in A:
    t=T[x['run']]; x['res']=t['ttft']-a-b*x['unc']; x['ovl']=t['ov']
idle=[x['res'] for x in A if not x['ovl']]; busy=[x for x in A if x['ovl']]
print('residual idle n %d p50 %.0f mean %.0f p90 %.0f'%(len(idle),q(idle,.5),sum(idle)/len(idle),q(idle,.9)))
print('residual busy n %d p50 %.0f mean %.0f p90 %.0f'%(len(busy),q([x['res'] for x in busy],.5),sum(x['res'] for x in busy)/len(busy),q([x['res'] for x in busy],.9)))
# by consumer: any overlap
N=len(A)
cons=collections.defaultdict(list); only=collections.defaultdict(list); atstart=collections.Counter(); ovms=collections.defaultdict(list)
for x in busy:
    names={o['name'] for o in x['ovl']}
    for n in names: cons[n].append(x['res'])
    if len(names)==1: only[next(iter(names))].append(x['res'])
    for o in x['ovl']:
        if o['at_start']: atstart[o['name']]+=1
        ovms[o['name']].append(o['overlap_ms'])
print('%-24s %5s %6s %7s %7s %7s | %5s %7s %7s | %8s'%('consumer','turns','%turns','res_p50','res_p90','resSum','only','only50','only90','ovl_p50'))
for n,L in sorted(cons.items(),key=lambda kv:-len(kv[1])):
    o=only.get(n,[])
    print('%-24s %5d %5.1f%% %7.0f %7.0f %7.0f | %5d %7s %7s | %8.0f'%(n,len(L),100*len(L)/N,q(L,.5),q(L,.9),sum(L),len(o),'%.0f'%q(o,.5) if o else '-', '%.0f'%q(o,.9) if o else '-',q(ovms[n],.5)))
print('in flight at submit:',dict(atstart))
# preempt/abort of overlapping
print('overlap rows by aborted_by/err:',collections.Counter((o['name'],o['ab'],o['err']) for x in busy for o in x['ovl']).most_common(15))
json.dump(A,open('attr2.json','w'))
