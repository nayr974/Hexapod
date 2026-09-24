# Task 74: the text stall between clauses of one reply (gx10-1)

> CORRECTION 2026-09-24 04:17Z (planning session, docs sweep): the title names a hypothesis that its own Part A
> refuted (results 74 Part A): the 42 pairs were websocket back-pressure,
> not late text, and Ryan's mid-sentence gaps were the engine's ~480 ms
> head silence at ceiling cuts. The 70-char ceiling named below was raised
> to 120 on his word on 2026-09-23. Kept as the record of the brief as
> written.

Box: **gx10-1**. Written 2026-09-23 by the planning session from gx10-1's
whole-population margin read (task 71 addendum, 10:1xZ) and results 72.
Runs AFTER task 73's restart, D.4 and the B.3 regression suite; nothing
here goes to Ryan's session, and nothing here changes code until Part C
says what to change.

## What is known

- Over the 200 newest `audio_end` traces on `reachy` (533 consecutive
  in-reply clause pairs), the margin of audio the Pi holds when the next
  clause's first byte arrives, measured directly from the brain's own
  stamps (`audio_seconds_N + pause_s_N - (t_first_chunk_{N+1} -
  t_first_chunk_N)`), splits by cause into two populations:
  - BOUNDARY pairs (the next clause's request went out inside the
    previous clause's audio): n = 491, min +0.08 s, p50 +0.93 s, at or
    below zero **0 of 491**, on both the lookahead-on (n 33) and serial
    (n 458) paths. The speech service's first-byte cost (0.573 s p50 on
    this box, 0.586 on gx10-2's clock) has never emptied the buffer.
  - TEXT STALL pairs (the next clause's `t_request` delta exceeds the
    previous clause's audio: the text was late, the service was not
    asked): n = 42 in 32 runs, p50 -0.78 s, min -8.06 s, **32 of 42
    negative**. Every audible mid-reply gap in the population is one of
    these.
- The worst three stalls: 10.65 s (`r52105cabc5fc`, 07:17:09Z; two tool
  calls costing 3.106 s, the continuation 1,041 uncached against a 27,200
  seal, so neither tools nor a re-prefill explains it), 8.75 s (two
  calls), 8.58 s (ZERO calls, zero iterations). Of the 32 stall runs only
  11 made any tool call. Tools are a contributor, not the necessary
  cause.
- What remains is the model's own time to the next clause: either the
  engine was busy with something else in the gap (an ambient prefill,
  the describe's 800 to 1,600-token step of task 53, which the priority
  policy and the onset hold and abort of task 57 D were meant to keep
  out of Ryan's replies), or the model itself paused (a long silent
  span, a think block, a long clause) with the engine idle on that
  request. The engine's own per-step log lines decide between them; the
  ledger cannot.
- Baselines: decode 25.5 tok/s, TTFT 237.9 ms + 0.4715 ms per uncached
  token (results 69). A 60-character clause is about 15 tokens, under a
  second of decode.

## REOPENED 2026-09-23 16:06Z: the population is not what the name says

gx10-1's own refutation of its cause rule (task 74 first read on Ryan's
four cases): on the serial path clause N+1's `t_request` IS clause N's
`t_end` to within 0.4 ms (`session.py:2894` `_run_queue` -> `:2911`
`_speak`, which returns only after `_send_frames(pcm)` and the pause),
so "the next request went out late" means "the previous clause's frames
took long to hand to the socket" and says nothing about text. In all
seven gaps of Ryan's two replies the model had finished the ENTIRE
reply 14 to 51 s earlier, completion tokens in every gap 0, the engine
Running 0 / Waiting 0, no ambient consumer in any window (the 120.6 s
warm bracketed the 15:17 gap without entering it). The mechanism is the
gateway blocked in `await websocket.send_bytes()` on a bounded
downstream buffer: the block is a strict function of buffer lead (never
below 5 s of lead, 45.8 % of chunks at 8 to 9 s, a hard ceiling of
8.60 s over 200 replies and 9,559 chunks, about 413 KB of 24 kHz PCM),
13 of 200 replies ever blocked, long replies only. The tell on the row
is `produce_ms` exceeding `audio_seconds`. So the 42 "text stall" pairs
are BACK-PRESSURE pairs, and the 491 boundary pairs measure the
production pipeline, not what the listener hears once the gateway is
ahead of real time. Results 71 and invariant 8b carry dated
corrections. Parts A to C below stand as the record of the brief as
first written; the work is now:

R.1. The Pi's own `ws-speak` rows for `r654237e77b1a` and
`rdc5383699a89`: receive-buffer depth, player underruns, dropped speaker
frames, `behind_ms`. No underrun while 6 to 8 s of audio was in flight
means the back-pressure gaps were inaudible; an underrun means
something downstream discards audio, which outranks everything else.

R.2. The ceiling cut. Stall rate by the preceding clause's terminal
mark over 553 pairs: sentence end 8.4 %, clause mark 9.5 %,
mid-sentence 4.6 %, so stalls do not explain "mid-sentence"; but the
15:17 reply has two boundaries with no punctuation (145, 150 chars) and
the 15:44 reply four (64, 193, 151, 173), the cutter's character
ceiling. A ceiling cut sounds mid-sentence because it is, and every
boundary carries the engine's fixed per-clause audio (~0.965 s
intercept, gx10-2 measuring it as leading and trailing silence from
stored PCM, results 72 B.7) plus our pause. Count Ryan's boundaries by
cutter rule since the restart, with the inserted non-speech at each
class as sent (pause_ms) and as padded (B.7's numbers).

R.3. The plan, no change made: if a ceiling cut carries about a second
of engine silence, trim the engine's leading and trailing silence in
the gateway before the frames go out (brain-side; `pause_ms` stays the
only silence we insert), then raise or remove the character ceiling
once long clauses are cheap; measured by R.2's table re-read after.
The two trace files carrying clause text stay in the scratchpad and
never under `bench/`.

## Goal

For every stall pair, say which of the two it was, with the engine's
own lines as the witness, and name the mechanism with a count; then
write the fix as a plan for the planning session, not as a change.

## Hazards

- Reads only, on this box: the ledger, `brain.log`, and the engine
  container's log read the way the gate reads it (never `docker exec`;
  the log via `docker logs` or the file the unit writes). No request to
  the engine, no restart, nothing to the Pi.
- The population is defined by the cause rule above and never cleaned
  by value; a pair that does not fit either class is reported as a third
  class with its rows.
- Ryan's text is quoted only as far as the finding needs (clause
  lengths, not content).
- The scratchpad's `du` read at the close.

## Part A: the stall table

A.1. For each of the 42 stall pairs (ids from the margin read, published
under `bench/71/gx10-1/` or `bench/74/`): run_id, the two clause
indices, the previous clause's audio seconds, the stall (the next
clause's `t_request` delta minus the previous clause's audio), the
completion tokens the model produced between the two clauses and the
wall they took (tok/s during the stall against 25.5), the request index
inside the run (was the next clause the first clause of a continuation
request, and if so that request's TTFT, prompt and cached tokens), tool
calls between the clauses and their ms, thinking on or off, and whether
the clause text itself was long (characters).

A.2. From the engine's log for each stall window (the previous clause's
`t_first_chunk` to the next clause's `t_request`): the requests the
engine had in flight or admitted in the window (their ids, arrival,
prefill size, priority, and whether one was the voice request itself),
the scheduler's queue depth, and any preemption or abort line. The
`_count` deltas over the window as the summary. If the engine's log does
not carry per-request admission at INFO, say so and name what it does
carry.

A.3. The classification, one row per pair: ENGINE-BUSY (an ambient
request prefilled or decoded in the window while the voice request
waited), MODEL-PAUSE (the voice request was the only work and its
tokens came slowly or not at all), TOOL (the gap is the tool's ms plus
a normal continuation), TTS-STARVED (added 2026-09-23 11:16Z from results
72 B.5: on gx10-2 a Tier B request on the same GPU drained the speech
buffer by up to -2.9 s at chunk_size 4 and -1.7 s at 8, two orders of
magnitude past anything the chunk size does, and Tier B's live load is
the brain's own ambient traffic; decided by gx10-2's TTS timing lines
for the window, lock wait and chunk cadence, and by which consumer of
ours had a Tier B request in flight, from the brain's ledger; note this
class shows in the brain's stamps as a slow first byte or slow chunks,
not as a late t_request, so it is a check on the BOUNDARY population
too, not only the stall one), THIRD (does not fit; rows attached). Counts with
the query. The 8.58 s zero-call stall and the 10.65 s one are walked
through in full in the results as the two worked examples.

## Part B: what the guards did

B.1. For every ENGINE-BUSY pair: did the onset hold or the abort of
task 57 D fire (the ledger's rows for the ambient request: aborted,
held, or completed), and if not, why by the code (the guard's
condition against the state at that moment: the voice run was already
STREAMING, so no onset; the ambient request was admitted before the
clause boundary; the priority scheduler preempts only at step
boundaries; whatever it is, with file:line).

B.2. For every MODEL-PAUSE pair: what the model emitted in the gap (a
think block with thinking off, as seen in task 73 arm 1's third
failure; a long run of tokens the cutter did not cut; nothing). The
cutter's rule that held the text (sentence mark, clause mark, 70-char
ceiling) and the token count at which it released.

## Part C: the plan (no change made)

C.1. Per mechanism with a count above zero: the smallest change that
removes it, where it lives (file:line), what it could break, and how it
would be measured (the stall population re-read after it, same cause
rule). If the mechanism is ENGINE-BUSY, the options are the ones task
53 named (abort the ambient prefill on a clause boundary as on an
onset; hold ambient work while a voice run is streaming; smaller
describe clips) and the plan says which the data supports. If it is
MODEL-PAUSE, the plan names whether it is a cutter matter or a model
matter, and stops.

## Record

Results in `docs/results/74-text-stall.md`; the stall table, the engine
log excerpts (request ids and stamps, never Ryan's text), and the
queries under `bench/74/`. Every count with its query. The finding goes
into `docs/rules/turn-latency-invariants.md` in the same push as a new
invariant: the text stall's definition, its check (the cause rule over
the margin read), and its mechanism once Part A has it.

## Done means

A.1 to A.3 tables with the two worked examples; B.1 and B.2 for every
row in their class; C.1 written and not started. Anything blocked is
recorded with why, and the brief stops there.
