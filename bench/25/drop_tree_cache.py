#!/usr/bin/env python3
"""Drop a directory tree's page cache WITHOUT privilege.

`echo 3 > /proc/sys/vm/drop_caches` needs root and is Ryan's line. This does
the narrower thing an unprivileged owner can do: posix_fadvise(DONTNEED) on
every file in the tree, which evicts its CLEAN pages. No read is performed --
dropping clean pages needs no I/O -- so it costs seconds, not minutes.

Narrower than drop_caches on purpose: it touches only this tree's pages and
leaves the rest of the system's cache alone. That is enough here, because the
155 GiB checkpoint IS the page cache on this box.

  python3 bench/25/drop_tree_cache.py <dir> [<dir>...]
"""
import os, sys, time
from pathlib import Path

def free_gib():
    for line in open('/proc/meminfo'):
        if line.startswith('MemFree:'):
            return int(line.split()[1]) / 1048576

before = free_gib()
t0 = time.time()
n = tot = 0
for root in sys.argv[1:]:
    for p in sorted(Path(root).rglob('*')):
        if not p.is_file():
            continue
        try:
            fd = os.open(p, os.O_RDONLY)
        except OSError:
            continue
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
            tot += os.fstat(fd).st_size
            n += 1
        except (AttributeError, OSError):
            pass
        finally:
            os.close(fd)
after = free_gib()
print(f"files: {n}  bytes: {tot/2**30:.2f} GiB  in {time.time()-t0:.1f} s")
print(f"MemFree {before:.2f} -> {after:.2f} GiB  (recovered {after-before:+.2f} GiB)")
