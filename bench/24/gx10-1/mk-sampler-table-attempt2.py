#!/usr/bin/env python3
"""Build 09-attempt2-sampler-table.md from rank1-mem.csv and rank1-gpu.csv.

Same code as mk-sampler-table.py (attempt 1), with attempt 2's inputs,
T0 and phase list. Attempt 1's files are the *.attempt1.* ones and are
left untouched.

Run with:  uv run --no-project python bench/24/gx10-1/mk-sampler-table-attempt2.py
(never the system python3; see CLAUDE.md)
"""
import csv, datetime as dt, os

HERE = os.path.dirname(os.path.abspath(__file__))
MEM = os.path.join(HERE, "rank1-mem.csv")
GPU = os.path.join(HERE, "rank1-gpu.csv")
WD60 = os.path.join(HERE, "watchdog.60s.csv")
WD180 = os.path.join(HERE, "watchdog.csv")
OUT = os.path.join(HERE, "09-attempt2-sampler-table.md")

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

def wd(path):
    rows = []
    with open(path) as f:
        r = csv.reader(f); next(r)
        for row in r:
            if len(row) < 4: continue
            rows.append((dt.datetime.strptime(row[0], "%Y-%m-%dT%H:%M:%SZ"),
                         int(row[1]), int(row[2]), int(row[3])))
    return rows
wd60, wd180 = wd(WD60), wd(WD180)

T0 = ts("2026/09/08 06:12:07")          # docker run returned
LAST = ts("2026/09/08 06:50:20")        # container removed, samplers stopped
SWAP_TOTAL_KB = 16777212  # SwapFree at t0 == total; /swap.img 16G, never used

# ---- phases, from rank1-docker.log / watchdog.out / 10-attempt2-kernel.txt ----
PHASES = [
 ("06:12:05", "watchdog armed, pid 48159, 60 s hold (watchdog.out)"),
 ("06:12:07", "rank-1 `docker run` returns; container d87428314362 up"),
 ("06:12:24", "vLLM resolves Glm5NextForConditionalGeneration, max model len 262144"),
 ("06:12:32", "DFlash2DraftModel resolved; **enforce-eager**, cudagraphs off; headless multiproc executor, head 192.168.200.2:29521"),
 ("06:12:39", "worker pid 331: world_size=2 rank=1, waiting on 192.168.200.2:29521"),
 ("06:14:00", "SymmMem/MNNVL unavailable (expected on 12.1)"),
 ("06:14:01", "**ranks met after 1 m 54 s** (attempt 1: 5 m 21 s); TP rank 1 assigned; MARLIN NvFp4 MoE + FLASHINFER_MLA_SPARSE_SM90 chosen; `Loading model from scratch...`"),
 ("06:14:05", "`Checkpoint size: 184.26 GiB. Available RAM: 17.68 GiB`; auto-prefetch disabled"),
 ("06:16:52", "**Loading weights took 166.73 seconds** (attempt 1: 183.50 s); marlin FP4 weight-only repack"),
 ("06:17:19", "**Eagle3 auxiliary layers from config: (6, 15, 25, 34, 43)**; drafter ckpt 2.18 GiB"),
 ("06:17:23", "drafter loaded (3.45 s); **Model loading took 90.77 GiB and 202.03 s**; mamba/attention page sizes aligned"),
 ("06:20:15", "torch threads 20 -> 1 (first time)"),
 ("06:20:17", "encoder cache budget 32242 tokens, profiling 1 video item of max feature size"),
 ("06:20:34", "TileLang compiles `mhc_pre_big_fuse_with_norm_tilelang` (4 s)"),
 ("06:20:39", "TileLang compiles `mhc_post_tilelang` (<1 s)"),
 ("06:22:26", "**Initial free memory 108.96 GiB, reserved 4.14 GiB for KV as specified by kv_cache_memory_bytes, skipped memory profiling**"),
 ("06:22:28", "spec-decode rejection sampler warm-up (vocab 154880, num_spec 7)"),
 ("06:22:30", "ll_bf16 router GEMM warm-up, shape (4096, 288)"),
 ("06:22:31", "**`flashinfer.jit: [Autotuner]: Autotuning process starts ...`**"),
 ("06:23:26", "watchdog hold widened 60 -> 180 s; old pid 48159 stopped by STOP file, new pid 78326"),
 ("06:23:48", "**the four kernel `NVRM ... NV_ERR_NO_MEMORY` lines** (3 here, 1 at 06:23:50); attempt 1 had 157"),
 ("06:23:52", "FlashInfer used for draft-model non-causal attention"),
 ("06:23:58", "**`Autotuning process ends`** -- 1 m 27 s; attempt 1 never got here"),
 ("06:24:00", "TileLang recompiles `mhc_pre_big_fuse_with_norm_tilelang`"),
 ("06:24:48", "TileLang `mhc_fused_tilelang`, then two more pre/fused pairs to 06:25:00"),
 ("06:25:01", "**Kernel JIT monitor activated; mode=warn**"),
 ("06:25:02", "**`Reducing Torch threads from 20 to 1 for serving` -- the last line rank 1 wrote.** Idle-ready, waiting on the head"),
 ("06:47:36", "peer probe: gx10-2 pings 0.21 ms, :22 and :29521 accept, :8000 closed; 267 ESTAB NCCL/TCP conns from here to 192.168.200.2; no NCCL error in rank 1's log"),
 ("06:50:05", "teardown: log captured first, then `docker stop -t 20` (exit 0)"),
 ("06:50:20", "container removed; samplers stopped by PID; watchdog STOP at 06:50:23"),
]
def phase_dt(hms):
    return dt.datetime.strptime("2026/09/08 " + hms, "%Y/%m/%d %H:%M:%S")

# ---- sampler gaps ----
def gaps(series):
    return [(a[0], b[0], (b[0]-a[0]).total_seconds())
            for a, b in zip(series, series[1:]) if (b[0]-a[0]).total_seconds() > 1.9]
mg, gg = gaps(mem), gaps(gpu)

GB = 1024*1024  # kB -> GiB
minav = min(mem, key=lambda r: r[2])
minfree = min(mem, key=lambda r: r[1])
first_below_1g = next((r for r in mem if r[2] < GB), None)
first_below_2g = next((r for r in mem if r[2] < 2*GB), None)
first_below_5g = next((r for r in mem if r[2] < 5*GB), None)
LASTLOG = phase_dt("06:25:02")

def fmt_gib(kb): return f"{kb/1048576:.2f}"

def nearest(series, t, tol=45.0):
    best, bd = None, None
    for r in series:
        d = abs((r[0]-t).total_seconds())
        if bd is None or d < bd: bd, best = d, r
    return (best, bd) if (bd is not None and bd <= tol) else (None, bd)

rows = []
t = T0
while t <= LAST:
    m, md = nearest(mem, t)
    g, gd = nearest(gpu, t)
    ph = [d for (h, d) in PHASES if 0 <= (phase_dt(h)-t).total_seconds() < 30]
    rows.append((t, m, md, g, gd, ph))
    t += dt.timedelta(seconds=30)

L = []
w = L.append
w("# gx10-1 attempt 2: the 1 Hz samplers, one row per 30 s")
w("")
w("Attempt 2 ran 2026-09-08 **06:12:07Z -> 06:50:20Z**, `--kv-cache-memory")
w("4445864591` (4.14 GiB) the only change from attempt 1. Generated by")
w("`bench/24/gx10-1/mk-sampler-table-attempt2.py` (attempt 1's")
w("`mk-sampler-table.py` with attempt 2's inputs, T0 and phase list).")
w("")
w("Sources, both started by `launch-rank1.sh` at 06:12:07Z and stopped by PID at")
w("teardown -- not by the box:")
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
w("Swap: `/swap.img`, 16 GiB, `SwapFree` %d kB at %s and **%d kB at the last" % (mem[0][3], mem[0][0].strftime("%H:%M:%SZ"), mem[-1][3]))
w("sample at %s** -- as in attempt 1, not one page moved, at `vm.swappiness=0`." % mem[-1][0].strftime("%H:%M:%SZ"))
w("")
w("## The table")
w("")
w("`*` would mark a row whose nearest sample is more than 2 s off the 30 s tick.")
w("There are none: see the gap section.")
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
        gw, gu = "%.1f" % g[1], "%d" % g[3]
        if gd > 2: gw += " *"
    else:
        gw = gu = "-"
    w("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
        t.strftime("%H:%M:%S"), els, mf, ma, sw, gw, gu, "<br>".join(ph)))
w("")
w("## Minimum MemAvailable, and when it went")
w("")
w("| | value | UTC | elapsed since launch | relative to the last log line (06:25:02Z) |")
w("|---|---|---|---|---|")
def rel(t):
    d = (t-LASTLOG).total_seconds()
    s = "%dm %02ds" % (abs(int(d))//60, abs(int(d))%60)
    return ("%s before" % s) if d < 0 else ("%s after" % s)
for label, r, col in (("first MemAvailable < 5 GiB", first_below_5g, 2),
                      ("first MemAvailable < 2 GiB", first_below_2g, 2),
                      ("first MemAvailable < 1 GiB", first_below_1g, 2),
                      ("**minimum MemAvailable of the run**", minav, 2),
                      ("**minimum MemFree of the run**", minfree, 1)):
    if r is None: continue
    w("| %s | **%s GiB** (%d kB) | %s | %s | %s |" % (
        label, fmt_gib(r[col]), r[col], r[0].strftime("%H:%M:%SZ"),
        "%d:%02d" % (int((r[0]-T0).total_seconds())//60, int((r[0]-T0).total_seconds())%60),
        rel(r[0])))
w("")
seen = set(); both = []
for r in (first_below_5g, first_below_2g, first_below_1g, minav, minfree):
    if r and r[0] not in seen:
        seen.add(r[0])
        both.append("%s -> MemFree %s / MemAvail %s GiB" % (
            r[0].strftime("%H:%M:%SZ"), fmt_gib(r[1]), fmt_gib(r[2])))
w("Both columns at each of those moments: " + ", ".join(both) + ".")
w("")
w("Note the shape: the **MemFree** floor (0.66 GiB, 06:15:12Z) is in the middle of")
w("the shard read, when `MemAvailable` was still 10.47 GiB -- that is page cache,")
w("and it is reclaimable. The **MemAvailable** floor (0.98 GiB, 06:24:10Z) is inside")
w("the post-autotune TileLang recompiles, 52 s before rank 1 went idle-ready. Neither")
w("floor produced a stall here; attempt 1's floor was 0.04 GiB MemAvailable.")
w("")
w("Minimum MemFree per minute, the whole run (GiB):")
w("")
w("| minute | min MemFree | minute | min MemFree | minute | min MemFree |")
w("|---|---|---|---|---|---|")
perm = {}
for r in mem:
    k = r[0].strftime("%H:%M")
    perm[k] = min(perm.get(k, r[1]), r[1])
keys = sorted(perm)
for i in range(0, len(keys), 3):
    cells = []
    for k in keys[i:i+3]:
        cells += [k, "**%s**" % fmt_gib(perm[k]) if perm[k] < 2*GB else fmt_gib(perm[k])]
    while len(cells) < 6: cells.append("")
    w("| " + " | ".join(cells) + " |")
w("")
w("## The sampler gaps -- there are none worth the name")
w("")
w("Both loops sleep 1 s. In attempt 1 the largest mem-sampler gap was **15 m 12 s**")
w("and the GPU loop lost 1 m 22 s: that was the livelock, measured from inside it.")
w("This run:")
w("")
w("| loop | samples | span | coverage | gaps > 2 s | largest gap |")
w("|---|---|---|---|---|---|")
def cover(series):
    span = int((series[-1][0]-series[0][0]).total_seconds())+1
    return len(series), span, 100.0*len(series)/span
for name, series, g in (("`rank1-mem.csv`", mem, mg), ("`rank1-gpu.csv`", gpu, gg)):
    n, span, pct = cover(series)
    mx = max((d for _, _, d in g), default=max(
        (b[0]-a[0]).total_seconds() for a, b in zip(series, series[1:])))
    w("| %s | %d | %d s | **%.1f %%** | %d | %.2f s |" % (name, n, span, pct, len(g), mx))
w("")
w("Every mem-loop gap, in full (all ten are a single skipped second, ~3.5 min apart,")
w("which is 1 Hz loop drift, not starvation):")
w("")
w("| from | to | gap |")
w("|---|---|---|")
for a, b, d in mg:
    w("| %s | %s | %.1f s |" % (a.strftime("%H:%M:%SZ"), b.strftime("%H:%M:%SZ"), d))
if not mg: w("| (none) | | |")
w("")
w("The GPU loop has **no** gap over 2 s at all; its largest inter-sample delta for")
w("the whole 38 minutes is %.2f s." % max(
    (b[0]-a[0]).total_seconds() for a, b in zip(gpu, gpu[1:])))
w("")
w("**Say it plainly: this box never wedged.** A `cat /proc/meminfo` and an")
w("`nvidia-smi` line were scheduled on essentially every second of the run,")
w("including the seconds when MemFree was under 1 GiB. That is the difference")
w("between attempt 1 and attempt 2 on gx10-1, and it is itself the evidence: the")
w("4.14 GiB pin left the box able to run userspace the whole way through.")
w("")
w("## The watchdog, which never fired")
w("")
w("`watchdog.sh` fires when MemFree < 2 GiB **and** `utilization.gpu` == 0 for N")
w("consecutive seconds. Two runs, both stopped by their STOP file, neither fired:")
w("")
w("| run | pid | hold | csv | ticks | max streak | when |")
w("|---|---|---|---|---|---|---|")
for label, pid, hold, csvn, rws in (("06:12:05Z -> 06:23:26Z", 48159, "60 s", "`watchdog.60s.csv`", wd60),
                                    ("06:23:27Z -> 06:50:23Z", 78326, "180 s", "`watchdog.csv`", wd180)):
    best = max(rws, key=lambda r: r[3])
    w("| %s | %d | %s | %s | %d | **%d** | %s |" % (
        label, pid, hold, csvn, len(rws), best[3], best[0].strftime("%H:%M:%SZ")))
w("")
best60 = max(wd60, key=lambda r: r[3])
w("The 60 s run reached **%d of 60** at %s and broke one second short: MemFree" % (
    best60[3], best60[0].strftime("%H:%M:%SZ")))
w("crossed back over 2 GiB at 06:21:49Z. Those 59 seconds are the CPU-side TileLang")
w("and warm-up window between 06:20:49Z and 06:21:48Z -- GPU genuinely at 0 %,")
w("MemFree genuinely 0.9-1.9 GiB, and the engine perfectly healthy. gx10-2's")
w("watchdog reached 59 as well, which is why the hold was widened to 180 s at")
w("06:23:26Z rather than trusting a 60 s window that both boxes had already grazed.")
w("Under the 180 s hold the largest streak was **%d**." % max(r[3] for r in wd180))
w("")
w("## GPU power and clocks")
w("")
pk = max(gpu, key=lambda r: r[1])
mx = max(gpu, key=lambda r: r[3])
w("- Peak `power.draw`: **%.2f W** at %s (util %d %%, sm %d MHz, %d C)." % (pk[1], pk[0].strftime("%H:%M:%SZ"), pk[3], pk[6], pk[5]))
w("- Peak `utilization.gpu`: %d %% at %s." % (mx[3], mx[0].strftime("%H:%M:%SZ")))
w("- Last sample %s: %.2f W, util %d %%, sm %d MHz, %d C." % (gpu[-1][0].strftime("%H:%M:%SZ"), gpu[-1][1], gpu[-1][3], gpu[-1][6], gpu[-1][5]))
after = [r for r in gpu if r[0] >= phase_dt("06:25:05")]
w("- After the last log line (06:25:02Z) the GPU sits at **%.1f-%.1f W and 0 %% util**" % (
    min(r[1] for r in after), max(r[1] for r in after)))
w("  for the remaining %d minutes: rank 1 loaded, allocated, compiled and then" % int((gpu[-1][0]-phase_dt("06:25:05")).total_seconds()//60))
w("  waited. In attempt 1 the same idle GPU meant reclaim; here it means idle.")
w("")
with open(OUT, "w") as f:
    f.write("\n".join(L) + "\n")
print("wrote", OUT, os.path.getsize(OUT), "bytes")
print("min MemAvailable", minav[2], "kB at", minav[0])
print("min MemFree", minfree[1], "kB at", minfree[0])
print("mem gaps>2s", len(mg), "gpu gaps>2s", len(gg))
