# 267: is an assistant turn's stamp the start or the end of its speech

**Serves `docs/architecture/personality.md` section 3** (the reply window is
measured from the END of the robot's speech; row 3.2); gx10-1 moves row 3.2 if
the finding changes what the record says. Box: gx10-1 (the store, read-only,
and the writer's source). Results:
`docs/results/267-is-a-turn-s-stamp-the-start-or-the-end-of-speech.md`.
A read brief: no restart, no knob, no turn to the robot's live session;
docs-only, no receipt.

## Why

Results 266 (gx10-1, 2026-10-24): the 19 overheard turns between 20:06Z and
20:37Z on 2026-10-23, Ryan's complaint, all follow one assistant row; the first
gap is 36.59 s from that row's `ts`, and the row's `spoken_ms` is 7,610 ms. If
`ts` is the START of speech the gap from speech end is about 28.98 s, inside
the new 30 s window; if the end, 36.59 s, outside it. Opposite answers about
whether 260 would have caught his complaint, and the store holds the answer.

## Steps

1. The writer: follow the call that writes an assistant row of `turns` to the
   line that stamps `ts`, and the line that writes `spoken_ms`; say which event
   each marks (request sent, first token, first audio, speech drained) with
   `file:line` in tree c3bfebc4 and the blob hash. Read `VoiceSession` for the
   stamp 260's hook uses (`_note_speaking(False, DRAINED)`) and say whether the
   store carries THAT stamp anywhere (a `tts_trace` field, a speaking row); if
   it does, that is the instrument and `ts + spoken_ms` is not.
2. Cross-check on data: for ten recent assistant turns with `tts_trace` rows,
   compare `ts`, `ts + spoken_ms` and the trace's own first-audio and last-chunk
   stamps; print the three differences per turn as a table; the sign and
   spread settle what `ts` is.
3. Recompute the 19 gaps of results 266 from speech END by the instrument step
   1 names, as a list of seconds; state how many fall under 30 s. No
   attribution: whose turns they were is Ryan's word (decision 108 asks him).
4. Results: the writer lines, the table, the recomputed gaps, and one sentence
   saying whether 260's window, applied to that afternoon, would have kept the
   conversation open through the first of them.

Constraints: every query `SELECT`; `-m "not live"` in any test command; counts
and gaps by default (decision 107); no docker, no Pi, no other box; report once
at DONE in the fixed shape.
