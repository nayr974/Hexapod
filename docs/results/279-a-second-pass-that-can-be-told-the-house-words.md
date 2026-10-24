# 279 results: a second pass that can be told the house words

gx10-2, 2026-10-24. Stand-in only: `stt-second-pass.service` (:18804),
`stt-nemo-speech.service` (:18801), `tts-qwen3-vc.service` (:8013) and the
Tier B container were not stopped, restarted or reconfigured, and no
`brain.env` or unit file was edited.

**`docs/architecture/personality.md`: NO ROW MOVES, and the recommendation is
why.** The brief serves section 2.5 Hearing and says row 2.5 moves only if a
later brief swaps the live unit. This task recommends KEEPING the live
parakeet second pass, so there is no swap to record: 2.5 still describes the
engine that is actually running. What this task produces for the record is a
closed option, not a changed system.

**Recommendation, in one line: KEEP the live parakeet second pass, and do
not pursue Granite Speech 4.1 2B — it cannot be told the house words, which
was the only reason it was chosen.**

---

## 0. The answer to the brief's title question

**No. This model cannot be told the house words, on this serving stack.**

The brief chose Granite over better-measured models on one property: it
"takes a KEYWORD LIST in its prompt, which is the lever results 103 found
inert on the streaming model". That lever is inert here too, and this time
the mechanism is visible in the source rather than inferred from a null.

`/v1/audio/transcriptions` on this server advertises **both** `prompt` and
`hotwords` in its OpenAPI schema. Both are accepted with HTTP 200. Neither
reaches the model. `vllm/model_executor/models/granite_speech.py:866
get_generation_prompt` builds the entire user turn from a hardcoded literal:

```python
elif task_type == "transcribe":
    user_prompt = (
        f"{audio_tok}can you transcribe the speech into a written format?"
    )
```

It reads `stt_params.audio`, `.model_config`, `.task_type` and
`.to_language`, and never reads `.request_prompt` or `.hotwords`. Those
fields are real — they are declared on the shared `SpeechToTextParams` at
`vllm/config/speech_to_text.py:38` and `:47` — but across
`vllm/model_executor/models/` only six files consume `request_prompt`
(whisper, qwen3_asr, kimi_audio, qwen3_omni_moe_thinker, fireredlid,
moss_transcribe_diarize) and exactly one consumes `hotwords` (funasr).
Granite Speech is in neither list. The request is validated against a schema
that promises the feature and then discarded one layer below.

**This is results 103 B.4 happening again on a different model, a different
field and a different vendor** — "the interface EXISTS, is VALIDATED, and
DOES NOTHING" — so the arm was built to be able to show it rather than to
avoid showing it, and the measurement below is what the source predicts.

### 0.1 The keyword arm, measured

Six arms, all ten clips, every arm run twice (120 transcripts). Granite only.

| arm | what was sent | clips differing from control |
|---|---|---|
| control | nothing | — |
| `prompt` | the 12 house words, comma list | **none — byte-identical** |
| `hotwords` | the 12 house words, comma list | **none — byte-identical** |
| both | both fields | **none — byte-identical** |
| `prompt` as a sentence | "The speaker may use these words: …" | **none — byte-identical** |
| **decoy** `prompt` | 8 words that are NOT in the audio | **none — byte-identical** |

Every arm deterministic across its two runs.

**The decoy arm is the one that makes this conclusive.** A null on the
house-word arms alone is consistent with "the field works but the audio was
already unambiguous". Feeding the model `cocksa`, `tripod gate`, `Nematron`,
`Sort Former`, `Hexapent`, `Reggie`, `Brian`, `fibula` — words chosen to sit
phonetically beside the references, four of them being the exact errors the
streaming model makes — moved nothing either. The field is ignored, not
satisfied.

The house-word list used was results 103 B.4's own, plus the two the brief
adds: `Sortformer, Nemotron, Parakeet, coxa, femur, tibia, Hexapod, tripod
gait, Tier B, gist, Reachy, Ryan` (the robot's name from
`reserved_names.ROBOT_NAMES[0]`).

Raw: `bench/279/gx10-2/b5_keywords.py`,
`~/bench-archive/279/b5-keywords.json`.

---

## 1. Build verdict and versions

**It builds and serves.** Nobody had reported Granite Speech on a GB10; it
runs.

| | |
|---|---|
| model | `ibm-granite/granite-speech-4.1-2b` |
| revision | `de575db64086f84fdc79da4932d1076e965bc546` (pinned) |
| architecture | `GraniteSpeechForConditionalGeneration` |
| image | `hexapod-vllm-audio:v0.28.0`, built from `vllm/vllm-openai:v0.28.0` |
| vLLM | 0.28.0 |
| torch | 2.13.0+cu130, CUDA 13.0 |
| driver / GPU | 580.173.02, NVIDIA GB10 |
| bind | `127.0.0.1:18806` — loopback, never `0.0.0.0` |
| key | the live engines' `~/.config/hexapod/stt-api-key.yaml`, read by the non-executing parser, passed by env name only |
| served name | `granite-speech-4.1-2b`, `--max-model-len 4096`, `--gpu-memory-utilization 0.12` |

**401 was asserted before any keyed call**, and that ordering is stated
because an unauthenticated probe that answers is the part a reader should
doubt. Unkeyed `GET /v1/models` → 401; keyed → 200.

### 1.1 Two things the stock image gets wrong, both read off the box

**`--runtime nvidia` does not exist on this box.** `docker inspect` of the
live `tier-b-qwen36-a3b` container reports runtime `runc` with a GPU
DeviceRequest, so the stand-in uses `--gpus all` and matches the live
container's shape. Assuming the documented runtime name would have failed
with `unknown or invalid runtime name: nvidia`, and did.

**The stock image registers a route that cannot work.** `vllm/vllm-openai:
v0.28.0` serves `/v1/audio/transcriptions` and then refuses every file with
`400 Invalid or unsupported audio file`; the container log carries the real
cause, `Failed to load audio via soundfile: ImportError('Please install
vllm[audio] for audio support')`. The clip was verified valid first (mono,
16-bit, 16 kHz) so the 400 could not be blamed on the input.
`bench/279/gx10-2/Dockerfile.audio` adds `soundfile` and `librosa` and
nothing else, so the engine under test is still stock v0.28.0.

### 1.2 Deviation from the brief, named

**The PID watchdog at a stated floor was not run.** Step 1 asks for one; the
1 Hz record ran throughout but a record observes, it does not protect.
MemAvailable never went below **25.6 GiB** across the whole 840-sample
record, so the floor was never approached — but that is an outcome, not a
safeguard, and `bench/99/gx10-2/watchdog.py` existed and should have been
started beside the engine. Recorded here rather than quietly omitted.

---

## 2. Memory: the loader's need, before and after load

1 Hz record, `bench/279/gx10-2/mem_record.py`, 840 samples
2026-10-24T22:10:54Z → 22:24:53Z, spanning a deliberate stop and restart of
the stand-in so the load itself is inside the record.

**`nvidia-smi --query-gpu=memory.used` answers `[N/A]` on this box** — GB10
has no separate VRAM counter, the memory is unified with the host's. A
recorder written against that field would have logged a column of N/A.
`--query-compute-apps=pid,used_memory` does answer, per process, which is
also the quantity the brief asks for.

| | |
|---|---|
| weights on disk | 4.6 GB (HF cache, 0 incomplete blobs) |
| **loader's settled GPU need** | **13,087 MiB (12.8 GiB)** — 2.9× the weight size |
| **host cost (MemAvailable delta)** | **~18,063 MiB (17.6 GiB)** |
| load time | **154 s** (container start 22:11:19Z → `/v1/models` 200 at 22:13:53Z) |
| MemAvailable, stand-in down | 44,516 MiB mean |
| MemAvailable, stand-in up and settled | 26,453 MiB mean |

The load is visibly two-staged: ~4.7 GiB at 22:12:03Z (the weights), then a
step to 12.3 GiB at 22:12:43Z (KV cache and graph capture), settling at
13,087 MiB.

**The host figure is the larger one and the per-process GPU column does not
show it.** On a unified pool a second resident speech model costs ~17.6 GiB
of the same memory Tier B (39.9 GiB) and the two live STT engines
(1,483 + 1,300 MiB) allocate from. That is the number a swap decision needs,
not the 4.6 GB on disk.

---

## 3. Latency against the 250 ms deadline

`DEADLINE_MS = 250.0`, imported from
`brain/src/brain/gateway_voice/second_pass.py:46`, never re-typed.

Requests are production's exact shape: `second_pass._wav` is **imported**
and used to build the body, with the gateway's own multipart boundary,
`model` part and `utterance.wav` file part. Verified rather than assumed —
`_wav(pcm_of(clip))` reproduces each of the ten files on disk byte for byte.

### 3.1 The ten clips, interleaved, two runs pooled (n=200 per engine)

| engine | n | p50 | p90 | p95 | p99 | max | over 250 ms |
|---|---|---|---|---|---|---|---|
| **granite** | 200 | 228.2 | 285.3 | **290.1** | 445.7 | 565.4 | **63 / 200** |
| parakeet (live) | 200 | 10.6 | 13.8 | **14.6** | 15.3 | 19.6 | 0 / 200 |

Run 1 and run 2 separately: granite p50 228.2 / 228.9, p95 290.5 / 288.2.

**Granite's p95 is 290.1 ms and exceeds the 250 ms deadline on these clips,
which are the SHORTEST case.** Per step 4 that number is named here and
nothing is changed: raising `DEADLINE_MS` is a brain change, gx10-2 builds
and gx10-1 publishes, and section 5 argues it should not be raised anyway.

### 3.2 Two measurement effects worth the reader's attention

**The interleave order matters by 58 ms and the alternation is why the table
above is honest.** Granite p50 is 206.5 ms when it leads the pair and
265.1 ms when it follows parakeet. Running all of one engine and then all of
the other — or always putting the subject second — would have produced
either 206 or 265 as "the" number.

**Latency does not track audio duration.** `c01` at 3.28 s is the fastest
clip (168 ms) and `n04` at 3.52 s the slowest (288 ms). Across the ten:

| | r vs output characters | r vs audio duration |
|---|---|---|
| granite | **+0.828** | +0.543 |
| parakeet | +0.295 | **+0.855** |

That is the signature of an autoregressive decoder against a
non-autoregressive one, and it means the deadline question is not settled by
a 3-second benchmark.

### 3.3 So it was measured at Ryan's real turn lengths, not extrapolated

Clips concatenated end to end to lengthen the transcript, 5 repeats per
rung, stopping at production's own `MAX_BUFFER_S = 60.0`. Medians:

| transcript chars | audio s | **granite** | parakeet | granite vs 250 ms |
|---|---|---|---|---|
| 44 | 3.1 | 206.4 ms | 27.4 ms | under |
| 94 | 6.5 | **423.0 ms** | 32.6 ms | **OVER** |
| 187 | 13.0 | **875.7 ms** | 41.2 ms | **OVER** |
| 309 | 23.1 | **1,452.5 ms** | 59.2 ms | **OVER** |
| 441 | 32.2 | **1,757.5 ms** | 78.1 ms | **OVER** |
| 627 | 45.1 | **1,605.9 ms** | 113.7 ms | **OVER** |

Reproducibility is extreme: the five repeats at each rung land within ~3 ms
of each other.

Results 103 stage 1(a) measured Ryan's own turn-length distribution
(n=3,104): **p50 32 chars, p95 187, p99 575, max 789.** Reading the table at
those lengths — **187 characters is Ryan's p95, and Granite takes 876 ms
there, 3.5× the deadline.** At 627 characters, just past his p99, it takes
1.6 s. Parakeet at 630 characters takes 113.7 ms, against the 116 ms results
103 published at 789 characters: **the incumbent's year-old latency curve
reproduces on this harness**, which is the cross-check that lets the Granite
column be believed.

**Every figure above is a LOWER BOUND.** Production's client is the brain on
gx10-1 dialling `10.0.0.45:18804` across the LAN; this client is on gx10-2.
Both engines were measured from the same box, so the comparison between them
is clean, but neither number carries the cross-box hop the gateway pays.

---

## 4. Accuracy on the set

Thresholds were written to `bench/279/gx10-2/THRESHOLDS.md` at
**2026-10-24T22:14:39Z, before any Granite WER number existed**, and that
file discloses the one transcript that did exist (the step 1 smoke call on
`n01`) because it is the only outcome knowledge that could have biased them.

Scored with results 103's own `wer()` and `toks()`, lifted from
`bench/103/gx10-2/b4_run.py` by parsing the file and compiling only those
two function definitions — `import b4_run` would have executed it, because
it ends in a bare `asyncio.run(main())` with no `__main__` guard and would
have opened websockets to the live streaming engine as a side effect of
scoring. Number normalisation is added on top and declared as an addition
(results 103's published table normalises `seventeen` against `17` and
`toks` alone does not).

### 4.1 WER

| engine | overall | names (6) | homophones (2) | cut (2) |
|---|---|---|---|---|
| **granite** | **0.0250** | 0.0417 | 0.0000 | 0.0000 |
| parakeet, re-measured | 0.0679 | 0.1131 | 0.0000 | 0.0000 |
| parakeet, results 103 B.1 | 0.0679 | 0.1130 | 0.0000 | 0.0000 |

### 4.2 The thresholds, scored

| | condition | result |
|---|---|---|
| **C1** | re-measured parakeet within ±0.01 of 0.0679 | **PASS** — 0.0679 exactly, names 0.1131 vs 0.1130 |
| **R1** | every arm twice, transcripts identical | **PASS, with the scope corrected below** — 0 of 20 (engine, clip) pairs vary over 400 transcripts |
| **W1** | granite ≤ parakeet overall | **PASS** — 0.0250 ≤ 0.0679 |
| **W2** | granite ≤ 0.0340 (half the incumbent) | **PASS** — 0.0250 |
| **W3** | granite 0.000 on homophones and cut | **PASS** |
| **K1** | granite fixes ≥ 2 of 4 known misrecognitions | **PASS** — 2 of 4, against the incumbent's 1 |
| **K2** | ≥ 1 of the three not already known | **PASS on the letter, EMPTY in substance** — see below |

**R1's scope is narrower than I ran it believing.** `b1_latency.py`
advertised a `--seed`, and the two runs were launched with different values
for it — but the flag was dead: `rng = random.Random(a.seed)` was assigned
and never drawn from, caught by ruff F841 after the fact. The clip order
comes from the index and the engine order alternates on a counter, so both
runs executed the **identical deterministic procedure**. R1 therefore
demonstrates that these engines return the same transcript for the same
request, which is what it was written to check; it demonstrates nothing
about sensitivity to request ORDER. The flag is removed rather than wired
up, so that a reader of an archived run's argv is not misled the way I was.
The latency tables are unaffected — they pool 200 requests per engine
either way, and section 3.2's order effect was measured from the `led` field
within each run, not between them.

**C1 landing on 0.0679 exactly is the single most load-bearing number in
this document.** It says this harness, this client, this scorer and this
reconstruction of 103's number normalisation reproduce the published
baseline, so the Granite column beside it can be read as a model difference
rather than a harness difference.

### 4.3 The four known misrecognitions, one by one

| reference | streaming returns | parakeet | granite |
|---|---|---|---|
| Sortformer | `Sort former` | no — `Sort Former` | **FIXED** |
| Nemotron | `Nematron` | no — `Nematron` | no — `nematron` |
| coxa | `cocca` | **FIXED** | **FIXED** |
| tripod gait | `tripod gate` | no — `tripod gate` | no — `tripod gate` |

**K2 is the honest reading and it is unflattering.** Granite beats the
incumbent on this arm by exactly one word, `Sortformer`, and that is the
word already known to pass before the thresholds were written. `coxa` is
shared. The two that are still wrong are wrong **identically in both
models** — `nematron` and `tripod gate`, token for token, from two
independently trained systems. That convergence is itself a finding: those
two errors are properties of the words, not of the model, and no amount of
swapping the second-pass engine will fix them.

Granite's overall WER advantage is not entirely the house word, though. All
of it comes from `n01`, where parakeet makes **three** errors — `Sort`
`Former` for `Sortformer`, and `tag` for `tagged` — and Granite makes none.
The verb is a genuine new win; the proper noun is the pre-disclosed one.

### 4.4 An accuracy observation that is NOT carried into the recommendation

While lengthening the audio for section 3.3, Granite's `Sortformer` win
disappeared: at two concatenated clips and beyond it returns `sort form or`,
worse than the incumbent, while parakeet **improves** with context
(`Sort Former` → `SortFormer` → `Sortformer`, exactly right at ten clips).
That inverts section 4.3 and would be the most important result in this
document if it were sound.

**It is not sound, and a control says so.** Two explanations fit: the
decoder degrades with LENGTH, or it copes badly with a SEAM that production
never sends. The arms separate them:

| arm | audio | granite | parakeet |
|---|---|---|---|
| `n01` alone | 3.12 s | `sortformer tagged …` | `Sort Former tag …` |
| `n01` + silence to the same length | 6.48 s | `sortformer tagged …` | `Sort Former tag …` |
| `n01` + `n02` (the seam) | 6.48 s | **`sort form or tag …`** | `Sort Former tag …` |
| `n02` + `n01` | 6.48 s | — | `Ask Nimitron …` (a third rendering) |

**Length is refuted.** Padding to the identical 6.48 s with silence leaves
the transcript perfect and the latency unchanged at 207 ms. Only real
following speech breaks it. So the seam explanation stands open, the
concatenation is not a turn, and **no claim is made here that Granite
degrades on real long utterances.** The accuracy verdict in 4.1–4.3 rests on
the unmodified clips only.

The same control incidentally confirms section 3.2 from the other side:
3.4 s of added silence costs Granite nothing (207 ms), while 3.4 s of added
speech doubles it (424 ms). The cost is in the transcript, not the audio —
which is why section 3.3's latency ladder is NOT confounded by the seam: a
real 187-character turn produces a 187-character transcript either way.

---

## 5. Why the recommendation is "keep"

Granite Speech 4.1 2B is the more accurate model on this set, by a real
margin, reproducibly, and it serves on a GB10. Three things stop it anyway,
in increasing order of how hard they are to work around:

1. **It misses the deadline from 94 characters of transcript onward**, and
   Ryan's median turn is 32 characters but his p95 is 187, where Granite
   takes 876 ms against the incumbent's 41 ms. Raising `DEADLINE_MS` to
   cover that is not a tuning change: `second_pass.transcribe` fails open,
   so a 900 ms deadline means the gateway waits 900 ms on every turn before
   giving up, on the path that must keep working without it.
2. **It costs ~17.6 GiB of the unified pool** against the incumbent's
   1.3 GiB, beside a 39.9 GiB Tier B.
3. **It cannot be told the house words** — the one property it was chosen
   for. The field is accepted, validated and discarded above the model
   (section 0), so this is not a prompt-engineering problem and no setting
   on this stack reaches it.

The two house words still wrong after all of this — `Nemotron` and
`tripod gait` — are wrong identically in both engines. **The next lever is
therefore not a bigger acoustic model but a correction layer over the
transcript**, which both engines would feed and which costs no GPU memory
and no deadline. That is a suggestion for planning, not a decision taken
here.

If a model swap is still wanted, the brief names Cohere Transcribe as the
next candidate; its keyword support would need checking **against
`vllm/model_executor/models/` the way section 0 checks this one** before any
of it is stood up, because the OpenAPI schema is now known to promise the
feature regardless.

---

## 6. Close

**Stopped at close and verified gone, not assumed.** Container init PID
3912517 and engine-core PID 3913009 were recorded first, the container was
stopped by its exact name (which signals that init PID — no pattern match,
per the rule that `pkill -f` has taken this box's shell, brain and live STT
before), and both `/proc/<pid>` entries were then confirmed absent.
`nvidia-smi --query-compute-apps` afterwards lists six processes and neither
of those two. MemAvailable returned to 44.3 GiB.

The live units are untouched and were checked rather than presumed:
`stt-nemo-speech` active, `stt-second-pass` active, `tts-qwen3-vc` active,
and the `tier-b-qwen36-a3b` and `qwen3-tts-vc` containers both still "Up 2
days".

**`du` at close:**

| | |
|---|---|
| `~/bench-archive/279/` | 424 KB |
| `bench/279/gx10-2/` | 96 KB (nothing over 1 MB; the 5 MB rule is not approached) |
| HF cache, the model | 4.6 GB |
| `hexapod-vllm-audio:v0.28.0` | 30.9 GB |
| disk | 148 GB free of 917 GB (84% used), unchanged from the start of the task |

Nothing was deleted that this task did not create. The model stays in the HF
cache and the image stays built: a follow-on that wants to re-check section
0 against a newer vLLM should not have to re-download 4.6 GB, and neither is
mine to remove. **If planning accepts "keep", the 30.9 GB image and the
4.6 GB model are the obvious reclaim and that is Ryan's call, not this
task's.**

Raw, all under `bench/279/gx10-2/` with outputs in `~/bench-archive/279/`:
`serve_granite.sh`, `Dockerfile.audio`, `mem_record.py`, `b1_latency.py`,
`b2_accuracy.py`, `b3_length.py`, `b4_context_control.py`, `b5_keywords.py`,
`THRESHOLDS.md`.
