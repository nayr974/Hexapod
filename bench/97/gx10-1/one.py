"""ONE sample, in a FRESH process, fired inside a natural decode burst.

The retained rig only faults fresh pages when the allocator is cold, so a
many-samples-per-process harness measures the retained rig once and something
else nine times. One process, one sample.
"""
from __future__ import annotations
import os, resource, subprocess, sys, tempfile, time
import numpy as np
sys.path.insert(0, "/home/ryan/Repos/Hexapod/perception/src")
from perception import mint_crops as mc

GATE = int(sys.argv[1]); DRAIN = sys.argv[2] != "retain"
TIMEOUT = float(sys.argv[3]) if len(sys.argv) > 3 else 120.0

def gpu():
    out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,power.draw",
                          "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, timeout=5).stdout.strip()
    u, p = (v.strip() for v in out.split(",", 1)); return int(float(u)), float(p)

def memcpy_gbps(mb=16, reps=3):
    n = mb << 20; src, dst = bytearray(n), bytearray(n)
    vs, vd = memoryview(src), memoryview(dst); vd[:] = vs
    t0 = time.perf_counter()
    for _ in range(reps): vd[:] = vs
    return reps * n / (time.perf_counter() - t0) / 1e9

rng = np.random.default_rng(35)
frame = rng.integers(40, 210, (1080, 1920, 3), dtype=np.uint8)
frame[60:200, 100:220] = rng.integers(0, 255, (140, 120, 3), dtype=np.uint8)

deadline = time.monotonic() + TIMEOUT
while True:
    u, p = gpu()
    if u >= GATE or time.monotonic() > deadline: break
    time.sleep(0.2)
if u < GATE:
    print(f"no burst within {TIMEOUT:.0f}s (last gpu {u} %)"); sys.exit(1)

td = tempfile.TemporaryDirectory()
bw = memcpy_gbps()
crops = mc.MintCrops(os.path.join(td.name, "m"), queue_max=10**6)
crops._ensure_thread = lambda: None
r0 = resource.getrusage(resource.RUSAGE_SELF)
s = []
for i in range(60):
    t0 = time.perf_counter()
    crops.capture(f"{i:06x}", frame, (820, 380, 1020, 640))
    s.append((time.perf_counter() - t0) * 1000.0)
    if DRAIN: crops._queue.get_nowait()
r1 = resource.getrusage(resource.RUSAGE_SELF)
u2, p2 = gpu(); s.sort()
verdict = "PASS" if s[57] < 2.0 else "FAIL"
print(f"{time.strftime('%H:%M:%SZ', time.gmtime())} {'drained ' if DRAIN else 'retained'} "
      f"gpu {u}->{u2} % ({p:.0f}->{p2:.0f} W) memcpy {bw:5.1f} GB/s | "
      f"p50 {s[30]:.3f} p95 {s[57]:.3f} max {s[-1]:.3f} ms {verdict} | "
      f"minflt/cap {(r1.ru_minflt-r0.ru_minflt)/60:6.1f} "
      f"user {(r1.ru_utime-r0.ru_utime)*1000/60:.3f} sys {(r1.ru_stime-r0.ru_stime)*1000/60:.3f} ms/cap")
