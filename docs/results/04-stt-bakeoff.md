# Task 04 results: the STT bake-off

Brief: `docs/tasks/04-stt-bakeoff.md`.
Box: `gx10-1` (DGX OS / Ubuntu 24.04.4 LTS arm64, NVIDIA GB10).
Date: 2026-09-05.
Raw output, scripts and logs: `bench/04/`.

## Preconditions

Done 2026-09-05 05:53:51–05:58:40 UTC (the box's clock is UTC). Raw record with
every command, its output and its timestamp: **`bench/04/logs/preconditions.md`**,
which cites the nine verbatim capture files beside it — `versions.txt`,
`box-before.txt`, `tier-a-dryrun-step7-nospec.txt`, `restart_tier_a.sh`,
`tier-a-restart-step7-nospec.txt`, `vllm-a-step7-nospec.log`, `warmup.txt`,
`completions.txt`, `box-after.txt`. Nothing needed `sudo`; the system Python was
never used; the only process signalled was the old Tier A's, by PID.

### Versions

`bench/04/logs/versions.txt`, 05:53:51. Unchanged from task 03.

| | |
|---|---|
| OS / kernel | Ubuntu 24.04.4 LTS arm64 / `6.17.0-1032-nvidia` |
| driver / GPU / compute cap | `580.173.02` / NVIDIA GB10 / `12.1` |
| CUDA (nvcc) | release 13.0, V13.0.88 |
| venv Python | 3.12.14 (`/home/ryan/venvs/vllm`) |
| torch | `2.13.0+cu130` |
| vLLM | `0.28.0` (fingerprints `vllm-0.28.0-91639efa` on the new Tier A, `vllm-0.28.0-5352e545` on Tier B) |
| Tier A model | `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f` |
| Tier B model | `Qwen/Qwen3.5-4B` @ `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` |

### Box state before

`bench/04/logs/box-before.txt`, 05:54:03, with the old Tier A (PID 2076966,
`STEP=7` + MTP `n=3`, 0.50, up 2 h 04 m) and Tier B (PID 1176880, 0.20, up
7 h 53 m) both serving `/health` 200. Load average 0.15; `free -h` 121 GiB
total, 92 GiB used, 28 GiB available, swap 2.3 GiB of 15 GiB; `nvidia-smi`
38 °C, 9 W, 0 % util, with 58,480 MiB against the old Tier A engine and
19,678 MiB against Tier B.

### The restart

`NO_SPEC=1` was dry-run first, before the running server was touched
(`bench/04/logs/tier-a-dryrun-step7-nospec.txt`): the printed command line
contains no `--speculative-config` and is otherwise byte-identical to task 03's
step 7. The restart itself was driven by a one-line derivation of
`bench/03/restart_tier_a.sh` — `sed` on the hardcoded output directory only,
because task 04 must not write into `bench/03/logs/`; the `diff` is quoted in
`bench/04/logs/preconditions.md` §3 and the derived script is
`bench/04/logs/restart_tier_a.sh`.

```
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
NO_SPEC=1 GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 \
  LOG=bench/04/logs/vllm-a-step7-nospec.log bench/01/vllm/serve.sh
```

| | |
|---|---|
| old Tier A killed | `kill 2076966` at 05:54:28; gone after 2 s; `:8000` free after 2 s |
| `free -h` in the gap | 29 GiB used, 92 GiB available |
| launched | 2026-09-05T05:54:30+00:00 |
| **new Tier A PID** | **2167803** (API server; engine core 2168105) |
| **time to ready** | **201 s** — `/health` 200 at 05:57:51 |
| — weights | model loading 21.34 GiB, 133.86 s |
| — compile | `torch.compile took 8.61 s`, AOT cache hit |
| — engine init | 21.21 s incl. CUDA graph capture (2 s, 0.19 GiB) |
| errors in the server log | none (`grep -inE 'error|traceback|out of memory|cuda error'` empty) |

### KV pool

```
Available KV cache memory: 33.37 GiB
GPU KV cache size: 951,637 tokens, Maximum concurrency for 65,536 tokens per request: 14.52x
```

| | this run | task 03 r8, same configuration |
|---|---|---|
| KV pool | **33.37 GiB** | 33.14 GiB |
| KV pool | **951,637 tokens** | 944,810 tokens |
| max concurrency @ 65,536 tok | **14.52x** | 14.42x |

Within 0.75 % of r8 on every line (KV GiB and concurrency +0.69 %, tokens
+0.72 %). On a unified-memory part the pool is sized
against whatever the box holds at profile time, so drift of that size between
runs of an identical command is expected.

### The two checks the brief asks for

- `tr '\0' '\n' < /proc/2167803/cmdline | grep -c 'speculative-config'` → **0**.
  The running process carries no speculator.
- **No `max_num_scheduled_tokens is set to 2048` line in the server log** — no
  `max_num_scheduled_tokens` line of any kind. The clamp every speculative run
  in tasks 01–02 logged was emitted by the speculative config, and there is
  none. `--max-num-batched-tokens` was not passed (task 03 r7 measured it worse
  on this workload).

### Tier B

Untouched throughout, as the brief requires. PID **1176880**, started
2026-09-04 22:00:35, `--gpu-memory-utilization 0.20`, `STEP=7`. `/health` 200
before the kill, after `/health` on Tier A, and at the end of the sequence.
Tier A's restart did not require restarting it.

### Warm-up and one completion each

`bench/04/logs/warmup.txt` (05:58:06–05:58:23), `bench/01/warmup.py` against
both tiers, all six requests 200:

| | interactive 16k | small | scene image |
|---|---|---|---|
| Tier A | 9.80 s, 15,352 → 32 tok | 0.74 s, 18 → 8 tok | 2.84 s, 1,041 → 24 tok |
| Tier B | 2.17 s, 15,352 → 32 tok | 0.41 s, 18 → 8 tok | 1.26 s, 1,041 → 24 tok |

`bench/04/logs/completions.txt` (05:58:31), one 8-token completion each,
`temperature 0.0`, `enable_thinking: false`:

| tier | content | `usage` | wall |
|---|---|---|---|
| A (`tier-a`, :8000) | `Hello!` | prompt 19, completion 3, total 22, `cached_tokens` 0 | 0.304 s |
| B (`tier-b`, :8004) | `Hello!` | prompt 19, completion 3, total 22, `cached_tokens` 0 | 0.244 s |

### Box state after — what the STT engines get

`bench/04/logs/box-after.txt`, 05:58:40, both engines up, warmed and healthy,
box otherwise idle (99.5 % id, load 1.04 decaying from the restart), GB10 at
44 °C / 10 W / 0 % util.

```
               total        used        free      shared  buff/cache   available
Mem:           121Gi        89Gi       2.0Gi       313Mi        31Gi        31Gi
Swap:           15Gi       4.4Gi        11Gi
```

**About 31 GiB of host memory is available to the STT engines with both LLM
tiers up and warm** (`top` agrees: 32,542 MiB avail Mem). That is a few GiB
more than the 28 GiB task 03 Part D recorded (`bench/03/logs/partD-box-final.txt`;
the brief's precondition rounds it to ~27 GiB, which is that capture's
`buff/cache` column), because the no-speculator engine gives the draft head's
budget back. Two caveats to carry into Part C:

- Free RAM is 2.0 GiB and 31 GiB sits in buff/cache, so "31 GiB available" is
  reclaimable page cache, not idle RAM. **Swap grew 2.3 → 4.4 GiB across the
  restart.** Record `free -h` including swap alongside every engine's load.
- `nvidia-smi` charges 57,865 MiB to Tier A's engine core and 19,678 MiB to
  Tier B's: 77,543 MiB = **75.7 GiB** of the 121.63 GiB unified pool is committed
  before any STT engine starts.

### `deploy/tier-a-vllm.service`

Updated to this configuration, **still a draft** — `systemctl` was not run
against it; this session has no sudo, and installing it would take `:8000` from
the server the rest of task 04 measures against.

- `ExecStart` is now verbatim what `NO_SPEC=1 GPU_MEM_UTIL=0.50 STEP=7
  bench/01/vllm/serve.sh` prints: the `--speculative-config` line is gone,
  every other flag unchanged and in the same order. As in the Tier B unit the
  command is transcribed rather than invoked through `serve.sh`, so the unit
  has no dependency on the repo working tree; a new header block names
  `serve.sh` as the source of truth for what it should say.
- A header block cites `REWRITE-PLAN.md` decision 16 and
  `docs/tasks/04-stt-bakeoff.md` for the reason, and records this run
  (PID 2167803, 201 s, 33.37 GiB / 951,637 tokens / 14.52x).
- The `SPECULATIVE DECODING: DFlash2` block, which described an `ExecStart`
  that no longer exists, is marked superseded and kept only as the history that
  would have to be re-argued to reopen the decision; the 3.6 GB DFlash2
  pre-seed is marked no longer needed.
- The task 03 Part C block, which said "nothing below was changed by task 03"
  and labelled DFlash2 "= this ExecStart", now labels r8 (no speculator) as
  this ExecStart.
- `Environment=` is unchanged (`HF_HUB_OFFLINE`, `HF_HOME`, `PATH`): nothing in
  the no-speculator command needs a new one.
- The `TimeoutStartSec` and `OOMScoreAdjust` comments are corrected to this
  configuration's measured cold start and KV pool.

## Part A: corpus

Done 2026-09-05 05:53:43–05:59:50 UTC (the box's clock is UTC). Full record
with every command, its wall time and its output:
**`bench/04/corpus/CORPUS.md`**, which cites ten verbatim captures in
`bench/04/corpus/logs/` — `download.txt`, `sha256-archive.txt`, `extract.txt`,
`select.txt`, `audio-tools.txt`, `torchaudio-crosscheck.txt`, `convert.txt`,
`verify.txt`, `wer-selftest.txt`, `wer-endtoend.txt`. How to reproduce it:
`bench/04/corpus/README.md`. Nothing was installed, no `sudo`, no venv written
to; Part A is system `python3` 3.12.3 and the standard library only.

The audio is outside the repo, under `~/corpora/librispeech/`, and is not
committed. What is committed is the manifest, the three scripts and the two
markdown files.

### Source

| | |
|---|---|
| corpus | LibriSpeech `test-clean`, CC BY 4.0, 16 kHz mono FLAC |
| URL | `https://www.openslr.org/resources/12/test-clean.tar.gz` |
| archive SHA-256 | `39fde525e59672dc6d1551919b1478f724438a95aa55f874b576be21967e6c23` |
| archive size | 346,663,984 bytes |
| download | `curl -fL --retry 3 -o ~/corpora/librispeech/test-clean.tar.gz <url>`, **24.83 s** wall, 13.3 MiB/s, 05:53:43–05:54:08 |
| extract | `tar -xzf test-clean.tar.gz --strip-components=1 -C ~/corpora/librispeech`, **1.45 s**, 05:54:55 |
| extracted | 2620 utterances, 40 speakers, 5.40 h, 357 MB at `~/corpora/librispeech/test-clean/` |

The SHA-256 is recorded as observed: OpenSLR's index publishes an MD5 for this
archive, not a SHA-256, so there is no upstream SHA-256 to compare against and
no such comparison was captured.

### Selection

`bench/04/corpus/select.py`, standard library only, run at 05:55:58, **0.055 s**
wall for all 2620 files.

- **Seed `20260905`** (`random.Random(seed)`), which is the script's default.
- Durations come from the FLAC **STREAMINFO metadata header** parsed in pure
  Python — sample rate (20 bits) and total sample count (36 bits) out of bytes
  10..17 of the 34-byte block. No decoding, no external library. All 2620 files
  report 16000 Hz mono, so no resampling question arises.
- Stratified across speakers: 200 / 40 divides exactly, so **all 40 speakers
  are represented with exactly 5 utterances each**, drawn with `rng.sample`
  across all of that speaker's chapters. The 200 rows span 78 speaker-chapter
  pairs.
- **Rejection resampling**: the whole draw is redrawn until the total duration
  lands in 20–30 min. On this seed the first attempt landed at 27.97 min and
  was accepted, so the loop never fired; it is in the script because acceptance
  is a property of the seed.

The draw is a pure function of the seed, `n`, the window and the file set:
re-running `select.py` reproduces the committed ids exactly.

### Duration distribution

Full set, 200 utterances, total **1678.39 s = 27.97 min** (inside the 20–30 min
window the brief asks for):

| | min | p50 | mean | p95 | max |
|---|---|---|---|---|---|
| full set (200) | 1.42 s | 6.58 s | 8.39 s | 17.96 s | 28.41 s |
| under-8 s subset (119) | 1.42 s | 4.72 s | 4.78 s | 7.83 s | 7.97 s |

Histogram, 2 s bins, full set:

```
  0 -  2 s    7  #######
  2 -  4 s   33  #################################
  4 -  6 s   49  #################################################
  6 -  8 s   30  ##############################
  8 - 10 s   18  ##################
 10 - 12 s   20  ####################
 12 - 14 s   11  ###########
 14 - 16 s    8  ########
 16 - 18 s   14  ##############
 18 - 20 s    3  ###
 20 - 22 s    3  ###
 22 - 24 s    2  ##
 24 - 26 s    0
 26 - 28 s    0
 28 - 30 s    2  ##
```

For scale, the whole `test-clean` split is 19452.48 s: min 1.28 s, p50 5.79 s,
mean 7.42 s, p95 17.88 s, max 34.95 s. The selection's mean sits about 1 s
above the corpus mean, the ordinary variance of a 200-draw, and that is what
put the total at 27.97 rather than 24.7 min.

### The under-8 s subset

The robot's own utterances are 1 to 8 s, so `manifest.tsv` carries an
`under_8s` column, `1` where `duration_s < 8.0`. **119 of 200 utterances,
569.39 s = 9.49 min, 1522 reference words.** Every metric in this task is
reported on both sets; `wer.py --subset under_8s` is how.

### Conversion: no ffmpeg, no sox, no working torchaudio

This is the finding of Part A that reaches beyond Part A.

```
$ which ffmpeg sox flac; echo exit=$?
exit=1                    <- no output; none of the three is installed
```

`dpkg -l` has only the libraries: `libsndfile1 1.2.2-1ubuntu5.24.04.1` and
`libflac12t64 1.4.3+ds-2.1ubuntu2`. The brief's named fallback was the
`/home/ryan/venvs/vllm` interpreter with `soundfile` or `torchaudio`:
`soundfile` is **absent**, `torchaudio` is present at **2.11.0+cu130** and
**cannot decode anything on this box** — `torchaudio.load` routes through
torchcodec, which needs FFmpeg's shared libraries, and every version it tries
fails the same way (`logs/torchaudio-crosscheck.txt`):

```
RuntimeError: Could not load libtorchcodec.
  FFmpeg version 9: OSError: libavutil.so.61: cannot open shared object file: No such file or directory
  FFmpeg version 8: OSError: libavutil.so.60: ...   (7, 6, 5, 4 likewise)
RuntimeError: Failed to create AudioDecoder for .../1089-134686-0000.flac
```

So the brief's whole fallback chain has no working link here, and installing
one was out of Part A's scope. **Parts B and C should assume it: any engine
that loads audio through `torchaudio.load` or `soundfile` will hit this same
wall and will need its own decoder, an FFmpeg install, or WAV-only input.**
Part B feeds WAV, which the stdlib `wave` module covers.

What was used instead: **the system `libsndfile.so.1` (libsndfile-1.2.2)
through `ctypes`**, with the stdlib `wave` module writing the output. It is
already installed as a distribution package, it pulls in libFLAC, and nothing
was added to any Python environment.

One command, at 05:57:09:

```
$ python3 bench/04/corpus/flac2wav.py --backend libsndfile
converted 200, already present 0, 200 rows total
audio 1678.39 s (27.97 min), wall 0.22 s, 7541.9x realtime
sha256 column filled in bench/04/corpus/manifest.tsv
real 0m0.259s
```

200 WAVs, 16 kHz / mono / PCM16, 52 MB, into `~/corpora/librispeech/wav/`.
LibriSpeech is already 16 kHz mono 16-bit, so this is a container change, not a
resample; the script refuses anything that is not 16 kHz mono rather than
resampling silently, and checks each written WAV's length against the
manifest's `duration_s` to 1 ms.

**Verified clean at 05:57:50**, `flac2wav.py --verify`, exit 0:

```
verified 200 rows: 0 missing, 0 sha256 mismatches, 0 PCM MD5 mismatches
```

Two independent checks per row: the WAV's SHA-256 against the manifest, and the
MD5 of the WAV's PCM payload against the MD5 of the unencoded audio that the
source FLAC carries in its own STREAMINFO block — which proves the decode was
lossless and that the manifest describes these exact bytes.

### `bench/04/corpus/manifest.tsv`

201 lines (header + 200), 52 KB, tab separated.

| column | |
|---|---|
| `id` | LibriSpeech utterance id, e.g. `1089-134686-0006` |
| `path` | absolute path of the converted WAV, `/home/ryan/corpora/librispeech/wav/<id>.wav` |
| `duration_s` | from the FLAC STREAMINFO header, 3 decimals, verified against the WAV |
| `reference` | the LibriSpeech transcript, uppercase exactly as shipped |
| `sha256` | SHA-256 of the converted WAV |
| `under_8s` | `1` when `duration_s < 8.0`, else `0` |

`select.py` writes `PENDING` in `sha256` and `flac2wav.py` replaces it, so each
script has one job and the manifest stays the single file the rest of the task
reads.

### `bench/04/wer.py`

Standard library only. Every engine's WER goes through this one script.

```
python3 bench/04/wer.py --ref bench/04/corpus/manifest.tsv \
                        --hyp <hyps.jsonl|tsv> --out <per_utt.csv> [--subset under_8s]
```

- **Normalisation**, applied identically to both sides: NFKC, curly quotes to
  ASCII, lower case, **apostrophes deleted** (so `DON'T` and `dont` are one
  word), every other punctuation or symbol character replaced by a space (so
  `well-known` splits on both sides), whitespace collapsed. **Nothing is
  spelled out**: digits stay digits.
- **Alignment**: word-level Levenshtein, unit cost for S, I and D, backtracked
  with a fixed preference — match/substitution, then deletion, then insertion —
  so the split of a given edit distance into S/I/D is deterministic.
- `WER = (S + I + D) / N`, **pooled** over utterances, not the mean of the
  per-utterance rates.
- A reference id with **no** hypothesis is scored as an empty hypothesis, i.e.
  all deletions, and flagged in a `missing_hyp` column, so an engine that
  crashed on some utterances is penalised rather than excused.
- **Hypothesis input**, documented in the module docstring: JSONL with
  `{"id": ..., "text": ...}` (the keys `utt_id`/`utterance_id`/`uid` and
  `hyp`/`hypothesis`/`transcript`/`final`/`final_text` are also accepted, which
  is what `stream_feed.py` writes), or `id<TAB>text` TSV. The format follows the
  extension unless `--hyp-format` overrides.
- Output: a per-utterance CSV (`id, duration_s, under_8s, n_ref, n_hyp, sub,
  ins, del, errors, wer, missing_hyp, ref_norm, hyp_norm`), a summary line with
  S, I, D, N and WER on stdout, and the same line beside the CSV as
  `<out>.summary.txt`.

**Self-test, `wer.py --self-test`, 05:59:33: 14 of 14 checks pass, exit 0**
(`bench/04/corpus/logs/wer-selftest.txt`):

```
case                         S     I     D     N     WER     result
identity                     0     0     0     4     0.0000  PASS
one substitution             1     0     0     4     0.2500  PASS
one insertion                0     1     0     4     0.2500  PASS
one deletion                 0     0     1     4     0.2500  PASS
empty hypothesis             0     0     4     4     1.0000  PASS
all three at once            1     1     0     5     0.4000  PASS
punctuation and case         0     0     0     4     0.0000  PASS
hyphen splits both sides     0     0     0     4     0.0000  PASS
whitespace collapse          0     0     0     4     0.0000  PASS
digits are not spelled out   1     0     1     2     1.0000  PASS
empty reference, extra words 0     2     0     0     n/a     PASS

pooled over cases 1-5: SUMMARY subset=selftest utts=5 N=20 S=1 I=1 D=5 errors=7 WER=0.3500 (35.00%)  PASS
missing hypothesis scores as 3 deletions of 3, flagged=1  PASS
--subset under_8s keeps 1 of 2 rows, N=2, S=0  PASS
0 of 14 checks failed
```

`punctuation and case` is `DON'T STOP, HE SAID.` against `dont stop he said`;
`digits are not spelled out` is `TWENTY TWO` against `22`, scoring 1
substitution and 1 deletion, the deliberate consequence of "spell out nothing".

**End to end over the real manifest**, 05:59:50
(`bench/04/corpus/logs/wer-endtoend.txt`), with two synthetic hypothesis files —
a perfect one in JSONL and a damaged one in TSV that substitutes, inserts and
deletes words and omits 20 utterances entirely:

| hyp | subset | utts | N | S | I | D | WER |
|---|---|---|---|---|---|---|---|
| perfect (JSONL) | full | 200 | 4358 | 0 | 0 | 0 | 0.00% |
| perfect (JSONL) | under_8s | 119 | 1522 | 0 | 0 | 0 | 0.00% |
| damaged, 20 utts missing (TSV) | full | 200 | 4358 | 62 | 18 | 452 | 12.21% |
| damaged, 20 utts missing (TSV) | under_8s | 119 | 1522 | 37 | 10 | 159 | 13.53% |

The perfect run at 0.00% is the check that the manifest's references round-trip
through the normaliser; the damaged run shows the 20 missing utterances landing
as deletions and being counted in the header line. Those two files were written
to a scratch directory and are not committed — they prove the plumbing, they
are not a result about any engine.

**The reference word counts every engine's row must match: N = 4358 on the full
set, N = 1522 on the under-8 s subset.** A run reporting a different N scored a
different manifest.

### Acceptance for Part A

| brief asks | state |
|---|---|
| archive SHA-256, download command, time recorded | yes, `CORPUS.md` §1 |
| `manifest.tsv`, 200 utterances, seeded draw across speakers | yes, seed `20260905`, 40/40 speakers, 5 each |
| columns `id`, `path`, `duration_s`, `reference` | yes, plus `sha256` and `under_8s` |
| total duration 20–30 min | 27.97 min |
| duration distribution noted | yes, table and 2 s histogram above |
| under-8 s subset marked | yes, `under_8s` column, 119 rows, 9.49 min |
| converted to 16 kHz PCM16 mono WAV with one recorded command | yes, `flac2wav.py --backend libsndfile`; ffmpeg, sox and the venv's torchaudio all unavailable, recorded above |
| checksums of the converted files in the manifest | yes, `sha256` column, re-verified against the FLACs' own PCM MD5 |
| `bench/04/wer.py`, stdlib, S/I/D, WER, per-utterance CSV | yes, self-test 14/14 |

## Part B: streaming harness

Written 2026-09-05 05:58–06:05 UTC. Standard library only, system `python3`
3.12.3; nothing was installed and no engine is needed to run or validate it.
How to reproduce every command below: `bench/04/README.md`.

### What was written

| file | what it is |
|---|---|
| `bench/04/stream_feed.py` | the harness: reads the Part A manifest, feeds each WAV to one engine adapter in real time, records every event with monotonic timestamps, writes `utterances.jsonl`, `summary.json` and `hyps.tsv`. |
| `bench/04/adapters/base.py` | the adapter contract, executable: `Adapter` (`load`, `open`, `feed`, `end_of_speech`, `events`, `close`, `shutdown`) and `BatchAdapter` for engines with no streaming API. |
| `bench/04/adapters/mock.py` | the no-engine adapter behind `--dry-run`: echoes the manifest reference on a schedule of fake delays, so every latency the harness reports is a number known in advance. |
| `bench/04/adapters/__init__.py` | the alias table and the expected module names — `mock`, `parakeet_cpp`, `nemo_cache_aware`, `onnx_sherpa`, `ctranslate2_whisper`. No engine import lives here. |
| `bench/04/adapters/README-adapters.md` | the prose contract for the engine agents: the five methods, the event shape, the rules (lazy import, non-blocking `feed`/`events`, stamp `wall_s` yourself, raise on failure), the batch-only path, and what to check in `summary.json` before believing a number. |
| `bench/04/gpu_sample.sh` | task 02's 1 Hz sampler, **byte-identical** — `diff bench/02/gpu_sample.sh bench/04/gpu_sample.sh` is empty, SHA-256 `1759256010bc105539332e4c8974496389f5173cf1f79fbc2afb7cc9ce226447` on both. |
| `bench/04/run_pass.sh` | one pass end to end: `free -h` before, sampler on, `stream_feed.py`, sampler off, `free -h` after, `wer.py` on the full set and on the under-8 s subset, `pass-summary.txt`. |
| `bench/04/README.md` | harness and `run_pass.sh` usage, the metric definitions, the adapter contract in brief, and the empty per-engine sections Part C fills in. |

Options: `--engine NAME`, `--manifest TSV`, `--limit N`, `--subset under_8s`,
`--gap S` (default 1.0), `--out DIR`, `--hyp-out TSV`, `--hyp-no-header`,
`--chunk-ms 80`, `--poll-ms 5`, `--final-timeout 30`, `--adapter-opt K=V`
(repeatable), `--wav-root DIR`, `--note TEXT`, `--metrics-only PATH`,
`--dry-run`, `--quiet`.

The engine client is imported **lazily, inside the adapter**, so a missing or
broken engine breaks exactly one `--engine` and never `--dry-run`. Part A's
finding that neither ffmpeg, sox nor a working `torchaudio` exists on this box
is designed around rather than worked around: the harness reads WAV with the
stdlib `wave` module and decodes nothing.

### How the audio is fed

80 ms PCM16 mono chunks at wall-clock pace: **the chunk whose last sample is at
audio time `t` is handed to the adapter at feed start + `t`**, which is when a
microphone would have produced it, so a 5 s utterance takes 5 s to feed and end
of speech lands one chunk after the audio ends, not before. One clock
throughout, `time.monotonic()`; every wall time in the JSONL is seconds since
that utterance's feed start. Between chunks the harness drains the adapter's
events every 5 ms, so an event the adapter did not stamp itself is stamped
within 5 ms of arriving. Utterances run one at a time with a 1 s gap
(`--gap`), so a 200-row pass is about 25–35 minutes.

Every run reports its own pacing error, `metrics.pacing.feed_overrun_s` (feed
wall minus audio seconds) and `chunk_late_s` per utterance, so a run where the
harness itself was late says so instead of charging the delay to the engine.

### The metric definitions

Verbatim from `docs/tasks/04-stt-bakeoff.md`, Part B:

> Derives: partial latency = wall time of a partial minus the wall time at
> which the audio it covers had been fed (p50, p95 across all partials); final
> latency = final transcript wall time minus end of speech (p50, p95); EOU
> latency = engine EOU event minus end of speech, if the engine has one; and
> the final transcript for WER.

with "end of speech" as the brief defines it: **the wall time the last audio
chunk was sent**.

As implemented:

- **partial latency** — for each partial, the audio it covers is the adapter's
  `audio_time_s`; the harness knows the wall time at which that much audio had
  been fed (the send time of the chunk that carried it) and subtracts. When an
  engine does not report what a partial covers, the harness charges the partial
  to the last chunk it had sent when the partial arrived and marks the event
  `"audio_time_source": "harness"` — that is the **optimistic** reading, and
  the JSONL says so per event rather than hiding it. p50 and p95 pool **every
  partial of every utterance**.
- **final latency** — the final's wall time minus end of speech, one sample per
  utterance, p50 and p95 across utterances.
- **EOU latency** — the engine's own end-of-utterance or endpoint event minus
  end of speech, first EOU per utterance, p50 and p95. It is the engine's own
  signal only: the harness never synthesises one from the fact that it stopped
  feeding.
- **`"n/a"`, never zero** — a batch-only adapter (`streaming = False`) buffers
  in `feed()` and produces only a final at end of speech, and every partial
  metric in its summary is the string `"n/a"`. An engine that emits no EOU
  event gets `"n/a"` for the EOU metrics the same way. `summary.json` also
  carries `emits_eou_declared` beside `eou_seen`, so an adapter that claims an
  EOU signal and never emits one is visible.
- p50 and p95 are **linear-interpolated percentiles**, the same `pct()` as
  `bench/03/loadgen.py`, so task 04's percentiles are the same statistic as
  tasks 02 and 03's.
- The **final transcript** is what `hyps.tsv` carries (`id<TAB>hyp`, header
  line, one row per manifest row attempted) and therefore what `wer.py` scores.
  An utterance that errored or timed out contributes an empty hypothesis, which
  `wer.py` scores as all deletions and flags `missing_hyp` — a crash is
  penalised, not excused.

`--metrics-only PATH` recomputes `summary.json` from an existing
`utterances.jsonl` with no engine loaded, so a metric can be corrected after a
30-minute pass without rerunning it.

### The per-utterance record

One JSONL line per utterance, schema `bench04-stream-utterance/1`: the manifest
row (`id`, `path`, `duration_s`, `reference`, `under_8s`), `started_iso`,
`sample_rate`, `chunk_ms`, `n_chunks`, `audio_s`, `feed_start_monotonic_s` with
`feed_start_wall_s: 0.0`, `end_of_speech_wall_s`, `feed_overrun_s`,
`chunk_late_s` (p50/p95/max), then `events[]` — each with `type`, `text`,
`wall_s`, `wall_stamped_by`, `audio_time_s`, `audio_time_source`,
`audio_covered_wall_s` and its `latency_s` — and the derived
`partial_latency_s[]`, `final_text`, `final_wall_s`, `final_latency_s`,
`eou_wall_s`, `eou_latency_s`, `n_partials`, `timed_out`, `error`,
`error_stage`. Any extra key an adapter puts on an event (confidence, the raw
engine payload) is copied through untouched.

One event, from the validation run below, showing exactly what the partial
latency is the difference of:

```json
{"type": "partial", "text": "turn to your left", "wall_s": 0.600799,
 "wall_stamped_by": "adapter", "audio_time_s": 0.48,
 "audio_time_source": "adapter", "audio_covered_wall_s": 0.480119,
 "latency_s": 0.12068}
```

### Dry-run validation

No engine was involved in any of this. The synthetic corpus it ran against was
five tone WAVs (1.0, 1.6, 2.4, 3.0 and 8.5 s, 16 kHz mono PCM16) written with
the stdlib `wave` module under `bench/04/tmp-selftest/`, with made-up robot
references and a Part A-shaped manifest; **the directory was deleted after the
run** — it was a fixture, not a result.

**1. Real-time pacing, the JSONL, and the metrics.**

```
$ python3 bench/04/stream_feed.py --dry-run --manifest bench/04/tmp-selftest/manifest.tsv \
      --limit 5 --out bench/04/tmp-selftest/run-dry
[2026-09-05T05:59:10+00:00] engine=mock adapter=adapters/mock.py streaming=True rows=5 subset=all gap=1.0s chunk=80ms
    1/5 st-0001                audio  1.00s feed  1.00s partials   2 final 0.403s eou 0.255s
    2/5 st-0002                audio  1.60s feed  1.60s partials   3 final 0.402s eou 0.254s
    3/5 st-0003                audio  2.40s feed  2.40s partials   5 final 0.400s eou 0.251s
    4/5 st-0004                audio  3.00s feed  3.00s partials   6 final 0.404s eou 0.255s
    5/5 st-0005                audio  8.50s feed  8.50s partials  17 final 0.403s eou 0.253s
engine            mock (adapters/mock.py)
utterances        5 (ok 5, error 0, timed out 0, finals 5, partial events 33)
audio             16.5 s fed, run wall 22.8 s
partial latency   p50 0.121s  p95 0.123s  (n=33, mean 0.121s, max 0.123s)
final latency     p50 0.403s  p95 0.404s  (n=5, mean 0.402s, max 0.404s)
EOU latency       p50 0.254s  p95 0.255s  (n=5, mean 0.254s, max 0.255s)
pacing            feed overrun p50 0.000s p95 0.000s max 0.000s; worst chunk late p95 0.001s max 0.001s
hyps              5 rows -> bench/04/tmp-selftest/run-dry/hyps.tsv
```

- **Pacing is real time.** The 3.0 s WAV took 3.00 s to feed and the 8.5 s WAV
  8.50 s; feed overrun p50 is 0.000 s and the largest single chunk was 1.3 ms
  late (`feed_overrun_s` 7.7e-05 s on the first utterance). Total wall 22.8 s
  for 16.5 s of audio is the audio plus four 1 s gaps plus the five finals.
- **The reported latencies are the mock's configured delays**: partial 0.12 s,
  EOU 0.25 s, final 0.40 s. p50s of 0.121, 0.254 and 0.403 s put the harness's
  own overhead at 1 to 4 ms, and that overhead is the poll interval and the
  arithmetic, nothing else.
- **The JSONL fields are all present** — `feed_start_wall_s` 0.0,
  `end_of_speech_wall_s` 1.000077, `feed_overrun_s` 7.7e-05, `n_chunks` 13,
  `chunk_late_s`, the event array with `audio_covered_wall_s` and `latency_s`
  per event, `partial_latency_s` `[0.12068, 0.121158]`, `final_text`,
  `final_wall_s` 1.402917, `final_latency_s` 0.40284, `eou_wall_s` 1.254777,
  `eou_latency_s` 0.2547 — and `hyps.tsv` has the header and five rows.

**2. The batch-only path, `--adapter-opt batch=1`.** No partials, no EOU, final
only, and the metrics say `n/a` rather than 0:

```
    3/3 st-0003                audio  2.40s feed  2.40s partials   0 final 0.404s eou -
utterances        3 (ok 3, error 0, timed out 0, finals 3, partial events 0)
partial latency   n/a
final latency     p50 0.404s  p95 0.404s  (n=3, mean 0.403s, max 0.404s)
EOU latency       n/a
```

**3. `--subset under_8s`, the missing-`audio_time_s` fallback and the
per-utterance error path**, in one run (`--adapter-opt drop_audio_time=1
--adapter-opt fail_on=st-0003`):

```
[...] rows=4 subset=under_8s          <- 4 of the 5 rows; the 8.5 s one is excluded
    3/4 st-0003                audio  2.40s feed  0.00s partials   0 final - eou -  ERROR RuntimeError: mock: fail_on matched id=st-0003
utterances        4 (ok 3, error 1, timed out 0, finals 3, partial events 11)
partial latency   p50 0.041s  p95 0.062s  (n=11, mean 0.041s, max 0.082s)
```

The error is recorded, `close()` is called and the run continues; that
utterance's hypothesis is empty, which `wer.py` will score as all deletions.
The partial latency of 0.041 s against the same mock's true 0.121 s is the
fallback being explicitly optimistic when the engine does not say what a
partial covers — the reason each event carries `audio_time_source`.

**4. `--metrics-only`** recomputed the run-1 summary from its JSONL, with no
engine and no adapter loaded, to the same numbers (partial p50 0.121 s, final
p50 0.403 s, EOU p50 0.254 s, 33 partial events).

**5. `--dry-run` with no manifest at all** prints the mock adapter's usage —
its fake delays, its options, and the `--manifest` line to run next — and exits
**0**. It does not crash and it does not try to feed anything. This is the
brief's acceptance line, `stream_feed.py --dry-run` runs with no engine.

**6. The real Part A manifest parses and feeds.** Three rows of
`bench/04/corpus/manifest.tsv --subset under_8s`, fed to the mock (output kept
outside the repo, as it says nothing about an engine): 5.82, 5.21 and 7.97 s of
audio fed in 5.82, 5.21 and 7.97 s, 38 partials, final p50 0.402 s, feed
overrun p50 0.000 s.

**7. `run_pass.sh` end to end**, with the mock standing in for an engine and
the real `wer.py`:

```
$ MANIFEST=bench/04/tmp-selftest/manifest.tsv bash bench/04/run_pass.sh mock \
      bench/04/tmp-selftest/run-pass --dry-run --limit 5 --gap 0.2
[06:02:15] manifest ...: 5 rows, 4 under 8 s -> .../manifest-under8s.tsv
[06:02:15] starting gpu_sample.sh 3600s -> .../gpu.csv
[06:02:36] stream_feed exited rc=0
[06:02:36] sampler stopped, 21 samples
[06:02:36] wer full rc=0 ... wer under_8s rc=0
[06:02:36] pass-summary -> .../pass-summary.txt
```

and the `pass-summary.txt` it wrote:

```
engine            mock (adapters/mock.py), streaming=True, eou_seen=True
utterances        5 (ok 5, error 0, timed out 0, finals 5, partial events 33)
audio / wall      16.5 s fed, 19.6 s wall, load 0.0 s
partial latency   p50 0.122 s  p95 0.125 s  (n=33, mean 0.122, max 0.125)
final latency     p50 0.401 s  p95 0.404 s  (n=5, mean 0.402, max 0.404)
EOU latency       p50 0.253 s  p95 0.253 s  (n=5, mean 0.252, max 0.253)
pacing            feed overrun p50 0.000 s  p95 0.000 s  (n=5, mean 0.000, max 0.000)
== gpu.csv (1 Hz sampler) ==
samples           21
gpu power W       mean 11.3  p90 11.4  max 11.5
gpu util %        mean 0.0  p90 0.0  max 0.0
MemAvailable GiB  start 37.8  min 37.7  end 37.7
== WER, full manifest (rc=0) ==
SUMMARY subset=all utts=5 N=51 S=0 I=0 D=0 errors=0 WER=0.0000 (0.00%)
== WER, under-8 s subset (rc=0) ==
SUMMARY subset=under_8s utts=4 N=33 S=0 I=0 D=0 errors=0 WER=0.0000 (0.00%)
```

WER 0.00 % is by construction — the mock echoes the reference — so what this
proves is the plumbing: the harness's `hyps.tsv` is read by Part A's `wer.py`
without a flag change, the ids match, and both the full set and the under-8 s
subset are scored in one pass. `run_pass.sh` reads `wer.py --help` once and
uses whichever of `--ref`/`--manifest`, `--hyp`/`--hyps`, `--out`/`--csv` and
`--subset` it advertises, so a later change to `wer.py`'s flags does not
silently produce a WER of nothing.

`run_pass.sh` never touches Tier A or Tier B; it read `nvidia-smi` and
`/proc` only. Tier A (PID 2167803) and Tier B (PID 1176880) were up and
healthy throughout, and the sampler recorded the box idle at 11.3 W mean over 21 samples.

### What the engine agents have to write

`bench/04/adapters/README-adapters.md` is the contract. In short: one module,
`adapters/<name>.py`, defining `build(**opts) -> Adapter` with `load()` (the
model load, timed once as `load_s`), `open(utt)`, `feed(chunk,
audio_time_end_s)`, `end_of_speech()`, `events()`, `close()` and optionally
`shutdown()`; events are `{"type": "partial"|"final"|"eou", "text",
"audio_time_s", "wall_s"}` with `wall_s` stamped with `time.monotonic()` in
whatever thread the engine calls back on. `feed()` and `events()` must return
promptly — under one 80 ms chunk and immediately, respectively — or the
harness's pacing, not the engine's latency, is what the run measures.
Batch-only engines subclass `BatchAdapter` and implement `transcribe(pcm)`.
Engine clients are imported inside `load()`, never at module import time. The
expected file names are `parakeet_cpp.py`, `nemo_cache_aware.py`,
`onnx_sherpa.py` and `ctranslate2_whisper.py`.

## Part C: candidates

Five candidates were scoped in `bench/04/scoping.md` before anything was
built (the file was then amended in place: §7 is labelled "added 06:20, after
the fact" and §0's row 1 and closing note were updated once candidate 1 had
built, so the file as committed is not wholly pre-build), then built and measured by parallel sessions on this box, all five with
Tier A (PID 2167803, :8000, no speculator) and Tier B (PID 1176880, :8004) up
and untouched. Per-candidate build logs, with every command and every verbatim
error, are in `bench/04/engines/<name>/BUILD.md`. The full-manifest passes in
the measurement table below were run sequentially by one session, one engine at
a time, with 60 s idle between them and the 1 Hz sampler alongside each; the
generated table also lives at `bench/04/runs/TABLE.md`.

### C.1 Scoping summary

From `bench/04/scoping.md` §0. Its *claims* were made before any build, but the
file was amended afterwards and three cells below are post-build facts from the
BUILD.md files rather than from scoping: candidate 5's "a C ABI", candidate 2's
`conformer_stream_step`, and candidate 4's "and at run time" (scoping recorded
only the static check). "Documented" means a vendor statement, not an inference.

| # | Candidate | arm64 CUDA path documented? | Prebuilt aarch64 + CUDA 13 artefact? | Streaming API? | EOU / endpoint signal? |
|---|---|---|---|---|---|
| 1 | **parakeet.cpp** (mudler) + ggml CUDA — the RRRobot baseline | Yes, and on this exact SKU: upstream benchmarks the CUDA build on a GB10 and ships a CUDA 13 multi-arch image | No for the CLI tarball (the Linux arm64 release is CPU-only); yes as a multi-arch `ghcr.io` CUDA image. Source build is the documented path | Yes — `parakeet_capi_stream_begin/feed/finalize`, cache-aware chunk schedule | Yes, **model-dependent**: `parakeet_realtime_eou_120m-v1` emits `<EOU>`/`<EOB>`; the 0.6B nemotron checkpoints have no EOU token in vocab |
| 2 | **NVIDIA NeMo** cache-aware streaming + a Canary-class model | Yes, via the NGC `nvcr.io/nvidia/nemo` arm64 container | `nemo_toolkit` is a pure-Python wheel; the risk was the dependency tree. `torch` 2.14.0 has a cp312 aarch64 wheel | Yes — `conformer_stream_step`, `cache_aware_rnnt` | No for cache-aware streaming itself; model-dependent otherwise |
| 3 | **ONNX Runtime CUDA EP** / sherpa-onnx | Partly. ORT ships aarch64 wheels built against CUDA 13; **no vendor statement that the CUDA EP carries sm_121 kernels** — the open question the brief asked for | Yes: `onnxruntime-gpu` 1.29.0 cp312 aarch64; `sherpa-onnx` 1.13.7 `+cuda` cp312 aarch64 from the k2-fsa index | Yes for sherpa-onnx (online recognizers plus its own endpointer) | sherpa-onnx has a **rule-based** endpointer (trailing silence), not a learned EOU |
| 4 | **Whisper large-v3-turbo via CTranslate2 CUDA** (faster-whisper) | Yes for CTranslate2 in general; **not** for the published aarch64 wheel | **No** — the aarch64 wheel is CPU-only, verified statically and at run time. Source build required | **No** — batch only, by design; this is the offline-rescore candidate | **No** |
| 5 | **NVIDIA `NeMo-Speech.cpp`** (the extra candidate scoping turned up) | **Yes, explicitly**: official NVIDIA repo, ggml backend, CUDA 12 and 13, with a `linux-aarch64-cuda13` release tarball | **Yes** — `nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz`, 66.2 MiB. No sudo, no compile | **Yes** — `--stream` (160 ms chunks), `--live`, and a C ABI | Not documented as a separate event; measured here as a **rule-based** endpointer |

The scoping's most consequential finding, confirmed by measurement from both
sides: `nvidia/nemotron-speech-streaming-en-0.6b` — the exact checkpoint
RRRobot streams — now ships its own GGUF, but for **NVIDIA/NeMo-Speech.cpp**,
not for mudler/parakeet.cpp. The two runtimes use **two incompatible GGUF
dialects** (`general.architecture = "asr"` with `asr.*` keys versus
`parakeet.arch` with `parakeet.*` keys) and neither can load the other's
files. So candidate 1 streams the *multilingual* `nemotron-3.5-asr-streaming-0.6b`
here, and RRRobot's actual English checkpoint is reachable only through
candidate 2's `.nemo` (and its dependency tree), candidate 3's ONNX export, or
candidate 5. That is why candidate 5 was built.

### C.2 Build results

Every candidate, pass or fail, with the build time and the verbatim error where
one applies. Full logs in `bench/04/engines/<name>/BUILD.md`.

| # | Candidate | Result | Build / install time | Source, commit or wheel | Model repo @ revision | Verbatim error, where it failed | sudo needed? |
|---|---|---|---|---|---|---|---|
| 1 | parakeet.cpp | **PASS** | clone 5.9 s + **2 m 04 s** compile, `-j16`, 0 warnings; models 4.57 GB in ~8 min | `github.com/mudler/parakeet.cpp` @ `e75de9b6b9b688fd293aa22f7e27aa724ea286f8` (one commit past `v0.5.0`), ggml submodule `e705c5fe`. `cmake -DPARAKEET_GGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=121 -DPARAKEET_BUILD_CLI=ON -DPARAKEET_SHARED=ON -DCMAKE_BUILD_TYPE=Release` (ggml rewrites `121` → `121a` itself) | `mudler/parakeet-cpp-gguf` @ `bf0af9f425fa01809cadec671b3cb672709d13e9`: `nemotron-3.5-asr-streaming-0.6b-f16.gguf`, `realtime_eou_120m-v1-f16.gguf`, `tdt-0.6b-v2-f16.gguf` — all three sha256-verified against the Hub LFS oids | Three defects, none fatal to the measurement. (a) NVIDIA's GGUFs will not load: `failed to load /home/ryan/build/parakeet-models/nemotron-speech-streaming-en-0.6b.q8_0.gguf` (and the C-API returns NULL with an **empty** `parakeet_capi_last_error`). (b) The CLI's own `--stream` path segfaults on CUDA — `Segmentation fault (core dumped)` in `pk::MelKernel::MelKernel(pk::ModelLoader const&)`; the C-API streaming path the adapter uses does not. (c) The process aborts at exit: `ggml_abort` → `ggml_cuda_error` → `ggml_backend_cuda_buffer_free_buffer`, exit 134, **after** all output is written | **No** |
| 2 | NeMo | **PASS** | ~25 min total; `uv pip install "nemo_toolkit[asr]"` resolved in 1.47 s, downloaded and built in **1 m 24 s**, 148 packages | PyPI wheels into `/home/ryan/venvs/nemo` (uv, CPython 3.12.14): `nemo-toolkit==3.0.0`, `torch==2.14.0+cu130` (the default aarch64 wheel **is** a CUDA 13 build), `numba==0.67.0`, `transformers==5.16.1`. Only `antlr4-python3-runtime` built from sdist. **No `pynini`, no `texterrors`** in the dependency set | `nvidia/nemotron-speech-streaming-en-0.6b` @ `ebe59e5a817142986528bbbee5dba8db7b38ed50` (2358.5 MiB `.nemo`); `nvidia/canary-1b-flash` @ `2b6e4d2dacb11cc1b1724de31bb48fe68c26c12e` (3376.7 MiB `.nemo`) | Load, not build: the first two Canary restores died with `torch.AcceleratorError: CUDA error: out of memory` … `Returning 2 (CUDA_ERROR_OUT_OF_MEMORY) from cuDevicePrimaryCtxRetain`, with ~30 GiB reported available. Fixed without sudo by touching CUDA first (`torch.zeros(1, device="cuda")`) and restoring to CPU then `.to(device)` | **No** |
| 3 | ONNX Runtime CUDA EP / sherpa-onnx | **Split: ORT CUDA EP PASS, sherpa-onnx CUDA FAIL (runs on CPU)** | ~20 min; `uv pip install "onnxruntime-gpu[cuda,cudnn]"` prepared 8 packages in **1 m 20 s** | `onnxruntime-gpu==1.29.0`, `onnxruntime_gpu-1.29.0-cp312-cp312-manylinux_2_34_aarch64.whl` (162,121,384 B, sha256 `545d2966dd11208bbc98e67be4d92e54ecd793acc45c0532cc7bfd36f50692fa`) — **the first release with an aarch64 wheel at all**, and its metadata pins CUDA 13. `sherpa-onnx==1.13.7` PyPI aarch64 wheel | `sherpa-onnx-nemotron-speech-streaming-en-0.6b-160ms-int8-2026-04-25` (sha256 `0ae73a41…814b`) and `sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8` (sha256 `5793d0fd…16bf`), both from sherpa-onnx's `asr-models` release; the streaming one is the ONNX export of `nvidia/nemotron-speech-streaming-en-0.6b` | sherpa-onnx cannot reach the working CUDA EP: `/project/sherpa-onnx/csrc/session.cc:GetSessionOptionsImpl:348 Please compile with -DSHERPA_ONNX_ENABLE_GPU=ON. Available providers: CPUExecutionProvider, . Fallback to cpu!` The k2-fsa `+cuda` aarch64 wheel is a JetPack 4 artefact — `libcudart.so.10.2`, `libcudnn.so.8`, cubins for `sm_53 sm_62 sm_72` only and **no PTX** — so it cannot run on GB10 at all | **No** |
| 4 | CTranslate2 / faster-whisper | **PASS, with a 9-line CMake patch** | ~13 min of a 2-hour box: **1 m 04.8 s** compile (`make -j12`) + 14.3 s Python bindings | CTranslate2 **v4.8.2**, commit `d44d2d069eb88c7b7804da864c10c201501cb4a9`, source build with `-DWITH_CUDA=ON -DWITH_CUDNN=ON -DWITH_MKL=OFF -DOPENMP_RUNTIME=COMP -DBUILD_CLI=OFF -DCT2_CUDA_ARCH_FLAGS="-gencode;arch=compute_121,code=sm_121;…"`; `faster-whisper 1.2.1`; cuDNN from the PyPI `nvidia-cudnn-cu13==9.25.1.1` wheel (there is no system cuDNN) | `mobiuslabsgmbh/faster-whisper-large-v3-turbo` @ `0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf` (now redirecting to `dropbox-dash/…`), 1.622 GB, MIT | Two, both routed around. The PyPI aarch64 wheel is CPU-only (`This CTranslate2 package was not compiled with CUDA support`), so a source build was required; and CT2's legacy `FindCUDA` silently ignores `-DCMAKE_CUDA_ARCHITECTURES=121` while `-DCUDA_ARCH_LIST=12.1` is a hard error (`select_compute_arch.cmake` accepts only a single-digit major in CMake 3.28 **and** 3.31) — hence `bench/04/engines/ct2/cmake-sm121.patch`. Also: the repo the brief named, `Systran/faster-whisper-large-v3-turbo`, **does not exist** (HTTP 401 while its neighbours return 200) | **No** |
| 5 | NVIDIA NeMo-Speech.cpp | **PASS, no build at all** | **under 4 s** from nothing to a working `nemo-speech --version` (curl 2.5 s, extract 0.39 s); models pulled in 16.9 s + 70.5 s + 52.4 s | Prebuilt release `nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz`, 69,485,227 B, sha256 `53215f745c3bb3381012c5240fd2c5c063f9a38ab5edd09ad55d05bf967f9bc3`, tag `v0.1.0` = `4f9676226f667d14608487df744f375db87127f8`. Apache-2.0. No venv, no compiler, no cuDNN — the adapters are stdlib `ctypes` | `nvidia/nemotron-speech-streaming-en-0.6b` @ `ebe59e5a817142986528bbbee5dba8db7b38ed50` q8_0 GGUF; `nvidia/parakeet-tdt-0.6b-v3` @ `541d1f99c6b0c3cd0b11a95167540bb8edefd82b` q8_0; `nvidia/nemotron-3.5-asr-streaming-0.6b` @ `1c8deaecc64b91f034d73e08dd8b64625eb3395d` q8_0. Every size and sha256 verified by `nemo-speech pull` and again with `sha256sum` | Only the mirror-image dialect failure, when asked to load mudler's GGUF of the EOU model: `nemo-speech transcribe: Unknown general.architecture='parakeet'. Supported: 'asr' (preferred), 'parakeet-ctc'.` And **there is no NVIDIA GGUF of `parakeet_realtime_eou_120m-v1`** — the repo holds a `.nemo` only, and the model is absent from `model-index.json` | **No** |

**Licences.** The brief asks for one per candidate. What the raw records hold:

| # | Candidate | Runtime licence | Model licence(s) |
|---|---|---|---|
| 1 | parakeet.cpp (mudler) | **MIT** (`scoping.md` §1.2, `engines/parakeet_cpp/BUILD.md`) | `mudler/parakeet-cpp-gguf` repo **CC-BY-4.0**; underlying checkpoints **NVIDIA Open Model License** (`realtime_eou_120m-v1`), **OpenMDW-1.1** (`nemotron-3.5`), **CC-BY-4.0** (`tdt-0.6b-v2`) — `scoping.md` §1.4 |
| 2 | NVIDIA NeMo | **not recorded** — `scoping.md` §2 and `engines/nemo/BUILD.md` state neither the toolkit's licence nor Canary's. Open. | `nvidia/nemotron-speech-streaming-en-0.6b` **NVIDIA Open Model License** (`engines/nemo_speech/BUILD.md` §2, same repo @ revision); `nvidia/canary-1b-flash` **not recorded** |
| 3 | ONNX Runtime / sherpa-onnx | **not recorded** — `scoping.md` §3 and `engines/onnx/BUILD.md` state neither. Open. | the two sherpa-onnx `asr-models` bundles: **not recorded** |
| 4 | CTranslate2 / faster-whisper | **not recorded** for CTranslate2 itself | `mobiuslabsgmbh/faster-whisper-large-v3-turbo` **MIT** (`engines/ct2/BUILD.md`, Hub metadata capture) |
| 5 | NVIDIA NeMo-Speech.cpp | **Apache-2.0**, `share/licenses/nemo-speech/LICENSE`, with vendored ggml/llama.cpp/cpp-httplib (MIT), sentencepiece (Apache-2.0), miniaudio (public-domain/MIT-0) — `engines/nemo_speech/BUILD.md` §1.4 | `nemotron-speech-streaming-en-0.6b` and `nemotron-3.5-asr-streaming-0.6b` **NVIDIA Open Model License** (OpenMDW-1.1 for the 3.5); `parakeet-tdt-0.6b-v3` **CC-BY-4.0** (`engines/nemo_speech/BUILD.md` §2) |

Four licence cells are blank because no file in `bench/04/` records them, not
because the licence is unusual; none of the four was checked at scoping time and
none is asserted here from memory. Filling them is a follow-up, and it has to
happen before anything in this table is adopted into `deploy/`.

**Nothing in Part C needed sudo.** The two things that would have — a system
cuDNN for CTranslate2, and `sync && echo 3 > /proc/sys/vm/drop_caches` to free
page cache for CUDA — were routed around with a PyPI wheel and with
context-ordering respectively, and both are recorded in the BUILD.md files.

### C.3 The measurement table

Twelve full passes, one engine (or one variant) at a time, sequential, with
60 s idle between them: **200 utterances, 1 678.4 s of audio, fed in 80 ms
PCM16 chunks at wall-clock pace with a 1 s gap**, `bench/04/gpu_sample.sh` at
1 Hz alongside each, WER through `bench/04/wer.py` on the full manifest and on
the 119-row under-8 s subset. Tier A (PID 2167803, :8000) and Tier B (PID
1176880, :8004) were up and `/health` 200 before every one of the twelve passes
(`pre-pass.txt`); `drive.sh` writes no health probe afterwards, so there is no
record of a check after the last pass. Neither was touched. Started 06:45:38, finished 13:19:23 UTC —
**6 h 33 m 45 s of measurement**. **Every pass completed 200/200 with zero
errors and zero timeouts**, so no rerun was triggered.

Reproduce any row with

```bash
bash bench/04/runs/drive.sh <engine> <outdir> [extra stream_feed args]
# which is bench/04/run_pass.sh with a /health + free -h check before the pass
# and the JSONL error count after it (there is no post-pass health probe).
# The env each row needs is in bench/04/runs/orchestrate.sh; the whole
# sequence is `bash bench/04/runs/orchestrate.sh 1`.
```

The table is generated by `bench/04/runs/mktable.py` and also lives at
`bench/04/runs/TABLE.md`. Latencies are seconds, p50 / p95.

| engine | runtime | model + revision | streaming? | EOU? | load s | partial p50/p95 | final p50/p95 | EOU p50/p95 | WER full | WER under_8s | host mem (free -h) | MemAvailable start→min | GPU power mean/p90 | errors | wall | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `parakeet_stream` | parakeet.cpp (mudler) @e75de9b6, ggml CUDA sm_121a | nvidia/nemotron-3.5-asr-streaming-0.6b f16 GGUF via mudler/parakeet-cpp-gguf@bf0af9f4 | yes | no | 1.61 | -0.000 / -0.000 | 0.016 / 0.029 | n/a | 3.51 % (S 128 / I 10 / D 15 / N 4358) | 4.53 % (S 56 / I 8 / D 5 / N 1522) | 82Gi -> 83Gi (+1.0 GiB) | 36.8 -> 35.7 GiB | 10.4 / 10.6 W | 0 err, 0 timeout, 200/200 ok | 31 m 37 s | synchronous C-API: partial latency is compute only, it excludes the model's 3-frame (0.24 s) lookahead |
| `parakeet_stream-eou120m` | parakeet.cpp (mudler) @e75de9b6, ggml CUDA sm_121a | nvidia parakeet_realtime_eou_120m-v1 f16 GGUF via mudler/parakeet-cpp-gguf@bf0af9f4 | yes | yes, 180/200 utts | 0.39 | -0.000 / -0.000 | 0.008 / 0.013 | 0.008 / 0.013 (n=180) | 3.53 % (S 125 / I 13 / D 16 / N 4358) | 4.14 % (S 50 / I 8 / D 5 / N 1522) | 83Gi -> 82Gi (-1.0 GiB) | 38.4 -> 36.8 GiB | 10.0 / 10.2 W | 0 err, 0 timeout, 200/200 ok | 31 m 31 s | the only checkpoint here with a learned <EOU> token; EOU arrives on the finalize drain with time_sec=0, so its own timestamp is unavailable |
| `parakeet_tdt` | parakeet.cpp (mudler) @e75de9b6, ggml CUDA sm_121a | tdt-0.6b-v2 f16 GGUF via mudler/parakeet-cpp-gguf@bf0af9f4 | no | no | 0.94 | n/a | 0.042 / 0.096 | n/a | 2.04 % (S 75 / I 5 / D 9 / N 4358) | 2.17 % (S 27 / I 3 / D 3 / N 1522) | 82Gi -> 82Gi (+0.0 GiB) | 36.8 -> 36.5 GiB | 9.8 / 10.0 W | 0 err, 0 timeout, 200/200 ok | 31 m 39 s | batch-only by construction (att_context [-1,-1] regular); RRRobot's offline rescore path |
| `nemo` | NeMo 3.0.0 / torch 2.14.0+cu130, CUDA | nvidia/nemotron-speech-streaming-en-0.6b @ebe59e5a (.nemo) | yes | no | 22.36 | 0.028 / 0.078 | 0.027 / 0.064 | n/a | 2.29 % (S 87 / I 5 / D 8 / N 4358) | 2.89 % (S 37 / I 4 / D 3 / N 1522) | 82Gi -> 82Gi (+0.0 GiB) | 32.4 -> 32.0 GiB | 10.2 / 10.5 W | 0 err, 0 timeout, 200/200 ok | 31 m 59 s | att_context [70,13], the checkpoint default: 1120 ms encoder step, so one partial per 1.12 s of audio |
| `nemo-att70x1` | NeMo 3.0.0 / torch 2.14.0+cu130, CUDA | nvidia/nemotron-speech-streaming-en-0.6b @ebe59e5a (.nemo) | yes | no | 25.43 | 0.024 / 0.063 | 0.040 / 0.070 | n/a | 2.62 % (S 92 / I 9 / D 13 / N 4358) | 3.42 % (S 39 / I 6 / D 7 / N 1522) | 82Gi -> 82Gi (+0.0 GiB) | 32.1 -> 32.0 GiB | 12.2 / 12.7 W | 0 err, 0 timeout, 200/200 ok | 32 m 06 s | variant: att_context [70,1], 160 ms encoder step — the latency dial the gateway would turn |
| `nemo_canary` | NeMo 3.0.0 / torch 2.14.0+cu130, CUDA | nvidia/canary-1b-flash @2b6e4d2d (.nemo) | no | no | 41.22 | n/a | 0.188 / 0.424 | n/a | 1.86 % (S 57 / I 7 / D 17 / N 4358) | 1.97 % (S 24 / I 4 / D 2 / N 1522) | 82Gi -> 82Gi (+0.0 GiB) | 30.8 -> 28.5 GiB | 10.2 / 11.5 W | 0 err, 0 timeout, 200/200 ok | 32 m 57 s | batch-only multi-task model; needs source_lang/target_lang/task/pnc prompt slots |
| `onnx` | sherpa-onnx 1.13.7 (PyPI wheel), ONNX Runtime **CPU** | sherpa-onnx-nemotron-speech-streaming-en-0.6b-160ms-int8-2026-04-25 (export of nvidia/nemotron-speech-streaming-en-0.6b) | yes | yes, 35/200 utts | 1.95 | 0.041 / 0.049 | 0.015 / 0.047 | -6.134 / -0.618 (n=35) | 3.03 % (S 102 / I 9 / D 21 / N 4358) | 4.60 % (S 50 / I 5 / D 15 / N 1522) | 82Gi -> 82Gi (+0.0 GiB) | 37.6 -> 37.5 GiB | 10.1 / 10.3 W | 0 err, 0 timeout, 200/200 ok | 31 m 36 s | CPU-only here: the PyPI wheel bundles a non-GPU ORT and k2-fsa's +cuda aarch64 wheel is a JetPack 4 (CUDA 10.2, sm_53/62/72) build. GPU power is the two vLLM tiers' idle draw, not this engine's |
| `onnx_parakeet_tdt` | sherpa-onnx 1.13.7 (PyPI wheel), ONNX Runtime **CPU** | sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8 | no | no | 1.87 | n/a | 0.155 / 0.390 | n/a | 2.66 % (S 90 / I 11 / D 15 / N 4358) | 2.89 % (S 31 / I 6 / D 7 / N 1522) | 82Gi -> 82Gi (+0.0 GiB) | 38.0 -> 37.7 GiB | 9.6 / 9.8 W | 0 err, 0 timeout, 200/200 ok | 32 m 08 s | CPU-only, batch-only. GPU power is the tiers', not this engine's |
| `ct2` | CTranslate2 4.8.2 @d44d2d06 source build (sm_121) / faster-whisper 1.2.1, CUDA | mobiuslabsgmbh/faster-whisper-large-v3-turbo @0a363e91, float16 | no | no | 2.44 | n/a | 0.208 / 0.294 | n/a | 2.02 % (S 70 / I 6 / D 12 / N 4358) | 2.69 % (S 30 / I 4 / D 7 / N 1522) | 82Gi -> 82Gi (+0.0 GiB) | 36.0 -> 35.7 GiB | 10.2 / 13.0 W | 0 err, 0 timeout, 200/200 ok | 32 m 17 s | batch-only; greedy (beam_size=1), vad_filter off, language=en |
| `nemo_speech_stream` | NVIDIA NeMo-Speech.cpp 0.1.0 prebuilt linux-aarch64-cuda13, CUDA | nvidia/nemotron-speech-streaming-en-0.6b @ebe59e5a q8_0 GGUF | yes | no | 0.25 | -0.000 / -0.000 | 0.013 / 0.015 | n/a | 2.68 % (S 100 / I 6 / D 11 / N 4358) | 3.29 % (S 40 / I 5 / D 5 / N 1522) | 82Gi -> 82Gi (+0.0 GiB) | 39.0 -> 37.6 GiB | 10.1 / 10.2 W | 0 err, 0 timeout, 200/200 ok | 31 m 32 s | synchronous C ABI: partial latency is compute only, same caveat as parakeet.cpp. Endpointing off, so no EOU |
| `nemo_speech_stream-eou` | NVIDIA NeMo-Speech.cpp 0.1.0 prebuilt linux-aarch64-cuda13, CUDA | nvidia/nemotron-speech-streaming-en-0.6b @ebe59e5a q8_0 GGUF | yes | yes, 99/200 utts | 0.24 | -0.000 / -0.000 | 0.013 / 0.015 | -5.866 / -1.231 (n=99) | 5.30 % (S 148 / I 8 / D 75 / N 4358) | 4.60 % (S 50 / I 3 / D 17 / N 1522) | 82Gi -> 82Gi (+0.0 GiB) | 37.7 -> 37.5 GiB | 10.1 / 10.3 W | 0 err, 0 timeout, 200/200 ok | 31 m 33 s | variant: endpointing=1, the rule-based 800 ms token-silence endpointer. It fires at internal pauses, so EOU latency is negative on read speech |
| `nemo_speech_tdt` | NVIDIA NeMo-Speech.cpp 0.1.0 prebuilt linux-aarch64-cuda13, CUDA | nvidia/parakeet-tdt-0.6b-v3 @541d1f99 q8_0 GGUF | no | no | 0.24 | n/a | 0.029 / 0.074 | n/a | 2.04 % (S 72 / I 9 / D 8 / N 4358) | 2.30 % (S 25 / I 8 / D 2 / N 1522) | 82Gi -> 82Gi (+0.0 GiB) | 39.0 -> 37.6 GiB | 9.6 / 9.8 W | 0 err, 0 timeout, 200/200 ok | 31 m 37 s | batch-only: the library refuses StreamingRecognize on a TDT encoder |

**How to read three of those columns.**

- **Partial latency is only comparable between engines with the same client
  shape.** `parakeet_stream`, `parakeet_stream-eou120m` and the two
  `nemo_speech_stream` rows report ≈ 0 because their C APIs are *synchronous*:
  the call that accepts a chunk returns that chunk's new text, so the wall time
  of a partial is the wall time of the chunk that produced it. What the metric
  does **not** contain is the model's algorithmic lookahead — 0.08 s for the
  120 M EOU model (`att_context [70,1]`), 0.24 s for the parakeet.cpp 0.6 B
  (`[56,3]`), and one 160 ms encoder step for NeMo-Speech.cpp's `right=1`
  preset — that step size is what its BUILD.md records; it does not state the
  lookahead in seconds, so no figure is quoted for it here. The asynchronous
  clients (`nemo`, `onnx`) show a real positive number for the same real
  behaviour. **Final latency and EOU latency are the numbers that compare
  across all five candidates.**
- **GPU power says almost nothing here.** Every row lands between 9.6 W and
  12.2 W mean, and the box with both tiers up and no STT measured 11.3 W
  (Preconditions). A 0.6 B streaming ASR at RTF ≈ 0.02 does its work in bursts
  far shorter than the sampler's 1 s period, and the two vLLM tiers dominate
  the reading. The honest statement is that **no engine here moved GPU power
  out of the idle band**, not that one drew 10.1 W.
- **Host memory from `free -h` is at the edge of its resolution.** `free -h`
  prints whole GiB, the box moves by a GiB on page cache alone, and every
  engine but Canary and NeMo fits in ~1–3 GiB. The `MemAvailable start → min`
  column, from the 1 Hz sampler, is the finer instrument and it includes the
  checkpoint's page cache. **That column is not comparable across rows**: it is
  windowed to each run's `started_iso`, which for the slow-loading NeMo rows is
  already mid-load, so their "start" is post-load while a 0.25 s engine's is
  pre-load. Read as written, the largest dip is Canary's 2.3 GiB and `nemo`'s is
  0.4 GiB — the reverse of what the checkpoint sizes would suggest, and an
  artefact of the window, not a measurement. Per-process device footprints,
  measured during the build tasks, are the trustworthy figures: 424 MiB (EOU 120 M), 1 585 MiB
  (parakeet.cpp 0.6 B), 1 509 MiB (parakeet.cpp TDT), ~1 096 MiB
  (NeMo-Speech.cpp streaming), ~2.1 GiB RSS (NeMo streaming), 4.8 GiB (Canary) —
  five device figures plus one RSS. CTranslate2 has no comparable figure: `nvidia-smi` reports `[N/A]` for
  per-process memory on GB10 unified memory, so `ct2/BUILD.md` records **~3.1 GiB
  of host `MemAvailable` delta** instead, which is not the same instrument as the
  device numbers above it.

### C.4 Rankings the recommendation will use

**Final latency after end of speech** (streaming engines, p50 / p95):

| rank | engine | p50 | p95 |
|---|---|---|---|
| 1 | `parakeet_stream-eou120m` (120 M EOU model) | **0.008 s** | **0.013 s** |
| 2 | `nemo_speech_stream` (and its `-eou` variant) | 0.013 s | **0.015 s** |
| 3 | `onnx` (sherpa-onnx, CPU) | 0.015 s | 0.047 s |
| 4 | `parakeet_stream` (nemotron-3.5 0.6 B) | 0.016 s | 0.029 s |
| 5 | `nemo` `[70,13]` | 0.027 s | 0.064 s |
| 6 | `nemo-att70x1` `[70,1]` | 0.040 s | 0.070 s |

Batch engines, same metric: `nemo_speech_tdt` 0.029 / 0.074, `parakeet_tdt`
0.042 / 0.096, `onnx_parakeet_tdt` 0.155 / 0.390, `nemo_canary` 0.188 / 0.424,
`ct2` 0.208 / 0.294.

**WER on the under-8 s subset** (119 utterances, N = 1 522 — the robot's
utterance length), best first:

| rank | engine | WER under_8s | WER full | streaming? |
|---|---|---|---|---|
| 1 | `nemo_canary` | **1.97 %** | 1.86 % | no |
| 2 | `parakeet_tdt` | 2.17 % | 2.04 % | no |
| 3 | `nemo_speech_tdt` | 2.30 % | 2.04 % | no |
| 4 | `ct2` (Whisper large-v3-turbo) | 2.69 % | 2.02 % | no |
| 5= | `nemo` `[70,13]` | **2.89 %** | 2.29 % | **yes** |
| 5= | `onnx_parakeet_tdt` | 2.89 % | 2.66 % | no |
| 7 | `nemo_speech_stream` | 3.29 % | 2.68 % | yes |
| 8 | `nemo-att70x1` `[70,1]` | 3.42 % | 2.62 % | yes |
| 9 | `parakeet_stream-eou120m` | 4.14 % | 3.53 % | yes |
| 10 | `parakeet_stream` (nemotron-3.5) | 4.53 % | 3.51 % | yes |
| 11= | `onnx` | 4.60 % | 3.03 % | yes |
| 11= | `nemo_speech_stream-eou` | 4.60 % | 5.30 % | yes |

Three things fall straight out of that ordering:

1. **The baseline's streaming model is fifth of the seven streaming rows on
   short utterances.** `parakeet_stream` is 4.53 % under 8 s; only `onnx` and
   `nemo_speech_stream-eou` are worse, both at 4.60 %. The English checkpoint is
   run here by **three** runtimes, and two of the three beat it: NeMo `[70,13]`
   at 2.89 % and NeMo-Speech.cpp at 3.29 %, while sherpa-onnx's int8 ONNX export
   of the same checkpoint, decoding on the CPU, does **not** (4.60 %) — so the
   gap is a model gap *given a runtime that decodes it well*, not a property of
   the checkpoint alone. What parakeet.cpp cannot do is read that checkpoint at
   all: it is forced onto the multilingual `nemotron-3.5` because NVIDIA's GGUF
   of the English one is in the other dialect (C.2, candidate 1).
2. **Every engine is worse on short utterances than on the full set**, by 0.1
   to 1.6 points, because there is less context to recover from and each error
   is a larger fraction of a smaller N. The one inversion is
   `nemo_speech_stream-eou`, whose *full-set* number is worse (5.30 % vs
   4.60 %) — its endpointer cuts long utterances more often, and each cut costs
   the word that straddles it.
3. **The offline rescore path is worth what RRRobot pays for it.** The best
   streaming WER under 8 s is 2.89 %; `parakeet_tdt` re-decodes the same audio
   at 2.17 % in 42 ms p50, and `nemo_speech_tdt` at 2.30 % in 29 ms p50. A
   rescore inside RRRobot's 2.5 s budget costs ~40 ms and removes a quarter of
   the streaming errors.

### C.5 End of utterance: which engines have one, and where it lands

This is the answer `REWRITE-PLAN.md` 6.2 says matters more than raw WER, and it
splits cleanly into **one learned signal and two timers**.

| engine | EOU kind | fired on | latency after end of speech (p50 / p95) | usable as a turn-end vote? |
|---|---|---|---|---|
| `parakeet_stream-eou120m` | **learned `<EOU>` token** in the model's own vocabulary (1026 tokens: `<EOU>`=1024, `<EOB>`=1025) | **180 / 200** utterances | **+0.008 / +0.013 s** | **Yes** — it lands after end of speech, on 90 % of utterances, within 13 ms |
| `onnx` (sherpa-onnx) | rule: `rule2_min_trailing_silence` = 1.2 s of silence after something was decoded | 35 / 200 | **−6.134 / −0.618 s** (max +0.033 s) | No, as configured — it fires *inside* the utterance, at internal pauses |
| `nemo_speech_stream-eou` | rule: token silence, `stop_history_eou_ms` = 800 (the library default) | 99 / 200 | **−5.866 / −1.231 s** (max −0.701 s) | No — it fired before end of speech on **every** utterance where it fired at all |
| `parakeet_stream` (nemotron-3.5 0.6 B) | none — no EOU token in a 13 087-token vocabulary | — | n/a | — |
| `nemo`, `nemo-att70x1` | none — `conformer_stream_step` returns hypotheses and cache tensors, and the RNN-T decoder has no endpoint head | — | n/a | — |
| `nemo_canary`, `ct2`, `parakeet_tdt`, `onnx_parakeet_tdt`, `nemo_speech_tdt` | none — batch-only by construction | — | n/a | — |

**Exactly one engine on this box emits a learned end-of-utterance signal**, and
it is `parakeet_realtime_eou_120m-v1` through parakeet.cpp. It is not available
in any other runtime here: NVIDIA publishes it as a `.nemo` checkpoint only —
no GGUF, and it is absent from NeMo-Speech.cpp's `model-index.json` — while
mudler's GGUF of it is the `parakeet.*` dialect that NVIDIA's runtime rejects
by name.

Two caveats that must survive into Part E:

- **The +8 ms is an artefact of read speech, not a property of the model.**
  LibriSpeech utterances end at the last word, so there is no trailing silence
  in which an endpointer could fire early and the `<EOU>` necessarily lands at
  finalize. Ryan's Part F recordings, which have real trailing silence, are the
  only thing that will measure the real number. What *is* measured here, and
  what the timers fail, is that the learned signal does not fire early: 180
  arrivals, none of them before end of speech.
- **parakeet.cpp's `<EOU>` carries no timestamp.** It arrives on the typed
  event queue drained *after* `parakeet_capi_stream_finalize`, with `frame = 0`
  and `time_sec = 0.00`. The engine says *that* an EOU happened, not *when*;
  the adapter records the raw fields and falls back to the harness clock. A
  gateway can use it as a vote, but not as a timestamp.
- **Turning the timers up costs transcript.** `nemo_speech_stream` with
  endpointing on is byte-identical in latency (0.013 / 0.015 s final) and
  **twice the WER** (2.68 % → 5.30 % full, 11 → 75 deletions), because each cut
  restarts the RNN-T state and the word straddling the boundary is lost. On
  this corpus the rule-based endpointer is a pure loss: it fires in the wrong
  place *and* it costs words.

### C.6 Per-engine notes

- **`parakeet_stream` (baseline, nemotron-3.5 0.6 B multilingual).** 0 errors.
  Final 0.016 / 0.029 s. WER 3.51 % / 4.53 % — third-weakest of the seven
  streaming rows on short utterances, behind `onnx` and `nemo_speech_stream-eou`
  (both 4.60 %). The reason is the model, not the
  runtime: mudler's parakeet.cpp cannot load NVIDIA's GGUF of the English
  `nemotron-speech-streaming-en-0.6b` that RRRobot actually streams, so this
  row is the multilingual `nemotron-3.5` standing in for it. The adapter strips
  the inline `<en-US>` tag the multilingual model emits, and the process is
  `os._exit(0)`-ed by an `atexit` handler so the known CUDA teardown SIGABRT
  cannot corrupt the run's output; every transcript and timestamp is written
  before that handler runs.
- **`parakeet_stream-eou120m` (variant).** 0 errors. **Best final latency of
  any engine measured, 0.008 / 0.013 s**, and the **only learned EOU** — 180 of
  200 utterances, +8 ms p50. WER 3.53 % / 4.14 %: a 266 MB, 120 M-parameter
  model beating the 1.5 GB 0.6 B multilingual one on short utterances. Load
  0.39 s, 424 MiB on the device. `PARAKEET_LANG` was left empty for this row —
  it is an English-only checkpoint with no language prompt.
- **`parakeet_tdt` (baseline rescore).** 0 errors, batch-only by construction
  (`att_context [-1,-1] regular`, no streaming block in the GGUF). **WER
  2.04 % / 2.17 % at 42 ms p50** — second-best in the whole table on the
  under-8 s subset (behind `nemo_canary`), third on the full set (behind
  `nemo_canary` and `ct2`), and
  the cheapest good one. This is the row that justifies RRRobot's rescore
  design. The first utterance of the pass costs 0.26 s to CUDA-graph warm-up;
  read the max, not the p50, as the cold cost.
- **`nemo` (`att_context [70,13]`, the checkpoint default).** 0 errors. **Best
  streaming WER on both sets, 2.29 % / 2.89 %.** Final 0.027 / 0.064 s. 1 563
  partials over the pass — one per 1.12 s of audio, which is the price of the
  1 120 ms lookahead. Load 22.4 s, the third slowest here (behind `nemo_canary`
  41.2 s and `nemo-att70x1` 25.4 s). The adapter
  reimplements `CacheAwareStreamingAudioBuffer`'s chunk arithmetic incrementally
  because NeMo's own chunker needs the whole file up front, and it touches CUDA
  before the process grows to dodge the `cuDevicePrimaryCtxRetain` OOM.
- **`nemo-att70x1` (`att_context [70,1]`, the variant).** 0 errors. The latency
  dial, and the trade is now measured rather than assumed: **160 ms lookahead
  instead of 1 120 ms, 5 259 partials instead of 1 563 (3.4×), partial latency
  0.024 / 0.063 s instead of 0.028 / 0.078 s — and 0.33 points of WER on the
  full set, 0.53 on the under-8 s subset** (2.62 % / 3.42 % vs 2.29 % / 2.89 %).
  Final latency is slightly *worse* (0.040 vs 0.027 s p50) because more, smaller
  encoder steps means the last one lands later relative to end of speech. For
  the gateway this is the real choice: a second of lookahead buys half a point
  of WER.
- **`nemo_canary` (canary-1b-flash, batch).** 0 errors. **Best WER anywhere,
  1.86 % / 1.97 %**, at 0.188 / 0.424 s final and a **41.2 s load** — the load
  is slow on purpose, restoring to CPU then `.to(cuda)` to avoid the
  context-ordering OOM. 4.8 GiB on the device. Needs
  `source_lang`/`target_lang`/`task`/`pnc` prompt slots when handed raw samples,
  or NeMo raises `Missing key 'prompt_language' in slot_values`; all four were
  passed explicitly for this row.
- **`onnx` (sherpa-onnx streaming, CPU).** 0 errors. Runs **on the CPU** —
  the PyPI wheel bundles a non-GPU ONNX Runtime and k2-fsa's `+cuda` aarch64
  wheel is a JetPack 4 build that cannot run on GB10 — and still returns
  0.041 / 0.049 s partials and 0.015 / 0.047 s finals, with a 1.95 s load. WER
  3.03 % / 4.60 %; the under-8 s number is the worst in the table, tied with
  `nemo_speech_stream-eou`, driven by 15 deletions. Its endpointer fired on 35 of
  200 and almost always early — p95 −0.618 s, but the single latest arrival was
  +0.033 s, so "always" would overstate it. `provider_actual`
  is recorded as `cpu` in `summary.json` so the row cannot be misread as CUDA.
  Separately and importantly for perception: **ONNX Runtime's own CUDA EP does
  load and run on sm_121** (candidate 3's BUILD.md §1) — sherpa-onnx just cannot
  reach it without a source build.
- **`onnx_parakeet_tdt` (sherpa-onnx offline TDT v3 int8, CPU).** 0 errors,
  batch-only. WER 2.66 % / 2.89 % at 0.155 / 0.390 s — a competent CPU rescore,
  3.7× slower than `parakeet_tdt` and 5.4× slower than `nemo_speech_tdt` for
  slightly worse WER.
- **`ct2` (Whisper large-v3-turbo, CTranslate2 CUDA, batch).** 0 errors. WER
  **2.02 %** full — second best overall — but **2.69 %** under 8 s, i.e. it
  gives back most of its advantage on exactly the utterance length the robot
  hears. Final 0.208 / 0.294 s, the slowest p50 in the table, at greedy
  `beam_size=1` with `vad_filter=False` and `language="en"`. As an offline
  rescore it is beaten on latency, WER-under-8 s and memory by `parakeet_tdt`
  and `nemo_speech_tdt`.
- **`nemo_speech_stream` (NeMo-Speech.cpp, English 0.6 B).** 0 errors. **The
  fastest 0.6 B streaming path here: final 0.013 / 0.015 s, load 0.25 s**, with
  the **tightest p95 of any engine** — the spread between p50 and p95 is 2 ms
  over 200 utterances. WER 2.68 % / 3.29 %. 18 859 partials: the engine returns
  an interim on nearly every 80 ms push even though its own step is 160 ms.
  This is RRRobot's actual English checkpoint, measured on this box for the
  first time, and it beats the baseline's stand-in model by 1.24 points under
  8 s while being 3 ms faster to a final.
- **`nemo_speech_stream-eou` (variant, `endpointing=1`, 800 ms).** 0 errors.
  Latency identical to the row above at 3 dp (0.0133 / 0.0151 s against
  0.0130 / 0.0147 s) and **twice the WER** (5.30 % / 4.60 %,
  75 deletions vs 11). EOU fired on 99 of 200 utterances and **never after end
  of speech**: p50 −5.87 s, p95 −1.23 s, max −0.70 s. The rule-based endpointer
  is measuring the longest internal pause, not the end of the turn.
- **`nemo_speech_tdt` (NeMo-Speech.cpp, parakeet TDT 0.6 B v3, batch).**
  0 errors. WER 2.04 % / 2.30 % at **0.029 / 0.074 s** — the **fastest rescore
  in the table**, 13 ms quicker at p50 than parakeet.cpp's TDT for the same
  full-set WER, and it loads in 0.24 s. The library refuses `StreamingRecognize`
  on a TDT encoder, so the partial columns are `n/a` by construction.

### C.7 What Part C did not do

- **No sherpa-onnx source build with `-DSHERPA_ONNX_ENABLE_GPU=ON`.** ONNX
  Runtime 1.29.0's CUDA EP is proven to work on sm_121, so the build is
  possible; it is estimated at half a day and the CPU numbers above are good
  enough that it is only worth spending if Part D shows CPU decoding costs the
  interactive turn.
- **No `.nemo` → `parakeet.*` GGUF conversion** of the English streaming
  checkpoint for parakeet.cpp. It needs `nemo_toolkit[asr]`, and candidate 5
  measures the same checkpoint without it.
- **No EOU model for any runtime but parakeet.cpp**, because none exists in a
  form they can load (C.5).
- **Nothing was tuned.** Every engine ran the standard CUDA configuration its
  own documentation describes, as the brief's "out of scope" section requires.
  The two variant rows (`nemo` `[70,1]`, `nemo_speech_stream` endpointing) are
  documented configuration options measured *in addition to* the default, not
  instead of it.
- **No adapter or engine code was modified** by the measurement session, and no
  bug fix was needed to complete any pass. (One documentation file under
  `bench/04/adapters/` was touched afterwards: `README-adapters.md`, at 13:34,
  fifteen minutes after the last pass ended. No `.py` under `adapters/` or
  anything under `engines/` changed.) The only
  *scripts* this session added under `bench/04/runs/` are `drive.sh` (health and
  `free -h` before `run_pass.sh`, plus the JSONL error count after it),
  `orchestrate.sh` (the passes in order with 60 s idle and the
  rerun-on->5 %-errors rule, which never triggered) and `mktable.py`; it also
  wrote `TABLE.md`, `orchestrate.log`, the twelve `<engine>.drive.log` files and
  the twelve pass directories. `orchestrate.sh` was written at 06:47, after pass
  1 had already been started by hand at 06:45:38, so `orchestrate.log` begins at
  pass 2; the command below is how to reproduce the sequence, not a transcript of
  how row 1 was produced.

## Part D: contention

Done 2026-09-05 13:28:20–14:37:21 UTC (the box's clock is UTC). Full record
with every command, window and derived number:
**`bench/04/runs/partD/SUMMARY.md`**, from the raw output under
`bench/04/runs/partD/<label>/<arm>/` and `analysis.json`.

Neither tier was restarted or reconfigured. **Tier A PID 2167803** (`:8000`,
`tier-a`, no speculator, `gmu 0.50`, up 7 h 33 m at the first run) and **Tier B
PID 1176880** (`:8004`, `tier-b`, up 15 h 27 m) answered `/health` 200 before
every arm and were both still serving at the end. No `sudo`, no system Python,
and nothing under `bench/04/adapters/` or `bench/04/engines/` was modified.
The only file this session added is `bench/04/runs/partD/run_part_d.sh` (the
driver) and `analyze.py` (which derives the table from the raw output).

### Method

Both tiers were warmed once, before the first run
(`bench/04/runs/partD/warmup-{a,b}.txt`, all three requests 200):

```
/home/ryan/venvs/vllm/bin/python bench/01/warmup.py
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b /home/ryan/venvs/vllm/bin/python bench/01/warmup.py
```

Then per engine, back to back, driven by
`bash bench/04/runs/partD/run_part_d.sh <engine> [label]`:

1. **`with-stt`**: box state, `bench/04/gpu_sample.sh` at 1 Hz, then the
   streaming harness looping the manifest —
   `python3 bench/04/stream_feed.py --engine <e> --manifest bench/04/corpus/manifest.tsv --gap 1.0 --out …/with-stt/stt`
   — and, after its first 5 utterances, the task 03 r6 load for 600 s:

   ```
   /home/ryan/venvs/vllm/bin/python bench/03/loadgen.py --model tier-a \
       --route ambient=a --route scene=a --route floor=b \
       --interactive-tail-tokens 500 --align-prefix 1600 --priority-mode send \
       --duration 600 --floor-deadline 30 \
       --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b \
       --out …/with-stt/load
   ```

   The STT loop is stopped when the load ends.
2. **60 s idle.**
3. **`no-stt`**: the same 600 s load, no STT process alive, sampler on.

Percentiles are `loadgen.py`'s own `pct()`, the same statistic as Part C's and
task 03's. GPU power, MemAvailable and the STT engine's latency are computed
**over the load window only** (the ISO interval in each arm's `times.txt`), so
the two arms of a pair cover equal work.

| label | engine | with-stt load window (UTC) | no-stt load window (UTC) |
|---|---|---|---|
| `parakeet_stream-run1` | `parakeet_stream` | 13:29:18 → 13:39:18 | 13:40:24 → 13:50:25 |
| `nemo_speech_stream` | `nemo_speech_stream` | 13:52:33 → 14:02:33 | 14:03:39 → 14:13:40 |
| `parakeet_stream` | `parakeet_stream` | 14:16:14 → 14:26:14 | 14:27:20 → 14:37:21 |

**`parakeet_stream` was run twice, and the second run is the headline.** The
first run of the session was the only arm in which Tier A's *ambient* prefix
was still cold: its with-STT arm reports prefix hit rate **0.7545** and ambient
`cachedP50` 3136 / `uncachedP50` 1628, while its own control and every later
arm report **0.9145** and 4704 / 60 — 1568 extra uncached ambient tokens per
fire, 54 fires, in one arm of the pair only. That is prefill work, not the STT
engine, so the pair was not a controlled comparison. The rerun's two arms match
on every prompt column (`interactive` 15010/14112/898, `ambient` 4764/4704/60,
`scene` 1043/0/1043, `floor` 527/0/502) and on hit rate. `-run1` is kept in
full because it is also the closest reproduction of task 03 r8's server state
(below). The `nemo_speech_stream` pair was already matched and was not rerun.

### The table

Seconds; GPU power in watts and MemAvailable in GiB, both over the load window.

| engine | arm | int TTFT p50 | int TTFT p95 | floor p50 | floor p95 | int decode p50 | GPU power mean / p90 | util mean % | MemAvail min | err / t-o |
|---|---|---|---|---|---|---|---|---|---|---|
| **`parakeet_stream`** | with-stt | **0.810** | 1.002 | 0.226 | **0.245** | 8.24 | 23.5 / 29.1 | 66.2 | 35.8 | 0 / 0 |
| | no-stt | **0.742** | 0.894 | 0.220 | **0.233** | 9.25 | 21.9 / 29.8 | 59.8 | 38.2 | 0 / 0 |
| | **delta** | **+0.068 (+9.2 %)** | +0.108 (+12.1 %) | +0.006 | **+0.012 (+5.1 %)** | −1.01 | +1.6 / −0.7 | +6.4 | −2.3 | — |
| **`nemo_speech_stream`** | with-stt | **0.774** | 1.108 | 0.226 | **0.250** | 9.08 | 23.1 / 30.1 | 62.4 | 37.1 | 0 / 0 |
| | no-stt | **0.740** | 0.910 | 0.221 | **0.233** | 9.15 | 22.0 / 28.9 | 58.5 | 38.3 | 0 / 0 |
| | **delta** | **+0.034 (+4.6 %)** | +0.198 (+21.8 %) | +0.005 | **+0.017 (+7.3 %)** | −0.07 | +1.1 / +1.2 | +3.9 | −1.2 | — |
| `parakeet_stream-run1` | with-stt *(ambient prefix cold)* | 0.997 | 1.328 | 0.208 | 0.254 | 7.61 | 27.6 / 48.4 | 72.6 | 35.8 | 0 / 0 |
| | no-stt | 0.752 | 1.023 | 0.225 | 0.238 | 9.47 | 22.0 / 29.8 | 60.3 | 38.3 | 0 / 0 |

Every arm: 18 interactive turns, 54 ambient, 27 scene, 18 floor, 130 requests
(117 scored), **0 errors, 0 timeouts, 0 floor deadline misses** of 18 against
the 30 s deadline, 0 preemptions on either tier. Lowest MemAvailable seen
anywhere in Part D is **35.8 GiB**; `free -h` read 82–83 GiB used and 38 GiB
available on both sides of every arm.

### The STT engine's own latency, with the load and without

`stt-alone` is Part C's full-manifest pass, cited from
`bench/04/runs/<engine>/summary.json`, **not rerun**.

| engine | final p50 / p95 **with** the LLM load | final p50 / p95 **alone** (Part C) | ratio p50 | utts in window / fed | errors |
|---|---|---|---|---|---|
| `parakeet_stream` | **0.230 / 0.413** s (max 0.550) | 0.016 / 0.029 s (n=200) | **14.0×** | 61 / 66 | 0 |
| `nemo_speech_stream` | **0.033 / 0.049** s (max 0.089) | 0.013 / 0.015 s (n=200) | **2.5×** | 63 / 68 | 0 |

`-run1` measured 0.231 / 0.429 s for parakeet over 60 utterances — about 1 ms
(1.02 ms) from the rerun at p50, so the STT-side number is reproducible and is not the part
the prefix-cache confound touched. Neither pass reached the end of the
200-utterance manifest inside 600 s, so no restart from the top was needed.

Partial latency is unchanged from Part C in both engines (−0.000 / −0.000 s):
both adapters are synchronous C ABIs, so a partial's latency is compute only.
The cost lands on the final, and on the feed's ability to hold real time —
`feed_overrun_s` p95 under load is **0.208 s** for `parakeet_stream` against
**0.017 s** for `nemo_speech_stream` (per-utterance chunk-late p95: 0.302 s vs
0.108 s). parakeet.cpp's f16 model makes the 80 ms feed loop run a fifth of a
second behind a 10 s utterance; NeMo-Speech.cpp's q8_0 stays inside 17 ms.

### Against task 03 r8

`bench/03/runs/r8-no-spec/summary.txt` — the same load and the same
no-speculator Tier A configuration, though a different server process (r8's was
PID 1974155; this task's is 2167803) — reported **interactive TTFT p50 1.013 s, p95 1.570 s,
floor p95 0.229 s**. Both no-STT controls here are ~0.27 s *faster* (0.742 and
0.740 s), and the metrics say why: r8 ran with Tier A's ambient prefix cold
(hit rate 0.7545, ambient `uncachedP50` 1628) — precisely the state
`parakeet_stream-run1`'s with-STT arm reproduced, and that arm measured
**0.997 s, within 16 ms of r8's 1.013 s**. From 13:40 UTC onward Tier A held a
warmer steady state (0.9145, ambient `uncachedP50` 60) across the five
consecutive load runs that followed. So r8 is reproduced when the server is in r8's cache state, the honest
with/without-STT contrast is the matched pair inside each engine's own two
arms, and floor p95 is indistinguishable from r8 in every arm
(0.233–0.254 s vs 0.229 s) — Tier B is not where this contention lands.

### What a streaming STT session costs the interactive turn

- **`parakeet_stream`** (parakeet.cpp, nemotron-3.5 0.6B f16, the RRRobot
  baseline): a continuously streaming STT session costs the interactive turn
  **+0.068 s of TTFT at p50 (0.742 → 0.810 s, +9.2 %)** and +0.108 s at p95,
  with the floor's p95 up **+0.012 s (0.233 → 0.245 s, +5.1 %)** and no
  deadline missed — while the STT engine's own final latency degrades 14× to
  0.230 s p50 and its real-time feed falls 0.21 s behind.
- **`nemo_speech_stream`** (NeMo-Speech.cpp, nemotron-speech-streaming-en 0.6B
  q8_0): a continuously streaming STT session costs the interactive turn
  **+0.034 s of TTFT at p50 (0.740 → 0.774 s, +4.6 %)** and +0.198 s at p95,
  with the floor's p95 up **+0.017 s (0.233 → 0.250 s, +7.3 %)** and no
  deadline missed — while the STT engine's own final latency degrades only 2.5×
  to 0.033 s p50 and its feed holds real time to 17 ms.

### Failures

**None.** No `cudaSetDevice` / `ggml_cuda_init` out-of-memory occurred in
either of the three STT process starts (one per `with-stt` arm; the `no-stt`
arms have none by construction), so the retry-once path in
`run_part_d.sh` never fired and there is no verbatim error to record. That is
the failure `bench/04/engines/parakeet_cpp/BUILD.md` §5.4 saw six times during
the smoke tests; with only one extra CUDA context open at a time and no other
candidate session holding the device it did not reproduce here. Recorded as
"not seen in this window", not as "cannot happen". parakeet.cpp's teardown
abort (§5.3) stayed invisible as designed — the adapter's `atexit` hook
`os._exit(0)`s after the JSONL is flushed, and the looping `stream_feed.py` is
signalled at the end of the load rather than exiting on its own.

## Part E: recommendation

**Candidate 5, NVIDIA NeMo-Speech.cpp, beats the baseline on both of the brief's
criteria, and the recommendation is that the gateway's STT adapter be built
against that runtime.** On the brief's own test — LibriSpeech, under-8 s subset,
Part C — `nemo_speech_stream` returns its final **0.013 s / 0.015 s** (p50 / p95)
after end of speech against the baseline `parakeet_stream`'s **0.016 s /
0.029 s**, and scores **3.29 % WER against 4.53 %** (N = 1 522), i.e. faster at
both percentiles and 1.24 points more accurate, with a 0.25 s model load against
1.61 s and the tightest p95 spread of any engine measured (2 ms over 200
utterances). The amended Part F, which Part E is required to take into account,
says the same thing far more loudly on audio recorded through a room: **SLURP
under-8 s 22.21 % against the baseline's 32.36 %**, VOiCES full set **14.37 %
against 18.87 %**, and in the **1–3 m** cells the robot is actually spoken to at
(`rm1-far`, `rm2-clo`, `rm3-clo`, `rm4-clo`, 101 rows, N = 4 421) **5.79 %
against 9.59 %** — the baseline is last of all seven engines on every far-field
cut, in every room, under every distractor and at both microphone distances.
That last result must be read for what it is: **the baseline's streaming row is
a model gap, not a runtime gap.** mudler's parakeet.cpp cannot load NVIDIA's
GGUF of `nemotron-speech-streaming-en-0.6b`, the English checkpoint RRRobot
actually streams, because the two runtimes write incompatible GGUF dialects
(`parakeet.arch` / `parakeet.*` versus `general.architecture = "asr"` with
`asr.*` keys, C.2 candidate 1 and `bench/04/engines/parakeet_cpp/BUILD.md`
§5.2), so the row measured here is the multilingual `nemotron-3.5` standing in
for it; on LibriSpeech that substitution costs 1.6 points and on SLURP it costs
16.8. The same runtime, handed a model it can read, produces the fastest final
in the whole table (`parakeet_stream-eou120m`, 0.008 / 0.013 s). Runtime and
model are therefore **separable decisions, and this recommendation is only the
first of them**: adopt NeMo-Speech.cpp as the STT runtime and adapter shape,
because it is the runtime that reads NVIDIA's published checkpoints, ships a
prebuilt `linux-aarch64-cuda13` binary that needed no build, no venv, no
compiler, no cuDNN and no sudo (under 4 s from nothing to a working binary), is
the cheapest of the two engines measured under load, and — per Ryan's rule —
**this task does not choose the model**. What the model decision should carry
with it: the same English checkpoint through NeMo's Python stack (`nemo`,
`att_context [70,13]`) is better than any other streaming path on every
far-field cut (15.56 % SLURP under-8 s, 5.02 % at 1–3 m) but **fails the brief's
latency half** (final 0.027 / 0.064 s, load 22.4 s, one partial per 1.12 s), and
Part F could not separate NeMo-Speech.cpp's q8_0 quantisation from its 160 ms
encoder step as the cause of the 6.7-point SLURP difference between the two
runtimes of one checkpoint — that is one experiment and it is the next one.
**Nothing was adopted into `deploy/` by this task**: no STT unit was written, no
model manifest entry added, and the only `deploy/` file touched at all is
`deploy/tier-a-vllm.service`, updated in the Preconditions to the no-speculator
command and still a draft that `systemctl` has never seen.

**EOU.** Exactly one engine on this box emits a *learned* end-of-utterance
signal: `parakeet_realtime_eou_120m-v1` through parakeet.cpp, whose `<EOU>`
(=1024) and `<EOB>` (=1025) are tokens in the model's own 1026-token vocabulary.
It fired on **180 of 200 utterances at +0.008 s p50 / +0.013 s p95 after end of
speech and never once before it**, which is the property the gateway needs — but
with two caveats that must travel with the number: the +8 ms is partly an
artefact of read speech, because LibriSpeech utterances end at the last word and
leave no trailing silence in which anything could fire early (neither VOiCES nor
SLURP was used to re-measure an endpointer, so the real trailing-silence number
is still unmeasured), and parakeet.cpp's `<EOU>` **carries no timestamp** — it
arrives on the typed queue drained after `parakeet_capi_stream_finalize` with
`frame = 0` and `time_sec = 0.00`, so the engine says *that* an EOU happened,
not *when*. The other two signals are timers, and both fail: sherpa-onnx's
`rule2_min_trailing_silence` (1.2 s) fired on 35 of 200 at **−6.134 / −0.618 s**
relative to end of speech, and NeMo-Speech.cpp's 800 ms token-silence
endpointer fired on 99 of 200 at **−5.866 / −1.231 s (max −0.701 s)** — never
after end of speech on any utterance where it fired at all, because on
continuous speech an 800 ms silence rule measures the longest internal pause,
not the end of the turn; and turning NeMo-Speech.cpp's endpointer on **doubles
its WER**, 2.68 % → 5.30 % on the full set with deletions going 11 → 75, because
each cut restarts the RNN-T state and the word straddling the boundary is lost.
Every other engine here has none: `parakeet_stream` (no EOU token in a
13 087-token vocabulary), `nemo` and `nemo-att70x1` (`conformer_stream_step`
returns hypotheses and cache tensors; the RNN-T decoder has no endpoint head),
and the five batch engines by construction. So **the gateway's six turn-end
rules can take only the learned 120 M signal as a vote** — the two timers are
false positives inside the turn and one of them costs transcript — and that
signal is not available in the recommended runtime: **there is no NVIDIA GGUF of
`parakeet_realtime_eou_120m-v1`** (the repo ships a `.nemo` only, and the model
is absent from NeMo-Speech.cpp's `model-index.json`), while mudler's GGUF of it
is rejected by name (`Unknown general.architecture='parakeet'. Supported: 'asr'
(preferred), 'parakeet-ctc'.`). Pairing NeMo-Speech.cpp's recogniser with the
learned EOU therefore needs one of two things: a `.nemo` → `asr`-dialect GGUF
conversion (NeMo-Speech.cpp's `docs/model-conversion.md` route, which pulls in
`nemo_toolkit` — candidate 2's dependency tree, which does install here), or
running the 120 M model in parakeet.cpp alongside as a second process. The cost
of the second option is **one more CUDA context**, and Part D prices a context
on this layout at roughly **+0.03 to +0.07 s of interactive TTFT each**; the
120 M model itself is cheap (0.39 s load, 424 MiB on the device), and the risk
to note is that context *creation* is what fails first on this box when page
cache is high (Findings, below), not the allocation.

**What a streaming session costs the interactive turn (Part D,
`bench/04/runs/partD/SUMMARY.md`).** For `nemo_speech_stream`: a continuously
streaming STT session costs the interactive turn **+0.034 s of TTFT at p50
(0.740 → 0.774 s, +4.6 %)** and +0.198 s at p95, with floor p95 up +0.017 s
(0.233 → 0.250 s) and no deadline missed, while the engine's own final latency
degrades only 2.5× to 0.033 s p50 and its feed holds real time to 17 ms; for the
baseline `parakeet_stream`: **+0.068 s of TTFT at p50 (0.742 → 0.810 s, +9.2 %)**
and +0.108 s at p95, floor p95 up +0.012 s (0.233 → 0.245 s) and no deadline
missed, while its own final latency degrades 14.0× to 0.230 s p50 and its
real-time feed falls 0.21 s behind.

## Part F: far-field corpora (VOiCES, SLURP)

Done 2026-09-05 06:11:36–06:46 UTC (corpus preparation) and 14:40:47–15:26:05
UTC (the engine passes); the box's clock is UTC. Full record with
every command, its wall time and its output: **`bench/04/corpus-far/CORPUS.md`**,
which cites the thirteen verbatim captures in `bench/04/corpus-far/logs/` —
`s3-bucket-listing.txt`, `download-voices.txt`, `checksums-archives.txt`,
`voices-devkit-composition.txt`, `select-voices.txt`,
`voices-refs-and-distances.txt`, `to_wav-voices.txt`, `verify-voices.txt`,
`zenodo-4274930.txt`, `download-slurp.txt`, `select-slurp.txt`,
`to_wav-slurp.txt`, `verify-slurp.txt`. How to reproduce it:
`bench/04/corpus-far/README.md`. Nothing was installed, no `sudo`, no venv
written to; like Part A this is system `python3` 3.12.3 and the standard
library only, with the FLAC decode going through Part A's own ctypes binding to
the system `libsndfile.so.1` (`bench/04/corpus-far/flacwav.py` imports
`SndFile` out of `bench/04/corpus/flac2wav.py`; that file was not modified).

The brief's Part F was "Ryan's corpus, when it exists". Ryan cannot record it,
so the planning session amended Part F to two public far-field sets. This
section records **the corpus preparation first, then the engine passes over the
two manifests** ("The engine results", below): seven engines × two manifests,
unpaced, WER only, plus a 20-file paced check.

The audio is outside the repo, under `~/corpora/voices/` and `~/corpora/slurp/`,
and is not committed. What is committed is the two manifests, the five scripts
(`flacwav.py`, `select_voices.py`, `select_slurp.py`, `to_wav.py`,
`wer_by_group.py`),
`CORPUS.md`, `README.md` and `logs/`.

### Why two sets

Neither answers the question alone; together they bracket it. Part A is read
speech at a close mic. VOiCES is that same kind of speech played through a
loudspeaker and re-recorded across four real rooms with distractor noise — it
answers *does the room break it*. SLURP is people speaking commands to a voice
assistant, recorded simultaneously on a headset and on far-field mics — it
answers *does the phrasing and the length break it*, which is what the robot
will actually hear.

| | Part A LibriSpeech | VOiCES | SLURP |
|---|---|---|---|
| utterances | 200 | 200 | 200 |
| total audio | 1678.39 s (27.97 min) | 3144.03 s (52.40 min) | 616.87 s (10.28 min) |
| min / p50 / mean / p95 / max | 1.42 / 6.58 / 8.39 / 17.96 / 28.41 s | 3.67 / 15.94 / 15.72 / 16.80 / 24.80 s | 0.90 / 2.75 / 3.08 / 5.89 / 19.45 s |
| under-8 s rows | 119 | **3** | **198** |
| reference words, full / under-8 s | 4358 / 1522 | 8623 / **36** | 1451 / 1369 |
| mic distance | close-talk | 0.97–9.83 m, measured | far-field, not published |
| licence | CC BY 4.0 | CC BY 4.0 | audio **CC BY-NC 4.0**, text CC BY 4.0 |

**Do not quote a VOiCES under-8 s WER.** Three utterances and 36 reference
words is noise. Quote VOiCES on the full set and SLURP on both. That split is a
property of the corpora, not of the draws: of the 200 source segments in the
whole VOiCES test index exactly three are under 8 s, and no seed changes that.

### Licence, and the one restriction that matters

VOiCES is CC BY 4.0, "free for commercial, academic, and government use"
(project page). SLURP is dual-licensed: the GitHub repo's textual data —
transcripts and metadata, which is what the manifest holds — is CC BY 4.0, but
**the Zenodo audio is CC BY-NC 4.0, non-commercial**. The SLURP audio is used
here **for evaluation only**: to measure engines, never as training data, and
nothing derived from it ships in the robot. Neither corpus's audio is
redistributed by this repo. A less restrictive SLURP audio licence is available
from Emotech on request (`info@emotech.co`) if that ever becomes relevant.

### Source: VOiCES

| | |
|---|---|
| corpus | VOiCES (SRI International + Lab41/In-Q-Tel), CC BY 4.0, 16 kHz mono 16-bit WAV |
| bucket | `lab41openaudiocorpus`, anonymous HTTPS (`which aws` finds nothing) |
| object | `https://lab41openaudiocorpus.s3.amazonaws.com/VOiCES_devkit.tar.gz` |
| archive SHA-256 | `dd79fd878bcf0faa250a918e13e8f1f0a19463ce1dc29bc343c3a55d0fa72329` |
| archive size | 29,543,349,376 bytes (27.51 GiB) |
| download | **16:52.50** wall (1012.5 s), 27.83 MiB/s, 7% CPU, 06:11:36–06:28:29 |
| object | `https://lab41openaudiocorpus.s3.amazonaws.com/recording_data.tar.gz`, 59,238,743 bytes, SHA-256 `45c573afc80de8a027b2c870c77dac548bc6c90ac6c475e059193699607396fc`, 2.2 s |
| documentation | <https://iqtlabs.github.io/voices/Lab41-SRI-VOiCES_README/> — the archives contain no README |
| refs file used | `VOiCES_devkit/references/test_index.csv` (6400 rows) |
| refs cross-check | `VOiCES_devkit/references/filename_transcripts` (999,168 rows) — the readme's `Lab41-SRI-VOiCES.refs` |
| audio members | `VOiCES_devkit/distant-16k/speech/test/<room>/<distractor>/sp<spk>/<id>.wav` |

Lab41 publishes no checksum for these objects (the S3 ETags are multipart), so
the SHA-256s above are recorded as observed, not verified upstream.

**Total downloaded for VOiCES: 29,602,588,119 bytes in 16 min 55 s, to obtain
200 files totalling 97 MB.** That is not the plan the brief had — see "What
went differently" below.

Three further passes over the archive, each a full sequential gzip decompress
because a `.tar.gz` cannot be seeked: **2 min 2 s** to write the member index
(20,255 members, 35.1 GiB uncompressed) and extract the non-WAV members, which
skipped anything over 200 MB and so got **five of the seven `references/`
files**; a second **2 min 3 s** pass for `filename_transcripts`
(304,872,725 B), which is the one the cross-check needs; then **1 min 40 s** to
pull out the 200 selected WAVs. `references/time_values.csv` (273,687,942 B)
was never extracted — nothing here needs it.

### Source: SLURP

| | |
|---|---|
| corpus | SLURP (Bastianelli et al., EMNLP 2020), audio CC BY-NC 4.0 |
| URLs, from `scripts/download_audio.sh` | `https://zenodo.org/record/4274930/files/slurp_real.tar.gz` and `.../slurp_synth.tar.gz` — only `slurp_real` was fetched; `slurp_synth` is TTS, not a microphone |
| archive size | 3,918,185,662 bytes (3.65 GiB) — the repo README's "around 6GB" is both archives extracted |
| archive MD5 | `9efc0f058ced47bf5131c7cb2cade513` — **matches the value Zenodo publishes** |
| archive SHA-256 | `7f8fdd5e58960d22d2d0557612a407dd57bfa6188776f2d4fd47926a68b18dd5` |
| download | **30:36.28** wall (1836.3 s), 2.03 MiB/s (Zenodo's rate, not the box's — the VOiCES download ran concurrently at 27.8 MiB/s), 06:12:17–06:42:53 |
| extract | `tar -xzf slurp_real.tar.gz`, **18.8 s** → 72,395 FLACs, 3.8 GB |
| metadata | `dataset/slurp/test.jsonl` (3,267,569 B) and `dataset/slurp/metadata.json` (18,473,896 B) from the repo at `master`, plus both `LICENSE.txt` files |

**Total downloaded for SLURP: 3,939,935,547 bytes in 30 min 36 s** — archive
3,918,185,662 + `test.jsonl` 3,267,569 + `metadata.json` 18,473,896 + the two
`LICENSE.txt` (583 + 287) + `README.md` 7,550.

### The VOiCES file-name scheme

Eleven dash-separated fields, from the corpus readme and confirmed against all
999,168 `query_name` values in `recording_data/distances.csv`:

```
Lab41-SRI-VOiCES-<room>-<distractor>-sp<spk>-ch<chap>-sg<seg>-mc<n>-<type>-<loc>-dg<deg>.wav
Lab41-SRI-VOiCES-src-sp<spk>-ch<chap>-sg<seg>.wav                     (source audio)
```

- **room** `rm1` 146"×107"×107", `rm2` 225"×158"×109", `rm3`, `rm4`
- **distractor** `none`, `musi` music, `tele` television, `babb` babble
- **sp / ch** the LibriSpeech speaker and chapter the source came from; **sg**
  is VOiCES's own segment number inside the chapter, *not* a LibriSpeech
  utterance index
- **mic type** `stu` cardioid dynamic studio, `lav` omni condenser lavalier,
  `bar`, `mem`; **mic location** `clo` closest on table, `mid` mid-distance on
  table, `far` farthest on stand, `beh` behind the speaker, `cec`/`ceo`
  ceiling, `tbo`/`tbc` table, `wal` wall, `ds1`–`ds3` near a distractor,
  `sho`/`ref`/`obs`
- **dg** loudspeaker rotation, `dg000`–`dg180` in 10° steps

### Selection: VOiCES

`bench/04/corpus-far/select_voices.py`, seed **20260905**, `n` 200, **0.052 s**.

`references/test_index.csv` is a clean factorial — 200 distinct source segments
× 32 cells = 6400 rows, exactly one row per (segment, cell), which the script
asserts. Sampling rows would have drawn the same sentence up to 32 times, so
the draw is over *segments*: a bag of 200 cell labels is built from each cell's
quota (`200 = 32×6 + 8`, so eight randomly chosen cells get 7 and the other 24
get 6), the segments and the bag are each shuffled with `random.Random(20260905)`
and zipped. The result is **200 rows, 200 distinct source segments, 200
distinct transcripts, 100 distinct LibriSpeech speakers**.

Counts per stratum (`room` × `distractor` × mic position):

| | none | musi | tele | babb |
|---|---|---|---|---|
| rm1 clo / far | 6 / 6 | 7 / 7 | 6 / 6 | 6 / 6 |
| rm2 clo / far | 6 / 6 | 7 / 6 | 6 / 7 | 6 / 6 |
| rm3 clo / far | 6 / 6 | 7 / 6 | 7 / 6 | 7 / 7 |
| rm4 clo / far | 6 / 6 | 6 / 6 | 6 / 6 | 6 / 6 |

Marginals: `rm1` 50 / `rm2` 50 / `rm3` 52 / `rm4` 48; `none` 48 / `musi` 52 /
`tele` 50 / `babb` 50; `clo` 101 / `far` 99.

Distance from mic to the foreground loudspeaker, from
`recording_data/distances.csv`, for the rows actually drawn — constant per
(room, mic), so these are exact:

| room | `clo` | `far` |
|---|---|---|
| rm1 | 38 in / **0.97 m** (n=25) | 119 in / **3.02 m** (n=25) |
| rm2 | 80 in / **2.03 m** (n=25) | 228 in / **5.79 m** (n=25) |
| rm3 | 67 in / **1.70 m** (n=27) | 281 in / **7.14 m** (n=25) |
| rm4 | 72 in / **1.83 m** (n=24) | 387 in / **9.83 m** (n=24) |

The brief's target case for the robot is 1–3 m: that is `rm1-far`, `rm2-clo`,
`rm3-clo` and `rm4-clo`, 101 of the 200 rows. The `far` mics in rm2–rm4
(5.8–9.8 m) are further than the robot will be used at and are the pessimistic
end of the set.

**Reference field: the `transcript` column of
`VOiCES_devkit/references/test_index.csv`**, joined by `query_name` — already
lower case, no punctuation, apostrophes kept. Cross-checked against
`references/filename_transcripts` for every row: **200 of 200 identical**.
`source_id` in the manifest is the source segment stem, e.g.
`Lab41-SRI-VOiCES-src-sp4899-ch032639-sg0029` = LibriSpeech speaker 4899,
chapter 32639, VOiCES segment 29.

### Selection: SLURP

`bench/04/corpus-far/select_slurp.py`, seed **20260905**, `n` 200, **0.152 s**.

Far-field means "no `-headset` suffix", which is the convention the SLURP
README states. Of the 2974 test-split entries, **2856 have at least one
far-field recording** (6797 in total); the other 118 were recorded on the
headset only. Every far-field file named in `test.jsonl` was present in the
extracted archive — nothing missing.

The brief asked to balance over recording position or headset type if the
metadata carries it. **It does not.** The complete per-recording field sets are
`file`, `wer`, `ent_wer`, `status` in `test.jsonl` and `ansid`, `recid`,
`status`, `usrid` in `metadata.json`: no microphone id, no distance, no room,
no device. The only far-field structure SLURP publishes is the binary
headset/not-headset file-name suffix. `usrid` encodes speaker gender and
whether English is their first language, so the speaker mix is reported but not
stratified on.

The strata used instead are the **18 SLURP scenarios**, at 11 each with the two
remainder rows going to `calendar` and `lists` (`200 = 18×11 + 2`); one
far-field recording per selected entry, chosen with the same rng.

| scenario | pool | drawn | | scenario | pool | drawn |
|---|---|---|---|---|---|---|
| alarm | 95 | 11 | | music | 77 | 11 |
| audio | 61 | 11 | | news | 121 | 11 |
| calendar | 389 | **12** | | play | 377 | 11 |
| cooking | 69 | 11 | | qa | 275 | 11 |
| datetime | 103 | 11 | | recommendation | 90 | 11 |
| email | 253 | 11 | | social | 97 | 11 |
| general | 178 | 11 | | takeaway | 56 | 11 |
| iot | 212 | 11 | | transport | 118 | 11 |
| lists | 136 | **12** | | weather | 149 | 11 |

200 rows, 18 scenarios, 39 distinct actions, 89 distinct speakers. Speaker mix
from `usrid`, reported not stratified: gender F 102 / M 76 / unknown 22; first
language other 96 / English 82 / unknown 22.

**Reference field: the `sentence` field of `dataset/slurp/test.jsonl`.** That
is SLURP's normalised transcript — lower case, no punctuation, numerals spelled
out — and it is what the published SLURP ASR recipes score against.
`metadata.json` carries two near-alternatives; over all 2974 test entries
`sentence` equals `sentence_normalised` for 2685 (90.3%) and
`sentence_original` for 455. Where they differ, `sentence_normalised` is often
the worse ASR reference, because it is a normalisation of the *prompt*: it
drops words (`"send email to"` where the utterance is `"send email to
jessica"`) and mis-expands numbers (`9:30` → `"nine hundred and thirty"`).
`select_slurp.py --reference-field sentence_normalised` builds the alternative
if anyone wants to compare; the committed manifest is the default.

### Conversion and verification

`bench/04/corpus-far/to_wav.py`, one script, two source modes.

| | VOiCES | SLURP |
|---|---|---|
| source | WAV members inside `VOiCES_devkit.tar.gz` (no per-file keys exist) | FLAC under `~/corpora/slurp/slurp_real/` |
| source format | **every one 16000 Hz / 1 ch / 16-bit**, checked from the RIFF header | **every one 16000 Hz / 1 ch / 16-bit**, checked from the FLAC STREAMINFO |
| what happened | extracted, nothing resampled or re-encoded | decoded through the system `libsndfile` 1.2.2; a container change, bit-exact |
| wall | 100.32 s (one more streaming pass over 27.5 GiB), 31.3× realtime | 0.08 s, 7450× realtime |
| output | `~/corpora/voices/wav/`, 97 MB | `~/corpora/slurp/wav/`, 20 MB |

`to_wav.py` refuses any input that is not 16 kHz mono rather than resampling
silently, and would have re-encoded a non-conforming VOiCES WAV through
libsndfile; neither path fired. Both manifests' `sha256` columns are the
SHA-256 of the converted WAV.

`--verify` checks three things per row — SHA-256 against the manifest, RIFF
header against 16 kHz mono PCM16, frame count against `duration_s`:

```
voices  verified 200 rows: 0 missing, 0 sha256 mismatches, 0 format mismatches, 0 duration mismatches
        total audio 3144.03 s (52.40 min)
slurp   verified 200 rows: 0 missing, 0 sha256 mismatches, 0 format mismatches, 0 duration mismatches
        total audio  616.87 s (10.28 min)
```

Both manifests were also fed through Part A's `bench/04/wer.py` unmodified,
with the reference fed back as the hypothesis, to fix the N a real run must
reproduce: VOiCES N = 8623 full / 36 under-8 s, SLURP N = 1451 full / 1369
under-8 s, WER 0.0000 in all four cases. Extra manifest columns are ignored by
`wer.py`, so no change to it was needed.

### What went differently from the brief

| the brief said | what happened |
|---|---|
| list `distant-16k/` in `lab41openaudiocorpus`, GET the 200 objects, record their bytes and time | **the bucket holds five objects and no key prefixes at all** — the captured `?list-type=2` listing (`logs/s3-bucket-listing.txt`) returns `KeyCount 5` and no `CommonPrefixes`; the `?delimiter=/` and `?prefix=distant-16k` probes are reported in `CORPUS.md` but were not captured verbatim. `distant-16k` is a directory *inside* the tarballs. 29.6 GB had to come down to obtain 97 MB, and the per-file byte/time figure does not exist |
| fetch the corpus README/docs and the `.refs` file from the bucket | the archives contain no README; the documentation is the project site. The `.refs` file is `VOiCES_devkit/references/filename_transcripts`, 999,168 rows, extracted from the archive |
| balance mic position over `clo`/`mid`/`far` plus one obstructed/behind position | **the devkit has speech for `mc01-stu-clo` and `mc05-stu-far` only** — by design: "for each source recording we retained all of the VOiCES recordings from microphones 1 and 5, the nearest and furthest mics". `mid`/`beh` speech exists only in `VOiCES_release.tar.gz`, 448,753,406,236 bytes, which was not downloaded. The mic axis has two levels, not four |
| rooms `rm1`/`rm2` | the devkit has all four rooms and all four are used, so the cell count is still 32 (4 × 4 × 2) and the reverberation range is wider, not narrower |
| SLURP: balance over recording position / headset type | **no such field exists** in either `test.jsonl` or `metadata.json`. Balanced over the 18 scenarios instead; the far-field/close-talk distinction is the file-name suffix only |
| SLURP audio ≈ 6 GB | `slurp_real.tar.gz` is 3.92 GB; 6 GB is the repo README's figure for `slurp_real` + `slurp_synth` extracted |
| report every metric on the under-8 s subset | VOiCES cannot support it — 3 rows, 36 words. SLURP carries it with 198 of 200 rows |

Nothing here was worked around by substituting a different dataset or a
different draw; the deviations are recorded and the manifests are the best
draws the available data allows.

### The engine results

Done **2026-09-05 14:40:47 – 15:26:05 UTC, 45 minutes 18 seconds end to end**,
of which the measurement itself is **14:40:53 – 15:21:22, 40 m 29 s**: fourteen
full passes (seven engines × two manifests, 996 s of pass wall) plus three
paced subset runs (1021 s), **33 m 37 s of pass wall** in total, **7.57 hours
of audio fed** (7 × 3144.03 s + 7 × 616.87 s + 3 × 304.64 s = 27,240 s). The remaining ~5 minutes is the table and this section. The
harness changes in the next subsection were written earlier, off the GPU, while
Part D was still running. Every pass ran **200/200 utterances with zero errors
and zero timeouts**. Tier A (PID
2167803, `:8000`) and Tier B (PID 1176880, `:8004`) were up and `/health` 200
before the first pass and after the last, and neither was touched; at the end
Tier A had been up 9 h 31 m and Tier B 17 h 25 m, the same processes Part C and
Part D measured under. Part D's chain had finished — its last arm ended 14:37:21 and
`bench/04/runs/partD/analysis.json` was written 14:37:31 — and no `loadgen.py` /
`stream_feed.py` / `gpu_sample.sh` was running before the first Part F pass
started. Box state either side is
`bench/04/runs/partF/{START,END}.txt`; at the end the only CUDA contexts on the
device were the two vLLM engines and the desktop's, i.e. Part F left nothing
behind.

Generated table with every column: **`bench/04/runs/partF/TABLE.md`**. Per-pass
directories: `bench/04/runs/partF/{voices,slurp}/<engine>/` — `utterances.jsonl`,
`summary.json`, `hyps.tsv`, `wer-full.{csv,txt}`, `wer-under8s.{csv,txt}`,
`per_utt.csv`, `gpu.csv`, `pass-summary.txt`,
`pre-pass.txt`, `post-pass.txt`.

#### What was changed to run it, and why the numbers are still comparable

Part F reports **WER only**; its latency columns are Part C's, carried over
unchanged. Feeding 52 minutes of VOiCES and 10 minutes of SLURP at wall-clock
pace to seven engines would have been ~8 hours of mostly-sleeping harness for
numbers that were already measured, so `bench/04/stream_feed.py` gained
`--no-pace`: the same 80 ms chunks with the same `audio_time_end_s`
bookkeeping, handed to the adapter the moment the previous call returns
instead of on the wall clock. Two smaller additions: `--limit-ids FILE`
(`--subset-file`), to run a named subset of manifest rows, and
`bench/04/corpus-far/wer_by_group.py`, which joins `wer.py`'s `per_utt.csv` to
the manifests' extra columns and pools S/I/D/N inside each group.

- **The default path is unchanged.** A mock dry-run (`--dry-run --limit 5`)
  before and after the edit produced **identical `hyps.tsv`, an identical
  JSONL key set, and zero differing fields outside the timings**, and an
  identical `summary.json` key set — but that comparison was run in a scratch
  directory and **no capture of it was kept**, so this bullet is a statement by
  the session that made the edit, not something the committed files prove. What
  the files do prove is the labelling in the next bullet. A paced run writes no `paced` key at all,
  so its absence means the Part C default. Part D's chain was running against
  the same file while Step 1 was written; because the default is byte-identical
  its passes are unaffected.
- **An unpaced run cannot be mistaken for a paced one.** Every record carries
  `"paced": false`; `summary.json` carries `"paced": false`,
  `"pacing_mode": "unpaced"`, a `pacing_warning` string, and
  `"pacing": "unpaced"` inside each latency stat block; the printed metrics
  open with an `UNPACED` banner. The metric *keys* are unchanged so
  `run_pass.sh` and `mktable.py` still work. **No latency in this section comes
  from a Part F run.**
- **And the transcripts really are schedule-independent.** See the check below.

#### The paced-vs-unpaced check

The three streaming engines were re-run over a 20-file VOiCES subset
(`bench/04/runs/partF/voices-subset20.ids`, drawn by
`bench/04/runs/partF/select_subset20.py`, seed **20260905**, balanced exactly
5/5/5/5 over rooms, 5/5/5/5 over distractors and 10/10 over mics) **at
real-time pace with `--gap 1.0`** — the Part C regime, `feed_overrun_s` p50
0.4–1.1 ms — and each final transcript was compared with the same id's
transcript from the unpaced full-VOiCES pass, after `wer.py`'s normalisation.

| engine | ids | identical | mismatched | verdict |
|---|---:|---:|---:|---|
| `parakeet_stream` | 20 | **20** | **0** | the unpaced WER is the paced WER |
| `nemo_speech_stream` | 20 | **20** | **0** | the unpaced WER is the paced WER |
| `nemo` (`[70,13]`) | 20 | **20** | **0** | the unpaced WER is the paced WER |

**60 of 60 transcripts identical. No engine needed a paced re-run.** That is
the expected result and it is worth saying why: `parakeet_stream` and
`nemo_speech_stream` bind synchronous C APIs, so the chunk that produced a
hypothesis produced it inside `feed()`; `nemo`'s adapter hands chunks to a
worker thread over an unbounded queue that it drains in order. In all three the
model sees the same chunk sequence either way. Record: `paced-check.md`,
`paced-check.json`, and the runs themselves under `voices-paced20/`.

#### The table

WER is pooled — (S + I + D) / N — by `bench/04/wer.py`, the same scorer and the
same normalisation as Part A and Part C. **VOiCES has 3 rows under 8 s
(N = 36 words); no VOiCES under-8 s WER is quoted anywhere here.** SLURP has
198 of 200 rows under 8 s, and that column is the one that speaks for the
length of thing said to a robot.

| engine | mode | LibriSpeech full (Part C) | LibriSpeech under_8s (Part C) | **VOiCES** | **SLURP full** | **SLURP under_8s** | paced check |
|---|---|---|---|---|---|---|---|
| `parakeet_stream` | streaming | 3.51 % | 4.53 % | **18.87 %** (S 850 / I 55 / D 722 / N 8623) | **31.77 %** | **32.36 %** (S 270 / I 51 / D 122 / N 1369) | 20/20 identical |
| `nemo_speech_stream` | streaming | 2.68 % | 3.29 % | **14.37 %** (S 592 / I 41 / D 606) | **21.30 %** | **22.21 %** (S 169 / I 43 / D 92) | 20/20 identical |
| `nemo` `[70,13]` | streaming | 2.29 % | 2.89 % | **12.98 %** (S 564 / I 39 / D 516) | **15.09 %** | **15.56 %** (S 142 / I 37 / D 34) | 20/20 identical |
| `nemo_speech_tdt` | batch | 2.04 % | 2.30 % | **10.23 %** (S 551 / I 37 / D 294) | **15.16 %** | **15.85 %** (S 141 / I 50 / D 26) | n/a |
| `parakeet_tdt` | batch | 2.04 % | 2.17 % | **9.00 %** (S 458 / I 32 / D 286) | **16.68 %** | **17.46 %** (S 162 / I 47 / D 30) | n/a |
| `nemo_canary` | batch | 1.86 % | 1.97 % | **10.54 %** (S 213 / I 20 / D 676) | **17.57 %** | **18.41 %** (S 155 / I 82 / D 15) | n/a |
| `ct2` (Whisper large-v3-turbo) | batch | 2.02 % | 2.69 % | **12.55 %** (S 653 / I 98 / D 331) | **14.96 %** | **15.56 %** (S 142 / I 33 / D 38) | n/a |

Part C's latency columns are unchanged and are in `TABLE.md` beside these; the
pass wall times there are unpaced feeding times (16 s to 2 m 43 s per 200
utterances) and are a property of the harness, not of the engine.

#### Rankings

**VOiCES, 200 utterances, N = 8623** (does the room break it):

| rank | engine | WER | | rank | engine | WER |
|---:|---|---:|---|---:|---|---:|
| 1 | `parakeet_tdt` | **9.00 %** | | 5 | `nemo` | 12.98 % |
| 2 | `nemo_speech_tdt` | 10.23 % | | 6 | `nemo_speech_stream` | 14.37 % |
| 3 | `nemo_canary` | 10.54 % | | 7 | `parakeet_stream` | 18.87 % |
| 4 | `ct2` | 12.55 % | | | | |

**SLURP under_8s, 198 utterances, N = 1369** (does the phrasing and the length
break it) — the closest thing in this task to what the robot will hear:

| rank | engine | WER | streaming? |
|---:|---|---:|---|
| 1= | `ct2` (Whisper large-v3-turbo) | **15.56 %** | no |
| 1= | `nemo` `[70,13]` | **15.56 %** | **yes** |
| 3 | `nemo_speech_tdt` | 15.85 % | no |
| 4 | `parakeet_tdt` | 17.46 % | no |
| 5 | `nemo_canary` | 18.41 % | no |
| 6 | `nemo_speech_stream` | 22.21 % | yes |
| 7 | `parakeet_stream` | 32.36 % | yes |

SLURP full (200 utterances, N = 1451) is the same order: `ct2` 14.96 %, `nemo`
15.09 %, `nemo_speech_tdt` 15.16 %, `parakeet_tdt` 16.68 %, `nemo_canary`
17.57 %, `nemo_speech_stream` 21.30 %, `parakeet_stream` 31.77 %.

#### VOiCES by room, by distractor, by microphone distance

`bench/04/corpus-far/wer_by_group.py`, per engine, also written per pass as
`wer-by-group.md`.

**By room.** The rooms are not just bigger, they are *further*: the drawn
rows' measured mic-to-loudspeaker distances are rm1 0.97 / 3.02 m, rm2 2.03 /
5.79 m, rm3 1.70 / 7.14 m, rm4 1.83 / 9.83 m (`clo` / `far`,
`bench/04/corpus-far/README.md`). So most of the room effect below is the
distance effect in the next table, not reverberation on its own.

| engine | `rm1` (50) | `rm2` (50) | `rm3` (52) | `rm4` (48) | all |
|---|---:|---:|---:|---:|---:|
| `parakeet_stream` | 8.10 % | 9.99 % | 32.66 % | 23.75 % | **18.87 %** |
| `nemo_speech_stream` | 5.59 % | 5.98 % | 26.54 % | 18.52 % | **14.37 %** |
| `nemo` | 4.74 % | 4.95 % | 24.18 % | 17.27 % | **12.98 %** |
| `nemo_speech_tdt` | 3.93 % | 4.06 % | 17.80 % | 14.64 % | **10.23 %** |
| `parakeet_tdt` | 3.03 % | 2.75 % | 16.62 % | 13.10 % | **9.00 %** |
| `nemo_canary` | 1.85 % | 2.43 % | 20.86 % | 16.36 % | **10.54 %** |
| `ct2` | 4.08 % | 4.15 % | 24.49 % | 16.65 % | **12.55 %** |

**By distractor** (`none` is the quiet condition; `babb` babble, `musi` music,
`tele` television):

| engine | `none` (48) | `musi` (52) | `tele` (50) | `babb` (50) | all |
|---|---:|---:|---:|---:|---:|
| `parakeet_stream` | 9.05 % | 17.01 % | 18.21 % | 30.80 % | **18.87 %** |
| `nemo_speech_stream` | 6.22 % | 12.52 % | 13.27 % | 25.09 % | **14.37 %** |
| `nemo` | 5.37 % | 10.86 % | 11.96 % | 23.37 % | **12.98 %** |
| `nemo_speech_tdt` | 3.72 % | 8.26 % | 8.38 % | 20.20 % | **10.23 %** |
| `parakeet_tdt` | 3.44 % | 7.36 % | 6.73 % | 18.12 % | **9.00 %** |
| `nemo_canary` | 2.92 % | 7.05 % | 8.28 % | 23.51 % | **10.54 %** |
| `ct2` | 4.95 % | 10.77 % | 11.48 % | 22.64 % | **12.55 %** |

**By microphone.** The VOiCES devkit publishes speech for **microphones 1 and 5
only** — `stu-clo` (0.97–2.03 m across the four rooms) and `stu-far` (3.02 m
out to 9.83 m). **There is no
`mid` and no obstructed/behind microphone in this corpus**: those exist only in
the 448 GB full release, which was not downloaded. The mic axis has two levels,
not the four the brief originally imagined.

| engine | `clo` (101) | `far` (99) | far ÷ clo | all |
|---|---:|---:|---:|---:|
| `parakeet_stream` | 9.00 % | 29.41 % | 3.3× | **18.87 %** |
| `nemo_speech_stream` | 5.43 % | 23.92 % | 4.4× | **14.37 %** |
| `nemo` | 4.94 % | 21.57 % | 4.4× | **12.98 %** |
| `nemo_speech_tdt` | 3.50 % | 17.42 % | 5.0× | **10.23 %** |
| `parakeet_tdt` | 2.56 % | 15.88 % | 6.2× | **9.00 %** |
| `nemo_canary` | 2.00 % | 19.67 % | 9.8× | **10.54 %** |
| `ct2` | 4.53 % | 21.11 % | 4.7× | **12.55 %** |

**And at the distance the robot actually works at.** `bench/04/corpus-far/README.md`
identifies the 1–3 m cells in this draw as `rm1-far` (3.02 m), `rm2-clo`
(2.03 m), `rm3-clo` (1.70 m) and `rm4-clo` (1.83 m) — 101 of the 200 rows,
N = 4421. The other 99 rows are 5.79 m to 9.83 m, further than a Reachy will
ever be spoken to from. Scored on the robot's own band only:

| engine | WER, 1–3 m cells | S | I | D | vs. all 200 rows |
|---|---:|---:|---:|---:|---:|
| `nemo_canary` | **2.22 %** | 71 | 7 | 20 | 10.54 % |
| `parakeet_tdt` | **2.67 %** | 95 | 14 | 9 | 9.00 % |
| `nemo_speech_tdt` | **3.69 %** | 123 | 15 | 25 | 10.23 % |
| `ct2` | **4.43 %** | 153 | 17 | 26 | 12.55 % |
| `nemo` | **5.02 %** | 170 | 24 | 28 | 12.98 % |
| `nemo_speech_stream` | **5.79 %** | 194 | 23 | 39 | 14.37 % |
| `parakeet_stream` | **9.59 %** | 329 | 24 | 71 | 18.87 % |

Read that as the optimistic bracket and the headline VOiCES column as the
pessimistic one: at 1–3 m in a real room with real distractors, the engines
land at **2.2 % to 9.6 %** — 0.4 to 2.4 points above their LibriSpeech
full-set numbers for the four batch engines and 2.7 to 6.1 points above for the
three streaming ones,
which is a far milder degradation than the full-set column suggests, and it is
the bracket Part E should quote. The engine ordering is unchanged, and
`parakeet_stream` is still last by a factor of four against the best.

#### What Part F changes

1. **Read-speech WER stops predicting, exactly as the brief said it would.**
   Every engine is **4.4× to 6.2×** worse on VOiCES than on LibriSpeech, and
   **5.4× to 9.3×** worse on SLURP under-8 s than on LibriSpeech under-8 s. The
   best number in the whole task, `nemo_canary` at 1.86 %, becomes 10.54 % in a
   room and 18.41 % on short commands. **No Part C WER should be quoted as a
   prediction of what the robot will hear.**

2. **The Part C ordering does not survive.** On LibriSpeech under-8 s the order
   was `nemo_canary` → `parakeet_tdt` → `nemo_speech_tdt` → `ct2` → `nemo`. On
   SLURP under-8 s it is `ct2` = `nemo` → `nemo_speech_tdt` → `parakeet_tdt` →
   `nemo_canary`. Canary falls from 1st to 5th; `nemo` rises from 5th to joint
   1st; `ct2`, 4th on read speech, is joint 1st here. Part E must be written on
   these numbers, not on Part C's.

3. **On the robot's utterance length, the best streaming engine is level with
   the best offline one.** `nemo` (cache-aware `[70,13]`, streaming, partials
   every 1.12 s) scores **15.56 %** on SLURP under-8 s; `ct2` (Whisper
   large-v3-turbo, batch, 0.208 s p50 after end of speech) scores **15.56 %**.
   On LibriSpeech the best streaming engine was 0.92 points behind the best
   batch engine, and Part C concluded a rescore "removes a quarter of the
   streaming errors". **On short far-field commands that gap is gone** — the
   offline rescore buys nothing on SLURP, and buys 4 points on VOiCES
   (`parakeet_tdt` 9.00 % vs `nemo` 12.98 %), i.e. only on long read speech.
   That is the single most consequential number in Part F for the gateway
   design.

4. **The baseline is beaten decisively, and it is a model gap, not a runtime
   gap.** `parakeet_stream` — RRRobot's streaming path — is **last on every
   far-field cut**, in every room, under every distractor, at both microphone
   distances: 18.87 % VOiCES, 32.36 % SLURP under-8 s. `nemo` runs the *same
   architecture* on the English `nemotron-speech-streaming-en-0.6b` checkpoint
   and more than halves the SLURP error (15.56 %); `nemo_speech_stream` runs
   the same English checkpoint through NeMo-Speech.cpp and gets 22.21 %.
   parakeet.cpp is forced onto the multilingual `nemotron-3.5` because it
   cannot read NVIDIA's GGUF of the English one (Part C, C.2 candidate 1). On
   LibriSpeech that cost 1.6 points; here it costs **16.8**.

5. **What actually breaks these engines is distance and babble, not
   reverberation alone.** Moving from the 1 m microphone to the far one
   multiplies WER by **3.3× to 9.8×**; babble multiplies it by **3.4× to 8.1×**
   against the quiet condition; the harder rooms multiply it by **4× to 11×**
   against rm1. The three axes are not independent in this draw, but the
   *direction* of each effect is the same for all seven engines on all three,
   which is what makes the ranking above trustworthy rather than a property of
   one condition. The strict within-axis ordering is not quite universal:
   `parakeet_tdt` alone puts rm2 (2.75 %) below rm1 (3.03 %) and `tele` (6.73 %)
   below `musi` (7.36 %), where the other six have rm1 < rm2 and musi < tele.

6. **Canary's errors are deletions, and that is a different failure mode.** On
   VOiCES its 909 errors are **676 deletions against 213 substitutions** — it
   gives up on audio it cannot hear rather than guessing, which is why it is
   3rd overall while being *best of all seven* at `clo` (2.00 %) and in `rm1`
   (1.85 %). On SLURP the sign flips: **83 insertions of 255 errors**, the
   highest insertion count of any engine, on 2.75-second commands. An engine
   that deletes in a reverberant room and inserts on short commands needs the
   hallucination filter `REWRITE-PLAN.md` already plans, and its confidence
   cannot be read the same way in both regimes.

7. **`nemo_speech_stream` and `nemo` are the same checkpoint in two runtimes,
   and the runtimes disagree by 6.7 points on SLURP** (22.21 % vs 15.56 %),
   having disagreed by only 0.4 points on LibriSpeech under-8 s (3.29 % vs
   2.89 %). The NeMo-Speech.cpp build is q8_0-quantised and runs a `right=1`
   (160 ms) preset; the NeMo one is the unquantised `.nemo` at `[70,13]`
   (1120 ms lookahead). Part F does not separate quantisation from lookahead —
   that is one experiment, and it is the obvious next one if the gateway wants
   NeMo-Speech.cpp's 0.25 s load time and 0.013 s finals at NeMo's accuracy.

#### What Part F did not do

- **No latency, GPU-power or contention measurement.** The passes were unpaced,
  so their latency fields are meaningless by construction and are labelled
  `unpaced`; `gpu.csv` was still sampled at 1 Hz beside every pass and is kept,
  but with the audio compressed 13–150× into the pass window it is not comparable
  with Part C's or Part D's power numbers and none is quoted.
- **No VOiCES under-8 s WER.** Three rows, 36 reference words. The number is in
  the files (`wer-under8s.txt` per pass) and is not quoted.
- **No `mid` or obstructed microphone**, and no `parakeet_stream-eou120m`,
  `nemo-att70x1`, `nemo_speech_stream-eou`, `onnx` or `onnx_parakeet_tdt` row:
  the amended Part F is seven engines, no endpointer or EOU variants. The EOU
  question stays where Part C answered it, on read speech — and it is worth
  saying that Part C's caveat now has teeth, because VOiCES and SLURP both have
  real trailing silence and neither was used to re-measure an endpointer.
- **Nothing was adopted into `deploy/`**, and no adapter, engine or model was
  modified. The only code changes are the three in "What was changed to run
  it", all in the harness and all additive.

#### Reproducing

```bash
# the seven engines over both manifests, unpaced, sequential
bash bench/04/runs/partF/orchestrate.sh          # resume at pass N: orchestrate.sh N

# the paced 20-file check and the transcript comparison
bash bench/04/runs/partF/paced_check.sh

# the table
python3 bench/04/runs/partF/mktable.py

# one pass on its own (identical to what orchestrate.sh does for that row)
MANIFEST=bench/04/corpus-far/voices/manifest.tsv \
  bash bench/04/runs/drive.sh nemo partF/voices/nemo \
  --adapter-opt att_context=70,13 --no-pace --gap 0

# one per-group table on its own
python3 bench/04/corpus-far/wer_by_group.py \
  --per-utt bench/04/runs/partF/voices/nemo/per_utt.csv \
  --manifest bench/04/corpus-far/voices/manifest.tsv \
  --group room --group distractor --group mic
```

## Acceptance

The brief's five bullets, then the parts of this task that are amended, open, or
belong to someone else.

| # | the brief asks | state | evidence |
|---|---|---|---|
| 1 | `bench/04/corpus/manifest.tsv`, `wer.py` and `stream_feed.py` exist and `stream_feed.py --dry-run` runs with no engine | **PASS** | `bench/04/corpus/manifest.tsv` (201 lines: header + 200 rows, seed `20260905`, 40/40 speakers, 27.97 min, 119 rows under 8 s); `bench/04/wer.py` (`--self-test` 14/14, exit 0, `bench/04/corpus/logs/wer-selftest.txt`; end to end over the manifest, `logs/wer-endtoend.txt`); `bench/04/stream_feed.py` with `bench/04/adapters/{base,mock}.py`. `--dry-run` with no manifest prints the mock's usage and exits **0**; `--dry-run --limit 5` returns the mock's configured delays to within 1–4 ms (Part B, dry-run validation 1 and 5) |
| 2 | every Part C candidate has a scoping entry and a build result, pass or fail with the error, and every one that runs has a full-manifest row | **PASS** | `bench/04/scoping.md` §0–§5, whose claims were made before any build (the file was then amended in place — §7 is labelled "added 06:20, after the fact"), all five candidates including the extra one; build results with verbatim errors in C.2 and in `bench/04/engines/{parakeet_cpp,nemo,onnx,ct2,nemo_speech}/BUILD.md`; twelve full-manifest passes, 200/200 utterances with 0 errors and 0 timeouts each, in `bench/04/runs/TABLE.md` and `bench/04/runs/<engine>/`. The one candidate that partly failed — sherpa-onnx's CUDA path — is recorded with its verbatim error *and* measured on the CPU provider, so it still has a row |
| 3 | Part D has both sentences with numbers, or the reason it was not reached | **PASS** | Part D, "What a streaming STT session costs the interactive turn", both sentences: `parakeet_stream` +0.068 s TTFT p50 (+9.2 %), `nemo_speech_stream` +0.034 s (+4.6 %); raw record `bench/04/runs/partD/SUMMARY.md`, `analysis.json`, `<label>/<arm>/` |
| 4 | Part E is written | **PASS** | `## Part E: recommendation` above: one paragraph (NeMo-Speech.cpp beats the baseline on both criteria, with the LibriSpeech under-8 s and the far-field numbers), the separate EOU paragraph, and the Part D cost line |
| 5 | `bench/04/README.md` says how to reproduce every row | **PASS** | `bench/04/README.md`: Part A `corpus/CORPUS.md` + `corpus/README.md`; Part B the harness and `run_pass.sh`; Part C `runs/orchestrate.sh` with the twelve-row table and per-engine sections pointing at each `engines/<name>/BUILD.md` and its `run.sh`/`run.py`; **Part D** `runs/partD/run_part_d.sh`; **Part F** `corpus-far/README.md` and `runs/partF/orchestrate.sh`, `paced_check.sh`, `mktable.py`, `wer_by_group.py`. The Part D and Part F sections and the four empty per-engine pointers were added by this session; no existing section was rewritten |

### Part F, as amended

The brief's Part F was "Ryan's corpus, when it exists", not blocking. Ryan
cannot record it, so the planning session amended Part F to **two public
far-field sets**, and both were prepared and run:

- **Both corpora run.** VOiCES (200 utterances, 52.40 min, measured mic
  distances 0.97–9.83 m) and SLURP (200 utterances, 10.28 min, 198 rows under
  8 s), seven engines × two manifests = fourteen full passes, **200/200
  utterances with 0 errors and 0 timeouts in every pass**
  (`bench/04/runs/partF/TABLE.md`, `bench/04/corpus-far/CORPUS.md`).
- **Paced check 60/60.** The three streaming engines were re-run over a
  balanced 20-file VOiCES subset at real-time pace and every transcript matched
  the unpaced pass after normalisation — **20/20 for each of `parakeet_stream`,
  `nemo_speech_stream` and `nemo`, 60 of 60 identical**, so the unpaced WER is
  the paced WER (`bench/04/runs/partF/paced-check.md`, `paced-check.json`).
- **Part F reports WER only.** No latency, GPU-power or contention number comes
  from a Part F pass; the latency columns in its table are Part C's, and every
  unpaced run labels itself `"paced": false` / `"pacing_mode": "unpaced"`.
- **Part E was written on these numbers**, as the amendment requires: the Part C
  ordering does not survive far field (Canary 1st → 5th, `ct2` 4th → joint 1st),
  and no Part C WER is quoted as a prediction of what the robot will hear.
- **No VOiCES under-8 s WER is quoted anywhere**: that subset is 3 rows and 36
  reference words, and no seed changes it.

### Ryan's parts

| item | state |
|---|---|
| the Reachy microphone corpus (30–60 utterances, 1–3 m, fan/room/music) | **superseded**, per the planning session: `bench/04/corpus-far/` (VOiCES + SLURP) replaced it and Part F was amended to those two sets. It is not blocking anything, and if Ryan ever records it, the Part A manifest format and `bench/04/runs/partF/orchestrate.sh` will run it unchanged |
| the 28 V adapter test | **open**, not part of this task |
| the QSFP port check | **open**, not part of this task |
| the bare-board weighing | **open**, not part of this task |
| the wall meter | **open**, not part of this task |

### Findings for other briefs

Everything below was measured in this task and answers a question some other
part of the plan asked.

1. **NeMo installs on arm64, from PyPI wheels, with no container and no source
   build** — `nemo_toolkit[asr]` 3.0.0 resolved in 1.47 s and installed in
   1 m 24 s (148 packages) into a `uv` venv on CPython 3.12.14, with
   `torch 2.14.0+cu130`; both a cache-aware streaming model and Canary load on
   the GPU and transcribe. That **clears the `REWRITE-PLAN.md` §9 risk row "NeMo
   will not build on arm64 for the diarizer"**
   (`bench/04/engines/nemo/BUILD.md`). And the diarizer has a second route that
   needs no Python at all: **`diar_streaming_sortformer_4spk-v2` is already
   pinned in NeMo-Speech.cpp's `model-index.json`** —
   `nvidia/diar_streaming_sortformer_4spk-v2` @ `5240a64075176943f677d30fa2171c780229f341`,
   `diar_streaming_sortformer_4spk-v2.q8_0.gguf`, 147,075,776 B, sha256
   `0679cfeb1ce356d0dea9470b31274f4bfc7eb927497d82005483770666da998a` — pullable
   and SHA-verified by the same binary this task recommends, and `doctor` reports
   the `diarization` feature (`bench/04/engines/nemo_speech/BUILD.md` §2). It was
   not measured; it was out of scope.
2. **ONNX Runtime's CUDA execution provider loads and runs on sm_121.**
   `onnxruntime-gpu==1.29.0` is the first release with an aarch64 wheel at all,
   it is a CUDA 13 build, and `CUDAExecutionProvider` creates a session in
   0.341 s and executes with no "no kernel image" and no PTX JIT complaint. That
   **clears the `REWRITE-PLAN.md` §9 perception row "ONNX Runtime CUDA EP
   unusable on sm_121"**, so the TensorRT-export fallback for the vision models
   is not forced (`bench/04/engines/onnx/BUILD.md` §1).
3. **sherpa-onnx has no usable CUDA build for GB10.** The PyPI wheel bundles a
   CPU-only ONNX Runtime (`Please compile with -DSHERPA_ONNX_ENABLE_GPU=ON`) and
   k2-fsa's `+cuda` aarch64 wheel is a JetPack 4 artefact — ORT 1.11.0,
   `libcudart.so.10.2`, `libcudnn.so.8`, cubins for `sm_53 sm_62 sm_72` only and
   **no PTX** — so it cannot run on this GPU under any setting. It runs on the
   CPU here and does so well (0.015 / 0.047 s finals); a source build with
   `-DSHERPA_ONNX_ENABLE_GPU=ON` is possible and is estimated at half a day
   (`bench/04/engines/onnx/BUILD.md` §2, Part C.7).
4. **CTranslate2 needs a CMake patch for sm_121.** The published aarch64 wheel
   is CPU-only, so a source build is required, and CT2's legacy `FindCUDA`
   silently ignores `-DCMAKE_CUDA_ARCHITECTURES=121` while `-DCUDA_ARCH_LIST=12.1`
   is a hard error (`select_compute_arch.cmake` accepts only a single-digit major
   in CMake 3.28 *and* 3.31). The nine-line fix is committed as
   `bench/04/engines/ct2/cmake-sm121.patch`; cuDNN came from the PyPI
   `nvidia-cudnn-cu13==9.25.1.1` wheel, because there is no system cuDNN and no
   sudo. Build after the patch: 1 m 04.8 s at `-j12` plus 14.3 s of bindings.
5. **There is no `ffmpeg`, no `sox` and no `flac` on this box, and the vLLM
   venv's `torchaudio` 2.11.0 cannot decode anything** — `torchaudio.load` routes
   through torchcodec, which wants FFmpeg's shared libraries (`libavutil.so.61`
   for FFmpeg 9, `.so.60` for 8, and likewise for every older version it tries).
   Any component that loads audio through
   `torchaudio.load`, `soundfile`, or a CLI that shells out to `ffmpeg` will hit
   the same wall. Part A's route around it — a `ctypes` binding to the system
   `libsndfile.so.1` (already installed as a distribution package) plus the
   stdlib `wave` module — is in `bench/04/corpus/flac2wav.py` and is reused
   unmodified by `bench/04/corpus-far/flacwav.py`.
6. **CUDA's free memory follows `MemFree`, not `MemAvailable`, and a third
   context's *creation* can fail while page cache is high.** With Tier A at
   `GPU_MEM_UTIL=0.50` and Tier B at 0.20 holding 77.5 GiB of the 121.6 GiB
   unified pool, `cudaMemGetInfo` reported **1.27 GiB free** and `cudaSetDevice(0)`
   returned **2 (out of memory)** — reproduced from plain CUDA 13.0 C with no
   Python — while `free -h` still said 30 GiB available; parakeet.cpp hit the
   same signature (`ggml_cuda_init` … `cudaSetDevice(id)`) six times during smoke
   tests. Page cache is not reclaimed on CUDA's behalf; the documented remedy
   (`sync && echo 3 > /proc/sys/vm/drop_caches`) needs sudo and was not run. The
   no-sudo workaround is to **create the primary context while the process is
   still small** (`torch.zeros(1, device="cuda")` as the first CUDA call, then
   restore weights to CPU and `.to(device)`), which is what candidate 2's adapter
   does. It did **not** reproduce in Part D, where only one extra context was
   open at a time — recorded as "not seen in that window", not as "cannot
   happen". (`bench/04/engines/onnx/BUILD.md` §1, `bench/04/engines/nemo/BUILD.md`
   §3, `bench/04/engines/parakeet_cpp/BUILD.md` §5.4.)
7. **GPU power sampling at 1 Hz cannot resolve a sub-second ASR burst.** Every
   one of the twelve Part C rows landed between **9.6 W and 12.2 W** mean, and
   the idle box with both tiers up and no STT measured **11.3 W**. A 0.6 B
   streaming ASR at RTF ≈ 0.02–0.03 does its work in bursts far shorter than the
   sampler's period and the two vLLM tiers dominate the reading. The honest
   statement is that **no engine moved GPU power out of the idle band**, not that
   one drew 10.1 W; a per-engine power number on this box needs a faster
   instrument than `bench/04/gpu_sample.sh`. (Under the Part D load the same
   sampler does separate the arms: 21.9 → 23.5 W and 22.0 → 23.1 W mean.)

8. **Correction (task 10 A.5): NeMo-Speech.cpp *does* have a server mode.**
   This task built its adapters against the C ABI and
   `bench/04/engines/nemo_speech/BUILD.md` §6 listed "No `serve` / websocket
   path" among the things it did not do; that has since been read as absence.
   The same binary ships `serve`, an HTTP API and `/v1/realtime` over
   WebSocket, and it is what the voice gateway runs on now — measured, deployed
   and specified in `docs/results/09-voice-gateway-and-robot-deploy.md` B.1 and
   `bench/09/partB/STT-GATEWAY-HANDOFF.md`.

### Follow-ups for the next brief

1. **Separate quantisation from lookahead** for `nemotron-speech-streaming-en-0.6b`:
   NeMo-Speech.cpp runs it q8_0 at a `right=1` (160 ms) preset and scores 22.21 %
   on SLURP under-8 s; NeMo runs the unquantised `.nemo` at `[70,13]` (1120 ms)
   and scores 15.56 %. Six point seven points, two variables, one experiment.
2. **Measure the learned EOU on audio with real trailing silence**, and decide
   how to reach it from the recommended runtime — `.nemo` → `asr`-dialect GGUF
   conversion, or the 120 M model in parakeet.cpp as a second context at
   ~+0.03–0.07 s of TTFT. Neither VOiCES nor SLURP was used to re-measure an
   endpointer, and both have the trailing silence LibriSpeech lacks.
3. **Part D for the model that wins on WER.** Only `parakeet_stream` and
   `nemo_speech_stream` were run under the r6 load; `nemo`'s 2.1 GiB RSS,
   22.4 s load and Python client are unmeasured against the interactive turn, as
   is any two-context (recogniser + EOU) layout.
4. **The rescore decision is now corpus-dependent and needs deciding on
   purpose.** On LibriSpeech a TDT rescore removes a quarter of the streaming
   errors for ~40 ms; on SLURP under-8 s it buys nothing (`nemo` 15.56 % vs
   `nemo_speech_tdt` 15.85 %) and on VOiCES it buys 4 points. Whether the gateway
   pays RRRobot's 2.5 s rescore budget should be settled against far-field audio.
5. **The hallucination filter has a measured target.** Canary deletes in
   reverberation (676 deletions of 909 errors on VOiCES) and inserts on short
   commands (83 insertions of 255 errors on SLURP); an engine whose confidence
   cannot be read the same way in both regimes is exactly what the filter
   cascade in `REWRITE-PLAN.md` §6.2 exists for, and it is still untested.
6. **Four licence cells in C.2 are blank.** No file under `bench/04/` records a
   licence for the NeMo toolkit, for `nvidia/canary-1b-flash`, for ONNX Runtime /
   sherpa-onnx and their two model bundles, or for CTranslate2 itself; scoping
   recorded licences for candidates 1, 4 (model) and 5 only. None is asserted
   here from memory. They have to be looked up before any of these engines is
   adopted.

7. **`deploy/` still has no STT unit**, by design. Adopting one is a decision
   for the brief that also picks the checkpoint, and it should carry the model
   revision, the SHA-256 and the `NEMO_SPEECH_MODEL_DIR` pin the way the tier
   units carry theirs.
