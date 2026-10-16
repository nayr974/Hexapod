#!/usr/bin/env python3
"""mincore(2) page-cache residency census.

Usage: pagecache_mincore.py <label> <file-or-dir> [more...]
Prints one TSV row per file plus a TOTAL row, and a JSON sidecar next to stdout.
Does NOT read any file content: mmap + mincore only, so running it does not
itself populate the page cache for the subject files.
"""
import ctypes, ctypes.util, json, os, sys, time, errno

PROT_READ = 0x1
MAP_SHARED = 0x01
MAP_FAILED = ctypes.c_void_p(-1).value

libc = ctypes.CDLL(None, use_errno=True)
libc.mmap.restype = ctypes.c_void_p
libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int,
                      ctypes.c_int, ctypes.c_int, ctypes.c_long]
libc.munmap.restype = ctypes.c_int
libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
libc.mincore.restype = ctypes.c_int
libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p]

PS = os.sysconf("SC_PAGE_SIZE")


def census(path):
    """Return dict for one file. Every field is a real read or an explicit error."""
    rec = {"path": path, "page_size": PS}
    try:
        st = os.stat(path)
    except OSError as e:
        rec["error"] = "stat: %s" % e
        return rec
    size = st.st_size
    rec["size_bytes"] = size
    rec["mtime"] = st.st_mtime
    npages = (size + PS - 1) // PS
    rec["total_pages"] = npages
    if size == 0:
        rec["error"] = "zero-length file: residency undefined"
        return rec
    fd = None
    addr = None
    try:
        fd = os.open(path, os.O_RDONLY)
        addr = libc.mmap(None, size, PROT_READ, MAP_SHARED, fd, 0)
        if addr == MAP_FAILED or addr is None:
            rec["error"] = "mmap failed: %s" % os.strerror(ctypes.get_errno())
            return rec
        vec = ctypes.create_string_buffer(npages)
        r = libc.mincore(ctypes.c_void_p(addr), size, vec)
        if r != 0:
            rec["error"] = "mincore failed: %s" % os.strerror(ctypes.get_errno())
            return rec
        raw = vec.raw[:npages]
        resident = sum(1 for b in raw if b & 1)
        rec["resident_pages"] = resident
        rec["resident_bytes"] = resident * PS
        rec["pct_resident"] = 100.0 * resident / npages
        # last page may be partial; cap resident_bytes at file size
        if rec["resident_bytes"] > size:
            rec["resident_bytes"] = size
    finally:
        if addr not in (None, MAP_FAILED):
            libc.munmap(ctypes.c_void_p(addr), size)
        if fd is not None:
            os.close(fd)
    return rec


def expand(args):
    out = []
    for a in args:
        if os.path.isdir(a):
            for name in sorted(os.listdir(a)):
                p = os.path.join(a, name)
                if os.path.isfile(p):
                    out.append(p)
        else:
            out.append(a)
    return out


def main():
    if len(sys.argv) < 3:
        sys.stderr.write(__doc__)
        return 2
    label = sys.argv[1]
    files = expand(sys.argv[2:])
    t0 = time.time()
    recs = [census(os.path.realpath(p)) for p in files]
    t1 = time.time()
    meta = {
        "label": label,
        "utc": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t0)) + "Z",
        "epoch": t0,
        "census_seconds": round(t1 - t0, 3),
        "page_size": PS,
        "file_count": len(recs),
        "instrument": os.path.realpath(__file__),
    }
    print("# label=%s utc=%s files=%d page_size=%d census_s=%.3f"
          % (label, meta["utc"], len(recs), PS, t1 - t0))
    print("name\tsize_bytes\ttotal_pages\tresident_pages\tpct_resident\tresident_bytes\terror")
    tot_sz = tot_pg = tot_res = 0
    nerr = 0
    for r in recs:
        nm = os.path.basename(r["path"])
        if "resident_pages" in r:
            tot_sz += r["size_bytes"]
            tot_pg += r["total_pages"]
            tot_res += r["resident_pages"]
            print("%s\t%d\t%d\t%d\t%.3f\t%d\t-"
                  % (nm, r["size_bytes"], r["total_pages"], r["resident_pages"],
                     r["pct_resident"], r["resident_bytes"]))
        else:
            nerr += 1
            print("%s\t%s\t%s\t-\t-\t-\t%s"
                  % (nm, r.get("size_bytes", "?"), r.get("total_pages", "?"),
                     r.get("error", "unknown")))
    if tot_pg:
        print("TOTAL\t%d\t%d\t%d\t%.3f\t%d\t%d_file_errors"
              % (tot_sz, tot_pg, tot_res, 100.0 * tot_res / tot_pg, tot_res * PS, nerr))
    else:
        print("TOTAL\t-\t0\t0\tNO_PAGES_MEASURED\t-\t%d_file_errors" % nerr)
    meta["total"] = {"size_bytes": tot_sz, "total_pages": tot_pg,
                     "resident_pages": tot_res, "resident_bytes": tot_res * PS,
                     "file_errors": nerr}
    meta["files"] = recs
    out = os.environ.get("MINCORE_JSON")
    if out:
        with open(out, "w") as fh:
            json.dump(meta, fh, indent=1)
        print("# json=%s" % out)
    return 0 if nerr == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
