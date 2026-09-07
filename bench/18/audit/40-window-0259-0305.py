#!/usr/bin/env python3
"""The planning session's verbatim sub-question: 02:59-03:05Z, and the tables.

READ-ONLY.  Reuses bench/18/audit/30-sessions.py by import (it writes its own
outputs on import; that is intentional -- one extraction, two renderings).
"""
from __future__ import annotations
import importlib.util, pathlib, sys
from datetime import datetime, timezone

REPO=pathlib.Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location("s30",REPO/"bench/18/audit/30-sessions.py")
s30=importlib.util.module_from_spec(spec); spec.loader.exec_module(s30)

def iso(x): return datetime.fromisoformat(x.replace("Z","+00:00"))
W0,W1=iso("2026-09-07T02:59:00Z"),iso("2026-09-07T03:05:00Z")
out=[];W=out.append

turns=[r for s in s30.sessions for r in s if W0<=r["ts"]<W1]
und=sum(r["underruns"] or 0 for r in turns); chk=sum(r["chunks"] or 0 for r in turns)
fa=[r["eos_audio"] for r in turns]
bp=[r["behind_pct"] for r in turns if r["behind_pct"] is not None]
st={}
for r in turns: st[r["state"]]=st.get(r["state"],0)+1
W("# 02:59:00Z - 03:05:00Z, the window the planning session named")
W(f"turns (Ryan, session reachy): {len(turns)}")
W(f"joined to a Pi ws-speak summary: {sum(1 for r in turns if r['pi'])}")
W(f"underruns {und} / chunks {chk} = {'-' if not chk else '%.2f per 100 chunks'%(100.0*und/chk)}")
W(f"first audio p50 {'-' if s30.pctl(fa,.5) is None else '%.3f s'%(s30.pctl(fa,.5)/1000)}"
  f"  p90 {'-' if s30.pctl(fa,.9) is None else '%.3f s'%(s30.pctl(fa,.9)/1000)}")
W(f"behind %% of reply wall: p50 {'-' if not bp else '%.1f'%s30.pctl(bp,.5)} max {'-' if not bp else '%.1f'%max(bp)}")
W(f"run states {st}")
W("")
for t in ("a","b"):
    e=[a for a in s30.EXT[t] if s30.ov(a["lo"],a["hi"],W0,W1)]
    W(f"EXTERNAL Tier {t.upper()} chat hits in 02:59-03:05Z: {len(e)}")
    for a in e: W(f"   {a['lo']:%H:%M:%S}-{a['hi']:%H:%M:%S}Z port {a['port']} -> {a['code']}")
    o={}
    for a in s30.OTHER[t]:
        if s30.ov(a["lo"],a["hi"],W0,W1): o[a["method"]+" "+a["path"]]=o.get(a["method"]+" "+a["path"],0)+1
    W(f"   Tier {t.upper()} non-chat access lines in window: {o or '{}'}")
W("EXTERNAL TTS engine hits in 02:59-03:05Z: NOT DETERMINABLE "
  "(tts-qwen3-vc.log has no timestamp on any line; every client is 172.17.0.1, the docker bridge)")
W("")
strad={}
for r in turns:
    if r["a0"] is None or r["a1"] is None or r["a1"]<=r["a0"]: continue
    for g in s30.gw:
        if g["_c"] in (None,"turn") or g["_c"] not in s30.AMBIENT: continue
        if s30.ov(g["_start"],g["_end"],r["a0"],r["a1"]): strad.setdefault((g.get("tier"),g["_c"]),[]).append(g)
W("brain ambient calls straddling a reply's audio window in 02:59-03:05Z:")
for (tier,c),gs in sorted(strad.items(),key=lambda kv:-len(kv[1])):
    durs=[g.get("total_ms") for g in gs if g.get("total_ms") is not None]
    errs={}
    for g in gs:
        if g.get("error"): errs[g["error"]]=errs.get(g["error"],0)+1
    W(f"   tier {tier} / {c}: n={len(gs)} priority={sorted({g.get('priority') for g in gs})} "
      f"total_ms p50={'-' if not durs else '%.0f'%s30.pctl(durs,.5)} max={'-' if not durs else '%.0f'%max(durs)} "
      f"aborted={sum(1 for g in gs if g.get('error'))} {errs}")
yl=[(t,m) for t,m in s30.yields if W0<=t<=W1]
yc={}
for t,m in yl:
    k=("tts_cancel" if "(tts_cancel)" in m else "resumed audio.end" if "(audio.end)" in m else
       "resumed terminal final" if "terminal final" in m else
       "resumed terminal aborted" if "terminal aborted" in m else
       "held audio.start" if "held (audio.start)" in m else
       "held first token" if "held (first token" in m else
       "ambient aborted for voice" if "aborted for a voice turn" in m else
       "aborted_for_voice (history_summary)" if "the summary of session" in m else
       "aborted_for_voice (appraiser)" if "appraiser: the call was aborted" in m else "other")
    yc[k]=yc.get(k,0)+1
W(f"brain yield markers: {yc}")
W("")
W("other activity overlapping 02:59-03:05Z:")
ev=[]
for b in s30.BRAIN_RESTARTS:
    if W0<=b<=W1: ev.append(f"brain restart {b:%H:%M:%S}Z")
for l,k in s30.LIVE08:
    if W0<=l<=W1: ev.append(f"bench/08/live {l:%H:%M:%S}Z {k}")
for lab,w0,w1,url in s30.PARTE:
    if s30.ov(w0,w1,W0,W1):
        ev.append(f"Part E frame pull {lab} {w0:%H:%M:%S}-{w1:%H:%M:%S}Z "
                  f"({'link' if '192.168.88' in url else 'Wi-Fi'}; the Pi's debug API, no engine)")
if s30.ov(*s30.TASK16,W0,W1): ev.append("task 16 build (CPU/docker only)")
for lab,w0,w1 in s30.PARTF6+s30.PYTEST:
    if s30.ov(w0,w1,W0,W1): ev.append(lab)
for e in ev or ["none"]: W("   "+e)
W("")
W("Nearest brain restart before this window: 02:54:45Z (2 turns before the window opens).")

# ------------------------------------------------------------ the tables
W("");W("");W("# per-session table")
W("")
W("| session | window (UTC) | turns | joined | underruns/100 chunks | 1st audio p50 | behind p50 % | "
  "ext Tier A | ext Tier B | ext TTS | ambient straddles (by consumer) | tts_cancel |")
W("|---|---|---|---|---|---|---|---|---|---|---|---|")
for i,s in enumerate(s30.sessions,1):
    t0=s[0]["ts"]; t1=max((r["a1"] or r["ts"]) for r in s)
    und=sum(r["underruns"] or 0 for r in s); chk=sum(r["chunks"] or 0 for r in s)
    fa=[r["eos_audio"] for r in s]; bp=[r["behind_pct"] for r in s if r["behind_pct"] is not None]
    ea=len([a for a in s30.EXT["a"] if s30.ov(a["lo"],a["hi"],t0,t1)])
    eb=len([a for a in s30.EXT["b"] if s30.ov(a["lo"],a["hi"],t0,t1)])
    strad={}
    for r in s:
        if r["a0"] is None or r["a1"] is None or r["a1"]<=r["a0"]: continue
        for g in s30.gw:
            if g["_c"] in (None,"turn") or g["_c"] not in s30.AMBIENT: continue
            if s30.ov(g["_start"],g["_end"],r["a0"],r["a1"]): strad.setdefault(g["_c"],[]).append(g)
    sc=", ".join(f"{k} {len(v)}" for k,v in sorted(strad.items(),key=lambda kv:-len(kv[1])))
    tc=sum(1 for t,m in s30.yields if t0<=t<=t1 and "(tts_cancel)" in m)
    W(f"| S{i} | {t0:%H:%M:%S}-{t1:%H:%M:%S} | {len(s)} | {sum(1 for r in s if r['pi'])} | "
      f"{'-' if not chk else '%.2f'%(100.0*und/chk)} ({und}/{chk}) | "
      f"{'-' if s30.pctl(fa,.5) is None else '%.2f s'%(s30.pctl(fa,.5)/1000)} | "
      f"{'-' if not bp else '%.0f'%s30.pctl(bp,.5)} | {ea} | {eb} | n/d | {sc or 'none'} | {tc} |")
pathlib.Path(REPO/"bench/18/audit/41-window-and-tables.txt").write_text("\n".join(out))
print("\n".join(out))
