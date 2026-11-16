import json,datetime,sys
d=json.load(open(sys.argv[1]))
def e(ts): return datetime.datetime.fromisoformat(ts.replace('Z','+00:00')).timestamp()
def h(t): return datetime.datetime.utcfromtimestamp(t).strftime('%H:%M:%S')
voice=[e(t[1]) for t in d['turns'] if t[3] in ('voice','web')]
said_at=[e('2026-11-16T01:51:10.738Z')]
mutes=[(e('2026-11-16T04:23:33.068Z'),e('2026-11-16T04:25:20.736Z')),(e('2026-11-16T05:33:40.351Z'),e('2026-11-16T05:55:06.516Z'))]
WORDLESS={'ambient_gate','pause_after_speech'}
pres=[(e(t),ev) for t,ev in d['pres']]
def present(t):
    last=[ev for x,ev in pres if x<=t]
    return 'in' if last and last[-1]=='person.enter' else ('left' if last else '?')
op={f"op{o[0]}":o for o in d['open']}
F=[("A anti-static (his turns)","2026-11-16T01:31:37.070Z",9e9),
   ("B MTG engage (his turns)","2026-11-16T04:42:22.255Z",9e9),
   ("C VG verify (interest)","2026-11-16T05:01:07.130Z",9e9),
   ("D matte brand (his turn)","2026-11-16T05:36:23.977Z",9e9)]
for name,cts,_ in F:
    c=e(cts); p=0.0; last=None
    print(f"\n## {name}: item created {cts[11:19]}Z, value 6.0, best_moment attentive_episode")
    print("| opening (UTC) | kind | who | moment / offered | want (value+pressure) | dampers | floor (8 + said) | verdict (row's refusals) | Ryan (person.enter) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for ts,occ,ag,dec,ref,wel in d['init']:
        t=e(ts)
        if t<c or not occ.startswith('op'): continue
        o=op.get(occ); kind=o[2] if o else '?'
        if kind in WORDLESS: continue
        offered = ag>=9
        prev=[v for v in voice if v<=t]; since=(t-prev[-1]) if prev else None
        damp=22*(1-since/120) if since is not None and since<120 else 0.0
        mw=''
        for a,b in mutes:
            if a<=t<b: damp+=20; mw='+muted20'
            elif b<=t<b+1800: damp+=20; mw='+post_unmute20'
        said=sum(6*0.5**((t-s)/1800) for s in said_at if s<=t)
        floor=8+said
        rule=[k for k in (ref or {}) if k in ('resting','booting','asleep')]
        if not offered:
            v='not offered (moment any)'; want=''
        else:
            pd = p*0.5**((t-last)/300) if last is not None else 0.0
            want=6+pd
            if rule: v=f"{rule[0]} (rule)"
            elif want-damp<=0: v='no_drive'
            elif want-damp<=floor:
                v='cost'
                gap=0 if last is None else min(60,t-last)
                p=pd+0.02*gap; last=t
            else: v='act/posterior by welcome'
            want=f"{want:.2f}"
        print(f"| {ts[11:19]} | {kind} | {o[3] if o else ''} | {'attentive: offered' if offered else 'any: not due'} | {want} | {damp:.1f}{(' '+mw) if mw else ''} | {floor:.2f} | {v} ({ref}) | {present(t)} |")
