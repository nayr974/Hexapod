# Task 04 Part F: the far-field corpora, as they were actually built

Every command that produced `voices/manifest.tsv`, `slurp/manifest.tsv` and the
WAVs, with its time and its output. Box `gx10-1`, 2026-09-05, clock is UTC.
Verbatim captures are in `logs/`; each section names the file it came from.
[`README.md`](README.md) is the reproduce-it version; this is the record.

The audio itself lives **outside the repo**, under `~/corpora/voices/` and
`~/corpora/slurp/`, and is not committed. What is committed is the two
manifests, the four scripts, this record, `README.md` and `logs/`.

## Why Part F changed shape

The brief's Part F was "Ryan's corpus, when it exists": 30 to 60 utterances
recorded through the Reachy's microphones. Ryan cannot record it. The planning
session amended Part F to use two public far-field sets instead. This session
prepared those two sets. **The engine passes were run afterwards, by the Part F
measurement session** — seven engines over both manifests, unpaced, WER only,
plus a 20-file paced check: `bench/04/runs/partF/TABLE.md` and
`docs/results/04-stt-bakeoff.md` Part F, "The engine results".

## Environment

Same as Part A. `python3 -VV` and `dpkg -l`:

| | |
|---|---|
| OS / kernel | Ubuntu 24.04.4 LTS arm64 / `6.17.0-1032-nvidia` |
| system python3 | 3.12.3 (`main, Jul 15 2026, 23:46:41`) `[GCC 13.3.0]` |
| `libsndfile` | `libsndfile1:arm64 1.2.2-1ubuntu5.24.04.1` |
| `libFLAC` | `libflac12t64:arm64 1.4.3+ds-2.1ubuntu2` |

Standard-library-only Python, system `python3`. Nothing installed: no pip, no
apt, no sudo, no venv written to. The FLAC decoder is Part A's `SndFile`
ctypes binding to the *system* `libsndfile.so.1`, imported from
`bench/04/corpus/flac2wav.py` by `flacwav.py` — Part A's file is not modified.
`which aws` finds nothing, so S3 was reached with anonymous HTTPS through
`curl`. No `ffmpeg`, `sox` or `flac` binary exists on this box.

Disk before: 718 G free. Disk after: 681 G free. `~/corpora/voices` 29 G,
`~/corpora/slurp` 7.5 G.

---

# VOiCES

Voices Obscured in Complex Environmental Settings, SRI International and
Lab41/In-Q-Tel. **CC BY 4.0**, "free for commercial, academic, and government
use" (project page, <https://iqtlabs.github.io/voices/>). Cite
arXiv:1804.05053.

## 1. The bucket does not have the layout the brief described

`logs/s3-bucket-listing.txt`, 06:11 UTC.

```
$ curl -s "https://lab41openaudiocorpus.s3.amazonaws.com/?list-type=2"
```

```
VOiCES_competition.tar.gz   20,946,282,205
VOiCES_devkit.tar.gz        29,543,349,376
VOiCES_release.tar.gz      448,753,406,236
recording_data.tar.gz           59,238,743
test.txt                                 0
```

`KeyCount 5`, `IsTruncated false`. Listing with `&delimiter=/` returns **no
`CommonPrefixes` at all**, and `?prefix=distant-16k` returns `KeyCount 0`.

**There is no `distant-16k/` key space in this bucket, and no per-file keys of
any kind.** `distant-16k` is a directory *inside* the tarballs. The brief's
plan — list `distant-16k/`, GET the 200 objects, record total bytes — cannot be
carried out, and neither can "download only those 200". The devkit is the
smallest archive holding both distant recordings and transcripts, so 27.5 GiB
had to come down to obtain 97 MB of audio.

The three candidate archives, from the corpus readme
(<https://iqtlabs.github.io/voices/Lab41-SRI-VOiCES_README/>):

| archive | what it is |
|---|---|
| `VOiCES_release.tar.gz` | everything: 999,168 recordings, all 12 mics in rm1/rm2 and all 20 in rm3/rm4, 418 GiB |
| `VOiCES_devkit.tar.gz` | subsample: all speakers, **two LibriSpeech source recordings per speaker, mics 1 and 5 only** ("the nearest and furthest mics"), all rooms and distractors — 19,200 recordings |
| `VOiCES_competition.tar.gz` | the InterSpeech 2019 challenge packaging |

## 2. Download

`logs/download-voices.txt`. Started 06:11:36 UTC, finished 06:28:29 UTC.

```
$ /usr/bin/time -v curl -fL --retry 3 -o VOiCES_devkit.tar.gz \
      https://lab41openaudiocorpus.s3.amazonaws.com/VOiCES_devkit.tar.gz
```

- wall clock **16:52.50** (1012.5 s), exit status 0
- **29,543,349,376 bytes** (27.51 GiB), **27.83 MiB/s** average
- 7% CPU — this is I/O, as the brief expected

```
$ curl -s -o recording_data.tar.gz \
      https://lab41openaudiocorpus.s3.amazonaws.com/recording_data.tar.gz
$ tar -xzf recording_data.tar.gz -C recording_data
```

2.2 s, **59,238,743 bytes**. Contains `distances.csv` and
`quality_metrics.csv`, 999,168 rows each — one per recording in the *full*
release, so it covers the devkit rows too.

`logs/checksums-archives.txt`:

```
dd79fd878bcf0faa250a918e13e8f1f0a19463ce1dc29bc343c3a55d0fa72329  VOiCES_devkit.tar.gz
45c573afc80de8a027b2c870c77dac548bc6c90ac6c475e059193699607396fc  recording_data.tar.gz
```

Lab41 publishes no checksum for these objects, so these are recorded as
observed, not verified against an upstream value. The S3 ETags are multipart
(`6b7099813f051cc9555a1ff30d304186-3522`) and are not MD5s of the whole object.

**Total downloaded for VOiCES: 29,602,588,119 bytes in 16 min 55 s, to obtain
200 files totalling 97 MB.**

## 3. Index the archive, and get the references out

The tarball is a single gzip stream, so it cannot be seeked; every read is a
full sequential decompress. One pass writes the member list and extracts every
non-WAV member.

`logs/voices-devkit-composition.txt`. **2 min 3 s** (`real 2m2.445s`),
one core.

```
$ python3 - <<'PY'      # the full snippet is in README.md step 2
  tarfile.open('VOiCES_devkit.tar.gz', mode='r|gz') -> devkit_index.tsv
                                                    -> devkit_meta/*
PY
members 20255, uncompressed 37667337627 bytes (35.1 GiB)
    256  distant-16k/distractors
    192  distant-16k/room-response
  19200  distant-16k/speech
      7  references/...
    200  source-16k/test
    400  source-16k/train
```

The seven `references/` files:

```
     18153  references/Lab41-SRI-VOiCES-speaker-book-chapter.tbl
      6851  references/Lab41-SRI-VOiCES-speaker-gender-dataset.tbl
      2390  references/Test-Set_Speakers.csv
 304872725  references/filename_transcripts
   3564566  references/test_index.csv
 273687942  references/time_values.csv
   7170342  references/train_index.csv
```

The first pass skipped members over 200 MB, so `filename_transcripts` and
`time_values.csv` needed a second pass (**2 min 2.6 s**) to extract
`filename_transcripts` alone.

`references/filename_transcripts` is the file the corpus readme calls
`Lab41-SRI-VOiCES.refs` — a CSV `index,file_name,transcript`, **999,168 rows**,
covering the whole release. `test_index.csv` and `train_index.csv` are the
readme's "all necessary information is gathered in `test_index.csv` and
`train_index.csv`, and other files are redundant".

**Exact keys and paths used**

| | |
|---|---|
| S3 object | `s3://lab41openaudiocorpus/VOiCES_devkit.tar.gz` → `https://lab41openaudiocorpus.s3.amazonaws.com/VOiCES_devkit.tar.gz` |
| S3 object | `s3://lab41openaudiocorpus/recording_data.tar.gz` |
| refs (used) | `VOiCES_devkit/references/test_index.csv` |
| refs (cross-check) | `VOiCES_devkit/references/filename_transcripts` |
| distances | `recording_data/distances.csv` |
| audio members | `VOiCES_devkit/distant-16k/speech/test/<room>/<distractor>/sp<spk>/<id>.wav` |
| documentation | <https://iqtlabs.github.io/voices/Lab41-SRI-VOiCES_README/> (the archive itself contains no README) |

## 4. The file-name scheme

From the corpus readme, confirmed against all 999,168 `query_name` values in
`distances.csv`:

```
Lab41-SRI-VOiCES-<room>-<distractor>-sp<spk>-ch<chap>-sg<seg>-mc<n>-<type>-<loc>-dg<deg>.wav
Lab41-SRI-VOiCES-src-sp<spk>-ch<chap>-sg<seg>.wav                        (source audio)
Lab41-SRI-VOiCES-<room>-<signal>-mc<n>-<type>-<loc>.wav                  (room response)
Lab41-SRI-VOiCES-<distractor>-mc<n>-<type>-<loc>.wav                     (distractor only)
```

- **room** `rm1` 146"x107"x107", `rm2` 225"x158"x109", `rm3`, `rm4`
- **distractor** `none`, `musi` music, `tele` television, `babb` babble
- **sp / ch** the LibriSpeech speaker and chapter the source came from;
  **sg** is VOiCES's own segment number inside the chapter, *not* a
  LibriSpeech utterance index
- **mic type** `stu` cardioid dynamic studio, `lav` omni condenser lavalier,
  `bar`, `mem`
- **mic location** `clo` closest, on table · `mid` mid-distance, on table ·
  `far` farthest, on stand · `beh` behind the speaker, on stand ·
  `cec` ceiling clear · `ceo` ceiling fully obstructed · `tbo` table, partly
  obstructed · `wal` wall, fully obstructed · `ds1`–`ds3` near a distractor ·
  `tbc` mid-distance on table · `sho` in a cupboard · `ref` near the fridge ·
  `obs` obstructed in wall/ceiling
- **dg** loudspeaker rotation, `dg000`…`dg180` in 10° steps

Across the full release: 4 rooms, 4 distractors, 20 distinct
`mc<n>-<type>-<loc>` channels, 19 angles, 300 speakers.

## 5. What could not be done as the brief asked

The brief asked for a draw balanced over room x distractor x mic position with
`clo`, `mid`, `far` and one obstructed/behind position.

**The devkit's speech recordings exist for two microphones only:**

```
$ (mic channels present in references/test_index.csv, 6400 rows)
mc01-stu-clo  3200
mc05-stu-far  3200
$ (same for train_index.csv, 12800 rows)
mc01-stu-clo  6400
mc05-stu-far  6400
```

This is the devkit's design, stated in the readme: "For each source recording
we retained all of the VOiCES recordings from microphones 1 and 5, the nearest
and furthest mics". `mid`, `beh`, `wal`, `ceo`, `cec`, `tbo` appear in the
devkit only under `room-response/` (sweeps) and `distractors/` (noise with no
speech). Speech at those positions exists **only in
`VOiCES_release.tar.gz`, 448,753,406,236 bytes**, which was not downloaded.

Consequences, both recorded rather than worked around:

1. The mic-position axis has **two** levels (`clo`, `far`), not four. The
   obstructed/behind position the brief wanted is not in this manifest.
2. In exchange, all **four** rooms are used, not the two the brief's naming
   sketch implied, so the cell count is still 4 x 4 x 2 = 32 and the
   reverberation range is wider, not narrower.

## 6. Selection

`bench/04/corpus-far/select_voices.py`, `logs/select-voices.txt`, 06:33 UTC.
**0.052 s** (`real 0m0.052s`).

```
$ python3 bench/04/corpus-far/select_voices.py
```

### The index is a clean factorial

`references/test_index.csv`: 6400 rows = **200 distinct source segments x 32
cells**, exactly one row per (segment, cell), verified by the script (it exits
if a (cell, segment) pair appears twice). Sampling rows at random would have
drawn the same sentence up to 32 times, so the draw is over *segments*:

- **seed `20260905`**, `random.Random(seed)`, the script's default
- cell quota: `200 = 32*6 + 8`, so 8 cells chosen at random get 7 rows and the
  other 24 get 6
- the bag of 200 cell labels and the list of 200 segments are each shuffled
  with that rng and zipped

Result: **200 rows, 200 distinct source segments, 200 distinct transcripts,
100 distinct LibriSpeech speakers**, one row per segment.

```
quota per cell: [(6, 24), (7, 8)]
marginal by room:        {'rm1': 50, 'rm2': 50, 'rm3': 52, 'rm4': 48}
marginal by distractor:  {'babb': 50, 'musi': 52, 'none': 48, 'tele': 50}
marginal by mic position: {'clo': 101, 'far': 99}
```

Per cell, in full (from `logs/select-voices.txt`):

| | none | musi | tele | babb |
|---|---|---|---|---|
| rm1 clo / far | 6 / 6 | 7 / 7 | 6 / 6 | 6 / 6 |
| rm2 clo / far | 6 / 6 | 7 / 6 | 6 / 7 | 6 / 6 |
| rm3 clo / far | 6 / 6 | 7 / 6 | 7 / 6 | 7 / 7 |
| rm4 clo / far | 6 / 6 | 6 / 6 | 6 / 6 | 6 / 6 |

The draw is a pure function of the seed, `n` and the index file, so re-running
`select_voices.py` reproduces the committed ids exactly; it was re-run after
the WAVs existed and the manifest did not change.

### Durations

```
selection, full set: 200 utterances, total 3144.03 s (52.40 min)
  min 3.67 s  p50 15.94 s  mean 15.72 s  p95 16.80 s  max 24.80 s
      2.0 -   4.0 s    1
      4.0 -   6.0 s    1
      6.0 -   8.0 s    1
      8.0 -  10.0 s    2
     14.0 -  16.0 s  100
     16.0 -  18.0 s   94
     24.0 -  26.0 s    1

selection, under-8 s subset: 3 utterances, total 15.67 s
  min 3.67 s  p50 5.00 s  mean 5.22 s  p95 7.00 s  max 7.00 s
```

**The under-8 s subset is 3 rows and 36 reference words.** That is a property
of the corpus, not the draw: of the 200 source segments in the whole test
index, exactly 3 are under 8 s (min 3.67 s, median 15.95 s). No seed can fix
it. VOiCES cannot carry task 04's under-8 s metric; SLURP does, with 198 of
200 rows. A full pass over this manifest is **52.4 minutes of audio**, which
is what a Part C run over it will cost per engine before any per-utterance gap.

### References resolved

`logs/voices-refs-and-distances.txt`. The reference is `test_index.csv`'s
`transcript` column (lower case, no punctuation, apostrophes kept), joined by
`query_name`. Cross-checked against `references/filename_transcripts` — the
readme's `Lab41-SRI-VOiCES.refs`, 999,168 rows — for every row:

```
manifest rows                                  200
found in references/filename_transcripts       200
transcripts differing from test_index.csv        0
```

`source_id` is the source segment stem, e.g.
`Lab41-SRI-VOiCES-src-sp4899-ch032639-sg0029` = LibriSpeech speaker 4899,
chapter 32639, VOiCES segment 29.

### Distance

`recording_data/distances.csv`, mic to foreground loudspeaker, for the rows
actually drawn. Constant per (room, mic), so this is exact, not an average:

```
  rm1 clo  n= 25   38 in  (0.97 m)
  rm1 far  n= 25  119 in  (3.02 m)
  rm2 clo  n= 25   80 in  (2.03 m)
  rm2 far  n= 25  228 in  (5.79 m)
  rm3 clo  n= 27   67 in  (1.70 m)
  rm3 far  n= 25  281 in  (7.14 m)
  rm4 clo  n= 24   72 in  (1.83 m)
  rm4 far  n= 24  387 in  (9.83 m)
```

The brief's target case for the robot is 1–3 m: that is `rm1-far` (3.02 m),
`rm2-clo` (2.03 m), `rm3-clo` (1.70 m) and `rm4-clo` (1.83 m), 101 of the 200
rows. The `far` mics in rm2–rm4 (5.8–9.8 m) are further than the robot will be
used at and are the pessimistic end of the set.

## 7. WAVs

`logs/to_wav-voices.txt`, 06:35 UTC.

```
$ python3 bench/04/corpus-far/to_wav.py --corpus voices
```

**1 min 40.4 s** (`real 1m40.396s`). One more streaming pass over the 27.5 GiB
tarball, writing only the 200 members the manifest names and stopping as soon
as the last one is found. Each member path is rebuilt from the row as
`VOiCES_devkit/distant-16k/speech/test/<room>/<distractor>/sp<spk>/<id>.wav`;
`select_voices.py` had already checked that rule against the index's own
`filename` column for all 200 rows and would have exited otherwise.

```
all 200 extracted WAVs were already 16 kHz mono PCM16; no re-encode
materialised 200, already present 0, 200 rows total
audio 3144.03 s (52.40 min), wall 100.32 s, 31.3x realtime
```

The brief asked to verify the sample rate from the WAV header. Every one of
the 200 is **16000 Hz, 1 channel, 2 bytes per sample** straight out of the
archive, so nothing was resampled; the script would have re-encoded through
libsndfile if any had differed. `~/corpora/voices/wav` is 97 MB.

`logs/verify-voices.txt`:

```
$ python3 bench/04/corpus-far/to_wav.py --corpus voices --verify
verified 200 rows: 0 missing, 0 sha256 mismatches, 0 format mismatches, 0 duration mismatches
total audio 3144.03 s (52.40 min)
```

---

# SLURP

Spoken Language Understanding Resource Package, Bastianelli / Vanzo /
Swietojanski / Rieser, EMNLP 2020. Repo
<https://github.com/pswietojanski/slurp>.

**Licence: the GitHub repo's textual data is CC BY 4.0; the Zenodo audio is CC
BY-NC 4.0 — non-commercial.** The repo's `LICENSE.txt` and the Zenodo record's
own `LICENSE.txt` both say so. **The audio is used here for evaluation only**:
to measure engines, never as training data, and nothing derived from it ships
in the robot. The repo commits only the manifest — ids, durations, checksums
and the transcripts, which are the CC BY 4.0 half. Emotech grants a less
restrictive audio licence on request (`info@emotech.co`).

## 1. URLs, from the repo's own script

`scripts/download_audio.sh` at
`https://raw.githubusercontent.com/pswietojanski/slurp/master/scripts/download_audio.sh`
names exactly two:

```
https://zenodo.org/record/4274930/files/slurp_real.tar.gz
https://zenodo.org/record/4274930/files/slurp_synth.tar.gz
```

`logs/zenodo-4274930.txt`, from `https://zenodo.org/api/records/4274930`:

```
title   SLURP: A Spoken Language Understanding Resource Package
licence {'id': 'other-nc'}
LICENSE.txt                    287  md5:eb6f866654ad4facb53b038dc24f9c6a
slurp_synth.tar.gz     2,839,670,545  md5:6186b4d2475aa8020afe746096e30b4f
slurp_real.tar.gz      3,918,185,662  md5:9efc0f058ced47bf5131c7cb2cade513
```

Only `slurp_real` was fetched. `slurp_synth` is TTS audio, not a microphone,
and is irrelevant to a far-field confirmation.

## 2. Download

`logs/download-slurp.txt`. Started 06:12:17 UTC, finished 06:42:53 UTC.

```
$ /usr/bin/time -v curl -fL --retry 3 -o slurp_real.tar.gz \
      https://zenodo.org/record/4274930/files/slurp_real.tar.gz
```

- wall clock **30:36.28** (1836.3 s), exit status 0
- **3,918,185,662 bytes** (3.65 GiB), **2.03 MiB/s** — Zenodo, not the box; the
  VOiCES download ran concurrently at 27.8 MiB/s
- 1% CPU

```
$ md5sum slurp_real.tar.gz
9efc0f058ced47bf5131c7cb2cade513  slurp_real.tar.gz     <- matches Zenodo
$ sha256sum slurp_real.tar.gz
7f8fdd5e58960d22d2d0557612a407dd57bfa6188776f2d4fd47926a68b18dd5
```

The MD5 matches the value Zenodo publishes, so the archive is verified against
upstream, which the VOiCES one could not be.

```
$ tar -xzf slurp_real.tar.gz
```

**18.8 s** → `slurp_real/`, **72,395 FLAC files**, 3.8 GB.

Metadata, from the repo at `master` (06:12 UTC):

| file | bytes |
|---|---|
| `dataset/slurp/test.jsonl` | 3,267,569 |
| `dataset/slurp/metadata.json` | 18,473,896 |
| `LICENSE.txt` | 583 |
| `README.md` | 7,550 |
| Zenodo `LICENSE.txt` | 287 |

**Total downloaded for SLURP: 3,939,935,547 bytes in 30 min 36 s** — archive
3,918,185,662 + `test.jsonl` 3,267,569 + `metadata.json` 18,473,896 + the two
`LICENSE.txt` (583 + 287) + `README.md` 7,550.

## 3. What the metadata actually contains

The brief asked to balance over recording position / headset type if the
metadata has it, and to record what fields exist. The complete per-recording
field sets are:

```
test.jsonl   recordings[]:  file, wer, ent_wer, status
metadata.json recordings{}:  ansid, recid, status, usrid
```

and per entry: `slurp_id`, `sentence`, `sentence_annotation`, `intent`,
`action`, `scenario`, `tokens`, `entities`, `recordings` in `test.jsonl`;
`nlub_id`, `recordings`, `sentence_normalised`, `sentence_original`, `status`,
`userid_amt` in `metadata.json`.

**There is no microphone id, no distance, no room and no device field.** The
only far-field structure SLURP publishes is the file-name suffix: the repo's
README says "Naming convention for audio files encodes close and distant
microphones (`-headset` suffix denotes close-talk variant)". So far-field =
every recording whose name does not end `-headset.flac`, and there is nothing
to balance over within that.

`usrid` follows `GenderLanguage-Id` — `F`/`M`/`UNK` and `E` native English /
`O` other — so the speaker mix is reported but not stratified on.

The strata used instead are the **18 SLURP scenarios**.

## 4. Selection

`bench/04/corpus-far/select_slurp.py`, `logs/select-slurp.txt`, 06:43 UTC.
**0.152 s**.

```
$ python3 bench/04/corpus-far/select_slurp.py
```

```
test.jsonl entries          2974
entries with far-field audio 2856
entries with none            118 (no non-headset recording, or its FLAC is absent)
far-field files listed but absent from --audio-root: 0
far-field recordings available 6797 across 2856 entries
```

Every far-field file named in `test.jsonl` was present in the extracted
archive; nothing was missing.

- **seed `20260905`**, `random.Random(seed)`
- strata: the 18 scenarios. `200 = 18*11 + 2`, so 16 scenarios contribute 11
  and two chosen at random contribute 12 — `calendar` and `lists`
- one far-field recording per selected entry, `rng.choice` over that entry's
  far-field files, so no utterance appears twice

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

200 rows, 18 scenarios, **39 distinct actions, 89 distinct speakers**. Speaker
mix from `usrid`, reported not stratified: gender F 102 / M 76 / unknown 22;
first language other 96 / English 82 / unknown 22.

### Durations

```
selection, full set: 200 utterances, total 616.87 s (10.28 min)
  min 0.90 s  p50 2.75 s  mean 3.08 s  p95 5.89 s  max 19.45 s
      0.0 -   2.0 s   36
      2.0 -   4.0 s  132
      4.0 -   6.0 s   23
      6.0 -   8.0 s    7
      8.0 -  10.0 s    1
     18.0 -  20.0 s    1

selection, under-8 s subset: 198 utterances, total 587.76 s (9.80 min)
  min 0.90 s  p50 2.75 s  mean 2.97 s  p95 5.76 s  max 7.04 s
```

**198 of 200 rows are under 8 s**, median 2.75 s. This is the set that carries
task 04's under-8 s metric for far-field audio, and it is the closest public
match to what the robot will actually hear: short imperative commands, not read
literature.

### The reference field

`reference` is the **`sentence` field of `dataset/slurp/test.jsonl`**, stated
here because the brief asked for it exactly. It is SLURP's normalised
transcript — lower case, no punctuation, numerals spelled out — and it is what
the published SLURP ASR recipes score against.

`metadata.json` carries two near-alternatives. Measured over all 2974 test
entries:

| | count |
|---|---|
| `sentence` == `sentence_normalised` == `sentence_original` | 444 |
| `sentence` == `sentence_normalised` only | 2241 |
| `sentence` == `sentence_original` only | 11 |
| `sentence` equals neither | 278 |

So `sentence` agrees with `sentence_normalised` on 2685 of 2974 (90.3%). Where
they differ, `sentence_normalised` is often the worse ASR reference — it is a
normalisation of the *prompt*, and it drops words and mis-expands numbers:

```
slurp_id 16995  sentence 'send email to jessica'
                normalised 'send email to'
slurp_id 13451  sentence "i would like my robot to feed and pet my dog when i'm not home"
                normalised "i would like my to feed and pet my dog when i'm not home"
slurp_id  6074  sentence 'turn off bedroom light at nine thirty pm'
                original  'Turn off bedroom light at 9:30 pm.'
                normalised 'turn off bedroom light at nine hundred and thirty pm'
slurp_id  8781  sentence 'am i free at four pm'
                normalised 'am i free at four hundred pm'
```

`select_slurp.py --reference-field sentence_normalised` builds the alternative
manifest if anyone wants to compare; the committed manifest is the default.

## 5. WAVs

`logs/to_wav-slurp.txt`, 06:43 UTC.

```
$ python3 bench/04/corpus-far/to_wav.py --corpus slurp
backend   libsndfile 1.2.2
materialised 200, already present 0, 200 rows total
audio 616.87 s (10.28 min), wall 0.08 s, 7449.8x realtime
```

**0.08 s** for the 200. Every selected FLAC reported 16000 Hz / 1 channel /
16 bit in its STREAMINFO, so the conversion is a container change and is
bit-exact; `to_wav.py` refuses any input that is not 16 kHz mono rather than
resampling silently. `~/corpora/slurp/wav` is 20 MB.

`logs/verify-slurp.txt`:

```
$ python3 bench/04/corpus-far/to_wav.py --corpus slurp --verify
verified 200 rows: 0 missing, 0 sha256 mismatches, 0 format mismatches, 0 duration mismatches
total audio 616.87 s (10.28 min)
```

---

# Both sets against `wer.py`

Part A's scorer reads any TSV with `id`, `reference` and `under_8s`, so both
manifests go through it unmodified. Smoke test with the reference fed back as
the hypothesis (expect WER 0, and the N that a real run must reproduce):

```
$ awk -F'\t' 'NR>1{print $1"\t"$4}' bench/04/corpus-far/voices/manifest.tsv > /tmp/v.tsv
$ python3 bench/04/wer.py --ref bench/04/corpus-far/voices/manifest.tsv --hyp /tmp/v.tsv --out /tmp/v.csv
SUMMARY subset=all utts=200 N=8623 S=0 I=0 D=0 errors=0 WER=0.0000 (0.00%)
SUMMARY subset=under_8s utts=3 N=36 ...
$ ... slurp ...
SUMMARY subset=all utts=200 N=1451 S=0 I=0 D=0 errors=0 WER=0.0000 (0.00%)
SUMMARY subset=under_8s utts=198 N=1369 ...
```

| | full set N | under-8 s N |
|---|---|---|
| VOiCES | 8623 (200 utts) | 36 (3 utts) |
| SLURP | 1451 (200 utts) | 1369 (198 utts) |

A run that reports different N scored a different manifest. **Do not quote a
VOiCES under-8 s WER**: 3 utterances and 36 words is noise.

# Summary of what went differently from the brief

| the brief said | what happened |
|---|---|
| list `distant-16k/` in `lab41openaudiocorpus` and GET the 200 objects | the bucket has 5 objects and **no prefixes**; `distant-16k` is inside the tarballs. 29.6 GB downloaded to obtain 97 MB |
| fetch the corpus README/docs from the bucket | the archives contain no README. The documentation is the project site, <https://iqtlabs.github.io/voices/Lab41-SRI-VOiCES_README/>; the `.refs` file is `VOiCES_devkit/references/filename_transcripts` |
| balance mic position over `clo`/`mid`/`far` + one obstructed | the devkit has **speech for `mc01-stu-clo` and `mc05-stu-far` only**; `mid`/`beh` speech is only in the 448 GB full release. Balanced over 4 rooms x 4 distractors x 2 positions = 32 cells instead |
| rooms `rm1`/`rm2` | the devkit has all four rooms; all four are used |
| record total bytes and time for the 200 files | not separable — recorded for the whole archive instead |
| SLURP: balance over recording position / headset type | **no such field exists.** Balanced over the 18 scenarios; the headset/far-field split is the file-name suffix only |
| SLURP audio ~6 GB | `slurp_real.tar.gz` is 3.92 GB; 6 GB is the repo README's figure for `slurp_real` + `slurp_synth` extracted |
| Part F = run every passing engine over these sets | **done, after this note was written** — seven engines × two manifests, 200/200 utterances with 0 errors in every pass (`bench/04/runs/partF/TABLE.md`). This document covers the corpus preparation only |
