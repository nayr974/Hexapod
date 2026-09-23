import json, math, pathlib, sys, time, wave, array, hashlib
sys.path.insert(0, str(pathlib.Path("bench/72/gx10-2").resolve()))
from bench_chunk_size import api_key, speak, TierBSampler, OUT, VOICES, utc
SR=24000; FRAME=SR*10//1000
ARCHIVE=pathlib.Path.home()/"bench-archive/72/b7c"; ARCHIVE.mkdir(parents=True, exist_ok=True)
BASE="I checked the back room and everything there is where you left it."
VARIANTS=[
 ("plain",              BASE),
 ("leading-space-nl",   " \n"+BASE),
 ("filler-emdash",      "Okay, — "+BASE),
 ("trailing-ellipsis",  BASE[:-1]+"…"),
]
def frames_db(a):
    out=[]
    for i in range(0,len(a)-FRAME+1,FRAME):
        seg=a[i:i+FRAME]; r=math.sqrt(sum(float(s)*s for s in seg)/len(seg))
        out.append(-120.0 if r<=0 else 20*math.log10(r/32768.0))
    return out
def lt(fr,thr):
    l=0
    for d in fr:
        if d<thr: l+=1
        else: break
    t=0
    for d in reversed(fr):
        if d<thr: t+=1
        else: break
    return l*10,t*10
key=api_key()
sampler=TierBSampler(OUT/"B7c-tierb-1hz.tsv"); sampler.start(); time.sleep(2)
rows=[]
print(f"  START {utc()}  chunk_size {json.loads(VOICES.read_text())['ref_voice']['chunk_size']}")
try:
    for name,txt in VARIANTS:
        cli,pcm=speak(txt,key,want_pcm=True)
        idle,ns=sampler.idle_between(cli["wall_start"],cli["wall_end"])
        a=array.array('h'); a.frombytes(pcm); fr=frames_db(a)
        l50,t50=lt(fr,-50.0); l40,t40=lt(fr,-40.0)
        z=sum(1 for s in a[:SR*600//1000] if s==0)
        k=l40//10
        p=ARCHIVE/f"b7c-{name}.wav"
        with wave.open(str(p),"wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
        rows.append({"variant":name,"chars":len(txt),"repr":repr(txt[:24]),
                     "audio_s":round(len(a)/SR,3),"lead_ms_50":l50,"trail_ms_50":t50,
                     "lead_ms_40":l40,"trail_ms_40":t40,"exact_zero_first600ms":z,
                     "onset_first50ms_db":[round(d,1) for d in fr[k:k+5]],
                     "first_byte_ms":cli["first_byte_ms"],"tierb_idle":idle,
                     "wav":str(p),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
        r=rows[-1]
        print(f"    {name:>18} {r['chars']:>4}ch audio {r['audio_s']:>6.2f}s  lead50 {l50:>4}  trail50 {t50:>4}  lead40 {l40:>4}  zeros {z:>6}  idle {idle}")
finally:
    sampler.stop.set(); sampler.join(timeout=5); sampler.write()
    (OUT/"B7c-rows.json").write_text(json.dumps(rows,indent=2)+"\n")
    print(f"  END {utc()}")
base=[r for r in rows if r["variant"]=="plain"]
if base:
    b=base[0]["lead_ms_50"]
    print(f"\n  against plain ({b} ms head):")
    for r in rows:
        if r["variant"]!="plain":
            print(f"    {r['variant']:>18}: {r['lead_ms_50']:>4} ms  ({r['lead_ms_50']-b:+d} ms)")
