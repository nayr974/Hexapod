"""Which frame-selection rule reproduces C.4's clips? Three candidates."""
import json, os, sys, hashlib
sys.path.insert(0,'/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import build_clip
ARCH=os.path.expanduser('~/bench-archive/31/34-c3-enter-dwell-leave')
ROWS=[json.loads(l) for l in open(f'{ARCH}/manifest.jsonl')]
HAVE=[r for r in ROWS if r.get('file')]
ref=json.load(open('/home/ryan/Repos/Hexapod/bench/53/gx10-1/C4/clips.json'))
IV=0.5
def rd(r): return open(f"{ARCH}/{r['file']}",'rb').read()

def rule_nearest(off,n=8):
    return [(min(HAVE,key=lambda x:abs(x['t']-(off+k*IV)))) for k in range(n)]

def rule_walk_from_offset(off,n=8):
    out=[];last=None
    for r in HAVE:
        if r['t']<off: continue
        if last is None or r['t']-last>=IV:
            out.append(r); last=r['t']
        if len(out)==n: break
    return out

def rule_push_from_zero(off,n=8):
    kept=[];last=None
    for r in HAVE:                      # ClipBuffer.push_jpeg replayed from t=0
        if last is None or r['t']-last>=IV:
            kept.append(r); last=r['t']
    out=[r for r in kept if r['t']>=off][:n]
    return out

for name,rule in [('nearest-to-target',rule_nearest),
                  ('walk-from-offset',rule_walk_from_offset),
                  ('push_jpeg-from-0',rule_push_from_zero)]:
    hits=0; detail=[]
    for i,off in enumerate([2,10,18,26,34,42],start=1):
        rs=rule(float(off))
        if len(rs)<8: detail.append(f'scene-{i}:only {len(rs)}'); continue
        c=build_clip([(r['t'],rd(r)) for r in rs],fps=2.0,max_edge=960)
        sha=hashlib.sha256(c.mp4).hexdigest()
        ok = sha==ref[f'scene-{i}-f8']['sha256']
        hits+=ok
        detail.append(f"scene-{i}:{'OK' if ok else 'no'}(t0={rs[0]['t']:.6f},b={len(c.mp4)})")
    print(f'{name:20s} {hits}/6  ' + ' '.join(detail))
