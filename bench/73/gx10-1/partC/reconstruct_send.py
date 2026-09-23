"""Task 73 C: the quiet gate (read in the same call as the first request) and the arm RECONSTRUCTION sends.

Engine-direct on Tier A loopback. No session, no voice gateway, nothing synthesised.
"""
import argparse, datetime as dt, json, pathlib, sqlite3, sys, time
import httpx
SCR=pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/t73")
DB="/home/ryan/.local/share/hexapod/hexapod.db"; PID=1170953
SERVE_LINE="2026-09-23T01:53:05Z"   # docker logs qwen38-flash: "Application startup complete." 09-23 01:53:05
ENV={}
for kv in open(f"/proc/{PID}/environ","rb").read().split(b"\0"):
    if kv:
        k,_,v=kv.decode().partition("=")
        if k=="BRAIN_TIER_A_URL": ENV[k]=v
ROOT=ENV["BRAIN_TIER_A_URL"].rstrip("/").removesuffix("/v1")
COUNTERS={'q_cnt':'vllm:request_queue_time_seconds_count','p_cnt':'vllm:request_prefill_time_seconds_count',
          'i_cnt':'vllm:request_inference_time_seconds_count','success':'vllm:request_success_total',
          'ptc':'vllm:prompt_tokens_cached_total'}
def metrics(cl):
    t=cl.get(ROOT+"/metrics",timeout=20.0).text
    by={v:k for k,v in COUNTERS.items()}; o={}
    for line in t.splitlines():
        if not line or line[0]=='#': continue
        head,_,val=line.rpartition(' ')
        nm=head.split('{',1)[0]
        if nm in by:
            try: o[by[nm]]=o.get(by[nm],0.0)+float(val)
            except ValueError: pass
    return o
def iso(offset_s=0):
    return (dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=offset_s)).strftime('%Y-%m-%dT%H:%M:%SZ')

Q1=("SELECT r.run_id, r.state FROM runs r JOIN "
    "(SELECT run_id, MAX(id) mid FROM runs GROUP BY run_id) m ON r.id=m.mid "
    "WHERE r.run_id IN (SELECT run_id FROM runs WHERE ts>=?) "
    "AND r.state IN ('PENDING','STREAMING')")
Q1CTRL=("SELECT r.run_id, r.state FROM runs r JOIN "
        "(SELECT run_id, MAX(id) mid FROM runs GROUP BY run_id) m ON r.id=m.mid "
        "WHERE r.run_id IN (SELECT run_id FROM runs WHERE ts>=? AND ts<=?)")
Q2="SELECT run_id,ts,error FROM runs WHERE ts>=? AND state='ERROR' ORDER BY id"
Q2CTRL="SELECT count(*) FROM runs WHERE state='ERROR'"
NAIVE="SELECT count(*) FROM runs WHERE state IN ('PENDING','STREAMING')"

def gate(cl, verbose=True):
    c=sqlite3.connect(f"file:{DB}?mode=ro",uri=True)
    win=iso(-900)
    inflight=c.execute(Q1,(win,)).fetchall()
    errs=c.execute(Q2,(SERVE_LINE,)).fetchall()
    def engine_side(msg):
        m=(msg or "")
        if m.startswith(("AmbientAborted","AmbientHeld")): return False   # the priority system working
        import re as _re
        return ("TierUnavailable" in m or "ConnectError" in m or "ConnectTimeout" in m
                or "ReadError" in m or bool(_re.search(r"\b5\d\d\b", m)))
    eng=[e for e in errs if engine_side(e[2])]
    # the clause is driven once against a row that MUST close it:
    ctrl_shut=c.execute("SELECT count(*) FROM runs WHERE state='ERROR' AND error LIKE '%TierUnavailable%'").fetchone()[0]
    r=cl.get(ROOT+"/v1/models",timeout=20.0)
    models_ok=(r.status_code==200)
    if verbose:
        print(f"GATE at {iso()} (this box, date -u)")
        print(f"  clause 1 QUERY: {Q1}  param='{win}'  -> {len(inflight)} non-terminal: {inflight}")
        print(f"    control (must find rows) QUERY: {Q1CTRL} params=('2026-09-23T08:08:00Z','2026-09-23T08:09:30Z')"
              f" -> {c.execute(Q1CTRL,('2026-09-23T08:08:00Z','2026-09-23T08:09:30Z')).fetchall()}")
        print(f"    the WRONG shape, for contrast: {NAIVE} -> {c.execute(NAIVE).fetchone()[0]}")
        print(f"  clause 2 QUERY: {Q2}  param='{SERVE_LINE}' -> {len(errs)} ERROR rows, "
              f"{len(eng)} engine-side: {[(e[0],e[1],(e[2] or '')[:60]) for e in eng][:5]}")
        print(f"    control (must find rows) QUERY: {Q2CTRL} -> {c.execute(Q2CTRL).fetchone()[0]} ERROR rows all-time; "
              f"rows that MUST close clause 2 (TierUnavailable, all-time) = {ctrl_shut}, "
              f"engine_side() on one of them = {engine_side('TierUnavailable: tier a dropped the connection')}")
        print(f"  clause 3: GET /v1/models -> HTTP {r.status_code}"
              + (f"  served model: {[m['id'] for m in r.json().get('data',[])]}" if models_ok else ""))
    return (not inflight) and (not eng) and models_ok

def classify(text, calls):
    if calls: return "tool_call"
    t=(text or "").strip()
    low=t.lower()
    promise=any(p in low for p in ("give me a sec","let me pull","let me actually pull","hold on",
                                   "one sec","let me look","i'll look","i'll pull","let me check",
                                   "give me a moment","let me get","bear with"))
    return "promise" if promise else "answer"

def send(cl, body):
    m0=metrics(cl)
    text=""; calls=[]; usage=None; t0=time.monotonic()
    with cl.stream("POST", ROOT+"/v1/chat/completions", json=body, timeout=180.0) as r:
        if r.status_code!=200:
            return {"error":f"HTTP {r.status_code}", "body":r.read().decode()[:300]}
        for line in r.iter_lines():
            if not line.startswith("data:"): continue
            p=line[5:].strip()
            if not p or p=="[DONE]": continue
            o=json.loads(p)
            if o.get("usage"): usage=o["usage"]
            for ch in o.get("choices") or []:
                d=ch.get("delta") or {}
                if d.get("content"): text+=d["content"]
                for tc in d.get("tool_calls") or []:
                    i=tc.get("index",0)
                    while len(calls)<=i: calls.append({"name":"","args":""})
                    fn=tc.get("function") or {}
                    if fn.get("name"): calls[i]["name"]+=fn["name"]
                    if fn.get("arguments"): calls[i]["args"]+=fn["arguments"]
                if ch.get("finish_reason"): fin=ch["finish_reason"]
    m1=metrics(cl)
    d={k:round(m1.get(k,0)-m0.get(k,0),3) for k in COUNTERS}
    return {"ms":round((time.monotonic()-t0)*1000,1),"text":text,"calls":calls,
            "finish":locals().get("fin"),"usage":usage,"deltas":d,
            "clean":all(abs(d[k]-1)<1e-6 for k in ("q_cnt","p_cnt","i_cnt"))}

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--arms",default="arm0,arm1,arm2,arm3,arm4")
    ap.add_argument("--n",type=int,default=8); ap.add_argument("--max-attempts",type=int,default=16)
    a=ap.parse_args()
    out=[]
    with httpx.Client() as cl:
        first=True
        for arm in a.arms.split(","):
            body=json.load(open(SCR/f"{arm}.json"))
            kept=0; att=0
            while kept<a.n and att<a.max_attempts:
                if first:
                    ok=gate(cl)                      # same call as the first request
                    print("GATE OPEN" if ok else "GATE SHUT")
                    if not ok: print("stopping: gate shut"); return 2
                    first=False
                att+=1
                r=send(cl,body); r["arm"]=arm; r["attempt"]=att
                if r.get("error"): print(arm,att,"ERROR",r); continue
                r["class"]=classify(r["text"],r["calls"])
                if r["clean"]: kept+=1
                r["kept"]=r["clean"]
                u=r["usage"] or {}
                print(f"{arm} #{att} kept={r['clean']} {r['class']:9s} finish={r['finish']} "
                      f"prompt={u.get('prompt_tokens')} cached={(u.get('prompt_tokens_details') or {}).get('cached_tokens')} "
                      f"compl={u.get('completion_tokens')} d(q,p,i)=({r['deltas']['q_cnt']},{r['deltas']['p_cnt']},{r['deltas']['i_cnt']}) "
                      f"| {(r['calls'][0]['name'] if r['calls'] else r['text'][:70])!r}")
                out.append(r)
            print(f"--- {arm}: kept {kept}/{a.n} in {att} attempts ---")
        gate(cl)   # closing gate read
    import datetime as _dt
    fn=SCR/("arms-raw-"+a.arms.replace(",","_")+"-"+_dt.datetime.now().strftime("%H%M%S")+".json")
    json.dump(out,open(fn,"w"),indent=0)
    print("wrote",fn)
main()
