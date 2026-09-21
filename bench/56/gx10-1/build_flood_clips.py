#!/usr/bin/env python3
"""Task 56 item 4: build DISTINCT, never-sent clips for the describe flood.

Run under the perception overlay (cv2 lives there, not in the workspace venv):

    /home/ryan/venvs/perception-faces/bin/python \
        bench/56/gx10-1/build_flood_clips.py --count 120 --out /var/tmp/t56-clips

WHY BUILD, NOT REUSE. The only staged clips on this box (`/var/tmp/t53-clips/`,
offsets 4..44) are all SPENT on Tier A per `bench/53/clip-ledger.md` (54 D.3),
and a repeated clip hits the engine's multimodal cache, which is a lighter load
than production (ledger, "Why this is a ledger and not a probe"). The flood
runs ~25-30 describes per arm at SEV's 7 s cadence, so it needs that many clips
that no record shows sent.

THE CLIP IS THE PRODUCTION SHAPE, BUILT BY THE PRODUCTION BUILDER.
`perception.sev.build_clip(fps=2.0, max_edge=960)` over results 53 F.2's
validated walk-from-offset picker (`bench/53/gx10-1/F2/build_clips.py::pick`,
copied verbatim), 8 frames, 960x540 -- grid [[4,34,60]], 2,072 video tokens,
2,296 prompt tokens with SEV's PROMPT (results 53, F.0). The C.4 control is
re-run first: the builder must reproduce `bench/53/gx10-1/C4/clips.json`'s six
digests byte for byte, or it refuses to build (as F.2 did).

WHAT "NEVER SENT" STANDS ON, and no more (the ledger's own standard):
  1. Candidate offsets are the half-second grid; every candidate whose FRAME SET
     equals the frame set picked at ANY integer offset 0..124 is refused. The
     record's 8-frame spends all sit at integer offsets (0, 2, 4, 6 mod 8), so
     this excludes every recorded spend class and, conservatively, the odd
     integers too.
  2. Every built digest is checked against every 64-hex string recorded
     anywhere under bench/ (the ledger, clips.json files, raw files) and against
     `bench/56/gx10-1/clip-spend-56.jsonl`; a collision is refused.
  3. Built clips are mutually distinct (digest and frame set).
  It does NOT establish that no request outside the repo ever carried these
  bytes, nor that task 50's 123 arbitrary-start windows (partB/partC, whose
  digests are not all recorded) never coincided with a half-second pick. Both
  are stated in clips.json's `caveats`.

Building spends nothing: no engine, no network. Files go to --out (default
/var/tmp/t56-clips), NOT under bench/ (they contain a face; the archive never
leaves gx10-1 -- task 31 C.3). Only clips.json's digests are fit for the repo.
"""
import argparse
import hashlib
import json
import os
import re
import sys

REPO = '/home/ryan/Repos/Hexapod'
sys.path.insert(0, f'{REPO}/perception/src')

ARCH = os.path.expanduser('~/bench-archive/31/34-c3-enter-dwell-leave')
IV = 0.5                       # 2.0 fps, ClipBuffer.push_jpeg's decimation
N_FRAMES = 8
SPEND_56 = f'{REPO}/bench/56/gx10-1/clip-spend-56.jsonl'
HEX64 = re.compile(r'\b[0-9a-f]{64}\b')


def load_rows():
    rows = [json.loads(line) for line in open(f'{ARCH}/manifest.jsonl')]
    return [r for r in rows if r.get('file')]     # 'unchanged' rows are 304s, no file


def pick(have, offset, n=N_FRAMES):
    """ClipBuffer.push_jpeg's decimation (sev.py:617) walked forward from offset.
    Verbatim from bench/53/gx10-1/F2/build_clips.py, the rule validated there."""
    out, last = [], None
    for r in have:
        if r['t'] < offset:
            continue
        if last is None or r['t'] - last >= IV:
            out.append(r)
            last = r['t']
        if len(out) == n:
            break
    return out


def build(build_clip, have, offset):
    rs = pick(have, offset)
    if len(rs) != N_FRAMES:
        return None, None
    clip = build_clip([(r['t'], open(f"{ARCH}/{r['file']}", 'rb').read()) for r in rs],
                      fps=2.0, max_edge=960)
    return clip, rs


def recorded_digests():
    """Every sha256-looking string recorded under bench/ (text files only)."""
    seen = set()
    for root, _dirs, files in os.walk(f'{REPO}/bench'):
        for f in files:
            if not f.endswith(('.md', '.json', '.jsonl', '.txt', '.sha256', '.tsv')):
                continue
            p = os.path.join(root, f)
            try:
                if os.path.getsize(p) > 20_000_000:
                    continue
                seen.update(HEX64.findall(open(p, errors='replace').read()))
            except OSError:
                pass
    return seen


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--count', type=int, default=120, help='clips to build (default 120)')
    ap.add_argument('--out', default='/var/tmp/t56-clips')
    ap.add_argument('--dry-run', action='store_true',
                    help='select offsets and print the plan; build and write nothing')
    a = ap.parse_args()

    have = load_rows()
    span = have[-1]['t']
    print(f'archive {ARCH}: {len(have)} fresh frames, span {span:.3f} s')

    # 1. frame sets at every integer offset: the recorded spend classes, refused.
    int_sets = set()
    for off in range(0, int(span) + 1):
        rs = pick(have, float(off))
        if len(rs) == N_FRAMES:
            int_sets.add(tuple(r['t'] for r in rs))
    cands, sets = [], set()
    off = 0.5
    while off < span:
        rs = pick(have, off)
        key = tuple(r['t'] for r in rs)
        if len(rs) == N_FRAMES and key not in int_sets and key not in sets:
            sets.add(key)
            cands.append(off)
        off += 0.5
    print(f'candidates: {len(cands)} half-second offsets with a frame set unlike every '
          f'integer offset\'s ({len(int_sets)} integer frame sets refused) and unlike each other')
    if len(cands) < a.count:
        print(f'WARNING: only {len(cands)} candidates for --count {a.count}')
    chosen = cands[:a.count]
    if a.dry_run:
        print('offsets:', ', '.join(f'{o:g}' for o in chosen))
        print('dry run: nothing built, nothing written')
        return

    from perception.sev import build_clip     # cv2: needs the perception overlay

    # 0. THE CONTROL: C.4's six offsets must reproduce C4/clips.json exactly.
    ref = json.load(open(f'{REPO}/bench/53/gx10-1/C4/clips.json'))
    ok = True
    for i, o in enumerate([2, 10, 18, 26, 34, 42], start=1):
        clip, _ = build(build_clip, have, float(o))
        e = ref[f'scene-{i}-f8']
        good = (clip is not None and hashlib.sha256(clip.mp4).hexdigest() == e['sha256']
                and len(clip.mp4) == e['bytes'])
        ok &= good
        print(f"  control {'PASS' if good else 'FAIL'} scene-{i}-f8 offset {o}")
    if not ok:
        sys.exit('builder does not reproduce C.4 -- refusing to build')

    known = recorded_digests()
    if os.path.exists(SPEND_56):
        for line in open(SPEND_56):
            with_sha = json.loads(line).get('sha256')
            if with_sha:
                known.add(with_sha)
    print(f'recorded digests to avoid: {len(known)}')

    os.makedirs(a.out, exist_ok=True)
    out, shas = {}, set()
    for o in chosen:
        clip, rs = build(build_clip, have, o)
        sha = hashlib.sha256(clip.mp4).hexdigest()
        if sha in known or sha in shas:
            print(f'  REFUSED offset {o:g}: digest {sha[:16]} is already recorded')
            continue
        if (clip.width, clip.height, len(clip.frames)) != (960, 540, N_FRAMES):
            print(f'  REFUSED offset {o:g}: shape {clip.width}x{clip.height} n={len(clip.frames)}')
            continue
        name = f't56-off{o:06.1f}-f8'.replace('.', 'p')
        path = f'{a.out}/{name}.mp4'
        with open(path, 'wb') as fh:
            fh.write(clip.mp4)
        shas.add(sha)
        out[name] = {'offset_s': o, 'first_frame_t': rs[0]['t'], 'frame_ts': [r['t'] for r in rs],
                     'bytes': len(clip.mp4), 'sha256': sha, 'path': path,
                     'width': clip.width, 'height': clip.height, 'fps': clip.fps,
                     'n_frames': len(clip.frames)}
        print(f'  built {name} {len(clip.mp4)} B {sha[:16]}')
    manifest = {'clips': out,
                'builder': 'perception.sev.build_clip(fps=2.0, max_edge=960), F.2 walk-from-offset',
                'archive': ARCH,
                'caveats': [
                    'never-sent is an argument from the record (frame sets unlike every integer '
                    'offset; digests unlike every 64-hex string under bench/), not a probe',
                    "task 50's 123 arbitrary-start pixel windows are not all recorded by digest; "
                    'a coincidence with a half-second pick is not excluded by this builder']}
    with open(f'{a.out}/clips.json', 'w') as fh:
        json.dump(manifest, fh, indent=1)
    with open(f'{a.out}/MANIFEST.sha256', 'w') as fh:
        for name, v in out.items():
            fh.write(f"{v['sha256']}  {os.path.basename(v['path'])}\n")
    print(f'wrote {len(out)} clips + clips.json + MANIFEST.sha256 to {a.out}')


if __name__ == '__main__':
    main()
