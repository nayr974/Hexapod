#!/usr/bin/env python3
"""Task 53 F.2: build the six clips allocated to step (2), offsets 6/14/22/30/38/46.

THE SELECTION RULE IS VALIDATED, NOT ASSUMED.  Three candidate rules were run
against C.4's own offsets; only 'walk-from-offset' reproduces all six of
C4/clips.json's sha256 byte for byte (and those reproduce task 50's render
manifest).  'nearest-to-target' produced clips of the CORRECT SHAPE -- 960x540,
8 frames -- from DIFFERENT frames, which no downstream check would have caught.
The control is re-run here so the record carries it.

Building spends nothing: no engine, no tower, no cache.  Clips live on /dev/shm.
"""
import hashlib, json, os, sys
sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import build_clip

ARCH = os.path.expanduser('~/bench-archive/31/34-c3-enter-dwell-leave')
ROWS = [json.loads(l) for l in open(f'{ARCH}/manifest.jsonl')]
HAVE = [r for r in ROWS if r.get('file')]     # 'unchanged' rows are 304s, no file
IV = 0.5                                      # 2.0 fps

def pick(offset, n=8):
    """ClipBuffer.push_jpeg's decimation (sev.py:617) walked forward from offset."""
    out, last = [], None
    for r in HAVE:
        if r['t'] < offset:
            continue
        if last is None or r['t'] - last >= IV:
            out.append(r); last = r['t']
        if len(out) == n:
            break
    return out

def build(name, offset, outdir):
    rs = pick(offset)
    assert len(rs) == 8, f'{name}: only {len(rs)} frames'
    clip = build_clip([(r['t'], open(f"{ARCH}/{r['file']}", 'rb').read()) for r in rs],
                      fps=2.0, max_edge=960)
    path = f'{outdir}/{name}.mp4'
    open(path, 'wb').write(clip.mp4)
    return {'offset_s': offset, 'first_frame_t': rs[0]['t'],
            'frame_ts': [r['t'] for r in rs], 'bytes': len(clip.mp4),
            'sha256': hashlib.sha256(clip.mp4).hexdigest(), 'path': path,
            'width': clip.width, 'height': clip.height, 'fps': clip.fps,
            'n_frames': len(clip.frames)}

os.makedirs('/dev/shm/t53f2/control', exist_ok=True)
ref = json.load(open('/home/ryan/Repos/Hexapod/bench/53/gx10-1/C4/clips.json'))
print('=== CONTROL: C.4 offsets must reproduce C4/clips.json ===')
ctl = True
for i, off in enumerate([2, 10, 18, 26, 34, 42], start=1):
    g = build(f'scene-{i}-f8', float(off), '/dev/shm/t53f2/control')
    e = ref[f'scene-{i}-f8']
    ok = g['sha256'] == e['sha256'] and g['bytes'] == e['bytes']
    ctl &= ok
    print(f"  {'PASS' if ok else 'FAIL'} scene-{i}-f8  {g['bytes']} B  {g['sha256'][:16]}")
print('CONTROL 6/6:', ctl)
for f in os.listdir('/dev/shm/t53f2/control'):
    os.unlink(f'/dev/shm/t53f2/control/{f}')
os.rmdir('/dev/shm/t53f2/control')
if not ctl:
    sys.exit('builder does not reproduce C.4 -- refusing to build')

print('\n=== F.2 clips: offsets 6,14,22,30,38,46 ===')
out = {}
for i, off in enumerate([6, 14, 22, 30, 38, 46], start=1):
    r = build(f'f2-{i}-f8', float(off), '/dev/shm/t53f2')
    out[f'f2-{i}-f8'] = r
    print(f"  f2-{i}-f8 off={off:>3}s t0={r['first_frame_t']:.6f} {r['width']}x{r['height']} "
          f"n={r['n_frames']} {r['bytes']} B  {r['sha256'][:16]}")

# a constant is a fault until shown otherwise
shas = {k: v['sha256'] for k, v in out.items()}
assert len(set(shas.values())) == 6, f'duplicate clips: {shas}'
# none of my six may collide with any of the TWELVE SPENT clips
spent = {v['sha256'] for v in ref.values()}
clash = set(shas.values()) & spent
assert not clash, f'collides with a spent C.4 clip: {clash}'
shapes = {(v['width'], v['height'], v['n_frames'], v['fps']) for v in out.values()}
print('distinct:', len(set(shas.values())), '/6   collides with spent:', len(clash),
      '  shapes:', shapes)
json.dump(out, open('/dev/shm/t53f2/clips.json', 'w'), indent=1)
print('wrote /dev/shm/t53f2/clips.json')
