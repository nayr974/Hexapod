# Task 70: the first request's uncached tail, then the first-clause floor

**Box:** gx10-1. **Results:** `docs/results/70-tail-and-floor.md`, raw under
`bench/70/gx10-1/`. Written 2026-09-23 03:21Z from results 69 Part C (prefill is a
rate with a 238 ms fixed cost: TTFT = 237.9 + 0.4715 ms per uncached
token; a voice turn's first request carries about 1,900 uncached tokens
after an aligned seal) and results 69 Part A (the floor is a 37-character
minimum first clause; anchor→first_clause 645 ms median on Ryan's turns).
Two brain-side changes, in this order, each its own announced publish at
the three-clause gate with the whole tree's tests before it, task 69's
frozen suite re-run once after it under a producer hold (task 69's
manifest, a new nonce, the ceilings restated), the blinded review as B.3
defines it, and Ryan's turns read from the ledger with the results 46
chain; the switch back for each is the env line it changes. No model,
engine, context or history change.

## Part A: the tail's composition

A.1 One of Ryan's turns (and one bench turn) decomposed from the prompt
builder into segments past the seal with a token count each, file:line
for where each segment is placed: the unsealed history (the last
exchange), the dynamic block and its parts (room state, gist, time,
presence, anything rebuilt per turn), the turn's own text, the tool
specs if they sit past the seal, any per-turn instruction. The total
checked against the ledger's uncached count for that turn. A.2 Which
segments are Ryan's (his words, the last reply) and which are ours
(rebuilt content that does not change between turns, or changes rarely).
A.3 The change: the segments that are ours and stable move above the
seal, or are made stable enough to sit there (a dynamic block that
carries the time to the minute is rewritten to a coarser field or moved
to the tail's end); results 46's alignment and the warm's re-seal path
are the mechanism, and the seal still lands on a 1,600 boundary. A.4
The read: the first request's uncached count on his turns before and
after (the query), TTFT beside it, and the suite's prefill bands
unchanged (the suite has no such tail; it is the control that the rate
did not move). A rise in the seal's size is a cost the file states.

### Part A amendment (2026-09-23 03:42Z, on A.1/A.2)

A.1 read Ryan's first request at p50 488.5 uncached tokens (61 of 486
his, about 292 ours on the decomposed turn: ## Now 24, room + self +
recall 430, his words 15, the template 17; residual 0), so the tail is
worth about 230 ms a turn, and found a larger cost that is entirely
ours: the sealed prefix renders to 17,436 tokens and the engine caches
16,000, so 1,436 stable tokens are re-prefilled on every request (35
consecutive warms 17,453 / 16,000 / 1,453 at 980.8 ms; on boots where
the seal lands on the grid the warm reads uncached 17). A.3 is therefore
the seal alignment: why the seal lands off the 1,600 grid on some boots
(the `rest` tool family registered after the first align with a realign
scheduled is the thread), with file:line; the fix that the seal always
lands on the engine's block boundary after the last registration; the
acceptance the warm at uncached 17 on this boot's prompt and across a
re-seal; one publish with the suite as the rate control and his turns'
first-request uncached and TTFT before and after; the 164-token pad to
the next boundary the interim if the mechanism is not fixed cleanly.
A.3b, a second publish only if A.3's read leaves the budget: ## Now and
recall's per-line stamps coarsened or moved to the tail's end, the
room block's "seen N s ago" bucketed so ## Self can be reused. Items:
TAIL_BUDGET_TOKENS is a word count (no count_tokens on the assembler,
app.py:1433-1453) against the engine's token count.

## Part B: the floor

B.1 The refit of the conversion constants by the code's own read-only
command (pacing.py:297-406 names the trigger; the population is past it
and the model changed since the 2026-09-11 fit): the new a, b, p5 beside
the old, and what 2.0 s converts to under each; applied as its own
publish if they differ, since a changed conversion moves the floor by
itself, the suite re-run once. B.2 The arm: `BRAIN_FIRST_CLAUSE_MIN_S=1.2`
(37 → about 24 spoken characters under the old constants; the new number
under the refit stated) against the live 2.0 with the cap and release
unchanged. B.3 The read on his turns: anchor→first_clause and
anchor→first_heard (the ledger's attach-anchored legs, named as such),
the emit_reason mix (boundary, head_end, forced), clause 0's audio
length, against Part A of results 69; and the blinded review for the
opening's quality, since a shorter first clause is a quality question.

### Part B amendment (2026-09-23 03:25Z, on B.1's first refit)

The raw refit on 1,247 clause-0 rows read a = 921.19, b = 53.533,
p5 = −2,743.7 against the live 697.80 / 60.146 / −913.9, which would move
the 2.0 s floor from 37 to 72 spoken characters and make a 1.2 s arm
57, longer than today's floor; the p5 tripled while the p50 moved
little, so the tail may be set by degenerate rows (results 69 saw a
clause 0 with 0.0 s of audio). B.1 therefore runs in two steps: the
clause-0 rows at and around the p5 rank read for audio_seconds, chars
and emit_reason; then the refit re-run with a declared exclusion
filter written into results 70 before the numbers (an audio_seconds
floor, or an emit_reason meaning no audio, as the read supports), both
fits side by side with n, sd, p5 and the 2.0 s conversion under each.
The constants that apply are the clean fit's. B.2's arm is defined by
its character floor, not its seconds: a first clause near 24 spoken
characters, two thirds of today's 37, with BRAIN_FIRST_CLAUSE_MIN_S set
to whatever seconds give that under the applied constants, the
arithmetic in the file. A seconds value that lengthens the opening is
not the arm.

[Corrected 2026-09-23 03:30Z: the raw refit's population was every clause-0
row including cancelled and barged syntheses (`reason` tts_cancel,
barge, closed); the original fit's population is `reason='audio_end'`
only, and on it the refit reads a 973.41, b 62.813, p5 −1,052.1 (n 853,
sd 655) against the live 697.80 / 60.146 / −913.9, so the 2.0 s floor
moves 37 → 34, not 72. B.1 and B.2 go as one publish: those constants
with BRAIN_FIRST_CLAUSE_MIN_S=1.37 (24 spoken characters under them;
the brief's 1.2 gave 24 under the old), the floor stated 37 → 24. The
refit script's missing `reason` filter is the defect recorded.]

## Part C

One paragraph: what each change bought on his turns, what it cost, and
whether the next lever is continuous generation (Task 67 qualified
offline) or nothing. Stop for review.

## Rules

CLAUDE.md's, all: a publish is preceded by the whole tree's tests; the
gate as worded; the producer hold announced and the robot's downtime
told to Ryan; a count with its query; the instrument items of results
69 (hold_release 'cap', eos_to_first_heard_ms) not used as measures.
