#!/usr/bin/env python3
"""task 18 audit (2026-09-07): engine contention during Ryan's spoken sessions.

READ-ONLY.  Nothing is sent to the engines, the brain or the robot; the only
remote step was the read-only `journalctl` pull below, already done.

  store        ~/.local/share/hexapod/hexapod.db, opened `file:...?mode=ro`
  engine logs  ~/.local/state/hexapod/log/{tier-a-vllm,tier-b-vllm,tts-qwen3-vc,
               stt-nemo-speech}.log      (the units are StandardOutput=append:
               to these files, so `journalctl --user -u <engine>` is EMPTY)
  brain log    ~/.local/state/hexapod/log/brain.log
  Pi journal   ~/bench-archive/18/20260907-pi-journal-masked.txt
               (19.9 MB, too big for bench/ under the 5 MB rule; sha256 in
               bench/18/audit/20-pi-journal-masked.sha256), captured with
                 uv run python bench/10/pi_summary.py --ssh \
                     --since 2026-09-07T00:00:00Z --until 2026-09-07T04:30:00Z
               which masks `token=` AT CAPTURE (8 secrets masked, 0 left).

RYAN'S TURNS -- the rule bench/15/partD/20-ryan_turns.py established.  His
speech arrives on the robot's own persistent `CortexSttClient` socket, whose
`turn_marks` ledger rows carry `reason=final`, `drive=false`, `driven=false`
and `run_id=null`.  The harness (`bench/10/mic_feed.py`) dials `?drive=1`, so
harness turns are removed by run id first; a `turns` row is then Ryan's if the
nearest such mic row is within 500 ms.  Sessions = runs of his turns split on a
gap > 5 min.

TWO SHAPES IN THE STORE THAT ARE NOT WHAT THE BRIEF ASSUMED
  * there is no `turn_marks` TABLE; the rows are `ledger` rows with
    source='gateway' and json.event='turn_marks'.
  * `ledger` rows with source='model_gateway' are DOUBLE-ENCODED: the `json`
    column holds a JSON *string* whose content is the object.  A single
    json.loads() yields a str.

ENGINE ATTRIBUTION AND ITS LIMITS
  Tier A / Tier B.  The uvicorn access line carries a client port but NO
  timestamp.  vLLM's own `INFO 09-07 HH:MM:SS [loggers.py:310]` heartbeat is
  emitted every 10 s while the engine is not idle, so every access line is
  BRACKETED between the previous and the next timestamped line in the file
  (10 s wide for 1301 of 1419 Tier A completions).  The port is useless as an
  identity: 1301 distinct ports for 1419 Tier A completions, i.e. a fresh
  connection per request for the brain and for a test alike.

  The brain side is NOT taken from the model_gateway ledger, which has no row
  for /tokenize and whose ts is the call's END.  It is taken from brain.log,
  which carries one millisecond-stamped line per request the brain makes:
      2026-09-07 03:32:27,624 INFO  httpx: HTTP Request: POST
          http://127.0.0.1:8004/v1/chat/completions "HTTP/1.1 200 OK"
  An access line is brain-attributed when an unclaimed brain httpx line for the
  same port and path falls inside its bracket widened by the +/-2 s the brief
  allows.  VALIDATION: 0 of the brain's 1353 Tier A and 2 of its 498 Tier B
  chat lines fail to claim an access line, i.e. the brain's whole engine
  traffic is present in the engine logs, so the leftovers are real external
  requests and not a matching artefact.  (The ledger-based join, kept in
  bench/18/audit/10-engine_access.py, is 3x noisier and was discarded.)

  TTS.  Cannot be attributed at all.  ~/.local/state/hexapod/log/tts-qwen3-vc.log
  contains NO timestamp on any line (0 lines match \\d\\d:\\d\\d:\\d\\d), and every
  request is logged from 172.17.0.1 -- the docker bridge gateway -- so every
  host process, brain or test, presents the same address.  Neither the time nor
  the caller of a TTS request can be recovered from it.  Only whole-log counts
  are reported, and they are counts since the container started, not for a
  session window.
"""
from __future__ import annotations
import json, pathlib, re, sqlite3, sys
from datetime import datetime, timezone, timedelta

REPO = pathlib.Path(__file__).resolve().parents[3]
STORE = pathlib.Path.home()/".local/share/hexapod/hexapod.db"
LOGDIR = pathlib.Path.home()/".local/state/hexapod/log"
PIJOURNAL = pathlib.Path.home()/"bench-archive/18/20260907-pi-journal-masked.txt"
D0 = datetime(2026,9,7,tzinfo=timezone.utc)
D1 = datetime(2026,9,8,tzinfo=timezone.utc)
GAP_S, SLOP = 300.0, 2.0

sys.path.insert(0, str(REPO/"bench/10"))
import pi_summary  # noqa: E402

def iso(t):
    return None if not t else datetime.fromisoformat(str(t).replace("Z","+00:00"))
def pctl(vals,q):
    xs=sorted(v for v in vals if v is not None)
    return None if not xs else xs[max(1,min(len(xs),int(round(q*len(xs)+0.5))))-1]
def ov(a0,a1,b0,b1): return a0<b1 and a1>b0

# ------------------------------------------------------------------ store
con=sqlite3.connect(f"file:{STORE}?mode=ro",uri=True)
marks=[(iso(ts),json.loads(j)) for ts,j in con.execute(
    "select ts,json from ledger where source='gateway' "
    "and json_extract(json,'$.event')='turn_marks' "
    "and json_extract(json,'$.session_id')='reachy' and ts>=? and ts<? order by id",
    ("2026-09-07","2026-09-08"))]
mic=[(t,d) for t,d in marks if d.get("reason")=="final" and not d.get("driven")
     and not d.get("drive") and d.get("run_id") is None]
driven={d["run_id"]:d for t,d in marks if d.get("driven") and d.get("run_id")}
harness_runs={d["run_id"] for t,d in marks if d.get("drive") and d.get("run_id")}

runs={}
for run_id,state,ttft,total,gate in con.execute(
        "select run_id,state,ttft_ms,total_ms,gate from runs where session_id='reachy' "
        "and ts>=? and ts<? order by id",("2026-09-07","2026-09-08")):
    r=runs.setdefault(run_id,{}); r["state"]=state
    for k,v in (("ttft",ttft),("total",total),("gate",gate)):
        if v is not None: r[k]=v

gw=[]
for ts,j in con.execute("select ts,json from ledger where source='model_gateway' "
        "and ts>=? and ts<? order by id",("2026-09-07","2026-09-08")):
    d=json.loads(j)
    if isinstance(d,str): d=json.loads(d)      # double-encoded, see the header
    d["_end"]=iso(ts)
    d["_start"]=d["_end"]-timedelta(milliseconds=d.get("total_ms") or 0)
    d["_c"]=(d.get("tags") or {}).get("consumer")
    gw.append(d)

user_turns=list(con.execute("select ts,run_id,text from turns where session_id='reachy' "
        "and role='user' and ts>=? and ts<? order by id",("2026-09-07","2026-09-08")))
con.close()

ryan=[]; unattributed=[]
for ts,run_id,text in user_turns:
    t=iso(ts)
    if run_id in harness_runs: continue
    b=min(mic,key=lambda m:abs((m[0]-t).total_seconds()))
    dms=abs((b[0]-t).total_seconds()*1000.0)
    (ryan if dms<=500 else unattributed).append(
        dict(ts=t,run=run_id,text=(text or "").strip(),
             socket=b[1]["socket_id"],mic=b[1],pair_ms=dms))
sessions=[];cur=[]
for r in ryan:
    if cur and (r["ts"]-cur[-1]["ts"]).total_seconds()>GAP_S: sessions.append(cur);cur=[]
    cur.append(r)
if cur: sessions.append(cur)

pi={r["run_id"]:r for r in pi_summary.parse_journal(
        PIJOURNAL.read_text(encoding="utf-8",errors="replace"))}

for s in sessions:
    for r in s:
        m,d=r["mic"],driven.get(r["run"])
        eos=iso(m.get("anchor_ts")); attach=iso(d["anchor_ts"]) if d else None
        off=(attach-eos).total_seconds()*1000.0 if (eos and attach) else None
        ch=(d or {}).get("chain",{}); mm=(d or {}).get("marks_ms",{})
        plus=lambda v: None if (off is None or v is None) else off+v
        r["eos"]=eos
        r["eos_audio"]=plus(ch.get("eos_to_first_audio_ms"))
        r["audio_total"]=plus(mm.get("last_audio"))
        a0=eos or r["ts"]; r["a0"]=a0
        r["a1"]=a0 if r["audio_total"] is None else a0+timedelta(milliseconds=r["audio_total"])
        p=pi.get(r["run"]); r["pi"]=p is not None
        for k,src in (("underruns","underrun_chunks"),("chunks","chunks"),
                      ("behind","behind_ms"),("wall_s","wall_s"),("slow","slow"),
                      ("max_gap","max_gap_ms")):
            r[k]=(p or {}).get(src)
        r["behind_pct"]=(None if not p or not p.get("wall_s") else
                         100.0*(p.get("behind_ms") or 0)/(p["wall_s"]*1000.0))
        r["state"]=runs.get(r["run"],{}).get("state")

# ------------------------------------------------------------ engine logs
TS_RE=re.compile(r"INFO (\d\d)-(\d\d) (\d\d):(\d\d):(\d\d) \[")
ACC_RE=re.compile(r'INFO:\s+([\d.]+):(\d+) - "([A-Z]+) (\S+) [^"]*" (\d+)')
def access(path):
    lines=pathlib.Path(path).read_text(errors="replace").splitlines()
    st=[None]*len(lines)
    for i,l in enumerate(lines):
        m=TS_RE.search(l)
        if m: st[i]=datetime(2026,*(int(x) for x in m.groups()),tzinfo=timezone.utc)
    prev=[None]*len(lines);nxt=[None]*len(lines);c=None
    for i in range(len(lines)):
        if st[i]: c=st[i]
        prev[i]=c
    c=None
    for i in range(len(lines)-1,-1,-1):
        if st[i]: c=st[i]
        nxt[i]=c
    out=[]
    for i,l in enumerate(lines):
        a=ACC_RE.search(l)
        if not a or prev[i] is None or nxt[i] is None: continue
        if not (D0<=prev[i]<D1): continue
        out.append(dict(line=i+1,port=int(a.group(2)),method=a.group(3),
                        path=a.group(4),code=int(a.group(5)),lo=prev[i],hi=nxt[i]))
    return out
HX_RE=re.compile(r"^(2026-\d\d-\d\d [\d:,]+) INFO\s+httpx: HTTP Request: "
                 r"([A-Z]+) http://([\d.]+):(\d+)(\S*)")
hx=[]
for _l in (LOGDIR/"brain.log").read_text(errors="replace").splitlines():
    _m=HX_RE.match(_l)
    if not _m: continue
    _t=datetime.strptime(_m.group(1),"%Y-%m-%d %H:%M:%S,%f").replace(tzinfo=timezone.utc)
    if D0<=_t<D1: hx.append((_t,_m.group(2),int(_m.group(4)),_m.group(5)))

def split(acc,tier):
    """Attribute against the brain's OWN timestamped httpx lines, not the ledger.

    brain.log carries `httpx: HTTP Request: POST http://127.0.0.1:8000/... "200 OK"`
    for every request the brain makes, stamped to the millisecond.  It covers
    /tokenize too, which the ledger does not.  Validation: 0 brain Tier A lines
    and 2 brain Tier B lines fail to claim an access line, so the brain's whole
    engine traffic is present in the engine logs and the leftovers are real.
    """
    import bisect as _b
    port = 8000 if tier=="a" else 8004
    chat=sorted([a for a in acc if a["method"]=="POST" and a["path"]=="/v1/chat/completions"],
                key=lambda a:(a["hi"],a["lo"]))
    pts=sorted(t for t,m,p,pa in hx if p==port and pa=="/v1/chat/completions" and m=="POST")
    used=[False]*len(pts); ext=[]
    for a in chat:
        L=a["lo"].timestamp()-SLOP; H=a["hi"].timestamp()+SLOP
        i=_b.bisect_left(pts,datetime.fromtimestamp(L,timezone.utc)); hit=None
        while i<len(pts) and pts[i].timestamp()<=H:
            if not used[i]: hit=i; break
            i+=1
        if hit is None: ext.append(a)
        else: used[hit]=True
    other=[a for a in acc if not (a["method"]=="POST" and a["path"]=="/v1/chat/completions")]
    return chat,ext,[p for k,p in enumerate(pts) if not used[k]],other

ACC={t:access(LOGDIR/f"tier-{t}-vllm.log") for t in ("a","b")}
CHAT={};EXT={};ORPH={};OTHER={}
for t in ("a","b"): CHAT[t],EXT[t],ORPH[t],OTHER[t]=split(ACC[t],t)

# --------------------------------------------------------- brain.log yields
YIELD=re.compile(r"^(2026-09-07 [\d:,]+) INFO\s+brain\.(scheduler|turn\.engine|app|mind_loop\.appraise): (.*)$")
yields=[]
for line in (LOGDIR/"brain.log").read_text(errors="replace").splitlines():
    m=YIELD.match(line)
    if not m: continue
    t=datetime.strptime(m.group(1),"%Y-%m-%d %H:%M:%S,%f").replace(tzinfo=timezone.utc)
    msg=m.group(3)
    if "yield:" in msg or "aborted_for_voice" in msg: yields.append((t,msg))

# --------------------------------------------------------------- known runs
BRAIN_RESTARTS=[iso(x) for x in ("2026-09-07T00:05:20Z","2026-09-07T00:09:59Z",
    "2026-09-07T00:18:17Z","2026-09-07T00:36:17Z","2026-09-07T01:55:49Z",
    "2026-09-07T02:38:08Z","2026-09-07T02:54:45Z")]
LIVE08=[]
for p in sorted((REPO/"bench/08/live").glob("20260907T*")):
    n=p.name
    t=iso(f"{n[0:4]}-{n[4:6]}-{n[6:8]}T{n[9:11]}:{n[11:13]}:{n[13:15]}Z")
    kind=("test_model_gateway::test_live_smoke (1 chat completion on Tier A + 1 on Tier B)"
          if [f.name for f in p.iterdir()]==["gateway-live.txt"]
          else "tests/rules/test_context.py::test_live_* (Tier A /tokenize; the "
               "prelude-cache case also sends 1 chat completion)")
    LIVE08.append((t,kind))
PARTE=[]
for f in sorted((REPO/"bench/15/partE/runs").glob("*.summary.json")):
    d=json.loads(f.read_text())
    PARTE.append((d["label"],iso(d["started_utc"]),iso(d["ended_utc"]),d.get("url","")))
TASK16=(iso("2026-09-07T00:29:39Z"),iso("2026-09-07T00:43:00Z"))
PARTF6=[("bench/14 partF6 cancel probes",iso("2026-09-07T02:02:00Z"),iso("2026-09-07T02:06:30Z")),
        ("bench/14 partF6 cancel probes (late block)",iso("2026-09-07T04:20:00Z"),iso("2026-09-07T04:45:00Z"))]
PYTEST=[("bench/18/partA pytest.txt written (82 passed, 16 s)",iso("2026-09-07T04:09:54Z"),iso("2026-09-07T04:10:10Z")),
        ("bench/18/partC job-table + tests written",iso("2026-09-07T04:19:00Z"),iso("2026-09-07T04:19:30Z"))]
AMBIENT={"appraiser","history_summary","warm","mind.intent","recall","recall.write"}

out=[];W=out.append
W("# task 18 audit: engine contention during Ryan's spoken sessions, UTC 2026-09-07")
W(f"# generated {datetime.now(timezone.utc).isoformat(timespec='seconds')} by bench/18/audit/30-sessions.py")
W(f"# Ryan turns {len(ryan)}; harness run ids excluded {len(harness_runs)}; not attributable {len(unattributed)}")
for t in ("a","b"):
    W(f"# tier {t}: chat access lines {len(CHAT[t])}, brain httpx lines "
      f"{sum(1 for x in hx if x[2]==(8000 if t=='a' else 8004) and x[3]=='/v1/chat/completions')}, "
      f"EXTERNAL {len(EXT[t])}, brain lines with no access line {len(ORPH[t])}")
W("# TTS: not attributable -- no timestamp on any line, every client is the docker bridge 172.17.0.1")
W("")
rowsum=[]
for i,s in enumerate(sessions,1):
    t0=s[0]["ts"]; t1=max((r["a1"] or r["ts"]) for r in s)
    und=sum(r["underruns"] or 0 for r in s); chk=sum(r["chunks"] or 0 for r in s)
    per100=(100.0*und/chk) if chk else None
    joined=sum(1 for r in s if r["pi"])
    fa=[r["eos_audio"] for r in s]; bp=[r["behind_pct"] for r in s if r["behind_pct"] is not None]
    exta=[a for a in EXT["a"] if ov(a["lo"],a["hi"],t0,t1)]
    extb=[a for a in EXT["b"] if ov(a["lo"],a["hi"],t0,t1)]
    strad={}
    for r in s:
        if r["a0"] is None or r["a1"] is None or r["a1"]<=r["a0"]: continue
        for g in gw:
            if g["_c"] in (None,"turn") or g["_c"] not in AMBIENT: continue
            if ov(g["_start"],g["_end"],r["a0"],r["a1"]): strad.setdefault((g.get("tier"),g["_c"]),[]).append(g)
    yl=[(t,m) for t,m in yields if t0<=t<=t1]
    ycount={}
    for t,m in yl:
        k=("tts_cancel" if "(tts_cancel)" in m else
           "resumed audio.end" if "(audio.end)" in m else
           "resumed terminal final" if "terminal final" in m else
           "resumed terminal aborted" if "terminal aborted" in m else
           "held audio.start" if "held (audio.start)" in m else
           "held first token" if "held (first token" in m else
           "ambient call aborted for voice" if "aborted for a voice turn" in m else
           "aborted_for_voice (history_summary)" if "the summary of session" in m else
           "aborted_for_voice (appraiser)" if "appraiser: the call was aborted" in m else "other")
        ycount[k]=ycount.get(k,0)+1
    st={}
    for r in s: st[r["state"]]=st.get(r["state"],0)+1
    ev=[]
    for b in BRAIN_RESTARTS:
        if t0<=b<=t1: ev.append(f"brain restart {b:%H:%M:%S}Z")
    for l,kind in LIVE08:
        if t0<=l<=t1: ev.append(f"bench/08/live {l:%H:%M:%S}Z {kind}")
    for lab,w0,w1,url in PARTE:
        if ov(w0,w1,t0,t1):
            ev.append(f"Part E frame pull {lab} {w0:%H:%M:%S}-{w1:%H:%M:%S}Z "
                      f"({'link' if '192.168.88' in url else 'Wi-Fi'}; Pi debug API, no engine)")
    if ov(TASK16[0],TASK16[1],t0,t1):
        ev.append("task 16 depthai/colcon build 00:29:39-00:43Z -- CPU AND DOCKER ONLY, no engine traffic")
    for lab,w0,w1 in PARTF6+PYTEST:
        if ov(w0,w1,t0,t1): ev.append(f"{lab} {w0:%H:%M}-{w1:%H:%M}Z")
    W(f"## S{i}  {t0:%H:%M:%S}Z .. {t1:%H:%M:%S}Z  turns={len(s)}  "
      f"socket(s)={','.join(sorted({r['socket'] for r in s}))}")
    W(f"   joined to a Pi ws-speak summary: {joined}/{len(s)}  (a reply whose TTS was "
      f"cancelled writes no summary line)")
    W(f"   first audio (eos->1st audio): p50 {'-' if pctl(fa,.5) is None else '%.3f s'%(pctl(fa,.5)/1000)}"
      f"  p90 {'-' if pctl(fa,.9) is None else '%.3f s'%(pctl(fa,.9)/1000)}"
      f"  max {'-' if not [x for x in fa if x is not None] else '%.3f s'%(max(x for x in fa if x is not None)/1000)}")
    W(f"   underruns {und} / chunks {chk} = "
      f"{'-' if per100 is None else '%.2f per 100 chunks'%per100}")
    W(f"   behind, % of the reply's own wall: p50 {'-' if not bp else '%.1f'%pctl(bp,.5)}"
      f"  p90 {'-' if not bp else '%.1f'%pctl(bp,.9)}  max {'-' if not bp else '%.1f'%max(bp)}")
    W(f"   slow chunks {sum(r['slow'] or 0 for r in s)}; max_gap max "
      f"{max([r['max_gap'] or 0 for r in s],default=0)} ms; run states {st}")
    W(f"   brain yield markers in window: {ycount or '{}'}")
    W(f"   EXTERNAL Tier A chat hits: {len(exta)}"
      + ("" if not exta else "  " + ", ".join(f"{a['lo']:%H:%M:%S}-{a['hi']:%H:%M:%S}Z:{a['port']}" for a in exta)))
    W(f"   EXTERNAL Tier B chat hits: {len(extb)}"
      + ("" if not extb else "  " + ", ".join(f"{a['lo']:%H:%M:%S}-{a['hi']:%H:%M:%S}Z:{a['port']}" for a in extb)))
    for t in ("a","b"):
        byp={}
        for a in OTHER[t]:
            if ov(a["lo"],a["hi"],t0,t1): byp[a["method"]+" "+a["path"]]=byp.get(a["method"]+" "+a["path"],0)+1
        W(f"   Tier {t.upper()} non-chat access lines in window (brain or probe, not separable): {byp or '{}'}")
    W("   EXTERNAL TTS hits: NOT DETERMINABLE (tts-qwen3-vc.log has no timestamps and one client address)")
    W("   brain ambient calls straddling a reply's audio window:")
    if not strad: W("      none")
    for (tier,c),gs in sorted(strad.items(),key=lambda kv:-len(kv[1])):
        durs=[g.get("total_ms") for g in gs if g.get("total_ms") is not None]
        errs={}
        for g in gs:
            if g.get("error"): errs[g["error"]]=errs.get(g["error"],0)+1
        W(f"      tier {tier} / {c}: n={len(gs)} priority={sorted({g.get('priority') for g in gs})} "
          f"total_ms p50={'-' if not durs else '%.0f'%pctl(durs,.5)} max={'-' if not durs else '%.0f'%max(durs)} "
          f"aborted/errored={sum(1 for g in gs if g.get('error'))} {errs}")
    W(f"   other activity in window: {ev or ['none']}")
    W("")
    rowsum.append(dict(i=i,t0=t0,t1=t1,n=len(s),joined=joined,und=und,chk=chk,per100=per100,
        fa50=pctl(fa,.5),bp50=(pctl(bp,.5) if bp else None),exta=len(exta),extb=len(extb),
        strad={f"{k[1]}":len(v) for k,v in strad.items()},yc=ycount,st=st,ev=ev))
W("## unattributed turns (not a harness run id, no mic turn_marks row within 500 ms)")
for u in unattributed:
    W(f"   {u['ts']:%H:%M:%S}Z {u['run']} nearest mic row {u['pair_ms']:.0f} ms  \"{u['text'][:60]}\"")
W("")
W("## every bench/08/live run today")
for t,k in LIVE08: W(f"   {t:%H:%M:%S}Z  {k}")
W("")
W("## brain restarts today (journalctl --user -u brain.service)")
for b in BRAIN_RESTARTS: W(f"   {b:%H:%M:%S}Z")
pathlib.Path(REPO/"bench/18/audit/31-sessions.txt").write_text("\n".join(out))
json.dump(rowsum,open(REPO/"bench/18/audit/32-session-summary.json","w"),indent=1,default=str)
print("\n".join(out))
