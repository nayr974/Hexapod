import pickle,datetime as dt
D=pickle.load(open('/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/f2.pkl','rb'))
F,pairs=D['F'],D['pairs']
chain=[];cur=[]
for p in pairs:
    ok = p['cs'] is not None and p['cs']<2.0
    if ok:
        if not cur: cur=[p['a'],p['b']]
        elif cur[-1] is p['a']: cur.append(p['b'])
        else: chain.append(cur); cur=[p['a'],p['b']]
    else:
        if cur: chain.append(cur); cur=[]
if cur: chain.append(cur)
print("chains (consecutive finals each <2.0 s speech-start gap):")
from collections import Counter
print(Counter(len(ch) for ch in chain))
for ch in chain:
    if len(ch)>=3:
        print("\n RUN of %d, %s .. %s"%(len(ch),ch[0]['final_d'].strftime('%H:%M:%S'),ch[-1]['final_d'].strftime('%H:%M:%S')))
        for f in ch: print("    %s  %-46r chars=%s"%(f['final_d'].strftime('%H:%M:%S.%f')[:-3],(f['partial'] or '')[:44],f['chars']))
