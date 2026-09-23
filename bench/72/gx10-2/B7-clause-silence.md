# B.7 — every clause begins with ~480 ms of generated silence

**Yes, the engine pads. It is a HEAD, not a tail, it is ~480 ms, and it is the
same at every `chunk_size`.** A clause boundary therefore carries about **630 ms**
of engine-produced silence even when the pipeline is perfect — 150 ms trailing
plus 480 ms leading — before any service idle or first-chunk latency is added.

If the cutter cuts at its character ceiling and lands mid-sentence, the listener
hears that 480 ms mid-sentence. That is the right order of magnitude for Ryan's
"mid-sentence, about 500 ms".

Read-only, from files already held. No request sent to the service. Nothing of
Ryan's is in these files — the clauses are the bench set from `bench/72/clauses.txt`.

## Method

10 ms frames, RMS in dBFS, 24 kHz mono (`openai_server.py:74`, `SAMPLE_RATE = 24000`).
Thresholds **−50 dBFS** and **−40 dBFS**, both reported.

The three-clause files contain silence I inserted myself when splicing. That is
separable because mine is **exact zeros** and the engine's is not, so the two are
reported apart rather than mixed.

## Single-clause files — one 66-character clause, three chunk sizes

| file | dur | chars | lead −50 | trail −50 | internal −50 | lead −40 | trail −40 | internal −40 |
|---|---|---|---|---|---|---|---|---|
| chunk4-single.wav | 3.52 s | 66 | **480 ms** | 150 | 520 | **480 ms** | 160 | 830 |
| chunk6-single.wav | 3.52 s | 66 | **480 ms** | 150 | 520 | **480 ms** | 160 | 830 |
| chunk8-single.wav | 3.52 s | 66 | **480 ms** | 150 | 520 | **480 ms** | 160 | 830 |

Identical at −50 and −40 means the head is true silence, not quiet audio. The
three files are *not* byte-identical to each other (different `chunk_size`
changes the decode boundaries, so their sha256 differ) yet the silence structure
is the same to the frame — which is what a generation-side constant looks like.

The three-clause files agree: the first near-silent run is **490 ms** in all
three, and my inserted gaps show up separately as exact-zero runs of 360/350,
460/460 and 580/580 ms, matching the p50 gaps I spliced.

## It is generated, not a leaked reference tail

The obvious suspect was `model.py:1007`:

```python
ref_audio_cut = int(ref_len / max(total_len, 1) * len(audio))
gen_audio = audio[ref_audio_cut:]
```

That cut is **proportional**, not exact, so an under-cut would leave the tail of
the reference audio at the head of every clause. **Ruled out by measurement:**
`deploy/tts-qwen3-vc/voice.wav` has only **20 ms** of trailing silence below
−50 dBFS. There is no 480 ms of silence at the end of the reference to leak.

The head is also very deep — −91 to −102 dBFS over its first frames, with
**9,938 of 14,400 samples exactly zero** in the first 600 ms. The engine is
emitting silent codec frames before speech onset: 480 ms at 12.5 frames/s is
**6 codec frames**.

## No fixed frame count in `faster_qwen3_tts` accounts for it

Searched `model.py` (55,829 B, read via `docker create`/`cp`, removed after) for
a stop margin, decoder flush or warm-up window that would prepend frames. What is
there and what it is:

- `:176-184` `_warmup` — CUDA-graph capture, once per process, not per request
  and not audio.
- `:706-732` `pad_sequence` / `pad_embedding_vector` — batch padding of input
  embeddings, not output frames.
- `:669` `[codec_pad_id] * (text_len + 1)` — input embedding construction in the
  `non_streaming_mode` branch, again an input, not emitted audio.
- `:1007` the proportional reference cut — ruled out above.

`generate_icl_prompt` is not in this package; it is a method on the underlying
transformers model inside the image, so the prompt construction that precedes
generation was not read here.

**So: the constant is real and measured, and I could not attribute it to a line.**
The most likely account is that the talker simply generates silent frames before
speech onset, which is a property of the model rather than of this wrapper. I
would rather say that than name a line I have not verified.

## The limit that matters for reading this

**All the stored PCM is 64–66 characters.** B.5 and B.1 kept no per-request audio
(`want_pcm` was set only for the stability and listening sets), so the only
clauses on disk are `chunk{4,6,8}-single.wav` at 66 chars and the three-clause
files at 65, 65 and 64.

**That range cannot test proportionality.** A head that is constant and a head
that scales with length are indistinguishable across 64–66 characters. What this
file establishes is that the head is ~480 ms *for clauses of this length* and is
independent of `chunk_size`. Whether it is constant across 16- and 173-character
clauses is not answerable from what is stored, and would need a short run at
several lengths.

Against gx10-1's fit — `audio_seconds = 0.961 + 0.0573 × chars` over 1,091 live
clauses — my 630 ms of boundary silence is the same order as their 0.961 s
intercept but not equal to it. Their intercept is fitted across varied live
content and whatever else their pipeline contributes; mine is measured on one
clause. The two are consistent in sign and scale, and should not be equated.
