#!/usr/bin/env python3
"""B.7d: the openings that actually occur in Ryan's traffic.

B.7c tested leading whitespace, an em dash and a trailing ellipsis. gx10-1's read
of 1,091 live texts puts all three at ZERO occurrences, so they bound the head
but cannot explain the 236 ms first-clause penalty. These are the shapes that do
open his replies: a greeting, a bare name, and a connective.

Adds speech RATE -- characters per second of NON-SILENT audio -- because clause 0
is reported steeper per character as well as longer in fixed cost, and that is
articulation, which silence measurements alone cannot see.
"""
import json, math, pathlib, sys, time, wave, array, hashlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bench_chunk_size import api_key, speak, TierBSampler, OUT, VOICES, utc
SR=24000; FRAME=SR*10//1000
ARCHIVE=pathlib.Path.home()/"bench-archive/72/b7d"; ARCHIVE.mkdir(parents=True,exist_ok=True)
BASE="I checked the back room and everything there is where you left it."
VARIANTS=[("plain",BASE),
          ("greeting-led","Hey, Ryan. "+BASE),
          ("name-led","Ryan, "+BASE),
          ("connective-led","So, "+BASE)]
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
sampler=TierBSampler(OUT/"B7d-tierb-1hz.tsv"); sampler.start(); time.sleep(2)
rows=[]
print(f"  START {utc()}  chunk_size {json.loads(VOICES.read_text())['ref_voice']['chunk_size']}")
try:
    for name,txt in VARIANTS:
        cli,pcm=speak(txt,key,want_pcm=True)
        idle,ns=sampler.idle_between(cli["wall_start"],cli["wall_end"])
        a=array.array('h'); a.frombytes(pcm); fr=frames_db(a)
        l50,t50=lt(fr,-50.0); l40,t40=lt(fr,-40.0)
        dur=len(a)/SR; voiced=dur-l50/1000-t50/1000
        k=l40//10
        p=ARCHIVE/f"b7d-{name}.wav"
        with wave.open(str(p),"wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
        rows.append({"variant":name,"text_chars":len(txt),"audio_s":round(dur,3),
                     "lead_ms_50":l50,"trail_ms_50":t50,"lead_ms_40":l40,
                     "voiced_s":round(voiced,3),
                     "chars_per_voiced_s":round(len(txt)/voiced,2),
                     "exact_zero_first600ms":sum(1 for s in a[:SR*600//1000] if s==0),
                     "onset_first50ms_db":[round(d,1) for d in fr[k:k+5]],
                     "first_byte_ms":cli["first_byte_ms"],"tierb_idle":idle,
                     "wav":str(p),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
        r=rows[-1]
        print(f"    {name:>16} {len(txt):>4}ch audio {dur:>6.2f}s lead50 {l50:>4} trail50 {t50:>4} "
              f"voiced {voiced:>5.2f}s rate {r['chars_per_voiced_s']:>6.2f} ch/s idle {idle}")
finally:
    sampler.stop.set(); sampler.join(timeout=5); sampler.write()
    (OUT/"B7d-rows.json").write_text(json.dumps(rows,indent=2)+"\n")
    print(f"  END {utc()}")
b=[r for r in rows if r["variant"]=="plain"][0]
print(f"\n  against plain: head {b['lead_ms_50']} ms, rate {b['chars_per_voiced_s']} ch/s")
for r in rows:
    if r["variant"]!="plain":
        print(f"    {r['variant']:>16}: head {r['lead_ms_50']:>4} ({r['lead_ms_50']-b['lead_ms_50']:+d} ms)   "
              f"rate {r['chars_per_voiced_s']:>6.2f} ({r['chars_per_voiced_s']-b['chars_per_voiced_s']:+.2f} ch/s)")
