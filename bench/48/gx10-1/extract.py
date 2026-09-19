import sqlite3, json, datetime as dt
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
c=sqlite3.connect(DB,uri=True)
def T(s): return dt.datetime.strptime(s.replace('Z','+0000'),'%Y-%m-%dT%H:%M:%S.%f%z')
rows=c.execute("""SELECT id,ts,json FROM ledger WHERE source='gateway'
 AND json_extract(json,'$.event')='turn_marks' AND ts>='2026-09-18T16:32:00Z' ORDER BY ts""").fetchall()
out=[]
for i,ts,j in rows:
    d=json.loads(j)
    if d.get('reason')!='final': continue
    m=d.get('marks_ms') or {}
    a=d.get('anchor_ts')
    if not a: continue
    eos=T(a)
    sp=d.get('speaker') or {}
    turn=sp.get('turn') or [None,None]
    dur=(turn[1]-turn[0]) if turn[0] is not None and turn[1] is not None else None
    out.append(dict(lid=i, ts=ts, sess=d['session_id'], sock=d.get('socket_id'),
        eos=eos.isoformat(), commit_ms=m.get('commit'), final_ms=m.get('final'),
        commit_ts=(eos+dt.timedelta(milliseconds=m.get('commit') or 0)).isoformat(),
        final_ts=(eos+dt.timedelta(milliseconds=m.get('final') or 0)).isoformat(),
        chars=d.get('transcript_chars'), words=d.get('transcript_words'),
        run_id=d.get('run_id'), drive=d.get('drive'), driven=d.get('driven'),
        talk_dur=dur, turn_win=turn, mic_sec=(d.get('mic') or {}).get('seconds')))
json.dump(out,open('/home/ryan/Repos/Hexapod/bench/48/gx10-1/finals.json','w'),indent=0)
print("final turn_marks:",len(out))
from collections import Counter
print(Counter(o['sess'] for o in out))
print("with talk_dur:",sum(1 for o in out if o['talk_dur'] is not None))
