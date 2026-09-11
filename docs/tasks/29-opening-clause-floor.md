# Task 29: the opening clause's floor, where the opening is actually cut

For `gx10-1` (the brain's box; code in `brain/turn/`, `gateway_voice/`,
the harness under `bench/10/`, and the store), after task 28 is closed
and pushed. Nothing here touches the engines on either box; the brain
is restarted by its unit for the live check and left running.

## Why

Task 28 (results 28, Part G) found the robot's one audible underrun
class: a reply that opens with a clause shorter than the next clause's
decode plus one synthesis leaves the speaker dry for exactly that wait.
Over 74 clean traces, 48 % of openers under 20 characters had a dry
gap against 3 % of longer ones, and the elicited replays reproduced it
6 of 6 times. The fix shipped in fd29951, a character floor on the
session cutter behind `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS`, is inert
for the clause it exists to lengthen: under `first_clause_hold` the
opening clause is cut by `brain/turn/pacing.py`'s `cut_at_first_clause`,
which builds a bare `ClauseCutter()` at floor 0, at three `engine.py`
call sites (1333, 1438, 1525 at f252afe); the session cutter only
governs the clauses after it. With the knob at 20, the opener came back
at 7 characters in three of three runs. The floor was therefore never
tested on the opening clause; every positive statement about it in
results 28 is observational or about its cost (first audio 562 to 595
ms across five arms regardless of floor).

The night's lesson, stated as the rule this task is held to: a knob is
verified when a live trace shows it decided the thing at every site
that can decide it, not when it reaches one site and a config object
agrees. Four knobs were inert further down in one night (results 28).

A fixed character count is also a race: run 1 of `elicit-min20` waited
1,594 ms on Tier A's continuation against the 1,540 ms that 20
characters buys at the worst measured playback rate, and the
continuation's tail lengthens with every sample. The floor is expressed
as time.

## Part A: the floor in the turn engine

1. `PacingConfig` gains `first_clause_min_s` (env
   `BRAIN_FIRST_CLAUSE_MIN_S`, default 0.0, the byte-identical path),
   converted to characters with the existing `chars_per_s`
   (`BRAIN_PACING_CHARS_PER_S`, default 15.0; set it from the measured
   rate, results 28 has 13 to 17 chars/s, and record which). One
   property, `first_clause_min_chars`, is the only place the arithmetic
   lives.
2. `cut_at_first_clause(text, first_min_chars=0)` passes the floor to
   `ClauseCutter(first_min_chars=...)._first_boundary`; fd29951's rule
   applies unchanged (a sentence mark under the floor is not a
   boundary; a short whole reply still ends at end of stream; the
   forced cut still fires at the ceiling). All three `engine.py` call
   sites pass `self.pacing.first_clause_min_chars`; a test asserts
   there is no fourth by scanning the package source for a bare call.
3. The interaction with `burst_tokens` and `hold_max_s`: with the abort
   on, request 1's ceiling is `burst_tokens` (40); a 2 s floor at 15
   chars/s is 30 characters, about 8 tokens, well inside it. Say in
   the results what the floor does when the ceiling arrives first (the
   existing fallback, unchanged) and what `hold_max_s` does when the
   first clause is longer (nothing new: the hold starts when the
   clause is sent).
4. The session-side knob from fd29951 stays as it is, documented as the
   floor for sockets that cut their own opening (drive-mode sockets,
   and any mode other than `first_clause_hold`); one line in the
   results says which knob governs which path, and `brain.env` sets
   only the turn engine's.
   (Corrected 2026-09-11 17:38Z from the live check: the session cutter
   re-cuts the engine's head on the `first_clause_hold` path too, so
   with only the engine's floor set the engine produced a 51-character
   head and the speaker still got "Ryan." as clause 0 and a 351 ms dry
   gap. Two knobs that must agree by hand is the trap; the fix is one
   source: the session cutter's first-cut floor derived from
   `first_clause_min_chars`, or the engine's head treated as one clause
   the session does not re-cut. The AST scan extends to any floor read
   from anywhere but the property.)
5. Tests: the existing `test_decode_pacing.py` cases at floor 0
   unchanged; a `first_clause_hold` end-to-end test with a fake tier
   streaming `"Ryan. I think the answer is in the garden, near the
   shed."` at a 20-character floor, asserting the opening clause sent
   to the gateway is `"Ryan. I think the answer is in the garden,"`
   and the abort fires there, not at `"Ryan."`; the same text at floor
   0 asserting `"Ryan."`. `make test` and `make lint` clean.
6. The continuation's first-token time is measured, not derived: the
   engine records the continuation request's send time in the run's
   `decode_pacing` row beside its first-delta time, so results 28's
   "about 607 ms, derived" becomes a column. No other logging change.

7. Before the floor is sized: three of the eight ambient turns after
   the 06:35Z restart reported `first_clause_chars` of 0 (results 28
   G, unchased). Say what a zero is (no boundary before the forced
   cut, a reply with no speech, a tool-only turn, or another shape),
   how often it occurs over a day, and whether the floor applies to it.

## Part B: the live check, then the value

1. The brain restarted by its unit with `BRAIN_FIRST_CLAUSE_MIN_S=2.0`
   and the session knob unset. Task 28 Part G's `elicit` replay (the
   prompt that draws a "Ryan." opener), three runs, the same table as
   results 28 G: opener characters, first audio, dry gaps, largest
   gap, Tier A wait. Acceptance for the mechanism: three of three
   openers at or over the floor's character count, zero gaps before
   clause 1. If an opener comes back short, the knob has not reached
   the cut and the task stops there with the trace.
   (Acceptance replaced 2026-09-11 18:40Z, after a character bar and
   then an audio bar were both shown to pass a failing arm: the bar is
   the margin, clause 0's audio against the time to clause 1's first
   byte, `slack` ≤ 0 on three of three reported with its value; and,
   for the tag defect that audio cannot see, the stripped character
   count at or above the floor with the raw count beside it in the
   same `decode_pacing` row. Audio is reported, not judged. The floor
   counts spoken characters after `parse_tags`, and converts by an
   affine fit of audio on spoken characters with clause 0 as its own
   population, coefficients carried as config defaults naming results
   29.)
2. First-audio cost at n=3 against results 28's 576 ms p50 (the
   expectation: the floor adds the decode of the extra tokens, about
   8 at 30 tok/s, so under 300 ms; if it is more, say where).
3. The value: the floor must cover the hold plus the continuation's
   first-token time plus one synthesis (results 28: 547 ms + p95 of
   the continuation + 575 ms). The synthesis term is a constant over
   the measured range (561 to 595 ms over 19 clauses of 5 to 176
   characters, two boxes agreeing; 2 to 4 characters unmeasured, 1
   character about 240 ms; results 28 G) and is baked, not
   measured; the continuation wait is the only variable (495 to 1,594
   ms so far). Report its p50 and p95 from the day's traces, and set
   the floor to the p95 sum rounded up to the half second, recorded
   with its arithmetic. Leave it on. `chars_per_s` stays in the
   arithmetic for one reason only: the floor is decided on text before
   any audio exists, and the audio a clause buys scales with its
   characters while its synthesis cost does not. Convert at the least
   audio per character observed, 77 ms per character (13 chars/s, the
   long-clause rate; results 28 G), never at the mean: the rate spans
   77 to 217 ms per character, and a floor converted at the mean
   under-buys in the tail, which is how the 20-character floor came to
   buy 1,540.0 ms against a 1,540.2 ms wait. Three terms, stated once:
   continuation wait at p95 (measured), plus 575 ms (baked), converted
   at 13 chars/s (baked). The reason 77 is right is not that the opener
   is the worst case; it is the best, because a clause's audio is
   affine in its characters (a fixed lead-in and trailing pause plus a
   per-character part), so short clauses buy the most audio per
   character (192 ms at 5, 217 at 7). The cutter cannot know which
   rate applies to the clause it is about to cut, and 77 is the one
   choice that cannot under-buy. Record the fixed and per-character
   parts from the day's clauses so the next sizing can use the affine
   form instead.
   Results 28 G notes the exchange rate is not stable at these lengths
   (a 5-character opener bought 192 ms per character, substantial
   clauses about 77), so a floor derived at 13 to 15 chars/s is
   conservative for the openers it targets; record the actual audio
   bought per opener. The runtime rule results 28 G proposes, hold the
   opening until buffered audio exceeds the measured continuation
   wait plus one synthesis, is the follow-on if the p95 floor still
   gaps; item 6 of Part A makes its input measurable. Not built here.
4. Then ten harness turns with the harness fixed as Part C says, the
   task 15 table, and the short-opener and start-of-reply gap rates
   over the next day's ambient population beside results 28's 48 % and
   3 %.

## Part C: the harness stops speaking over the robot

The rule this part serves is CLAUDE.md's: the robot's live session is
Ryan's conversation, never a bench. gx10-2 said why in one sentence
after task 28's replays were spoken through the Pi into his history:
"our contamination model treated overlapping turns as noise, and noise
is the wrong category for a person." Every instrument here keeps the
measurement clean; this part also asks what is being measured, and on
whose session.
Task 19's `speak_trace.py` already had the property: its default
session is `bench19-speak`, it is its own speaker, and `--no-pi` keeps
the robot out of it. The replay driver written in task 28 drove
`reachy` instead. The safe pattern existed in the repo and the new tool
did not inherit it; the `bench/tools/` move in item 3 is where the
pattern becomes the default for every instrument.

Results 28 G: every multi-gap turn of the day was the harness on both
sides. `mic_feed.py` feeds `bench/10/inputs.tsv` through a `?drive=1`
microphone socket, so each harness turn is a `voice` user row ended by
the VAD; utterance N+1 was sent while reply N was still playing, and
the Pi spoke the harness reply on a second socket into the one TTS
engine. The suspected mechanism, not verified (results 28 G says so):
`wait_for_turn` sees only `turn_marks` rows, and its anchor filter
admits the previous reply's still-draining driven row as this turn's,
so it breaks early and the 8 s gap starts before the reply has
finished, and the clusters cascade from there. Verify it first from
the day's `chain.json` and `turn_marks` (which driven row each
utterance's wait took, against the run it belonged to) and record the
answer before the fix; if the mechanism is another, fix that one.

1. `mic_feed.py` gains `--pace spoken` (the default from now): the next
   utterance is sent only when no assistant turn on the session has a
   null `speech_outcome` (the `turns` table; the drain gate of task 23
   reads the same column), bounded by `--driven-grace`, and it logs
   the wait. `--pace rows` keeps today's behaviour for a comparison
   run of three turns, recorded and then not used again.
2. The trace summariser (task 28 G's per-turn table builder) flags any
   turn whose spoken window overlaps another run's on the same engine,
   and the flag is a column in every per-turn table from here on. No
   per-turn number is quoted without it.
3. The instruments that outlived their tasks move to `bench/tools/`:
   `mic_feed.py` (task 10), `speak_trace.py` (task 19, with task 28's
   `--busy-count` copy folded back in), and the per-turn table builder.
   The originals stay where they are as the records of their tasks;
   the copies carry a header naming their origin, and every path
   constant is re-rooted so nothing writes under another task's
   directory (results 26 and 28 each found one that did).

## Part D: what caused a run to exist

The store records that a run was spoken and on which socket, not what
started it; results 28's three driven-only runs took a join across
`turns`, the log and the inputs file to attribute, and were attributed
wrongly twice on the way. Add `trigger` to the run's `model_gateway`
ledger row's JSON (no migration; the column is `json`): one of `voice`
(an STT final from the Pi), `harness` (an STT final on a `?drive=1`
socket), `web` (the console), `overheard`, `proactive` (the mind's
speak), `ambient` (an ambient job's reply), `redelivery` (a driven
socket taking a run that already finished). Set it where the run is
admitted, with a test per value, and a one-line query in the results
that answers task 28's open line for the next day's runs.
The same value travels with the synthesis request to the TTS engine
as a provenance field (a header or a request tag the engine logs), so
gx10-2's log can tell a benchmark synthesis from Ryan's without the
client socket number being the only forensic (results 28 E.2, gx10-2).

## Out of scope, and one question for Ryan

The brain's one-voice-per-output rule (a spoken run is not started
while another is speaking on that output) is not built here. Today's
collisions were all the harness, which bypasses the Pi; the Pi's own
barge-in (a final during playback clobbers the reply or is dropped)
covers the microphone path Ryan uses, and no collision between two of
the robot's own runs was seen. The rule changes who is cut off
mid-sentence, which is Ryan's call. The question, for whenever he
reads this: when a new reply is admitted while the robot is still
speaking, does the new one wait for the old to finish (queue), cancel
it (barge-in semantics for the robot's own replies), or drop (the
ambient yield rule extended to speech)? The answer becomes its own
brief with task 27's clause-serial schedule.

## Rules

Code in `brain/turn/`, `gateway_voice/`, `bench/10/mic_feed.py`, the
store's ledger writer and tests; no engine, unit or `deploy/` change;
the brain restarted by its unit only; stop by PID; nothing over 5 MB
under `bench/29/`; one UTC-stamped line per step boundary; every
number with the command that produced it. Results
`docs/results/29-opening-clause-floor.md`, raw under `bench/29/`.
