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

## Sources

* PR #49760 — https://github.com/vllm-project/vllm/pull/49760
* Issue #55569 — https://github.com/vllm-project/vllm/issues/55569
* Issue #56830 — https://github.com/vllm-project/vllm/issues/56830
* Issue #41619 — https://github.com/vllm-project/vllm/issues/41619
* Recipe, Qwen3.6-35B-A3B — https://recipes.vllm.ai/Qwen/Qwen3.6-35B-A3B
* vLLM on the DGX Spark — https://vllm.ai/blog/2026-06-01-vllm-dgx-spark
