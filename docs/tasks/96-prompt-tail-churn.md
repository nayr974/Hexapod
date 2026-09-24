# Task 96: the per-turn prompt tail that is ours (gx10-2 builds, gx10-1 reads and publishes)

Written 2026-09-24 by the planning session from results 70's "Next-slice
item: A.3b" and the turn-latency architecture draft's step 7. Ryan,
2026-09-24 07:4xZ: "gx10-2 can do the 230ms task after" (after task 95).

## Why

Every turn's prompt ends in a tail the engine cannot serve from its
prefix cache: the `## Now` block (a minute stamp), recall's per-line
minute stamps (`recall.py:767 _short_ts`), the room block's "seen N s
ago" (`blocks.py:191-203 ago()`, `:313-315`, `:759`) and, because the
room text changes, the `## Self` block behind it that `assembly.py:703-706`
records as byte-identical yet unreusable. Results 70 A.2 measured Ryan's
first request at p50 488 uncached tokens (n 70), about 60 percent of
them ours (Now 24, room+self+recall about 430, his words 15, template
17), worth about 230 ms of TTFT on the fit. 230 ms is the WHOLE tail and
therefore the ceiling on this task, not its prize; the real figure is
some fraction (results 70:906-920). It was not taken then because A.3
was the larger cost.

## Part A: the read before the design (gx10-1, small)

A.1. On Ryan's turns since the current engine's serve line, session
reachy only: `prompt_tokens - cached_tokens` per first request (p50/p90,
n, query), the engine's cache block size as the engine reports it (not
`/metrics`' block_size, results 28:1512), and where the seal sits
relative to the tail (assembly's `prefix_tokens` against the engine's
`prompt_tokens` at the last warm). This says whether a stable `## Self`
can move inside the cached region at all: with a block larger than the
tail, only text that crosses the seal is ever cached, and the design in
B must move stable text across it, not merely stabilise it.

## Part B: the design and the code (gx10-2, in the repo)

B.1. Measure offline first: the assembler run on two fixture states one
turn apart (the same room, one minute later, one new recall line), the
tail's blocks tokenised with the model's tokenizer, and a table of which
lines differ between the two renders and how many tokens each block
holds. The churn that is ours, by line, before anything is changed.

B.2. The change, smallest first, each behind a knob defaulting to
today's render (a test asserts the default render is byte-identical to
before the change):
  (a) recall's per-line minute stamps coarsened to the hour, or dropped
      to a relative day ("today", "yesterday") where the line already
      carries the day; the model's use of recall does not need minutes
      (state where it might: a reminder time is not a recall stamp);
  (b) the room block's `ago()` bucketed below a minute ("just now" under
      20 s, "under a minute ago" to 60 s) and to 5-minute steps above;
      the freshness rules that read the raw seconds (`ROOM_FRESH_S`,
      the 180 s gist withhold) keep reading seconds, only the rendered
      text is bucketed;
  (c) `## Now` keeps its minute (the robot answers "what time is it"
      from it) and moves to the very END of the tail, after everything
      that can be stable, so it displaces nothing;
  (d) `## Self` moved before the seal when its render is unchanged from
      the previous turn (the assembler already knows; `assembly.py:703-706`),
      with the seal's block alignment re-checked (`BRAIN_PREFIX_BLOCK`
      and the invariants file's seal rules).
Each step's saving is stated in tokens from B.1's table; the sum is
compared with the 230 ms ceiling before the code is written, and a step
that saves under 20 tokens is not taken.

B.3. Tests on the sequence: two consecutive fixture states render
tails that differ only in `## Now` and any genuinely new line; the
freshness rules still fire on raw seconds at the same thresholds; the
knobs unset reproduce today's bytes.

B.4. Scope: `brain/src/brain/context/blocks.py`, `assembly.py`,
`recall.py` and their tests; nothing in `gateway/`, `turn/`,
`gateway_voice/` (tasks 91, 94, 95 hold those). One commit per step or
one for all, hashes to the planning session.

## Part C: publish and read (gx10-1)

C.1. The next gated restart after the commit lands (one re-align and
re-warm; the warm's `prefix_tokens` against the engine's `prompt_tokens`
printed so a displaced block is seen, results 70's next-slice item).

C.2. Before/after on Ryan's next turns, same query as A.1: uncached
tokens p50 and first-request TTFT p50; the saving stated against the
230 ms ceiling; if it is under 50 ms, say so plainly and stop.

## Hazards

Nothing of Ryan's: token counts and line names, never rendered text
from the live store (the fixtures are synthetic). The freshness
thresholds are behaviour rules with tests; bucketing the TEXT must not
move them. A prompt change is a publish and a re-warm; the periodic
warm's metronome is named at the restart.

## Record

`docs/results/96-prompt-tail-churn.md`; the saving into
`docs/rules/turn-latency-invariants.md` beside the prefix-cache
invariants.

## Amendment 2026-09-24 07:3xZ, from B.1 (6cc56579)

Step (a) is STRUCK: recall's stamps truncate an absolute time and never
churn between turns; coarsening them changes what the model reads and
saves nothing. Step (c) (`## Now` to the end) is the largest step at 66
displaced tokens; step (b) is 18 and is taken only bundled with (c); step
(d) is moot as stated, since `## Self` never churned and is only
displaced, so it is covered by (c). B.2 is HELD until Part A reports the
engine's block size and the seal's position: the cache recomputes a
partial block whole, so a reordering that does not move a block boundary
out of the tail saves no time, and Part A decides whether any of this is
worth a publish.
