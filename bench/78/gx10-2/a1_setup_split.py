#!/usr/bin/env python3
"""Task 78 A.1: split the ~106 ms setup-before-generation into its three steps.

Results 72 B.1 measured 105.8-110.4 ms between lock acquisition and the first
codec chunk, flat at every chunk_size, on every request. The stand-in's wrapper
now times the three calls that make it up, in place, with call sites and counts
unchanged (a1-setup-timing.patch).

Runs against the STAND-IN on 127.0.0.1:8014 only. The live voice is not touched.
"""
import json, pathlib, re, subprocess, sys, time, urllib.request
sys.path.insert(0, str(pathlib.Path("bench/72/gx10-2").resolve()))
from bench_chunk_size import TierBSampler  # noqa
URL="http://127.0.0.1:8014/v1/audio/speech"
CLAUSES=pathlib.Path("bench/72/clauses.txt")
OUT=pathlib.Path("bench/78/gx10-2")

def speak(text):
    req=urllib.request.Request(URL,
        data=json.dumps({"model":"tts-1","input":text,"voice":"ref_voice",
                         "response_format":"pcm"}).encode(),
        headers={"Content-Type":"application/json"}, method="POST")
    t0=time.perf_counter(); first=None; n=0
    with urllib.request.urlopen(req, timeout=180) as r:
        while True:
            b=r.read(4096)
            if not b: break
            if first is None: first=time.perf_counter()
            n+=len(b)
    return {"first_byte_ms":round((first-t0)*1000,1),
            "last_byte_ms":round((time.perf_counter()-t0)*1000,1),"pcm_bytes":n}

def logs(since):
    o=subprocess.run(["docker","logs","qwen3-tts-standin"],capture_output=True,text=True)
    all_=(o.stdout+o.stderr).splitlines()
    return all_[since:], len(all_)

SETUP=re.compile(r"tts\.setup rid=(\w+) at=(\S+) seed_ms=([\d.]+) split_ms=([\d.]+) vcp_ms=([\d.]+) vcp_calls=(\d+) segments=(\d+) total_ms=([\d.]+)")
LOCK=re.compile(r"tts\.lock_acquired rid=(\w+) .* lock_wait_ms=([\d.]+)")
CH0=re.compile(r"tts\.chunk rid=(\w+) .* idx=0 .* prefill_ms=([\d.]+) decode_ms=([\d.]+) .* since_accept_ms=([\d.]+)")

def main():
    clauses=[c for c in CLAUSES.read_text().splitlines() if c.strip()]
    n0=len(logs(0)[0])
    rows=[]
    print(f"  {len(clauses)} clauses, stand-in :8014, back to back")
    for i,c in enumerate(clauses):
        before=logs(0)[1]
        cli=speak(c)
        new,_=logs(before)
        row={"i":i+1,"chars":len(c),**cli}
        for ln in new:
            m=SETUP.search(ln)
            if m: row.update(seed_ms=float(m.group(3)),split_ms=float(m.group(4)),
                             vcp_ms=float(m.group(5)),vcp_calls=int(m.group(6)),
                             segments=int(m.group(7)),setup_total_ms=float(m.group(8)))
            m=LOCK.search(ln)
            if m: row["lock_wait_ms"]=float(m.group(2))
            m=CH0.search(ln)
            if m: row.update(prefill_ms=float(m.group(2)),chunk0_decode_ms=float(m.group(3)),
                             first_chunk_ms=float(m.group(4)))
        if "first_chunk_ms" in row and "setup_total_ms" in row:
            row["unaccounted_ms"]=round(row["first_chunk_ms"]-row["prefill_ms"]
                                        -row["chunk0_decode_ms"]-row["setup_total_ms"],3)
        rows.append(row)
        print(f"    {i+1:>2}/12 {len(c):>3}ch  seed {row.get('seed_ms'):>7} split {row.get('split_ms'):>7} "
              f"vcp {row.get('vcp_ms'):>8} (x{row.get('vcp_calls')})  setup {row.get('setup_total_ms'):>8}  "
              f"first_chunk {row.get('first_chunk_ms')}")
    (OUT/"A1-rows.json").write_text(json.dumps(rows,indent=2)+"\n")
    import statistics as st
    ok=[r for r in rows if "setup_total_ms" in r]
    print()
    for k in ("seed_ms","split_ms","vcp_ms","setup_total_ms","unaccounted_ms"):
        v=[r[k] for r in ok if k in r]
        if v: print(f"  {k:>16}  p50 {st.median(v):>9.3f}  min {min(v):>9.3f}  max {max(v):>9.3f}")
    return 0
sys.exit(main())
