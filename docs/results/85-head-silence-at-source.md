# Results 85 Part A: the reference clip's own silence, and how it enters the clone

Box **gx10-2**, 2026-09-24. No window: the clip analysis is pure CPU, and the
engine read is from `deploy/tts-standin/model_orig.py`, which is the image's
`model.py` byte for byte (sha256 `8447b40d9ae98991…`, verified against a fresh
extraction earlier tonight). Nothing was started, restarted or touched.

The clip is `deploy/tts-qwen3-vc/voice.wav`, sha256 `3833d22d5f5ca8f6…`,
byte-identical to `bench/05/ref/voice.wav` and matching that file's
PROVENANCE. **24 kHz, mono, 16-bit, 9.680 s.**

## A — the clip

| measure | −50 dBFS | −40 dBFS |
|---|---|---|
| **leading silence** | **80 ms** | **100 ms** |
| trailing silence | 20 ms | 40 ms |

Peak −11.8 dBFS, median frame −32.2 dBFS, 10 ms frames.

First 50 ms from the −50 crossing: `[-45.6, -40.7, -39.8, -38.0, -22.6]` — a
soft four-frame ramp and then a 15 dB jump.

**Five internal pauses** of ≥100 ms below −50 dBFS:

| at | length |
|---|---|
| 0.82 s | 270 ms |
| 2.68 s | 640 ms |
| 5.14 s | **780 ms** |
| 6.01 s | 500 ms |
| 7.94 s | 470 ms |

`ref_text` (142 chars): *"Hello there. I'm your robot assistant, and I'm glad
to be here with you today. Let me know what you'd like to do, and I'll do my
best to help."*

### Is the first word the first sound? Yes — and the check that said otherwise was wrong

The STT's word timings put "Hello" at 0.320 s against first energy at 0.080 s,
which looks like 240 ms of non-word sound. **It is not.** The same alignment
put the clip's last word ending at **9.920 s in a 9.680 s file**, which is
impossible, and against constructed ground truth the ASR's word starts run
**+340 to +480 ms late** (see results 82's B.5 retraction, same night).
Corrected for that bias, "Hello" lands at or before the 0.080 s crossing.

**So the first word is the first sound, there is no breath or lead-in, and the
leading silence is the 80 ms measured from the waveform.** Reporting the 240 ms
gap would have invented a breath out of a biased clock.

## A — how the reference enters the clone's prompt

**Its leading frames do enter. There is no trimming of the reference anywhere**
— no VAD, no silence strip, no threshold. `soundfile.read` and a mono
downmix is the whole of it (`model_orig.py:216-218`).

**But the engine adds silence of its own, and this is the finding.**
`_load_ref_audio_with_silence` (`model_orig.py:207-222`) **appends 0.5 s of
zeros to the reference's tail**, and its docstring says exactly why:

> "The ICL voice-cloning prompt ends with the last codec token of the reference
> audio, so the model's first generated token is conditioned on whatever
> phoneme the reference ends with. Appending a short silence makes the last
> tokens encode silence instead, preventing that phoneme from bleeding into the
> start of the generated speech."

It is on by default the whole way down the live path — `append_silence: bool =
True` at `:402`, `:752` (`generate_voice_clone`) and `:884`
(`generate_voice_clone_streaming`), resolved to `silence_secs = 0.5` at `:375`
— and the live wrapper never passes the argument, so it takes the default.

## What this means for Part B

**Part B as briefed is not justified, and I am not asking for the window.**

The brief's condition was "only if A finds leading silence". A finds leading
silence of **80 ms at −50 and 100 ms at −40**. Trimming to a 30–50 ms pre-roll
would therefore remove **at most ~50 ms** from a head that results 72 measured
at **450–990 ms**. That is under 10 percent of the smallest head, and it would
cost a re-render of the reference, a recomputed embedding and a listening pair
to buy it. The reference's leading silence is not the head's source.

### The candidate A did find, which is a different experiment

The engine deliberately conditions the model's first generated token on
**0.5 s of silence**. The head is 450–990 ms. That is the same order, it is a
named mechanism rather than an inference from a correlation, and it is a
**parameter** (`append_silence`, `silence_secs`) rather than a property of the
clip.

Stated honestly about its status: **this is a hypothesis with a mechanism and a
matching magnitude, not a measurement.** It predicts that lowering
`silence_secs` shortens the head, and the engine's own docstring predicts the
cost — the reference's last phoneme bleeding into the start of generated
speech. Both are testable on the stand-in the same way task 78's arms were, and
the bleed is a listening judgement that is Ryan's.

Results 72 B.7 ruled out **the clip's own** trailing silence, which is 20–40 ms.
It did not test the **engine's appended** 0.5 s, which is a different quantity
and twelve times larger.

## On "the head is the talker's own onset behaviour"

The planning session's instruction, written before this engine read landed, was
to record the head as the talker's own onset behaviour with task 80's trim as
the route. **Half of that is supported and half is not.**

**Task 80's trim is the route for today's audio, and nothing here changes it.**
Whatever the head's source, the shipped fix is to detect and cut it per clause
on level, which results 72 B.7d already settled and task 80's corpus measured.
That stands.

**But "the talker's own onset behaviour" is not what A found.** That phrasing
says the head is intrinsic — a property of the model with no handle on it.
A found a handle: the engine deliberately conditions the first generated token
on 0.5 s of silence, by a default the live path takes and a parameter it
exposes. An intrinsic onset and a conditioned one look identical in the audio
and are not the same finding, and only one of them can be turned off.

So the head's source is **still open**, with one named candidate of the right
magnitude that has not been tested. Recording it as intrinsic would close a
question this task did not answer.

## Provenance

Script `bench/85/gx10-2/a_reference_clip.py`, rows
`bench/85/gx10-2/A-reference-clip.json`. The live service, its `voices.json`,
its `voice.wav` and its precomputed embedding were not touched.
