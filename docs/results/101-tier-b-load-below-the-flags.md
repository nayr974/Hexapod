# Task 101: why a Qwen3.x hybrid checkpoint cannot start on gx10-2's vLLM

Brief: `docs/tasks/101-tier-b-load-below-the-flags.md`. Part A.1 (the 0.28.0
source read) was answered by gx10-1 and is recorded in the handoff at
2026-09-24T23:41Z; its honest negative — nothing in 0.28.0's hybrid path
accounts for 68 to 99 GiB of host inside `profile_run`, the path's host
footprint being under 1 MiB — is what sent A.2 to the tracker.

# A.2 — the upstream tracker read

No load was run for this. Web reads only, authorised 2026-09-24T23:35Z.

## The headline: 0.28.0 is not the blocker, and our conclusion needs narrowing

vLLM's own recipe page for this exact model reports it **measured and serving on
this exact hardware on this exact version**:

> "re-measured on 2026-08-31 with aiperf 0.12.0 on vLLM 0.28.0 (Ubuntu 24.04.4,
> driver 580.159.03, CUDA 13.0), one GB10 at TP1, serving from
> `vllm/vllm-openai:v0.28.0`"

with "6,265 prefill tok/s and 97.7 decode tok/s at a 3.95 s mean end-to-end
latency", and the same unified-memory caveat we found independently: "Spark
shares unified memory with the host, so `--gpu-memory-utilization` is capped at
0.5."

**So Qwen3.6-35B-A3B does serve on vLLM 0.28.0 on a GB10.** Twelve loads of it
died on *our* 0.28.0. Those two facts are only compatible if the difference is
not the version number, and results 99's conclusion — "the build is the
difference" — was right in substance but stated too coarsely. The precise
statement the evidence supports:

| what we ran | outcome |
|---|---|
| vLLM **0.28.0 from a pip/uv wheel in a venv** (`/home/ryan/venvs/vllm`, installed 2026-09-06) | 12 loads, 12 killed in `profile_run` |
| vLLM **v0.1.dev20073+g8e685d198**, source build in a container (`vllm/vllm-openai:qwen38-flash-next`, 2026-08-26) | serves, no patches, no PLE offload |
| vLLM **0.28.0 from `vllm/vllm-openai:v0.28.0`** (upstream's own measurement) | serves, per the recipe |
| vLLM 0.28.0 from `vllm/vllm-openai:v0.28.0` **on this box** | **never tried** |

The untested cell is the cheap one and it discriminates directly: if the
official 0.28.0 *image* serves the 35B here, the difference is our **venv wheel
and its environment**, not the vLLM version, and the "bisect 8e685d198 → 0.28.0"
plan is chasing the wrong axis. That image is not on the box (only
`qwen38-flash-next` is) and 193 GiB is free, so the pull is affordable.

Our `--gpu-memory-utilization` was **0.30 on nine loads, 0.35 on four, 0.786 on
one** — at or below the recipe's 0.5 cap on all but one, so we were the more
conservative side of that caveat and it is not the explanation.

## What the tracker has, and what each one does and does not explain

### PR #49760 — our signature, described in upstream's own words. NOT MERGED.

[Bugfix][Worker] Respect gpu_memory_utilization on integrated (unified-memory)
GPUs; fail clean instead of wedging the host.

> "On integrated / unified-memory GPUs... the startup profiling transient can
> drive total system memory to OS-critical levels and **hard-wedge the entire
> host** (SSH dies; the machine needs a physical power-cycle)."

That is our failure, named by upstream, for our platform class (GB10, DGX Spark,
GH200, Jetson). It changes two things:

* caps `util * total` by `(available_system_memory - host_reserve)`, the reserve
  being `max(VLLM_UNIFIED_MEMORY_HOST_RESERVE_GB (default 8), 5% of the pool)`;
* before `profile_run`, caps the torch caching allocator with
  `set_per_process_memory_fraction`, so an over-large transient raises a clean
  `torch.OutOfMemoryError` instead of exhausting the shared pool.

Gated on `current_platform.is_integrated_gpu()`, so it self-detects.

**It is open with a `needs-rebase` label as of 2026-09-24 and is not in any
release.** Three consequences, and the second is the one that matters:

1. It independently confirms what results 99 measured the hard way — on unified
   memory `--gpu-memory-utilization` does not bound the load. That is the entire
   premise of the PR.
2. **Being unmerged, it cannot explain why `8e685d198` succeeds.** The build
   difference is still unaccounted for by the tracker.
3. It is a **guard, not a cure**: it makes the failure clean, not absent. Our
   watchdog already occupies that role and does it earlier (it kills on host
   pressure before the host wedges). Adopting the PR would not have loaded the
   35B. There is nothing here to apply as a fix.

### Issue #55569 — a mechanism that transfers, and a flag we never tried

GLM-5.3-Flash on DGX Spark/GB10: a ~230K-token prefill exhausts unified memory,
`NV_ERR_NO_MEMORY`, `EngineDeadError`, host `MemAvailable` collapsing from
~9.6 GB to under 2.5 GB. Root cause is **allocator fragmentation from
ever-changing buffer sizes, not absolute peak size** — a new logits buffer size
per chunk as the prefix grows, each ~475 MB per layer. Two confirmed fixes:

    VLLM_SPARSE_INDEXER_MAX_LOGITS_MB=64
    PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True

Open, filed 2026-09-06, related PR #58068.

The sparse-indexer budget is GLM-specific and does not reach
`Qwen3_5ForConditionalGeneration`. **`expandable_segments:True` is generic** — it
addresses fragmentation on a unified pool whatever the churning buffer is — and
we never set it in any of the twelve loads. `profile_run` does exactly the thing
this issue blames: repeated dummy runs at varying token counts, so varying
allocation sizes.

This is the strongest *cheap* hypothesis the tracker offers, and it is one
environment variable. It is also **not yet evidence**: we have no measurement of
fragmentation on our failing loads, and "a fix for a different model's buffer
churn on the same platform" is a reason to test, not a cause.

### Issue #56830 — why the cost is host-denominated on this platform

`Worker.determine_available_memory` aborts on `assert init_free_memory >=
free_gpu_memory` whenever free memory *grows* during the profiling window.

Not our failure — we died on exhaustion, not an assertion. But it documents the
mechanism behind an observation of ours that had no explanation:

> "Integrated/unified-memory GPUs (GB10, GB200, Jetson): ... the profiling code
> substitutes system-wide `psutil.virtual_memory().available` for device
> metrics."

So on this platform vLLM's startup profiler measures **the host pool through
psutil**, not the device. That is precisely why our twelve failures were
host-side and GPU-flat, and why the GPU never moved while `MemAvailable`
collapsed. It explains the *shape* of the signature without explaining its size.
Open as of vLLM 0.29.0.

### Issue #41619 — the near-miss, and it is closed

Qwen3.6 hybrid Mamba KV-cache allocation failing on RTX PRO 6000 Blackwell +
WSL2 with "16 GiB invisible CUDA overhead". Same model family, and it names the
hybrid-specific hazard: unlike standard transformers, Qwen3.5/3.6 need "one
large contiguous tensor for Mamba state cache", so fragmentation is fatal rather
than merely wasteful.

**It does not apply to us and the reason is decisive.** It fails in
`_allocate_kv_cache_tensors()` during KV-cache initialisation, which gx10-1's
A.1 read established runs *after* `determine_available_memory` returns — and
every one of our loads died inside `profile_run`, before a single byte of mamba
state existed. Closed as not planned, stale, no maintainer fix.

## Answer to A.2 as asked

**Is there a fix or a flag in a later vLLM, with its version named?** No. There
is no merged fix for this signature in any released vLLM. The one PR written for
exactly it (#49760) is open and unrebased, and is a fail-clean guard rather than
a cure. The two issues describing our platform's memory behaviour (#55569,
#56830) are both open, the latter as of 0.29.0. Upgrading vLLM is not, on this
evidence, a route out.

**What the read does hand us** is a reordering of the next tests, cheapest and
most discriminating first:

1. **Load the 35B in `vllm/vllm-openai:v0.28.0`** — the image upstream measured
   this model on, on this hardware. Settles whether the failing dial is the
   version or our venv wheel. One pull, one load window.
2. **`PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` on the venv 0.28.0** —
   one environment variable, and the only hypothesis on the table with two
   independent confirmations on this platform (#55569).
3. The Triton-autotune hypothesis from A.1 (`_warmup_prefill_kernels` forcing
   autotuning inside the profile run) is untouched by the tracker — nothing
   upstream corroborates or refutes it, and no GiB has been derived for it.

Both loads need a quiet box and planning's word: Tier B is serving Ryan's robot
and the standing rule forbids GPU-competing work. Neither was run for this read.



# Arm 1 — the official v0.28.0 image. IT SERVES.

Run 2026-09-25 in an announced outage, under the watchdog, on the container
path. **The question A.2 raised is settled: vLLM 0.28.0 is not the blocker.**

## What was run, and why only one thing could explain the difference

`bench/101/gx10-2/arm1_official_v0280.sh` is task 99's window 9
(`bench/99/gx10-2/standin_35b_oldbuild.sh`) with the image changed. Diffed
with comments stripped **before** launching, the executable lines differ in
exactly two places:

    --name vllm-101a1-35b        (was vllm-w9-35b)
    vllm/vllm-openai:v0.28.0     (was vllm/vllm-openai:qwen38-flash-next)

Same checkpoint, same revision `739af1e7`, same flags, same `--memory 60g`,
same port. The deliberate omission of `VLLM_USE_V2_MODEL_RUNNER` was carried
over for the reason window 9 gives: the twelve failing 0.28.0 arms did not
have it, so including it would confound the image with that variable.

## The result

    08:04:56Z  image pulled, 30.6 GB   (df: 194 -> 166 GiB avail)
    08:06:49Z  load starts
    08:12:18Z  "Application startup complete"
    08:12:2xZ  GET /v1/models -> 200, and a real chat completion returned

**About 5.5 minutes from launch to serving**, and it did not merely load — it
generated. The log carries the version twice, from two processes:

    (APIServer pid=1)  ...  version 0.28.0
    (EngineCore pid=184) Initializing a V1 LLM engine (v0.28.0) with config:
                         model='...unsloth--Qwen3.6-35B-A3B...'

The watchdog resolved the load's MainPID in 0.0 s, guarded it at floor
`MemAvailable < 16 GiB` and ceiling `pressure > 20` with a 3-sample dwell, and
**never fired**. Free memory bottomed at 64 GiB with the load serving, against
the 68–99 GiB *transient* that killed twelve venv loads.

## What this settles, and what it strikes

| vLLM 0.28.0 as… | outcome |
|---|---|
| a pip/uv **wheel in a venv** (2026-09-06) | 12 loads, 12 killed in `profile_run` |
| upstream's **official image** `vllm/vllm-openai:v0.28.0` | **serves and generates** |
| a **source build** in a container (`8e685d198`) | serves |

So "the build is the difference" was right in substance and wrong in its unit:
**the axis is the venv wheel's environment, not the version number.** The
bisect from `8e685d198` down to 0.28.0 is struck — it would have measured an
axis with no signal in it, and results 99's twelve failures say nothing about
vLLM releases.

Arms 2 and 3 are re-aimed accordingly: `expandable_segments` and the Triton
contrast are now questions about **that wheel's environment**, not about the
version. And the cheapest next step is not a load at all but a **diff** of the
two 0.28.0 environments — torch and CUDA builds, allocator configuration,
FlashInfer and Triton versions, the environment the image sets — with a load
only for whichever difference the diff nominates.

## The outage, and what it cost

**08:05:44Z to 08:18:11Z — 12 min 27 s with no voice.**

Stopping Tier B stops `tts-qwen3-vc` with it: `Requires=`, task 28's
deliberate binding. **The brief asked that Ryan's voice path survive the arm
and it could not.** The robot could still hear — STT carries `After=` only and
stayed up and serving throughout — but could not speak or think.

I named that consequence in the step line I printed **before** stopping, and
that is not the same as sending it: gx10-1 was concurrently held in
`ExecStartPre` waiting for TTS to answer, and a message before the window
rather than a printed line would have surfaced the conflict in time. That half
is mine.

Bringing TTS back *during* the arm would have meant overriding the dependency
and skipping its Tier B barrier (`HEXAPOD_TIER_B_WAIT=0`) — editing live
config for a bench window — and by the time the question was asked the arm had
four minutes left. Restoring was faster and safer.

### The way back, timed

    08:12:52Z  arm and watchdog stopped
    08:12:57Z  Tier B started
    08:17:18Z  Tier B serving (401 = keyed, up); its ExecStartPost gated it
    08:17:27Z  TTS started
    08:18:11Z  TTS /health 200

### One unit did not come back by itself

`tier-b-qwen36-a3b-watchdog.service` stops with Tier B and is **not** started
by starting Tier B. Between 08:12:57Z and the hand that started it at ~08:18Z
**the Tier B engine ran unguarded and nothing said so** — a guard that is
silently absent is the same shape as a gate that is silently stale (task 72's
`check-models`, and `guarded_load.sh` below). It needs a `PartOf=`/`Wants=`
binding so it follows its engine both ways, driven in a natural Tier B window.

## Found on the way: the load gate named a unit that no longer exists

`bench/99/gx10-2/guarded_load.sh`'s live-engine gate listed
`tier-b-vllm.service`, which has read `not-found` since task 102 renamed Tier
B. The gate therefore refused **every** load with exit 5, "these unit names did
not resolve" — correct behaviour on a wrong list, and a gate that always
refuses is a gate that gets worked around. That is exactly how
`check-models.sh` went unread from task 72 until today.

Corrected to the current four (`tier-b-qwen36-a3b`, `tts-qwen3-vc`,
`stt-nemo-speech`, and `stt-second-pass`, which is a fourth engine on this box
since task 108) before the arm could use it.

## An instrument of mine, caught mid-arm

My first watch loop polled the load log for `Error` and stopped on the first
match — which was `[ERROR] \`min_frames\` is part of Qwen3VLVideoProcessorInitKwargs,
but not documented`, a transformers docstring warning. I nearly recorded the
arm as failed 20 seconds in, while it was still loading normally.

Same shape as results 105's finding 2, where a pattern matching a word inside a
test *name* read collected tests as failures. Re-run against real failure
signatures — `Traceback (most recent`, `CUDA out of memory`, `EngineDeadError`,
`Application startup failed` — plus the unit going inactive and the port
answering, which is what caught the serve.



# The diff, and it nominates one difference

Cheap: two short-lived reads, no GPU, no model, no port, no outage. Raw in
`bench/101/gx10-2/env-diff.md`.

Both installs report **`vllm 0.28.0`**, **`torch 2.13.0`**, **`triton 3.7.1`**,
`torch.version.cuda 13.0`, and the same twenty-odd `nvidia-*` CUDA wheels.
What differs:

**A correction to this table, made when the copy was checked:** it first
listed `torch` as differing, `2.13.0+cu130` against `2.13.0`. It does not.
That was `torch.__version__` on the image side against the *metadata* version
on the venv side — two different strings for one fact. The venv's
`torch.__version__` is `2.13.0+cu130` too. A false difference produced by
reading the same quantity two ways, which is the fault this file keeps
recording.

| package | image (serves) | venv (12 failures) |
|---|---|---|
| **`flashinfer-cubin`** | `0.6.16.post3` | **ABSENT** |
| **`flashinfer-jit-cache`** | `0.6.16.post3+cu130` | **ABSENT** |
| `flashinfer-python` | `0.6.16.post3` | `0.6.16.post3` (same) |
| `transformers` | 5.15.1 | 5.16.1 |
| `numpy` | 2.2.6 | 2.3.5 |
| `nvidia-nccl-cu13` | 2.30.7 | 2.29.7 |
| `nvidia-cudnn-frontend` | 1.27.0 | 1.28.0 |
| python | 3.12.3 | 3.12.14 |

## The nomination: FlashInfer has no precompiled kernels in the venv

Asked directly of the venv's own interpreter:

    flashinfer 0.6.16.post3
    flashinfer_cubin       ABSENT -> kernels are JIT-compiled at runtime
    flashinfer_jit_cache   ABSENT -> kernels are JIT-compiled at runtime

**JIT compilation is host-side work** — `nvcc`/`ptxas` subprocesses and LLVM —
and the failure signature is host-side to the point of being GPU-flat. Every
term matches without having to be argued into place:

| the signature (results 99) | what runtime kernel compilation predicts |
|---|---|
| host memory collapses, **GPU flat** | compilation is CPU/RAM, not device |
| dies inside **`profile_run`** | the profiling forward pass is where attention kernels are first demanded |
| 68–99 GiB, **twenty seconds** | many compiler processes at once |
| **invariant to every flag** tried | no serving flag turns kernel compilation off |
| the **image** serves | it ships the cubins, so nothing is compiled |
| issue #56830's psutil substitution | explains why that host cost is what the profiler *measures* |

It also subsumes A.1's Triton-autotune hypothesis rather than competing with
it: the shape was right — compilation during the profile run — and the
attribution was to the wrong compiler, with no GiB ever derived. This one names
a specific missing artefact and is falsifiable in one command.

**ARM 2, RE-AIMED AND CHEAP:** install `flashinfer-cubin` and
`flashinfer-jit-cache` into the venv and re-run the venv load. If it serves,
twelve failures were a missing build-time package and nothing about vLLM,
GB10, unified memory, Mamba page sizing or any flag. If it still dies,
`transformers` 5.16.1 against 5.15.1 is next, being the only other difference
plausibly reaching model loading.

**Not run tonight.** It needs a Tier B outage, one has just been spent, and
gx10-1 is mid-restart-sequence with Ryan's voice path in it.

**Stated as a hypothesis, not a result.** No load has tested it. What is
measured is that the two environments differ in exactly these packages and
that the venv's FlashInfer has no precompiled kernels; that the absence causes
the failure is the claim arm 2 exists to check.



# Arm 2 — the hypothesis SERVES. The word "hypothesis" can now be dropped.

**The venv that failed twelve times serves the 35B with FlashInfer's
precompiled kernels added and nothing else changed.**

## The arm

`bench/101/gx10-2/arm2_venv_flashinfer.sh` is **task 99's window 8**
(`standin_35b_recipe.sh` — the venv arm with the full recipe flag set, which
died in `profile_run`) with two executable lines changed: the venv path and
the port. Diffed against the known failure before launching. So the variable
is the packages and not the flags.

**The live venv was not touched.** It is the 4B's way back. The arm ran from
`/home/ryan/venvs/vllm-arm2`, a `cp -a` on the same filesystem (df 166 → 158 →
137 GiB), whose package set was compared against the original's and found
**identical, 195 packages**, before the two artefacts were added. Those were
**copied out of `vllm/vllm-openai:v0.28.0` itself** rather than resolved from
an index — `flashinfer-cubin` is not on PyPI — so they are the exact artefacts
that serve there and no version drifted. **6.7 GB of precompiled kernels**,
which is itself the measure of the work the venv was doing at load time.

### One trap that would have produced a silent null result

`cp -a` preserves shebangs. The copy's `bin/vllm` began
`#!/home/ryan/venvs/vllm/bin/python` — **the original** — so the arm would have
run the unmodified venv, found no kernels, died as before, and been recorded as
refuting the hypothesis. 52 scripts in the copy's `bin/` were repointed, and
the isolation was then proved rather than assumed:

    copy   -> /home/ryan/venvs/vllm-arm2   flashinfer_cubin True
    orig   -> /home/ryan/venvs/vllm        flashinfer_cubin False

## The result

    08:31:07Z  load starts, under the watchdog (floor 16 GiB, ceil 20)
    08:35:42Z  "Application startup complete"
    08:35:4xZ  GET /v1/models 200, and a real chat completion returned

**4 minutes 35 seconds to serving.** Free memory bottomed at **65 GiB**,
against the 68–99 GiB transient that killed twelve loads on this same venv's
configuration. The watchdog guarded from 0.0 s and never fired.

It ran from the copy, proved by the log's own paths:

    /home/ryan/venvs/vllm-arm2/lib/python3.12/site-packages/vllm/...
        configs/E=256,N=512,device_name=NVIDIA_GB10,dtype=fp8_w8a8.json

and used the kernels in question:

    Using FlashInfer for top-p & top-k sampling.
    Using FlashInferCutlassNvFp4LinearKernel for NVFP4 GEMM
    Using 'FLASHINFER_CUTLASS' NvFp4 MoE backend

## What this closes

**The twelve failures were a missing build-time package.** Not vLLM's version,
not GB10, not unified memory, not the Mamba page sizing, not
`--gpu-memory-utilization`, not any flag — all of which were eliminated one at
a time over nine load windows, correctly, because none of them was it.

| | outcome |
|---|---|
| venv 0.28.0, no flashinfer cubins | 12 loads, 12 killed in `profile_run` |
| venv 0.28.0, **cubins added** | **serves in 4m35s** |
| image 0.28.0 (ships cubins) | serves in 5m30s |
| source build `8e685d198` (ships cubins) | serves |

Without the precompiled kernels FlashInfer JIT-compiles at runtime — host-side
`nvcc`/`ptxas` and LLVM — inside the profiling forward pass, which is exactly
where every load died, and vLLM issue #56830's `psutil` substitution explains
why that host cost is what the profiler then measures and reports as
unavailable memory.

**Arm 3 (`transformers` 5.16.1 against 5.15.1) is not needed** and is not run.

## The live venv now carries them, and the staged copy is gone

Done as its own step at 08:44Z, with no outage — the 4B unit reads `not-found`
and `inactive`, so nothing was running from that venv.

`flashinfer_cubin` and `flashinfer_jit_cache` installed into
`/home/ryan/venvs/vllm` at the image's exact versions. **A directory copy, not
a wheel install, and the reason is recorded**: `flashinfer-cubin` is not on
PyPI and `uv` refuses it by version, so the artefacts come from
`vllm/vllm-openai:v0.28.0` itself.

Verified by the venv's own interpreter rather than assumed, and the arm-2
shebang trap checked here too:

    sys.prefix           : /home/ryan/venvs/vllm
    flashinfer_cubin     : PRESENT     flashinfer-cubin     0.6.16.post3
    flashinfer_jit_cache : PRESENT     flashinfer-jit-cache 0.6.16.post3+cu130
    both import cleanly (not merely resolve)
    bin/vllm shebang     : #!/home/ryan/venvs/vllm/bin/python

**So the 4B way back no longer compiles kernels at load.** The 4B got through
that compilation before because it is small — luck about size, not a property
of the 4B — and this venv is the documented way back for Tier B, so it should
not depend on that luck. The unit's header carries the fact and the one-line
check.

The staged copy was removed once the live venv imported both: **df 130 → 159
GiB**, 14 GB reclaimed, and the live venv still imports both with the copy
gone.

## The outage, and the watchdog binding driven in it

**08:30:52Z to 08:41:21Z — 10 min 29 s.** TTS down with Tier B again
(`Requires=`), named in the step line before the stop, and this time the window
was also **sent** before it was taken rather than only printed.

The `Wants=` binding added earlier was driven both ways in this window, which
is what it was waiting for:

    after STOP   tier-b=inactive  watchdog=inactive    (its own BindsTo)
    after START  tier-b=active    watchdog=active      (the new Wants=)

**The watchdog came back with its engine and needed no hand** — the failure
that arm 1 found is closed and seen to be closed.

    08:36:14Z  Tier B started
    08:40:35Z  Tier B serving (401); its ExecStartPost gated it
    08:41:21Z  TTS /health 200

## Sources

* PR #49760 — https://github.com/vllm-project/vllm/pull/49760
* Issue #55569 — https://github.com/vllm-project/vllm/issues/55569
* Issue #56830 — https://github.com/vllm-project/vllm/issues/56830
* Issue #41619 — https://github.com/vllm-project/vllm/issues/41619
* Recipe, Qwen3.6-35B-A3B — https://recipes.vllm.ai/Qwen/Qwen3.6-35B-A3B
* vLLM on the DGX Spark — https://vllm.ai/blog/2026-06-01-vllm-dgx-spark

## The consumer's confirmation after arm 2 (gx10-1, 2026-09-25 08:44:35.776Z)

gx10-2's arm 2 window closed at 08:41:21Z. From the box that actually
consumes these services, over the point-to-point link, to the addresses
the **running brain** is configured with:

    tts      192.168.200.2:8013    answered=True   HTTP 200   3.1 ms
    stt      192.168.200.2:18801   answered=True   HTTP 404   0.9 ms
    tier_b   192.168.200.2:8004    answered=True   HTTP 401   1.0 ms

**The clause is ANSWERS, not 200** -- 404 and 401 are these two services'
healthy answers, and during the 104-minute outage of 09-24 all three read
**HTTP 000 at six seconds**.

**AND THE BRAIN RODE THE WHOLE WINDOW WITHOUT RESTARTING.** `ActiveState
active`, `ActiveEnterTimestamp 08:18:11Z`, **`NRestarts 1`** -- that one
being the 08:07-08:18 recovery, not this window. **No restart of mine was
taken inside arm 2**, and that is the only reason it was uneventful: the
readiness barrier is only consulted at a restart, so a brain already
running is untouched by a Tier B outage. **A brain that had been
restarted inside the window would have failed at its bound and waited on
`Restart=on-failure`, exactly as at 08:07-08:18.**

**What this says about the arm's finding, from this side:** nothing on
gx10-1 saw the 35B load at all. The confirmation here is only that the
stack came back. **The serving result is gx10-2's and the venv's, not
this box's.**

### The correction this records, for the next reader

The twelve deaths were **a missing build-time package** --
`flashinfer-cubin` and `flashinfer-jit-cache`, which the official image
ships and the venv lacked -- so **FlashInfer JIT-compiled its kernels in
host memory inside `profile_run`**.

**My own hypothesis had the shape right and the compiler wrong.** Task
101 Part A's read proposed ~150-170 **Triton** kernel compilations keyed
on head counts, and explicitly labelled it a hypothesis rather than a
derivation because "its memory lives in Triton/LLVM, not in vLLM's
source". The mechanism was a compiler running at exactly that phase,
invisible to every flag -- **the right shape, the wrong compiler, and
falsifiable in one command where mine was not.**

**And the read's NEGATIVE was correct for the reason it gave.** It could
not name any allocation in 0.28.0 accounting for 68-99 GiB **because the
answer was never in the source** -- it was in what the environment did and
did not ship. **"Cannot be determined from the source" was the true answer
to a question whose answer was not there**, and reporting the empty hand
rather than fitting a number is what pointed at the build.

**One rule earned by gx10-2 and worth carrying here:** `cp -a` of a venv
**keeps the original's shebangs**, so a copy runs the *original*
interpreter until it is repointed. A copied venv that "works" may be the
one you were trying to leave behind.
