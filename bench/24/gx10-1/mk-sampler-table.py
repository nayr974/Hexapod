#!/usr/bin/env python3
"""Build 07-sampler-table.md from rank1-mem.csv and rank1-gpu.csv.

Run with:  uv run --no-project python bench/24/gx10-1/mk-sampler-table.py
(never the system python3; see CLAUDE.md)
"""
import csv, datetime as dt, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MEM = os.path.join(HERE, "rank1-mem.csv")
GPU = os.path.join(HERE, "rank1-gpu.csv")
OUT = os.path.join(HERE, "07-sampler-table.md")

def ts(s):
    s = s.strip()
    if "." in s.split(" ")[-1]:
        return dt.datetime.strptime(s, "%Y/%m/%d %H:%M:%S.%f")
    return dt.datetime.strptime(s, "%Y/%m/%d %H:%M:%S")

mem = []
with open(MEM) as f:
    r = csv.reader(f); next(r)
    for row in r:
        if len(row) < 4: continue
        mem.append((ts(row[0]), int(row[1]), int(row[2]), int(row[3])))

gpu = []
with open(GPU) as f:
    r = csv.reader(f); next(r)
    for row in r:
        if len(row) < 7: continue
        gpu.append((ts(row[0]), float(row[1].split()[0]), float(row[2].split()[0]),
                    int(row[3].split()[0]), int(row[4].split()[0]),
                    int(row[5].strip()), int(row[6].split()[0])))

T0 = ts("2026/09/08 05:02:19")
SWAP_TOTAL_KB = 16777212  # SwapFree at t0 == total; /swap.img 16G, never used

# ---- phases, from rank1-docker.log / 03-rdma-counters.txt / the journal ----
PHASES = [
 ("05:02:19", "rank-1 `docker run` returns; container 7b509d097c90 up"),
 ("05:02:39", "vLLM resolves Glm5NextForConditionalGeneration, max model len 262144"),
 ("05:02:55", "worker pid 332: world_size=2 rank=1, waiting on 192.168.200.2:29521"),
 ("05:07:08", "Ryan: `sudo sysctl vm.swappiness=0` (journal, boot -1)"),
 ("05:07:38", "rank 0 (gx10-2) joins; TP group forms; SymmMem/MNNVL unavailable, as expected"),
 ("05:07:40", "TP1 starts loading weights (184.26 GiB ckpt, 'Available RAM: 14.82 GiB')"),
 ("05:10:47", "**Loading weights took 183.50 seconds**; marlin FP4 weight-only repack begins"),
 ("05:10:57", "RDMA counters still ~0 on both HCAs (03-rdma-counters.txt)"),
 ("05:11:17", "drafter loaded (3.15 s); **Model loading took 90.77 GiB and 218.0 s**"),
 ("05:13:53", "torch threads 20 -> 1"),
 ("05:13:54", "encoder cache budget 32242 tokens, profiling 1 video item of max feature size"),
 ("05:13:56", "**first NVRM `NV_ERR_NO_MEMORY` in the kernel log** (157 of them to 05:16:28)"),
 ("05:14:23", "TileLang compiles `mhc_pre_big_fuse_with_norm_tilelang` (5 s)"),
 ("05:14:29", "TileLang compiles `mhc_post_tilelang` (1 s)"),
 ("05:16:27", "**Initial free memory 106.56 GiB, reserved 6.0 GiB for KV, skipped memory profiling**"),
 ("05:16:28", "last NVRM `NV_ERR_NO_MEMORY`"),
 ("05:16:31", "spec-decode rejection sampler warm-up (vocab 154880, num_spec 7)"),
 ("05:16:34", "ll_bf16 router GEMM warm-up, shape (4096, 288)"),
 ("05:16:39", "**`flashinfer.jit: [Autotuner]: Autotuning process starts ...` -- the last log line ever**"),
 ("05:16:41", "RDMA counters read: 2.71e9 / 2.73e9 x4-byte units on the two HCAs"),
 ("05:17:16", "last user-space journal line of the boot (a cron PAM session that never closes)"),
 ("05:18:06", "journald starts printing 'Under memory pressure, flushing caches' every 10-17 s"),
 ("05:41:09", "mlx5: enP2p1s0f0np0 link down -- gx10-2 hard-powered by Ryan"),
 ("05:41:51", "mlx5: rocep1s0f0 port 1 link DOWN"),
 ("05:42:35", "last GPU sample"),
 ("05:43:32", "last journal line of the boot; Ryan hard-powers this box"),
 ("05:44:57", "boot 0 starts"),
 ("05:45:01", "dockerd marks vllm_glm53 exited 255 (OOMKilled=false)"),
]
def phase_dt(hms):
    return dt.datetime.strptime("2026/09/08 " + hms, "%Y/%m/%d %H:%M:%S")

# ---- sampler gaps ----
def gaps(series, name):
    g = []
    for a, b in zip(series, series[1:]):
        d = (b[0] - a[0]).total_seconds()
        if d > 1.9:
            g.append((a[0], b[0], d))
    return g
mg = gaps(mem, "mem"); gg = gaps(gpu, "gpu")

# ---- MemAvailable minimum / first below 1 GB ----
GB = 1024*1024  # kB -> GB (GiB really; we say GiB)
minav = min(mem, key=lambda r: r[2])
first_below_1g = next((r for r in mem if r[2] < GB), None)
first_below_2g = next((r for r in mem if r[2] < 2*GB), None)
first_below_5g = next((r for r in mem if r[2] < 5*GB), None)
LASTLOG = phase_dt("05:16:39")

def fmt_gib(kb): return f"{kb/1048576:.2f}"

# ---- 30 s grid ----
def nearest(series, t, tol=60.0):
    best = None; bd = None
    for r in series:
        d = abs((r[0]-t).total_seconds())
        if bd is None or d < bd: bd, best = d, r
    if bd is not None and bd <= tol: return best, bd
    return None, bd

LAST = ts("2026/09/08 05:42:35.861")
rows = []
t = T0
while t <= LAST:
    m, md = nearest(mem, t, 45.0)
    g, gd = nearest(gpu, t, 45.0)
    ph = [d for (h, d) in PHASES if 0 <= (phase_dt(h)-t).total_seconds() < 30]
    rows.append((t, m, md, g, gd, ph))
    t += dt.timedelta(seconds=30)

L = []
w = L.append
w("# gx10-1 attempt 1: the 1 Hz samplers, one row per 30 s")
w("")
w("Sources, both written by `launch-rank1.sh` at 05:02:19Z and killed by nothing --")
w("they stopped because the box stopped scheduling them:")
w("")
w("- `bench/24/gx10-1/rank1-mem.csv` -- `MemFree`, `MemAvailable`, `SwapFree` from")
w("  `/proc/meminfo` at 1 Hz. %d samples, %s -> %s." % (len(mem), mem[0][0].strftime("%H:%M:%SZ"), mem[-1][0].strftime("%H:%M:%SZ")))
w("- `bench/24/gx10-1/rank1-gpu.csv` -- `nvidia-smi -l 1` (`power.draw`,")
w("  `power.draw.instant`, `utilization.gpu`, `utilization.memory`,")
w("  `temperature.gpu`, `clocks.current.sm`). %d samples, %s -> %s." % (len(gpu), gpu[0][0].strftime("%H:%M:%SZ"), gpu[-1][0].strftime("%H:%M:%SZ")))
w("")
w("`memory.used`/`memory.total` are `[N/A]` on GB10 (unified memory), which is why")
w("MemFree from `/proc/meminfo` *is* the GPU memory reading on this box.")
w("")
w("Swap: `/swap.img`, 16 GiB, `SwapFree` %d kB at 05:02:19Z and **%d kB at the last" % (SWAP_TOTAL_KB, mem[-1][3]))
w("sample at %s** -- it never moved by a single page." % mem[-1][0].strftime("%H:%M:%SZ"))
w("")
w("## The table")
w("")
w("`gap` marks a row whose nearest sample is more than 2 s from the 30 s tick: the")
w("1 Hz loop was not scheduled. `-` means no sample within 45 s of the tick at all.")
w("")
w("| UTC | +elapsed | MemFree GiB | MemAvail GiB | swap used GiB | GPU W | GPU util % | phase |")
w("|---|---|---|---|---|---|---|---|")
for (t, m, md, g, gd, ph) in rows:
    el = (t-T0).total_seconds()
    els = "%d:%02d" % (int(el)//60, int(el)%60)
    if m:
        mf, ma = fmt_gib(m[1]), fmt_gib(m[2])
        sw = "%.2f" % ((SWAP_TOTAL_KB - m[3])/1048576)
        if md > 2: mf += " *"; ma += " *"
    else:
        mf = ma = sw = "-"
    if g:
        gw = "%.1f" % g[1]; gu = "%d" % g[3]
        if gd > 2: gw += " *"
    else:
        gw = gu = "-"
    w("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
        t.strftime("%H:%M:%S"), els, mf, ma, sw, gw, gu, "<br>".join(ph)))
w("")
w("`*` = nearest sample more than 2 s off the tick (the sampler was starved).")
w("")
w("## Minimum MemAvailable, and when it went")
w("")
w("| | value | UTC | elapsed since launch | relative to the last log line (05:16:39Z) |")
w("|---|---|---|---|---|")
def rel(t):
    d = (t-LASTLOG).total_seconds()
    s = "%dm %02ds" % (abs(int(d))//60, abs(int(d))%60)
    return ("%s before" % s) if d < 0 else ("%s after" % s)
for label, r in (("first MemAvailable < 5 GiB", first_below_5g),
                 ("first MemAvailable < 2 GiB", first_below_2g),
                 ("first MemAvailable < 1 GiB", first_below_1g),
                 ("minimum MemAvailable", minav)):
    if r is None: continue
    w("| %s | **%s GiB** (%d kB) | %s | %s | %s |" % (
        label, fmt_gib(r[2]), r[2], r[0].strftime("%H:%M:%SZ"),
        "%d:%02d" % (int((r[0]-T0).total_seconds())//60, int((r[0]-T0).total_seconds())%60),
        rel(r[0])))
w("")
w("MemFree at the same moments: " + ", ".join(
    "%s -> %s GiB" % (r[0].strftime("%H:%M:%SZ"), fmt_gib(r[1]))
    for r in (first_below_5g, first_below_2g, first_below_1g, minav) if r))
w("")
w("## The sampler gaps -- the stall, measured")
w("")
w("Both loops sleep 1 s. Every gap longer than 2 s is the scheduler failing to run")
w("a `cat /proc/meminfo` or an `nvidia-smi` line. This is the livelock, seen from")
w("inside it.")
w("")
w("### rank1-mem.csv (%d gaps > 2 s)" % len(mg))
w("")
w("| from | to | gap |")
w("|---|---|---|")
for a,b,d in sorted(mg, key=lambda x:-x[2])[:15]:
    w("| %s | %s | **%s** |" % (a.strftime("%H:%M:%SZ"), b.strftime("%H:%M:%SZ"),
        ("%d m %02d s" % (int(d)//60, int(d)%60)) if d>=60 else ("%.0f s" % d)))
w("")
w("### rank1-gpu.csv (%d gaps > 2 s)" % len(gg))
w("")
w("| from | to | gap |")
w("|---|---|---|")
for a,b,d in sorted(gg, key=lambda x:-x[2])[:15]:
    w("| %s | %s | **%s** |" % (a.strftime("%H:%M:%SZ"), b.strftime("%H:%M:%SZ"),
        ("%d m %02d s" % (int(d)//60, int(d)%60)) if d>=60 else ("%.0f s" % d)))
w("")
if mg: 
    bm = max(mg, key=lambda x:x[2])
    w("Largest mem-sampler gap: **%s**, %s -> %s." % (
        ("%d m %02d s" % (int(bm[2])//60, int(bm[2])%60)), bm[0].strftime("%H:%M:%SZ"), bm[1].strftime("%H:%M:%SZ")))
if gg:
    bg = max(gg, key=lambda x:x[2])
    w("Largest GPU-sampler gap: **%s**, %s -> %s." % (
        ("%d m %02d s" % (int(bg[2])//60, int(bg[2])%60)), bg[0].strftime("%H:%M:%SZ"), bg[1].strftime("%H:%M:%SZ")))
w("")
w("Sampler survival: the mem loop produced %d of the %d seconds between 05:02:19Z" % (
    len(mem), int((mem[-1][0]-T0).total_seconds())+1))
w("and its last line at %s (%.1f %%). The GPU loop produced %d of %d (%.1f %%) to %s." % (
    mem[-1][0].strftime("%H:%M:%SZ"), 100.0*len(mem)/(int((mem[-1][0]-T0).total_seconds())+1),
    len(gpu), int((gpu[-1][0]-T0).total_seconds())+1,
    100.0*len(gpu)/(int((gpu[-1][0]-T0).total_seconds())+1), gpu[-1][0].strftime("%H:%M:%SZ")))
w("")
w("## GPU power and clocks, for the record")
w("")
pk = max(gpu, key=lambda r: r[1])
w("- Peak `power.draw`: **%.2f W** at %s (util %d %%, sm %d MHz, %d C)." % (pk[1], pk[0].strftime("%H:%M:%SZ"), pk[3], pk[6], pk[5]))
w("- Last sample %s: %.2f W, util %d %%, sm %d MHz, %d C." % (gpu[-1][0].strftime("%H:%M:%SZ"), gpu[-1][1], gpu[-1][3], gpu[-1][6], gpu[-1][5]))
mx = max(gpu, key=lambda r: r[3])
w("- Peak `utilization.gpu`: %d %% at %s." % (mx[3], mx[0].strftime("%H:%M:%SZ")))
w("- After the last log line the GPU sits at idle power for 26 minutes: the box was")
w("  not computing, it was thrashing reclaim.")
w("")
with open(OUT, "w") as f:
    f.write("\n".join(L) + "\n")
print("wrote", OUT, os.path.getsize(OUT), "bytes")
print("min MemAvailable", minav[2], "kB at", minav[0])
print("first <1GiB", first_below_1g[0] if first_below_1g else None)
print("largest mem gap", max(mg, key=lambda x:x[2]) if mg else None)
print("largest gpu gap", max(gg, key=lambda x:x[2]) if gg else None)
