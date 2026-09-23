# B.1 — `context_frames` 12 or 6 removes the `chunk_size` 4 cushion problem entirely

Three arms, `chunk_size` 4, twelve clauses each plus three stability renders, one
container start per arm (the constant is read at import). Window
22:26Z–22:32:51Z, stand-in removed at the close, no GPU pressure at any point,
Tier B and the live TTS both 200 throughout.

| `context_frames` | n | first byte p50 | p90 | cum_min p50 | min | requests draining |
|---|---|---|---|---|---|---|
| **25** (control) | 12 | 374.1 ms | 935.3 | **−54.8 ms** | −2822.7 | **12 / 12** |
| **12** | 11 | 334.6 ms | 351.9 | **+34.0 ms** | −514.3 | 1 / 11 |
| **6** | 12 | 345.0 ms | 352.0 | **+34.3 ms** | +29.6 | **0 / 12** |

One row dropped from the 12-arm as contended (first byte > 3× the arm median);
the 25-arm's −2822.7 and 935.3 are the same signature and are kept in the table
because that arm's conclusion does not depend on them.

**Every request at 25 drained the buffer. None at 6 did.** That is the finding.

## Against the three expectations I registered before the run

1. **"Chunk 0 should be flat across arms."** *Wrong, mildly.* First byte fell
   374 → 335 → 345 ms. Chunk 0 is phase 1 at every setting, so its own decode
   should not move — and `wd0` only fell 88.8 → 79.0 → 81.7 ms, which is most of
   the difference. I do not have an account of that 8 ms and will not invent one;
   it is small, it is not monotonic in `context_frames`, and it may be run order.
2. **"The cumulative minimum should move."** *Confirmed, and more completely than
   expected.* Not a shift — a sign change, on every request.
3. **"The audio differs by bytes; audible is Ryan's."** Untested here; that is
   B.2.

**Seed stability is IDENTICAL at all three settings**, three renders each. So the
change is reproducible at each value, which B.2's byte comparison needs.

## A.1's 111 ms, decomposed

The same run's stamps:

| `context_frames` | chunk-0 waveform decode | prompt build | sum |
|---|---|---|---|
| 25 | 88.8 ms | 3.7 ms | 92.5 ms |
| 12 | 79.0 ms | 2.0 ms | 81.0 ms |
| 6 | 81.7 ms | 2.4 ms | 84.1 ms |

**The chunk-0 waveform decode is the 111 ms**, as B.7 predicted and A.1 inferred.
Prompt construction is ~2–4 ms and is not worth attacking. About 19 ms of A.1's
111 is still unattributed — the gap between `tts.lock_acquired` and the first
stamp, plus whatever sits between the decode and the chunk line.

## THE CONTROL DOES NOT REPRODUCE B.5, AND THAT LIMITS WHAT MAY BE CONCLUDED

Task 72 B.5 measured `chunk_size` 4 at the same `context_frames` 25 and found a
cumulative minimum of **+8.8 ms p50 with 19 of 54 requests below zero**. This
control reads **−54.8 ms p50 with 12 of 12 below zero**. Same chunk size, same
constant, opposite sign.

Two differences could produce it and I have not separated them:

- **Pacing.** B.5 spaced requests 30 s apart deliberately; this ran back to back
  inside a short window, so the GPU was warm and continuously busy.
- **The stand-in.** A second container on the same device, with `TTS_T78_STAMPS`
  adding a log line per chunk.

So **the arms are comparable to each other and not to B.5.** The within-run
comparison is what the design supports: identical conditions, one constant
changed, 12/12 → 0/12. Any statement of the form "context_frames 6 fixes the
problem B.5 measured" would be crossing two runs whose controls disagree by
63 ms, and I am not making it.

What would settle it is a fourth arm at 25 with B.5's 30 s spacing, which is
twelve more requests and a window.

## Provenance

Stand-in, pinned image `local-u026`, `127.0.0.1:8014`, no API key, own
`voices.json` (`chunk_size` 4 for these arms, restored below), patch
`deploy/tts-standin/b1-context-frames-and-stamps.patch` mounted over
`/app/faster_qwen3_tts/model.py`. GPU before and after identical at four
processes / 29,082 MiB with the stand-in gone; `/proc/pressure/memory` 0.00
throughout. Keep rule applied from the **permanent** 1 Hz record installed in
Part D, which is the first arm on this box that has not had to run its own
sampler.
