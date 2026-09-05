# Fidelity instrument: scoping and the choice

Task 05 Part A.4. Ten minutes, three candidates, one requirement: a speaker
embedding with an **arm64 path on this box**, pinned, that turns a reference
clip and a synthesised clip into one cosine number.

Written 2026-09-05 on gx10-1 (DGX OS 24.04, aarch64, NVIDIA GB10, driver
580.173.02).

## Candidates

| candidate | arm64 path here | verdict |
|---|---|---|
| **NeMo TitaNet-L** — `nvidia/speakerverification_en_titanet_large` | already installable: `/home/ryan/venvs/nemo` has nemo_toolkit 3.0.0 + torch 2.14.0+cu130 from task 04, and task 04 loaded NeMo speaker/ASR models in it. One 97 MB `.nemo` artefact from HF, no build. | **chosen** |
| **ECAPA-TDNN via speechbrain** (`speechbrain/spkrec-ecapa-voxceleb`) | Not installed in any of the four venvs (checked: nemo, onnx, ct2, vllm). Not installed and not tried here — the reasoning, not a measurement: speechbrain is a pure-Python package on top of torch, so the wheel is not the arm64 risk; what it loads audio with is. Its `EncoderClassifier` audio path goes through `torchaudio`, and task 04 Part A established that **torchaudio cannot decode anything on this box** (torchcodec wants `libavutil.so.*`, no FFmpeg installed, no sudo). It would have to be driven tensor-first, which is a second thing to get right for no gain over TitaNet, inside the ten-minute scoping box. | passed over, not attempted |
| **Resemblyzer** (CPU, GE2E d-vector) | Not installed in any venv (same check). Not tried: it is a 256-d GE2E d-vector encoder, older and weaker than TitaNet-L, and it brings a `webrtcvad` C extension, which on aarch64 is a source build at best. It is the CPU fallback if the GPU path ever fails, and nothing here needed a fallback. | passed over, not attempted |

**Chosen: TitaNet-L in the existing nemo venv.** It costs no build, no new
wheel and no new venv; it is NVIDIA's own speaker-verification model, which is
the same vendor as the ASR instrument next door; and it is driven entirely
tensor-first (`model.forward(input_signal=..., input_signal_length=...)`), so
no audio decoder is involved and the box's missing FFmpeg never comes up.

## The pin

```
repo      nvidia/speakerverification_en_titanet_large   (Hugging Face)
revision  0dc382f40121a5fbd34db10a2bb04d826c2be6a8
artefact  speakerverification_en_titanet_large.nemo, 97 MB
embedding 192-d, cosine similarity
runtime   /home/ryan/venvs/nemo/bin/python
          nemo_toolkit 3.0.0, torch 2.14.0+cu130, numpy 2.5.2,
          huggingface_hub 1.30.0, lightning 2.4.0
device    cuda (GB10); CUDA context created before the weights load,
          per task 04's finding
```

`bench/05/fidelity.py` hard-codes the revision, so a rerun cannot silently pick
up a different checkpoint.

## Load time

| | seconds |
|---|---|
| first call, including the 97 MB HF download | 6.95 |
| warm, from the HF cache | 3.44 |

Measured by `fidelity.py` itself (`Embedder.load()` brackets the CUDA touch,
the `hf_hub_download` and `restore_from`). No `cudaSetDevice` failure occurred;
the one-element tensor on `cuda` succeeded on the first try with Tier A and
Tier B up.

## Audio handling

TitaNet wants 16 kHz mono float. Engines emit 22.05, 24 or 44.1 kHz. There is
no `ffmpeg`, `sox` or working `torchaudio` here, so `fidelity.py` reads PCM WAV
with the stdlib `wave` module and resamples in process with a band-limited FFT
resample (`rfft` → truncate/zero-pad → `irfft`), which is exact for a whole
clip and needs no filter design.

Checked: the 16 kHz reference, upsampled to 24 kHz, written out as a 24 kHz
PCM16 WAV and read back through the same path, embeds to **cosine 1.0000**
against the original. The resampler does not move the metric.

## Self-test — the three numbers

```
/home/ryan/venvs/nemo/bin/python bench/05/fidelity.py --self-test
```
(log: `bench/05/logs/fidelity-selftest.log`)

| case | files | cosine |
|---|---|---|
| reference vs itself | `ref-librispeech-5105.wav` × 2 | **1.0000** |
| same speaker, different chapter | `ref-librispeech-5105.wav` vs `same-5105.wav` | **0.9147** |
| **the floor** — a different speaker | `ref-librispeech-5105.wav` vs `other-7021.wav` | **0.1424** |

The floor speaker is also male (7021, `Nodo420`), so 0.1424 is the
*conservative* floor; a cross-sex pair would score lower and flatter every
engine. The instrument therefore has about 0.77 of usable range between "a
different person" and "the same person on a different day", and 0.9147 is the
practical ceiling: an engine cloning this voice perfectly would sit near it,
not near 1.0.

The self-test passes when the identity case is > 0.999 and the same-speaker
case beats the floor by more than 0.15.

## What this number is not

A cosine is a *speaker-identity* number. It says whether the synthesised voice
is the reference speaker; it says nothing about whether the speech is pleasant,
correctly prosodic, or free of artefacts — TitaNet will happily score a
buzzing, monotone clone high. Voice quality and emotive range are Ryan's
ranking from `bench/05/listen/`, and this column sits beside it.
