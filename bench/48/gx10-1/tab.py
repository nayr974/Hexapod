import sqlite3,json,datetime as dt,pickle
def P(s): return dt.datetime.fromisoformat(s.replace('Z','+00:00'))
D=pickle.load(open('/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/f2.pkl','rb'))
F,pairs=D['F'],D['pairs']
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
# runs: PENDING ts per run_id
RP={}; RT={}
for rid,ts,st in c.execute("SELECT run_id,ts,state FROM runs WHERE session_id='reachy' AND ts>='2026-09-18T16:32:00Z' ORDER BY ts"):
    if st=='PENDING': RP.setdefault(rid,P(ts))
    else: RT[rid]=(P(ts),st)
# first_audio per run from turn_marks
FA={}
for ts,j in c.execute("SELECT ts,json FROM ledger WHERE source='gateway' AND json_extract(json,'$.event')='turn_marks' AND ts>='2026-09-18T16:32:00Z'"):
    d=json.loads(j); rid=d.get('run_id'); m=d.get('marks_ms') or {}
    if not rid or d.get('reason')=='final' or not d.get('anchor_ts'): continue
    if m.get('first_audio') is None: continue
    t=P(d['anchor_ts'])+dt.timedelta(milliseconds=m['first_audio'])
    if rid not in FA or t<FA[rid]: FA[rid]=t
# user turn rows
UT=[(P(ts),i,txt,rid) for i,ts,txt,rid in c.execute("SELECT id,ts,text,run_id FROM turns WHERE session_id='reachy' AND role='user' AND source='voice' AND ts>='2026-09-18T16:32:00Z' ORDER BY ts")]
AT={}
for i,ts,txt,rid,so,ms in c.execute("SELECT id,ts,text,run_id,speech_outcome,spoken_ms FROM turns WHERE session_id='reachy' AND role='assistant' AND ts>='2026-09-18T16:32:00Z'"):
    AT[rid]=(so,ms,txt)
EV=[(P(ts),json.loads(j)) for ts,j in c.execute("SELECT ts,json FROM ledger WHERE source='gateway' AND json_extract(json,'$.event') IN ('run_aborted','speech_dropped') AND ts>='2026-09-18T16:32:00Z' ORDER BY ts")]
def admitted(f):
    """the user turn row admitted at/just after this final (within 1.2 s), else None -> coalesced/not admitted"""
    for t,i,txt,rid in UT:
        d=(t-f['final_d']).total_seconds()
        if -0.05<=d<=1.2: return (t,i,txt,rid)
    return None
for f in F: f['adm']=admitted(f)
rows=[p for p in pairs if p['cs'] is not None and p['cs']<2.0]
print("PAIRS with commit(n)->speech-start(n+1) < 2.0 s   n=%d  (of %d adjacent pairs, %d with a measurable start)\n"%(len(rows),len(pairs),sum(1 for p in pairs if p['cs'] is not None)))
for p in sorted(rows,key=lambda x:x['a']['final_d']):
    a,b=p['a'],p['b']
    for tag,f in (('A',a),('B',b)):
        adm=f['adm']
        rid=adm[3] if adm else None
        rep=AT.get(rid) if rid else None
        fa=FA.get(rid)
        print("  %s %s commit=%s  partial=%r  chars=%s"%(tag,f['final_d'].strftime('%H:%M:%S.%f')[:-3],f['commit_d'].strftime('%H:%M:%S.%f')[:-3],(f['partial'] or '')[:46],f['chars']))
        print("      admitted-> %s  turn=%r"%(rid,(adm[2] or '')[:70] if adm else None))
        print("      reply    -> outcome=%s spoken_ms=%s first_audio=%s"%(rep[0] if rep else 'NONE',rep[1] if rep else None,fa.strftime('%H:%M:%S.%f')[:-3] if fa else None))
    print("      GAP commit(A)->speechstart(B)=%.3fs   commit(A)->final(B)=%.3fs   B_before_A_first_audio=%s"%(
        p['cs'],(b['final_d']-a['commit_d']).total_seconds(),
        (FA.get(a['adm'][3]) is None) or (b['final_d']<FA[a['adm'][3]]) if a['adm'] else None))
    ev=[(t,d) for t,d in EV if a['commit_d']-dt.timedelta(seconds=0.2)<=t<=b['final_d']+dt.timedelta(seconds=1.5)]
    for t,d in ev:
        print("      EV %s %s run=%s %s heard=%r qd=%s"%(t.strftime('%H:%M:%S.%f')[:-3],d['event'],d.get('run_id'),d.get('why'),(d.get('heard_text') or '')[:36],d.get('queue_depth')))
    print()
