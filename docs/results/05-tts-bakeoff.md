# Task 05 results: the TTS bake-off

Brief: `docs/tasks/05-tts-bakeoff.md`.
Box: `gx10-1` (DGX OS / Ubuntu 24.04.4 LTS arm64, NVIDIA GB10, sm_121).
Date: 2026-09-05.
Raw output, scripts, logs and the listening set: `bench/05/`.

## Preconditions

Captured 2026-09-05T17:27:33+00:00 in a single pass, before any TTS work.
Raw record with every command and its output:
**`bench/05/logs/preconditions.md`**, citing the verbatim capture
`bench/05/logs/preconditions-raw.txt`. Nothing needed `sudo`; the system Python
was never used; **no process was signalled, started or stopped** — both vLLM
servers were left exactly as task 04 finished them.

### Versions

| | |
|---|---|
| OS / kernel | Ubuntu 24.04.4 LTS arm64 / `6.17.0-1032-nvidia` |
| driver / GPU | `580.173.02` / NVIDIA GB10, sm_121 |
| CUDA | 13.0 (`nvcc` V13.0.88), driver reports CUDA 13.0 |
| uv | `0.12.9 (aarch64-unknown-linux-gnu)`, `/home/ryan/.local/bin/uv` |
| `espeak-ng` | **not installed on this box** (`which espeak-ng` → nothing); installing it needs `sudo`, so it was not installed. See `bench/05/engines/kokoro/BUILD.md` §3 for what was used instead. |

### The two servers

| tier | port | PID | `/health` | up since | uptime at capture | `--gpu-memory-utilization` | `--speculative-config` |
|---|---|---|---|---|---|---|---|
| A | 8000 | **2167803** | **200** | 2026-09-05 05:54:30 | 11 h 33 m | **0.50** | **absent** (`grep -c` → 0) |
| B | 8004 | **1176880** | **200** | 2026-09-04 22:00:35 | 19 h 27 m | **0.20** | absent (`grep -c` → 0) |

Both `/proc/<pid>/cmdline` are quoted in full in `bench/05/logs/preconditions.md`
§3. Tier A is the no-speculator command task 04 installed; Tier B is the task 03
process, untouched. `ss -ltnp` confirms each PID owns its port.

### Memory

```
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        83Gi        19Gi       296Mi        20Gi        38Gi
Swap:           15Gi        11Gi       4.9Gi

MemFree 19.4 GiB   MemAvailable 38.5 GiB   Cached 19.4 GiB   SwapFree 4.9/15 GiB
```

Two figures carry forward from task 04 and both matter here:

- **CUDA's free figure tracks `MemFree`, not `MemAvailable`.** 19.4 GiB free at
  the start of the task is the budget a third CUDA context has, and it was
  enough for every Kokoro run.
- **Swap is 11.1 GiB used of 16 GiB**, up from the 4.4 GiB task 04 ended at,
  after 1 day 11:56 of uptime with both engines resident.

**A `free -h` bracket around a run is not a usable memory measurement on this
box today.** Four agents were building, downloading and loading models on it in
parallel through this task, and `MemAvailable` moves by tens of GiB on their
schedule, not the measured engine's: the 1 Hz sampler beside the Kokoro pass
recorded it falling steadily at ~0.15 GiB/s *before the process started and for
minutes after it exited*, and a control run twenty minutes later saw `MemFree`
**rise** by 20 GiB across an identical pass. **Per-engine memory in this task is
therefore the engine process's own peak RSS** (`/usr/bin/time -v`) **and its
in-process `/proc/meminfo` delta measured in isolation**, with the `free -h`
bracket kept in `bench/05/runs/<engine>/` as context and not as the number.

`nvidia-smi` reports the GB10's aggregate `Memory-Usage` as **`Not Supported`**;
only per-process figures are available (Tier B 19,678 MiB, Tier A engine core
57,935 MiB, **75.8 GiB of the 121.63 GiB unified pool committed before any TTS
engine starts**). **Every per-engine GPU-memory number in this task is therefore
a `free -h` / `/proc/meminfo` delta, not an `nvidia-smi` reading.**

### Tier A's fraction, and the CUDA-context rule

**Tier A stays at 0.50.** No engine measured so far has needed it lowered; if one
does, the memory it asked for and the `MemFree` at the time are recorded here,
0.45 is tried once, and both results are kept.

Task 04's rule — create the CUDA primary context before loading weights — was
applied to every Kokoro process: a one-node graph opens the context first, then
the 325 MB graph loads. **No `cudaSetDevice` / `CUDA_ERROR_OUT_OF_MEMORY` failure
occurred at any point in the Kokoro work**, so there is no such error to quote.
The one failure that did occur was a cuDNN `dlopen`, quoted verbatim in
`bench/05/engines/kokoro/BUILD.md` §2.

### Deviations affecting deploy

Two things moved on this box after the capture above, and neither is a curiosity:
both are constraints on what `deploy/` can start and how. Every number below cites
the file it came from.

#### 1. Tier A was lowered 0.50 → 0.45 during the Fish bring-up

The brief allows exactly this, once (`docs/tasks/05-tts-bakeoff.md:41-43`):
*"Tier A stays at 0.50 unless an engine cannot fit; then record the memory it
asked for and what was free, try 0.45 once, record both."* The Fish build agent
invoked it at **17:48:31**, and Tier A has been at 0.45 ever since —
`### Tier A's fraction, and the CUDA-context rule` above records the state
*before* that decision; this records what happened after.

**What could not fit.** Fish s2-pro on vLLM-Omni took six serve attempts
(`bench/05/engines/fish_omni/BUILD.md` §4, the attempts table). Three of them
died in the same place: vLLM-Omni starts its two stages **sequentially**, and
stage 1's CUDA context creation failed — task 04's third-context hazard, one
process further along. The error text is byte-identical in all three logs:

```
  File ".../vllm/utils/mem_utils.py", line 147, in measure
    self.free_memory, self.total_memory = torch.accelerator.get_memory_info(device)
  File ".../torch/accelerator/memory.py", line 252, in get_memory_info
    return torch._C._accelerator_getMemoryInfo(device_index)
torch.AcceleratorError: CUDA error: out of memory
Search for `cudaErrorMemoryAllocation' in https://docs.nvidia.com/cuda/cuda-runtime-api/group__CUDART__TYPES.html for more information.
```

| # | when / stage-1 PID | log (`bench/05/logs/`) | `MemFree` at the fork | `MemAvailable` then |
|---|---|---|---|---|
| 3 | 17:46:56, pid 4080327 | `fish-omni-gmu0.16.log:160-169` | **not sampled** — the 1 Hz sampler was added after this attempt (`BUILD.md` §6). The box 95 s later, at the kill: **27 596 916 kB** | **40 287 280 kB** (`tier-a-restart-045.txt`) |
| 4 | 17:55:49, pid 4111787 | `fish-omni-gmu0.16-tierA045.log:160-169` | **8.46 GiB** (raw `8 457 412 kB`, `fish-memfree-gmu0.16-tierA045.tsv` @17:55:48) | **19.85 GiB** (`19 851 064 kB`) |
| 5 | 18:02:18, pid 4137615 | `fish-omni-gmu0.16-reaper.log:161-170` | **3.2–4.5 GiB** (trough `3 202 692 kB` @18:02:15; `3 712 372 kB` at the error) | **6.5–8.9 GiB** (`fish-memfree-gmu0.16-reaper.tsv`) |

`MemAvailable` was 2–3× `MemFree` in every failing case: **CUDA's free figure on
GB10 follows `MemFree`, and reclaimable page cache is not available to a new
context** (`bench/05/engines/fish_omni/BUILD.md` §6). Attempt 3 was not a KV
shortfall — stage 0 had already served at `Free memory on device (34.09/121.63
GiB)` with `GPU KV cache size: 22,448 tokens`
(`bench/05/logs/fish-omni-gmu0.16.log`).

**`free -h` at the decision point**, 17:48:31, with Tier A still at 0.50
(`bench/05/logs/tier-a-restart-045.txt`):

```
               total        used        free      shared  buff/cache   available
Mem:           121Gi        83Gi        26Gi       291Mi        13Gi        38Gi
Swap:           15Gi        11Gi       4.8Gi
MemFree:        27596916 kB
MemAvailable:   40287280 kB
```

and after `kill 2167803` (gone 17:48:44): `MemFree: 88181520 kB`,
`MemAvailable: 100872960 kB`.

**The restart**, verbatim from the same record:

```
kill 2167803
NO_SPEC=1 GPU_MEM_UTIL=0.45 STEP=7 DETACH=1 \
  LOG=bench/05/logs/vllm-a-step7-nospec-045.log bench/01/vllm/serve.sh
```

Tier A was already running with no speculator, so the restarted command line
differs from the killed one **in the memory fraction and nothing else**. Ready
2026-09-05T17:52:48 as **PID 4086353**:

```
GPU KV cache size: 776,874 tokens, Maximum concurrency for 65,536 tokens per request: 11.85x
Free memory on device (93.4/121.63 GiB) on startup. Desired GPU memory utilization is (0.45, 54.73 GiB).
  Actual usage is 25.12 GiB for consumed memory (weights + non-torch), 2.35 GiB for peak activation,
  and 0.41 GiB for CUDAGraph memory. ... Current kv cache memory in use is 27.27 GiB.
init engine (profile, create kv cache, warmup model) took 58.98 s (compilation: 8.86 s)
```

then warmed with `bench/01/warmup.py`, **3/3 requests 200**
(interactive16k 9.88 s, small 0.75 s, scene_image 2.90 s). **4 m 17 s from kill
to a warmed Tier A.** PID **2167803 → 4086353**; the new PID is the one every
Part C and Part D number was taken against
(`bench/05/runs/TABLE.md`, box-state table).

**Whether 0.45 was strictly necessary is not cleanly established, and this
result does not claim it was.** The Fish build agent's own statement
(`bench/05/engines/fish_omni/BUILD.md` §7b): *"It was dropped (attempt 4)
before the page-cache reaper and the smaller context were tried, and attempt 4
still failed. Nothing here proves 0.50 would fail with the other two levers in
place; the honest statement is that Tier A is at 0.45 now and the engine serves.
Testing 0.50 costs one Tier A restart."* The two levers that came after the drop
and did the remaining work were `posix_fadvise(POSIX_FADV_DONTNEED)` on the
checkpoints — one pass took `MemFree` **4.7 → 39.2 GiB** with `Cached`
36.4 → 2.0 GiB (`bench/05/logs/fish-drop-pagecache.txt`) — and
`MAX_MODEL_LEN=4096`, which is what finally let stage 1 fork at
**MemFree 18.0 GiB** (attempt 6, 136 s to `/health`).

**Tier B was never touched.** PID **1176880** on `:8004` at `gmu 0.20`, `/health`
200 before and after every serve and every pass
(`bench/05/engines/fish_omni/BUILD.md` §0 and §6 health table;
`bench/05/runs/TABLE.md` header).

#### 2. Only one TTS engine fits beside the two tiers at a time

Tier A (0.45) + Tier B (0.20) hold **0.65 of 121.63 GiB ≈ 79 GiB** before any
TTS engine starts, leaving ~42 GiB — and the shipped vLLM-Omni deploy YAMLs ask
for **0.70 (Fish), 0.60 (CosyVoice 3) and 0.60 (Qwen3-TTS) *each***
(`bench/05/engines/qwen3_tts/BUILD.md` §2b). Qwen3-TTS never started for exactly
this reason. Its record, verbatim (`bench/05/engines/qwen3_tts/BUILD.md` §2b,
evidence in `bench/05/engines/qwen3_tts/logs/memwatch.log`):

> **serve deferred: CosyVoice 3 (:8011) holds memory, MemFree 22 834 148 kB
> (21.8 GiB) against the 24.3 GiB that `GPU_MEM_UTIL=0.10` on two stages asks
> for. Fish s2-pro (:8010), the task's baseline, had also just failed to boot
> into the same pool and still has to retry. Nothing was killed.**

Re-checked 18:06:46 and it had got worse, not better: *"With Tier A, Tier B and
Fish resident and CosyVoice mid-boot, **MemFree was 4.9 GiB against the 24.3 GiB
this engine asks for at `GPU_MEM_UTIL=0.10`** — and even the reduced
`0.06 + 0.05` ≈ 13.4 GiB would not have fitted."* Its closing finding is the
general statement: *"**The box could not hold two vLLM-Omni TTS engines at once
today** beside Tier A at 0.45 and Tier B at 0.20. If all three candidates must
be measured, they have to be serialised, or Tier A has to come down further —
and the latter is outside this task's scope and the brief forbids it."*

CosyVoice 3 did serve, but its own record shows the same wall from the other
side: boot 3 (18:04:16) was **slower than boot 2 despite a warm `torch.compile`
cache** *"because by then the Fish server on :8010 had come up beside it and the
box was into swap"*, and the same sentence repeated four times on the same
server while Fish loaded beside it spanned **TTFA 0.748–3.766 s and RTF
0.626–2.081** at `MemFree` 3.19–3.45 GiB. Its own summary:
*"TTFA ≈ 0.73 s and RTF ≈ 0.45–0.59 with the box quiet, degrading to 3.8 s /
2.08 with four model servers resident and swap exhausted"*
(`bench/05/engines/cosyvoice/BUILD.md` §6). The state all three engines were
resident in, `free -h` at 18:13 (`bench/05/engines/fish_omni/BUILD.md` §6):

```
              total  used  free  shared  buff/cache  available
Mem:          121Gi 115Gi 3.6Gi   690Mi       4.0Gi      5.9Gi
Swap:          15Gi  15Gi  240Mi
```

**115 GiB used and swap exhausted** — recorded there because every timing in
that build log was taken in it, and it is why the Part C pass was run
**one engine resident at a time**: *"Four engines, four full 40-item paced
passes, one engine resident at a time"* (`bench/05/runs/TABLE.md`). The per-pass
box state from the same file — the three cloning engines each had the box to
themselves apart from the two tiers:

| pass | servers up beside it | `MemFree` before | swap free before |
|---|---|---|---|
| `kokoro` (17:44) | Tier A **0.50**, Tier B, plus three other agents building | ~6.1 GiB | 4.8 GiB |
| `fish_omni` (18:43) | Tier A 0.45, Tier B, Fish on `:8010` | 20.6 GiB | 1.3 GiB |
| `cosyvoice` (18:54) | Tier A 0.45, Tier B, CosyVoice on `:8011` | 17.9 GiB | 4.1 GiB |
| `qwen3_tts` (19:07) | Tier A 0.45, Tier B, Qwen3-TTS on `:8012` | 27.1 GiB | 0.9 GiB |
| `qwen3_tts-adaptive` (19:13) | Tier A 0.45, Tier B, Qwen3-TTS on `:8012` | 25.7 GiB | 0.8 GiB |

The measured per-engine footprints, once each was alone beside the tiers
(`bench/05/runs/TABLE.md`, GPU-memory and MemFree-released rows; `nvidia-smi`
aggregate is `Not Supported` on GB10, so these are per-process):

| engine | resident footprint | breakdown | `MemFree` released on stop |
|---|---|---|---|
| Kokoro (floor) | **~3.0 GiB** | one process, ORT CUDA arena included; no vLLM stages | n/a (in-process) |
| Fish s2-pro | **15.57 GiB** | stage0 14 360 MiB + stage1 1 583 MiB (API server holds none) | 21.0 → 40.9 GiB (**+19.9**) |
| CosyVoice 3 | **12.00 GiB** | api 1 424 + stage0 8 518 + stage1 2 345 MiB | 17.2 → 36.8 GiB (**+19.6**) |
| Qwen3-TTS | **15.32 GiB** | stage0 12 834 + stage1 2 853 MiB | 25.7 → 45.3 GiB (**+19.6**) |

Two of those at once is 27–31 GiB of resident footprint, and each one's *boot*
transient is larger again — ~19.6–19.9 GiB of `MemFree` comes back when one
stops, against the ~42 GiB the two tiers leave. That is the arithmetic behind
the deferral.

#### Why each matters for `deploy/`

- **Sequential start order is a requirement, not a preference.** vLLM-Omni forks
  stage 1 only after stage 0 has loaded, profiled and captured graphs, and stage
  1's context creation sees whatever `MemFree` is at that instant — so a unit
  file that starts the TTS engine concurrently with the tiers, or with anything
  else loading weights, will hit the `torch.AcceleratorError: CUDA error: out of
  memory` above rather than a clean failure; `deploy/` must order the tiers and
  the TTS engine with a readiness gate between them, exactly as RRRobot's
  inherited sequential-engine-start rule does (`CLAUDE.md`, "Rules for the GX10
  session").
- **The memory budget has no room for a second TTS engine.** With Tier A at 0.45
  and Tier B at 0.20 the box has ~42 GiB left, one 12–16 GiB TTS engine fits and
  two do not, so `deploy/` must pin the chosen fraction per unit (Fish at
  `GPU_MEM_UTIL=0.145` / `MAX_MODEL_LEN=4096` is the floor that worked, not a
  tuned optimum) and treat "which single TTS engine is resident" as a
  configuration choice rather than something the box can be left to arbitrate.

## Part A: reference voice, text set, instruments

Everything in this part is stdlib-or-existing-venv: nothing was built, no
package was installed, and the only GPU work was the two instrument self-tests.
Files: `bench/05/text/`, `bench/05/ref/`, `bench/05/fidelity.py`,
`bench/05/intelligibility.py`, `bench/05/listen/INDEX.md`,
`bench/05/fidelity-scoping.md`, logs in `bench/05/logs/`.

### A.1 The tag vocabulary is square brackets, not parentheses

The brief and the task prompt both expect `(joyful)` / `(break)`-style
parenthesised markers. **That syntax does not exist in RRRobot.** Grepped on
2026-09-05: `grep -rE '\((joyful|sad|whisper|laugh|sigh|break|excited)\)'` over
`brain/`, `cortex/`, `service/`, `robot/` and `workspace-engines/` finds nothing
outside prose. What Fish s2-pro actually receives is `[lower case free text]`
— square brackets, no label, no colon, no arguments.

RRRobot has two vocabularies and only the first is closed. Full table with
every source line: **`bench/05/text/README.md`**. In brief:

1. **The closed 11-name emotion set the LLM may emit** — `excited, happy,
   surprised, curious, affectionate, sad, sleepy, thinking, focused, confused,
   angry`. Sources: `brain/reachyd/turn/prosody.py:24-26` (`EPISODE_TAGS`),
   `robot/src/rrrobot/voice/tts_instructions.py:32-35` (`_TAGS`, the robot-side
   mirror), `workspace-engines/AGENTS.md:60-64` (the system prompt: "accepts
   ONLY these 11 verbatim values"). These are written `[EMOTION:happy]` and are
   **stripped before TTS** by `robot/src/rrrobot/audio_segments.py:37-40`
   (`_ACTION_PATTERN`), so they never reach the voice as text.

2. **The Fish inline tags that do reach the TTS** —
   `cortex/engines/streaming_tts.py:151-163`, `_EMOTION_TAG`: 11 emotions ×
   two registers, translated at the TTS boundary. `[very excited]` `[excited]`
   `[super happy]` `[happy]` `[shocked]` `[surprised]` `[very curious]`
   `[curious]` `[very affectionate]` `[affectionate]` `[very sad]` `[sad]`
   `[very sleepy]` `[sleepy]` `[thoughtful]` `[intensely focused]` `[calm]`
   `[very confused]` `[confused]` `[very angry]` `[angry]`. The header comment
   at `streaming_tts.py:145-150` states the reason: "Qwen3-TTS consumed a
   natural-language PROMPT; Fish s2-pro instead takes inline [tags] in the
   text."

3. **An open free-form voice channel** — `workspace-engines/AGENTS.md:70`:
   "free-form cues in brackets, inline — `[whisper]`, `[laughing]`, `[long
   pause]`, `[in a tiny voice]`, anything (open-ended, not a fixed list —
   improvise)". The code path is `streaming_tts.py:174`, `return f"[{s}]"`.

Placement: the affect tag is prepended to the clause with a single space
(`streaming_tts.py:196`, `"input": f"{tag} {text}" if tag else text`), a tag may
also sit mid-sentence, and explicit wins — if a clause already opens with `[`,
cortex does not prepend its own (`streaming_tts.py:187-189`). Backend for
reference: `fishaudio/s2-pro` on vLLM-Omni, voice `sohee`
(`cortex/README.md:247-248`).

**Consequence for the bake-off**: the "tags" capability being measured is
free-text bracketed style cues, not a fixed enum. An engine that accepts an
arbitrary bracketed phrase is doing what Fish does; an engine with a closed
emotion list is doing something narrower, and its adapter records the mapping.

### A.2 The text set

`bench/05/text/make_text.py`, stdlib, **seed 20260905** →
`bench/05/text/manifest.tsv`, 40 items, ids `01`–`40`. The sentences are
hand-written in the script in the register of the robot's spoken replies; the
seed only selects from the pools and permutes. `make_text.py --check`
regenerates and diffs against the committed file — it reports `identical`.

Columns: `id`, `slug`, `kind`, `tags`, `text_tagged`, `text_plain`, `words`.
`text_plain` is `text_tagged` with every `[...]` removed by RRRobot's own strip
regex (`brain/reachyd/providers/cortex_resident.py:42`) — it is what a
tag-blind engine is sent and what the WER instrument scores against.

| | items | words min / median / max |
|---|---|---|
| neutral, ids 01–25 | 25 | 6 / 15 / 47 |
| emotive, ids 26–40 | 15 | 7 / 12 / 22 |
| total | **40** | **701 words** |

The 25 neutral items are 8 acknowledgements, 8 answers, 4 questions back and 5
two-sentence explanations, all 5–60 words. The 15 emotive items use 14 distinct
tags — `angry` 1, `excited` 1, `happy` 1, `laughing` 3, `long pause` 2, `sad` 1,
`shocked` 1, `sighs` 1, `super happy` 2, `thoughtful` 2, `very affectionate` 1,
`very curious` 2, `very sad` 1, `whisper` 1 — and **5 items carry two tags**,
with the second tag mid-clause. `make_text.py:check()` asserts the brief's eight
capabilities are all present: joy, sadness, surprise, a whisper, a laugh, a
sigh, a mid-sentence pause and an excited question.

`bench/05/listen/INDEX.md` is generated from the same manifest by
`bench/05/listen/make_index.py`: one row per item (id, slug, kind, tags, the
text as sent) plus an **Engine notes** section, one `###` block per engine,
which each engine agent fills in. The generator preserves everything between
the `<!-- ENGINE NOTES -->` markers, so refreshing the item table never eats an
engine's notes.

### A.3 The reference voice

**Ryan's clip had not arrived on this box when Part A was written**, so the
brief's fallback applied: one LibriSpeech test-clean speaker, the same clip for
every engine. *(It arrived at 18:00, before any engine pass ran —
`bench/05/ref/voice.wav` + `voice.txt`, `bench/05/ref/PROVENANCE.md`. **Every
Part C and Part D number is against `ref/voice.wav`**, not against the
stand-in; the three files below stay as the fidelity instrument's self-test
material and as Kokoro's second column. See "Ryan's parts" at the end.)* Built by
`bench/05/ref/make_ref.py` (stdlib; FLAC decoded through the system
`libsndfile.so.1` by ctypes, the path task 04 established — there is no
`ffmpeg`, `sox` or `flac` CLI here). All three files are 16 kHz PCM16 mono and
the decode was verified bit-exact against each FLAC's STREAMINFO MD5.

| file | speaker | utterance id | seconds | bytes |
|---|---|---|---|---|
| `bench/05/ref/ref-librispeech-5105.wav` | **5105** (`elongman`, M) | `5105-28241-0015` | **29.140** | 932 524 |
| `bench/05/ref/same-5105.wav` | 5105, a *different* chapter | `5105-28233-0007` | 26.140 | 836 524 |
| `bench/05/ref/other-7021.wav` | **7021** (`Nodo420`, M) | `7021-79740-0011` | 10.315 | 330 124 |

Each is a single utterance — no concatenation and no inserted silence were
needed. `5105-28241-0015` is the longest single test-clean utterance by a male
speaker inside the brief's 20–30 s window. The floor speaker is also male on
purpose: a cross-sex floor would flatter every engine. Transcripts, sha256s and
the CC BY 4.0 licence (LibriSpeech, `~/corpora/librispeech/LICENSE.TXT`,
<https://www.openslr.org/12>) are in **`bench/05/ref/README.md`**, which also
says what to do when Ryan's clip arrives: drop it in as
`bench/05/ref/ref-ryan.wav` and rerun the fidelity column with
`--ref bench/05/ref/ref-ryan.wav`, keeping both columns.

### A.4 The fidelity instrument

Scoping, ten minutes, three candidates: **`bench/05/fidelity-scoping.md`**.
speechbrain/ECAPA and Resemblyzer are in neither of the four venvs (checked:
nemo, onnx, ct2, vllm) and neither was attempted — speechbrain's audio path
goes through `torchaudio`, which task 04 Part A showed cannot decode anything
on this box, and Resemblyzer is an older 256-d encoder that brings a
`webrtcvad` C extension. Both are recorded as passed over, not as failures.

**Chosen: NeMo TitaNet-L in the existing task-04 venv.** No build, no new
wheel, no new venv, and it is driven tensor-first so no audio decoder is
involved.

| | |
|---|---|
| model | `nvidia/speakerverification_en_titanet_large` |
| revision (pinned in `fidelity.py`) | `0dc382f40121a5fbd34db10a2bb04d826c2be6a8` |
| artefact | `speakerverification_en_titanet_large.nemo`, 97 MB |
| embedding | 192-d, plain cosine |
| runtime | `/home/ryan/venvs/nemo/bin/python`, nemo_toolkit 3.0.0, torch 2.14.0+cu130, numpy 2.5.2, huggingface_hub 1.30.0 |
| device | `cuda` (GB10); CUDA context created before the weights, per task 04 |
| **load time** | **6.95 s** including the 97 MB download; **3.44 s** warm from the HF cache |

No `cudaSetDevice` failure occurred — the one-element `cuda` tensor succeeded
first try with both vLLM servers up, so there is no error to quote.

Audio: stdlib `wave` + numpy, any rate resampled to 16 kHz in process by
band-limited FFT resampling (`rfft` → truncate/zero-pad → `irfft`). Checked:
the reference upsampled to 24 kHz, written as a 24 kHz WAV and read back
through that path embeds to **cosine 1.0000** against the original, so the
resampler does not move the metric.

**Self-test** (`/home/ryan/venvs/nemo/bin/python bench/05/fidelity.py
--self-test`, log `bench/05/logs/fidelity-selftest.log`):

| case | cosine |
|---|---|
| reference vs itself | **1.0000** |
| same speaker, different chapter (`same-5105.wav`) | **0.9147** |
| **the floor** — a different male speaker (`other-7021.wav`) | **0.1424** |

So the usable range is about 0.77 wide, and **0.9147, not 1.0, is the practical
ceiling**: an engine cloning this voice as well as the speaker clones himself
on another day would sit near 0.91. A cosine is a speaker-identity number and
says nothing about whether the speech is pleasant — that is Ryan's ranking.

CLI: `fidelity.py --ref REF.wav --items DIR --out fidelity.csv [--floor
OTHER.wav]`; writes a per-file CSV (`file,seconds,rate_in,cosine`) and a
`.summary.json` with n / p50 / mean / min / max, the model revision and the
load time.

### A.5 The intelligibility instrument

`bench/05/intelligibility.py`. **The recogniser is the batch TDT role**, not
the cache-aware streaming one: NeMo-Speech.cpp with NVIDIA's q8_0 GGUF of
`nvidia/parakeet-tdt-0.6b-v3` @ `541d1f99c6b0c3cd0b11a95167540bb8edefd82b`,
through the task 04 adapter `bench/04/adapters/nemo_speech_tdt.py`, invoked the
way `bench/04/engines/nemo_speech/run.sh` invokes it (the prebuilt
aarch64 + CUDA 13 release tree through its C ABI by ctypes, so the *system*
`python3` is enough — no venv, no torch). **Why the batch role**: this
instrument measures the TTS, so the recogniser should be the most accurate one
available and its latency is irrelevant; the streaming model trades accuracy
for a look-ahead budget nothing here needs, and it segments differently.
`bench/04/` was not modified.

The pipeline: read each listening WAV with stdlib `wave`, resample to 16 kHz in
process (band-limited FFT with numpy; a stdlib windowed-sinc fallback if numpy
is absent), one `transcribe` per item, write `hyps.tsv`, write a Part A-format
reference (`id`, `reference`, `duration_s`) out of the manifest's `text_plain`,
and score with **`bench/04/wer.py`** unchanged — so a task 05 WER and a task 04
WER are the same measurement. Outputs under `--out`: `hyps.tsv`, `ref.tsv`,
`per_utt.csv`, `tags_spoken.csv`, `summary.json` (corpus WER plus the
neutral/emotive split).

**Tags spoken aloud**: every tag name in the item is expanded to its words
(`super happy` → `super`, `happy`) plus obvious spoken variants
(`laughing`/`laugh`/`laughs`, `sighs`/`sigh`/`sighing`,
`whisper`/`whispers`/`whispering`), and the item is flagged when such a word is
in the hypothesis and not in `text_plain`. Checked both ways
(`bench/05/logs/tags-spoken-check.txt`, which re-runs the check with no GPU and
no ASR): fed the clean `text_plain` of all 40 items as hypotheses, **zero items
flagged**; fed hypotheses with the tags voiced, items 28, 30 and 40 flagged on
the right words (`super`, `happy`, `laughing`; `sighs`, `sad`; `whisper`), and
over all forty every one of the 15 emotive items flags and no neutral one does. The flag is a
superset of real leakage — an engine that mangles a word into "happy" is
flagged too — so it points at an item to listen to, and `tags_spoken.csv`
shows both strings.

**Self-test** (`python3 bench/05/intelligibility.py --self-test`, log
`bench/05/logs/intelligibility-selftest.log`, outputs
`bench/05/runs/intelligibility-selftest/`): three LibriSpeech WAVs against
their own references, **WER 1.52 %** (66 reference words, 1 substitution —
"tail" heard as "tale"). Task 04 measured this role at about 2 % on the full
corpus, so the instrument is where it should be. A second smoke test wrote
three of those clips out at **24 kHz** and ran them through the same path: the
transcripts are identical to the 16 kHz ones, so the resample does not cost
words.

### A.5.1 What Part A does not settle

- ~~The fidelity column is against the LibriSpeech stand-in. It is rerun
  against `ref-ryan.wav` when that arrives; both columns are kept.~~
  **Superseded**: Ryan's clip arrived at 18:00, before any engine pass, and
  every engine cloned it. `ref/voice.wav` is the reference for every fidelity
  number in Part C; Kokoro is the one engine that also carries the LibriSpeech
  column, because it cannot clone either voice
  (`runs/kokoro/fidelity.summary.json` is the LibriSpeech one,
  `fidelity-voice.summary.json` the `voice.wav` one).
- Whether an engine honours a bracketed cue, maps it, or ignores it is the
  engine adapter's finding, recorded in `bench/05/listen/INDEX.md`.
- No listening folder exists yet, so `fidelity.py` and `intelligibility.py`
  have been exercised on the reference clips and on LibriSpeech, not on
  synthesised speech.

## Part B: streaming harness

Written 2026-09-05 17:30–17:55 UTC. Standard library only, system `python3`
3.12.3; nothing was installed, no engine is needed to run or validate it, and
neither Tier A nor Tier B was touched. How to reproduce every command below:
`bench/05/README.md`.

### What was written

| file | what it is |
|---|---|
| `bench/05/tts_feed.py` | the harness: reads the Part A text manifest, splits each reply into sentences, feeds them to one engine adapter on a simulated 9 tok/s decode schedule, records every audio chunk with monotonic timestamps, writes `items.jsonl`, `summary.json`, `summary.txt` and the assembled listening WAVs. |
| `bench/05/adapters/base.py` | the adapter contract, executable: `Adapter` (`load`, `open`, `feed_text`, `events`, `close`, `shutdown`, plus `map_text` and `tag_map`), `BatchAdapter` for engines that return one WAV per sentence, `strip_tags()` and `pcm_from_wav_bytes()`. |
| `bench/05/adapters/mock.py` | the no-engine adapter behind `--dry-run`: emits a sine tone on a schedule of fake delays proportional to the word count, so every number the harness reports is known in advance. Has a `batch=1` mode that exercises `BatchAdapter`. |
| `bench/05/adapters/__init__.py` | the alias table and the expected module names — `mock`, `kokoro`, `fish_omni`, and `<candidate1>` / `<candidate2>` for the scoping to fill in. No engine import lives here. |
| `bench/05/adapters/README-adapters.md` | the prose contract for the engine agents: the methods, the event shape, the rules (lazy import, non-blocking `feed_text`/`events`, stamp `wall_s` yourself, raise on failure), **the tag-mapping duty**, the no-ffmpeg/resample-in-process note, the batch path, and what to check in `summary.json` before believing a number. |
| `bench/05/gpu_sample.sh` | task 02's 1 Hz sampler, **byte-identical** — `diff bench/02/gpu_sample.sh bench/05/gpu_sample.sh` is empty, SHA-256 `1759256010bc105539332e4c8974496389f5173cf1f79fbc2afb7cc9ce226447` on both (and on `bench/04/gpu_sample.sh`). |
| `bench/05/run_pass.sh` | one pass end to end: `free -h` before, sampler on, `tts_feed.py`, sampler off, `free -h` after, `fidelity.py`, `intelligibility.py`, `pass-summary.txt`. |
| `bench/05/README.md` | harness and `run_pass.sh` usage, the metric definitions, the adapter contract in brief, and the empty per-engine sections Part C fills in. |

Options: `--engine NAME`, `--manifest TSV`, `--limit N`, `--limit-ids FILE`,
`--out DIR`, `--listen-dir DIR`, `--metrics-only PATH`, `--no-wav`,
`--tok-per-s 9`, `--words-per-token 0.75`, `--pace-count plain|tagged`,
`--no-pace`, `--prebuffer-ms 100`, `--underrun-eps 0`, `--gap 0.5`,
`--poll-ms 5`, `--done-timeout 60`, `--adapter-opt K=V` (repeatable),
`--note TEXT`, `--dry-run`, `--quiet`.

The engine client is imported **lazily, inside the adapter**, so a missing or
broken engine breaks exactly one `--engine` and never `--dry-run`. Task 04
Part A's finding that neither ffmpeg, sox nor a working `torchaudio` exists on
this box is designed around rather than worked around: the harness writes WAV
with the stdlib `wave` module, **never resamples**, and an adapter that needs a
different rate resamples in process.

### How the text is fed

`text_tagged` is split into sentences **once, before any adapter sees it**, and
the split is bracket-aware: nothing inside `[...]`, `(...)`, `{...}` or `<...>`
ends a sentence, so Part A's `[happy]`, `[very sad]`, `[long pause]` cues never
split a sentence and never become one of their own. A piece with no words of
its own (a lone tag) is merged into the next sentence.

Then, per the brief:

- **sentence 1 is sent immediately**, at t = 0. It is the first sentence the
  gateway has complete, and the clock starts when it is sent.
- **sentence k is sent at the time its last token would have been decoded**:
  `t_k = (words of sentences 2..k) / 0.75 words-per-token / 9 tokens-per-second`
  seconds after t = 0. A 30-word second sentence is therefore sent 4.44 s after
  the first. `--tok-per-s` and `--words-per-token` move the simulated decoder;
  the defaults are the brief's.
- **words are counted on the tag-stripped sentence** (`--pace-count tagged`
  counts the tags too), so the schedule does not depend on how heavily an item
  is tagged.
- **every engine is paced on the same schedule.** The split and the word counts
  come from the canonical tagged text; only afterwards does each sentence go
  through `adapter.map_text()`, which is where a non-tag engine strips or
  rewrites it. Two engines fed the same item are handed different strings at
  exactly the same wall times.

One clock throughout, `time.monotonic()`; every wall time in `items.jsonl` is
seconds since that item's first text send. Between sentences the harness drains
the adapter's events every 5 ms, so a chunk the adapter did not stamp itself is
stamped within 5 ms of arriving and is marked `"wall_stamped_by": "harness"`.
Every run reports its own scheduling error, `metrics.pacing.send_late_s_max`,
so a run where the harness itself was late says so instead of charging the
delay to the engine.

### The metric definitions

Verbatim from `docs/tasks/05-tts-bakeoff.md`, Part B:

> Derives time to first audio (p50, p95), real-time factor, underruns against
> a playback clock started at first chunk plus 100 ms, chunk granularity, and
> the assembled WAV that becomes the listening item.

As implemented:

- **time to first audio** — the first audio chunk's arrival minus the first
  text send. Measured against *text*, not against an engine call, so it is the
  number the brief's 250 ms line is about and it includes whatever the adapter
  spends in `open()`.
- **real-time factor** — total synthesis wall over total audio seconds, where
  the synthesis wall is the last audio arrival minus the first text send. It
  therefore *includes* the simulated decode wait, which is what the gateway
  lives with; `rtf_gen` is recorded beside it (last audio minus **first**
  audio, over the same audio seconds) as the engine-only reading. Both are in
  the summary; the table's RTF column is the first.
- **underruns** — against a playback clock started at the first chunk's arrival
  plus 100 ms (`--prebuffer-ms`). The player consumes the buffer in real time
  and **stalls** when it is empty, so the dry point is the wall time at which
  everything delivered so far has been played; a chunk that arrives after that
  is one underrun and the gap is the silence the speaker would have emitted.
  Modelling the stall is what stops one late chunk from being charged again to
  every chunk behind it.
  Each gap is also given a **cause**, and this is the part that is not in the
  brief and is needed anyway: **`engine`** if the engine still held text it had
  not finished rendering when the buffer ran dry, **`text_pace`** if the
  harness had simply not reached the next sentence's scheduled send. Both are
  real gaps in the speaker and both are counted; only `engine_gap_s` is a fact
  about the engine, and only that belongs in an engine's row. A short first
  sentence followed by a long one produces a `text_pace` gap on any engine,
  however fast — see the validation below, where the mock generating at 3.3×
  real time still shows two.
- **chunk granularity** — the median chunk duration in ms, `len(pcm) /
  (sample_rate * 2)` per chunk. For an engine that returns one WAV per sentence
  (`streaming = False`) this is the sentence length, and the summary prints
  `[one WAV per sentence]` beside it so the number is never read as a streaming
  granularity.
- **the listening WAV** — every chunk's PCM concatenated to
  `<listen-dir>/<NN>-<slug>.wav`, PCM16 mono at the rate the chunks declare
  (falling back to the adapter's `native_rate`). `NN` is the digits of the
  manifest id, so the names are identical across engines whatever `--limit`
  was, which is what makes the listening folders comparable item by item.
- p50 and p95 are **linear-interpolated percentiles**, the same `pct()` as
  `bench/03/loadgen.py` and `bench/04/stream_feed.py`, so task 05's percentiles
  are the same statistic as tasks 02, 03 and 04's.
- **Errors are recorded, never swallowed.** An adapter that raises has the
  exception written into that item's record with its stage, `close()` is
  called, and the run continues. An engine that never emits `done` hits
  `--done-timeout` and is counted in `counts.timed_out`, with whatever audio
  did arrive kept and measured.

`--metrics-only PATH` recomputes `summary.json` and `summary.txt` from an
existing `items.jsonl` with no engine loaded, so a metric definition can be
corrected after a pass without rerunning it.

### The per-item record

One JSONL line per item, schema `bench05-tts-item/1`: the manifest row (`id`,
`slug`, `nn`, `kind`, `tags`, `text_tagged`, `text_plain`, `words_manifest`),
`started_iso`, the `pace` block, `tag_mapping` (whatever the adapter's
`tag_map()` returned), `sentences[]` — each with the canonical `text`, the
`sent_text` the adapter was actually handed, `words`, `tokens`,
`scheduled_s`, `sent_wall_s`, `send_late_s`, `is_final` — then `chunks[]`,
each `{i, wall_s, audio_s, bytes, sample_rate, wall_stamped_by}` plus any key
the adapter added, and the derived `first_text_wall_s` (0.0),
`last_text_wall_s`, `first_audio_wall_s`, `last_audio_wall_s`, `done_wall_s`,
`audio_s`, `audio_bytes`, `ttfa_s`, `rtf`, `rtf_gen`, `synthesis_wall_s`,
`underruns` (with its per-gap `events[]` and their causes), `granularity_ms`,
`sample_rate`, `native_rate`, `listen_name`, `wav`, `wav_bytes`, `timed_out`,
`error`, `error_stage`. The chunk **bytes are not in the JSONL** — the record
carries the byte count and the derived duration, and the audio goes into the
WAV.

One item, from the validation run below, showing what the numbers are the
difference of:

```json
{"id": "st02", "n_chunks": 114, "sample_rate": 24000, "native_rate": 24000,
 "last_text_wall_s": 4.444621, "first_audio_wall_s": 0.250087,
 "last_audio_wall_s": 8.259441, "done_wall_s": 8.259441,
 "audio_s": 13.6, "audio_bytes": 652800,
 "ttfa_s": 0.250087, "rtf": 0.607312, "rtf_gen": 0.588923,
 "underruns": {"n": 1, "total_gap_s": 2.744714, "engine_n": 0,
   "engine_gap_s": 0.0, "text_pace_n": 1, "text_pace_gap_s": 2.744714,
   "playback_start_wall_s": 0.350087, "prebuffer_s": 0.1,
   "events": [{"chunk": 14, "gap_s": 2.744714, "at_wall_s": 1.950087,
               "cause": "text_pace"}]},
 "granularity_ms": {"n": 114, "p50": 120.0, "min": 40.0, "max": 120.0},
 "listen_name": "02-both-grippers-steady.wav", "wav_bytes": 652844}
```

and its first chunk:

```json
{"i": 0, "wall_s": 0.250087, "audio_s": 0.12, "bytes": 5760,
 "sample_rate": 24000, "wall_stamped_by": "adapter",
 "sentence_index": 0, "chunk_index": 0}
```

### Dry-run validation

No engine was involved in any of this. The manifest it ran against was five
synthetic items written with the stdlib under `bench/05/tmp-selftest/` — a
one-word acknowledgement, a two-sentence item whose **second sentence is
exactly 30 words** (the pacing check), a three-sentence explainer, and two
emotive items carrying `[tags]` and a `<break time="0.4s"/>` — with a Part
A-shaped header (`id`, `slug`, `kind`, `tags`, `text_tagged`, `text_plain`,
`words`). **The directory was deleted after the run**; it was a fixture, not a
result.

**1. The pacing.** The sentence schedule the harness computed and the wall
times it actually sent at, from `items.jsonl` (`(words, scheduled_s,
sent_wall_s)` per sentence):

```
st01  [(1, 0.0, 0.0)]
st02  [(4, 0.0, 0.0), (30, 4.444444, 4.444621)]
st03  [(7, 0.0, 0.0), (10, 1.481481, 1.481544), (9, 2.814815, 2.814878)]
st04  [(3, 0.0, 0.0), (8, 1.185185, 1.185472), (30, 5.629630, 5.630427)]
st05  [(8, 0.0, 0.0), (14, 2.074074, 2.074268)]
```

The **30-word second sentence of st02 was sent 4.4446 s after the first**:
30 words / 0.75 = 40 tokens, 40 / 9 tok/s = 4.4444 s, and the harness was
0.2 ms late. The largest scheduling error over the whole run was 0.8 ms
(st04's third sentence). st04 is the same 30-word sentence arriving third,
after 3 + 8 words of its own: 41 cumulative words → 5.6296 s, sent at 5.6304.

**2. The run, the metrics and the WAVs.**

```
$ python3 bench/05/tts_feed.py --dry-run --manifest bench/05/tmp-selftest/manifest.tsv \
      --limit 5 --out bench/05/tmp-selftest/run-dry
[2026-09-05T17:47:19+00:00] engine=mock adapter=adapters/mock.py streaming=True rate=24000 emotion=tags rows=5 pace=9 tok/s
    1/5 st01                 sent  1  chunks    4  audio   0.40s  ttfa 0.253s  rtf 0.908  under 0/0.00s
    2/5 st02                 sent  2  chunks  114  audio  13.60s  ttfa 0.250s  rtf 0.607  under 1/2.74s
    3/5 st03                 sent  3  chunks   88  audio  10.40s  ttfa 0.253s  rtf 0.405  under 0/0.00s
    4/5 st04                 sent  3  chunks  137  audio  16.40s  ttfa 0.251s  rtf 0.576  under 1/1.13s
    5/5 st05                 sent  2  chunks   74  audio   8.80s  ttfa 0.252s  rtf 0.453  under 0/0.00s
engine            mock (adapters/mock.py)
capability        streaming=True  native_rate=24000 Hz  emotion_control=tags  version=mock/1
items             5 (ok 5, error 0, no done 0, with audio 5, chunks 417)
audio             49.6 s synthesised, run wall 28.3 s, load 0.0 s
TTFA              p50 0.252s  p95 0.253s  (n=5, min 0.250s, max 0.253s)
RTF               p50 0.576  p95 0.847  (n=5)   generation-only p50 0.424
underruns         2 of 5 items, 2 events, 3.879 s total gap  (engine 0 items / 0 events / 0.000 s; text pace 2 / 2 / 3.879 s)
granularity       p50 120.0 ms  (min 120.0, max 120.0, n=5 items)
pacing            sentence send late p50 0.000s max 0.001s
listening set     5 WAV -> .../run-dry/listen
```

- **TTFA is the mock's configured delay.** `first_chunk_delay_s` is 0.25 s and
  the measured p50 is 0.252 s, so the harness's own overhead — the poll
  interval and the arithmetic — is 1 to 3 ms and nothing else.
- **Granularity is the mock's configured chunk**, 120 ms exactly, with a 40 ms
  tail chunk on st02 (`granularity_ms.min` 40.0) which the median correctly
  ignores.
- **The engine caused no underruns.** With `gen_rtf = 0.30` the mock generates
  at 3.3× real time and `engine_gap_s` is 0.000 s. The two gaps that *are*
  reported are both `text_pace`: st02's first sentence is four words, 1.6 s of
  audio, and the 30-word second sentence is not sent until 4.44 s, so the
  buffer — which started playing at 0.35 s — ran dry at 1.95 s and stayed dry
  for 2.74 s. That is a true gap in the speaker and a true fact about a
  9 tok/s decode; it is not a fact about the engine, and the summary keeps the
  two apart.
- **RTF p50 0.576 against `rtf_gen` p50 0.424** is the same distinction in the
  other column: the difference is the decode wait the paced feed builds in.

**3. The assembled WAVs are real files, read back with the stdlib `wave`
module**, names `NN-<slug>.wav`, and every duration equals the `audio_s` the
metrics reported:

```
01-acknowledged.wav              ch=1 sw=2 rate=24000 frames=  9600 dur= 0.400s bytes= 19244
02-both-grippers-steady.wav      ch=1 sw=2 rate=24000 frames=326400 dur=13.600s bytes=652844
03-three-sentence-explainer.wav  ch=1 sw=2 rate=24000 frames=249600 dur=10.400s bytes=499244
04-found-it-joy.wav              ch=1 sw=2 rate=24000 frames=393600 dur=16.400s bytes=787244
05-whisper-and-pause.wav         ch=1 sw=2 rate=24000 frames=211200 dur= 8.800s bytes=422444
```

`readframes()` returned the full frame count on all five: mono, 16-bit,
24 kHz, no truncation, playable.

**4. Underruns are detected when the engine is genuinely too slow.** The same
manifest with `--adapter-opt gen_rtf=1.5` — the mock spending 1.5 s of
synthesis per second of audio, i.e. slower than real time:

```
$ python3 bench/05/tts_feed.py --dry-run --manifest bench/05/tmp-selftest/manifest.tsv \
      --limit 3 --adapter-opt gen_rtf=1.5 --out bench/05/tmp-selftest/run-slow --no-wav
    1/3 st01                 sent  1  chunks    4  audio   0.40s  ttfa 0.253s  rtf 1.982  under 2/0.08s
    2/3 st02                 sent  2  chunks  114  audio  13.60s  ttfa 0.254s  rtf 1.656  under 112/8.69s
    3/3 st03                 sent  3  chunks   88  audio  10.40s  ttfa 0.254s  rtf 1.543  under 86/5.42s
TTFA              p50 0.254s  p95 0.254s  (n=3, min 0.253s, max 0.254s)
RTF               p50 1.656  p95 1.949  (n=3)   generation-only p50 1.519
underruns         3 of 3 items, 200 events, 14.182 s total gap  (engine 3 items / 174 events / 10.703 s; text pace 2 / 26 / 3.480 s)
```

All three items underrun, RTF crosses 1, and **10.703 s of the 14.182 s is
charged to the engine** while the same 3.48 s of decode-starvation as before
is charged to the text pace. TTFA is unchanged at 0.254 s, which is correct:
`first_chunk_delay_s` did not change, only the rate after it. A continuously
starved stream produces roughly one underrun event per chunk (112 events on
st02's 114 chunks), so the seconds of gap, not the event count, is the number
to read.

**5. The batch path, `--adapter-opt batch=1`** — `BatchAdapter`, one WAV per
sentence, synthesised on a worker thread so `feed_text()` still returns
immediately:

```
    1/3 st01                 sent  1  chunks    1  audio   0.40s  ttfa 0.373s  rtf 0.932
    2/3 st02                 sent  2  chunks    2  audio  13.60s  ttfa 0.741s  rtf 0.616
    3/3 st03                 sent  3  chunks    3  audio  10.40s  ttfa 1.108s  rtf 0.415
capability        streaming=False  native_rate=24000 Hz  emotion_control=tags
TTFA              p50 0.741s  p95 1.072s  (n=3, min 0.373s, max 1.108s)
granularity       p50 3600.0 ms  (min 400.0, max 6800.0, n=3 items)  [one WAV per sentence]
```

One chunk per sentence, TTFA rising with the length of the *first* sentence
because the whole sentence has to be synthesised before anything comes back,
and a granularity of seconds that the summary labels rather than passing off
as a streaming number. That is the shape a batch engine has, and it is a
result rather than a failure.

**6. The error path, the missing-`done` path and the `native_rate` fallback**,
in one run (`--adapter-opt fail_on=st02 --adapter-opt no_done=1 --adapter-opt
drop_rate=1 --adapter-opt rate=22050 --done-timeout 1.0`):

```
    1/3 st01                 sent  1  chunks    4  audio   0.40s  ttfa 0.255s  rtf 0.899  under 0/0.00s  NO-DONE
    2/3 st02                 sent  2  chunks    0  audio   0.00s  ttfa -  rtf -  under 0/0.00s  ERROR RuntimeError: mock: fail_on matched id=st02
    3/3 st03                 sent  3  chunks   76  audio   8.96s  ttfa 0.250s  rtf 0.422  under 0/0.00s  NO-DONE
capability        streaming=True  native_rate=22050 Hz  emotion_control=tags
items             3 (ok 2, error 1, no done 2, with audio 2, chunks 80)
```

The exception is recorded with its stage, `close()` is called, the run
continues, and that item contributes no TTFA and no RTF rather than a zero.
The two `NO-DONE` items waited out the 1 s timeout and kept the audio that had
arrived. Chunks with no `sample_rate` were correctly measured and written at
the adapter's declared `native_rate` of 22050 Hz.

**7. `--metrics-only`** recomputed run 2's summary from its `items.jsonl`, with
no engine and no adapter loaded, to **identical numbers** — TTFA p50 0.252 s,
RTF p50 0.576, underruns 2 items / 2 events / 3.879 s total gap, granularity
p50 120.0 ms.

**8. `--dry-run` with no manifest at all** prints the mock adapter's usage —
its fake delays, its options, and the `--manifest` line to run next — and exits
**0**.

**9. The real Part A manifest parses and feeds.** `bench/05/text/manifest.tsv`,
40 rows, ids `01`–`40`: four rows fed to the mock (output kept outside the
repo, as it says nothing about an engine) gave TTFA p50 0.254 s, zero
underruns, and listening names `01-got-it-im-on.wav` …
`04-should-i-pick-the.wav` — the `NN-<slug>.wav` the brief asks for. The
emotive rows split as intended: `[very sad] I dropped it.` stays one sentence
with its tag, `[super happy] The whole loop ran clean, [laughing] which almost
never happens on a Friday.` stays one sentence with a mid-sentence tag, and in
both cases the pacing word counts are the tag-stripped ones (3 and 12 words).

**10. `run_pass.sh` end to end**, with the mock standing in for an engine:

```
$ MANIFEST=bench/05/tmp-selftest/manifest.tsv LISTEN_DIR=... \
      bash bench/05/run_pass.sh mock bench/05/tmp-selftest/run-pass --dry-run --limit 5 --gap 0.2
[17:42:30] manifest ...: 5 items; listening set -> ...
[17:42:30] starting gpu_sample.sh 3600s -> .../gpu.csv
[17:42:58] tts_feed exited rc=0
[17:42:58] sampler stopped, 29 samples
[17:42:58] fidelity rc=0 ... intelligibility rc=0
[17:42:58] pass-summary -> .../pass-summary.txt
```

`free -h` before and after, 29 samples of the 1 Hz sampler, the harness, both
instruments, and a `pass-summary.txt` carrying the metrics block, the listening
file list, the memory deltas and the sampler's power/utilisation summary. It
read `nvidia-smi` and `/proc` only and never touched Tier A or Tier B.

The instrument invocation was checked against Part A's scripts as they are
actually written. `run_pass.sh` reads each one's `--help` once and uses the
flag names it advertises, so a later change to `fidelity.py` or
`intelligibility.py` does not silently produce a column of nothing; the
commands it built were

```
python3 bench/05/fidelity.py --ref bench/05/ref/ref-librispeech-5105.wav \
    --items <listen dir> --out <out>/fidelity.csv --floor bench/05/ref/other-7021.wav
python3 bench/05/intelligibility.py --items <listen dir> \
    --manifest bench/05/text/manifest.tsv --out <out>/intelligibility
```

including picking up Part A's reference and floor clips by name on its own.
The models themselves were not run here — that is Part C's box time, on real
synthesised audio, not on five tone files. If either script is absent the pass
records that it was skipped, with the command to run by hand, and carries on.

### What the engine agents have to write

`bench/05/adapters/README-adapters.md` is the contract. In short: one module,
`adapters/<name>.py`, defining `build(**opts) -> Adapter` with `load()` (the
model load, timed once as `load_s`), `open(item)`, `feed_text(piece,
is_final)`, `events()`, `close()` and optionally `shutdown()`; class attributes
`name`, `streaming`, `native_rate`, `emotion_control` (one of `tags`,
`style_prompt`, `ref_per_emotion`, `parameter`, `none`) and `version`. Events
are `{"type": "audio", "pcm", "sample_rate", "wall_s"}` and `{"type": "done",
"wall_s"}`, with `wall_s` stamped with `time.monotonic()` in whatever thread
the engine calls back on, and a chunk's duration is `len(pcm) / (rate * 2)` —
a whole RIFF WAV must have its header stripped (`base.pcm_from_wav_bytes()`).
`feed_text()` and `events()` must return promptly or the harness's schedule,
not the engine's latency, is what the run measures. Engines that return one WAV
per sentence subclass `BatchAdapter` and implement `synth()`; engines that need
a different sample rate resample **in process**, because there is no ffmpeg and
no sox on this box. Engine clients are imported inside `load()`, never at
module import time.

The duty that is specific to this task is the **tag mapping**. Two hooks:
`map_text(text, item)` returns the form of one sentence this engine is handed —
identity for an engine that eats Part A's `[bracketed]` cues inline,
`strip_tags(text)` for one that does not — and `tag_map(tags)` returns what the
engine did with the item's tags, which is copied into every record as
`tag_mapping` and is what Part C's emotion-control column is built from. An
engine that silently drops a `[whisper]` and one that maps it to a style prompt
produce the same audio file and a different result, and only that hook tells
them apart.

Expected file names: `kokoro.py`, `fish_omni.py`, and the two the scoping
names, which also replace the `<candidate1>` / `<candidate2>` placeholders in
`adapters/__init__.py`.

## Part C: candidates

Four engines, four full 40-item paced passes, **one TTS engine resident at a
time**. Every pass was

```bash
REF=bench/05/ref/voice.wav FLOOR=bench/05/ref/other-7021.wav \
TOOL_PY=/home/ryan/venvs/nemo/bin/python PY=python3 \
    bash bench/05/run_pass.sh <engine> bench/05/runs/<engine>
```

— `free -h` before, `bench/05/gpu_sample.sh` at 1 Hz alongside, `tts_feed.py`
over all 40 manifest items on the simulated 9 tok/s schedule, `free -h` after,
then `fidelity.py` and `intelligibility.py`. Tier A (`:8000`, PID **4086353**,
`--gpu-memory-utilization 0.45`) and Tier B (`:8004`, PID **1176880**, 0.20)
were up and `/health` 200 before and after every pass and **were never
signalled**. Tier A is at 0.45 because the Fish build agent lowered it from 0.50
at 17:48:31 under the brief's authorised fallback, before any of this work; it
was left there.

The table is also at **`bench/05/runs/TABLE.md`**; the listening set Ryan ranks
is `bench/05/listen/<engine>/` — the four folders of forty files with identical
names that these passes wrote, plus `listen/qwen3_tts_fq/` added later the same
evening (see "Fifth engine" below), five in all — indexed by
`bench/05/listen/INDEX.md`.

### C.0 Two adapter bugs, found by the baseline's own pass

Both were in `bench/05/adapters/`, both would have invalidated **every** engine's
listening folder, and both were fixed before any number below was taken. The
diff is `bench/05/logs/partC/adapter-fixes.diff`. Nothing else in the repo was
modified: `tts_feed.py`, `adapters/base.py`, `adapters/kokoro.py`,
`bench/04/` and every `engines/*/serve.sh` except one line in
`engines/qwen3_tts/serve.sh` (§C.5) are untouched.

**Bug 1 — a socket read is not a sample boundary.** All three vLLM-Omni adapters
handed the harness the raw result of `resp.read1(65536)` on a
`response_format="pcm"` body. That body is one continuous PCM16 stream and
`read1()` splits a 2-byte sample across two reads whenever the TCP framing does
— measured on this server, one utterance's read sizes were

```
8186, 8198, 8186, 8198, 8186, 8198, 8186, 8198, 8186, 8198, 8186,
8198, 8185, 65536, 28679, 8186, 20486
            ^^^^          ^^^^^ odd
```

`tts_feed.py:497-499` treats each chunk as whole samples and, on an odd byte
count, **drops the trailing byte** (counting it in `odd_byte_chunks`). One
dropped byte shifts the rest of the utterance by one, and PCM16 read one byte
off alignment is full-scale noise.

The correlation in the first Fish pass is exact: **238 odd-byte chunks** across
the forty items, and exactly four items had none — 01, 14, 22, 36. Those four,
and only those four, came out at ordinary speech level with no clipping (−20.6,
−22.4, −26.0, −23.4 dBFS); the other 36 sat at rms p50 **−8.09 dBFS with peak
1.000 and clipping**. A per-100 ms level profile of items 02 and 05 shows
ordinary speech up to the first odd read and a flat −5 dBFS from there to the
end. Round-trip WER was **65.19 %**, 399 of the 457 errors deletions. Three
back-to-back raw-HTTP streaming requests to the same server, concatenated
*without* the per-chunk drop, came back at −21.3 / −25.1 / −22.9 dBFS with no
clipping — so the engine was never at fault.

The fix carries a trailing odd byte over to the next chunk, in
`fish_omni.py`, `cosyvoice.py` and `qwen3_tts.py`. **`tts_feed.py` was not
touched**: its odd-byte guard is correct for an adapter that emits self-contained
chunks, and the adapters were wrong to hand it half a sample.

**This settles a CosyVoice 3 build finding as a false alarm.**
`bench/05/engines/cosyvoice/BUILD.md` §7 reports the instruct path "rendering
about 12 dB hotter than the neutral path" and clipping in 5 of 6 emotive
renders, and recommends level-normalising the listening set. It was this bug.
`engines/cosyvoice/probe.py:64` appends `e["pcm"]` verbatim and does not go
through the drop, and **not one of the twelve probe WAVs in
`engines/cosyvoice/out/` clips** — emotive ones included. The emotive items are
longer, so they had more socket reads and more chances of an odd one, which is
why the effect appeared to track the instruct path. In the pass below CosyVoice 3
clips on **zero** of forty items and its neutral and emotive medians are 0.12 dB
apart.

**Bug 2 — one thread per sentence interleaves the audio.** With the odd-byte fix
in, the rerun came back clean (rms p50 −23.98 dBFS, zero clipping), clone
similarity up from 0.728 to 0.819 and WER down from 65.19 % to 26.53 % — with the
remaining errors concentrated in a pattern: **every item over 0.45 WER was a
two-sentence item**, and they carried *insertions*, which a recogniser does not
produce from noise. `fish_omni.py` and `cosyvoice.py` started a thread per
sentence, so with RTF > 1 sentence *k* was still streaming when sentence *k+1*
was sent and their chunks interleaved. Item 06's chunk order by sentence index:

```
(s0 x12) (s1 x8) (s0 x3) (s1 x4) (s0 x3) (s1 x3) (s0 x3) (s1 x3)
(s0 x3)  (s1 x3) (s0 x3) (s1 x3) (s0 x3) (s1 x5)
```

It also made `rtf` **too low** on those items (1.05–1.30 against 2.14), because
two sentences were being synthesised concurrently — which no gateway can do,
since audio has to be played in order. `qwen3_tts.py` was already built with one
queue and one worker and its docstring names this as the reason; the other two
now match. Verified on items 06, 08, 14 before the rerun: chunk order became
`(s0 x30)(s1 x29)` and `(s0 x27)(s1 x29)`, and 06 and 08 transcribe word-perfect.

The two discarded passes are kept with their evidence:
`bench/05/runs/fish_omni-oddbyte-invalid/WHY-INVALID.txt` and
`bench/05/runs/fish_omni-interleaved-invalid/WHY-INVALID.txt`. **Fish's WER went
65.19 % → 26.53 % → 0.71 % across the three passes with no change to the engine,
the server or the text.**

### C.1 The scoping

`bench/05/scoping.md`, written before any engine was served, 2026-09-05.
Every claim in it is labelled NET (read over the network), LOCAL (read off this
box's filesystem) or RRROBOT (read out of `/home/ryan/Repos/RRRobot`).

**Picked.** The floor and the baseline were named by the brief; the scoping
chose the two candidates.

| role | engine | why |
|---|---|---|
| floor | **Kokoro-82M** (ONNX / ORT CUDA EP) | brief's floor; already installed, ORT 1.29.0 CUDA EP proven on sm_121 in task 04 |
| baseline | **Fish s2-pro on vLLM-Omni** | `REWRITE-PLAN.md` 6.2 |
| PICK A | **CosyVoice 3** `FunAudioLLM/Fun-CosyVoice3-0.5B-2512` | best streaming pedigree in the field, shipped already-tuned async-chunk vLLM-Omni recipe (`codec_chunk_frames: 15`, finer than Fish's 25), zero-shot cloning, instruct-text emotion, **apache-2.0** |
| PICK B | **Qwen3-TTS** `Qwen/Qwen3-TTS-12Hz-1.7B-Base` | finest streaming granularity in the tree (`initial_codec_chunk_frames: 1`), an opt-in adaptive chunk ramp written for slower hardware, **apache-2.0**, 4.23 GiB, no extra install |

The decisive constraint the scoping found is that **vLLM-Omni 0.28.0 is a TTS
multi-tool**: it ships first-class `/v1/audio/speech` adapters and tuned
two-stage deploy YAMLs for 18 TTS models, so an engine already served by it
costs "download the weights" and near-zero adapter work, while an engine with
its own repo, venv, torch build and HTTP shim starts the 90-minute box at zero.
Both picks are therefore vLLM-Omni-native and share the Fish request shape.

**Passed over**, with the reason in one clause each (the full field is
`scoping.md` §3.2, 22 engines):

- **IndexTTS 2.5** — the emotion leader by a distance (four separate controls,
  including a *separate reference clip for the emotion*), but `async_chunk:
  false` / `codec_streaming: false` on this runtime: **it does not stream**,
  which is the brief's primary requirement.
- **MOSS-TTS-Realtime** — the closest miss: streams, clones without a
  transcript, apache-2.0, 4.7 GB, already on the runtime. Passed over **only**
  because its emotion control could not be verified inside the time box.
- **Higgs Audio v3** — the only emotion surface that beats IndexTTS 2, but a
  non-commercial licence, a 4B talker, and a contested streaming status (the
  shipped YAML and the upstream recipe disagree).
- **Higgs Audio v2** — its vLLM-Omni adapter *refuses* the `instructions` field
  outright; superseded upstream.
- **VibeVoice** — MIT, real `AudioStreamer`, clean deps, **no emotion control**.
- **Orpheus** — inline `<laugh>/<sigh>` tags map to Fish's 1:1, but it pins
  `vllm==0.7.3`, which has no aarch64 wheel.
- **Chatterbox-Flash** — MIT, block-diffusion streaming, the designated
  non-vLLM-Omni reserve; no documented emotion knob and its own venv + shim.
- **Chatterbox base/Turbo/Nano** — no upstream streaming at all (the
  `generate_stream` everyone cites is a community fork).
- **F5-TTS** — "streaming" generates the whole waveform then slices it.
- **XTTS-v2** — no emotion control, non-commercial CPML, `uv` refuses to
  resolve the maintained fork on aarch64.
- **Kyutai** — cloning is the part they deliberately withhold.
- **Zonos** — no streaming, stale, successor is x86_64-only.
- **GPT-SoVITS**, **Spark-TTS**, **VoxCPM2**, **Gepard**, **dots.tts**,
  **Dia/Dia2** — fail streaming and/or emotion on this runtime or on aarch64.
- **MegaTTS 3** — **disqualified**: its documented cloning workflow requires
  uploading Ryan's voice to ByteDance to get latents back.

#### Corrections the builds made to the scoping

1. **The fa3-fwd / sm_121 hazard — `scoping.md` §2.5, called "the single most
   load-bearing finding for the whole task" — did not fire.** CosyVoice 3 was
   booted deliberately with `DIFFUSION_ATTENTION_BACKEND` unset and stage 1
   logged, verbatim: `Defaulting to diffusion attention backend CUDNN_ATTN
   (Blackwell sm_121, cuDNN 92000)` / `Resolved diffusion attention backend
   'CUDNN_ATTN' for role='self' via platform default`, then synthesised
   correctly. There is a **platform-default selector ahead of** the
   `fa.py` FA4→FA3 fallback the note read. The `fa3_fwd` wheel is installed, is
   Hopper-only (`cuobjdump`: sm_80 + sm_90a SASS, no PTX) and is never called.
2. **CosyVoice 3's emotion does not go in `instructions`.** `scoping.md` §6
   said it did. `_build_cosyvoice3_prompt()` reads `request.input` and
   `request.ref_text` only; `request.instructions` is never looked at on this
   path, so sending it is silently a no-op. The working mechanism is instruct
   text in `ref_text`, terminated by `<|endofprompt|>`.
3. **`[sigh]` is a native CosyVoice 3 marker**, so `sighs` need not be mapped to
   `[breath]`. `scoping.md` §9 open question 9 is closed by reading
   `cosyvoice3/tokenizer.py:53-100`.
4. **`s3tokenizer` is a required, undeclared dependency** of the CosyVoice 3
   path — there is no `[cosyvoice3]` extra on the wheel, so the engine cannot
   boot out of a fresh venv.
5. **The Fish path needs `fish_speech` + `descript-audio-codec`**, which
   `vllm-omni` also does not declare, and installing them normally downgrades
   `protobuf` out from under vLLM.
6. **Qwen3-TTS's codec is 12.5 Hz, not 12 Hz** — 24000/1920 — so the shipped
   `initial_codec_chunk_frames: 1` is **80.0 ms**, not the ≈83 ms the scoping
   estimated, and steady-state `codec_chunk_frames: 25` is 2.000 s.
7. **vLLM-Omni needs its own venv, but not for a vLLM version clash** — it
   declares no `vllm` dependency at all. The blocker is `transformers<5.15`
   against Tier A's 5.16.1.
8. **The RRRobot Fish KV pin does not apply here.** vLLM-Omni's profiler prints
   `Available KV cache memory: … (process-scoped)` on this box, i.e. the
   per-process measurement, not the device-scoped fallback that made the
   workstation's footprint a function of boot order. `--kv-cache-memory-bytes`
   was not used by any engine.

### C.2 Build results

All four engines **built and served**. Nothing needed `sudo`, nothing was
installed into the system Python or into Tier A's venv, and no engine was built
from source: every wheel in the task resolved to an aarch64 binary or a
pure-Python one. The **fifth engine's** build row — source, version, image
digest, model repo and revision, MIT licence, build time and its one verbatim
start failure — is in § "Fifth engine: faster-qwen3-tts" below and in
`bench/05/engines/qwen3_tts_fq/BUILD.md`; it is kept out of this table because
nothing in C.0–C.7 was re-measured for it.

| | Kokoro (floor) | Fish s2-pro (baseline) | CosyVoice 3 (PICK A) | Qwen3-TTS (PICK B) |
|---|---|---|---|---|
| source | `kokoro-onnx` 0.6.1 on `onnxruntime-gpu` 1.29.0, CUDA EP | vLLM-Omni 0.28.0 + vLLM 0.28.0, torch 2.13.0+cu130 | same | same |
| venv | `/home/ryan/venvs/kokoro` (pre-existing) | `/home/ryan/venvs/vllm-omni` | `/home/ryan/venvs/cosyvoice` | `/home/ryan/venvs/qwen3-tts` |
| model repo | `onnx-community/Kokoro-82M-v1.0-ONNX` | `fishaudio/s2-pro` | `FunAudioLLM/Fun-CosyVoice3-0.5B-2512` | `Qwen/Qwen3-TTS-12Hz-1.7B-Base` (+ `Qwen/Qwen3-TTS-Tokenizer-12Hz`) |
| revision | `1939ad2a8e416c0acfeecc08a694d14ef25f2231` | `1de9996b6be38b745688de084d87a5633f714e4e` | `29e01c4e8d000f4bcd70751be16fa94bf3d85a18` | `fd4b254389122332181a7c3db7f27e918eec64e3` (+ `7dd38ad4e9bad454aae9cd937d0cd577604fe229`) |
| licence | **Apache-2.0** | **Fish Audio Research License — non-commercial**; commercial needs `business@fish.audio`, and its "Commercial Purpose" explicitly covers internal business operations | **apache-2.0** (HF card metadata only — the repo ships **no LICENSE file**) | **apache-2.0** |
| quantisation | **none — fp32** ONNX (`onnx/model.onnx`, 325.5 MB) | **none — bf16** | **none** (`.pt` fp32/bf16 checkpoints) | **none — bf16** |
| download | 58 files, 339 MB, 1 m 07 s | 11.01 GB, 1 m 23 s | 9.75 GB (9.08 GiB), 2 m 03 s | 4.23 GiB + 651 MiB, 79 s |
| install | 0.83 s (`uv` cache warm) | 3.8 s + 2.0 s, then the `--no-deps` codec work below | 23 s + 1 s for `s3tokenizer` | **1.3 s for 239 packages** (fully warm cache) |
| build time, total | **19 m 47 s** including its full pass | ~40 min over six serve attempts | ~25 min of the 90-minute box | ~16 min (serve deferred on memory) |
| pass / fail | **pass** | **pass**, on the sixth serve attempt | **pass**, on the second boot | **pass**, but only in this pass agent's session — the build agent's own `serve` was deferred |

**The build failures, verbatim.** Each is a result, not a gap.

1. **Kokoro, cuDNN `dlopen`** — `engines/kokoro/smoke-01-cuda.txt`:
   ```
   [ONNXRuntimeError] : 9 : NOT_IMPLEMENTED : cuDNN is unavailable or disabled for
   CUDA Execution Provider: dlopen failed for libcudnn.so: libcudnn.so: cannot open
   shared object file: No such file or directory
   ```
   fixed by
   installing `onnxruntime-gpu[cuda,cudnn]` in place of the CPU wheel that
   `kokoro-onnx` pins.
2. **Fish serve attempt 1** — `logs/fish-omni-gmu0.15-attempt1-nofishspeech.log`:
   ```
   File ".../vllm_omni/model_executor/models/fish_speech/dac_utils.py", line 22, in build_dac_codec
     from fish_speech.models.dac.modded_dac import (
   ModuleNotFoundError: No module named 'fish_speech'
   ...
   RuntimeError: Orchestrator initialization failed: Engine core initialization failed.
   ```
3. **Fish serve attempt 2**, 0.10 GiB short of KV —
   ```
   Available KV cache memory: 2.15 GiB (process-scoped)
   ValueError: To serve at least one request with the model's max seq len (16384),
     (2.25 GiB KV cache is needed, which is larger than the available KV cache
     memory (2.15 GiB). ...
   ```
4. **Fish serve attempts 3, 4, 5** — stage 1's CUDA context, the task 04 finding
   one context further along:
   ```
   File ".../vllm/utils/mem_utils.py", line 147, in measure
     self.free_memory, self.total_memory = torch.accelerator.get_memory_info(device)
   torch.AcceleratorError: CUDA error: out of memory
   Search for `cudaErrorMemoryAllocation' ...
   ```
   with `MemFree` **8.46 GiB** (attempt 4) and **3.2–4.5 GiB** (attempt 5) at the
   fork, against `MemAvailable` 19.85 and 6.5–8.9 GiB. It started at **MemFree
   18.0 GiB**. **CUDA's free figure on GB10 follows `MemFree`, and reclaimable
   page cache is not available to a new context.**
5. **CosyVoice boot 1** —
   ```
   File ".../vllm_omni/model_executor/models/cosyvoice3/cosyvoice3.py", line 210, in _ensure_s3_model
     raise ImportError(
   ImportError: CosyVoice3 speech-token extraction requires the 's3tokenizer' package; install it with `pip install s3tokenizer`.
   ```
6. **Qwen3-TTS, the build agent's memory gate** — not an engine failure:
   > serve deferred: CosyVoice 3 (:8011) holds memory, MemFree 22 834 148 kB
   > (21.8 GiB) against the 24.3 GiB that `GPU_MEM_UTIL=0.10` on two stages asks
   > for.

   Rechecked at 18:06:46 with Fish up and CosyVoice reloading, `MemFree` had
   fallen to **4.9 GiB**. Nothing was killed. This pass agent served it later,
   with the box to itself.

### C.3 The measurement table

Also at **`bench/05/runs/TABLE.md`**.


| | **Kokoro** (floor) | **Fish s2-pro** (baseline) | **CosyVoice 3** (PICK A) | **Qwen3-TTS** (PICK B) |
|---|---|---|---|---|
| **emotion control** | **none** — tags stripped, nothing substituted | **tags** — free-form inline `[...]` in `input`, passed through verbatim | **style_prompt** — instruct text in `ref_text` before `<\|endofprompt\|>`, **plus** native inline markers `[laughter]` / `[sigh]` | **style_prompt** — natural-language string on `instructions` → the model's `instruct`; tags stripped from the text |
| **pause handling** | none — `[long pause]` produced no pause (0.31 s max internal silence vs a 0.31 s median) | **engine-rendered** — 0.74 s / 0.58 s on items 29 / 38 vs a 0.34 s median | adapter-side 350 ms silence (engine never sees the tag) → 1.56 s / 1.56 s vs a 0.92 s median | adapter-side 700 ms silence → 1.74 s / 1.38 s vs a 0.50 s median |
| **languages** | **9 by voice prefix**, 55 voices: `a` en-US (21), `b` en-GB (8), `z` zh (8), `j` ja (5), `h` hi (4), `e` es (3), `p` pt-BR (3), `i` it (2), `f` fr-FR (1) — `engines/kokoro/BUILD.md` | **79 declared** in the model card — `engines/fish_omni/BUILD.md` §3 | **not recorded in this task.** The model is multilingual, but no file under `bench/05/` states a count and none is asserted here. Open. | **not recorded as a count.** `language: "English"` is sent explicitly on every request and the server accepted it (the adapter's fallback to `"Auto"` never fired) |
| **TTFA p50 / p95** | **0.085 s / 0.162 s** *(not comparable — see note)* | 0.496 s / 0.510 s | 0.752 s / 0.770 s | **0.190 s / 0.197 s** |
| **RTF p50** (brief's definition: last audio − first **text**, over audio seconds) | **0.030** | **2.142** | 0.461 | 0.456 |
| **RTF p50, generation-only** (`rtf_gen`: last audio − first **audio**) | 0.000 | **2.020** | 0.356 | 0.413 |
| **underruns, engine-charged** (items / events / gap) | **0 / 0 / 0.000 s** | **40 / 331 / 229.23 s** | **1 / 1 / 0.369 s** | 31 / 31 / 18.82 s |
| *(text-pace gap, not the engine's)* | 5 / 5 / 2.57 s | 12 / 47 / 15.66 s | 0 / 0 / 0.000 s | 14 / 16 / 7.44 s |
| **chunk granularity p50** | 3040 ms **[one WAV per sentence]** | **92.9 ms** (min 92.8, max 92.9) | 684 ms (min 184, max 827) | 317 ms (min 170.5, max 464) |
| **clone similarity p50** (vs `ref/voice.wav`) | +0.391 *(no cloning; see note)* | **0.827** | **0.893** | 0.855 |
| — floor, a different speaker | +0.118 | +0.118 | +0.118 | +0.118 |
| — Kokoro's original LibriSpeech-ref column | **−0.098** (floor +0.142) | — | — | — |
| **round-trip WER** (neutral / emotive) | **0.43 %** (0.61 / 0.00) | **0.71 %** (1.01 / **0.00**) | 1.57 % (1.82 / 0.97) | 0.86 % (0.81 / 0.97) |
| **tags spoken aloud** | **0 of 40** | **0 of 40** | **0 of 40** | **0 of 40** |
| **level, rms p50** (not normalised) | −22.30 dBFS | −24.00 dBFS | −22.16 dBFS | −24.77 dBFS |
| **items clipping** | **0** (3 items carry 1–2 full-scale samples each, 4 in all) | **0** | **0** | **0** |
| **dynamic range, neutral → emotive median** | −22.40 → −22.28 dBFS (**0.12 dB**) | −24.09 → −22.67 dBFS, whisper −25.75, thoughtful −28.80 (**8.1 dB spread**) | −22.23 → −22.11 dBFS (**0.12 dB**) | −24.42 → −24.94 dBFS; whisper −23.46, i.e. **louder** than neutral |
| **GPU memory** — `nvidia-smi` aggregate is **`Not Supported`** on GB10, so these are per-process | ~3.0 GiB process footprint (ORT CUDA arena included); no vLLM stages | **15.57 GiB** = stage0 14 360 MiB + stage1 1 583 MiB (API server holds none) | **12.00 GiB** = api 1 424 + stage0 8 518 + stage1 2 345 MiB | **15.32 GiB** = stage0 12 834 + stage1 2 853 MiB (API server holds none) |
| **peak RSS** (`VmHWM`) | 1.57 GiB (one process) | 1.72 / 8.55 / 5.38 GiB (api / stage0 / stage1) | 4.23 / 4.41 / 4.41 GiB | 1.07 / 5.81 / 2.58 GiB |
| **`free -h` MemFree released on stop** | n/a (in-process) | 21.0 → 40.9 GiB (**+19.9**) | 17.2 → 36.8 GiB (**+19.6**) | 25.7 → 45.3 GiB (**+19.6**) |
| **load / ready time** | **0.55 s** graph load; adapter `load_s` **1.0 s** | **136 s** to `/health` — the build agent's figure at `gmu 0.145 / ctx 4096`; **this pass did not restart Fish**, it used the server that was already up (PID 4145281). Adapter `load_s` **3.5 s** | **67 s** to `/health` warm (3 m 40 s cold); adapter `load_s` 5.4 s | **93 s** to `/health` warm (209 s on the first successful boot); adapter `load_s` 1.4 s |
| **Ryan's ranking** (`listen/RANKING.md`, verbatim) | **3** — "Overall excellent, less emotive, does not have the cloning." | **1** — "Highest quality, most consistent." | **4** — "Acceptable quality, samples have some noticeable low fidelity and noise at times." | **2** — "Excellent quality, voice characteristics inconsistent from generation to generation." |

#### The extra Qwen3-TTS row: `codec_chunk_adaptive`

One additional pass, same server restarted with `ADAPTIVE=1`, recorded in
`runs/qwen3_tts-adaptive/`. **Numbers only — no listening folder was written**
(`--no-wav`), to keep the repo small; the folder Ryan ranks is
`listen/qwen3_tts/`, from the shipped-chunking pass.

| | Qwen3-TTS, shipped chunking | Qwen3-TTS, `ADAPTIVE=1` |
|---|---|---|
| deploy config | `initial_codec_chunk_frames: 1` (**80.0 ms**), then `codec_chunk_frames: 25` (**2.000 s**) | `codec_chunk_adaptive: true`, `codec_chunk_min_frames: 2` |
| TTFA p50 / p95 | **0.190 s / 0.197 s** | 0.240 s / 0.261 s |
| RTF p50 / generation-only | 0.456 / 0.413 | 0.470 / 0.410 |
| underruns, engine-charged | **31 items / 31 events / 18.82 s** | **2 items / 2 events / 0.199 s** |
| chunk granularity p50 | 317 ms (min 170.5, max 464) | **170.5 ms, flat** (min = max = p50) |
| chunks over the 40 items | 421 | 636 |
| items / errors | 40 / 0 | 40 / 0 |

**The adaptive ramp costs 50 ms of first audio and removes 99 % of the
engine-caused gap** (18.82 s → 0.199 s; 94 % of the events, 31 → 2). It is what the shipped YAML's own comment says it is for:
"chunk 1+ sizes from live buffer-depth feedback … self-tunes across hardware and
load conditions." The shipped 1 → 25 cliff is real on this box.

### C.4 Notes the table's numbers need

**Kokoro's TTFA is a different shape and must not be read across the row.**
Kokoro is non-autoregressive and returns one WAV per sentence, so its 0.085 s is
"the whole first sentence was synthesised in 85 ms", not "audio started
flowing after 85 ms". Its granularity column says the same thing: 3040 ms is a
sentence, not a chunk. The three cloning engines' TTFA numbers are the time to
the *first fragment* of audio and are comparable with each other.

**Kokoro's clone-similarity number is not a clone.** Kokoro cannot clone;
`af_heart` is a fixed voice. +0.391 against Ryan's clip and −0.098 against the
LibriSpeech reader are both "a different speaker"; the pair is kept only to show
that a cosine above the floor is not by itself evidence of cloning. The floor
itself moved between the two references (+0.142 vs +0.118) because the floor is
that reference's similarity to a third speaker.

**RTF > 1 is a real fact about Fish on this box, and it is not contention.**
The pass ran with Tier A and Tier B up and nothing else on the box; `rtf_gen`
p50 2.020 means the engine spends about two seconds of wall per second of audio
it produces, and that is why every one of its forty items underran. The
229 s of engine-charged gap is the direct consequence. The build agent measured
2.3–3.3 with four engines resident and could not separate engine from
contention; this pass can — **2.14 is the quiet-box number**.

**The underrun column is not a listening defect.** It is a delivery measurement
against a playback clock started at first chunk + 100 ms. The assembled WAVs in
`listen/<engine>/` contain every sample the engine produced, in order; a gap
means the speaker would have had to wait, not that the audio is damaged.

**Two adapter bugs were found and fixed during the Fish pass, and both would
have invalidated every engine's listening folder.** They are documented in
`bench/05/logs/partC/adapter-fixes.diff`,
`runs/fish_omni-oddbyte-invalid/WHY-INVALID.txt` and
`runs/fish_omni-interleaved-invalid/WHY-INVALID.txt`. All the numbers in this
table were taken after both fixes.

**Box state per pass.** `logs/partC/box-*.txt` and each run's
`free-before.txt` / `free-after.txt`.

| pass | servers up beside it | `MemFree` before | swap free before |
|---|---|---|---|
| `kokoro` (2026-09-05 17:44, another agent) | Tier A 0.50, Tier B, **plus three other agents building** | ~6.1 GiB | 4.8 GiB |
| `fish_omni` (18:43) | Tier A 0.45, Tier B, Fish on :8010 | **20.6 GiB** | 1.3 GiB |
| `cosyvoice` (18:54) | Tier A 0.45, Tier B, CosyVoice on :8011 | **17.9 GiB** | 4.1 GiB |
| `qwen3_tts` (19:07) | Tier A 0.45, Tier B, Qwen3-TTS on :8012 | **27.1 GiB** | 0.9 GiB |
| `qwen3_tts-adaptive` (19:13) | Tier A 0.45, Tier B, Qwen3-TTS on :8012 | **25.7 GiB** | 0.8 GiB |

Only Kokoro's pass was taken on a busy box, and it is the one engine whose
numbers are least sensitive to it (no server, 50 s of wall, RTF 0.03). The three
cloning engines each had the box to themselves apart from the two tiers.
**Tier A was at 0.45 for all four passes** — it was lowered from 0.50 by the
Fish build agent at 17:48:31 under the brief's authorised fallback, before any
of this, and was left there.


### C.5 The three serves this pass ran

Each engine was served, measured, and stopped by PID before the next was
started. `bench/05/logs/partC/` holds `free -h`, `MemFree`, `MemAvailable`,
swap and every `/health` probe around each one.

**Fish s2-pro (`:8010`).** Not started by this pass — the build agent's server
(PID **4145281**, `GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096`) was already up and
`/health` 200 at 18:21:07, so its 136 s ready time is the build agent's figure.
Stopped with `kill 4145281` at 18:52:10 after the pass; all three processes
(api 4145281, stage0 4146708, stage1 4153327) were gone within 20 s and
`MemFree` went **20.9 → 40.9 GiB**, swap free 1.3 → 4.1 GiB.

**CosyVoice 3 (`:8011`).**

```
DETACH=1 bash bench/05/engines/cosyvoice/serve.sh
# GPU_MEM_UTIL=0.10 (stage0 0.0667 + stage1 0.0333), max_num_seqs 4,
# codec_chunk_frames 15, DIFFUSION_ATTENTION_BACKEND=TORCH_SDPA (the default)
```

Launched 18:52:52 with `MemFree` 40.9 GiB, `/health` 200 at 18:53:59 — **ready
in 67 s**, against the build agent's 3 m 40 s cold; the `torch.compile` cache and
the page cache were warm. Stage 1 logged the same line as at build time:
`Defaulting to diffusion attention backend CUDNN_ATTN (Blackwell sm_121, cuDNN
92000)` / `Resolved diffusion attention backend 'CUDNN_ATTN' … via platform
default` — i.e. **setting `TORCH_SDPA` changes nothing for this pipeline**, as
the build found. `Available KV cache memory: 5.8 GiB (process-scoped)`,
`GPU KV cache size: 506,960 tokens`. Per-process GPU: api 1 424 + stage0 8 518 +
stage1 2 345 = **12 287 MiB (12.00 GiB)**. Stopped 18:57:49; `MemFree`
**17.2 → 36.8 GiB**.

**Qwen3-TTS (`:8012`) — and the FA3 question the brief asked.** Three boots.

*Boot 1, `FA3=1` (no `DIFFUSION_ATTENTION_BACKEND` at all), 18:58:12, MemFree
36.8 GiB: **died after 74 s**, and **not on `fa3-fwd`.* A `grep -ic` for
`fa3|no kernel image|CUDNN_ATTN|diffusion attention` over the whole boot log
returns **0**. Verbatim root cause
(`bench/05/logs/partC/qwen3-fa3-boot1-verbatim.txt`, full log
`bench/05/logs/qwen3-fa3-boot1.log`):

```
File ".../flashinfer/sampling.py", line 1974, in top_k_mask_logits
  return get_sampling_module().top_k_mask_logits(
File ".../flashinfer/jit/core.py", line 320, in build_and_load
  self.build()
File ".../flashinfer/jit/core.py", line 427, in build
  run_ninja(self.build_dir, self.ninja_path, verbose)
File ".../flashinfer/jit/cpp_ext.py", line 3.., in run_ninja
  subprocess.run(
...
FileNotFoundError: [Errno 2] No such file or directory: 'ninja'
```

which the orchestrator turned into `RuntimeError: Orchestrator initialization
failed: Engine core initialization failed.` FlashInfer JIT-compiles its sampling
kernels at the first profile run and shells out to `ninja` **by bare name**;
`ninja` is in the venv (`/home/ryan/venvs/qwen3-tts/bin/ninja`) but not on
`PATH`. `engines/qwen3_tts/serve.sh` does not export it;
`engines/cosyvoice/serve.sh` does, citing this exact failure from task 01
(`bench/01/vllm/ladder.md` step 1 attempt 3). Not a memory failure either —
MemFree was 36.8 GiB against the 24.3 GiB the two stages asked for.

*Boot 2, same `FA3=1`, with `PATH=/home/ryan/venvs/qwen3-tts/bin:/usr/local/cuda/bin:$PATH`
set at the invocation (no file changed), 19:00:16, MemFree 32.7 GiB: **it
served**, `/health` 200 at 19:03:45, **ready in 209 s**.*

> **`scoping.md` §9 open question 1, for this model: answered, and the answer is
> yes.** Stock vLLM-Omni 0.28.0 boots and serves Qwen3-TTS on sm_121 with
> `DIFFUSION_ATTENTION_BACKEND` **unset**. The only attention lines in the entire
> boot log are stage 0's, verbatim:
> `[cuda.py:486] Using FLASH_ATTN attention backend out of potential backends:
> ['FLASH_ATTN', 'FLASHINFER', 'TRITON_ATTN', 'FLEX_ATTENTION']` and
> `[flash_attn.py:866] Using FlashAttention version 2`.
> **There is no diffusion attention path in this model at all** — no
> `CUDNN_ATTN` line, no `fa3` string, no "no kernel image" — which is what
> `engines/qwen3_tts/BUILD.md` §3a predicted from reading the wheel (the only
> `vllm_omni.diffusion` import under `qwen3_tts/` is in `tokenizer_25hz`, and the
> 12 Hz model uses `tokenizer_12hz`). The prediction is now a result.
> Taken with CosyVoice 3's `CUDNN_ATTN` result, the scoping's "single most
> load-bearing finding" — the fa3-fwd/sm_121 hazard — **did not fire on either
> pick, for two different reasons**: CosyVoice 3 has a DiT and a platform-default
> selector sends it to cuDNN attention; Qwen3-TTS has no DiT to send.

*Boot 3, the one measured: `FA3=1` again, plus `--allowed-local-media-path`.*
The adapter sends the cloning reference as `ref_audio:
"file:///…/bench/05/ref/voice.wav"` and the server refused it:

```
{"error":{"message":"Speech generation failed: Cannot load local files without
 `--allowed-local-media-path`.","type":"BadRequestError","param":null,"code":400}}
```

There is no environment override for that flag in vLLM 0.28.0 (it is a
`ModelConfig` field, `vllm/config/model.py:191`), so **one line was added to
`bench/05/engines/qwen3_tts/serve.sh`** — `--allowed-local-media-path` pointed at
`bench/05/ref` and nothing wider. That diff is appended to
`bench/05/logs/partC/adapter-fixes.diff`. Launched 19:05:21 with MemFree
45.3 GiB, `/health` 200 at 19:06:54 — **ready in 93 s**. `Available KV cache
memory: 7.78 GiB (process-scoped)`, `GPU KV cache size: 72,848 tokens`,
`Model loading took 3.91 GiB` (stage 0) and `0.53 GiB` (stage 1). Per-process
GPU: stage0 12 834 + stage1 2 853 = **15 687 MiB (15.32 GiB)**; the API server
holds none.

A 3-item smoke on that server, as the brief asks
(`bench/05/logs/partC/qwen3-smoke-limit3.txt`): TTFA p50 **0.189 s**, RTF 0.484,
granularity p50 170.5 ms, 3/3 items, no errors.

Then the `ADAPTIVE=1` restart (19:11:00, ready in 147 s, pid 201256) and the
extra pass, and `kill 201256` at 19:16:18: `MemFree` **25.7 → 45.3 GiB**. At
19:16:33 **no TTS server was listening on 8010, 8011 or 8012**, and both tiers
were still 200.

### C.6 Everything the passes closed or corrected

`scoping.md` §9's open questions, as far as this task can take them:

| # | question | answer |
|---|---|---|
| 1 | does stock vLLM-Omni boot a DiT-decoder TTS model on sm_121 **without** `DIFFUSION_ATTENTION_BACKEND=sdpa`? | **Yes.** CosyVoice 3 resolves `CUDNN_ATTN` via a platform-default selector *ahead of* the `fa.py` FA4→FA3 fallback the note read; Qwen3-TTS never enters the diffusion path at all. The `fa3_fwd` wheel is installed, is Hopper-only (sm_80 + sm_90a SASS, no PTX) and is **never called**. Setting the variable changes the resolved backend on neither engine. |
| 2 | does Fish's Triton kvcache fast path compile on sm_121? | **Yes.** `Installed Fish decode-only kvcache attention backend on 36 attention layers`; `Prewarmed Fish kvcache attention workspaces for capture sizes [1, 2, 4, 8] (num_heads=32 head_dim=128 max_seq_len=4096)`. Exactly one `fast path miss`, during CUDA-graph capture, and none while serving. `VLLM_OMNI_FISH_KVCACHE_ATTN=0` was never needed. |
| 3 | what does SDPA cost the two picks' RTF? | **Not answerable, and the question dissolves**: neither engine ever ran SDPA. Label CosyVoice 3's RTF `CUDNN_ATTN` and Qwen3-TTS's `FLASH_ATTN (FA2), talker only`. |
| 4 | is the Fish KV pin needed on unified memory? | **No.** `Available KV cache memory: 1.81 GiB (process-scoped)` — the per-process measurement, not the device-scoped fallback that made the workstation's footprint a function of boot order. No engine in this task used `--kv-cache-memory-bytes`. |
| 5 | is `initial_codec_chunk_frames` 4 audibly worse than 8, and does Qwen3-TTS's 1 hold up? | **The 1 does not hold up as delivered.** 80 ms first chunk then 2.000 s steady-state cost 31 of 40 items an underrun (18.82 s). `codec_chunk_adaptive` fixes it for 50 ms of TTFA. Fish's 4 was not varied — the shipped value was measured and Fish's underruns come from RTF > 1, not from chunk sizing. |
| 6 | does `cosmos-guardrail` fetch weights on import? | **No.** Zero occurrences of `cosmos` in any serve log and no `cosmos` entry in the HF cache after six boots. |
| 7 | does vLLM-Omni's Higgs Audio v3 path stream? | **Not investigated.** Out of the brief's two-candidate scope. Still open. |
| 8 | does MOSS-TTS-Realtime have emotion control? | **Not investigated.** Still open, and it remains the first substitute. |
| 9 | the exhaustive CosyVoice 3 inline-marker list | **Closed by the build**, and `[sigh]` is in it, so `sighs` maps exactly rather than to `[breath]`. |

Two corrections this pass adds to the build records, both read out of the
caches rather than the logs:

- **CosyVoice 3 does fetch a third-party ONNX on its first boot.**
  `engines/cosyvoice/BUILD.md` §3 says "no such fetch happened on any boot here".
  `~/.cache/huggingface/hub/models--yuekai--Fun-CosyVoice3-0.5B-2512-FP16-ONNX`
  is **634 MB**, one file `flow.decoder.estimator.autocast_fp16.onnx`, snapshot
  `9564f2b28071b2b9c97d3e39d813ff969b485576`, created 17:59–18:00 during boot 2 —
  exactly what `configs/cosyvoice3.py:50-52` says it would do. It is a
  supply-chain fact worth carrying: booting CosyVoice 3 pulls an **unpinned**
  fp16 ONNX from a *personal* HF account in addition to the `FunAudioLLM` repo.
- **`s3tokenizer` downloads its own checkpoint**, as the build predicted:
  `~/.cache/s3tokenizer/speech_tokenizer_v3_25hz.onnx`, **969 451 503 B**, written
  17:57 — a 25 Hz tokeniser fetched rather than the one already inside the pinned
  model repo.

### C.7 What is left open in Part C

- **Fish's RTF > 1 is now a clean measurement and it is the baseline's problem.**
  2.14 with the box otherwise quiet, `rtf_gen` 2.02, 229 s of engine-caused gap
  over 205 s of audio. Whether that is GB10, the 0.145 memory fraction, the
  4096 context, or s2-pro itself is **not separated by this task**.
- **`--kv-cache-memory` is the cheapest memory in the task and was not taken.**
  CosyVoice 3 spends 5.8 of its 12.0 GiB on KV cache sized for 247× the
  concurrency it will ever see; Qwen3-TTS 7.78 of 15.32 GiB for 17.79×. Both are
  tuning and the brief puts tuning after the baseline.
- **Nothing was normalised in the listening set**, per the brief, and nothing
  needed to be: no folder has a clipping item.
- **The `<candidate1>` / `<candidate2>` placeholders in `adapters/__init__.py`
  were not replaced** and `cosyvoice` / `qwen3_tts` have no alias entries. Both
  resolve by module name, so every command in this file works as written; the
  file belongs to Part B and this pass did not touch it.

### Fifth engine: faster-qwen3-tts

Added 2026-09-05 **20:24–20:37 UTC**, after Part D's servers were down
(`bench/05/runs/partD/SUMMARY.md` at 20:22, `:8010`–`:8012` clear from 20:20).
Tier A (`:8000`, PID 4086353, `gmu 0.45`) and Tier B (`:8004`, PID 1176880)
were up, `/health` 200 before and after, and were never signalled. Nothing in
C.0–C.7 was re-measured or edited for this. Scoping: `bench/05/scoping.md`
§"Fifth engine: faster-qwen3-tts (GB10 image)". Build and serve record:
`bench/05/engines/qwen3_tts_fq/BUILD.md`. Row: the fifth column of
`bench/05/runs/TABLE.md`. Listening folder: `bench/05/listen/qwen3_tts_fq/`.

#### What it is, and why it is a fifth row rather than a fifth model

**It is the same weights as PICK B behind a different runtime.**
`Qwen/Qwen3-TTS-12Hz-1.7B-Base` @ `fd4b254389122332181a7c3db7f27e918eec64e3` —
the same `model.safetensors` blob
`38fc7fc51c5e776e840414b6fd443962e9411b9654888fd7913e4da643cb857c` already in
this box's HF cache, cloning the same `bench/05/ref/voice.wav` from the same
`voice.txt` transcript. **Nothing was downloaded from Hugging Face for it.**
What changed is everything around the weights: `andimarafioti/faster-qwen3-tts`
**0.2.6** in a prebuilt arm64 container, instead of vLLM-Omni 0.28.0 in
`/home/ryan/venvs/qwen3-tts`. Columns 4 and 5 of the table are therefore the
only **runtime comparison at fixed weights** in this task, and that is the only
way they should be read.

| | |
|---|---|
| packaging | `mARTin-B78/dgx-spark-faster-qwen3-tts`, **MIT**, changelog to **v6.10 (2026-08-18)**; provenance is the NVIDIA Developer Forum thread [370530](https://forums.developer.nvidia.com/t/three-times-voiceclone-voicedesign-customvoice-faster-qwen3-tts-for-nvidia-dgx-spark-gb10/370530) |
| image | `martinb78/faster-qwen3-tts-dgx-spark:latest-streaming` |
| **digest run** | **`sha256:0438723a00ff1968c045446ac371b8de8285291c0f2baed659c56b2b3a1316ed`** |
| manifest | single-platform **`linux/arm64`**, 15 layers, 3 874 929 111 B = **3.61 GiB** compressed, **7.15 GiB** on disk, image created **2026-06-26** |
| upstream baked in | commit **`7cdef7e40195108b51a808f2ce5c7d5f3e235a79`** (2026-04-22), **faster-qwen3-tts 0.2.6** |
| in-container stack | Python 3.12.3, torch **2.12.1+cu130**, `get_device_capability() = (12, 1)`, torchaudio 2.11.0+cu130, transformers 4.57.6, qwen-tts 0.1.1, fastapi 0.138.1 |
| model source | **mounted, not baked and not downloaded**: the HF hub cache bound read-only at `/hf`, `--model` pointing at the snapshot inside it |
| port | container **8000** (all four of the author's backends use it), host **8013** |
| API | OpenAI `/v1/audio/speech`; **`response_format: "pcm"` streams raw PCM16 mono 24 kHz** as each chunk decodes, no SSE, no framing |
| GPU access | **CDI**, `--device nvidia.com/gpu=all`. `nvidia-ctk runtime configure` needs sudo and was not attempted |

`:latest` and `:latest-streaming` returned **the same digest** — there is no
separate streaming build; the author's compose differs between ports 8020 and
8023 only in `--max-seq-len`.

#### Three findings the run settled that the documentation did not

**1. The published image is v6.7-era, not v6.10, and that removes the emotion
control.** Docker Hub's newest tag is `:latest`, pushed **2026-06-26**; the
repo's changelog runs four versions further. `patches/openai_server.patch` is
applied at *image build* time, so a current checkout does not update a pulled
image. Read out of the container, the served request model is exactly:

```
$ curl -s http://127.0.0.1:8013/openapi.json
SpeechRequest properties: ['input', 'model', 'response_format', 'speed', 'voice']
```

No `instruct`, no `language`, no `max_new_tokens` — all three are documented in
the README and all three arrived after this image was built. Per-request
`instruct` on the clone server is the **v6.9** feature (2026-07-29). The baked
`/app/examples/openai_server.py` (sha256 `92a0decb58045c41…`, 538 lines) agrees:
`instruct` appears only as `instruct=voice_cfg.get("instruct")`, i.e. one fixed
delivery for the whole run, which is precisely what v6.9 exists to fix.

`adapters/qwen3_tts_fq.py` **detects this at load time** from `/openapi.json`
rather than assuming it, sets `emotion_control = "none"`, and records the
detection in `summary.json`. It still strips every tag out of `input` — Qwen3-TTS
has no inline tag vocabulary and would read `[super happy]` aloud — and it did
not: **0 of 40 items came back with a tag spoken**. Each item's `tag_mapping`
carries `would_have_been`, the exact `instructions` string the same tag maps to
on `adapters/qwen3_tts.py`, so a reader can see what was withheld. The
consequence for Ryan's ranking is in `listen/INDEX.md`: **this folder is a
voice-quality comparison only** and must not be marked down for a register it
was never offered, the same caveat Kokoro's folder carries for a different
reason.

**2. The v5 voice-drift fix is present, on the streaming path, and there is no
second binary to check it against.** The question was whether the streaming
port carries the `non_streaming_mode=True` full-text-prefill fix. It does:
lines 309 and 392 of the baked server both call
`generate_voice_clone_streaming(..., non_streaming_mode=True)`, in the streaming
and the MP3 paths respectively. And the question cannot arise at the artefact
level, because `:latest` and `:latest-streaming` are byte-identical and the two
ports run the same handler. The v6.2 changelog describes exactly the failure
that made this worth checking — the streaming service having been left on a
pre-v5 image — and it was fixed by pointing the tag at `:latest`, which is what
was run. **The item-31 renders were therefore not repeated on a VoiceClone
port**: there is nothing to compare against.

**3. CUDA graphs captured on sm_121, first time, with no fallback.** This is the
mirror image of §2.5 of the scoping note. vLLM-Omni needed
`DIFFUSION_ATTENTION_BACKEND=sdpa` to route round an `fa3-fwd` binary with no
sm_121 SASS and no PTX. This runtime has no flash-attention path at all — the
packaging README says so explicitly, *"Flash Attention on SM 121 - avoided;
faster-qwen3-tts uses CUDA graphs instead"* — and the boot log shows
`Capturing CUDA graph for predictor... CUDA graph captured!` and
`Talker CUDA graph captured!` with nothing else. **33 s cold from `docker run`
to `/health` 200**, against 93 s warm / 209 s first boot for the vLLM-Omni path,
on top of a 118.5 s image pull.

#### The run

One paced 40-item pass, 20:30:13 → 20:33:39, `rc=0`, **40 ok, 0 errors, 0
timeouts**, 540 chunks, 239.9 s of audio in 202.8 s of wall. Adapter `load_s`
2.8 s; `send_late_s` max **0.000363 s**, so the pacing error is the harness's
and the latencies are the engine's. `MemFree` 12.4 GiB before, 11.4 GiB after;
the 1 Hz sampler saw GPU util mean 84.1 % / p90 96.0 %, power mean 25.7 W /
max 29.3 W. One start failure preceded it and was **the serve script's bug, not
the image's** — `REPO` computed with three `..` instead of four, so the bind
mounts resolved under `bench/bench/` and the container exited with
`python3: can't open file '/config/run_server.py': [Errno 2] No such file or
directory`; recorded in `engines/qwen3_tts_fq/BUILD.md` §3.1.

The trade against PICK B, on identical weights:

| | **PICK B** — vLLM-Omni 0.28.0 | **fifth engine** — faster-qwen3-tts container |
|---|---|---|
| TTFA p50 / p95 | **0.190 s / 0.197 s** | 0.792 s / 0.800 s (min 0.770, max 0.818) |
| RTF p50 / generation-only | 0.456 / 0.413 | 0.764 / 0.601 |
| underruns, engine-charged | 31 items / 31 events / **18.82 s** | **2 items / 2 events / 0.657 s** |
| text-pace gap (not the engine's) | 14 / 16 / 7.44 s | **0 / 0 / 0.000 s** |
| chunk granularity p50 (socket reads) | 317 ms | 220 ms |
| clone similarity p50 (floor +0.118) | 0.855 | **0.859** (mean 0.846, min 0.699, max 0.905) |
| round-trip WER (neutral / emotive) | 0.86 % (0.81 / 0.97) | **0.86 %** (0.81 / 0.97) |
| tags spoken aloud | 0 of 40 | 0 of 40 |
| level rms p50; neutral → emotive | −24.77 dBFS; −24.42 → −24.94 (0.52 dB) | −24.74 dBFS; −24.74 → −24.81 (**0.07 dB**) |
| items clipping | 0 | 0 |
| GPU held | **15.32 GiB** (stage0 12 834 + stage1 2 853 MiB) | **5.89 GiB**, one process (5.55 GiB before its first request) |
| peak RSS | 1.07 / 5.81 / 2.58 GiB (api / stage0 / stage1) | 4.56 GiB (one process) |
| ready | 93 s warm, 209 s first boot | **33 s** cold |
| emotion control | style prompt on `instructions` | **none on this image** |

**Four things this says that no other pair of columns in the table can.**

- **First audio is a chunking decision, not a model property.** The same weights
  give 0.190 s under vLLM-Omni's `initial_codec_chunk_frames: 1` (one 80 ms
  codec frame) and 0.792 s under this server's `chunk_size: 12` (960 ms of audio
  decoded before the first byte leaves). A 4.2× difference with nothing else
  changed. `chunk_size` is a per-voice field this engine exposes and the repo's
  own v2 changelog once set to 4 — **it was not touched**, because the brief puts
  tuning beyond an engine's documented standard configuration out of scope. What
  the number means is that this engine as shipped **misses the 250 ms paced
  first-audio target by 3×**, and that the miss looks cheap to fix.
- **The coarse chunk buys continuity.** 2 underrun items and 0.657 s of gap
  against 31 items and 18.82 s. Once this engine starts, it stays ahead of the
  playback clock; PICK B starts fast and then falls behind at the 1 → 25 frame
  cliff — which is the same finding the `codec_chunk_adaptive` row already made
  from the other direction.
- **Clone quality and intelligibility are the model's, not the runtime's.**
  0.859 against 0.855, and a round-trip WER of 0.86 % against 0.86 % with the
  same neutral/emotive split. The two runtimes render the same voice equally
  faithfully and equally intelligibly; everything else on this list differs.
- **Memory is the runtime's, and it is 2.6× apart.** 5.89 GiB against 15.32 GiB
  for the same 4.23 GiB of weights. The packaging README's *"about 6 GB of GPU
  memory each in bfloat16"* is accurate to within 2 %; the ~2.1 GiB figure
  relayed from the forum thread is **not** reproduced — the process held
  5.55 GiB before serving a single request. `MemFree` returned 10.8 → 19.3 GiB
  (+8.5) when the container stopped. **No tier was changed and none is proposed
  here**; the fact on the record is only that this runtime's footprint leaves
  roughly 9.4 GiB more free than PICK B's did, which is the size of a second TTS
  engine or of a larger Tier A fraction. What to do with it is not this task's
  call.

Sampling was the shipped default throughout and is recorded rather than tuned:
`temperature` **0.8**, `top_k` **50**, `top_p` **0.9** — the patched server's own
`voice_cfg.get(...)` defaults, and per-voice fields, not request fields. The
reference clip is 9.68 s, inside the README's *"5-15 seconds"* and the forum
thread's 8–12 s neutral guidance; the harness already sends 15–25-word sentences
at sentence boundaries, which is the thread's other recommendation.

#### Determinism: the seed works here and does not on vLLM-Omni

`bench/05/runs/drift/qwen3_tts_fq/` — manifest item **31** (emotive,
`very affectionate`), rendered three times at one seed and once at another.

The mechanism is **per voice, not per request**: there is no `seed` field on
this API. The server calls
`_seed_rng(voice_cfg.get("seed", _voice_seed(voice_name)))` once before each
generation, where `_voice_seed` is `md5(voice_name) mod 2**31`. **So there is no
unseeded request on this engine** — the 40-item pass ran at
`md5("ref_voice") mod 2**31 = 780975343` and can be re-rendered exactly.
Changing the seed means changing `voices.json`, which the image serves an
endpoint for: `POST /voice-seed {"voice": "ref_voice", "seed": 1234}` rewrites
the file under a lock and the server hot-reloads it on mtime. Seed A = 1234,
seed B = 4321; the key was removed again afterwards, so the engine's config is
back in the state the pass ran in.

| | |
|---|---|
| `seedA-1` / `-2` / `-3` (seed 1234) | 295 680 PCM bytes, **6.160 s**, all three |
| `seedB-1` (seed 4321) | 345 600 PCM bytes, **7.200 s** |
| **same seed, byte-identical?** | **yes** — the whole 295 724-byte HTTP response body has the same sha256 `ebb1a294a3870737…` three times running; identical on the PCM payload too |
| different seed, identical? | no |

Pairwise TitaNet-L cosine (`bench/05/fidelity.py`, the Part A instrument,
unmodified): `seedA-1` vs `seedA-2` **1.0000**, vs `seedA-3` **1.0000**, vs
`seedB-1` **0.8981**. Against `ref/voice.wav`: 0.8866 / 0.8866 / 0.8866 /
0.8692, floor +0.1181.

**Read against `runs/drift/README.md` (the vLLM-Omni half, renders in
`runs/drift/qwen3_tts/`), same weights, same instrument,
same box, 25 minutes earlier: vLLM-Omni's per-request `seed` produced renders
that were not identical and not even the same length** (7.040 s vs 8.800 s, a
25 % difference), with a fixed-seed cosine of 0.9115 that was no tighter than
its no-seed pair's 0.9150. On this box, at these configurations, **the seed does
what its documentation says on the container runtime and does not on
vLLM-Omni.** Both are observations; neither cause was investigated and nothing
was tuned to produce either.

Two limits, stated because the claim is a strong one. Three renders of one
sentence at one seed is enough to show bit-exact reproduction, not enough to
show it survives a restart — the README claims *"The same text yields the same
audio across restarts"* and **the server was not restarted between renders**.
And the 0.8981 between the two seeds is the informative number: two seeds land
on the same speaker, closer to each other than either is to the reference clip,
so the seed moves the performance and not the identity. The identity is pinned
by the cached ICL prompt, the same `.pt` in all four renders.

#### The cached speaker embedding, and what it is worth

The image's own claim is that the `.pt` is *"completely deterministic"* and that
loading it *"dramatically speeds up Time To First Audio"*. It was written as
documented — 37 045 B at `config/speakers/ref_voice.pt`, precomputed in the
background immediately after the port opened, from `ref/voice.wav` +
`ref/voice.txt`, and the v6.9 note records that it is a **full ICL prompt**
(reference codec tokens plus transcript), not an x-vector. **Its speedup was not
isolated**: every measured request in this task ran with the `.pt` already
present, so the pass gives the cached number and nothing to compare it against.
That is a deliberate non-measurement, not an omission — the alternative would
have been a second pass with the cache deleted, which is not in the brief.

#### What is left open on this engine

- **`chunk_size` was never lowered.** The one change that would plausibly bring
  first audio from 0.79 s toward the 250 ms target, exposed as a per-voice field,
  documented at 4 in the repo's own history, and out of scope for this task.
- **Whether the seed survives a restart**, a different `--max-seq-len`, or
  concurrent requests. Not tested.
- **An image with v6.8–v6.10** does not exist on Docker Hub. Building one
  locally from the current checkout (the Dockerfile is 40 lines) would give the
  per-request `instruct` this row lacks and would make column 5 a real
  emotion-control row. That is a build, and the fifth engine's budget was a pull.
- **`emotion_control = "none"` is a property of a June image, not of
  faster-qwen3-tts.** Nothing here says the runtime cannot do instruct-driven
  emotion; it says the published artefact does not expose it.
- The engine held **5.89 GiB** where PICK B held 15.32. No tier was changed and
  no recommendation follows from that here.

## Part D: the turn end to end

Two engines: the brief's baseline **Fish s2-pro** and, as "the candidate with
the best time to first audio", **Qwen3-TTS** (Part C TTFA p50 0.190 s against
CosyVoice's 0.752 s), on its **shipped chunking** — `ADAPTIVE` unset, the row
Part C calls the headline. Ten turns 30 s apart per arm, three arms per engine:
with the r6 ambient load, with the box idle, and `--no-tts` with the load back
on. **60 turns, 0 errors, 0 timed-out waits for the engine's `done`.**

Raw output, the per-arm `summary.txt` blocks, both engines side by side and the
full method: **`bench/05/runs/partD/SUMMARY.md`**, plus
`bench/05/runs/partD/<engine>/SUMMARY.md` as `run_part_d.sh` wrote them.

### Method

Both vLLM tiers stayed up and untouched for the whole window — Tier A
(`:8000`, **PID 4086353**, `gmu 0.45`, no speculator) and Tier B (`:8004`,
**PID 1176880**, `gmu 0.20`). `/health` was **200 for both, in all twelve
`box-before.txt` / `box-after.txt` records**, and neither process was
signalled. One TTS engine was resident at a time; nobody else was building on
the box between 19:26 and 20:20 UTC on 2026-09-05.

```bash
# --- Fish s2-pro (baseline) ------------------------------------------------
GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096 DETACH=1 \
  LOG=bench/05/logs/partD/fish-omni-partD.log \
  bench/05/engines/fish_omni/serve.sh
#   19:26:27 -> /health 200 at 19:28:58, ready in 151 s, PID 217450
#   MemFree 43.9 GiB before, 11.3 GiB after ready. NO page-cache drop was
#   needed and NO cudaSetDevice OOM occurred: MemFree at launch was far above
#   the 18.0 GiB that started cleanly for the build agent.
python3 <warm one sentence>       # TTFA 0.498 s, 12 chunks, adapter load 7.9 s
TURNS=10 PERIOD=30 SLACK=420 bash bench/05/run_part_d.sh \
    fish_omni bench/05/runs/partD/fish_omni
kill 217450                       # 19:50:30; MemFree 10.1 -> 31.8 GiB

# --- Qwen3-TTS (best TTFA) -------------------------------------------------
PATH=/home/ryan/venvs/qwen3-tts/bin:/usr/local/cuda/bin:$PATH \
  FA3=1 GPU_MEM_UTIL=0.10 DETACH=1 \
  LOG=bench/05/logs/partD/qwen3-tts-partD.log \
  bench/05/engines/qwen3_tts/serve.sh
#   19:50:56 -> ready in 132 s (19:53:22), PID 311641. The venv bin must be on
#   PATH (FlashInfer JIT shells out to `ninja` by bare name); FA3=1 booted
#   fine, as Part C recorded.
python3 <warm one sentence>       # TTFA 0.191 s, 4 chunks, adapter load 3.9 s
TURNS=10 PERIOD=30 SLACK=420 bash bench/05/run_part_d.sh \
    qwen3_tts bench/05/runs/partD/qwen3_tts
kill 311641                       # 20:12:29; MemFree 24.5 -> 44.0 GiB
```

Serve records, `free -h` before and after, warm output and stop records:
`bench/05/logs/partD/`.

| engine | arm | started (ISO) | ended (ISO) | turns | rc |
|---|---|---|---|---|---|
| `fish_omni` | `with-load` | 2026-09-05T19:32:40+00:00 | 19:38:31 | 10 | 0 |
| `fish_omni` | `idle` | 19:39:32 | 19:44:27 | 10 | 0 |
| `fish_omni` | `no-tts-with-load` | 19:44:28 | 19:49:44 | 10 | 0 |
| `qwen3_tts` | `with-load` | 19:53:37 | 19:59:16 | 10 | 0 |
| `qwen3_tts` | `idle` | 20:00:05 | 20:04:44 | 10 | 0 |
| `qwen3_tts` | `no-tts-with-load` | 20:04:45 | 20:10:02 | 10 | 0 |

Each turn is the **task 03 r6 interactive request** to Tier A, streamed:
`priority: 0`, thinking off, `max_tokens 150`, the 16k stable prefix padded to
a multiple of 1600 (**13 630 → 14 400 tokens, 736 filler words, 4 `/tokenize`
calls**) and a 500-token volatile tail seeded clear of the load's own fires.
The clock is zeroed at the wall the request was sent — the brief's "end of
prompt" — so every number below is measured from there with no second
subtraction. `bench/05/gpu_sample.sh` ran at 1 Hz across every arm.

**The load caveat.** `bench/03/loadgen.py` was run **as is** on the r6 flags,
and it has no option to turn its own interactive stream off (`--route` takes
`ambient|scene|floor` only; the interactive period is a constant, not a flag).
**So every loaded arm carries r6's own 30 s interactive fire — priority 0,
150 tokens, on Tier A — on top of ambient, scene and floor**: the turn being
measured competes with a second interactive stream as well as the ambient one.
Both loaded arms carry it identically, so the with-TTS / without-TTS pair is
still like for like; the `with-load` / `idle` comparison is against a slightly
heavier load than "ambient only" would have been. The loads were near-identical
and error-free: 76 / 70 / 71 / 70 requests (11–12 of them interactive),
**0 errors** in all four loaded arms.

**One deviation, and one minimal fix.** The Fish `with-load` arm was started
once and abandoned after turn 0: that turn took ~50 s of wall, so ten turns
looked likely to outrun the default `SLACK=90` (a 420 s load window) and leave
the last turns running after the load had stopped, which would have broken the
like-for-like pair. It was stopped at 19:32:02
(`bench/05/logs/partD/fish-restart-note.txt`), its partial output deleted, and
the whole run relaunched 37 s later with `SLACK=420`; the load is killed as
soon as an arm's turns finish, so this cost no extra box time, and in the event
the arms came in at 300 / 291 / 273 s and the larger slack was never needed.
**Every number below is from the relaunched run.** Separately,
`run_part_d.sh`'s `box()` had Tier A's *pre-Part-C* PID hard-coded, so
`box-*.txt` would have carried no Tier A line; one line was changed, the only
edit to any script in this task —

```diff
-    echo "-- tier pids --"; ps -p 2167803,1176880 -o pid,etime,cmd --no-headers 2>/dev/null
+    echo "-- tier pids --"; ps -p "${TIER_A_PID:-4086353}","${TIER_B_PID:-1176880}" -o pid,etime,cmd --no-headers 2>/dev/null
```

`turn.py`, `adapters/fish_omni.py`, `adapters/qwen3_tts.py` and both
`serve.sh` files are **unmodified**.

### The table

p50 / p95 unless stated; ten scored turns per cell.

| | **Fish s2-pro** with load | **Fish s2-pro** idle | **Fish** no-TTS, with load | **Qwen3-TTS** with load | **Qwen3-TTS** idle | **Qwen3-TTS** no-TTS, with load |
|---|---|---|---|---|---|---|
| **LLM TTFT** | 0.646 s / 0.714 s | 0.504 s / 0.519 s | 0.700 s / 0.884 s | 0.695 s / 0.717 s | 0.506 s / 0.517 s | 0.697 s / 0.884 s |
| **end of prompt → first sentence complete** (p50) | 2.001 s | 2.235 s | 2.339 s | 2.563 s | 2.283 s | 2.445 s |
| **end of prompt → first audio** | **3.099 s / 4.809 s** | **3.321 s / 3.764 s** | — | **2.939 s / 3.755 s** | **2.657 s / 3.249 s** | — |
| **decode tok/s** (to SSE close) | 6.264 / 7.382 | 6.804 / 9.995 | **10.391 / 10.833** | 7.180 / 8.335 | 8.205 / 9.126 | **10.199 / 11.718** |
| **decode tok/s, content window** | 6.759 / 7.724 | 7.098 / 10.471 | 10.606 / 11.297 | 7.440 / 8.996 | 8.654 / 9.708 | 10.493 / 13.158 |
| **last token → last audio (tail)** (p50) | 21.566 s | 13.610 s | — | **5.001 s** | **2.540 s** | — |
| **engine TTFA within the turn** (first audio − sentence 1 fed) | 1.099 s / 1.137 s | 1.081 s / 1.093 s | — | **0.368 s / 0.378 s** | **0.370 s / 0.374 s** | — |
| **chunk granularity** (p50) | 92.9 ms | 92.9 ms | — | 183.9 ms | 223.9 ms | — |
| **audio per turn** (p50) | 5.48 s | 6.92 s | — | 8.28 s | 6.40 s | — |
| **underruns** (turns / events / total gap; engine-charged) | 10/10, 158 ev, 195.26 s (engine 131 / **173.50 s**) | 10/10, 136 ev, 93.94 s (engine 107 / **75.46 s**) | — | 10/10, 18 ev, 18.24 s (engine 6 / **1.10 s**) | 10/10, 13 ev, 16.41 s (engine 1 / **0.13 s**) | — |
| **GPU power, 1 Hz sampler** (mean / p90) | 31.98 W / 45.85 W | 24.36 / 30.95 | 24.65 / 35.72 | 26.63 / 36.39 | 15.88 / 27.98 | 23.40 / 36.52 |
| **GPU util p50** | 96 % | 95 % | 96 % | 96 % | **0 %** | 96 % |
| **MemAvailable min** | 22.96 GiB | 23.01 GiB | 23.00 GiB | 25.95 GiB | 25.93 GiB | 25.88 GiB |
| **turns scored / errors / no `done`** | 10 / **0** / 0 | 10 / **0** / 0 | 10 / **0** / 0 | 10 / **0** / 0 | 10 / **0** / 0 | 10 / **0** / 0 |
| prompt / cached tokens (p50) | 15 022 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 |

`throttle_reasons` was `0x0000000000000000` on **all 1 893** samples of all six
`gpu.csv` files: nothing throttled at any point in Part D.

### The four sentences

**Fish s2-pro (baseline), end of prompt to first audio:** p50 **3.099 s** with
the r6 ambient load and **3.321 s** with the box idle (p95 4.809 s and
3.764 s; ten scored turns each, no errors).

**Fish s2-pro (baseline), what synthesis costs Tier A:** under the identical
r6 load, TTFT p50 is 0.646 s with synthesis against 0.700 s without —
**−0.054 s, −7.8 %**, i.e. no measurable cost — while decode falls from
10.391 tok/s to 6.264 tok/s, **−4.128 tok/s, −39.7 %**.

**Qwen3-TTS (best TTFA), end of prompt to first audio:** p50 **2.939 s** with
the r6 ambient load and **2.657 s** with the box idle (p95 3.755 s and
3.249 s; ten scored turns each, no errors).

**Qwen3-TTS (best TTFA), what synthesis costs Tier A:** under the identical r6
load, TTFT p50 is 0.695 s with synthesis against 0.697 s without —
**−0.003 s, −0.4 %**, i.e. nothing — while decode falls from 10.199 tok/s to
7.180 tok/s, **−3.019 tok/s, −29.6 %**.

### What the numbers say that the sentences do not

**End of prompt to first audio is dominated by the language model, not by the
engine.** Of Fish's 3.099 s, 2.001 s is Tier A finishing sentence 1 and
1.099 s is Fish; of Qwen3-TTS's 2.939 s, 2.563 s is Tier A and 0.368 s is the
engine. The two engines differ by 0.73 s of first audio and by the same 0.73 s
of in-turn TTFA — everything else is the LLM. **Nothing measured here gets
first audio near the brief's 250 ms**, because no sentence of Tier A's reply
exists until roughly 2.3 s after the prompt ends.

**Both engines take about twice as long to start speaking inside a turn as they
did standing alone in Part C** — Fish 1.10 s against 0.496 s, Qwen3-TTS 0.368 s
against 0.190 s. In Part C the engine had the GPU to itself apart from two idle
tiers; here Tier A is actively decoding the rest of the same reply while the
engine synthesises sentence 1. The factor of ~2 appears in the `idle` arm too:
"idle" means no ambient load, not an idle GPU.

**Synthesis costs Tier A's decode about a third and costs its TTFT nothing.**
Both engines show the same shape — TTFT unchanged inside noise (both are
marginally *faster* with TTS, which is variation, not a benefit), decode down
30–40 %. That is what one would expect if the TTS engine competes for SM time
during the decode loop but is not running during the prefill that sets TTFT.
Fish costs more decode than Qwen3-TTS (−39.7 % against −29.6 %), consistent
with it being the heavier engine per second of audio.

**The tail is where the two engines separate.** After Tier A emits its last
token, Fish is still speaking for **21.6 s** under load (13.6 s idle);
Qwen3-TTS for **5.0 s** (2.5 s idle). Fish's generation-only RTF of ~2.1 means
it cannot keep up with its own output, so every turn's audio finishes long
after the reply does and every turn underruns: **173.5 s** of engine-charged
gap over ten loaded turns, against Qwen3-TTS's **1.10 s** over the same ten.
The `idle` arm's GPU utilisation says the same thing on its own — p50 **95 %**
for Fish (busy essentially the whole arm) against **0 %** for Qwen3-TTS
(finishes each turn and the box goes quiet until the next one).

**Power and memory are not a constraint.** The busiest arm (Fish under load)
averages 32.0 W with a p90 of 45.9 W and a max of 54.1 W at a flat 2411 MHz SM
clock, and `MemAvailable` never fell below 22.96 GiB in any arm.

### Addendum (A): Qwen3-TTS render drift, and whether `seed` fixes it

Asked for by the planning session while the engine was already up.
**Observation only** — nothing was tuned and no Part C or Part D number was
re-measured. Full record, commands and hashes:
**`bench/05/runs/drift/README.md`**.

The `POST /v1/audio/speech` request model
(`vllm_omni/entrypoints/openai/protocol/audio.py:57`,
`OpenAICreateSpeechRequest`) exposes **`seed`** (`audio.py:155` — its docstring
promises "deterministic output for the same input text and seed value"),
`max_new_tokens` (`:148`), `initial_codec_chunk_frames` (`:162`),
`non_streaming_mode` (`:166`) and `speed` (`:82`). It exposes **no
`temperature`, `top_p`, `top_k` or `repetition_penalty`** — grep finds none in
the file. Sampling is a *server* setting: the deploy YAML's per-stage
`default_sampling_params` (stage 0 `temperature: 0.9`, `top_k: 50`,
`repetition_penalty: 1.05`, `min_tokens: 2`, plus a `subtalker_sampling_params`
block; stage 1 `temperature: 0.0`). `seed` is consumed at
`serving_speech.py:3102-3110`, setting `stage0_params.seed` and
`extra_args["tts_local_seed"]`.

Manifest item 05 rendered four times (two with no seed, two with `seed: 1234`),
`task_type: "Base"`, `ref_audio: file://…/bench/05/ref/voice.wav`:

| render | `seed` | audio | identical to its pair? |
|---|---|---|---|
| `noseed-1` / `noseed-2` | — | 6.320 s / 7.840 s | no |
| `seed-1` / `seed-2` | 1234 | **7.040 s / 8.800 s** | **no** — differing sha256 on the whole file and on the PCM alone |

**A fixed seed does not make Qwen3-TTS deterministic on this box**: the two
`seed: 1234` renders are not byte-identical and are not even the same length
(a 25 % duration difference). `bench/05/fidelity.py` (TitaNet-L, the Part A
instrument) gives cosine **0.9115** between the fixed-seed pair and **0.9150**
between the no-seed pair — the seed makes no measurable difference to
render-to-render speaker consistency either. Against `ref/voice.wav` the four
renders score 0.8601 / 0.8849 / 0.8182 / 0.8631 (p50 0.8616), consistent with
the Part C row of 0.855 over 40 items. One pair each: enough to show `seed` is
not delivering what it says, not enough to put a number on the spread.

### Addendum (B): what bounds Fish's RTF ≈ 2.1

Also observation only, with Fish re-served briefly after its arms
(20:13:00 → `/health` 200 at 20:15:37, 150 s, PID 363878) and stopped again at
20:19:36. Full record: **`bench/05/runs/fish-util/README.md`**.

One synthesis of manifest item 06 (45 words) reproduces the Part C figure —
15.33 s of audio in 32.77 s, `rtf_gen` **2.105** (a second run at 200 ms
sampling: 15.23 s in 33.04 s, `rtf_gen` **2.136**).

**It is compute-bound, and the 1 Hz caveat does not bite.** Over the synthesis
window, `nvidia-smi -l 1` gives GPU utilisation mean **95.3 %** (p50 95, p90
96, min 94), power mean 28.2 W, SM clock **2411 MHz flat**; a 200 ms poll of
the same item gives mean **95.2 %** (min 94, max 96), 28.7 W, 2411 MHz. The two
cadences agree, so this is not a burst the slow sampler smeared. Idle before
the request: util p50 **0 %**, power p50 10.6 W. Nothing throttles
(`throttle_reasons` `0x0` on all 1 893 Part D samples) and 28–29 W at the clock
ceiling is nowhere near a power cap.

**The precision it runs at**, verbatim from
`bench/05/logs/partD/fish-omni-partD.log`: both stages
`dtype=torch.bfloat16, quantization=None, quantization_config=None,
kv_cache_dtype=auto`; the DAC codec loaded `(cuda:0, dtype=torch.float32)` on
the encoder and `(device=cuda, dtype=torch.float32, sample_rate=44100)` on the
decoder; stage 1 `enforce_eager=True` with `CompilationMode.NONE` and
`CUDAGraphMode.NONE`. The checkpoint's `config.json` agrees: `dtype: bfloat16`,
no `quantization_config`, `audio_decoder_config.num_codebooks: 10`. The deploy
config in use sets `codec_chunk_frames: 25` **with**
`codec_left_context_frames: 25` — 25 frames of left context re-decoded for
every 25 frames emitted — and `connector_get_sleep_s: 0.01`.

**Knobs that exist and were not used.** vLLM-Omni 0.28.0 ships a second Fish
recipe, `vllm_omni/deploy/fish_qwen3_omni_high_concurrency_single_gpu.yaml`,
which turns on connector extras the default recipe leaves off — every one of
them read by the model code: **`fish_speech_dac_dtype: fp16`** (against the
float32 this box is running), `fish_speech_tensor_codes: true`,
`fish_speech_single_initial_chunk: true`,
`fish_speech_backlog_codec_chunk_frames: 50`,
`fish_speech_dac_max_padded_frames: 256`, `fish_speech_dac_max_batch: 0`, and
`connector_get_sleep_s: 0.001`. Its memory fractions (0.72 + 0.18) are unusable
beside the two tiers, but the `extra:` block is independent of them.
**None of this was enabled and none of it is tested** — tuning beyond the
documented standard CUDA configuration is out of this brief's scope.

**There is no smaller s2.** The `fishaudio` HF org has nine public repos and no
`s2-mini` / `s2-nano`. `fishaudio/s1-mini` is a third the size (3.36 GB against
s2-pro's 10.26 GB) but its `model_type` is **`dual_ar`**, and vLLM-Omni's
registry (`model_executor/models/registry.py:287-297`) knows only
`FishSpeechSlowARForConditionalGeneration` and `FishSpeechDACDecoder` under the
`fish_qwen3_omni` key — serving it would mean a different runtime, i.e. a new
engine, not a knob. Nothing was downloaded; sizes are from the HF API's blob
listing.

## Part E: facts

Five engines were scoped, built and served on this box and none of them needed
`sudo`, the system Python or a source build — Kokoro (the floor) in 19 m 47 s
including its full pass, Fish s2-pro on vLLM-Omni in about 40 minutes over six
serve attempts, CosyVoice 3 in about 25 minutes of its 90-minute box,
Qwen3-TTS on vLLM-Omni in about 16 minutes, and the fifth engine,
faster-qwen3-tts 0.2.6 in a prebuilt arm64 container, in the 13 minutes from
20:24 to 20:37 UTC of which 118.5 s was the image pull and 33 s was cold boot
to `/health`; of the five, **one meets the brief's 250 ms first audio on the
paced 40-item feed: Qwen3-TTS on vLLM-Omni at TTFA p50 0.190 s** (p95 0.197 s),
against Fish s2-pro 0.496 s / 0.510 s, CosyVoice 3 0.752 s / 0.770 s and
faster-qwen3-tts 0.792 s / 0.800 s, with Kokoro's 0.085 s / 0.162 s not
comparable because Kokoro is non-autoregressive and returns one WAV per
sentence, so its figure is "the whole first sentence was synthesised in 85 ms"
and its 3040 ms granularity is a sentence rather than a chunk; clone fidelity
(TitaNet-L cosine against `ref/voice.wav`, with the floor — a different
speaker — at **+0.118**; the practical same-speaker ceiling of **0.9147** was
measured on the LibriSpeech pair in the Part A self-test, not on this clip) is
CosyVoice 3 **0.893**, faster-qwen3-tts **0.859**, Qwen3-TTS **0.855** and
Fish s2-pro **0.827**,
with Kokoro's +0.391 not a clone at all — it cannot clone, `af_heart` is a
fixed voice, and the same folder scores −0.098 against the LibriSpeech
stand-in; round-trip WER through the task 04 NeMo-Speech.cpp instrument is
Kokoro 0.43 %, Fish s2-pro 0.71 %, Qwen3-TTS 0.86 %, faster-qwen3-tts 0.86 %
and CosyVoice 3 1.57 %, and **tags spoken aloud is 0 of 40 on all five
engines**; the emotion-control matrix is that Fish s2-pro takes free-form
inline `[...]` cues in `input` and honours them (engine-rendered pauses of
0.74 s and 0.58 s on items 29 and 38 against a 0.34 s median, and an 8.1 dB
neutral-to-emotive spread), CosyVoice 3 takes a style prompt as instruct text
in `ref_text` before `<|endofprompt|>` **plus** the native inline markers
`[laughter]` and `[sigh]`, Qwen3-TTS on vLLM-Omni takes a natural-language
string on `instructions` which the server maps to the model's `instruct` with
the tags stripped from the text, the fifth engine has **none on the published
image** — the served request model is only `model, input, voice,
response_format, speed`, because per-request `instruct` is the packaging
repo's v6.9 feature (2026-07-29) and the newest published tag was pushed
2026-06-26 — and Kokoro has none, its tags being stripped with nothing
substituted; end to end over ten turns per arm (Part D), Fish s2-pro's end of
prompt to first audio is p50 **3.099 s** with the r6 ambient load and
**3.321 s** idle and Qwen3-TTS's is **2.939 s** and **2.657 s**, synthesis
costs Tier A's TTFT nothing measurable in either case (0.646 s against 0.700 s
without TTS, −7.8 %, for Fish; 0.695 s against 0.697 s, −0.4 %, for Qwen3-TTS)
while it costs Tier A's decode 30–40 % (10.391 → 6.264 tok/s, −39.7 %, and
10.199 → 7.180 tok/s, −29.6 %), and after Tier A's last token the engine is
still speaking for **21.566 s** with Fish against **5.001 s** with Qwen3-TTS
under load (13.610 s and 2.540 s idle); two observations sit beside those
numbers — first, Fish's RTF of about 2.1 on this box is compute-bound and not
contention, throttling or a sampling artefact (GPU utilisation mean 95.3 % at
1 Hz and 95.2 % at a 200 ms poll over the synthesis window, SM clock 2411 MHz
flat, 28–29 W, `throttle_reasons` `0x0` on all 1 893 Part D samples) while it
runs its documented default configuration of a bf16 AR transformer, a
**float32** DAC codec and a fully eager stage 1 (`CompilationMode.NONE`,
`CUDAGraphMode.NONE`, `max_num_seqs: 1`) with 25 frames of left context
re-decoded per 25-frame chunk, and the in-tree
`fish_qwen3_omni_high_concurrency_single_gpu.yaml` that turns exactly those
things over (`fish_speech_dac_dtype: fp16`, tensor codes, batched/padded DAC,
a 1 ms connector poll) was **not enabled and is untested here**, there being
no smaller s2 to fall back to (`fishaudio/s1-mini` is `model_type: dual_ar`,
which vLLM-Omni's registry cannot serve) — so **the GPU is not idle while Fish
synthesises**, and separately the SGLang scoping found that
`sglang-omni`'s S2-Pro pipeline carries a compute-capability allowlist of
`{89, 90, 100, 120}` and raises `RuntimeError: FishAudio S2-Pro Fast-AR does
not support SM121; supported architectures are SM89, SM90, SM100, and SM120.`
on GB10, a message that forecloses the attention-backend override as well;
second, Qwen3-TTS's `seed` is not deterministic on vLLM-Omni — two renders at
`seed: 1234` were not byte-identical and not even the same length (7.040 s
against 8.800 s), with a fixed-seed pairwise cosine of 0.9115 no tighter than
the no-seed pair's 0.9150 — while the same weights on faster-qwen3-tts
reproduce byte-identically, three renders at one per-voice seed returning the
same 295 724-byte HTTP body with the same sha256 and a different seed giving a
genuinely different 7.200 s render; **Ryan's ranking of the listening set, his
and recorded verbatim in `bench/05/listen/RANKING.md`, is Fish s2-pro 1
("Highest quality, most consistent."), Qwen3-TTS 2 ("Excellent quality, voice
characteristics inconsistent from generation to generation."), Kokoro 3
("Overall excellent, less emotive, does not have the cloning.") and CosyVoice 3
4 ("Acceptable quality, samples have some noticeable low fidelity and noise at
times."), with the fifth engine not ranked because its folder was added after
he listened**; on memory, Tier A ran at **0.45** for every Part C and Part D
number after the Fish build agent lowered it from 0.50 at 17:48:31 under the
brief's authorised fallback, Tier A at 0.45 plus Tier B at 0.20 hold about
79 GiB of the 121.63 GiB unified pool and leave about 42 GiB, and since the
three vLLM-Omni TTS engines hold 15.57 GiB (Fish), 12.00 GiB (CosyVoice 3) and
15.32 GiB (Qwen3-TTS) resident with a boot transient that returns 19.6–19.9 GiB
of `MemFree` when one stops, **only one vLLM-Omni TTS engine fits beside the
two tiers at a time** and every pass was run that way, while the fifth engine's
container held **5.89 GiB** in one process for the same weights; and **nothing
in this task goes into `deploy/`**.

### Open questions

Not recommendations; each is a thing this task did not settle.

- **Fish's RTF against the untested recipe.** 2.14 (`rtf_gen` 2.02) is the
  quiet-box number for the shipped default. Whether
  `fish_qwen3_omni_high_concurrency_single_gpu.yaml`'s `extra:` block —
  `fish_speech_dac_dtype: fp16` above all, against the float32 codec this box
  ran — moves it on GB10 is untested; its 0.72 + 0.18 memory fractions are
  unusable beside the two tiers but the `extra:` block is independent of them
  (`bench/05/runs/fish-util/README.md` §3).
- **`chunk_size` on the fifth engine.** faster-qwen3-tts shipped at
  `chunk_size: 12` codec frames = 960 ms, which is the whole of its 0.792 s
  first audio against PICK B's 0.190 s on identical weights. It is a per-voice
  field the engine exposes and the packaging repo's own v2 changelog once set
  to 4; it was not touched, because tuning beyond an engine's documented
  standard configuration is out of this brief's scope.
- **Per-request `instruct` in a newer faster-qwen3-tts build.** The v6.9
  feature exists in the repo and in no published image; `emotion_control =
  "none"` is a property of the 2026-06-26 image, not of the runtime. Building
  one locally from the current checkout (a 40-line Dockerfile) would settle it.
- **Whether Tier A at 0.50 would have worked with the other levers.** It was
  dropped to 0.45 at attempt 4, and attempt 4 still failed; the two levers that
  did the remaining work — `posix_fadvise(POSIX_FADV_DONTNEED)` on the
  checkpoints and `MAX_MODEL_LEN=4096` — came afterwards. Nothing here proves
  0.50 would fail with those in place. Testing it costs one Tier A restart.
- **The SGLang SM121 allowlist upstream.** `sglang-omni` keys its allowlist on
  the un-aliased `121` while its own issue #1205 records FlashInfer already
  aliasing SM121 → SM120, so this looks like a one-line gap rather than a
  kernel gap. Whether upstream will add `121` is not this box's question, and
  patching a third-party package is outside "documented standard
  configuration".

## Acceptance

Against `docs/tasks/05-tts-bakeoff.md` § Acceptance, four bullets as written.

**1. "The manifest, both instruments and the floor measurement exist." —
PASS.**
`bench/05/text/manifest.tsv`, 40 items (25 neutral, 15 emotive, 701 words),
regenerated deterministically by `bench/05/text/make_text.py --check` at seed
20260905 (reports `identical`). Fidelity: `bench/05/fidelity.py`, NeMo
TitaNet-L `nvidia/speakerverification_en_titanet_large@0dc382f40121a5fbd34db10a2bb04d826c2be6a8`,
self-test `bench/05/logs/fidelity-selftest.log` — reference vs itself 1.0000,
same speaker different chapter 0.9147, **floor (a different male speaker)
0.1424**. Intelligibility: `bench/05/intelligibility.py` through the task 04
adapter `bench/04/adapters/nemo_speech_tdt.py` and scored by `bench/04/wer.py`
unmodified, self-test `bench/05/logs/intelligibility-selftest.log`, WER 1.52 %
on three LibriSpeech clips; the tag-spoken detector was checked both ways
(clean text → 0 flagged; voiced tags → items 28, 30, 40 flagged),
`bench/05/logs/tags-spoken-check.txt`. The floor
carried into every engine row is **+0.118**, the `ref/voice.wav` ↔
`ref/other-7021.wav` cosine (`bench/05/runs/<engine>/fidelity.summary.json`).
`bench/04/` was not modified.

**2. "Every candidate has a scoping entry and a build result, pass or fail
with the error verbatim; every engine that runs has its listening folder
complete, its row in the table, and both instrument columns." — PASS.**
Scoping: `bench/05/scoping.md` (Kokoro §1, Fish §2, the 22-engine field §3.2,
the two picks §4, and § "Fifth engine: faster-qwen3-tts") plus
`bench/05/scoping-fish-sglang.md` for the SGLang path, and
`bench/05/fidelity-scoping.md` for the instrument. Build results:
`bench/05/engines/{kokoro,fish_omni,cosyvoice,qwen3_tts,qwen3_tts_fq}/BUILD.md`,
all five **pass**, with every failure quoted verbatim in the results file
§C.2 — Kokoro's cuDNN `dlopen`, Fish's `ModuleNotFoundError: No module named
'fish_speech'`, its 0.10 GiB KV shortfall, its three
`torch.AcceleratorError: CUDA error: out of memory` stage-1 forks, CosyVoice's
`ImportError: … requires the 's3tokenizer' package`, Qwen3-TTS's memory
deferral and its `FileNotFoundError: … 'ninja'`, and the fifth engine's
`can't open file '/config/run_server.py'`. Listening folders: five, **40 WAV
each with identical names** (`bench/05/listen/{kokoro,fish_omni,cosyvoice,qwen3_tts,qwen3_tts_fq}/`),
indexed by `bench/05/listen/INDEX.md` with a per-engine notes block for each.
Table: `bench/05/runs/TABLE.md`, five columns including Ryan's ranking row.
Both instrument columns present for all five —
`bench/05/runs/<engine>/fidelity.csv` + `.summary.json` and
`bench/05/runs/<engine>/intelligibility/{hyps.tsv,per_utt.csv,tags_spoken.csv,summary.json}`.

**3. "Part D has its sentences for both engines, or for one with the reason." —
PASS, both engines.**
Four sentences, two per engine, in `## Part D` above and in
`bench/05/runs/partD/SUMMARY.md`: Fish s2-pro end of prompt → first audio p50
3.099 s loaded / 3.321 s idle, TTFT 0.646 s against 0.700 s (−7.8 %) and
decode 10.391 → 6.264 tok/s (−39.7 %); Qwen3-TTS 2.939 s / 2.657 s, TTFT
0.695 s against 0.697 s (−0.4 %) and decode 10.199 → 7.180 tok/s (−29.6 %).
60 turns over six arms, **0 errors, 0 missed `done`**, both tiers `/health`
200 in all twelve `box-before.txt` / `box-after.txt` records and never
signalled. Raw: `bench/05/runs/partD/{fish_omni,qwen3_tts}/{with-load,idle,no-tts-with-load}/`.

**4. "Part E is written and `bench/05/README.md` says how to reproduce." —
PASS.** `## Part E: facts` above; `bench/05/README.md` carries a command for
every row — the harness and `run_pass.sh` for the five Part C passes,
`run_part_d.sh` and `turn.py` for Part D, and pointers to the fifth engine,
both Part D addenda, the ranking and the SGLang scoping note.

### Amendments to the brief, and where they are recorded

Four pieces of work in this results file were **not in the brief as written**;
they were added by the planning session while the task was running, the same
way task 04's Part F was amended, and they are marked as amendments rather
than as brief requirements:

| amendment | where |
|---|---|
| **The fifth engine**, faster-qwen3-tts on the same weights as PICK B — the brief's "more than two candidates" is out of scope, so this is a runtime row, not a third candidate | `## Part C` § "Fifth engine", `scoping.md` § "Fifth engine", `engines/qwen3_tts_fq/`, `runs/qwen3_tts_fq/`, `listen/qwen3_tts_fq/`, column 5 of `runs/TABLE.md` |
| **Addendum (A)**, Qwen3-TTS render drift and whether `seed` fixes it | `## Part D` addendum (A), `bench/05/runs/drift/README.md`, `runs/drift/qwen3_tts/`; the matching container-runtime test is `runs/drift/qwen3_tts_fq/README.md` |
| **Addendum (B)**, what bounds Fish's RTF ≈ 2.1 | `## Part D` addendum (B), `bench/05/runs/fish-util/README.md` |
| **The SGLang scoping note** for Fish S2 on `sglang-omni` | `bench/05/scoping-fish-sglang.md` — scoping only, nothing pulled, built, run or changed on this box |

All four are observation or scoping. Nothing was tuned for any of them, no
Part C or Part D number was re-measured, and no tier was signalled.

### Ryan's parts

| item | status |
|---|---|
| **Rank the listening set** | **Received.** `bench/05/listen/RANKING.md`, given 2026-09-05 after listening to the four folders that existed then; folded verbatim into the "Ryan's ranking" row of `bench/05/runs/TABLE.md`. Fish 1, Qwen3-TTS 2, Kokoro 3, CosyVoice 3 4; `qwen3_tts_fq` unranked, its folder having been added afterwards. |
| **The cloned-voice reference clip into `bench/05/ref/`** | **Received**, as `ref/voice.wav` + `ref/voice.txt` (24 kHz mono PCM16, 9.68 s, sha256 `3833d22d5f5ca8f6…`), copied 2026-09-05 from RRRobot `cortex/engines/fish-s2/ref/` @ 60f97ac — the clip the RRRobot stack already uploads to Fish as `sohee`. **Every engine in Part C cloned it** and every fidelity column in the table is against it. It arrived after Part A was written, so `bench/05/ref/README.md` still describes the LibriSpeech stand-in and a `ref-ryan.wav` drop path; the stand-in column is kept for Kokoro only (`listen/INDEX.md`, the kokoro addendum). |
| **Rotate the worker's messaging token** | **Ryan's, and not observable from this box.** Nothing in this task read, wrote or needed a token; no secret was committed. |
| **28 V adapter, QSFP check, bare-board weighing, wall meter** | **Open**, and explicitly not part of this task (`docs/tasks/05-tts-bakeoff.md` § "Ryan's parts"). None was touched. |

### Findings for other briefs

- **vLLM-Omni 0.28.0 is a TTS multi-tool with native Fish support.** It ships
  first-class `/v1/audio/speech` adapters and tuned two-stage deploy YAMLs for
  18 TTS models, so an engine it already serves costs "download the weights"
  and near-zero adapter work. Both candidates were picked on that basis
  (`scoping.md` §4).
- **vLLM-Omni declares no `vllm` pin at all; the blocker is
  `transformers<5.15`** against Tier A's 5.16.1, which is why it needs its own
  venv and not because of a vLLM version clash (`scoping.md` correction 7).
- **The fa3-fwd / sm_121 hazard did not fire**, on either pick and for two
  different reasons: CosyVoice 3 has a DiT and a platform-default selector
  sends it to `CUDNN_ATTN` *ahead of* the FA4→FA3 fallback; Qwen3-TTS never
  enters a diffusion path. The `fa3_fwd` wheel is installed, is Hopper-only
  (sm_80 + sm_90a SASS, no PTX) and is never called. This was the scoping's
  "single most load-bearing finding" and it was wrong.
- **Third-CUDA-context creation is the real memory hazard, and page cache does
  not help it.** vLLM-Omni forks stage 1 only after stage 0 has loaded and
  captured graphs, and stage 1 sees whatever `MemFree` is at that instant:
  `MemAvailable` was 2–3× `MemFree` in every failing case. The lever that
  worked was `posix_fadvise(POSIX_FADV_DONTNEED)` on the checkpoints — one
  pass took `MemFree` 4.7 → 39.2 GiB with `Cached` 36.4 → 2.0 GiB. Any unit
  file that starts a TTS engine concurrently with the tiers will hit
  `torch.AcceleratorError: CUDA error: out of memory` rather than a clean
  failure, so sequential start with a readiness gate is a requirement.
- **One TTS engine at a time.** Tier A 0.45 + Tier B 0.20 leave ~42 GiB; the
  vLLM-Omni TTS engines are 12.00–15.57 GiB resident with a 19.6–19.9 GiB boot
  transient. Two do not fit, and the shipped YAMLs each ask for 0.60–0.70 of
  the device on their own.
- **The Fish tag syntax is `[square brackets]`, free text, not
  `(parentheses)` and not a closed enum.** RRRobot has an 11-name closed set
  the LLM emits (`[EMOTION:happy]`, stripped before TTS) and an open
  bracketed-cue channel that does reach the voice
  (`cortex/engines/streaming_tts.py:151-163`, `:174`). Any brief that talks
  about "the tags" means the second one (`bench/05/text/README.md`).
- **A whole class of adapter bug: PCM stream boundaries and per-sentence
  concurrency.** A socket read is not a sample boundary — `read1()` split a
  PCM16 sample across reads and one dropped byte turned the rest of an
  utterance into full-scale noise; and one worker thread per sentence
  interleaves two sentences' chunks, which no gateway can play. Fish's WER
  went **65.19 % → 26.53 % → 0.71 %** across three passes with no change to
  the engine, the server or the text
  (`bench/05/logs/partC/adapter-fixes.diff`). Both would have invalidated
  every engine's listening folder, and the second one also made RTF look
  *better* than it was.
- **Kokoro / ONNX Runtime arm64 traps.** `kokoro-onnx` unconditionally depends
  on the **CPU** `onnxruntime` and offers the GPU wheel only under a
  `platform_machine == 'x86_64'` extra, and both distributions install the same
  package directory so the last writer wins — the GPU wheel was installed and
  the CUDA provider was still absent; the fix is
  `onnxruntime-gpu[cuda,cudnn]`. `espeak-ng` is not on this box and installing
  it needs `sudo`; it was not needed, because `espeakng-loader` ships the
  library and its data as an aarch64 wheel. The HF repo publishes 55 raw
  voice files where the client wants one npz, so the voice pack is a derived
  artefact regenerated from the pinned revision.
- **CosyVoice 3 instruct truncation is an upstream bug worth reporting.**
  vLLM-Omni's port puts `instruct + <|endofprompt|>` in the prompt-text slot
  but, unlike upstream's `frontend_instruct2`, does not delete
  `llm_prompt_speech_token` — so the literal upstream shape truncates
  (1.32–1.68 s of audio for a ~5.5 s sentence). The adapter's
  `instruct_mode="prefix"` avoids it (`engines/cosyvoice/BUILD.md` §7).
  Booting CosyVoice 3 also pulls an **unpinned** 634 MB fp16 ONNX from a
  personal HF account, and `s3tokenizer` fetches its own 969 MB checkpoint.
- **A published container image can lag its own changelog by four versions.**
  `martinb78/faster-qwen3-tts-dgx-spark:latest` was pushed 2026-06-26 against
  a changelog running to v6.10 (2026-08-18); the patch that would add
  per-request `instruct` is applied at *image build* time, so a current
  checkout does not update a pulled image. Read the served request model out
  of the container (`GET /openapi.json`), do not trust the README. `:latest`
  and `:latest-streaming` are the same digest.

### Follow-ups for the next brief

1. **The engine decision is Ryan's ranking plus the numbers, and the two
   disagree on latency.** Fish is ranked 1 and is the only engine here that
   cannot keep up with its own output (RTF 2.14, 21.6 s of tail after the last
   token, every one of 40 items underran); Qwen3-TTS is ranked 2, meets 250 ms
   standing alone and has a 5.0 s tail. Whichever is chosen, the choice needs
   a statement about the tail.
2. **The five open questions above** — the untested Fish recipe, the fifth
   engine's `chunk_size`, a v6.8+ image, Tier A at 0.50 with the other levers,
   and the SGLang allowlist — are each a small, bounded experiment. None is a
   tuning campaign.
3. **`--kv-cache-memory` is the cheapest memory in the task and was not
   taken**: CosyVoice 3 spends 5.8 of 12.0 GiB on KV sized for 247× the
   concurrency it will see, Qwen3-TTS 7.78 of 15.32 GiB for 17.79×. Tuning
   comes after the baseline, and the baseline is now recorded.
4. **`deploy/` inherits two hard constraints from this task** — sequential
   start with a readiness gate, and one resident TTS engine with its memory
   fraction pinned per unit. Nothing was written to `deploy/` here.
5. **The listening set is not normalised and does not need to be**: no folder
   has a clipping item (`bench/05/listen/levels.tsv`, five folders, 40 items
   each).
6. **Left in Part C**: `adapters/__init__.py` still carries the
   `<candidate1>` / `<candidate2>` placeholders and has no alias entries for
   `cosyvoice`, `qwen3_tts` or `qwen3_tts_fq` — all resolve by module name, so
   every command in this file works as written.
