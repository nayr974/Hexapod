#!/usr/bin/env python3
"""Task 50 Part A: what the two halves of the frontend clip path cost OFF the
engine -- i.e. what perception (or a standalone service) would pay if it owned
them.  No engine calls.

 (a) mp4 demux+decode, cv2, the same containers the engine is handed --
     this is vllm/multimodal/media/connector.py's opencv path.
 (b) the processor's own geometry work on the decoded frames: resize to the
     smart_resize target and normalise, in numpy (a floor, not the engine's
     exact torch path -- labelled as such in the report).
 (c) SEV's own JPEG->mp4 mux, for the round-trip it already pays.
"""
import glob, json, statistics as st, sys, time
import cv2, numpy as np

D = sys.argv[1]
rows = []
for p in sorted(glob.glob(D + '/clip*.mp4'))[:8]:
    blob = open(p, 'rb').read()
    t0 = time.perf_counter()
    cap = cv2.VideoCapture(p)
    fr = []
    while True:
        ok, f = cap.read()
        if not ok: break
        fr.append(f)
    cap.release()
    t_dec = time.perf_counter() - t0
    t1 = time.perf_counter()
    arr = np.stack([cv2.resize(f, (1280, 704), interpolation=cv2.INTER_AREA) for f in fr])
    a = (arr.astype(np.float32) / 255.0 - 0.5) / 0.5
    t_geom = time.perf_counter() - t1
    # (c) SEV's own mux: the jpegs it holds -> the mp4 it sends
    jp = [cv2.imencode('.jpg', f, [int(cv2.IMWRITE_JPEG_QUALITY), 65])[1] for f in fr]
    t2 = time.perf_counter()
    dec = [cv2.imdecode(j, cv2.IMREAD_COLOR) for j in jp]
    vw = cv2.VideoWriter('/tmp/_t50mux.mp4', cv2.VideoWriter_fourcc(*'mp4v'), 2.0, (1280, 720))
    for f in dec: vw.write(f)
    vw.release()
    t_mux = time.perf_counter() - t2
    rows.append({'clip': p.rsplit('/', 1)[1], 'frames': len(fr), 'mp4_bytes': len(blob),
                 'decode_ms': round(t_dec * 1000, 1), 'geom_ms': round(t_geom * 1000, 1),
                 'sev_mux_ms': round(t_mux * 1000, 1), 'pix': int(a.size)})
for k in ('decode_ms', 'geom_ms', 'sev_mux_ms'):
    v = sorted(r[k] for r in rows)
    print('%-11s n=%d p50=%.1f ms span=[%.1f, %.1f]' % (k, len(v), st.median(v), v[0], v[-1]))
json.dump(rows, open('/home/ryan/Repos/Hexapod/bench/50/gx10-1/localcost.json', 'w'), indent=1)
print(json.dumps(rows[:2], indent=1))
