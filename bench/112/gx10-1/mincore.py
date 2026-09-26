"""Resident pages of a file, by mincore. libc mmap so the pointer is ours and
the mapping is PROT_READ|MAP_SHARED -- and the file is never READ, because a
read would populate the very cache being measured."""
import ctypes, ctypes.util, os, sys

PROT_READ, MAP_SHARED = 0x1, 0x01
libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
libc.mmap.restype = ctypes.c_void_p
libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int,
                      ctypes.c_int, ctypes.c_int, ctypes.c_long]
libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t,
                         ctypes.POINTER(ctypes.c_ubyte)]

def resident(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        size = os.fstat(fd).st_size
        addr = libc.mmap(None, size, PROT_READ, MAP_SHARED, fd, 0)
        if addr in (None, ctypes.c_void_p(-1).value):
            raise OSError(ctypes.get_errno(), "mmap failed")
        try:
            ps = os.sysconf("SC_PAGE_SIZE")
            pages = (size + ps - 1) // ps
            vec = (ctypes.c_ubyte * pages)()
            if libc.mincore(ctypes.c_void_p(addr), size, vec) != 0:
                e = ctypes.get_errno()
                raise OSError(e, f"mincore: {os.strerror(e)}")
            n = sum(1 for b in vec if b & 1)
            return pages, n, ps, size
        finally:
            libc.munmap(ctypes.c_void_p(addr), size)
    finally:
        os.close(fd)

for p in sys.argv[1:]:
    pages, n, ps, size = resident(p)
    print(f"  {os.path.basename(p)}")
    print(f"    pages {pages}  resident {n}  = {100.0*n/pages:.2f}%"
          f"  ({n*ps/1073741824.0:.2f} GiB of {size/1073741824.0:.2f})")
