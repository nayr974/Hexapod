# Task 04 Part A: the bake-off corpus

The fixed 200-utterance subset of LibriSpeech `test-clean` that every engine in
task 04 is scored on, and the two scripts that build it. What was actually run,
with times and outputs, is in [`CORPUS.md`](CORPUS.md); this file is how to do
it again.

```
bench/04/corpus/
  manifest.tsv   the committed result: 200 rows, id / path / duration_s /
                 reference / sha256 / under_8s
  select.py      enumerate + duration + seeded stratified draw -> manifest.tsv
  flac2wav.py    FLAC -> 16 kHz PCM16 mono WAV, and the sha256 column
  CORPUS.md      the run record: every command, its time and its output
  logs/          verbatim captures
bench/04/wer.py  the one WER scorer, used by every engine
```

The audio is **not in the repo**. It lives under `~/corpora/librispeech/`:
`test-clean/` for the extracted FLACs (357 MB) and `wav/` for the 200 converted
WAVs (52 MB). `manifest.tsv` holds absolute paths into `wav/`.

Everything here is Python standard library, run with the system `python3`
(3.12.3). Nothing is installed; no venv, no pip, no apt, no sudo. The FLAC
decode calls the system `libsndfile.so.1` through `ctypes` — see "If you are on
a different box" below.

## Reproduce

### 1. Download and extract

```bash
mkdir -p ~/corpora/librispeech && cd ~/corpora/librispeech
curl -fL --retry 3 -o test-clean.tar.gz \
     https://www.openslr.org/resources/12/test-clean.tar.gz
sha256sum test-clean.tar.gz
# expect: 39fde525e59672dc6d1551919b1478f724438a95aa55f874b576be21967e6c23
tar -xzf test-clean.tar.gz --strip-components=1 -C ~/corpora/librispeech
```

`--strip-components=1` removes the archive's `LibriSpeech/` prefix so the split
lands at `~/corpora/librispeech/test-clean/`. Expect 2620 FLACs across 40
speakers:

```bash
find ~/corpora/librispeech/test-clean -name '*.flac' | wc -l   # 2620
ls ~/corpora/librispeech/test-clean | wc -l                    # 40
```

Download took 25 s and the extract 1.4 s on `gx10-1`.

### 2. Select

```bash
python3 bench/04/corpus/select.py
```

Defaults are the ones that produced the committed manifest: `--seed 20260905`,
`--n 200`, `--root ~/corpora/librispeech/test-clean`,
`--wav-dir ~/corpora/librispeech/wav`, total duration window 1200–1800 s.

It reads every FLAC's duration out of the STREAMINFO metadata header in pure
Python (sample rate and total sample count; the audio is never decoded), draws
5 utterances from each of the 40 speakers with `random.Random(20260905)`, and
rejection-resamples the whole draw until the total lands in the window — which
on this seed it does on the first attempt, at 27.97 min. It prints the duration
distribution and writes `manifest.tsv` with `PENDING` in the `sha256` column.

The draw is a pure function of the seed, `n`, the window and the file set, so
this step is deterministic: re-running it reproduces the committed ids exactly.

### 3. Convert

```bash
python3 bench/04/corpus/flac2wav.py --backend libsndfile
```

One command for all 200 files. Writes `~/corpora/librispeech/wav/<id>.wav` as
16 kHz / mono / PCM16, checks each written WAV's format and its length against
the manifest's `duration_s`, and fills the `sha256` column in place. 0.26 s for
the 200, about 7500x realtime.

LibriSpeech is already 16 kHz mono 16-bit, so this is a container change and is
bit-exact. `flac2wav.py` refuses any input that is not 16 kHz mono rather than
resampling silently.

### 4. Verify

```bash
python3 bench/04/corpus/flac2wav.py --verify   # exit 0 when clean
```

Two checks per row: the WAV's SHA-256 against the manifest, and the MD5 of the
WAV's PCM payload against the MD5 of the unencoded audio that the source FLAC
carries in its own STREAMINFO block. The second proves the decode was lossless.
Expect:

```
verified 200 rows: 0 missing, 0 sha256 mismatches, 0 PCM MD5 mismatches
total audio 1678.39 s (27.97 min)
```

Checksums alone, without the FLACs, are also enough:

```bash
awk -F'\t' 'NR>1 {print $5"  "$2}' bench/04/corpus/manifest.tsv | sha256sum -c -
```

### 5. Score an engine

```bash
python3 bench/04/wer.py --ref bench/04/corpus/manifest.tsv \
                        --hyp runs/<engine>/hyps.jsonl \
                        --out runs/<engine>/per_utt.csv
python3 bench/04/wer.py --ref bench/04/corpus/manifest.tsv \
                        --hyp runs/<engine>/hyps.jsonl \
                        --out runs/<engine>/per_utt.under8s.csv --subset under_8s
```

Hypotheses are JSONL (`{"id": "...", "text": "..."}`, which is what
`stream_feed.py` writes) or `id<TAB>text` TSV; the format is picked from the
extension unless `--hyp-format` says otherwise. The full input contract and the
exact normalisation are in the `wer.py` module docstring. `python3
bench/04/wer.py --self-test` runs the hand-made cases and exits non-zero on any
failure.

Quote both numbers for every engine. The reference word counts are **N = 4358**
on the full set and **N = 1522** on the under-8 s subset; if a run reports a
different N, it scored a different manifest.

## What the manifest holds

200 utterances, 27.97 min of audio, 5 from each of the 40 `test-clean`
speakers, spanning 78 speaker-chapter pairs.

| | full set | under-8 s subset |
|---|---|---|
| utterances | 200 | 119 |
| total duration | 1678.39 s (27.97 min) | 569.39 s (9.49 min) |
| min / p50 / mean / p95 / max | 1.42 / 6.58 / 8.39 / 17.96 / 28.41 s | 1.42 / 4.72 / 4.78 / 7.83 / 7.97 s |
| reference words | 4358 | 1522 |

`under_8s = 1` means `duration_s < 8.0`. It exists because the robot's own
utterances are 1 to 8 s, and every metric in task 04 is reported on both sets.

## If you are on a different box

`flac2wav.py` needs *something* that can decode FLAC. On `gx10-1` there is no
`ffmpeg`, no `sox` and no `flac` binary, and the `vllm` venv's torchaudio 2.11
cannot decode either (it routes through torchcodec, which needs FFmpeg's shared
libraries — the verbatim error is in `CORPUS.md` §4 and in
`logs/torchaudio-crosscheck.txt`). What does work is the system `libsndfile1`
package through `ctypes`, which is the default `--backend libsndfile`.

If your box has `ffmpeg` or `sox`, either of these is equivalent and can
replace step 3 — the WAVs are byte-identical because the source is already
16 kHz mono 16-bit — after which `--verify` will still pass:

```bash
# ffmpeg
awk -F'\t' 'NR>1 {print $1}' bench/04/corpus/manifest.tsv | while read id; do
  s=${id%%-*}; r=${id#*-}; c=${r%%-*}
  ffmpeg -loglevel error -y -i ~/corpora/librispeech/test-clean/$s/$c/$id.flac \
         -ar 16000 -ac 1 -sample_fmt s16 ~/corpora/librispeech/wav/$id.wav
done
# sox
#   sox in.flac -r 16000 -c 1 -b 16 -e signed-integer out.wav
```

`flac2wav.py --backend torchaudio` is the third path, out of process against
`/home/ryan/venvs/vllm/bin/python`; it is recorded because the brief named it,
and it does not work here.
