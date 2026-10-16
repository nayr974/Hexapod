#!/usr/bin/env python3
"""1 Hz page-cache / memory-pressure sampler spanning a docker pull.

Usage: pullwatch.py <out.tsv> <done-marker-path> <max_seconds> <pull-log-path> <sentinel-file>...

Design rules this instrument obeys (each was a real fault in a prior attempt):
 * every field comes from a real read; a field that cannot be read prints
   "ABSENT:<reason>", never a hardcoded placeholder and never a plausible 0.
 * no rate is emitted for the first sample: a rate needs a prior sample, so
   sample 1 prints "-" for every derived rate rather than dividing by an
   uninitialised counter.
 * a trailer prints the sample count, the wall-clock span, the nominal sample
   count for that span, the shortfall, and the largest inter-sample gap, so a
   coverage hole is VISIBLE rather than inferable.
 * hard ceiling in seconds; exits on the done-marker (a terminal state) too.
"""
import ctypes, os, sys, time

PROT_READ, MAP_SHARED = 0x1, 0x01
MAP_FAILED = ctypes.c_void_p(-1).value
libc = ctypes.CDLL(None, use_errno=True)
libc.mmap.restype = ctypes.c_void_p
libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int,
                      ctypes.c_int, ctypes.c_int, ctypes.c_long]
libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p]
PS = os.sysconf("SC_PAGE_SIZE")


def resident_pages(path):
    """(resident_pages, total_pages) or (None, reason)."""
    fd = addr = None
    try:
        st = os.stat(path)
        size = st.st_size
        if size == 0:
            return None, "zero-length"
        npg = (size + PS - 1) // PS
        fd = os.open(path, os.O_RDONLY)
        addr = libc.mmap(None, size, PROT_READ, MAP_SHARED, fd, 0)
        if addr in (MAP_FAILED, None):
            return None, "mmap:%s" % os.strerror(ctypes.get_errno())
        vec = ctypes.create_string_buffer(npg)
        if libc.mincore(ctypes.c_void_p(addr), size, vec) != 0:
            return None, "mincore:%s" % os.strerror(ctypes.get_errno())
        return sum(1 for b in vec.raw[:npg] if b & 1), npg
    except OSError as e:
        return None, "os:%s" % e.errno
    finally:
        if addr not in (None, MAP_FAILED):
            libc.munmap(ctypes.c_void_p(addr), os.stat(path).st_size)
        if fd is not None:
            os.close(fd)


def meminfo():
    out = {}
    try:
        with open("/proc/meminfo") as fh:
            for ln in fh:
                k, _, rest = ln.partition(":")
                out[k] = int(rest.split()[0])
    except Exception as e:
        return None, "meminfo:%s" % e
    return out, None


def psi(which):
    try:
        with open("/proc/pressure/%s" % which) as fh:
            d = {}
            for ln in fh:
                parts = ln.split()
                scope = parts[0]
                for kv in parts[1:]:
                    k, _, v = kv.partition("=")
                    d["%s_%s" % (scope, k)] = v
            return d, None
    except Exception as e:
        return None, "psi_%s:%s" % (which, e)


def diskstats(dev):
    try:
        with open("/proc/diskstats") as fh:
            for ln in fh:
                p = ln.split()
                if len(p) > 9 and p[2] == dev:
                    return {"sect_read": int(p[5]), "sect_writ": int(p[9])}, None
    except Exception as e:
        return None, "diskstats:%s" % e
    return None, "diskstats:device_%s_not_found" % dev


def main():
    if len(sys.argv) < 6:
        sys.stderr.write(__doc__)
        return 2
    out_p, marker, max_s, pull_log = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
    sentinels = sys.argv[5:]
    dev = "nvme0n1"

    cols = ["seq", "epoch", "utc",
            "MemAvailable_kB", "MemFree_kB", "Cached_kB", "Buffers_kB",
            "Dirty_kB", "Writeback_kB", "Mapped_kB",
            "psi_mem_some_avg10", "psi_mem_full_avg10", "psi_mem_some_total",
            "psi_io_some_avg10", "psi_io_some_total",
            "sect_writ", "sect_read", "disk_write_MBps", "disk_read_MBps",
            "pull_log_bytes"]
    for s in sentinels:
        cols += ["res_pg__" + os.path.basename(s)[:44]]
    cols += ["probe_ms"]

    fh = open(out_p, "w", buffering=1)
    fh.write("# pullwatch start_utc=%s max_s=%.0f dev=%s marker=%s sentinels=%d page_size=%d\n"
             % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), max_s, dev, marker,
                len(sentinels), PS))
    fh.write("\t".join(cols) + "\n")

    t_start = time.time()
    seq = 0
    prev = None           # (epoch, sect_writ, sect_read) -- stays None until sample 1 lands
    stamps = []
    stop_reason = "ceiling_reached"
    while True:
        tick = time.time()
        if tick - t_start > max_s:
            stop_reason = "ceiling_reached"
            break
        seq += 1
        p0 = time.time()
        mi, mi_err = meminfo()
        pm, pm_err = psi("memory")
        pio, pio_err = psi("io")
        ds, ds_err = diskstats(dev)
        row = [str(seq), "%.3f" % tick, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(tick))]
        for k in ("MemAvailable", "MemFree", "Cached", "Buffers", "Dirty", "Writeback", "Mapped"):
            row.append(str(mi[k]) if mi and k in mi else "ABSENT:" + (mi_err or "key_%s" % k))
        row.append(pm["some_avg10"] if pm else "ABSENT:" + pm_err)
        row.append(pm["full_avg10"] if pm else "ABSENT:" + pm_err)
        row.append(pm["some_total"] if pm else "ABSENT:" + pm_err)
        row.append(pio["some_avg10"] if pio else "ABSENT:" + pio_err)
        row.append(pio["some_total"] if pio else "ABSENT:" + pio_err)
        if ds:
            row += [str(ds["sect_writ"]), str(ds["sect_read"])]
        else:
            row += ["ABSENT:" + ds_err, "ABSENT:" + ds_err]
        # rates: ONLY from a real prior sample. First sample prints "-" by construction.
        if prev is None or not ds:
            row += ["-", "-"]
        else:
            dt = tick - prev[0]
            if dt <= 0:
                row += ["ABSENT:nonpositive_dt", "ABSENT:nonpositive_dt"]
            else:
                row.append("%.1f" % ((ds["sect_writ"] - prev[1]) * 512 / 1e6 / dt))
                row.append("%.1f" % ((ds["sect_read"] - prev[2]) * 512 / 1e6 / dt))
        try:
            row.append(str(os.stat(pull_log).st_size))
        except OSError as e:
            row.append("ABSENT:pull_log:%s" % e.errno)
        for s in sentinels:
            r, t = resident_pages(s)
            row.append(str(r) if r is not None else "ABSENT:" + str(t))
        row.append("%.0f" % ((time.time() - p0) * 1000))
        fh.write("\t".join(row) + "\n")
        stamps.append(tick)
        if ds:
            prev = (tick, ds["sect_writ"], ds["sect_read"])
        if os.path.exists(marker):
            stop_reason = "done_marker_present"
            break
        slack = 1.0 - (time.time() - tick)
        if slack > 0:
            time.sleep(slack)

    # ---- coverage trailer: a gap must be visible, not inferable ----
    if stamps:
        span = stamps[-1] - stamps[0]
        nominal = int(round(span)) + 1
        gaps = [stamps[i + 1] - stamps[i] for i in range(len(stamps) - 1)]
        maxgap = max(gaps) if gaps else 0.0
        fh.write("# COVERAGE samples=%d span_s=%.3f nominal_samples_at_1Hz=%d shortfall=%d "
                 "max_intersample_gap_s=%.3f first_utc=%s last_utc=%s stop=%s\n"
                 % (len(stamps), span, nominal, nominal - len(stamps), maxgap,
                    time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stamps[0])),
                    time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stamps[-1])),
                    stop_reason))
    else:
        fh.write("# COVERAGE samples=0 NO_SAMPLES_TAKEN stop=%s\n" % stop_reason)
    fh.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
