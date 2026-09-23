# A.1 — the ~106 ms is NOT the setup calls, and A.2's cache would gain nothing

**Do not build A.2 as specified.** The three steps the brief named total
**1.1 ms p50**, not 106 ms. The voice-clone prompt load — the one A.2 proposed to
cache — is **0.619 ms p50**. Caching it would save about half a millisecond off a
600 ms first byte.

Twelve clauses (`bench/72/clauses.txt`, the same set B.1 used, so the comparison
is like for like), stand-in on 127.0.0.1:8014, back to back,
22:23:01Z–22:23:35Z.

| step | p50 | min | max |
|---|---|---|---|
| `_seed_rng` | 0.445 ms | 0.411 | 1.702 |
| `_split_text_for_generation` | 0.010 ms | 0.008 | 0.086 |
| `_load_voice_clone_prompt` | 0.619 ms | 0.324 | 1.858 |
| **all three** | **1.132 ms** | 0.769 | 3.646 |
| **unaccounted** | **111.165 ms** | 95.1 | 139.8 |

The prompt load is cheap because the speaker embedding is already precomputed to
`/config/speakers/ref_voice.pt` (the wrapper's `_precompute_all_embeddings` does
it at startup), so `_load_voice_clone_prompt` is a load, not a computation — and
there is no cold-start spike: request 1 cost 1.858 ms against a 0.619 ms median,
which is jitter, not a first-call penalty.

## Where the time actually goes

| | p50 |
|---|---|
| the three setup calls | 1.1 ms |
| prefill | 35.6 ms |
| chunk-0 codec-token decode (`decode_ms`) | 450.6 ms |
| **unaccounted** | **111.2 ms** |
| first chunk, total | 599.4 ms |

## What the 111 ms almost certainly is

Results 72 B.7 established that `decode_ms` times **codec-token generation only**
(`streaming.py:104-173`), and that the **waveform decode runs in the consumer**
(`model.py:994` phase 1) *outside* it — measured at **~90 ms per chunk during
phase 1**, collapsing to ~22 ms once the 25-frame sliding window takes over.

Chunk 0 is always in phase 1. So its waveform decode — ~90 ms — sits inside this
111 ms window, along with the talker input/ICL prompt construction
(`model.py:576-734`) that precedes generation. **The "setup before generation"
that B.1 measured was never setup; it is mostly the chunk-0 waveform decode,
which B.7 had already found and which I did not connect to B.1's figure until
these stamps separated them.**

That also explains why B.1 saw it flat at 105.8–110.4 ms across every
`chunk_size`: the phase-1 waveform decode cost is per *chunk*, and chunk 0 exists
at every chunk size.

## What this means for the brief

- **A.2 as written should not be built.** Its premise ("if it is the voice-clone
  prompt load") is false; the gain would be ~0.6 ms, not ~100 ms.
- The 111 ms is **not** separately addressable by a wrapper cache. It is engine
  work: prompt construction plus the first waveform decode.
- The lever that does touch it is **Part B's `context_frames`** — the same
  constant that governs how long phase 1 lasts. Lowering it does not shorten
  chunk 0's decode (chunk 0 is phase 1 regardless), but it shortens how many
  *subsequent* chunks pay ~90 ms instead of ~22 ms, which is the cushion finding
  from B.7. So Part B remains worth running and Part A does not.
- I have **not** decomposed the 111 ms into prompt-construction versus waveform
  decode. Doing so needs stamps inside `model.py` on the stand-in's copy, which
  is a Part B-shaped patch, not a wrapper change. Say if you want it.

## Provenance

Stand-in: same pinned image `faster-qwen3-tts-dgx-spark:local-u026`, own config
dir `deploy/tts-standin/`, own `voices.json` (chunk_size 8, seed 1234), bound
`127.0.0.1:8014` only. **No API key**: the stand-in is a loopback-only bench
service and `run_server.py` treats an unset `TTS_API_KEY` as no check, so no
credential was placed in a container argv. Wrapper change recorded as
`deploy/tts-standin/a1-setup-timing.patch` (33 added, 3 removed) against the live
wrapper; call sites and call counts unchanged, so the timing does not itself move
the thing it measures.

GPU, from the 1 Hz record and `nvidia-smi`: before 29,082 MiB across four
processes; the stand-in took **5,605 MiB** (total 34,687); memory pressure stayed
`0.00` and Tier B and the live TTS both answered 200 throughout. Stopped and
removed at 22:24:00Z; image not deleted.
