"""CPU by /proc delta over a real interval, not ps's lifetime average."""
import json, os, sys, time

def snap(pids):
    out = {}
    for p in pids:
        try:
            f = open(f"/proc/{p}/stat").read()
            fields = f[f.rindex(")") + 2:].split()
            utime, stime = int(fields[11]), int(fields[12])
            rss_pages = int(fields[21])
            out[p] = (utime + stime, rss_pages * os.sysconf("SC_PAGE_SIZE") // 1024)
        except (OSError, ValueError):
            pass
    return out

pids = [int(x) for x in sys.argv[1].split(",")]
dur = float(sys.argv[2])
hz = os.sysconf("SC_CLK_TCK")
a = snap(pids); t0 = time.monotonic()
time.sleep(dur)
b = snap(pids); dt = time.monotonic() - t0
res = {"interval_s": round(dt, 3), "clk_tck": hz, "pids": {}}
tot = 0.0
for p in pids:
    if p in a and p in b:
        pct = (b[p][0] - a[p][0]) / hz / dt * 100.0
        res["pids"][p] = {"cpu_pct_of_one_core": round(pct, 2), "rss_kb": b[p][1]}
        tot += pct
res["total_cpu_pct_of_one_core"] = round(tot, 2)
res["total_rss_kb"] = sum(v["rss_kb"] for v in res["pids"].values())
print(json.dumps(res, indent=2))
