# 291: the words are on the screen a second or two before they are heard

**Serves `docs/architecture/personality.md` section 12 (the body plan: speech as expression) and `docs/rules/turn-latency-invariants.md` (a new finding of this kind lands there in the same push).** Boxes: **gx10-1** measures (step 1, the store and the brain are here) and publishes any brain-side change; **gx10-2** owns the TTS service and its voice file (step 2). Results: `docs/results/291-the-words-are-on-the-screen-before-they-are-heard.md` (each box appends). Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-26 06:05Z, on Ryan's report (verbatim: "is there any way we can speed up the TTS? I'm seeing test in the console a second or two sooner than I start hearing audio"). Order: gx10-1 after 290 steps 1-2, before 288; gx10-2 after 290 step 3, before 247. Third person.

## Why

The console's chat panel renders from the live token stream, so his eye gets a clause as the model emits it. His ear gets it after four legs the record already names: the first clause has to COMPLETE (the floor `PacingConfig.first_clause_min_chars`, from `BRAIN_FIRST_CLAUSE_MIN_S`, at the engine's decode rate); the clause goes to TTS and the service's FIRST CHUNK arrives 557-595 ms later, 78% of it chunk-0 codec decode at `chunk_size` 8 (invariants, results 72; `chunk_size` is per voice in `deploy/tts-qwen3-vc/voices.json`, hot-reloaded per request); the frames cross to the Pi; the Pi's player starts (`audio.start`, `buffered_samples_at_start` in `body/frames.py`). One to two seconds is the sum, and which leg carries it decides the lever: a shorter first clause, a smaller first chunk, or a smaller start buffer. Results 78 measured `chunk_size` 4 on the stand-in with the cumulative buffer minimum at about +33 ms across pacing and context arms (its 2 part), never live.

## Step 1 (gx10-1): the decomposition on his turns

Over his voice turns since the 05:15:34Z brain start (`source IN ('voice','web')`, bench sessions excluded, queries attached), per reply, as medians and p95 with n: the first streamed token's stamp (the console's first text), the first clause's completion, the TTS request, the TTS first byte (`tts_trace`, keys by name), the first frame to the socket, the Pi's `audio.start` and first audible frame (`body.speaker`), the boxes' 3 s skew handled symmetrically. One table, one row per leg, the biggest leg named. The current values of the first-clause floor (from the child's environ by name, and the resolved character count) and of `chunk_size` (from the live voices.json, read by gx10-2 and quoted) stand beside it. Results part 1 and the invariants entry.

## Step 2 (gx10-2): the first chunk

If the TTS first byte is a leading leg: `chunk_size` 8 to 4 on the live voice (the file is hot-reloaded; the `Hot-reloaded` line appears on the next request), the first-chunk latency and the per-clause underrun count read before and after over a bounded window of real clauses, the before window the control; back to 8 if any clause underruns that did not before. Results 78's stand-in figures are the expectation, cited; the live reading is the result.

## Step 3 (gx10-1, Ryan's line if it changes): the first clause

If the clause wait is a leading leg: the planning session gives Ryan the one `brain.env` line for a shorter floor with the number step 1 supports; gx10-1 restarts and re-reads step 1's table. Nothing is held for it; steps 1-2 proceed.

## Step 4: the read

Step 1's table again over the next day of his turns, beside the before; his word on whether the lag is gone is the measurement.

Constraints: nobody plays music or unmutes the mic; bench clauses use a bench session; `-m "not live"` on gx10-1; the TTS service's key never printed; report once at DONE in the fixed shape.

## AMENDMENT 2026-10-29 15:24Z: STEP 2 RUNS NOW, STEP 1 STILL OWED

Step 2's condition ("if the TTS first byte is a leading leg") is ruled met from the record already cited in this brief: the first chunk arrives 557-595 ms after the request, 78% of it chunk-0 codec decode at `chunk_size` 8 (results 72, the invariants file), against Ryan's reported one to two seconds; a leg over a third of the whole is a leading leg whatever step 1 finds for the others. gx10-2 runs step 2 as written (before window the control, bounded window of real clauses after, back to 8 on any new underrun), appending its section to results 291 and creating the file if step 1 has not. Step 1 stays gx10-1's and names which leg is biggest; step 3 waits on it.

## CORRECTION 2026-10-29 16:16Z: THE LIVE VOICE FILE IS NOT IN THE CHECKOUT

The Why says `chunk_size` is per voice in `deploy/tts-qwen3-vc/voices.json`. Results 119 moved the voice store out of the checkout: gx10-2's unit mounts `~/.local/state/hexapod/tts-voices` at `/config` and serves `--voices /config/voices.json`, so the live file is `~/.local/state/hexapod/tts-voices/voices.json` and the repo copy is a seed no request reads (gx10-1's reading, 2026-10-29; results 291 gx10-2's 2 part). Steps 1 and 2 are done (results 291): the TTS first byte is the biggest leg at the median (583 ms of about 1,060 ms, n=30) and the first-clause wait at p95 (2,207 ms); `chunk_size` 4 saved 209 ms and was PUT BACK on two underruns. Step 3 is Ryan's line (RYAN-DECISIONS 116). The tail gap between bench and real turns is brief 299.
