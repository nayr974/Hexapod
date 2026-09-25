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

---

# F.1: the second candidate, and the disk that will not hold it

A **read**, per the brief: "Reported before any byte moves." Nothing was
downloaded, and **F.2 does not start** — the conclusion below is that the room
is not there. Written 2026-09-24 17:5xZ, same box, same HEAD.

Ryan's words that opened Part F, verbatim: *"if not fast enough, Qwen3.6-35B-A3B
is a much better model than the 3.5 4b. Performance should be quite good as its
MOE, but 3.6 was a big leap over 3.5 overall"*.

## The checkpoints

Three on the Hub fit this engine. All read from the Hub API and each repo's
`config.json`; no weights fetched.

| | `nvidia/Qwen3.6-35B-A3B-NVFP4` | `unsloth/Qwen3.6-35B-A3B-NVFP4` | `Qwen/Qwen3.6-35B-A3B-FP8` |
|---|---|---|---|
| revision | `1355db6a0524` | `739af1e7aac3` | `95a723d08a94` |
| size | 23.5 GB / 17 files | 26.5 GB / 19 files | 37.5 GB / 56 files |
| largest file | **10.0 GB** | 5.0 GB | 2.9 GB |
| safetensors shards | 3 | 6 | 42 |
| `quant_method` | **`modelopt`** (MIXED_PRECISION) | **`compressed-tensors`** (mixed-precision) | `fp8` (e4m3) |
| architecture | `Qwen3_5MoeForConditionalGeneration` | same | same |
| vision tower | **yes** | **yes** | **yes** |

Three things to carry forward:

- **All three carry a vision tower** — `vision_config`, `image_token_id`,
  `vision_start_token_id`, `vision_end_token_id`, and a nested `text_config`.
  This is checked from config keys, not from a grep for the string `vision` in
  tensor names; that grep is what produced a wrong "0 vision tensors" earlier
  in this task's week (the tensors are named `model.visual.*`).
- **The two NVFP4 repos do not share a loader.** nvidia's is `modelopt`;
  unsloth's is `compressed-tensors`, the same path the 27B used. G.3's read is
  therefore about unsloth's repo specifically, and nvidia's may or may not
  inherit the answer.
- **nvidia's 10.0 GB single shard is the worst shape for this disk**, because
  the working-set term is driven by the largest file.

## The room

`df` on `/dev/nvme0n1p2` read in bytes, not `-h`, to keep one unit throughout
(GB = 10^9; `df -h`'s "83G" is 82.7 **GiB**, which is 88.9 GB — mixing the two
is a ~7 % error in the direction that flatters the projection):

```
free 88.9 GB (82.7 GiB)   90 % used
```

CLAUDE.md's rule: a bulk download needs **final size + working set**, where the
working set is **workers × the largest file**; and F.2 requires that to clear a
**100 GB margin**. Workers capped at the shard count, since that bounds how
many large files are in flight:

```
candidate               w   size   wset    need   need+100   verdict
nvidia/...-NVFP4        2   23.5   20.0    43.5    143.5     NO
nvidia/...-NVFP4        4   23.5   30.0    53.5    153.5     NO
unsloth/...-NVFP4       2   26.5   10.0    36.5    136.5     NO
unsloth/...-NVFP4       4   26.5   20.0    46.5    146.5     NO
Qwen/...-FP8            2   37.5    5.8    43.3    143.3     NO
Qwen/...-FP8            4   37.5   11.6    49.1    149.1     NO
```

**Every candidate fails, at every worker count.** This is not a tuning problem
and no choice of repo or worker count reaches it: **the 100 GB margin alone
(100 GB) exceeds the free space (88.9 GB)**, so the test fails before the
download's own size is added.

Worth stating plainly, because it is the number Ryan will want: **the downloads
themselves would fit.** The cheapest shape, unsloth at 2 workers, needs 36.5 GB
against 88.9 GB free. What does not fit is the margin the brief requires. Those
are different failures and the brief's rule is the one in force, so **nothing
starts.**

## What would free the room, and why I did not

Two checkpoints hold **272.8 GB** between them:

```
166.9 GB  models--deepseek-ai--DeepSeek-V4-Flash-0731        last touched 2026-09-23
105.9 GB  models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4  last touched 2026-09-21
```

Neither is named by any systemd unit. But both are **referenced by scripts in
this repo** — DeepSeek by `bench/17/partD/verify_checkpoint.py` and
`bench/25/verify_anchor_invariant.py`, Flash-Next by
`deploy/qwen38-flash-recreate.sh`, `deploy/qwen38-exl3-receive.sh` and
`deploy/model-performance-d9d10/argv.py` — and DeepSeek was read **yesterday**.
They are not dead weight that happens to be lying around.

I did not delete, move or prune any of it. I did not create it, and the
standing order is that a worker does not delete data, models or caches it did
not create. **Freeing this space is Ryan's call to name, not mine to take** —
and the decision is worth his attention either way, because at 90 % full this
disk will block the next large download too, whatever it is.

## Where F.2 and F.3 stand

- **F.2 does not start.** The read says the room is not there, which is exactly
  the branch the brief wrote for it: *"If the room is not there, the read says
  so and nothing starts."*
- **F.3 is blocked behind F.2**, so the 35B-A3B cannot be run as a second
  stand-in on this box until either the margin is revisited or space is freed.
- Note that F.2's "it may run beside the 27B bench (disk, not GPU)" is now also
  overtaken by Part G: after the 16:41Z wedge there is no 27B bench running
  beside anything, and G.1 puts any load in an announced outage.

---

# G.2: the watchdog, driven — and the gate that failed open while I built it

`bench/99/gx10-2/watchdog.py` and `bench/99/gx10-2/guarded_load.sh`. Written and
driven 2026-09-24 17:5x–18:0xZ. **No model was loaded for this work** (see the
near-miss in §G.2.4, which is the exception that proves it).

## G.2.1 What it does

A detached process that reads `MemAvailable` from `/proc/meminfo` and
`pressure_some_avg10` from `/proc/pressure/memory` and **SIGKILLs the stand-in
by PID** when either crosses. Both thresholds are printed at launch, and every
action goes to `~/.local/state/hexapod/log/99-watchdog.log`.

Defaults are the brief's: **MemAvailable < 16 GiB**, **pressure_some_avg10 > 20**.

Four design choices, each taken from a row in §2 rather than from taste:

- **Poll 0.25 s.** Phase 3 fell 2.4 GiB/s. From a 16 GiB floor that is ~6.6 s of
  warning; a 1 s poll spends a sixth of it per sample.
- **MemAvailable is primary, pressure is secondary.** `pressure_some_avg10` read
  **0.32 one second before the end and 99.00 at it**. It is a ten-second average
  and it arrives after the fact. It is watched because the brief says to, not
  because it can fire first.
- **`mlockall(MCL_CURRENT|MCL_FUTURE)`, no forking in the loop.** §3 established
  that the 1 Hz sampler starved out exactly when its data mattered. Handles are
  opened once and re-read with `seek(0)`; nothing is exec'd while guarding.
  `ps` reports the process in state **`SL`** — the `L` is the lock, confirmed
  independently of the process's own claim.
- **SIGKILL, and the cgroup before the PID.** A graceful vLLM shutdown needs
  memory that does not exist at the floor. And vLLM spawns EngineCore worker
  children: killing only the main PID leaves them holding the memory the kill
  was for, so the unit's cgroup is killed first and the PID second as a backstop.
  Neither step matches a command line — `pkill -f` is not used anywhere.

Footprint while guarding: **RSS 32 MiB, 0.0 % CPU.**

## G.2.2 The drives

Six, all against decoys — never a real engine. A fake breach is made by
inverting a threshold, so the real comparison and the real kill path execute.

| # | drive | result |
|---|---|---|
| 1 | floor breach (`--mem-floor-gib 999`) | BREACH on sample 1, SIGKILL sent, decoy dead |
| 2 | pressure breach (`--pressure-ceil -1`) | BREACH on sample 1, decoy dead |
| 3 | guarded process exits by itself | "exited on its own … no action taken", clean |
| 4 | PID already dead at launch | **ABORT, exit 2** — refuses to pretend to guard |
| 5 | guard up first, load started after | MainPID resolved in 2.1 s, then killed on breach |
| 6 | cgroup-first ordering, load with children | cgroup kill exit 0, children reaped, none orphaned |

Exit codes: `0` acted or clean, `2` nothing to guard, `3` timed out with the
load still up (logged as **"THE LOAD IS NOW UNGUARDED"** — a watchdog that
gives up says so).

## G.2.3 Guard before load

G.2 says the watchdog starts *before* the load, but `--pid` needs a PID that
does not exist yet. `--await-unit` closes that: the watchdog starts, prints its
thresholds, locks its pages, and *then* polls for the load unit's `MainPID`.
`guarded_load.sh` starts the watchdog, waits for it to be `active`, and only
then starts the load. There is no window in which a load runs unguarded. Both
go into their own `systemd-run --user --collect` units — their own cgroups, not
harness background tasks, which do not survive the session.

## G.2.4 The gate failed open, and started the 27B

This belongs in the record because it nearly repeated the wedge.

`guarded_load.sh` carries a G.1 gate: refuse to load anything while the live
Tier B, TTS and STT are up, because G.1 puts a stand-in inside an announced
outage and that window is Ryan's to open. I wrote the gate against **guessed
unit names on the wrong bus** — `hexapod-tier-b-vllm`, `hexapod-tts`,
`hexapod-stt`, queried with `systemctl` (system). The real units are
`tier-b-vllm.service`, `tts-qwen3-vc.service` and `stt-nemo-speech.service`,
and they are **`--user`** units.

So every probe answered "not active". `LIVE` stayed empty. The gate concluded
the engines were stopped and **started the 27B load with all three running** —
the exact configuration that wedged the box at 16:41Z. I ran it expecting a
refusal, saw `3/3 both up`, and stopped both units within seconds. MemAvailable
never left 80 GiB, nothing reached port 8006, and the engines were untouched.

The bug is not the typo. It is that **the gate treated "I could not find it" as
"it is not running."** A probe that fails to resolve returns the same falsy
answer as a probe that resolves to "stopped", and the code could not tell them
apart — the same shape as this task's earlier errors: a value correct about
what it measured and wrong about what it was taken to mean.

The gate now **fails closed**. It reads `LoadState` for each name first; a name
that does not resolve to a `loaded` unit is a **refusal (exit 5)**, not a pass.
Both paths are driven: with the engines live it refuses with exit 3 and starts
nothing; with the old guessed name it refuses with exit 5 and starts nothing.

There is a second, quieter instance of the same mistake, caught before it got
anywhere: `systemctl is-active hexapod-1hz.service` was read on the system bus,
reported `inactive`, and I took the 1 Hz sampler for stopped. It is `--user`
and it is **running** — it wrote the row at 18:00:36Z. Same wrong bus, same
falsy answer. It never reached a commit, and
`docs/results/78-tts-standin-levers.md:18` already recorded it correctly as
"`hexapod-1hz.service`, `systemd --user`, enabled and active".

Which is the same shape as §G.3.4 below: **the correct fact was already written
down in this repo, and I produced a wrong one by measuring badly instead of
reading it.** That is the repeating error of this task, not the individual
typos.

## G.2.5 Box state after all of this

All four `--user` units active (`tier-b-vllm`, `tts-qwen3-vc`,
`stt-nemo-speech`, `hexapod-1hz`); MemAvailable **81.04 GiB**; pressure
`some avg10=0.00`; the four GPU pids unchanged from the post-power-cycle
baseline (4086 = 21,090 MiB, 41072 = 5,605, 42707 = 1,252, 41291 = 447); `:8004`
and `:18801` both answering 401, i.e. listening and demanding auth. Nothing on
`:8006`.

## G.2.6 What is still not satisfied

The watchdog is built and driven, so **(3) is done**. It does not by itself
unblock a load: **G.1 still requires an announced outage**, with the live
engines stopped and Ryan told the window before it opens. `guarded_load.sh`
refuses until that is true, and opening it is not a worker's call. G.3's read
is next and is a read.

---

# G.3: can the loader be told not to build the transient? — a read

A **read** of vLLM 0.28.0 in `/home/ryan/venvs/vllm` and of this repo's own
results. Nothing was loaded, started or changed. Line numbers are from the
installed package, not from upstream main.

## G.3.1 The premise does not hold: there is no BF16 transient to switch off

G.3 asks whether the compressed-tensors loader can be told not to build "the
BF16-sized transient". Reading the two paths this checkpoint actually takes:

- `…/compressed_tensors/schemes/compressed_tensors_w4a4_nvfp4.py:95`
  `process_weights_after_loading` **keeps the weights packed** — it renames
  `weight_packed` to `weight`, then computes global scales and alphas. Nothing
  is widened.
- `…/compressed_tensors/compressed_tensors_moe/compressed_tensors_moe_w4a4_nvfp4.py`
  — the MoE path the 27B uses.

A grep across both for `dequant`, `torch.bfloat16`, `torch.float16` and casts
returns **nothing**. Neither NVFP4 path materialises a half- or
bfloat16-precision copy of the weights in vLLM 0.28.

So the answer to G.3 as asked is: **there is no flag, because there is no such
transient.** The 42 GiB in phase 3 was something else, and any plan built on
"disable the BF16 expansion" would have changed nothing.

## G.3.2 `--safetensors-load-strategy` is real, and it does not help here

`vllm/config/load.py:14` defines
`SafetensorsLoadStrategy = Literal["lazy","eager","prefetch","torchao"]`, exposed
as `--safetensors-load-strategy` (`engine/arg_utils.py:939`). Reading
`model_loader/weight_utils.py:850-910`:

- the **default (`None`) is already memory-mapped lazy loading**;
- auto-prefetch turns on **only** when the filesystem is NFS/Lustre *and* the
  checkpoint fits in 90 % of available RAM;
- on a local non-network filesystem it logs that auto-prefetch is disabled.

This box's checkpoints are on local `/dev/nvme0n1p2`. So the run already used
the lazy path, and passing `lazy` explicitly is a no-op. `eager` would be
strictly worse — it reads whole files into CPU RAM.

This also settles phase 2: the ~110 MiB/s bleed from 16:37 to 16:39:20Z was
**reclaimable mmap page cache**, not an allocation. The record shows the kernel
reclaiming it at 16:39:40Z (MemAvailable 25.65 → 41.06, MemFree 1.07 → 17.69).
Phase 2 was never the danger. **Phase 3 was, and it is still unnamed.**

## G.3.3 What took the 42 GiB: not established

Phase 3 began **after** the weights were resident and with the GPU total flat,
so it is a startup step that runs post-load. In this build the candidates are:

- the **memory-profiling forward pass**, which for this model runs with dummy
  multimodal inputs — the stand-in passed `--limit-mm-per-prompt '{"image":4}'`,
  so it profiles four images' worth of activations;
- **torch.compile / AOT compilation** — `VLLM_USE_AOT_COMPILE=True` and
  `VLLM_USE_STANDALONE_COMPILE=True` in this install;
- **CUDA graph capture**;
- `VLLM_WORKER_MULTIPROC_METHOD=**fork**`, which forks a process that was
  holding ~22 GiB resident.

**I am not choosing between these.** No vLLM log survived the wedge, and
picking a culprit from timing alone is the same move that produced the
utilisation arithmetic in §4. Naming it costs one load in an announced outage
with the log written to disk, and that is the cheapest decisive read available.

## G.3.4 The number I needed was already in this repo

G.3's second half asks whether gx10-1's runtimes load a 27B within weights plus
a small margin. Looking for that, I found something more directly damning.

`docs/results/55-exl3-swap.md:759`, written 2026-09-21, three days before my
load, about gx10-1:

> **During boot 8's weight load `MemAvailable` fell to about 4 GiB.**

and the paragraph under it records the desktop stack starving at that floor with
**"Swap untouched, pressure zero"** — the identical signature as 16:41Z, where
pressure read 0.32 one second before the end. Task 55 also records a serving
engine at 0.8 leaving **2.67 GiB of 121.63**, and concludes, in its own words,
that "on this unified pool the engine's utilisation **is** system memory".

Further, `docs/results/58-lil-nvfp4-swap.md:543` records that gx10-1 has run
MiaAI's `memwatch.sh` as a transient `--user` service during loads since
task 58, with floors of **6 GiB available / 2 GiB free**, and that it is "an
actor" — it stops the container itself.

So: a previous load of this shape had been measured, the measurement was
written down, the failure mode was described, and a watchdog for it already
existed on the sibling box. CLAUDE.md's GB10 rule says the load cost is "read
from the 1 Hz record of a previous load of that shape before a stand-in is
started, **never computed from the weight size**". I computed. The read was
three days old and one file away.

For the record, my floor (16 GiB) is well above gx10-1's memwatch (6 GiB). That
is deliberate and stays: gx10-2 serves speech, phase 3 fell 2.4 GiB/s, and a
6 GiB floor at that rate is under three seconds of margin.

## G.3.5 What this changes for the next attempt

1. **Drop the BF16 line of attack.** There is nothing to disable.
2. **Do not pass `--safetensors-load-strategy`.** The default is already lazy on
   local disk.
3. **Bound the post-load phases instead**, since that is where the spike landed:
   `--enforce-eager` (no graph capture), `--limit-mm-per-prompt '{"image":0}'`
   if the bench does not exercise vision, and lower `--max-num-seqs` /
   `--max-model-len` for the first load. These shrink exactly the profiling and
   capture steps that ran during phase 3. **None of them is a substitute for the
   watchdog**, because none is measured on this box yet.
4. **Capture vLLM's log to disk from the first line.** The wedge cost us the one
   artifact that would have answered §G.3.3.
5. Ask gx10-1 for its EXL3/NVFP4 **load-time** MemAvailable floor rather than
   its serving footprint. Task 56 records boot durations and KV sizes at
   util 0.75 but not the host dip across the load; task 55's "about 4 GiB" is
   the closest figure and it is a read over ssh, not an instrument trace.

---

# D.5 precondition: what the record says a 4B stand-in costs

Planning's ruling of 2026-09-24: the 4B stand-in is a load of a **known shape**,
so it may run under `guarded_load.sh` beside the live engines at the quiet gate,
**after** the prior loads' MemAvailable dip is read from the 1 Hz record and the
headroom stated here — and **if the dip left under 30 GiB at any second, it
waits for the outage instead.**

## The loads that are actually in the record

Planning said three. The record holds **four**, and it is worth saying how they
were found, because the obvious method gives the wrong answer.

Going by unit-start events, **exactly one** `tier-b-vllm` start falls inside the
1 Hz record's coverage (the record begins 2026-09-23 22:18Z; the only start
after that is today's 17:34:01Z boot). And that one is **useless for this
purpose**: the sampler did not resume until 17:36:23Z, by which time `gpu_tot`
already read 27,142 MiB — the weights were down. Its transient is in the gap.

So the loads were found in the record itself, by looking for the shape rather
than the name: `gpu_tot` jumps over 3,000 MiB. Four qualify, all on 2026-09-24,
each a **single new pid** that grows while the live 4B (pid 4037165, 21,374 MiB)
and the other three baseline pids hold steady:

```
05:21:26Z  new pid 2662712  ->  10,859 MiB      peak gpu_tot 41,029
05:25:14Z  new pid 2664959  ->  21,216 MiB      peak gpu_tot 50,326
05:37:27Z  (same shape)                         peak gpu_tot 50,092
06:05:44Z  (same shape)                         peak gpu_tot 50,178
```

The 05:25 load grows to **21,216 MiB — within 158 MiB of the live 4B's 21,374**,
so it is a full 4B stand-in at matching utilisation. That is D.5's shape.

## The dip

```
window                  min MemAvailable      samples
05:21:00 - 05:24:00        52.97 GiB            180
05:25:00 - 05:30:00        44.95 GiB            299
05:37:00 - 06:01:00        45.36 GiB           1440
06:05:00 - 06:15:00        45.14 GiB            600
```

**Worst observed: 44.95 GiB at 05:26:55Z.** Against planning's 30 GiB bar that
is **14.95 GiB of headroom**, so the condition is met and D.5 does not wait for
the outage.

**The record is continuous across all of it** — 3,599 rows in the 3,600 seconds
of 05:15–06:15Z, no gap over 2 s. This check is not decoration: §3 established
that this sampler stops writing under the conditions that matter most, so a
minimum computed over a record with a hole in it would mean nothing. There is no
hole here.

## How D.5 is launched

`guarded_load.sh` gained `--known-shape <worst-observed-GiB>`, the narrow case
this ruling describes. It is not a way around G.1 — without the flag the script
still refuses while the engines are up, and the flag **requires the measured
figure to be passed at the call site**, so the number is stated rather than
assumed. It also refuses an incoherent pair: if the floor is not below the worst
the shape has actually shown, the watchdog would fire on normal behaviour, and
the script exits 6 rather than run on it.

**The floor for D.5 is raised from 16 GiB to 30 GiB**, deliberately. 16 GiB is
the right floor for an unmeasured load, where the only question is whether the
box survives. This load is authorised *because* it stays above 30, so falling
under 30 means it is no longer behaving like the shape that was authorised, and
that — not survival — is the thing worth killing on. It still leaves 14.95 GiB
below the worst observed, about six seconds at phase 3's rate.

---

# F.2 (2026-09-24): the disk freed on Ryan's word, and the 35B-A3B fetched

## The deletion

F.1 concluded no candidate fit, because the 100 GB margin alone exceeded the
free space. That was put to Ryan, and he answered in his own terminal —
**"delete deepseek if you need my approval"** — after planning had relayed the
same intent earlier. The relay was not treated as the approval; his own word
was. This is recorded because the ordering is the point: a peer session cannot
authorise an irreversible delete of data a worker did not create, and this
worker held a 166.9 GB removal for about half an hour rather than act on
hearsay.

Removed: `models--deepseek-ai--DeepSeek-V4-Flash-0731`, one path, one snapshot
(`7872f01b…`), **166.9 GB**. Nothing else was touched.

```
df BEFORE   free  88.8 GB (82.7 GiB)   90 % used
df AFTER    free 255.7 GB (238.2 GiB)  72 % used
```

Kept and verified present afterwards, as planning specified: Flash-Next
(`models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4`, 99 G) and the small
`models--drowzeys--keys-DeepSeekV4-Flash-GA-0731-…` variant (12 K).

**Two repo scripts reference the removed path** —
`bench/17/partD/verify_checkpoint.py` and `bench/25/verify_anchor_invariant.py`.
Noted, **not repaired**, per planning. Also flagged to Ryan before he decided:
the checkpoint had been read on **2026-09-23**, the day before, which sits
oddly beside "we do not plan to use it at this time". He decided with that in
front of him.

## The download

`bench/99/gx10-2/download_35b.sh`, run as the transient `--user` unit
`hexapod-99-download` — its own cgroup, its own log at
`~/.local/state/hexapod/log/99-download-35b.log`, not a harness background
task.

**Which of F.1's three, and why.** F.1 deliberately chose none — it reported
that all three failed the margin. With the room freed all three fit, so the
choice was made here:

> **`unsloth/Qwen3.6-35B-A3B-NVFP4` @ `739af1e7aac3`**, 26.5 GB, 6 shards,
> largest 5.0 GB, `quant_method: compressed-tensors`.

- **compressed-tensors is the loader G.3 actually read.** Neither its linear
  nor its MoE NVFP4 path dequantises to BF16; weights stay packed. nvidia's
  copy is `quant_method: modelopt` — a different loader whose transient nobody
  here has measured. After 16:41Z, the verified path wins over the 3 GB saving.
- **Largest shard 5.0 GB against nvidia's single 10.0 GB.** The working set is
  workers × largest file, so nvidia's shape costs twice as much per worker, and
  CLAUDE.md records that a stopped `hf` download does not resume: every stop
  pays its in-flight bytes twice.
- Qwen's FP8 copy (37.5 GB) is the fallback if compressed-tensors turns out not
  to serve this architecture.

**Workers chosen for the disk, not the link:** 4 × 5.0 GB = 20 GB working set,
+ 26.5 GB final = 46.5 GB, which clears the 100 GB margin against 255.7 GB free
with ~109 GB to spare. 8 would also have cleared it; the margin is the point and
the link was not the bottleneck.

**Result: rc=0** in about four minutes (18:51:46 → 18:55:51Z).

```
df BEFORE   free 255.7 GB
df AFTER    free 229.3 GB   (used 75 %)
```

Verified against the Hub manifest rather than assumed: snapshot
`739af1e7aac320af1682ed1e0cce369af4c5265d`, **6 safetensors shards totalling
26.5 GB**, 18 local files against the API's 19, **zero `.incomplete` files
left**. The single absent file is `.gitattributes`, which `hf download`
excludes by design — checked rather than waved past, because an unexplained
file-count gap is exactly the shape of this task's other errors.

## What has NOT happened

**Nothing has been loaded.** F.2 is a download. The 35B-A3B's first load, like
the 27B's second attempt, waits for the announced outage of Part G with vLLM's
log captured to disk from the first line. Neither is tonight unless Ryan opens
the window.

---

# The outage, 19:32–19:42Z: the 42 GiB phase is NAMED, and the outage does not fix it

First announced outage under Part G. Ryan's standing order is that he does not
care about outages, and his own grant in this terminal ("I authorize any action
you need to take on this box") is what it ran on. **Robot mute 19:32:39Z →
19:42:0xZ, 9.5 minutes** — the load died early and the window was closed rather
than spent.

Units stopped: `tier-b-vllm`, `tts-qwen3-vc`, `stt-nemo-speech` (all `--user`).
`hexapod-1hz` stayed up; it is the record and this was the load it exists to
witness. MemAvailable with them down: **113.90 GiB**, against ~70 at the 16:41Z
attempt.

**The argv was not changed.** The same command that wedged the box, including
`--gpu-memory-utilization 0.30`. The variable under test was the outage, not the
flags, and changing both would have answered neither.

The one thing added: the load's **own log on disk from the first line**
(`systemd-run --property=StandardOutput=append:`). The 16:41Z process died with
its output, which is the sole reason the phase went unnamed for three hours.
Kept at `/home/ryan/.local/state/hexapod/log/99-standin-27b-20260924T193254Z.log` (12K, 44 lines) — named here rather than copied under `bench/`.

## G.3.3 is answered: the memory PROFILING pass

```
19:33:24  vLLM: "Filesystem type for checkpoints: EXT4. Checkpoint size: 21.81 GiB.
                 Available RAM: 87.92 GiB."
19:33:24  vLLM: "Auto-prefetch is disabled because the filesystem (EXT4) is not a
                 recognized network FS (NFS/Lustre)."        <- G.3.2, confirmed live
19:36:29  vLLM: "Loading weights took 185.35 seconds"
19:36:30  vLLM: "Model loading took 21.34 GiB memory and 188.45 seconds"
19:36:30  vLLM: "Encoder cache will be initialized with a budget of 16384 tokens,
                 and profiled with 1 image"
19:36:41  vLLM: "torch.compile took 9.73 s in total"          <- LAST LINE IN THE LOG
19:37:08  watchdog: BREACH pressure_some_avg10 21.30 > 20.00, SIGKILL
```

The log contains **zero** matches for KV cache sizing, `Capturing CUDA graph` or
API startup, so it never reached any of them. The collapse sits entirely
between `torch.compile` completing and KV sizing logging anything, and in
vLLM v1 that step is the **memory-profiling forward pass**.

The 1 Hz record over the same seconds, with the GPU total flat throughout:

```
19:36:30   memavail  89.13   memfree 26.63   press 0.00   gpu 22761
19:36:45   memavail  77.80   memfree 14.65   press 0.00   gpu 23421
19:37:00   memavail  30.08   memfree  0.78   press 1.20   gpu 23421
19:37:07   memavail  25.69  <- minimum        press 21.30
```

**~48 GiB of host memory in ~22 s, with `gpu_mem_total` unmoved at 23,421 MiB.**
Same magnitude, same position and same host-side signature as the morning's
42.4 GiB in 18 s. The G.3.3 candidate list collapses to one: not the loader
(weights logged complete at 21.34 GiB), not compile (9.73 s, logged complete,
and served from a **cached AOT artifact**), not graph capture (never reached).

## The negative, which is the more useful half

**The outage did not save it.** vLLM's own line records **87.92 GiB available
RAM** when weight loading began — nearly 18 GiB more than the morning had — and
the profiling pass still took the box down. So the phase wants more than ~45 GiB
beyond the resident weights, and **G.1's outage is necessary but not sufficient
for the 27B at these flags.** Stopping the speech engines is not the fix; it
only buys room this step is happy to eat.

## The watchdog, and a thing I had wrong

It fired at **19:37:08.308Z** after 1014 samples / 253.5 s, cgroup-killed then
SIGKILLed by PID, and the box was back to **114.82 GiB within seconds**. Against
the morning: 0.23 GiB, 54 minutes mute, a power cycle by Ryan.

**It fired on PRESSURE, not on the floor** — `pressure_some_avg10` 21.30 > 20,
with MemAvailable at 25.45 GiB and the 16 GiB floor still 9 GiB away. In §G.2.1
I wrote that pressure "arrives after the fact" and kept it only because the
brief said to. On this load it was the threshold that worked, and the floor I
argued for would have let the load run ~9 GiB further before acting. The brief
was right and my reasoning from one sample of the morning's numbers was wrong.

---

# Window 2, 19:43–20:1xZ: five arms, five kills, and the flag that was never tried

Second announced outage. Five loads, every one killed by the watchdog, **no
wedge**. The elimination sequence is the result; the last step is a source read
rather than a load, and it names a flag none of the five arms set.

## The arms

| # | model | change from the failed 16:41Z argv | killed at | threshold |
|---|---|---|---|---|
| 1 | 35B-A3B | (its own recipe, util 0.35) | 15.83 GiB | floor |
| 2 | 27B | `image:1`, `max-num-seqs 2` | 15.93 GiB | pressure 17.39 |
| 3 | 27B | `image:0` | 15.25 GiB | floor |
| 4 | 27B | `image:1, video:0` | 15.52 GiB | floor |
| 5 | 27B | `image:1, video:0`, `max-model-len 4096` | ~15.5 GiB | floor |

Plus window 1's 27B at the original argv: killed at 25.45 GiB on **pressure
21.30**. Six loads, six clean kills, **two on pressure and four on the floor**.

**That settles the threshold question I got wrong twice.** After window 1 I
wrote that pressure was the threshold that worked and my 16 GiB floor was too
slow; after arm 1 I corrected that to "both earn their place". The six-load
record supports the second statement and not the first: the floor caught four,
pressure caught two, and neither alone would have caught all six. Both stay.

## What each arm eliminated

- **Arm 1 refuted a prediction I registered before the run.** I expected the
  35B-A3B to survive because only ~3B parameters are active. It died in the
  same phase, ~69 GiB in ~21 s. A dense 27B and a 3B-active MoE, 21.34 and
  23.27 GiB of weights, one with a cached compile (9.73 s) and one cold
  (26.54 s), fail identically. **The profile does not scale with active
  parameters, weights, or compile.**
- **Arm 2 was a no-op dressed as a test, and only its log shows it.** The
  profile line is byte-identical in the `image:4` run, the `image:1` run and
  the 35B's: *"profiled with 1 image items of the maximum feature size."*
  **vLLM profiled one image in every run, including the one told to allow
  four.** `--limit-mm-per-prompt` never sized the profiling pass, so the dial
  was already where arm 2 moved it.
- **Arm 3 made it worse and said why.** With `image:0` the line changed
  modality — *"profiled with 1 **video** items of the maximum feature size"* —
  followed by transformers warning that *"Qwen3VL video processing does not
  apply the per-frame pixel cap … so some videos cost far more tokens."*
  Closing images did not remove the profile; it fell **through** to the more
  expensive modality.
- **Arm 4 closed video and landed back on image**, same cost. So neither the
  count nor the modality is the term.
- **Arm 5 moved `--max-model-len` 16384 → 4096 and the encoder budget did not
  move**: still *"a budget of 16384 tokens"*. **The encoder budget is not
  derived from the model length.**

## The mechanism, from the source

`vllm/v1/worker/gpu_model_runner.py`, `profile_run()`:

```python
dummy_modality = mm_budget.get_modality_with_max_tokens()
max_mm_items_per_batch = mm_budget.mm_max_items_per_batch[dummy_modality]
```

with `get_modality_with_max_tokens()` (`multimodal/encoder_budget.py:189`)
returning `max(mm_max_toks_per_item.items(), key=lambda x: (x[1], x[0]))` — the
**most expensive** modality the model supports. The comment above it is
explicit:

> "Currently model is profiled with a single non-text modality with the max
> possible input tokens even when it supports multiple."

That is the whole behaviour: one item, the priciest modality, maximum feature
size, regardless of the limits — which is why arms 2–5 could not move it.

## The flag that was never tried

The same function has two exits nobody took:

1. **`skip_mm_profiling`** — a real CLI flag, `--skip-mm-profiling`
   (`engine/arg_utils.py:598`, `config/multimodal.py:217`): *"skips multimodal
   memory profiling and only profiles with language backbone model during
   engine initialization. This reduces engine startup time but shifts the
   responsibility to users for estimating the peak memory usage of the
   activation of multimodal encoder and embedding cache."*
2. **all modality limits 0 together with `--enable-mm-embeds`**, which logs
   *"Skipping encoder profiling for embedding-only mode"*. Arm 3 set only
   `image:0` and arm 4 left `image:1`, so neither reached this branch; it needs
   **every** modality at 0.

**(1) is the one to try**, and its documented caveat — that it hands peak-memory
estimation back to the operator — is exactly the trade this box can now afford,
because the watchdog is the estimate. **This has not been run.** It is a
prediction from a source read, and it belongs in the next window, not in this
file as a result.

## Not established

No load has completed on this box. **There is still no 27B or 35B-A3B
measurement of speed or quality here** — Parts B, C and D remain unrun for
both, and F.3 with them. What this window establishes is why they do not start
and which single flag is worth the next attempt.

---

# Window 3, 20:14–20:27Z: the documented flag works, and the cost does not move

Three arms, three kills, **eight loads across three windows and not one has
served a request**. This window's value is a chain of eliminations ending in a
number that refuses to move.

| # | arm | flags beyond the original | killed at |
|---|---|---|---|
| 6 | 27B | `image:1, video:0`, seqs 2, `--skip-mm-profiling` | 15.82 GiB |
| 7 | 35B-A3B | `--skip-mm-profiling`, util 0.35 | 15.80 GiB |
| 8 | 27B | arm 6 **+ `--max-num-batched-tokens 2048`** | 15.87 GiB |

## The flag does what it says, and it is not enough

Arm 6's log carries *"Skipping memory profiling for multimodal encoder and
encoder cache."* — `--skip-mm-profiling` worked exactly as documented. The load
died anyway, ~73 GiB in 24 s, with `torch.compile` at **0.41 s** from cache and
the GPU flat at 23,029 MiB. **With multimodal profiling skipped entirely, the
language-backbone profile alone still takes the box down.** The encoder is
exonerated.

Arm 7 put the remaining question to a 3B-active MoE and it died identically. A
disjunction registered before that run — *survive and the term is the dense
backbone; die and the term is the batch width* — resolved to the second.

## Arm 8 tested the batch width, and the flag was applied

vLLM's own `non-default args` line records `'max_num_batched_tokens': 2048` and
`'skip_mm_profiling': True`, so this is **not** another arm 2: the dial was
genuinely turned, from the 16384 a VL model's embedding size forces down to
vLLM's own default. It died at 15.87 GiB.

## The number that will not move

Host memory consumed in the final phase, per arm:

```
27B original          89.1 GiB      27B video:0            72.4 GiB
35B-A3B               68.3          27B skip-mm            73.3
27B image:1 seqs 2    98.6          35B skip-mm            78.2
27B image:0           95.5          27B batch 2048         73.8
```

**`--max-num-batched-tokens 2048` moved it by 0.5 GiB against `skip-mm` alone.**
Across dense and MoE, cached and cold compile, four multimodal configurations,
a model length cut 4×, the encoder profile removed outright and the batch width
cut 8×, the cost stays between 68 and 99 GiB. Every flag vLLM exposes for this
has now been turned and the number has not responded to any of them.

## The lead that is not tonight's

Both checkpoints are **hybrid Mamba** models:

```
config.py:605     "Mamba cache mode is set to 'align' for
                   Qwen3_5ForConditionalGeneration by default when prefix
                   caching is enabled"
interface.py:911  "Setting attention block size to 1568 tokens to ensure that
                   attention page size is >= mamba page size."
interface.py:935  "Padding mamba page size by 0.13% ..."
```

Mamba state is allocated per sequence at state width, not per token, which is
why a batch-width cut would not touch it — and it is allocated around the point
every one of these loads dies. **This is a hypothesis from two log lines and
nothing more.** No arm tested it, `--mamba-cache-mode` was never set, and it is
recorded as the next brief's starting point rather than as a finding.

Planning's instruction was to stop if arm 8 died with the same signature,
because the remaining dial is the engine itself. It did, and the loads stopped.

## The watchdog, after eight

Eight consecutive kills: **25.45, 15.83, 15.93, 15.25, 15.52, ~15.5, 15.82,
15.80, 15.87 GiB** — two on pressure, six on the floor, **no wedge**, the box
back to 110–115 GiB within seconds every time. Against the morning it was
written for: 0.23 GiB, 54 minutes mute, a power cycle.

The one design choice that earned itself is the one I twice argued against:
keeping **both** thresholds. Pressure caught the two loads whose collapse was
slow enough to build an average; the floor caught the six that fell too fast
for `avg10` to register, three of them with pressure never exceeding 2.35.

## Still nothing served

Parts B, C and D remain unrun for both models, and F.3 with them. The Part B
harness exists and is verified (`bench/99/gx10-2/partb.py`: five shapes, every
prompt and ceiling imported from the module that ships it, streaming for true
TTFT, synthetic 640 px q85 frame) and has never had an endpoint to talk to.

---

# Window 4, 20:44–20:48Z: the Mamba cache mode is exonerated too

One arm. The 27B on arm 8's argv with **`--no-enable-prefix-caching`**, which
`config/cache.py:140` says is what sets `mamba_cache_mode` to `"none"` — the
cheapest of `"none" | "align" | "all"` — instead of the `"align"` the logs had
been naming.

**Applied and verified**, not merely accepted: vLLM's `non-default args` records
`'enable_prefix_caching': False`, and the log carries **zero** `Mamba cache mode
is set to 'align'` lines where every previous load carried one.

**It died at 15.94 GiB.** Ninth load, ninth kill.

The cost of turning it off was nil by measurement rather than by assumption:
results 88 recorded **0 prefix-cache hits over 1,171,716 queries** on this tier
(`block_size` 528 against a mean prompt of 300.6 tokens), so no prompt has ever
filled a block and nothing has ever been reused.

**What survives the arm** is the part the flag does not reach:

```
interface.py:911  "Setting attention block size to 1568 tokens to ensure that
                   attention page size is >= mamba page size."
interface.py:935  "Padding mamba page size by 0.13% ..."
```

Both lines appear with the cache mode at `"none"`. So the Mamba **cache mode**
is exonerated; the Mamba **page sizing** is untouched by any flag tried, and it
is sized by the model's state dimensions rather than by anything on the command
line. That is consistent with every negative in the table below and is still a
hypothesis, not a finding.

## Nine loads, and the flags that did nothing

| # | arm | what it changed | killed at | threshold |
|---|---|---|---|---|
| 1 | 27B original | — (the 16:41Z argv, in an outage) | 25.45 GiB | pressure 21.30 |
| 2 | 35B-A3B | different architecture, util 0.35 | 15.83 | floor |
| 3 | 27B | `image:1`, `seqs 2` | 15.93 | pressure 17.39 |
| 4 | 27B | `image:0` | 15.25 | floor |
| 5 | 27B | `image:1, video:0` | 15.52 | floor |
| 6 | 27B | `+ max-model-len 4096` | ~15.5 | floor |
| 7 | 27B | `+ skip-mm-profiling` | 15.82 | floor |
| 8 | 35B-A3B | `+ skip-mm-profiling` | 15.80 | floor |
| 9 | 27B | `+ max-num-batched-tokens 2048` | 15.87 | floor |
| 10 | 27B | `+ no-enable-prefix-caching` | 15.94 | floor |

(Ten entries: window 1's load plus nine across windows 2–4.)

**Two on pressure, eight on the floor. No wedge, ever.** Every kill returned the
box to 110–115 GiB within seconds. The morning's unguarded load reached
**0.23 GiB**, muted the robot 54 minutes and needed a power cycle.

Keeping both thresholds is the design decision I argued against twice — first
that pressure was the only one that worked, then that the floor was too slow.
The record answers both: pressure caught the two collapses gradual enough for a
ten-second average to register, the floor caught the eight that fell faster than
`avg10` could follow, several with pressure never exceeding 2.35.

## Where this stops, and why

Planning's instruction was to stop if arm 9 died with the same signature. It
did. **Every flag vLLM exposes for this has now been turned**, and the
final-phase cost has stayed between 68 and 99 GiB through all of them. The
remaining dials are the engine or the checkpoint format, and those are a brief
rather than a window.

**After four windows: nothing has served a request.** No speed, no quality, no
Part B, C, D or F.3 for either model. `bench/99/gx10-2/partb.py` is built,
verified and has never had an endpoint to talk to.

---

# Window 5, 20:53–20:56Z: spawn refutes my own hypothesis, and the loads close

One arm. Arm 9's argv with **`VLLM_WORKER_MULTIPROC_METHOD=spawn`** in the
environment — the one term that could never appear in an argv, which is why ten
arms of flags could not reach it. I proposed it; it was mine to be wrong about.

**Applied and verified**, because a log that never says "spawn" is not evidence
that spawn ran: re-running the script's environment block prints
`VLLM_WORKER_MULTIPROC_METHOD=spawn`, and vLLM reads that variable at
`config/vllm.py:1265`. The default on this install is `fork`.

**It died at the same point.** Eleventh load, eleventh kill.

The reasoning that motivated it was: the EngineCore worker is forked from a
parent holding ~21 GiB of resident weights, fork is copy-on-write and free
until a page is *written*, and a profiling forward pass writes across the
model's memory — so spawn should start the worker clean. **That is refuted.**
Whatever the cost is, it does not care how the worker process was created.

## The complete elimination, eleven loads

| eliminated | by |
|---|---|
| free headroom / the outage | window 1 — 87.92 GiB free, still died |
| active parameters, architecture | 35B-A3B dies identically to dense 27B |
| `torch.compile` | cached (0.41 s) and cold (26.54 s) both die |
| image count, modality | limits only choose *which* modality is profiled |
| `--max-model-len` | 4096 left the encoder budget at 16384 |
| the multimodal encoder | `--skip-mm-profiling` skipped it; still died |
| `--max-num-batched-tokens` | 2048 moved the cost 0.5 GiB |
| the Mamba **cache mode** | `"none"` via no-prefix-caching; still died |
| the fork/COW hypothesis | `spawn`; still died |

Final-phase host consumption stayed **between 68 and 99 GiB through every one
of them**. Every flag vLLM exposes for this has now been turned, and the one
environment variable that could plausibly matter has been varied.

## What is still standing

Only what no command line reaches: **the Mamba page sizing**
(`interface.py:911/935`, still printing with the cache mode at `"none"`), sized
by the model's state dimensions. It is the last hypothesis and it was never
tested, because there is no flag for it.

## The watchdog's record — eleven kills, no wedge

| # | arm | killed at | threshold |
|---|---|---|---|
| 1 | 27B original (outage) | 25.45 GiB | pressure 21.30 |
| 2 | 35B-A3B | 15.83 | floor |
| 3 | 27B `image:1 seqs 2` | 15.93 | pressure 17.39 |
| 4 | 27B `image:0` | 15.25 | floor |
| 5 | 27B `video:0` | 15.52 | floor |
| 6 | 27B `max-model-len 4096` | ~15.5 | floor |
| 7 | 27B `skip-mm-profiling` | 15.82 | floor |
| 8 | 35B `skip-mm-profiling` | 15.80 | floor |
| 9 | 27B `batched 2048` | 15.87 | floor |
| 10 | 27B `no-prefix-caching` | 15.94 | floor |
| 11 | 27B `spawn` | ~15.9 | floor |

**Two on pressure, nine on the floor. Not one wedge.** Every kill returned the
box to 110–115 GiB within seconds. The unguarded load on the same day reached
**0.23 GiB**, muted the robot for 54 minutes and required Ryan to power-cycle
the machine.

Both thresholds earned their place against my own argument, made twice and
wrong both times — first that pressure was the only one that worked, then that
the floor was too slow. Pressure caught the two collapses gradual enough for a
ten-second average to register; the floor caught the nine that fell faster than
`avg10` could follow.

## The next brief, not a window

Three candidates below the flag layer, in order:

1. **The checkpoint format.** Both failures are NVFP4 compressed-tensors.
   gx10-1 serves EXL3 and nvidia-NVFP4 through a different runtime entirely
   (task 56), and that box does not show this.
2. **The Mamba page sizing**, which needs a source read rather than an arm —
   there is no flag, so the question is whether the allocation is bounded at
   all on this state width.
3. **A non-vLLM engine**, which task 56 has already benched on the sibling box.

## The close

**Eleven loads, eleven kills, and not one request served.** No speed, no
quality, no Part B, C, D or F.3 for either model. `bench/99/gx10-2/partb.py` is
built and verified — five production shapes, every prompt and ceiling imported
from the module that ships it, streaming for true TTFT, a synthetic 640 px q85
frame — and has never had an endpoint to talk to.

What this task produced instead: a fully eliminated causal chain, a watchdog
with an eleven-kill record and no wedges, and a load-log discipline that
survives the failure it documents. The morning's question — *what took the
42 GiB* — is answered as far as vLLM's own surface allows: it is the profiling
forward pass, it is host-side, and nothing vLLM exposes will shrink it.

---

# Part H, 21:48–22:17Z: an engine that serves, and cannot do the job

**The twelfth load is the first that served.** Not stock vLLM: MiaAI's recipe,
which had already run on this box in September (task 58) and was still here in
full — image, checkpoint, patches and PLE cache.

## It serves

Launched 21:48:23Z exactly as `bench/58/gx10-2/B-launch-command.sh`. Serving at
**22:00:20Z**.

```
GET /v1/models -> {"id":"qwen3.8-flash-next",
                   root "local-inference-lab/Qwen3.8-Flash-Next-NVFP4",
                   max_model_len 262144}
"Available KV cache memory: 16.73 GiB"
"GPU KV cache size: 1,117,407 tokens, max concurrency 4.26x at 262,144"
"init engine (profile, create kv cache, warmup model) took 77.39 s"
Capturing CUDA graphs (FULL) — completed
```

**It completed the profiling step in 77 seconds** — the step that killed all
eleven stock loads. GPU resident **93,254 MiB (91 GiB)**.

Steady state over 480 samples of the 1 Hz record, engine alone:
**mean MemAvailable 15.10 GiB, min 14.85, max `pressure_some_avg10` 0.53.**
Results 58 recorded 15.86 GiB in September; the shape reproduced within
0.8 GiB three days later.

**The floor ruling is why this is a result and not a twelfth kill.** The engine
settles at 15.1 GiB — *below* the 16 GiB watchdog floor used all night. At 16
it would have been SIGKILLed about five seconds after startup completed, and
the kill line would have looked exactly like the other eleven. Reading task 58's
own steady-state figures **before** opening the window, and noticing they sat
under my floor, is the whole of the difference. Floor 8 / ceiling 40 was ruled
on that reading; the watchdog never fired.

Both guards behaved, in the right order. The recipe's own
`--memory 100g --memory-swap 100g` cgroup cap is the primary — verified applied
by `docker inspect`, not merely passed — and the watchdog is the backstop.

## And it cannot serve four of the five production shapes

`qwen3.8-flash-next` is a **reasoning model**. Its stream carries
`delta.reasoning` and only emits `delta.content` once reasoning ends. At the
production ceilings the budget is spent before any answer exists:

| shape | ceiling | result |
|---|---|---|
| floor classifier | 24 | no content emitted |
| gist | 60 | no content emitted |
| intent | 80 | no content emitted |
| preoccupation | 200 | no content emitted |
| **describe** | **600** | **TTFT 5,682 ms, e2e 9,588 ms, 104.6 tok/s, prompt 493, completion 366** |

Only `describe` completes. For scale, the floor classifier's deadline is
**1.0 s** (`gates.py`, `FLOOR_CLASSIFY_DEADLINE_S`) and the one shape that
answers here takes **5.7 s to its first token**.

**This is a harder verdict on Tier B viability than memory would have been.** An
engine that fits is not an engine that can do the work.

### What in that table is mine, and not the engine's

Two defects in the harness, stated because the four empty rows are not purely
the engine's fault:

1. It counted only `delta.content`, so a reasoning-only response registered no
   TTFT at all and fell out of the sample.
2. It omitted `thinking`, which production **does** set — `gates.py` builds the
   floor classifier with `thinking=False` ("the cortex trap: thinking strands
   the answer"). The production shape disables reasoning; my harness did not.

So the honest statement is that the engine reasons by default *and* the bench
did not reproduce the production field that turns it off. A rerun must carry
`thinking=False` before the four empty rows can be attributed.

**One number is discarded rather than reported:** the `intent` row showed
177,835 tok/s, from dividing 80 tokens by a near-zero interval on 2 of 20
samples. A figure that absurd is an instrument reporting on something other
than what was asked.

## The coexistence read did not happen, and not for the reason expected

STT and TTS were started beside the engine at 22:09:16Z. Neither reached
`active` in eight minutes, and **neither was memory-blocked** — MemAvailable sat
at 13.5–14.8 GiB throughout and never fell.

Both were in `start-pre`:

- **TTS holds a Tier B start barrier.** Its unit waits for Tier B's endpoint
  (`HEXAPOD_TIER_B_WAIT`, `tts-qwen3-vc.service:318-327`), and Tier B was
  stopped for the window. Confirmed on restore: TTS went `active` at 22:16:31Z,
  **the same sample in which `:8004` first answered 401.**
- **STT was in `check-models.sh`**, its hash verification.

The barrier exists on purpose and `box.env` documents the override. I did not
set it: overriding a deliberate startup guard, or editing the robot's config,
is not something to do for a bench without asking. **So whether Flash-Next can
coexist with speech is still unmeasured**, and the arithmetic that remains is
only suggestive: 15.1 GiB free with the engine alone, against ~6.9 GiB for STT
(1.25) and TTS (5.6) — leaving ~8 GiB, which is the watchdog floor itself.

## Where Part H leaves task 99

**Answered:** an engine of this size *can* load and serve on this box, the
profiling wall is a stock-vLLM property and not a hardware limit, and the
recipe that clears it is on disk and reproducible.

**Not answered:** whether it can coexist with speech (blocked by a start
barrier), and whether it can meet the production shapes at all (four of five
produced nothing, for reasons partly mine).

**Not attempted:** Parts C, D and F.3.

---

# Part I, 21:48–22:47Z: Flash-Next serves, and the first Part B that measured the engine

MiaAI's task 58 recipe, still complete on this box. Two loads (windows 6 and 7),
both served.

**The engine.** `qwen3.8-flash-next`, KV cache 16.73 GiB / 1,117,407 tokens,
CUDA graphs captured, GPU resident 93,254 MiB. `init engine (profile, create kv
cache, warmup model) took 77.39 s` — through the step that had killed eleven
loads. Steady state over 480 samples: **mean MemAvailable 15.10 GiB, min 14.85,
max pressure 0.53**, against results 58's 15.86 in September.

**The floor ruling is why this is a result.** It settles at 15.1 GiB, *below*
the 16 GiB floor used all night. At 16 the watchdog would have killed a
correctly serving engine five seconds after startup. Reading task 58's recorded
steady state **before** the window, and noticing it sat under my own floor, is
the whole difference.

## Part B measured the harness first, and then the engine

The first run reported four of five shapes producing nothing and one absurd
177,835 tok/s. **That was my harness, not the engine.** Two defects:

1. It counted only `delta.content`. This model streams `delta.reasoning` first,
   so a reasoning-only response registered no TTFT and fell out of the sample.
2. It omitted `thinking`, which production **sets**: `gateway.py:1080` sends
   `chat_template_kwargs {"enable_thinking": bool(req.thinking)}` and
   `JsonRequest.thinking` defaults to `False` (`types.py:119`).

With `enable_thinking: false`, every shape answers 20/20, zero reasoning-only,
all finishing `stop`:

```
shape          TTFT p50   e2e p50    decode (window)      prompt  compl
floor           377.2 ms   677.3 ms   46.6 tok/s (0.299s)   180     14
intent          419.3 ms   732.5 ms   38.9 tok/s (0.309s)   271     12
preoccupation   425.0 ms  1498.6 ms   48.5 tok/s (1.074s)   282     51
gist            492.6 ms   681.5 ms   32.8 tok/s (0.187s)   420      6
describe        502.4 ms  3164.1 ms   38.3 tok/s (2.668s)   457     97.5
```

Every rate is reported **with its divisor**; a rate whose window is hidden
cannot be sanity-checked by its reader. `describe` fell from 9,588 ms with
reasoning on to 3,164 ms with it off.

**I had written "cannot do the job" off the first run.** That verdict was
premature and planning caught it. The engine does the job; my instrument did not.

## Coexistence: not proven, and for a reason the test created

STT coexists cleanly (13.26 GiB, pressure 0.26). TTS **cycled** — five
starts in 3.5 minutes, ~25 s up each, box oscillating 6.4–13.6 GiB.

The cause is `tts-qwen3-vc.service:213`: **`Requires=tier-b-vllm.service`**,
with its own comment from task 28 — *"a Tier B restart tears this unit down with
it"*. Deliberate coupling. With `tier-b-vllm` stopped for the window, every
start was torn down by the unsatisfied dependency. STT has no such `Requires`,
only `After=`, which is exactly why STT was fine.

**So the coexistence test could not have passed.** TTS binds to the *unit*, not
to a Tier B endpoint. In production a swap points `tier-b-vllm.service` at the
new engine and the dependency is satisfied. `HEXAPOD_TIER_B_WAIT=0` could never
have helped: it skips the `ExecStartPre` barrier, not a systemd dependency.

---

# Part J: the build, not the recipe — a premise checked and found false

Planning's inference was that Flash-Next cleared the profile on *the same stock
vLLM 0.28*, which would place the fault in the `Qwen3_5` implementation. **The
premise is false**, and one `grep` of each engine's own version line settles it:

```
Flash-Next container : vLLM v0.1.dev20073+g8e685d198   (source build, 2026-08-26 image)
stock venv, 12 failures : vLLM v0.28.0                 (installed 2026-09-06)
```

The container also bind-mounts **nine** patch files over that package. So the
comparison was never "same engine, different model" — it was a different build,
patched, with PLE CPU offload against a 27 GB packed table.

**Window 8 then separated flags from recipe.** The 35B-A3B on stock 0.28.0 with
*every* transferable recipe flag — `kv_cache_dtype fp8`,
`mamba_ssm_cache_dtype bfloat16`, `max_num_batched_tokens 2048`,
`skip_mm_profiling`, `load_format safetensors`, `enable_chunked_prefill`, all
six verified in vLLM's own non-default args — **died at 19.10 GiB on pressure
20.42**, in the same profiling step.

The Mamba dtype was not inert: attention block size 1072 with it, 1568 without.
It simply did not save the load. **The recipe is not its flags.**

---

# Part K, 23:37–23:45Z: the 35B-A3B serves, on the build alone

Window 9 took the *image* (hence the build) and dropped everything else —
**no patch mounts, no PLE offload, no MTP** — verified before launch.

```
Initializing a V1 LLM engine (v0.1.dev20073+g8e685d198)
Available KV cache memory: 16.51 GiB
GPU KV cache size: 1,202,734 tokens, max concurrency 73.41x at 16,384
init engine (profile, create kv cache, warmup model) took 91.41 s
Application startup complete
```

**It went through `profile_run` and out into KV sizing and graph capture, which
no 0.28.0 log ever reached.** And it is comfortable: **68.38 GiB free, pressure
0.00**, container 10.91 of its 60 GiB cap, GPU 42,302 MiB. Flash-Next left 15.1.

**The build is the difference. `0.28.0` is a regression for this architecture.**

## It is also the fastest thing measured on this box

```
shape          TTFT p50   e2e p50    decode  | Flash-Next e2e | 4B e2e
floor           102.0 ms   287.0 ms   75.9   |     677.3 ms   |   --
intent          115.0 ms   355.2 ms   75.2   |     732.5 ms   | 1,625 ms
gist            140.5 ms   212.1 ms   83.8   |     681.5 ms   | 1,130 ms
describe        142.6 ms   929.0 ms   72.5   |   3,164.1 ms   |   --
preoccupation   117.2 ms  1241.5 ms   72.1   |   1,498.6 ms   |   --
```

The floor classifier uses **287 ms of its 1.0 s deadline**.

## Quality: the 4B's recall with better resolution-detection

Intent: **FP 0/28, recall 12/12, stems 12/12, badjson 0, p50 357 ms** — equal to
the 4B and Flash-Next on that set, at less than half Flash-Next's latency.

```
set       35B-A3B                    4B                  Flash-Next
heldout   clean 3/3 unres 6/6 PASS   clean 3/3 unres 6/6  clean 3/3 unres 3/6
v1        clean 2/3 unres 6/6 FAIL   clean 2/3 unres 6/6  clean 3/3 unres 2/6
v2        clean 3/3 unres 6/6 PASS   clean 3/3 unres 6/6  clean 3/3 unres 2/6
v3        clean 2/3 unres 6/6 FAIL   clean 2/3 unres 6/6  clean 3/3 unres 5/6
```

**2 of 3 wordings**, against the 4B's 1 of 3 — and it keeps **full recall**
(6/6 everywhere) where Flash-Next collapsed to 2–5/6. Strictly better than the
4B on this axis, and a different trade from Flash-Next's restraint-for-recall.

It is chattier on quiet bundles (1–2 of 3). Its two misses are the **h07
shape** — a resolved thread voiced anyway — which is exactly what D.6's
resolution check was built for.

**And that check is ON in production.** `ReflectiveConfig.preoccupation_recheck`
defaults to `True` and `from_env()` reads `True`; task 100 D's start-up line
records that `BRAIN_MIND_PREOCCUPATION_RECHECK` is absent from the child's
environ and reads `on` from the code default. *(An earlier draft of this file
said the check was "off by default". That was wrong — it confused
`apply(recheck=None)`, the module's inert parameter, with the caller's knob.)*

## The count, from the logs rather than recollection

```
15 load logs written: 9 x 27B, 4 x 35B-A3B, 2 x Flash-Next
13 BREACH lines, of which ONE (22:37:42Z) is the TTS dip where the kill hit
   EPERM and Flash-Next survived -- the defect arm, not a kill
```

**15 loads, 12 killed, 3 served.** Of 13 `Qwen3_5` attempts, twelve killed on
0.28.0 and **one served** — window 9, on 8e685d198. The two Flash-Next loads
both served, on the same build with its own recipe.

## What is still open

The **mechanism** of the 68–99 GiB phase on 0.28.0 is unresolved. gx10-1's
call-order read refutes the Mamba page sizing; its Triton-autotune hypothesis is
**not refuted** (the `attention block size to 2096` prediction is present
verbatim in both 35B default-flag logs) but the cache evidence is **mixed**:
window 8's arm wrote 12 entries within ~40 s of its kill, while nine kills in
windows 2–5 wrote none. `TRITON_PRINT_AUTOTUNING=1` with worker RSS is the
clean test, and it is task 101's, not a blocker — **the fix is the build**.

---

# Part L (task 102 Part B), 2026-09-25 00:03–00:14Z: the swap

**Tier B on gx10-2 is now `unsloth/Qwen3.6-35B-A3B-NVFP4` on vLLM
`v0.1.dev20073+g8e685d198`**, served by
`deploy/gx10-2/tier-b-qwen36-a3b.service`. Ryan said **"go"** in the gx10-2
terminal; the swap ran 00:03:22Z → 00:14:1xZ, **about eleven minutes of mute**.

Confirmed from this box and independently from gx10-1 over the link at 00:15Z:
`:8004` **401**, `:18801` **401**, `:8013` **200**.

**Steady state with the whole stack up: MemAvailable 57.4 GiB, pressure 0.00**
across eight samples; TTS `NRestarts=0`; the watchdog **0 breaches**.

That settles the coexistence question the bench could never answer. TTS binds
to the *unit* (`Requires=`), so a second engine beside the stack was never the
production shape — and in the production shape the engine, STT and TTS run
together with **57 GiB spare**.

## Two defects of mine, caught during the swap

**1. The engine came up unauthenticated.** The 4B takes `VLLM_API_KEY` from
`speech-box.env` into its environment and vLLM reads it there. **A container
does not inherit the host environment**, so the unit loaded the key for the
*docker client* and never forwarded it: `:8004` answered **200 where the 4B
answers 401**.

Caught by comparing the new endpoint's status code against the **old one's**
rather than checking only that it answered — *200 and 401 both mean "up"; only
one means "the same server"*. Fixed with the bare `-e VLLM_API_KEY` form, which
forwards the value without writing it into the unit or any log and is correct
whether or not the key file exists. Restarted; 401 restored.

**2. The way back in my own header was wrong**, and would have been wrong
exactly when someone needed it. These overlays are installed with
`systemctl --user link`, so `disable` removed
`~/.config/systemd/user/tier-b-vllm.service` itself — the 4B unit now reads
`not-found` and `enable --now` alone fails with *"Unit not found"*. The header
now carries the four-command revert, **link step first**, including restoring
TTS's `Requires=`. The 4B's unit **file** is untouched in the repo.

My own memory note warned about this exact trap and I wrote the two-command
version anyway.

## The day's arithmetic

Fifteen loads, twelve killed, three served. Twelve `Qwen3_5` attempts died
inside `profile_run` on vLLM `0.28.0`; the same checkpoint serves on
`8e685d198` with none of MiaAI's recipe. **The fix was a build, not a recipe** —
and the only reason it was found is that a premise was checked: *"Flash-Next
cleared the profile on the same stock vLLM 0.28"* was false by one `grep` of
each engine's version line.

Nine instrument-shaped errors were caught today — a check answering confidently
about something other than what was asked. The first, at 16:41Z, was not caught
and cost 54 minutes of silence and a power cycle.
