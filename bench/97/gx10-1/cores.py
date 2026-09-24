import os, time
def alu():
    t0=time.perf_counter(); x=0
    for i in range(2_000_000): x = (x*3+1) & 0xFFFFFF
    return time.perf_counter()-t0
def l1():
    n=32<<10; src=bytearray(n); dst=bytearray(n)
    mv_s,mv_d=memoryview(src),memoryview(dst); mv_d[:]=mv_s
    t0=time.perf_counter()
    for _ in range(20000): mv_d[:]=mv_s
    dt=time.perf_counter()-t0
    return 20000*n/dt/1e9
print(f"affinity={sorted(os.sched_getaffinity(0))} alu={alu():.3f}s l1={l1():.1f} GB/s")
