"""875: nvidia-nvimgcodec 0.9.0.20 as perception uses it, network-less, for what it reaches.

Run by bench/860/run_nvimgcodec.sh inside `docker run --network none` under strace.
Perception's calls (perception/src/perception/ingest_head.py _NvImgCodecDecoder,
faces_stage.as_bgr): `nvidia.nvimgcodec.Decoder()` with no arguments (default
backends, default CUDA stream), `Decoder.decode(<jpeg bytes>)`, then
`numpy.asarray(image.cpu())`. Perception has no Encoder; the still frame is made
here once (numpy -> `nvimgcodec.Encoder().encode(..., "jpeg")`), marked apart.
Marker opens of /work/mark-<name> cut the strace log by stage.
"""
import base64
import os
import sys
import time

WORK = "/work"


def mark(name: str) -> None:
    print(f"{time.time():.3f} MARK {name}", flush=True)
    open(f"{WORK}/mark-{name}", "w").close()


seconds = float(os.environ.get("BENCH_SECONDS", "900"))
warm = base64.b64decode(open(sys.argv[1]).read())   # perception's WARMUP_JPEG
mark("numpy")
import numpy as np  # noqa: E402

mark("import")
from nvidia import nvimgcodec  # noqa: E402

mark("decoder")
dec = nvimgcodec.Decoder()
dec.decode(warm)                      # perception's warm-up call
mark("make")
rng = np.random.default_rng(0)
y, x = np.mgrid[0:1088, 0:1920]
frame = np.stack([(x % 256), (y % 256), ((x + y) % 256)], axis=2).astype(np.uint8)
frame[400:700, 800:1100] = (rng.random((300, 300, 3)) * 255).astype(np.uint8)
jpeg = bytes(nvimgcodec.Encoder().encode(frame, "jpeg"))
print("versions numpy", np.__version__, "nvimgcodec", getattr(nvimgcodec, "__version__", "?"),
      "jpeg bytes", len(jpeg), flush=True)
mark("loop")
t0 = time.monotonic()
runs = 0
shape = None
while time.monotonic() - t0 < seconds:
    img = dec.decode(jpeg)
    arr = np.asarray(img.cpu())
    shape = arr.shape
    runs += 1
    time.sleep(0.1)                   # ~10 Hz, a tick-like rate
mark("end")
print(f"runs {runs} seconds {time.monotonic() - t0:.1f} shape {shape} "
      f"buffer_kind {img.buffer_kind}", flush=True)
