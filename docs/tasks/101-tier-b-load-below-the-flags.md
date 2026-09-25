# Task 101: why a Qwen3.x hybrid checkpoint cannot start on gx10-2's vLLM, below the flags (gx10-2)

Box: **gx10-2**. Written 2026-09-24 by the planning session from results
99 (eleven loads, eleven watchdog kills, no request served). Not tonight;
gx10-2 stands down after window 5.

## What is established (results 99, Part G windows 1 to 5)

Both candidate checkpoints (`unsloth/Qwen3.8-27B-NVFP4`,
`unsloth/Qwen3.6-35B-A3B-NVFP4`, compressed-tensors NVFP4) load their
weights on the GPU in seconds and then die in the same start-up step, the
memory-profiling forward pass, consuming 68 to 99 GiB of HOST memory in
about twenty seconds on a 128 GiB unified pool. The cost is invariant to:
free headroom (the live engines stopped), active parameters and
architecture (dense 27B, 3B-active MoE), compile cached or cold, image
count and modality (`--limit-mm-per-prompt` image 4 / 1 / 0, video 0),
`--max-model-len` 16384 / 4096, the multimodal encoder profile removed
outright (`--skip-mm-profiling`, applied), `--max-num-batched-tokens`
16384 / 2048 (applied), the Mamba cache mode ('align' off with prefix
caching disabled, applied), and the worker start method (fork / spawn,
applied). vLLM's `profile_run()` sizes its dummy run from
`max_num_batched_tokens` and profiles the most expensive modality
regardless of limits (`gpu_model_runner.py`, `config/scheduler.py:238-239`);
none of that is where the 73 GiB lives. Still standing: the Mamba PAGE
SIZING (`interface.py:911` sets the attention block to 1568 tokens so the
attention page is >= the mamba page; `:935` pads the mamba page), sized
by the model's state dimensions, reachable by no flag.

## Part A: a source read, not a load

A.1. In the installed vLLM (version and commit named), trace what the
hybrid Mamba path allocates on the HOST during `profile_run()` for a
`Qwen3_5ForConditionalGeneration`: the mamba state per sequence at this
state width, times `max_num_seqs`, times whatever the profiler's dummy
batch holds; any pinned host buffer, any CPU-side copy of the state, any
`torch.empty` on the CPU device in the mamba or hybrid attention backend.
A number derived from the config's state dimensions is compared with the
observed 68 to 99 GiB; a match names it, a mismatch says so. The read
carries file:line for every allocation it names.

A.2. The upstream issue tracker read for this signature (Qwen3.5 / 3.8
hybrid, GB10 or unified memory, profile-run OOM on the host), with links;
if a fix or a flag exists in a later vLLM, its version named.

## Part B: the checkpoint format

B.1. gx10-1 serves NVFP4 (nvidia's format, and EXL3) through a different
runtime without this signature. Read whether a nvidia-modelopt NVFP4
export of Qwen3.8-27B (or of the 35B-A3B) exists on the Hub, its size,
and whether vLLM's modelopt path shares the compressed-tensors path's
profile behaviour or not (the source, not a guess). Disk room by `df`
against size plus working set before any byte moves; the download
detached as in task 99 F.2.

## Part C: the other engine

C.1. Task 56 benched a non-vLLM engine on the sibling box for Tier A.
Read whether that recipe (or the EXL3 runtime gx10-1 uses) serves a
27B-class Qwen3.8 on this box beside STT and TTS within the pool, from
its own documented memory model and from results 56/58's measured loads,
and what the brain would need changed to point Tier B's consumers at it
(the gateway speaks OpenAI chat; the floor classifier's 24-token shape,
the JSON-schema consumers' `response_format`, the image calls).

## Part D: one load, if A to C name a path

D.1. If A names a bounded allocation with a fix, or B names a format
that does not profile this way, or C names an engine that fits: ONE load
in an announced outage under the watchdog with the log on disk, then
Part B of task 99 (the five speed shapes) on whatever serves. Otherwise
the task closes with a plain statement that a Qwen3.x hybrid Tier B
cannot start on this box's vLLM and the swap waits for the engine.

## Amendment 2026-09-24 21:15Z, from gx10-1's loader read: Parts B and C narrowed

- The MiaAI runtime is stock vLLM 0.28.0 plus nine bind-mounted rewritten
  modules; the one quantization module it touches (`modelopt.py`) is
  byte-identical to PyPI's, and `compressed_tensors/` is unpatched. Its
  loader ACCEPTS compressed-tensors (the modelopt gate declines rather
  than rejects); vLLM already selected compressed-tensors for the unsloth
  snapshot (`bench/02/docker/cross-check.md:776`, `:1556`). The eleven
  deaths were never a loader-format failure: the weights were resident
  before the phase. Part B's format question is therefore answered
  negative for the format alone; a modelopt export is worth a read only
  if its architecture path differs (the 27B is `Qwen3_5ForConditional
  Generation`; Flash-Next is `Qwen4ExpForConditionalGeneration` served by
  NVIDIA's own model package).
- MiaAI's launcher cannot be pointed at the 27B: `build_ple_packed_table.py:28-31`
  exits on any checkpoint without n-gram shards and the PLE offload is
  unconditional. "The 27B on that engine" would be the same stock vLLM
  minus the flash-next patches. Part C's engine question is therefore
  Flash-Next itself as Tier B (the only load on gx10-2 with a known
  transient, results 58), or a non-vLLM engine.
- gx10-1 recorded the same host-memory signature on 2026-09-21
  (results 55:759); the 27B on gx10-1 is not a path either.
- Part A (the source read of what the profile run allocates on the host
  for `Qwen3_5ForConditionalGeneration`, and the upstream tracker) is
  the remaining question for the 27B and the 35B-A3B.

## Part A answered 2026-09-24 23:41Z (gx10-1's source read of the 0.28.0 tree; corrections to this brief)

- THE MAMBA PAGE SIZING IS REFUTED BY CALL ORDER: `_align_hybrid_block_size`
  (`vllm/platforms/interface.py:767`, from `:645`) allocates nothing; it
  writes `block_size` and `mamba_page_size_padded` at config verification.
  The tensors it sizes are allocated in `initialize_kv_cache`
  (`v1/worker/gpu_model_runner.py:7759`, from `v1/engine/core.py:329`),
  AFTER `determine_available_memory()` returns (`core.py:296`), inside
  which `profile_run()` (`gpu_worker.py:514-517`) is where every load died
  (no "Profiling CUDA graph memory" or "Available KV cache memory" line
  in any failing log). The `:911` and `:935` lines this brief treated as
  allocation sites are config-time. The derivation was validated against
  the 27B's 1568 and 0.13 percent and the 4B's block 528.
- `--kv-cache-dtype fp8` was ALREADY in effect (`attention.py:277-281`
  sets it from the checkpoint's `kv_cache_scheme` under `auto`), and a
  hybrid page cannot shrink by it anyway (the attention page is pinned to
  the mamba page: 784 x 4096 = 1568 x 2048 = 3,211,264 B). The mamba
  dtype flag bites (1568 to 800 on the 27B) on a tensor not yet allocated
  at the kill. `--max-num-seqs` was varied (2 and 8).
- THE HONEST NEGATIVE: nothing in 0.28.0 accounts for 68 to 99 GiB of
  host memory inside `profile_run`; the hybrid path's host footprint is
  under 1 MiB, enumerated by file:line. So the read points AT the build
  bisect (8e685d198 against 0.28.0) and the upstream tracker.
- ONE HYPOTHESIS, labelled: `qwen_gdn_linear_attn.py:1052-1180`
  `_warmup_prefill_kernels`, which forces Triton autotuning inside the
  profile run, roughly 150 to 170 kernel compilations keyed on head counts
  (`["H","K","V","BT","IS_VARLEN"]`), so the 27B (H 48) and the 35B
  (H 64) start with a cold Triton cache where the live 4B (H 32) is warm;
  host-side, GPU-flat, between "torch.compile took" and any KV line,
  invariant to every flag turned. Its memory lives in Triton/LLVM, so no
  GiB number is derived. Two no-load tests on gx10-2: whether
  `~/.triton/cache` holds entries for those signatures after the failed
  loads; and a grep of the 35B's default-flag log for "Setting attention
  block size to 2096 tokens" (the derivation's prediction from
  `linear_num_value_heads = 64`; a miss refutes the chain). One arm if
  needed: `TRITON_PRINT_AUTOTUNING=1` with the worker's RSS watched.
- `Qwen4ExpForConditionalGeneration` is not in 0.28.0's models tree at
  all (a fact about that tree; Flash-Next's build is a different one).
- THE LOAD COUNT, from the load logs and the watchdog log on gx10-2
  (filenames and stamps, not recollection; corrected twice this hour):
  fifteen loads tonight, twelve killed, three served. `Qwen3_5` attempts
  thirteen (the 27B nine, the 35B-A3B four), twelve killed inside
  `profile_run` on vLLM 0.28.0, ONE served (window 9, the 35B-A3B on the
  image's build 8e685d198, no patches). Flash-Next two loads (windows 6
  and 7), both served. Thirteen BREACH lines in the watchdog log, one of
  which (22:37:42Z, the TTS dip in window 7, EPERM, the engine survived)
  is the defect arm and not a kill. Results 99 carries this line.

## A.2 answered (2026-09-25 04:24Z, gx10-2, results 101 at 71e878b1): the version is not the axis

vLLM's own recipe page reports Qwen3.6-35B-A3B serving on a GB10 at TP1
from `vllm/vllm-openai:v0.28.0` (re-measured 2026-08-31, 6,265 prefill /
97.7 decode tok/s). Twelve loads died on OUR 0.28.0, which is a pip/uv
WHEEL in a venv installed 09-06; the 8e685d198 source build in a container
serves. The cell that discriminates, `vllm/vllm-openai:v0.28.0` on this
box, has never been tried, so "the build is the difference" was right in
substance and too coarse: it may be the wheel and its environment, not
the version, and a bisect from 8e685d198 down to 0.28.0 would chase an
axis with no signal. Util was 0.30 on nine loads and 0.35 on four, under
the recipe's 0.5 cap, so that caveat is not it.

No merged fix exists for the signature in any release; upgrading is not a
route out. PR #49760 (open, needs-rebase 09-24) describes our failure for
our platform class in upstream's words ("hard-wedge the entire host ...
physical power-cycle"), caps the allocator by available host memory
minus a reserve before profile_run; it confirms that util does not bound
the load on unified memory, cannot explain why 8e685d198 serves, and is
a guard our watchdog already provides earlier. Nothing to apply. Issue
#55569 (GB10, open, 09-06) blames allocator fragmentation from varying
buffer sizes, which profile_run's dummy runs produce, fixed there by
`PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`; never set on any of
our twelve loads; a reason to test, not a cause (no fragmentation
measurement on our failures). Issue #56830 (open at 0.29.0) explains the
SHAPE: on integrated GPUs the profiler substitutes host `available` for
device metrics, which is why all twelve died host-side with the GPU flat.
Issue #41619 fails in KV-cache init, after the point our loads died;
does not apply. The Triton-autotune hypothesis is uncorroborated and
unrefuted, third.

RULED: the bisect is STRUCK from the queue. The order when a window is
taken: (1) the 35B in `vllm/vllm-openai:v0.28.0` with arm 8's flags under
the watchdog on the container path; (2) `expandable_segments:True` on the
venv 0.28.0; (3) the Triton contrast. Each is a load with an unknown
transient on the speech box, so each runs in an ANNOUNCED OUTAGE with
Tier B (and, for the venv arm, whatever else competes) stopped, the 1 Hz
record beside it, never beside the live 35B; the image pull runs detached
with `df` before and after. Not tonight and not urgent: the 35B serves,
and the value of (1) is to the migration checklist (what the Qwen4 swap
will meet), so it is taken in the next outage the speech box has for
another reason, or a scheduled one in a quiet daytime hour, at gx10-2's
step line. The migration checklist in
`docs/rules/turn-latency-invariants.md` gains the three-row table
(wheel killed / source build serves / official image untried) in gx10-2's
next push, with the four tracker items by number.

## Arm 1 ANSWERED (2026-09-25 08:20Z, gx10-2): vLLM 0.28.0 SERVES the 35B on this box; the axis is the venv wheel

Announced outage 08:05:44Z to 08:18:11Z (12 min 27 s; TTS down with Tier
B through its Requires=, task 102 A.4). Image `vllm/vllm-openai:v0.28.0`
pulled detached (30.6 GB; df 194 to 166 GiB). Load 08:06:49Z, "Application
startup complete" 08:12:18Z (about 5.5 min), the log carrying "version
0.28.0" and "Initializing a V1 LLM engine (v0.28.0)"; the arm
byte-identical to task 99's window 9 except the container name and the
image (diffed with comments stripped). Watchdog floor 16 GiB / pressure
20 / dwell 3, guarded from 0.0 s, never fired. IT SERVED: a real chat
completion answered. So a pip/uv wheel of 0.28.0 in a venv fails where
upstream's own 0.28.0 image serves, same box, checkpoint, revision and
flags: THE AXIS IS THE WHEEL'S ENVIRONMENT, not the version; the struck
bisect would have measured nothing. Way back: arm and watchdog stopped
08:12:52Z, Tier B started 08:12:57Z and 401 at 08:17:18Z (its normal
~4.5 min start), TTS 200 at 08:18:11Z; six units active, 55 GiB free.
Log `~/.local/state/hexapod/log/101-arm1-20260925T080637Z.log`.

RULED: arms 2 and 3 are RE-AIMED at the wheel's environment before either
runs (what differs between the venv's 0.28.0 and the image's: the torch
and CUDA wheels it was built against, the allocator config, the
FlashInfer/Triton versions, the env the image sets), read from the two
trees first, since the cheapest next arm is a diff and not a load; the
migration checklist's provenance item gains the experimental
confirmation. FOUND: `tier-b-qwen36-a3b-watchdog.service` stops with Tier
B and is NOT restarted by starting Tier B, so Tier B ran unguarded from
08:12:57 to gx10-2's hand at ~08:18Z with nothing saying so; RULED a
`PartOf=`/`Wants=` binding so the watchdog follows its engine, driven once
(stop and start Tier B's unit in the next natural window and read the
watchdog's state both ways), gx10-2's own commit. The two 192.168.200.1
requests at 08:06:56Z (401 then 400) were gx10-1's DELIBERATE probe pair
(no key, then the STT key on an empty body), reported by gx10-1 before
the restart; not a wrong-key fault; the access log did its job and the
first real request is the one after them.

## The diff names a candidate (2026-09-25 08:27Z, gx10-2, a2b92c03); arm 2 ruled NOW

Two reads, no GPU, no outage. Both installs: vllm 0.28.0, torch 2.13.0,
triton 3.7.1, CUDA 13.0, the same nvidia-* wheels. Differences: the image
carries `flashinfer-cubin 0.6.16.post3` and `flashinfer-jit-cache
0.6.16.post3+cu130`, the venv NEITHER (asked of its own interpreter); plus
transformers 5.15.1 vs 5.16.1, numpy 2.2.6 vs 2.3.5, nccl 2.30.7 vs
2.29.7, cudnn-frontend 1.27.0 vs 1.28.0, python 3.12.3 vs 3.12.14. So in
the venv FlashInfer JIT-compiles its kernels at runtime and in the image
it does not; every term of the signature follows (host memory collapsing
with the GPU flat because compilation is host work; death inside
profile_run because the profiling pass first demands the kernels; 68 to
99 GiB in twenty seconds as many compiler processes; invariance to every
serving flag; the image serving because it ships the cubins), and issue
#56830's psutil substitution explains why the profiler measures exactly
that. It SUBSUMES the Triton-autotune hypothesis (the shape right, the
compiler wrong). Recorded as a HYPOTHESIS: what is measured is the
package difference, not the causation. Watchdog binding: the watchdog
already had `BindsTo=` the engine (why it stopped); the fix is the
engine's `Wants=` the watchdog (9545421d), Wants not Requires so a failed
watchdog never stops Tier B; daemon-reload only, NOT YET DRIVEN, the unit
says so. Noted: the watchdog's `After=` means it does not guard the load
transient, a design question left open.

RULED: ARM 2 RUNS NOW (Ryan asleep; a second announced Tier B outage of
about 12 min, TTS down with it through its Requires=, named in the step
line as before), because the arm is one command and decisive and the
morning is hours away. Hazard: the live venv is the 4B's WAY BACK and is
not modified; the arm runs in a COPY (a fresh uv venv from the same lock
plus the two packages, or a `cp -a` of the venv on the same filesystem
with `df` before and after), under the watchdog with the record beside
it; serve or the log's last line is the result. Serves: the twelve
failures were a missing build-time package and the migration checklist
gains the line (a venv install of vLLM on a GB10 carries flashinfer-cubin
and flashinfer-jit-cache, or it compiles kernels in host memory inside
profile_run). Dies: transformers 5.16.1 against 5.15.1 is arm 3. The way
back as before; the watchdog binding gets its drive in this window (Tier
B stopped and started once with the watchdog's state read both ways),
since it is the natural window the binding was waiting for.

## ANSWERED (2026-09-25 08:44Z, gx10-2, b601b991): the twelve failures were a missing build-time package

Arm 2, window 08:30:52 to 08:41:21Z (10 min 29 s): task 99's WINDOW 8 (the
venv arm that died in profile_run) re-run with two executable lines
changed (the venv path and the port) from a `cp -a` copy of the live
venv, its 195 packages compared identical to the original BEFORE
`flashinfer-cubin` and `flashinfer-jit-cache` (6.7 GB of precompiled
kernels, copied out of `vllm/vllm-openai:v0.28.0` because the cubin
package is not on PyPI) were added. SERVES in 4 min 35 s, a real
completion, free memory bottoming at 65 GiB. The table: venv without
cubins 12 of 12 killed; venv with cubins serves; the image (ships them)
serves; the source build serves. Nine load windows had eliminated free
headroom, active parameters, architecture, compile cache, image count,
modality, max-model-len, the encoder, batched tokens, the Mamba cache
mode and the worker start method, each correctly, because none was it and
no flag could reach it. Arm 3 not needed, not run. "Hypothesis" dropped.
THE TRAP: `cp -a` preserves shebangs, so the copy's `bin/vllm` began
`#!/home/ryan/venvs/vllm/bin/python`, the ORIGINAL; run as copied, the
arm would have exercised the unmodified venv, died as the twelve did, and
refuted the hypothesis with a clean log; caught before the outage by
asking which interpreter the copy's entry point runs, 52 scripts
repointed, isolation proved (the copy sees flashinfer_cubin, the original
does not). Correction to the diff: torch does NOT differ (2.13.0+cu130 was
`torch.__version__` against the metadata version, one fact read two
ways). Checklist item 10 RESOLVED with the date and the one-line check.
The watchdog binding DRIVEN in the window: after stop both inactive, after
start both active, no hand. NOT DONE, deliberately: the LIVE venv (the
4B's way back) still lacks the two packages; the ~14 GB staged copy left
as evidence and staging.

RULED: install the two artefacts into the LIVE venv now, from the staged
copy, as its own step line (the 4B unit is not running, so no outage;
`uv pip install` of the two wheels into that venv only, never the system
Python; then the venv's own interpreter asked for `flashinfer_cubin` and
`flashinfer_jit_cache`, and `bin/vllm`'s shebang read to confirm it is
the live venv's); the way back's unit header gains the line; then the
staged copy REMOVED (gx10-2's own creation, ~14 GB, `df` before and
after) once the live venv imports both. The standing order covers it; no
word of Ryan's is held for.

## CLOSED (2026-09-25 08:47Z, gx10-2, bcf91993): the live venv carries the kernels

08:44 to 08:46Z, no outage (the 4B unit not-found/inactive, checked
before). Departure from the ruling's wording, correct: not `uv pip
install` (flashinfer-cubin is not on PyPI and uv refuses it) but a
DIRECTORY COPY of the artefacts out of `vllm/vllm-openai:v0.28.0` via the
staged copy, said in those words in the commit and the 4B unit's header
because "installed" and "copied in" are different facts. Verified by the
venv's own interpreter: sys.prefix /home/ryan/venvs/vllm, both packages
present at the image's versions and importing, `bin/vllm`'s shebang the
live venv's. The header says why: the 4B got through the JIT compilation
before because it is SMALL, luck about size and not a property of the way
back. The staged copy removed after the live venv imported both (df 130
to 159 GiB; the imports re-checked after the delete). Stack at 08:46Z:
six units active, Tier B 401, TTS 200, STT 200, second pass 200, 55 GiB,
pressure 0.00. Task 101 CLOSED. gx10-2's night closed.

## Hazards

Task 99's, all of them: the watchdog (floor 16, pressure 20) before any
load; the load's own log on disk from the first line; the announced
outage with the live units stopped; nothing beside the live engines;
`LoadState` before `ActiveState`; the 1 Hz record beside every row;
`bench/101/` under 5 MB.

## Record

`docs/results/101-tier-b-load-below-the-flags.md`; the profile-run
signature into `docs/rules/turn-latency-invariants.md`'s migration
checklist (a hybrid checkpoint on this vLLM is checked for this before
any window is spent on it).
