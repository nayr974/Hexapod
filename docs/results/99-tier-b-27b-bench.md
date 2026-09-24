# Results 99: the 27B stand-in wedged the box — the record, and the arithmetic that missed

Box: **gx10-2** (DGX Spark GB10, Ubuntu 24.04 arm64, unified memory). Raw under
`bench/99/gx10-2/` (`standin_27b.sh`). The minute-by-minute record is the 1 Hz
sampler's own file, `~/.local/state/hexapod/1hz/2026-09-24.tsv`
(`bench/87/gx10-2/onehz_span.py`), which is **not** in the repo and is quoted
here because it is the only witness. HEAD `b6a9eb47` when this was written.
Written **2026-09-24 17:5xZ** (`date -u`, this box), recording an incident at
**16:36Z–17:34Z the same day**.

This file is a **record of a failure I caused**. It exists so the next person
to size a load on this box does not repeat it.

---

## 1. What happened, in one paragraph

At **16:36:43Z** I launched `unsloth/Qwen3.8-27B-NVFP4` as a Tier B stand-in on
loopback `:8006` at `--gpu-memory-utilization 0.30`, alongside the live 4B, TTS
and STT. The weights landed in four seconds and fit. Four minutes later, at
**16:40:57Z**, host memory fell from **42.7 GiB to 0.23 GiB in eighteen
seconds** while the GPU-side total did not move. The box did not recover. The
OOM killer never fired and no unit failed — every hexapod unit stayed `active`
and starved. **The robot was mute for 54 minutes.** Ryan power-cycled the
machine at **17:34Z**. The 1 Hz sampler, which is the instrument that would
have recorded all this, was itself starved out at 16:41:13Z and produced **two
rows in the next 55 minutes**.

## 2. The rows

`mem_available_gib` / `mem_free_gib` / `pressure_some_avg10` / `gpu_mem_total_mib`.
Data rows carry 12 fields under a 13-name header (the writer never emits
`tierb_kv_usage`), so the memory columns are `$10 $11 $12` and the GPU total is
`$3`; that mapping was re-checked against a live row before these were read.

**Phase 1 — the weights, 16:36:43→16:36:47Z. They fit.**

```
16:36:43.978Z  gpu 29390 -> 34685  (+5295 MiB)  memavail 61.82
16:36:44.979Z  gpu 34685 -> 44087  (+9402 MiB)  memavail 52.28
16:36:45.979Z  gpu 44087 -> 48325  (+4238 MiB)  memavail 47.65
16:36:46.979Z  gpu 48325 -> 52009  (+3684 MiB)  memavail 44.78
```

Four seconds, **+22,619 MiB** on the GPU total. I had predicted the 27B NVFP4
weights at **22,358 MiB**. That number was right to within 1.2 %.

**Phase 2 — a slow host-side bleed, 16:37→16:39:20Z. GPU flat.**

```
  utc       memavail  memfree  press   gpu_tot
16:37:00     41.47     1.07    0.58    52009
16:37:40     36.91     1.55    0.00    52009
16:38:20     32.46     1.19    1.15    52009
16:39:00     27.95     1.06    0.41    52009
16:39:20     25.65     1.07    0.17    52009
16:39:40     41.06    17.69    0.02    54435   <- reclaimed, looked survivable
16:40:40     42.77    19.25    0.00    52337
```

MemAvailable fell ~110 MiB/s for 140 s with `mem_free` pinned near 1 GiB and the
GPU total unchanged — host page cache against the 17 safetensors shards. At
16:39:40Z it was reclaimed and the box looked like it had survived.

**Phase 3 — the kill, 16:40:57→16:41:13Z. Eighteen seconds.**

```
16:40:56.030Z  memavail  42.64  memfree  19.11  pressure  0.00  gpu 52341
16:41:00.030Z  memavail  32.75  memfree   8.61  pressure  0.00  gpu 52079
16:41:05.032Z  memavail  25.85  memfree   1.55  pressure  0.00  gpu 52079
16:41:09.032Z  memavail  14.30  memfree   0.85  pressure  0.18  gpu 52079
16:41:11.032Z  memavail   4.78  memfree   0.93  pressure  0.32  gpu 52079
16:41:12.033Z  memavail   1.77  memfree   0.80  pressure  0.32  gpu 52079
16:41:13.042Z  memavail   0.23  memfree   0.84  pressure 99.00  gpu 52079
```

**42.4 GiB of host memory in 18 s — about 2.4 GiB/s — with the GPU-side total
flat at 52,079 MiB the whole way.** Whatever took it was not device
allocation. `pressure_some_avg10` went from 0.32 to 99.00 in one sample: there
is no useful warning slope here, the floor is the only signal that arrives in
time.

**After.** The sampler survived to emit two more rows:

```
16:57:47.266Z  memavail  0.93  pressure 95.64  gpu (empty -- nvidia-smi could not run)
17:16:50.425Z  memavail  0.40  pressure 95.64  gpu 52066
17:36:23.393Z  memavail 81.36  pressure  0.00           <- after the power cycle
```

## 3. Three things the record settles

**The OOM killer never fired.** Zero matches for `invoked oom-killer`,
`Killed process` or `oom_reaper` in the entire prior boot (`journalctl -b -1`).
No hexapod unit stopped or failed. `systemd-journald` logged "Under memory
pressure, flushing caches" every few seconds for 54 minutes and the kernel
reclaimed nothing it could hand back. The memory was held where the OOM killer
could not reap it. **Nothing on this box will rescue a bad load. There is no
backstop.**

**NVRM reported the failure four and a half minutes early and it changed
nothing.** `NV_ERR_NO_MEMORY (0x00000051)` from `_memdescAllocInternal` began at
**16:36:45Z**, during phase 1, and repeated hundreds of times. The loader
carried on past it and died at 16:41:13Z. A device-side allocation failure is
not a stop signal here.

**The instrument cannot witness its own incident.** The 1 Hz sampler was
starved out at the moment the data mattered most: two samples in 55 minutes,
one of them with an empty GPU column because `nvidia-smi` could not be
executed. Any monitor that shares the pool with the thing it is monitoring
stops exactly when it is needed.

## 4. The arithmetic, and what was wrong with it

The utilisation block is preserved verbatim in the script header. It reads:

```
held now: 4B 21,374 + TTS 5,953 + STT 1,305 + other 472 = 29,104 MiB
27B NVFP4 weights = 22,358 MiB
at 0.30 the budget is 32,061 MiB -> 9,703 MiB for KV, activations, graphs
loaded total would be 29,104 + 32,061 = 61,165 of 106,870 MiB (57 %)
system reports 72,659 MiB available, so the 32 GiB fits with room
```

Every figure in it is correct, and the weights figure was confirmed by the
record to within 1.2 %. The arithmetic still did not bound anything, because
**every term is a steady-state term.** It describes the server once it is up:
weights resident, KV sized. It has no term for what the *loader* touches on the
way there, and phase 3 shows that term is larger than everything else in the
sum — 42 GiB, arriving in 18 seconds, on the host side, after the weights were
already down.

I want to be exact about the mistake, because "I used too large a fraction" is
the wrong lesson and would have produced the same crash at 0.20. The mistake is
that **I treated `--gpu-memory-utilization` as a bound on the load.** It is not.
It bounds the resident server. On a discrete-GPU box the distinction is cheap —
a bad load fails on the device and the host is fine. On GB10 the loader draws
from the same unified pool as every running service, so a transient the flag
does not cover is taken directly out from under the live 4B, the TTS and the
STT. That is the whole of it, and it is mine: the brief asked for a stand-in,
it did not ask me to skip a bound on the load.

## 5. What follows

1. **Nothing loads on this box without an external watchdog** that holds a PID
   and kills on a MemAvailable floor — not a pressure slope, which phase 3
   shows arrives one sample before the end. Thresholds printed at launch and
   driven once against a fake breach before it is trusted. This is a hard
   precondition on every later part of task 99, **including the 4B stand-in**,
   which is smaller but is not exempt, because nothing here bounds a load by
   size.
2. **The watchdog must not be the 1 Hz sampler**, or anything else that starves
   with the box (§3).
3. The open question for the loader is whether vLLM's compressed-tensors path
   can avoid materialising at BF16 width — a load-format flag or a lazy path.
   That is a read, and it is next.
4. This is also recorded as a rule in `CLAUDE.md` (the GB10 load rule).

**Not established here.** I have no vLLM log from the run — the process died
with the box and nothing was written to disk — so I cannot name the vLLM phase
that consumed the 42 GiB. The record shows *when*, *how fast*, and *that it was
host-side and not device-side*. It does not show *what*, and I have not guessed
at it above.
