"""posix_fadvise(DONTNEED) over the files THIS TASK downloaded, and nothing else:
the Gemma checkpoint and the DFlash drafter blobs in the HF cache. Prints the
resident pages before and after (mincore). Never touches another model's
files: the live services' page cache is left alone. --evict to evict."""
import os, sys, ctypes, glob
libc = ctypes.CDLL('libc.so.6', use_errno=True)
libc.mmap.restype = ctypes.c_void_p
libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
PAGE = os.sysconf('SC_PAGE_SIZE')
def resident(path):
    sz = os.path.getsize(path)
    if sz == 0: return 0
    fd = os.open(path, os.O_RDONLY)
    try:
        addr = libc.mmap(None, sz, 1, 1, fd, 0)  # PROT_READ, MAP_SHARED
        n = (sz + PAGE - 1) // PAGE
        vec = (ctypes.c_ubyte * n)()
        libc.mincore(addr, sz, vec)
        libc.munmap(addr, sz)
        return sum(b & 1 for b in vec)
    finally:
        os.close(fd)
roots = ['/home/ryan/.cache/huggingface/hub/models--bg-digitalservices--Gemma-4-26B-A4B-it-NVFP4A16/blobs',
         '/home/ryan/.cache/huggingface/hub/models--z-lab--gemma-4-26B-A4B-it-DFlash/blobs']
evict = '--evict' in sys.argv
tb = ta = 0
for r in roots:
    for p in sorted(glob.glob(r + '/*')):
        b = resident(p); tb += b
        if evict:
            fd = os.open(p, os.O_RDONLY); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); os.close(fd)
        ta += resident(p) if evict else b
print(f'resident before {tb*PAGE/2**30:.2f} GiB, after {ta*PAGE/2**30:.2f} GiB (evict={evict})')
