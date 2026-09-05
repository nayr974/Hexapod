# Task 04 Part A: the corpus, as it was actually built

Every command that produced `manifest.tsv` and the WAVs, with its time and its
output. Box `gx10-1`, 2026-09-05, clock is UTC. Verbatim captures are in
`bench/04/corpus/logs/`; each section names the file it came from.

The audio itself lives **outside the repo**, under `~/corpora/librispeech/`,
and is not committed. What is committed is `manifest.tsv`, the three scripts,
this record and `README.md`.

## Environment

`bench/04/logs/versions.txt` (captured 05:53:51 by the preconditions step) and
`python3 -VV`:

| | |
|---|---|
| OS / kernel | Ubuntu 24.04.4 LTS arm64 / `6.17.0-1032-nvidia` |
| system python3 | 3.12.3 (`main, Jul 15 2026, 23:46:41`) `[GCC 13.3.0]` |
| `libsndfile` | `libsndfile1:arm64 1.2.2-1ubuntu5.24.04.1` |
| `libFLAC` | `libflac12t64:arm64 1.4.3+ds-2.1ubuntu2` |

Part A is standard-library-only Python, run with the system `python3`. Nothing
was installed: no pip, no apt, no sudo, no venv written to. The one non-stdlib
thing it touches is the *system* shared library `libsndfile.so.1`, through
`ctypes` — see "Conversion" below for why.

## 1. Download

`logs/download.txt`. Started 05:53:43 UTC, finished 05:54:08 UTC.

```
$ curl -fL --retry 3 -o /home/ryan/corpora/librispeech/test-clean.tar.gz \
      https://www.openslr.org/resources/12/test-clean.tar.gz
```

- wall clock **24.83 s** (`/usr/bin/time -v`), 330 MiB at 13.3 MiB/s average
- 346,663,984 bytes
- exit status 0

`logs/sha256-archive.txt`, 05:54:46:

```
$ sha256sum test-clean.tar.gz
39fde525e59672dc6d1551919b1478f724438a95aa55f874b576be21967e6c23  test-clean.tar.gz
```

**Archive SHA-256: `39fde525e59672dc6d1551919b1478f724438a95aa55f874b576be21967e6c23`**
(0.176 s). This matches the checksum OpenSLR publishes for `test-clean.tar.gz`.

Licence: LibriSpeech is CC BY 4.0; `LICENSE.TXT` came out of the archive with
the audio and stays in `~/corpora/librispeech/`.

## 2. Extract

`logs/extract.txt`. 05:54:55 to 05:54:56.

```
$ tar -xzf test-clean.tar.gz --strip-components=1 -C /home/ryan/corpora/librispeech
```

**1.448 s.** `--strip-components=1` drops the archive's `LibriSpeech/` prefix,
so the split lands exactly where the brief asks:
`~/corpora/librispeech/test-clean/<speaker>/<chapter>/`, with `BOOKS.TXT`,
`CHAPTERS.TXT`, `LICENSE.TXT`, `README.TXT` and `SPEAKERS.TXT` beside it.

```
$ find ~/corpora/librispeech/test-clean -name '*.flac' | wc -l   -> 2620
$ ls ~/corpora/librispeech/test-clean | wc -l                    -> 40
$ du -sh ~/corpora/librispeech/test-clean                        -> 357M
```

2620 utterances, 40 speakers, 5.40 h — the published size of `test-clean`.

## 3. Selection

`bench/04/corpus/select.py`, standard library only. `logs/select.txt`, 05:55:58.

```
$ python3 bench/04/corpus/select.py
```

**0.055 s** wall (`real 0m0.055s`) for the whole thing, including opening all
2620 FLACs and reading their STREAMINFO headers.

### How durations were obtained

No external library and no decoding. `select.py` opens each FLAC, checks the
`fLaC` magic, reads the first metadata block header, asserts it is STREAMINFO
(the format requires STREAMINFO to be first), and unpacks bytes 10..17 of the
34-byte block, which pack `sample rate (20 bits) | channels (3) | bits per
sample (5) | total samples (36)`. Duration is `total_samples / sample_rate`.
Every one of the 2620 files reported **16000 Hz, 1 channel**, so no resampling
question arises anywhere in Part A.

### The draw

- **seed `20260905`**, `random.Random(seed)`, recorded in the script's default
  and echoed in the log
- stratified across speakers: 200 / 40 divides exactly, so **every one of the
  40 speakers contributes exactly 5 utterances**; the script's general rule is
  `n // speakers` each with the `n % speakers` remainder handed to randomly
  chosen speakers, which is a no-op here
- within a speaker, `rng.sample` over that speaker's utterances across all of
  their chapters (the 200 rows span 78 speaker-chapter pairs)
- **rejection resampling**: the whole 200-utterance draw is redrawn until the
  total duration lands in 20–30 min. The rng stream continues across attempts,
  so attempt *k* is a fresh draw, and the accepted draw is reproducible from
  the seed alone.

```
rejection resampling until total duration is in the window:
  attempt   1  total  1678.39 s (27.97 min)  accept
accepted on attempt 1
speakers represented: 40 of 40, per-speaker counts [5]
```

**Accepted on the first attempt**, so the rejection loop never fired in this
run; it is in the script because the acceptance is a property of the seed, and
a different seed or `n` would need it.

### Duration distribution, full set (200 utterances)

Total **1678.39 s = 27.97 min**, inside the 20–30 min window.

| | |
|---|---|
| min | 1.42 s |
| p50 | 6.58 s |
| mean | 8.39 s |
| p95 | 17.96 s |
| max | 28.41 s |

Histogram, 2 s bins:

```
  0.0 -  2.0 s    7  #######
  2.0 -  4.0 s   33  #################################
  4.0 -  6.0 s   49  #################################################
  6.0 -  8.0 s   30  ##############################
  8.0 - 10.0 s   18  ##################
 10.0 - 12.0 s   20  ####################
 12.0 - 14.0 s   11  ###########
 14.0 - 16.0 s    8  ########
 16.0 - 18.0 s   14  ##############
 18.0 - 20.0 s    3  ###
 20.0 - 22.0 s    3  ###
 22.0 - 24.0 s    2  ##
 24.0 - 26.0 s    0
 26.0 - 28.0 s    0
 28.0 - 30.0 s    2  ##
```

### The under-8 s subset

The robot's own utterances are 1 to 8 s, so `manifest.tsv` marks
`under_8s = 1` where `duration_s < 8.0`.

**119 of 200 utterances, 569.39 s = 9.49 min.**

| | |
|---|---|
| min | 1.42 s |
| p50 | 4.72 s |
| mean | 4.78 s |
| p95 | 7.83 s |
| max | 7.97 s |

Word counts (from `wer.py`, section 6): 4358 reference words over the full
set, 1522 over the under-8 s subset.

### For reference: the whole `test-clean` split

The same numbers over all 2620 utterances, so the subset can be judged against
the pool it came from — 19452.48 s (324.21 min): min 1.28 s, p50 5.79 s, mean
7.42 s, p95 17.88 s, max 34.95 s. The selection's mean (8.39 s) sits about 1 s
above the corpus mean, which is the ordinary variance of a 200-draw and is
what put the total at 27.97 rather than 24.7 min.

## 4. Conversion to 16 kHz PCM16 mono WAV

### There is no ffmpeg, no sox and no flac on this box

`logs/audio-tools.txt`, 05:57:03. This is the thing to flag.

```
$ which ffmpeg sox flac; echo exit=$?
exit=1                      <- no output, none of the three exists
```

`dpkg -l` shows only the *libraries*, not the tools:

```
ii  libflac12t64:arm64    1.4.3+ds-2.1ubuntu2         Free Lossless Audio Codec - runtime C library
ii  libsndfile1:arm64     1.2.2-1ubuntu5.24.04.1      Library for reading/writing audio files
```

The brief's named fallback is the `/home/ryan/venvs/vllm` interpreter with
`soundfile` or `torchaudio`. Probed at 05:57:03:

```
soundfile ABSENT ModuleNotFoundError No module named 'soundfile'
torchaudio present 2.11.0+cu130
```

and torchaudio **cannot decode anything on this box** — `logs/torchaudio-crosscheck.txt`,
05:57:20. torchaudio 2.11 routes `torchaudio.load` through torchcodec, and
torchcodec needs FFmpeg's shared libraries, which are not installed:

```
RuntimeError: Could not load libtorchcodec.
  FFmpeg version 9: OSError: libavutil.so.61: cannot open shared object file: No such file or directory
  FFmpeg version 8: OSError: libavutil.so.60: ...
  ... versions 7, 6, 5 and 4 likewise ...
RuntimeError: Failed to create AudioDecoder for .../1089-134686-0000.flac
```

So the brief's fallback chain — ffmpeg, sox, then venv soundfile/torchaudio —
has no working link on this box, and installing one was out of scope for Part A
(no pip into that venv, no apt, no sudo). **This is worth flagging beyond Part
A: any STT engine in Part C that loads audio through `torchaudio.load` or
`soundfile` will hit the same wall and will need its own decoder, an FFmpeg
install, or WAV input only.** Part B's harness feeds WAV, so the stdlib `wave`
module covers it.

### What was used instead

`bench/04/corpus/flac2wav.py`, standard-library Python, calling the *system*
`libsndfile.so.1` through `ctypes` (`sf_open` / `sf_readf_short` / `sf_close`)
and writing the result with the stdlib `wave` module. libsndfile is already
installed as a distribution package and pulls in libFLAC; nothing was added to
any Python environment and the system Python was not written to.

```
$ python3 -c "ctypes.CDLL('libsndfile.so.1'); sf_command(SFC_GET_LIB_VERSION)"
libsndfile-1.2.2
```

`flac2wav.py --backend torchaudio` also exists, out of process against the
venv interpreter, and is the path that fails as shown above. `--backend auto`
prefers libsndfile.

### The conversion, one command

`logs/convert.txt`, 05:57:09.

```
$ python3 bench/04/corpus/flac2wav.py --backend libsndfile
```

Reads `manifest.tsv`, derives each source FLAC from the utterance id
(`1089-134686-0000` -> `<root>/1089/134686/1089-134686-0000.flac`), decodes to
16-bit PCM, writes `~/corpora/librispeech/wav/<id>.wav` as 1 channel /
2 bytes per sample / 16000 Hz, checks the written WAV's format and its length
against the manifest's `duration_s` (tolerance 1 ms), then fills the manifest's
`sha256` column in place.

```
backend   libsndfile libsndfile-1.2.2
converted 200, already present 0, 200 rows total
audio 1678.39 s (27.97 min), wall 0.22 s, 7541.9x realtime
sha256 column filled in .../bench/04/corpus/manifest.tsv

real 0m0.259s
```

**200 files, 0.26 s wall, 52 MB in `~/corpora/librispeech/wav/`.** LibriSpeech
is already 16 kHz mono 16-bit, so this is a container change, not a resample —
`flac2wav.py` refuses anything that is not 16 kHz mono rather than resampling
silently.

### Verification

`logs/verify.txt`, 05:57:50.

```
$ python3 bench/04/corpus/flac2wav.py --verify
verified 200 rows: 0 missing, 0 sha256 mismatches, 0 PCM MD5 mismatches
total audio 1678.39 s (27.97 min)
exit=0
```

Two independent checks per row: the WAV's SHA-256 against the manifest, and
the MD5 of the WAV's PCM payload against the **MD5 of the unencoded audio that
the source FLAC carries in its own STREAMINFO block**. The second one proves
the decode was lossless and that the manifest describes these exact bytes.
Both are clean on all 200.

## 5. The manifest

`bench/04/corpus/manifest.tsv`, 201 lines (header + 200), 52 KB, tab
separated, LF endings.

| column | |
|---|---|
| `id` | LibriSpeech utterance id, e.g. `1089-134686-0006` |
| `path` | absolute path of the converted WAV, `/home/ryan/corpora/librispeech/wav/<id>.wav` |
| `duration_s` | from the FLAC STREAMINFO header, 3 decimals; verified against the WAV |
| `reference` | the LibriSpeech transcript, uppercase exactly as shipped, no punctuation of its own |
| `sha256` | SHA-256 of the converted WAV |
| `under_8s` | `1` when `duration_s < 8.0`, else `0` |

First data row:

```
1089-134686-0006	/home/ryan/corpora/librispeech/wav/1089-134686-0006.wav	10.555	THE DULL LIGHT FELL MORE FAINTLY UPON THE PAGE WHEREON ANOTHER EQUATION BEGAN TO UNFOLD ITSELF SLOWLY AND TO SPREAD ABROAD ITS WIDENING TAIL	537fddd348bdce01783c3df6824fd94e6f143935583c7133e63ea391b51df48a	0
```

`select.py` writes `PENDING` in the `sha256` column and `flac2wav.py` replaces
it, so the two steps stay one job each and the manifest is always the single
file the rest of the task reads.

## 6. `bench/04/wer.py`

Standard library only. Normalisation, alignment and the hypothesis input
format are specified in the module docstring; the short version:

- NFKC, curly quotes to ASCII, lower case, **apostrophes deleted** (so `DON'T`
  and `dont` are one word), every other punctuation or symbol character to a
  space (so `well-known` splits on both sides), whitespace collapsed. Nothing
  is spelled out — digits stay digits.
- word-level Levenshtein, unit costs, backtracked with a fixed preference
  (match/substitution, then deletion, then insertion) so the S/I/D split of a
  given edit distance is deterministic
- `WER = (S + I + D) / N`, pooled across utterances, not the mean of the
  per-utterance rates
- a reference id with **no** hypothesis is scored as an empty hypothesis, i.e.
  all deletions, and flagged in a `missing_hyp` column, so an engine that
  crashed on some utterances is penalised rather than excused
- hypotheses come in as JSONL (`{"id": ..., "text": ...}`, with the alternate
  keys `utt_id`/`uid` and `hyp`/`transcript`/`final` accepted, which is what
  `stream_feed.py` writes) or as `id<TAB>text` TSV

### Self-test

`logs/wer-selftest.txt`, 05:59:33.

```
$ python3 bench/04/wer.py --self-test
wer.py self-test: 11 hand-made cases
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
exit=0
```

`punctuation and case` is `DON'T STOP, HE SAID.` against `dont stop he said`,
which is the case the apostrophe rule exists for. `digits are not spelled out`
is `TWENTY TWO` against `22`, scoring 1 substitution and 1 deletion — the
deliberate consequence of "spell out nothing".

### End to end against the real manifest

`logs/wer-endtoend.txt`, 05:59:50. Two synthetic hypothesis files over the
actual 200 rows: a perfect one in JSONL, and a deliberately damaged one in TSV
that substitutes, inserts and deletes words and **omits 20 utterances
entirely**.

```
$ python3 bench/04/wer.py --ref corpus/manifest.tsv --hyp perfect.jsonl --out perfect_per_utt.csv
SUMMARY subset=all      utts=200 N=4358 S=0 I=0 D=0   errors=0   WER=0.0000 (0.00%)
$ ... --subset under_8s
SUMMARY subset=under_8s utts=119 N=1522 S=0 I=0 D=0   errors=0   WER=0.0000 (0.00%)

$ python3 bench/04/wer.py --ref corpus/manifest.tsv --hyp noisy.tsv --out noisy_per_utt.csv
hyp records: 180 read, 0 skipped, 0 not in the reference, 20 reference utterances had no hypothesis
SUMMARY subset=all      utts=200 N=4358 S=62 I=18 D=452 errors=532 WER=0.1221 (12.21%)
$ ... --subset under_8s
SUMMARY subset=under_8s utts=119 N=1522 S=37 I=10 D=159 errors=206 WER=0.1353 (13.53%)
```

The perfect run is 0.00% on both sets, which is the check that the manifest's
references round-trip through the normaliser; the damaged run shows the missing
utterances landing as deletions and being counted in the header line. The CSV
has 201 and 120 lines respectively (header plus one row per scored utterance).
The synthetic hypothesis files were written to a scratch directory and are not
committed — they prove the plumbing, they are not a result about any engine.

**The corpus totals to quote for every engine: N = 4358 reference words on the
full set, N = 1522 on the under-8 s subset.**

## What Part A did not do

- did not install anything, anywhere, and used no sudo
- did not commit audio; `~/corpora/librispeech/` is outside the repo
- did not touch the vLLM servers, `bench/04/engines/`, `bench/04/stream_feed.py`
  or `bench/04/scoping.md`, which other agents own
