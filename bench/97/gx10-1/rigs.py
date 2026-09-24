"""Task 97 Part C: retained vs drained rig, my own measurement.

Runs the same 60-capture loop the test runs, once with every job retained
(what the test did) and once with the job popped outside the timed region
(what production does), and reports p50/p95, minor faults per capture, and
the getrusage user/system split.
"""
from __future__ import annotations
import os, resource, subprocess, sys, time
import numpy as np
sys.path.insert(0, "/home/ryan/Repos/Hexapod/perception/src")
from perception import mint_crops as mc

DECODED = (1080, 1920)


def a_frame(shape=(360, 640)):
    rng = np.random.default_rng(35)
    frame = rng.integers(40, 210, (*shape, 3), dtype=np.uint8)
    frame[60:200, 100:220] = rng.integers(0, 255, (140, 120, 3), dtype=np.uint8)
    return frame


def memcpy_gbps(mb=16, reps=3):
    src = bytearray(mb << 20); dst = bytearray(mb << 20)
    src[::4096] = b"\x01" * len(src[::4096]); dst[::4096] = b"\x01" * len(dst[::4096])
    mv_s, mv_d = memoryview(src), memoryview(dst)
    mv_d[:] = mv_s          # warm
    t0 = time.perf_counter()
    for _ in range(reps):
        mv_d[:] = mv_s
    dt = time.perf_counter() - t0
    return (reps * (mb << 20)) / dt / 1e9


def gpu():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,power.draw",
                              "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5).stdout.strip()
        return out
    except Exception as exc:
        return f"unavailable ({exc})"


def run(drain: bool, tmp: str):
    crops = mc.MintCrops(tmp, queue_max=10**6)
    crops._ensure_thread = lambda: None
    frame = a_frame(DECODED)
    crops.capture("ffffff", frame, (820, 380, 1020, 640))   # warm, outside
    crops._queue.get_nowait()
    r0 = resource.getrusage(resource.RUSAGE_SELF)
    samples = []
    for i in range(60):
        t0 = time.perf_counter()
        crops.capture(f"{i:06x}", frame, (820, 380, 1020, 640))
        samples.append((time.perf_counter() - t0) * 1000.0)
        if drain:
            crops._queue.get_nowait()
    r1 = resource.getrusage(resource.RUSAGE_SELF)
    samples.sort()
    return {
        "p50": samples[len(samples) // 2],
        "p95": samples[int(0.95 * len(samples))],
        "max": samples[-1],
        "minflt_per_capture": (r1.ru_minflt - r0.ru_minflt) / 60.0,
        "majflt": r1.ru_majflt - r0.ru_majflt,
        "user_ms_per_capture": (r1.ru_utime - r0.ru_utime) * 1000.0 / 60.0,
        "sys_ms_per_capture": (r1.ru_stime - r0.ru_stime) * 1000.0 / 60.0,
    }


if __name__ == "__main__":
    import tempfile
    print(f"gpu={gpu()}  memcpy={memcpy_gbps():.1f} GB/s  "
          f"cpu={os.sched_getaffinity(0) if len(os.sched_getaffinity(0)) < 21 else 'all'}  "
          f"at {time.strftime('%H:%M:%SZ', time.gmtime())}")
    with tempfile.TemporaryDirectory() as td:
        for drain in (False, True):
            r = run(drain, os.path.join(td, "r" if drain else "x"))
            print(f"{'drained ' if drain else 'retained'}: "
                  f"p50 {r['p50']:.3f} p95 {r['p95']:.3f} max {r['max']:.3f} ms | "
                  f"minflt/cap {r['minflt_per_capture']:.1f} majflt {r['majflt']} | "
                  f"user {r['user_ms_per_capture']:.3f} sys {r['sys_ms_per_capture']:.3f} ms/cap")
    print(f"gpu={gpu()}  memcpy={memcpy_gbps():.1f} GB/s")
