"""Drained rig, sampled only when the box's DRAM bandwidth is already low.

The gate is the memcpy, not nvidia-smi: `utilization.gpu` reads 91-96 % both
when the engine is decoding hard (50+ W, memcpy under 12 GB/s) and when it is
barely working (20 W, memcpy 30-40 GB/s), so it does not discriminate. The
drained rig faults 4.4 pages per capture whether the allocator is cold or
warm, so many samples per process is faithful here (the retained rig's 279
faults are a cold-allocator effect and are sampled one per process instead).
"""
from __future__ import annotations
import os, resource, subprocess, sys, tempfile, time
import numpy as np
sys.path.insert(0, "/home/ryan/Repos/Hexapod/perception/src")
from perception import mint_crops as mc

MAXBW = float(sys.argv[1]); WANT = int(sys.argv[2]); SECS = float(sys.argv[3])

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
td = tempfile.TemporaryDirectory()
n = 0; fails = 0; deadline = time.monotonic() + SECS
while n < WANT and time.monotonic() < deadline:
    bw = memcpy_gbps()
    if bw > MAXBW:
        time.sleep(0.15); continue
    u, p = gpu()
    crops = mc.MintCrops(os.path.join(td.name, f"m{n}"), queue_max=10**6)
    crops._ensure_thread = lambda: None
    r0 = resource.getrusage(resource.RUSAGE_SELF); s = []
    for i in range(60):
        t0 = time.perf_counter()
        crops.capture(f"{i:06x}", frame, (820, 380, 1020, 640))
        s.append((time.perf_counter() - t0) * 1000.0)
        crops._queue.get_nowait()
    r1 = resource.getrusage(resource.RUSAGE_SELF)
    s.sort(); n += 1
    bad = s[57] >= 2.0; fails += bad
    print(f"{time.strftime('%H:%M:%SZ', time.gmtime())} bw {bw:5.1f} gpu {u:3d}% {p:5.1f}W | "
          f"p50 {s[30]:.3f} p95 {s[57]:.3f} max {s[-1]:.3f} ms {'FAIL' if bad else 'pass'} | "
          f"minflt/cap {(r1.ru_minflt-r0.ru_minflt)/60:.1f} "
          f"user {(r1.ru_utime-r0.ru_utime)*1000/60:.3f} sys {(r1.ru_stime-r0.ru_stime)*1000/60:.3f}",
          flush=True)
    del crops
print(f"n={n} fails={fails} (gate: memcpy <= {MAXBW} GB/s)")
