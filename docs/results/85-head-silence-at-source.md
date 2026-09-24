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

> **FALSIFIED, 2026-09-24, same night — this was not the finding.** The append
> described in this section is **dead code on this deployment**: the live path
> takes the precomputed-prompt branch, which never loads the reference audio,
> and the stored `.pt` holds 121 codec frames, the clip's exact length, with no
> appended silence. See "The appended-silence candidate is FALSIFIED" and
> "Part C" below. The code read here is accurate; the conclusion drawn from it
> was wrong because I had not traced it to the running path.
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

> **WRONG, 2026-09-24 — "the whole way down the live path" is the error.** The
> dispatch at `model_orig.py:234-239` sends every request carrying a
> `voice_clone_prompt` to `_resolve_precomputed_voice_clone_prompt`, **and
> `append_silence` is not passed to that branch at all**. Those defaults are
> real but never read here.

## The appended-silence candidate is FALSIFIED — it never runs here

**Added on the same night, before Part B's window was spent.** The 0.5 s append
I identified above is **dead code on this deployment**. I found the mechanism in
the source and did not check which branch the live path takes.

The chain, each link read:

1. `model_orig.py:234-239` — `_resolve_voice_clone_prompt` dispatches on
   `if voice_clone_prompt is not None:` straight to
   `_resolve_precomputed_voice_clone_prompt`, and **`append_silence` is not
   passed to that branch at all**. It is used only in the from-reference branch
   (`:243-249`).
2. `_load_ref_audio_with_silence` (`:207-222`) is reached **only** from
   `_resolve_voice_clone_prompt_from_reference` (`:375-376`).
3. The wrapper passes `voice_clone_prompt=` on **every** request
   (`deploy/tts-qwen3-vc/run_server.py:369`).
4. That prompt comes from `openai_server._load_voice_clone_prompt`, which
   `torch.load`s the `.pt` when it exists (`openai_server.py:299-302`) and
   otherwise builds it with `tts_model.model.create_voice_clone_prompt`
   (`:315`) — the **inner** model, `qwen_tts/inference/qwen3_tts_model.py`,
   which contains no silence or zero-padding append anywhere.
5. Both deployments set `speaker_embeddings: /config/speakers/ref_voice.pt` in
   `voices.json`, and the file is present (37,045 B, dated 2026-09-07).

**So no silence is appended to the reference on this deployment, and the
450–990 ms head happens anyway. Appended silence cannot be its cause.**

### What that costs and what it settles

Part B's arm would have varied a parameter that is never read, on a path that
is never taken, and produced a clean null across all three arms — which I would
then have had to explain. The window is not spent.

**And it settles the framing the planning session had right.** With the
appended silence excluded, and the clip's leading silence at 80 ms and its
trailing at 20–40 ms, **no property of the reference and no silence the engine
adds accounts for the head.** The head is the talker's own onset behaviour, as
planning said, and task 80's trim is the route. I reopened that on a mechanism
I had not traced to the running path; it is closed again, now with the reason.

## What this means for Part B (superseded by the section above)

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

## Part C — the silence is not in the `.pt` either. Final negative.

Part A showed the *request* path appends no silence. It left one step open,
which the planning session named: **what built the `.pt`?** If
`_precompute_all_embeddings` had gone through the outer model's from-reference
path with `append_silence=True`, the 0.5 s would be baked into the stored
codec-token prompt and every clause conditioned on it after all.

**It did not, and the stored prompt proves it.**

### The call chain, with file:line

| step | where |
|---|---|
| `_precompute_all_embeddings` calls | `deploy/tts-qwen3-vc/run_server.py:93` → `openai_server._load_voice_clone_prompt(voice_cfg, voice_name, model)` |
| which builds with | `openai_server.py:315` → `tts_model.model.create_voice_clone_prompt(ref_audio, [ref_text])` — the **inner** model |
| the inner model is | `qwen_tts/inference/qwen3_tts_model.py:356`; **no silence or zero-padding append anywhere in it** |
| and saves | `openai_server.py:326` → `torch.save(vcp, pt_path)` |

The outer `_load_ref_audio_with_silence` (`model.py:207-222`) is reached **only**
from `_resolve_voice_clone_prompt_from_reference` (`:375-376`), which is not on
this path. `append_silence` is never passed and never read.

### The stored prompt itself, read first-hand

`deploy/tts-qwen3-vc/speakers/ref_voice.pt` (2026-09-07, 37,045 B):

```
ref_code          list[1] -> tensor (121, 16) int64
ref_spk_embedding list[1] -> tensor (2048,) bfloat16
x_vector_only_mode / icl_mode : bool
```

**121 codec frames at 12.5 Hz is 9.680 s — the reference clip's exact duration,
to the frame.** Had the 0.5 s been appended it would be ~127 frames (9.680 +
0.5 = 10.18 s → 127.2). It is not.

Corroborated from the token content rather than the count alone: **the last 8
frames are 8 distinct 16-codebook vectors**, not a repeated run as a silent tail
would give. The last three, codebooks 0–5:

```
[1256, 237, 1143, 1805, 460, 492]
[1874, 1940,  154, 1687, 925, 1444]
[1824,   19, 1026, 1439, 1475, 1353]
```

### So Part C closes it

The appended silence is absent from the request path (Part A), absent from the
build path (the chain above), and absent from the stored prompt (121 frames,
non-repeating tail). **No arm is worth running** — regenerating the `.pt` with
`append_silence=False` would reproduce the `.pt` that already exists.

Together with Part A's measurements — leading silence 80 ms at −50 and 100 ms
at −40, trailing 20–40 ms, the first word being the first sound — **nothing
about the reference and nothing the engine adds to it accounts for the
450–990 ms head.** That is the final negative for task 85.

## On "the head is the talker's own onset behaviour"

The planning session's instruction, written before this engine read landed, was
to record the head as the talker's own onset behaviour with task 80's trim as
the route. **Half of that is supported and half is not.**

**Task 80's trim is the route for today's audio, and nothing here changes it.**
Whatever the head's source, the shipped fix is to detect and cut it per clause
on level, which results 72 B.7d already settled and task 80's corpus measured.
That stands.

> **SUPERSEDED, 2026-09-24.** The paragraph below argued the source was still
> open because A had found a handle. Part C closed it: the handle is not
> connected to anything on this deployment. The planning session's original
> framing stands and this objection does not.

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
`bench/85/gx10-2/A-reference-clip.json`, run 2026-09-24.

**Part C's `.pt` read has no script** — it was three `torch.load` calls at the
terminal on 2026-09-24 against
`deploy/tts-qwen3-vc/speakers/ref_voice.pt` (37,045 B, dated 2026-09-07),
printing `ref_code`'s shape and its last frames. The shape `(121, 16)` and the
eight distinct tail vectors quoted are that output. Reproduce with
`torch.load(path, map_location="cpu", weights_only=False)["ref_code"][0]`.

## Open and untested, as of 2026-09-24

- **Why the head is 450–990 ms.** Every reference-side cause is excluded; no
  positive cause is established. "The talker's own onset behaviour" is a label
  for the remainder, not a measurement.
- **Whether appending silence would *shorten* the head** was never tested —
  only whether it is currently applied (it is not).
- **The from-reference path** (`_resolve_voice_clone_prompt_from_reference`) is
  unexercised here. It would answer a question about the engine, not about the
  robot's head. The live service, its `voices.json`,
its `voice.wav` and its precomputed embedding were not touched.
