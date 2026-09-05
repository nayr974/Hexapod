# Task 04 Part F: the far-field corpora

Part A's corpus is LibriSpeech `test-clean` — read speech, close mic, no room.
Part F is the confirmation step: **does the Part C ordering survive audio that
was recorded through a room?** Ryan cannot record the Reachy corpus the brief
originally asked for, so the confirmation uses two public far-field sets
instead. What was actually run, with times, sizes and checksums, is in
[`CORPUS.md`](CORPUS.md); this file is how to do it again.

```
bench/04/corpus-far/
  voices/manifest.tsv   200 rows: the Part A six columns + room, distractor,
                        mic, source_id
  slurp/manifest.tsv    200 rows: the Part A six columns + scenario, action,
                        recording_id
  select_voices.py      seeded balanced draw over the VOiCES devkit index
  select_slurp.py       seeded stratified draw over the SLURP test split
  to_wav.py             materialise the WAVs, fill the sha256 column, --verify
  flacwav.py            shared helpers; imports Part A's libsndfile binding
  wer_by_group.py       joins wer.py's per_utt.csv to the extra manifest
                        columns and pools S/I/D/N/WER inside each group
  CORPUS.md             the run record: every command, its time and its output
  logs/                 verbatim captures
```

`wer_by_group.py` is what turns a single Part F number into the per-room,
per-distractor and per-mic answer the corpus was drawn to give. It reads the
`per_utt.csv` that `bench/04/wer.py --out` writes, joins it to this
directory's manifest on `id`, and prints a markdown table per grouping column
with utts, N, S, I, D and the **pooled** WER — `(S + I + D) / N` inside the
group, never the mean of the per-utterance rates. With no `--group` it uses
every manifest column that is not one of the Part A six and not an identity
(`source_id`, `recording_id`); `--subset under_8s` restricts to the manifest's
short rows, which is only meaningful on SLURP. Standard library only, like
everything else here.

```bash
python3 bench/04/corpus-far/wer_by_group.py \
    --per-utt bench/04/runs/partF/voices/<engine>/per_utt.csv \
    --manifest bench/04/corpus-far/voices/manifest.tsv \
    --group room --group distractor --group mic \
    --out bench/04/runs/partF/voices/<engine>/wer-by-group.md
```

The audio is **not in the repo**. It lives under `~/corpora/voices/` and
`~/corpora/slurp/`; the manifests hold absolute paths into
`~/corpora/voices/wav/` (97 MB) and `~/corpora/slurp/wav/` (20 MB).

Everything here is Python standard library, run with the system `python3`
(3.12.3). Nothing is installed: no pip, no apt, no sudo, no venv. The only
non-stdlib thing touched is the *system* shared library `libsndfile.so.1`,
through the `ctypes` binding Part A already wrote — `flacwav.py` imports
`SndFile` out of `bench/04/corpus/flac2wav.py` by path rather than copying it,
so there is one FLAC decoder in the repo. There is no `ffmpeg`, no `sox` and no
`flac` binary on this box; there is also no `aws` CLI, so S3 is reached over
anonymous HTTPS with `curl`.

## Why these two sets, and what each is for

Neither set alone answers the question; together they bracket it.

| | VOiCES | SLURP |
|---|---|---|
| what it is | LibriSpeech read speech **re-played through a loudspeaker and re-recorded** across four rooms, with distractor noise | people speaking **commands to a voice assistant**, recorded simultaneously on a headset and on far-field mics in a room |
| utterances in the manifest | 200 | 200 |
| total audio | 3144.03 s (52.40 min) | 616.87 s (10.28 min) |
| median duration | 15.94 s | 2.75 s |
| under-8 s rows | **3** | **198** |
| reference words (`wer.py` N) | 8623 full / 36 under-8 s | 1451 full / 1369 under-8 s |
| mic distance | 0.97 m to 9.83 m, measured | not published |
| licence | CC BY 4.0 | audio **CC BY-NC 4.0**, text CC BY 4.0 |

VOiCES gives real reverberation, real background noise and a measured
speaker-to-mic distance, but its segments are ~16 s of literary read speech —
nothing like what is said to a robot, and its under-8 s subset is three rows,
which is not a subset anyone should quote a WER from. SLURP gives exactly the
short, imperative, out-of-domain utterances the robot will hear (198 of 200
rows under 8 s) at a real far-field mic, but publishes no room or distance
metadata. Read them as: **VOiCES answers "does the room break it", SLURP
answers "does the phrasing and the length break it"**.

### Licence, and the one restriction that matters

- **VOiCES** is Creative Commons **BY 4.0**, "free for commercial, academic,
  and government use" (project page and the corpus readme). Attribution:
  Richey et al., *Voices Obscured in Complex Environmental Settings (VOiCES)
  corpus*, SRI International and Lab41/In-Q-Tel, arXiv:1804.05053.
- **SLURP** is dual-licensed. The textual data in the GitHub repo (which is
  where the transcripts and the metadata come from) is CC BY 4.0. **The audio
  on Zenodo is CC BY-NC 4.0 — non-commercial.** It is used here **for
  evaluation only**: to measure engines, never as training data, and nothing
  derived from it ships in the robot. It is not redistributed by this repo —
  only the manifest, which holds ids, durations, checksums and the
  transcripts (the CC BY 4.0 half). Bastianelli, Vanzo, Swietojanski and
  Rieser, *SLURP: A Spoken Language Understanding Resource Package*, EMNLP
  2020. Emotech will grant a less restrictive audio licence on request
  (`info@emotech.co`) if that ever matters.

## Reproduce

### 1. VOiCES: download

The Lab41 bucket `lab41openaudiocorpus` holds **five objects and no directory
prefixes**. There is no `distant-16k/` key space to list or fetch individual
files from; `distant-16k` is a directory *inside* the tarballs:

```bash
curl -s "https://lab41openaudiocorpus.s3.amazonaws.com/?list-type=2"
#   VOiCES_competition.tar.gz   20946282205
#   VOiCES_devkit.tar.gz        29543349376
#   VOiCES_release.tar.gz      448753406236
#   recording_data.tar.gz          59238743
#   test.txt                              0
```

So getting 200 files means downloading the 27.5 GiB devkit — the smallest
archive that carries distant recordings *and* transcripts.

```bash
mkdir -p ~/corpora/voices && cd ~/corpora/voices
curl -fL --retry 3 -o VOiCES_devkit.tar.gz \
     https://lab41openaudiocorpus.s3.amazonaws.com/VOiCES_devkit.tar.gz
sha256sum VOiCES_devkit.tar.gz
# expect: dd79fd878bcf0faa250a918e13e8f1f0a19463ce1dc29bc343c3a55d0fa72329

curl -fL -o recording_data.tar.gz \
     https://lab41openaudiocorpus.s3.amazonaws.com/recording_data.tar.gz
sha256sum recording_data.tar.gz
# expect: 45c573afc80de8a027b2c870c77dac548bc6c90ac6c475e059193699607396fc
mkdir -p recording_data && tar -xzf recording_data.tar.gz -C recording_data
```

16 min 52 s for the devkit at 27.8 MiB/s, 2.2 s for `recording_data`.
`recording_data/distances.csv` is the mic-to-speaker distance table; it is the
only place the "how far away is this" number lives.

### 2. VOiCES: index the archive and pull out the references

The archive is one gzip stream, so it cannot be seeked. One streaming pass
writes the member list and extracts every non-WAV member (the `references/`
tables):

```bash
cd ~/corpora/voices && mkdir -p devkit_meta
python3 - <<'PY'
import tarfile, os
with open('devkit_index.tsv', 'w') as idx:
    idx.write('name\tsize\n')
    with tarfile.open('VOiCES_devkit.tar.gz', mode='r|gz') as tar:
        for m in tar:
            if not m.isfile():
                continue
            idx.write('%s\t%d\n' % (m.name, m.size))
            if not m.name.endswith('.wav'):
                dst = os.path.join('devkit_meta', m.name.replace('/', '__'))
                open(dst, 'wb').write(tar.extractfile(m).read())
PY
```

2 min 3 s, 20255 members, 35.1 GiB uncompressed. It writes the seven
`references/` files, of which the two that matter are
`VOiCES_devkit__references__test_index.csv` (3.6 MB, 6400 rows) and
`VOiCES_devkit__references__filename_transcripts` (305 MB, 999168 rows — this
is the file the corpus readme calls `Lab41-SRI-VOiCES.refs`).

### 3. VOiCES: select and materialise

```bash
python3 bench/04/corpus-far/select_voices.py     # 0.05 s
python3 bench/04/corpus-far/to_wav.py --corpus voices   # 1 min 40 s
python3 bench/04/corpus-far/to_wav.py --corpus voices --verify   # exit 0 when clean
```

Defaults are the ones that produced the committed manifest: `--seed 20260905`,
`--n 200`, index `~/corpora/voices/devkit_meta/VOiCES_devkit__references__test_index.csv`,
`--wav-dir ~/corpora/voices/wav`.

`to_wav.py --corpus voices` streams the tarball once more and writes only the
200 members the manifest names, rebuilding each member path from the row's
`id`, `room` and `distractor`. VOiCES ships 16 kHz mono 16-bit WAV, so no
conversion happens; the script checks every RIFF header and would re-encode
through libsndfile if one were not in that format (none were).

### 4. SLURP: download

`scripts/download_audio.sh` in <https://github.com/pswietojanski/slurp> names
the Zenodo URLs. Only `slurp_real` is needed — `slurp_synth` is TTS audio, not
a microphone:

```bash
mkdir -p ~/corpora/slurp && cd ~/corpora/slurp
curl -fL --retry 3 -o slurp_real.tar.gz \
     https://zenodo.org/record/4274930/files/slurp_real.tar.gz
md5sum slurp_real.tar.gz     # 9efc0f058ced47bf5131c7cb2cade513  (Zenodo's own)
sha256sum slurp_real.tar.gz  # 7f8fdd5e58960d22d2d0557612a407dd57bfa6188776f2d4fd47926a68b18dd5
tar -xzf slurp_real.tar.gz   # -> slurp_real/, 72395 FLACs, 3.8 GB

mkdir -p meta && cd meta
for f in dataset/slurp/test.jsonl dataset/slurp/metadata.json LICENSE.txt README.md; do
  curl -sL -O "https://raw.githubusercontent.com/pswietojanski/slurp/master/$f"
done
curl -sL -o slurp_zenodo_LICENSE.txt \
     "https://zenodo.org/api/records/4274930/files/LICENSE.txt/content"
```

30 min 36 s for the 3.65 GiB archive (Zenodo served 2.0 MiB/s), 19 s to
extract.

### 5. SLURP: select and convert

```bash
python3 bench/04/corpus-far/select_slurp.py    # 0.15 s
python3 bench/04/corpus-far/to_wav.py --corpus slurp   # 0.08 s, 7500x realtime
python3 bench/04/corpus-far/to_wav.py --corpus slurp --verify
```

Defaults: `--seed 20260905`, `--n 200`, `--repo-meta ~/corpora/slurp/meta`,
`--audio-root ~/corpora/slurp/slurp_real`, `--wav-dir ~/corpora/slurp/wav`,
`--reference-field sentence`.

### 6. Verify checksums

Both `--verify` runs check three things per row: the WAV's SHA-256 against the
manifest, the RIFF header against 16 kHz / mono / PCM16, and the frame count
against `duration_s`. Expect:

```
verified 200 rows: 0 missing, 0 sha256 mismatches, 0 format mismatches, 0 duration mismatches
total audio 3144.03 s (52.40 min)      # voices
total audio  616.87 s (10.28 min)      # slurp
```

Checksums alone, without the source archives, are also enough:

```bash
awk -F'\t' 'NR>1 {print $5"  "$2}' bench/04/corpus-far/voices/manifest.tsv | sha256sum -c -
awk -F'\t' 'NR>1 {print $5"  "$2}' bench/04/corpus-far/slurp/manifest.tsv  | sha256sum -c -
```

### 7. Score an engine

Identical to Part A — same `wer.py`, same normalisation, so the numbers compare
across all three corpora:

```bash
python3 bench/04/wer.py --ref bench/04/corpus-far/voices/manifest.tsv \
                        --hyp runs/<engine>/voices-hyps.jsonl \
                        --out runs/<engine>/voices.per_utt.csv
python3 bench/04/wer.py --ref bench/04/corpus-far/slurp/manifest.tsv \
                        --hyp runs/<engine>/slurp-hyps.jsonl \
                        --out runs/<engine>/slurp.per_utt.csv --subset under_8s
```

Reference word counts, for checking that a run scored the right manifest:

| | full set | under-8 s |
|---|---|---|
| VOiCES | N = 8623 (200 utts) | N = 36 (3 utts) |
| SLURP | N = 1451 (200 utts) | N = 1369 (198 utts) |

**Do not quote a VOiCES under-8 s WER.** Three utterances and 36 words is
noise. Quote VOiCES full-set WER and SLURP on both.

## The VOiCES draw

### File names

Eleven dash-separated fields, from the corpus readme
(<https://iqtlabs.github.io/voices/Lab41-SRI-VOiCES_README/>):

```
Lab41-SRI-VOiCES-rm4-babb-sp4899-ch032639-sg0029-mc01-stu-clo-dg160.wav
                  |   |     |       |       |     |    |   |    |
                  |   |     |       |       |     |    |   |    loudspeaker
                  |   |     |       |       |     |    |   |    rotation, deg
                  |   |     |       |       |     |    |   mic location
                  |   |     |       |       |     |    mic type
                  |   |     |       |       |     mic number
                  |   |     |       |       VOiCES segment in the chapter
                  |   |     |       LibriSpeech chapter
                  |   |     LibriSpeech speaker
                  |   distractor noise
                  room
```

- rooms `rm1` (146"x107"), `rm2` (225"x158"), `rm3`, `rm4`
- distractors `none`, `musi` (music), `tele` (television), `babb` (babble)
- mic types `stu` (cardioid dynamic studio), `lav` (omni condenser lavalier),
  `bar`, `mem`
- mic locations `clo` closest, on table / `mid` mid-distance, on table / `far`
  farthest, on stand / `beh` behind the speaker, on stand / `cec` ceiling clear
  / `ceo` ceiling obstructed / `tbo` table, partly obstructed / `wal` wall,
  fully obstructed / `ds1`–`ds3` near a distractor / `tbc`, `sho`, `ref`, `obs`

The source files are `Lab41-SRI-VOiCES-src-sp<spk>-ch<chap>-sg<seg>.wav`; that
stem is the manifest's `source_id`.

### The mic positions the brief asked for do not exist in the devkit

The brief asked to balance over `clo`, `mid`, `far` and one obstructed
position. **The devkit's speech recordings exist for two microphones only** —
`mc01-stu-clo` and `mc05-stu-far`, "the nearest and furthest mics" (corpus
readme, `VOiCES_devkit` section). `mid`, `beh` and the rest are in the devkit
only as room-response sweeps and distractor tracks, never as speech; speech at
those positions is in `VOiCES_release.tar.gz`, which is 448 GB. So the
mic-position axis has two levels here, not four. Rooms 3 and 4 are included in
exchange, which the brief did not ask for and which widens the reverberation
range rather than narrowing it.

### The draw

`references/test_index.csv` is a clean factorial: 200 distinct source segments
x (4 rooms x 4 distractors x 2 mic positions) = 6400 rows, exactly one row per
(segment, cell). Sampling rows naively would draw the same sentence up to 32
times, so `select_voices.py` instead

1. builds a bag of 200 cell labels from each cell's quota — `200 = 32*6 + 8`,
   so eight cells drawn at random get 7 rows and the other 24 get 6,
2. shuffles the 200 segments and the bag with `random.Random(20260905)` and
   zips them.

The result is 200 rows with 200 distinct source segments, 200 distinct
transcripts, 100 distinct LibriSpeech speakers, and every cell within one row
of every other. Marginals: `rm1` 50 / `rm2` 50 / `rm3` 52 / `rm4` 48;
`babb` 50 / `musi` 52 / `none` 48 / `tele` 50; `clo` 101 / `far` 99.

### Distance

From `recording_data/distances.csv`, mic to foreground loudspeaker, for the
rows actually drawn:

| room | `clo` | `far` |
|---|---|---|
| rm1 | 38 in / 0.97 m | 119 in / 3.02 m |
| rm2 | 80 in / 2.03 m | 228 in / 5.79 m |
| rm3 | 67 in / 1.70 m | 281 in / 7.14 m |
| rm4 | 72 in / 1.83 m | 387 in / 9.83 m |

The robot's own 1–3 m case is `rm1-far`, `rm3-clo`, `rm4-clo` and `rm2-clo`;
`rm2-far` through `rm4-far` are further than the robot will ever be used at and
are the pessimistic end.

### References

`reference` is the `transcript` column of `references/test_index.csv` — already
lower case, no punctuation, apostrophes kept. Cross-checked against
`references/filename_transcripts` (the corpus readme's `Lab41-SRI-VOiCES.refs`,
999168 rows covering the whole release) for all 200 rows: **200/200 identical**.

## The SLURP draw

### Far-field means "no `-headset` suffix"

SLURP's `README.md` states the convention: "Naming convention for audio files
encodes close and distant microphones (`-headset` suffix denotes close-talk
variant)". `select_slurp.py` only ever keeps files that do *not* end in
`-headset.flac`. Of the 2974 test-split entries, 2856 have at least one
far-field recording (6797 in total); the other 118 were recorded on the headset
only.

### What the metadata does not have

The brief asked to balance over recording position / headset type if the
metadata carries it. **It does not.** The complete set of per-recording fields
is:

- `test.jsonl` → `file`, `wer`, `ent_wer`, `status`
- `metadata.json` → `ansid`, `recid`, `status`, `usrid`

No microphone id, no distance, no room, no device. The only far-field structure
in SLURP is the binary headset/not-headset split. `usrid` encodes speaker
gender and whether English is their first language (`FO-488` = female, other
first language), so the draw's speaker mix is reported but not stratified on.

The strata are therefore the **18 SLURP scenarios** — `alarm`, `audio`,
`calendar`, `cooking`, `datetime`, `email`, `general`, `iot`, `lists`, `music`,
`news`, `play`, `qa`, `recommendation`, `social`, `takeaway`, `transport`,
`weather` — at 11 or 12 each (`200 = 18*11 + 2`, so `calendar` and `lists` get
12). One far-field recording per selected entry, chosen by the same rng.
Result: 200 rows, 18 scenarios, 39 actions, 89 distinct speakers; gender
F 102 / M 76 / unknown 22; first language other 96 / English 82 / unknown 22.

### The reference field

`reference` is the **`sentence` field of `dataset/slurp/test.jsonl`**. That is
SLURP's normalised transcript — lower case, no punctuation, numerals spelled
out — and it is the field the published SLURP ASR recipes score against.

`metadata.json` also carries `sentence_normalised` and `sentence_original` (the
raw prompt as typed). On the test split `sentence` equals `sentence_normalised`
for 2685 of 2974 entries and `sentence_original` for 455. Where they disagree,
`sentence_normalised` is frequently the worse reference: it drops words
(`"send email to"` where the utterance is `"send email to jessica"`;
`"i would like my to feed and pet my dog"` for `"...my robot to feed..."`) and
normalises `9:30` to `"nine hundred and thirty"`. `select_slurp.py
--reference-field sentence_normalised` will build the alternative manifest if
anyone wants to see the difference; the committed manifest is the default.

## What the manifests hold

### `voices/manifest.tsv`

| column | |
|---|---|
| `id` | the VOiCES query name, i.e. the file name without `.wav` |
| `path` | `~/corpora/voices/wav/<id>.wav`, absolute |
| `duration_s` | `noisy_length / noisy_sr` from the index, 3 decimals |
| `reference` | the index's `transcript` |
| `sha256` | of the WAV |
| `under_8s` | `1` when `duration_s < 8.0` |
| `room` | `rm1`…`rm4` |
| `distractor` | `none` / `musi` / `tele` / `babb` |
| `mic` | mic *position*: `clo` or `far`; the full channel tag `mc01-stu-clo` is inside `id` |
| `source_id` | `Lab41-SRI-VOiCES-src-sp<spk>-ch<chap>-sg<seg>` |

| | full set | under-8 s subset |
|---|---|---|
| utterances | 200 | 3 |
| total duration | 3144.03 s (52.40 min) | 15.67 s |
| min / p50 / mean / p95 / max | 3.67 / 15.94 / 15.72 / 16.80 / 24.80 s | 3.67 / 5.00 / 5.22 / 7.00 / 7.00 s |
| reference words | 8623 | 36 |

### `slurp/manifest.tsv`

| column | |
|---|---|
| `id` | `slurp-<slurp_id>-<recid>` |
| `path` | `~/corpora/slurp/wav/<id>.wav`, absolute |
| `duration_s` | from the source FLAC's STREAMINFO header, 3 decimals |
| `reference` | `test.jsonl`'s `sentence` |
| `sha256` | of the WAV |
| `under_8s` | `1` when `duration_s < 8.0` |
| `scenario` | the stratification variable, 18 values |
| `action` | SLURP action, 39 values in the draw |
| `recording_id` | the source FLAC's file name, e.g. `audio-1497872916.flac` |

| | full set | under-8 s subset |
|---|---|---|
| utterances | 200 | 198 |
| total duration | 616.87 s (10.28 min) | 587.76 s (9.80 min) |
| min / p50 / mean / p95 / max | 0.90 / 2.75 / 3.08 / 5.89 / 19.45 s | 0.90 / 2.75 / 2.97 / 5.76 / 7.04 s |
| reference words | 1451 | 1369 |

## If you are on a different box

`to_wav.py --corpus slurp` needs something that can decode FLAC. On `gx10-1`
that is the system `libsndfile.so.1` through `ctypes`, inherited from Part A —
see Part A's README, "If you are on a different box", for the `ffmpeg` and
`sox` equivalents. SLURP's audio is already 16 kHz mono 16-bit, so the
conversion is a container change and is bit-exact, and the script refuses
anything that is not rather than resampling silently.

`to_wav.py --corpus voices` needs no decoder at all — VOiCES ships WAV — but it
does need the 27.5 GiB tarball on local disk, because the bucket has no
per-file keys.
