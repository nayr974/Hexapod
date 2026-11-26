import sqlite3, json, statistics as st, sys, datetime as dt
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True, timeout=60)
try: c.execute("pragma query_only=1")
except Exception as e: print("pragma", e)
days = sys.argv[1] if len(sys.argv)>1 else "7"
print("now", c.execute("select strftime('%Y-%m-%dT%H:%M:%SZ','now')").fetchone()[0], "window days", days)
def T(s): return dt.datetime.fromisoformat(s.replace("Z","+00:00")).timestamp()
since = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now',?)", (f"-{days} days",)).fetchone()[0]
pac = {}
for (j,) in c.execute("select json from ledger where source='gateway' and json_extract(json,'$.event')='decode_pacing' and ts > ?", (since,)):
    d=json.loads(j)
    if d.get("session_id")=="reachy": pac[d["run_id"]]=d
ahead=[]; ahead_cont=[]; spoke=[]; rows=0
for (j,) in c.execute("select json from ledger where source='gateway' and json_extract(json,'$.event')='turn_marks' and ts > ?", (since,)):
    d=json.loads(j)
    if d.get("session_id")!="reachy" or d.get("reason")!="audio_end": continue
    m=d.get("marks_ms") or {}; a=d.get("anchor_ts")
    if not a or m.get("last_audio") is None: continue
    fin=c.execute("select ts from runs where run_id=? and state='FINAL'", (d["run_id"],)).fetchone()
    if not fin: continue
    end_audio=T(a)+m["last_audio"]/1000.0
    lead=end_audio-T(fin[0])
    rows+=1
    ahead.append(lead)
    p=pac.get(d["run_id"])
    if p and p.get("requests",0)>=2:
        ahead_cont.append(lead); spoke.append(p.get("reply_spoken_chars") or 0)
def q(xs,p): xs=sorted(xs); return xs[min(len(xs)-1,int(p*len(xs)))]
for name,xs in (("written_ahead_of_last_audio_s(all FINAL)",ahead),("same, two-request replies",ahead_cont),("spoken_chars two-request",spoke)):
    if xs: print(f"{name}: n={len(xs)} p10={q(xs,.1):.2f} median={st.median(xs):.2f} p90={q(xs,.9):.2f}")
