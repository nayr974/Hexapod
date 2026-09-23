"""Bounded window read of the 442 MB plain-text brain.log by binary search on
its leading timestamp.  Pages touched are handed back with fadvise DONTNEED so
the engine's page cache is not evicted.  READ-ONLY."""
import os, sys
P = '/home/ryan/.local/state/hexapod/log/brain.log'
def stamp_at(f, pos):
    f.seek(max(0, pos - 1)); f.readline()
    while True:
        p = f.tell(); l = f.readline()
        if not l: return None, p
        if len(l) > 19 and l[4:5] == b'-' and l[13:14] == b':':
            return l[:19].decode(), p
def window(start, nbytes=240000):
    f = open(P, 'rb'); fd = f.fileno(); sz = os.path.getsize(P)
    lo, hi = 0, sz
    while lo < hi:
        mid = (lo + hi)//2
        s, p = stamp_at(f, mid)
        if s is None or s >= start: hi = mid
        else: lo = mid + 1
    s, p = stamp_at(f, lo)
    f.seek(max(0, p)); data = f.read(nbytes)
    os.posix_fadvise(fd, max(0, p), nbytes, os.POSIX_FADV_DONTNEED)
    f.close(); return data
if __name__ == '__main__':
    import re
    start = sys.argv[1]; pat = sys.argv[2] if len(sys.argv) > 2 else None
    d = window(start, int(sys.argv[3]) if len(sys.argv) > 3 else 240000)
    for l in d.split(b'\n'):
        s = l.decode(errors='replace')
        if pat is None or re.search(pat, s): print(s[:400])
