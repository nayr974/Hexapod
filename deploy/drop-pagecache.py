#!/usr/bin/env python3
"""posix_fadvise(POSIX_FADV_DONTNEED) over the model checkpoints on this box.

Task 04's finding: CUDA's idea of free memory on GB10 follows MemFree, not
MemAvailable. After a vLLM start, tens of GiB of the checkpoint sit in the page
cache: MemAvailable stays high, MemFree collapses, and the NEXT CUDA context can
fail to create with `cudaErrorMemoryAllocation` even though the memory is
reclaimable. `echo 3 > /proc/sys/vm/drop_caches` needs root and this session has
no sudo; `posix_fadvise(..., POSIX_FADV_DONTNEED)` on the files themselves does
not, drops only those files' clean pages, and deletes nothing.

    python3 drop_pagecache.py [path ...]     # default: the HF hub blob store
"""
import os, sys

paths = sys.argv[1:] or [os.path.expanduser("~/.cache/huggingface/hub")]

def before():
    d = dict(l.split(":") for l in open("/proc/meminfo").read().splitlines() if ":" in l)
    return int(d["MemFree"].split()[0]), int(d["Cached"].split()[0])

f0, c0 = before()
n = tot = 0
for root in paths:
    for dirpath, _, files in os.walk(root, followlinks=False):
        for fn in files:
            p = os.path.join(dirpath, fn)
            try:
                if os.path.islink(p) or os.path.getsize(p) < 64 << 20:
                    continue
                fd = os.open(p, os.O_RDONLY)
            except OSError:
                continue
            try:
                sz = os.fstat(fd).st_size
                os.posix_fadvise(fd, 0, sz, os.POSIX_FADV_DONTNEED)
                n += 1; tot += sz
            finally:
                os.close(fd)
f1, c1 = before()
print("fadvise DONTNEED on %d files, %.1f GiB of file" % (n, tot / 2**30))
print("MemFree  %.1f -> %.1f GiB" % (f0 / 2**20, f1 / 2**20))
print("Cached   %.1f -> %.1f GiB" % (c0 / 2**20, c1 / 2**20))
