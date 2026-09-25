import json, statistics as st
from collections import defaultdict
rows=json.load(open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/final_rows.json"))
def s(v):
    v=sorted(v)
    if not v: return "n=0"
    def q(p): return v[min(len(v)-1,int(round((len(v)-1)*p)))]
    return "n=%d mean=%.2f p50=%.2f p90=%.2f max=%.2f"%(len(v),st.mean(v),q(.5),q(.9),v[-1])
print("== per-day, n and raw values ==")
hdr="day  wakes | A enter->mint | B mint->delivered | C delivered->audio | D audio->heard | E2E enter->heard"
print(hdr)
for day in sorted({r['day'] for r in rows}):
    dr=[r for r in rows if r['day']==day]
    A=[r['t_mint']-r['t_open'] for r in dr if r.get('same_epoch')]
    B=[r['t_del']-r['t_mint'] for r in dr if 't_del' in r and r.get('spoke')==1]
    C=[r['t_audio']-r['t_del'] for r in dr if 't_audio' in r]
    D=[r['fa_heard_ms']/1000 for r in dr if 't_heard' in r]
    E=[r['t_heard']-r['t_open'] for r in dr if r.get('same_epoch') and 't_heard' in r]
    F=[r['t_audio']-r['t_open'] for r in dr if r.get('same_epoch') and 't_audio' in r]
    print(f"{day} n={len(dr)}")
    print("   A  ", [round(x,2) for x in sorted(A)])
    print("   B  ", [round(x,2) for x in sorted(B)])
    print("   C  ", [round(x,2) for x in sorted(C)])
    print("   D  ", [round(x,3) for x in sorted(D)])
    print("   E2E(enter->audio)", [round(x,2) for x in sorted(F)])
    print("   E2E(enter->heard)", [round(x,2) for x in sorted(E)])
print()
print("== totals ==")
print(" A", s([r['t_mint']-r['t_open'] for r in rows if r.get('same_epoch')]))
print(" B spoke=1", s([r['t_del']-r['t_mint'] for r in rows if 't_del' in r and r.get('spoke')==1]))
print(" B all", s([r['t_del']-r['t_mint'] for r in rows if 't_del' in r]))
print(" C", s([r['t_audio']-r['t_del'] for r in rows if 't_audio' in r]))
print(" C1 del->attach", s([r['t_attach']-r['t_del'] for r in rows if 't_attach' in r]))
print(" C2 attach->clause", s([r['t_clause']-r['t_attach'] for r in rows if 't_clause' in r]))
print(" C3 clause->audio", s([r['t_audio']-r['t_clause'] for r in rows if 't_audio' in r]))
print(" D", s([r['fa_heard_ms']/1000 for r in rows if 't_heard' in r]))
print(" E2E enter->audio", s([r['t_audio']-r['t_open'] for r in rows if r.get('same_epoch') and 't_audio' in r]))
print(" E2E enter->heard", s([r['t_heard']-r['t_open'] for r in rows if r.get('same_epoch') and 't_heard' in r]))
print(" mint->audio", s([r['t_audio']-r['t_mint'] for r in rows if 't_audio' in r]))
print(" mint->heard", s([r['t_heard']-r['t_mint'] for r in rows if 't_heard' in r]))
E=[r['t_heard']-r['t_open'] for r in rows if r.get('same_epoch') and 't_heard' in r]
print(" E2E enter->heard raw:", [round(x,2) for x in sorted(E)])
