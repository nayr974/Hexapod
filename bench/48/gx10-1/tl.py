import sqlite3,json,sys,datetime as dt
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
a,b=sys.argv[1],sys.argv[2]
ev=[]
for i,ts,j in c.execute("SELECT id,ts,json FROM ledger WHERE source='gateway' AND ts>=? AND ts<=? ORDER BY ts",(a,b)):
    d=json.loads(j); e=d.get('event')
    if e in ('body.pose','body.rest','body.emotion','recall','history_reseed','decode_pacing','tool_loop','tts_trace','history_summary'): continue
    if e=='turn_marks':
        m=d.get('marks_ms') or {}
        ev.append((ts,'MARKS[%s] anchor=%s@%s run=%s chars=%s marks=%s'%(d.get('reason'),d.get('anchor'),d.get('anchor_ts','')[11:23],d.get('run_id'),d.get('transcript_chars'),{k:round(v,0) for k,v in m.items()})))
    elif e=='turn_cut':
        ev.append((ts,'TURN_CUT partial=%r commit_idx=%s recommits=%s reason=%s marks_id=%s'%(d.get('partial'),d.get('commit_index'),d.get('recommits'),d.get('reason'),d.get('turn_marks_id'))))
    elif e=='run_aborted':
        ev.append((ts,'RUN_ABORTED run=%s why=%s origin=%s streamed=%s heard=%r kind=%s while_speaking=%s'%(d.get('run_id'),d.get('why'),d.get('origin'),d.get('streamed'),d.get('heard_text'),d.get('heard_kind'),d.get('heard_while_speaking'))))
    elif e=='speech_dropped':
        ev.append((ts,'SPEECH_DROPPED run=%s role=%s why=%s qd=%s spoke=%s unspoken=%s clause=%s elapsed_ms=%s'%(d.get('run_id'),d.get('role'),d.get('why'),d.get('queue_depth'),d.get('spoke'),d.get('unspoken_chars'),d.get('speaking_clause_index'),d.get('speaking_elapsed_ms'))))
    else:
        ev.append((ts,'%s %s'%(str(e).upper(),json.dumps({k:v for k,v in d.items() if k not in ('event','session_id','ts')})[:160])))
for r in c.execute("SELECT ts,role,text,run_id,speech_outcome,spoken_ms FROM turns WHERE session_id='reachy' AND ts>=? AND ts<=? ORDER BY ts",(a,b)):
    ev.append((r[0],'TURN %-9s run=%s out=%s ms=%s %r'%(r[1],r[3],r[4],r[5],(r[2] or '')[:110])))
for r in c.execute("SELECT ts,run_id,state,ttft_ms,total_ms,gate,admission_priority FROM runs WHERE session_id='reachy' AND ts>=? AND ts<=? ORDER BY ts",(a,b)):
    ev.append((r[0],'RUN  %s %-9s ttft=%s total=%s prio=%s'%(r[1],r[2],r[3],r[4],r[6])))
for ts,s in sorted(ev): print(ts[11:23],s)
