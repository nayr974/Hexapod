#!/usr/bin/env python3
"""How much of the live n-gram table is in the page cache, read-only.

mincore(2) over every `model-plefp8-*.safetensors` of the running snapshot.
mmap + mincore never faults a page in: it reports residency, it does not
create it.  Nothing is read, nothing is written, the engine is untouched.

Task 41 Part D arm 1, gx10-1.
"""
import ctypes, glob, os, sys, datetime

SNAP = ("/var/tmp/hf-qwen28/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/"
        "snapshots/7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid")
CHUNK = 1 << 30  # 1 GiB per mapping

libc = ctypes.CDLL("libc.so.6", use_errno=True)
libc.mmap.restype = ctypes.c_void_p
libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int,
                      ctypes.c_int, ctypes.c_int, ctypes.c_long]
libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p]

PROT_READ, MAP_SHARED = 0x1, 0x01
PAGE = os.sysconf("SC_PAGE_SIZE")


def resident_bytes(path):
    size = os.path.getsize(path)
    res = 0
    fd = os.open(path, os.O_RDONLY)
    try:
        off = 0
        while off < size:
            n = min(CHUNK, size - off)
            addr = libc.mmap(None, n, PROT_READ, MAP_SHARED, fd, off)
            if addr in (None, ctypes.c_void_p(-1).value, 2**64 - 1):
                raise OSError(ctypes.get_errno(), "mmap")
            try:
                npages = (n + PAGE - 1) // PAGE
                vec = ctypes.create_string_buffer(npages)
                if libc.mincore(ctypes.c_void_p(addr), n, vec) != 0:
                    raise OSError(ctypes.get_errno(), "mincore")
                res += sum(b & 1 for b in vec.raw) * PAGE
            finally:
                libc.munmap(ctypes.c_void_p(addr), n)
            off += n
    finally:
        os.close(fd)
    return size, res


def main():
    print("utc", datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"))
    print("page size", PAGE)
    tot = tres = 0
    for p in sorted(glob.glob(os.path.join(SNAP, "model-plefp8-*.safetensors"))):
        size, res = resident_bytes(p)
        tot += size
        tres += res
        print(f"{os.path.basename(p)}  {size/2**30:8.2f} GiB  resident {res/2**30:7.2f} GiB"
              f"  {100*res/size:5.1f}%")
    print(f"TOTAL {tot/2**30:.2f} GiB on disk, {tres/2**30:.2f} GiB resident in page cache"
          f" ({100*tres/tot:.1f}%)")
    print("utc", datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"))


if __name__ == "__main__":
    sys.exit(main())
