"""860: the venv's native libraries for a while, network-less, for what they reach.

Run by bench/860/run_venv.sh inside `docker run --network none` under strace.
Once a second for BENCH_SECONDS, each library as our processes use it:
- numpy + its OpenBLAS: a 256x256 matmul and a solve (brain, perception);
- tokenizers: `Tokenizer.from_file` on bge-small's tokenizer.json, encode
  (brain/gateway/embed.py);
- sqlite_vec: `sqlite_vec.load(conn)` on a file db, vec0 insert + knn
  (brain/store/store.py);
- OpenCV: imencode/imdecode, resize, cvtColor, Laplacian, Sobel, warpAffine,
  phaseCorrelate, dnn.blobFromImage, and a VideoWriter mp4v clip every 60 s
  (perception's calls, sev.py's clip);
- TensorRT: perception.onnx_runtimes.TensorRTRunner on a prebuilt plan
  (scrfd 1920x1088, gx10-1's), execute_async_v3 once a second.
Each library is imported in that order with a marker line on stdout and a
marker open() of /out/mark-<name> so the strace log can be cut by library.
"""
import os
import sys
import time

OUT = "/out"


def mark(name: str) -> None:
    print(f"{time.time():.3f} MARK {name}", flush=True)
    try:
        open(f"{OUT}/mark-{name}", "w").close()
    except OSError:
        pass


seconds = float(os.environ.get("BENCH_SECONDS", "900"))
plan = sys.argv[1]
tok_path = sys.argv[2]

mark("numpy")
import numpy as np  # noqa: E402

mark("tokenizers")
from tokenizers import Tokenizer  # noqa: E402

tok = Tokenizer.from_file(tok_path)

mark("sqlite_vec")
import sqlite3  # noqa: E402

import sqlite_vec  # noqa: E402

conn = sqlite3.connect(f"{OUT}/vec.db")
conn.enable_load_extension(True)
sqlite_vec.load(conn)
conn.enable_load_extension(False)
conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS v USING vec0(e float[384])")

mark("cv2")
import cv2  # noqa: E402

mark("tensorrt")
from perception.onnx_runtimes import TensorRTRunner  # noqa: E402

trt_runner = TensorRTRunner("/nonexistent.onnx", plan_path=plan)
mark("loop")
print("versions numpy", np.__version__, "cv2", cv2.__version__, "trt",
      trt_runner.info.version, "sqlite_vec", getattr(sqlite_vec, "__version__", "?"),
      flush=True)

rng = np.random.default_rng(0)
img = (rng.random((1088, 1920, 3)) * 255).astype(np.uint8)
feeds = {n: np.zeros(h.shape, dtype=h.dtype) for n, h in trt_runner._inputs.items()}
t0 = time.monotonic()
runs = 0
rowid = 0
while time.monotonic() - t0 < seconds:
    a = rng.random((256, 256))
    np.linalg.solve(a @ a.T + np.eye(256), a[:, 0])
    enc = tok.encode("the robot hears a voice in the kitchen")
    vec = rng.random(384).astype(np.float32)
    rowid += 1
    conn.execute("INSERT INTO v(rowid, e) VALUES (?, ?)", (rowid, vec.tobytes()))
    conn.execute("SELECT rowid, distance FROM v WHERE e MATCH ? ORDER BY distance LIMIT 3",
                 (vec.tobytes(),)).fetchall()
    conn.commit()
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
    dec = cv2.imdecode(jpg, cv2.IMREAD_COLOR)
    small = cv2.resize(dec, (960, 544), interpolation=cv2.INTER_AREA)
    grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    cv2.Laplacian(grey, cv2.CV_64F)
    cv2.Sobel(grey, cv2.CV_32F, 1, 0)
    cv2.warpAffine(small, np.float32([[1, 0, 2], [0, 1, 3]]), (112, 112),
                   borderMode=cv2.BORDER_REPLICATE)
    cv2.phaseCorrelate(np.float32(grey), np.float32(grey))
    cv2.dnn.blobFromImage(small, 1.0 / 128.0, (640, 640), (0, 0, 0), swapRB=True)
    if runs % 60 == 0:
        path = f"{OUT}/clip-{runs}.mp4"
        w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 5.0, (960, 544))
        for _ in range(5):
            w.write(small)
        w.release()
        os.unlink(path)
    trt_runner.run(feeds)
    runs += 1
    time.sleep(1.0)
print("runs", runs, "seconds", round(time.monotonic() - t0, 1), flush=True)
trt_runner.close()
conn.close()
