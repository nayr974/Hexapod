# Task 69: the performance baseline on the engine we keep

**Box:** gx10-1 (Parts A to C); gx10-2 resumes Task 67 in parallel,
offline only. **Results:** `docs/results/69-performance-baseline.md`,
raw under `bench/69/gx10-1/`. Written 2026-09-23 01:32Z on Ryan's words: "can we
pick back up on the performance tests to the model?" Depends on task 68
Part D's arm having been taken (the engine no longer growing per image)
so a bench does not end at the watchdog's floor.

## Part A: the opening floor, a read

The brain's live pacing is recorded as `first_clause_hold` with event
release, a 2.0-second opening floor and a 4.0-second cap
(bench/66/gx10-1/readiness.json). A.1 What the floor is, from the code
with file:line: a minimum wait before the first clause is released, a
minimum length of speech the first clause must reach, or something
else; which setting holds it; what the cap does. A.2 If it is a wait,
its share of eos→first heard on Ryan's last twenty turns from the
ledger (the query with the count), and a one-line proposal for the
arm; if it is a length, the same read on how often the floor rather
than the clause boundary released the first audio.

## Part B: the frozen suite on this engine

Task 60's versioned synthetic conversation suite and its protocol
(fixture, request shape, decoding, cache preparation, load exclusions,
quality rubric, all frozen before the run) run once on the engine as
it serves after task 68's arm, on its own text session, never the
voice session, with task 68's sampler running beside it as the memory
witness. B.1 The per-leg table in results 55 D7's shape for what a
text session can produce (request 1 TTFT, first token→attach,
attach→first clause; the eos, TTS and playback legs marked not
measurable here), medians and worsts with n, the keep rule and the
box's load on every row. B.2 The same rows kept as the baseline every
later change is measured against; no comparison to the recipe arms is
drawn (different runtime), and results 56's table is cited only for
the old engine's legs. B.3 The quality checks and the blinded review as
Task 60 defines them, results retained failed rows included.

## Part C: what the table says to do next

One paragraph, no recommendation beyond naming the largest leg and the
brief that would move it: Part A's floor, the first-clause release
(the other agent's plan, stage 3, item 7), continuous generation
against the hold once Task 67's real path is qualified (item 8), or
decode (MTP with the cache block kept, stage 4). Stop there for review.

## gx10-2 in parallel: Task 67

As its brief states, offline only: wire the private RunEngine with the
production speech_progress lookup after RunObservers has acquired the
session, one focused offline entry under the 512 MiB ceiling and
single-thread BLAS, every hold arm showing request 1 and a
continuation with the discardable tail absent. No live window; no
request to gx10-1's engine. Its result decides whether item 8 can be
measured.

## Rules

CLAUDE.md's, all: the quiet gate as worded; no bench through the voice
session; every engine-side row with the counter deltas; the sampler's
rows kept beside the bench's; stop after Part C's push for review.
