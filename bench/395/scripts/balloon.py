"""DO NOT RUN. RULED OUT by planning after the 2026-11-07T21:20:22Z incident
(incidents.md, b910afd4): no anonymous-memory pressure, ever. Its second pass
(guard 14 GiB) took MemAvailable to 14.35 GiB, under tier-b's watchdog floor
of 16 GiB, which docker-killed tier-b and took TTS down with it. Kept only as
the record of what ran.

Reclaim inactive page cache without root, so CUDA's MemFree-based view of
free memory on GB10 has room (task 04's finding; deploy/drop-pagecache.py
cannot reach root-owned files such as image layers). Allocates and touches
anonymous memory in 256 MiB steps, stopping when MemFree >= target or
MemAvailable <= guard, then frees all of it and exits. Prints meminfo and
swap before/after so a push of anon pages to swap would show."""
import sys, time, mmap
def mi():
    d = {}
    for l in open('/proc/meminfo'):
        k, v = l.split(':'); d[k] = int(v.split()[0]) // 1024
    return d
target = int(sys.argv[1]) if len(sys.argv) > 1 else 30720   # MiB MemFree
guard = int(sys.argv[2]) if len(sys.argv) > 2 else 16384    # MiB MemAvailable floor
b = mi(); print(time.strftime('%FT%TZ', time.gmtime()), 'before', {k: b[k] for k in ('MemFree','MemAvailable','Cached','SwapFree','Inactive(file)')})
held = []
while True:
    m = mi()
    if m['MemFree'] >= target or m['MemAvailable'] <= guard or len(held) * 256 > 60000:
        break
    x = mmap.mmap(-1, 256 << 20)
    for off in range(0, 256 << 20, 4096): x[off] = 1
    held.append(x)
peak = mi(); print('held', len(held) * 256, 'MiB at stop', {k: peak[k] for k in ('MemFree','MemAvailable','Cached','SwapFree')})
for x in held: x.close()
held.clear(); time.sleep(1)
a = mi(); print(time.strftime('%FT%TZ', time.gmtime()), 'after', {k: a[k] for k in ('MemFree','MemAvailable','Cached','SwapFree','Inactive(file)')})
