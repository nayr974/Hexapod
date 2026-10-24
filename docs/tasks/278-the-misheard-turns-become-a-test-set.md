# 278: the misheard turns become a test set

**WITHDRAWN 2026-10-24 19:44Z on Ryan's word, his own session:** "I don't think I want to keep the audio and manually score it, cancel that brief". Nothing in this brief is built. The transcriber question continues as the research of larger second-pass models (planning session's agent, 2026-10-24) and whatever brief follows it.

**Serves `docs/architecture/personality.md` section 2** (2.5 Hearing; row 2.5
moves with the landing, gx10-2 moves it). Box: gx10-2 (`brain/gateway_voice`,
`brain/console`, worktree; publish by gx10-1's gated restart). Results:
`docs/results/278-the-misheard-turns-become-a-test-set.md`. Receipt by the
classifier, mode as it falls, the reason line quoted in results. After 277,
ahead of 269: Ryan's ask.

## Ryan's words (2026-10-24, his own session)

"what improvements can we make to the transcriber? It still mishears things
frequently and I'm not satisfied with it"

## Why an instrument first

Results 103 tested every setting the speech box offers against a FALLBACK set
because Ryan's flagged transcripts "had not arrived": vocabulary biasing is
inert at any boost, no f16 model exists, right context makes his symptom
worse, and the Parakeet second pass (live since 2026-09-26, results 108) buys
about one word in ten utterances. Its closing line: no lever should be
promised "until Part A says which shape his errors actually are". Nothing in
the gateway keeps the audio of a turn (`gateway_voice/ingest.py` counts bytes
and relays frames), so a mishearing today leaves two strings and no sound,
and no candidate model can be scored on what he actually said. Decision 107:
his audio and words may be kept.

## Steps

1. **Keep the sound.** The gateway keeps each committed utterance's PCM16 16 kHz
   mono (the bytes it relayed, no transcoding) in a bounded on-disk ring under
   `~/.local/share/hexapod/utterances/` on gx10-1 (the brain's box; a size
   bound in the env, allowlist form, the oldest dropped first; the file named
   by `run_id`), with a sidecar JSON: streaming text, second-pass text,
   `stt_source`, the turn's `ts`, the model versions the STT units report. No
   path on the turn's critical path waits on the write.
2. **One click to flag it.** On the console's chat panel each of his turns
   gets a "misheard" control that posts the run id and, optionally, what he
   actually said (a text box). The route writes a `turn_misheard` ledger row
   (key declared in `row_keys`), copies that utterance's PCM and sidecar into
   `~/.local/share/hexapod/misheard/<run_id>/` so the ring cannot evict it,
   and shows the count of flagged turns on the panel. Through the existing
   `_robot_action` shape (`console/api.py`, name the site) with
   `CONSOLE_TOKEN` as every console write.
3. **A scorer on the set.** `tools/stt_score.py` takes the misheard directory,
   runs each clip through a named transcription endpoint (the live streaming
   unit, the second pass, or a candidate on a stand-in port), and prints WER
   against his correction where he typed one, plus the two live strings for
   the rest; `DRY_RUN=1` prints argv. It is the bench for every candidate that
   follows (a larger second-pass model, a context-aware correction by the
   decision engine, a brain-side min-silence change); none is chosen here.
4. Tests: the ring's bound and eviction with `tmp_path`; the flag route with
   the field missing and wrong (400); the copy's sha equal to the ring's;
   the scorer on two synthetic clips with a stub endpoint.
5. Results: the row and directory shapes, the suite count, row 2.5 moved, and
   the sentence that the first lever brief waits on his first ten flags.

Constraints: the audio directory is never committed; worktree guards; no live
STT unit touched; `-m "not live"`; counts by default; report once at DONE in
the fixed shape.
