# The task 05 reference voice

Every engine clones the **same** clip, so the fidelity column compares engines
rather than references.

> **Update, 2026-09-05 18:00 — Ryan's clip arrived and is the reference this
> task actually used.** `voice.wav` + `voice.txt`, provenance and sha256 in
> **`bench/05/ref/PROVENANCE.md`**. Every engine in Part C cloned it and every
> fidelity number in `bench/05/runs/TABLE.md` is against it. The LibriSpeech
> files below remain the fidelity instrument's self-test material (ceiling and
> floor) and Kokoro's second column. The section "When Ryan's clip arrives" is
> kept as the procedure that was followed, with `ref-ryan.wav` read as
> `voice.wav`.

Ryan's own cloned-voice clip had not arrived on this box when Part A was
written (the brief, "Ryan's parts"), so the stand-in is one LibriSpeech
test-clean speaker, per the brief's Part A.1.

## When Ryan's clip arrives

Drop it in this directory as **`ref-ryan.wav`** (any rate; `fidelity.py`
resamples to 16 kHz in process, and 20–30 s of clean speech is what the
cloning engines want). Then rerun the fidelity column only — nothing else in
the task changes:

```bash
/home/ryan/venvs/nemo/bin/python bench/05/fidelity.py \
    --ref bench/05/ref/ref-ryan.wav \
    --items bench/05/listen/<engine> \
    --floor bench/05/ref/other-7021.wav \
    --out bench/05/runs/<engine>/fidelity-ryan.csv
```

Keep both columns. The LibriSpeech numbers stay in the table as the ones every
engine was actually driven with; a re-synthesis against `ref-ryan.wav` is a
second listening pass and is only worth doing for the engines that survive the
first ranking.

## The files

Built by `make_ref.py` (stdlib; FLAC decoded through the system
`libsndfile.so.1` by ctypes, the path `bench/04/corpus/flac2wav.py`
established — there is no `ffmpeg`, `sox` or `flac` CLI on this box). All three
are 16 kHz PCM16 mono, which is what LibriSpeech already is; the decode was
verified bit-exact against each FLAC's STREAMINFO MD5.

| file | speaker | utterance ids | seconds | bytes | sha256 |
|---|---|---|---|---|---|
| `ref-librispeech-5105.wav` | 5105 (M) | `5105-28241-0015` | 29.140 | 932 524 | `7c621a48374804209da42926e00044c846d0b62bd065cd08bff7ac76db512611` |
| `same-5105.wav` | 5105 (M) | `5105-28233-0007` | 26.140 | 836 524 | `fce7866786892e167e2eb3c96152b068812bd7b8bc669900d14713eaec43f140` |
| `other-7021.wav` | 7021 (M) | `7021-79740-0011` | 10.315 | 330 124 | `72d86d96ea142762222e5a563d53f3704243c4c0aa675672b4ef3823f01bbce3` |

Each is a **single** utterance, so no concatenation and no inserted silence was
needed; `make_ref.py` supports joining two consecutive utterances of the same
chapter with 0.3 s of silence and did not have to.

### `ref-librispeech-5105.wav` — the reference every engine clones

Speaker **5105**, `elongman`, male, test-clean, 8.12 minutes in the set
(`~/corpora/librispeech/SPEAKERS.TXT`). Utterance **`5105-28241-0015`**, chapter
28241, 29.140 s — the longest single test-clean utterance by a male speaker
that lands inside the brief's 20–30 s window.

> TO THE SURPRISE OF ALL AND ESPECIALLY OF LIEUTENANT PROCOPE THE LINE
> INDICATED A BOTTOM AT A NEARLY UNIFORM DEPTH OF FROM FOUR TO FIVE FATHOMS AND
> ALTHOUGH THE SOUNDING WAS PERSEVERED WITH CONTINUOUSLY FOR MORE THAN TWO
> HOURS OVER A CONSIDERABLE AREA THE DIFFERENCES OF LEVEL WERE INSIGNIFICANT
> NOT CORRESPONDING IN ANY DEGREE TO WHAT WOULD BE EXPECTED OVER THE SITE OF A
> CITY THAT HAD BEEN TERRACED LIKE THE SEATS OF AN AMPHITHEATER

### `same-5105.wav` — the fidelity self-test's upper case

The same speaker, a **different chapter** (28233), so the self-test's "same
speaker, different recording" number is not just the same session read twice.

> BEN ZOOF'S MOST AMBITIOUS DESIRE WAS TO INDUCE THE CAPTAIN TO GO WITH HIM AND
> END HIS DAYS IN HIS MUCH LOVED HOME AND SO INCESSANTLY WERE SERVADAC'S EARS
> BESIEGED WITH DESCRIPTIONS OF THE UNPARALLELED BEAUTIES AND ADVANTAGES OF
> THIS EIGHTEENTH ARRONDISSEMENT OF PARIS THAT HE COULD SCARCELY HEAR THE NAME
> OF MONTMARTRE WITHOUT A CONSCIOUS THRILL OF AVERSION

### `other-7021.wav` — the fidelity floor

A **different** speaker, **7021** (`Nodo420`), utterance `7021-79740-0011`,
10.315 s. Deliberately also male: a cross-sex floor would be flattering, and
the point of the floor is the number an engine that ignored the reference
entirely would score.

> SO SAYING SHE LED THE WAY ON TIPTOE FOLLOWED BY THE CHILDREN OUT OF THE ROOM
> AND ROUND BY A CIRCUITOUS ROUTE TO THE PIAZZA THERE

## Licence

LibriSpeech (Panayotov, Chen, Povey and Khudanpur, ICASSP 2015) is released
under **CC BY 4.0** — `~/corpora/librispeech/LICENSE.TXT`. Derived from public
domain LibriVox recordings. Attribution: *LibriSpeech ASR corpus*,
<https://www.openslr.org/12>, CC BY 4.0. These three WAVs are format
conversions of test-clean FLACs and carry the same licence.

## Reproducing

```bash
python3 bench/05/ref/make_ref.py            # rewrite all three
python3 bench/05/ref/make_ref.py --verify   # re-check without writing
```
