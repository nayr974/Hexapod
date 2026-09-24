"""1 Hz box-condition sampler. Reuses task 97 Part C's instruments.

Buffers are allocated ONCE and pre-faulted, so the sampler itself never
asks the kernel to zero fresh anonymous pages (peak RSS ~40 MB).
"""
import os, subprocess, sys, time

MB = 16
N = MB << 20
src, dst = bytearray(N), bytearray(N)
vs, vd = memoryview(src), memoryview(dst)
vd[:] = vs


def memcpy_gbps(reps=3):
    t0 = time.perf_counter()
    for _ in range(reps):
        vd[:] = vs
    dt = time.perf_counter() - t0
    return (reps * N) / dt / 1e9 if dt > 0 else float("nan")


def gpu():
    try:
        d = subprocess.run(["nvidia-smi",
                            "--query-gpu=utilization.gpu,power.draw",
                            "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=5, check=True)
        u, p = (v.strip() for v in d.stdout.strip().split(",", 1))
        return u, p
    except Exception:
        return "?", "?"


out = sys.argv[1]
with open(out, "a", buffering=1) as fh:
    while True:
        b = memcpy_gbps()
        u, p = gpu()
        la = os.getloadavg()[0]
        with open("/proc/pressure/cpu") as f:
            psi = f.readline().strip()
        fh.write(f"{time.time():.3f}\t{b:.1f}\t{u}\t{p}\t{la:.2f}\t{psi}\n")
        time.sleep(1.0)
