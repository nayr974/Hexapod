#!/usr/bin/env python3
"""Underruns per 100 chunks split by what overlapped the reply's audio window.

READ-ONLY; reuses the extraction in bench/18/audit/30-sessions.py.
This is a contrast over the SAME turns, not a cause: it says only whether the
underrun rate of the replies that overlapped a thing differs from the replies
that did not, inside the same session.
"""
from __future__ import annotations
import importlib.util, pathlib
from datetime import timedelta
REPO=pathlib.Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location("s30",REPO/"bench/18/audit/30-sessions.py")
s30=importlib.util.module_from_spec(spec); spec.loader.exec_module(s30)
ov=s30.ov
out=[];W=out.append

def rate(rs):
    u=sum(r["underruns"] or 0 for r in rs); c=sum(r["chunks"] or 0 for r in rs)
    n=sum(1 for r in rs if r["pi"])
    return u,c,n,(100.0*u/c if c else None)

def line(lab,rs):
    u,c,n,p=rate(rs)
    bp=[r["behind_pct"] for r in rs if r["behind_pct"] is not None]
    fa=[r["eos_audio"] for r in rs if r["eos_audio"] is not None]
    W(f"| {lab} | {len(rs)} | {n} | {u} | {c} | {'-' if p is None else '%.2f'%p} | "
      f"{'-' if not bp else '%.0f'%s30.pctl(bp,.5)} | "
      f"{'-' if not fa else '%.2f'%(s30.pctl(fa,.5)/1000)} |")

EXTALL=[(a["lo"],a["hi"],"A") for a in s30.EXT["a"]]+[(a["lo"],a["hi"],"B") for a in s30.EXT["b"]]
TIER_A_AMB={"warm","history_summary","appraiser"}

W("# underruns per 100 chunks, split by what overlapped the reply's audio window")
W("# (`overlapped` = the reply's [end of speech, last audio] window intersects the thing)")
for i,s in enumerate(s30.sessions,1):
    if len(s)<10: continue
    W("");W(f"## S{i}  {s[0]['ts']:%H:%M:%S}Z .. {max((r['a1'] or r['ts']) for r in s):%H:%M:%S}Z  ({len(s)} turns)")
    W("");W("| subset | turns | with a Pi row | underruns | chunks | per 100 | behind p50 % | 1st audio p50 s |")
    W("|---|---|---|---|---|---|---|---|")
    line("all", s)
    ext=[r for r in s if r["a0"] and r["a1"] and any(ov(l,h,r["a0"],r["a1"]) for l,h,_ in EXTALL)]
    noext=[r for r in s if r not in ext]
    line("audio overlapped an EXTERNAL Tier A/B hit", ext)
    line("no external hit at the time", noext)
    amb=[]
    for r in s:
        if not (r["a0"] and r["a1"] and r["a1"]>r["a0"]): continue
        if any(g["_c"] in TIER_A_AMB and g.get("tier")=="a" and ov(g["_start"],g["_end"],r["a0"],r["a1"])
               for g in s30.gw): amb.append(r)
    line("audio straddled a brain AMBIENT Tier A call", amb)
    line("no ambient Tier A call at the time", [r for r in s if r not in amb])
    hs=[]
    for r in s:
        if not (r["a0"] and r["a1"] and r["a1"]>r["a0"]): continue
        if any(g["_c"]=="history_summary" and ov(g["_start"],g["_end"],r["a0"],r["a1"]) for g in s30.gw):
            hs.append(r)
    line("audio straddled a history_summary call", hs)
    pe=[]
    for r in s:
        if not (r["a0"] and r["a1"]): continue
        if any(ov(w0,w1,r["a0"],r["a1"]) for lab,w0,w1,url in s30.PARTE): pe.append(r)
    if pe:
        line("audio overlapped a Part E frame pull", pe)
        line("no Part E pull at the time", [r for r in s if r not in pe])
pathlib.Path(REPO/"bench/18/audit/51-contrast.txt").write_text("\n".join(out))
print("\n".join(out))
