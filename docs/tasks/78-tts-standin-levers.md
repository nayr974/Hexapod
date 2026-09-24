# Task 78: the speech service's next levers, on a stand-in (gx10-2)

Box: **gx10-2**. Written 2026-09-23 by the planning session from results
72 (B.1 to B.7d) and the Part C plan. Runs in parallel with gx10-1's
work; the live speech service is not changed by this brief.

## Why a stand-in

Every lever left in the speech service needs a code change to the
service or the engine (a cache, a decoder constant, the lock), and the
live service is the robot's voice. So the arms run on a SECOND
container from the same pinned image (`faster-qwen3-tts-dgx-spark:
local-u026`, id sha256:85d459f3...), the same wrapper route
(`deploy/tts-qwen3-vc/run_server.py` with the task 72 timing lines), on
loopback only (`-p 127.0.0.1:8014:8000`), with its own voices.json copy
and its own log. It shares the GPU with the live service, Tier B and
STT, so every bench arm runs inside a window the planning session calls
and stops when it says closed; its rows carry Tier B's and the live
TTS's state from the 1 Hz record (Part D makes that record permanent
first).

## Part D first: a permanent 1 Hz record

D.1. A `systemd --user` unit on gx10-2 that samples once a second, per
process, GPU memory and utilisation (`nvidia-smi --query-compute-apps`
plus the device utilisation line), Tier B's `/metrics` running and
waiting counts, and the live TTS's lock state if its wrapper exposes
one, appending to a daily file under `~/.local/state/hexapod/1hz/`
with UTC ms stamps, rotated at 7 days, under 5 MB a day. Read after
install with `systemctl --user show`. This is the instrument every
later arm quotes; on 2026-09-23 the B.5 keep rule could only be applied
inside bench windows because the sampler ran only there.

## Part A: the per-request setup cost (~106 ms per clause)

Results 72 B.1 measured a flat 105.8 to 110.4 ms "setup before
generation" on every request at every chunk_size (the seed, the text
split, the voice-clone prompt load at `openai_server.py:377-389`), 19
percent of the first chunk at 8 and 30 percent at 4, paid on every
clause including the first of every reply.

A.1. On the stand-in, time the three steps separately per request
(the wrapper already brackets generation; add stamps around
`_seed_rng`, `_split_text_for_generation` and
`_load_voice_clone_prompt`), twelve clauses, and name which step is the
106 ms.

A.2. If it is the voice-clone prompt load: cache it per voice in the
wrapper (keyed on the voice name, the ref_audio path and its mtime, and
the voices.json sha, so a hot-reload invalidates it), never inside the
engine; measure the twelve clauses again; seed stability (three
renders, byte-identical) must hold with the cache. If it is the seed or
the split, say what it costs and whether it can move.

A.3. The gain expected is up to ~100 ms off every clause's first byte
and every reply's first audio; state it as measured, p50 and p90, on
the stand-in against the stand-in without the cache, same clauses.

A.1 RESULT (2026-09-23 22:26Z, 31c2907e): the premise was false. The three
steps total 1.1 ms p50 (`_seed_rng` 0.445, the split 0.010, the
voice-clone prompt load 0.619, because the wrapper precomputes the
embedding to `/config/speakers/ref_voice.pt` at startup), and the ~111
ms is UNACCOUNTED engine work on chunk 0: the phase-1 waveform decode
(results 72 B.7, `model.py:994`) plus the prompt construction
(`model.py:576-734`). B.1's "setup" figure was flat across chunk sizes
because it is a per-chunk cost on a chunk every size has. A.2 and A.3
are NOT built. The decomposition of the 111 ms into prompt construction
and waveform decode is folded into Part B's patch (stamps in the
stand-in's copy of `model.py`).

## Part B: the calibration lever at chunk_size 4

Results 72 B.5/B.7: at chunk_size 4 the first byte is 226 ms sooner
than at 8 but the buffer cannot build a cushion during the decoder's
phase 1 (`model.py:953` `context_frames = 25`, so seven chunks re-decode
all codes so far at ~90 ms each before the 25-frame sliding window at
~22 ms), which is why one 495 ms spike reached the ear at 4 and not at
8.

B.1. On the stand-in, as a patch file under `deploy/` applied to the
stand-in's copy of the engine module only (never the live container),
`context_frames` at 12 and at 6, chunk_size 4: first byte, per-chunk
overhead by chunk index, the cumulative buffer minimum per request, and
seed stability, on the twelve clauses; against the stand-in at 25.

B.2. The audio: B.3-style byte comparison against the 25-frame render
of the same clause, and a listening pair (25 against the best
candidate) under `~/bench-archive/78/listening/`, since the change
moves decode boundaries and may change the sound; that judgement is
Ryan's.

## Part C: the lock, measured

Results 72 Part C's plan, executed on the stand-in only: two concurrent
requests with `_model_lock` scoped per chunk (the wrapper's copy of
`_stream_chunks`, a patch file under `deploy/`), and with it removed,
under (i) Tier B idle and (ii) Tier B serving the gist (read from the
1 Hz record, never induced), on six clause pairs: each request's first
byte and cumulative buffer minimum, the audio byte-compared to its
serial render (seed stability is expected to FAIL when `_seed_rng`
interleaves; that is a result, and the fix to test is a per-request
generator seed if the engine exposes one). This is the arm that decides
whether the brain's clause lookahead can ever gain (answered: it cannot,
the lock is structural, results 78 Part C, CORRECTION 2026-09-24 04:17Z (planning session, docs sweep)); results 71 parked
it on this.

## Hazards

- The stand-in binds loopback only; its port is named in the results;
  it is stopped and removed at the close and the image is not deleted.
- The live service, its unit, its voices.json and its wrapper are not
  touched; a patch file under `deploy/` is the record of every change
  made to the stand-in's copy.
- GPU memory on the shared device: read `nvidia-smi` before starting the
  stand-in and after; if the stand-in's ~6 GiB cannot be had without
  pressure on Tier B or the live TTS, stop and say so.
- Every arm inside a called window; `voices.json` on the stand-in only.
- No `docker exec` on the live containers; the stand-in is yours.
- `bench/78/` under 5 MB; PCM under `~/bench-archive/78/`.

## Record

`docs/results/78-tts-standin-levers.md`; scripts, tables and patch
files under `bench/78/` and `deploy/`. Every number with the command,
the image id, the stand-in's port and the window it ran in. Findings
into `docs/rules/turn-latency-invariants.md` 8b in the same push. Done
means D.1 installed and read, A.1 to A.3, B.1 to B.2, C measured, the
stand-in removed; anything blocked recorded with why.
