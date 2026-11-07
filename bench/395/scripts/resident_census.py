"""Read-only: resident page cache (mincore) per model dir in the HF hub."""
import os, ctypes, glob
libc = ctypes.CDLL('libc.so.6', use_errno=True)
libc.mmap.restype = ctypes.c_void_p
libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
PAGE = os.sysconf('SC_PAGE_SIZE')
def resident(p):
    sz = os.path.getsize(p)
    if sz == 0: return 0
    fd = os.open(p, os.O_RDONLY)
    try:
        a = libc.mmap(None, sz, 1, 1, fd, 0); n = (sz + PAGE - 1)//PAGE
        v = (ctypes.c_ubyte*n)(); libc.mincore(a, sz, v); libc.munmap(a, sz)
        return sum(b & 1 for b in v)
    finally: os.close(fd)
for d in sorted(glob.glob(os.path.expanduser('~/.cache/huggingface/hub/models--*'))):
    t = 0
    for p in glob.glob(d + '/blobs/*'):
        try: t += resident(p)
        except OSError: pass
    print(f'{t*PAGE/2**30:7.2f} GiB  {os.path.basename(d)}')
