#!/usr/bin/env python3
"""Task 50 Part A: N DISTINCT clips, each the shape sev.build_clip emits --
10 frames @ 2 fps, 1280x720, mp4v -- plus the SAME frames as JPEGs at native
size and pre-resized to the processor's own smart_resize target (1280x704),
so the three transports carry identical content.  Distinct content per clip so
no mm-cache hit can flatter any arm."""
import base64, json, os, sys
import cv2, numpy as np

D = sys.argv[1] if len(sys.argv) > 1 else '/tmp/clips50'
N = int(sys.argv[2]) if len(sys.argv) > 2 else 12
W, H, NF, FPS = 1280, 720, 10, 2.0
TARGET = (1280, 704)   # smart_resize(1280,720, factor=patch16*merge2=32)

os.makedirs(D, exist_ok=True)
manifest = []
for c in range(N):
    rng = np.random.RandomState(int(os.environ.get('SEED_BASE', '5000')) + c)
    bg = int(rng.randint(25, 60)); blob = tuple(int(x) for x in rng.randint(120, 245, 3))
    y0 = int(rng.randint(80, 200)); sp = float(rng.uniform(0.6, 1.4))
    fr = []
    for i in range(NF):
        img = np.full((H, W, 3), bg, np.uint8)
        img[H - 120:, :] = (90, 90, 90)
        # deterministic per-clip texture so the encoder cannot share work
        img[y0:y0 + 90, 40:40 + 300] = rng.randint(0, 255, (90, 300, 3), dtype=np.uint8)
        x = int(60 + (W - 260) * (i * sp % NF) / NF)
        h = int(150 + 260 * i / max(NF - 1, 1))
        cv2.rectangle(img, (x, H - 120 - h), (x + 140, H - 120), blob, -1)
        cv2.circle(img, (x + 70, H - 120 - h - 45), 44, (200, 180, 160), -1)
        fr.append(img)
    p = '%s/clip%02d.mp4' % (D, c)
    vw = cv2.VideoWriter(p, cv2.VideoWriter_fourcc(*'mp4v'), FPS, (W, H))
    for f in fr:
        vw.write(f)
    vw.release()
    def jp(frames, size):
        out = []
        for f in frames:
            g = f if size == (W, H) else cv2.resize(f, size, interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode('.jpg', g, [int(cv2.IMWRITE_JPEG_QUALITY), 65])
            out.append(base64.b64encode(buf).decode('ascii'))
        return out
    nat = jp(fr, (W, H)); tgt = jp(fr, TARGET)
    json.dump({'native': nat, 'target': tgt},
              open('%s/clip%02d.frames.json' % (D, c), 'w'))
    manifest.append({'clip': c, 'mp4_bytes': os.path.getsize(p),
                     'jpeg_native_bytes': sum(len(x) for x in nat) * 3 // 4,
                     'jpeg_target_bytes': sum(len(x) for x in tgt) * 3 // 4})
json.dump(manifest, open('%s/manifest.json' % D, 'w'), indent=1)
print(json.dumps(manifest[:3], indent=1))
print('n=%d clips, %d frames @ %.1f fps, %dx%d; jpeg target %dx%d'
      % (N, NF, FPS, W, H, TARGET[0], TARGET[1]))
