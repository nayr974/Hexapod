#!/usr/bin/env python3
"""Task 50 Part B cost arm: the SAME clip content at three CLIP_MAX_EDGE sizes.

Each clip is rendered once at 1280x720, then downscaled by perception's own
rule -- build_clip's INTER_AREA resize to max_edge (sev.py:1163-1168) -- and
muxed with build_clip's own fourcc (mp4v) at SAMPLE_HZ=2.0, 10 frames.  So the
three arms carry IDENTICAL content and differ only in pixel count:
  1280x720 = 1.00x   960x540 = 0.5625x   640x360 = 0.25x
Distinct content per clip so the frontend mm cache cannot hit.
"""
import json, os, sys
import cv2, numpy as np

D = sys.argv[1] if len(sys.argv) > 1 else '/tmp/clips50B'
N = int(sys.argv[2]) if len(sys.argv) > 2 else 18
W, H, NF, FPS = 1280, 720, 10, 2.0
SIZES = {'720p': (1280, 720), '540p': (960, 540), '360p': (640, 360)}

os.makedirs(D, exist_ok=True)
man = []
for c in range(N):
    rng = np.random.RandomState(int(os.environ.get('SEED_BASE', '7000')) + c)
    bg = int(rng.randint(25, 60)); blob = tuple(int(x) for x in rng.randint(120, 245, 3))
    y0 = int(rng.randint(80, 200)); sp = float(rng.uniform(0.6, 1.4))
    fr = []
    for i in range(NF):
        img = np.full((H, W, 3), bg, np.uint8)
        img[H - 120:, :] = (90, 90, 90)
        img[y0:y0 + 90, 40:40 + 300] = rng.randint(0, 255, (90, 300, 3), dtype=np.uint8)
        x = int(60 + (W - 260) * (i * sp % NF) / NF)
        h = int(150 + 260 * i / max(NF - 1, 1))
        cv2.rectangle(img, (x, H - 120 - h), (x + 140, H - 120), blob, -1)
        cv2.circle(img, (x + 70, H - 120 - h - 45), 44, (200, 180, 160), -1)
        fr.append(img)
    row = {'clip': c}
    for tag, (w, h) in SIZES.items():
        p = '%s/clip%02d.%s.mp4' % (D, c, tag)
        vw = cv2.VideoWriter(p, cv2.VideoWriter_fourcc(*'mp4v'), FPS, (w, h))
        for f in fr:
            g = f if (w, h) == (W, H) else cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA)
            vw.write(g)
        vw.release()
        row[tag + '_bytes'] = os.path.getsize(p)
    man.append(row)
json.dump(man, open('%s/manifest.json' % D, 'w'), indent=1)
print(json.dumps(man[:2], indent=1))
print('n=%d clips x %d sizes, %d frames @ %.1f fps' % (N, len(SIZES), NF, FPS))
