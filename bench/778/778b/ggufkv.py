"""Print a GGUF file's scalar/array metadata keys matching a substring (stdlib only).
usage: ggufkv.py <file.gguf> <substring>"""
import struct, sys

T = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
f = open(sys.argv[1], "rb")
assert f.read(4) == b"GGUF"
ver, nt, nkv = struct.unpack("<IQQ", f.read(20))


def rstr():
    n, = struct.unpack("<Q", f.read(8))
    return f.read(n).decode("utf-8", "replace")


def rval(t):
    if t == 8:
        return rstr()
    if t == 9:
        at, n = struct.unpack("<IQ", f.read(12))
        return [rval(at) for _ in range(n)]
    fmt = T[t]
    return struct.unpack("<" + fmt, f.read(struct.calcsize(fmt)))[0]


for _ in range(nkv):
    k = rstr()
    t, = struct.unpack("<I", f.read(4))
    v = rval(t)
    if sys.argv[2] in k:
        s = repr(v)
        print(k, s if len(s) < 300 else s[:300] + "...")
