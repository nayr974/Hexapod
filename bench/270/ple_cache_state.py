#!/usr/bin/env python3
"""Read, and separately drop, the page-cache residency of ONE named file.

Brief 270. The subject is the PLE packed table named by the live container's
own `VLLM_PLE_PACKED_TABLE_DIR` (host side), 28,800,138,240 bytes. Results 265
set the barrier's bound from 42 cold loads in which the WEIGHTS were never
resident (98.57 GiB checkpoint against 36-39 GiB available); the table is a
separate artefact that CAN be partly resident, so a load after it is evicted is
the regime the bound was never tested against.

Two subcommands, deliberately separate so a read can never evict:

    mincore <path>              read residency. Touches no data: mmap + mincore
                                report which pages are resident WITHOUT faulting
                                them in, then munmap.
    evict <path> [--commit]     posix_fadvise(DONTNEED) over the whole file.
                                DRY RUN BY DEFAULT: prints the path, size and
                                current residency and exits without acting.
                                `--commit` is required to drop anything.

It drops CLEAN page cache only. It deletes nothing, writes nothing to the file,
and never touches the weights -- the path is an argument, printed resolved, and
there is no glob anywhere in this file (a glob is discovery, never a write's
target).
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import sys

PROT_READ = 0x1
MAP_SHARED = 0x01


def _libc() -> ctypes.CDLL:
    return ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)


def residency(path: str) -> tuple[int, int, int, int]:
    """(size, pagesize, resident_pages, total_pages). Faults nothing in."""
    libc = _libc()
    libc.mmap.restype = ctypes.c_void_p
    libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int,
                          ctypes.c_int, ctypes.c_int, ctypes.c_long]
    libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t,
                             ctypes.POINTER(ctypes.c_ubyte)]
    libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]

    pagesize = os.sysconf("SC_PAGE_SIZE")
    fd = os.open(path, os.O_RDONLY)
    try:
        size = os.fstat(fd).st_size
        if size == 0:
            return 0, pagesize, 0, 0
        addr = libc.mmap(None, size, PROT_READ, MAP_SHARED, fd, 0)
        if addr in (None, ctypes.c_void_p(-1).value, 2**64 - 1):
            raise OSError(ctypes.get_errno(), "mmap failed")
        try:
            total = (size + pagesize - 1) // pagesize
            vec = (ctypes.c_ubyte * total)()
            if libc.mincore(ctypes.c_void_p(addr), size, vec) != 0:
                raise OSError(ctypes.get_errno(), "mincore failed")
            resident = sum(1 for b in vec if b & 1)
            return size, pagesize, resident, total
        finally:
            libc.munmap(ctypes.c_void_p(addr), size)
    finally:
        os.close(fd)


def _report(path: str, label: str) -> None:
    size, pagesize, resident, total = residency(path)
    gib = size / 1024**3
    rgib = resident * pagesize / 1024**3
    pct = (100.0 * resident / total) if total else 0.0
    print(f"{label}  {path}")
    print(f"    size      {size} bytes ({gib:.2f} GiB), pagesize {pagesize}")
    print(f"    resident  {resident} of {total} pages "
          f"({rgib:.2f} GiB, {pct:.2f}%)")


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[1] not in ("mincore", "evict"):
        print(__doc__)
        return 2
    cmd, path = argv[1], os.path.realpath(argv[2])
    if not os.path.isfile(path):
        print(f"REFUSING: not a regular file: {path}")
        return 2

    if cmd == "mincore":
        _report(path, "RESIDENCY")
        return 0

    commit = "--commit" in argv[3:]
    _report(path, "BEFORE")
    if not commit:
        print("    DRY RUN: posix_fadvise(DONTNEED) NOT called. "
              "Re-run with --commit to drop these pages.")
        print("    It would drop clean page cache for this ONE file. "
              "No data is deleted and the file is not written.")
        return 0

    fd = os.open(path, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fd)
    print("    posix_fadvise(DONTNEED) CALLED over the whole file")
    _report(path, "AFTER")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
