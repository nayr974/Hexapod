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

## Part B's read (2026-09-25 08:45Z, gx10-1, results 96 at 13e4e5b7): (b) is the lever; the build ruled to gx10-2

On 12 of 12 paying turns his request fell BEFORE THE WARM WAS EVER SENT:
the warm was deferred behind the speech hold at the instant of the seal
(`re-sealed (grew)` / `waits for the last audio chunk`) and dropped when
he spoke. Control: of his other 97, 93 had a completed warm before the
request, 4 needed none, 0 of 109 mid-warm. So (c) fires on 0 of 12 and
saves nothing, and its arithmetic condemns it anyway (a bound worth
waiting for, p90 3.9 s, is five times the prize; a safe bound, 750 ms,
sits below the warm's p50 and pays the wait AND the block). (a) is not a
knob: a block-paying warm prefills p50 2,313 uncached tokens inside his
reply's decode, the cost of a warm's prefill against a reply's decode has
never been measured (results 106's +1,230 ms for a describe is by batch
sharing), it lands on all 132 deferred seals (72 percent) not the 12, and
it reverses task 18 in two places; skipping only `_defer_warm` is refused
by `AmbientHeld` and re-deferred. (b) is supported with its residual
measured: the overhang a `grew` seal pads is p50 94 / p90 216 / max 339
tokens, so his turn pays tail + 94 to 339 instead of tail + 1,600, about
595 to 710 ms saved on 12 of 99; the exposure window moves from p50 ~13 s
to p50 1.6 s against arrivals whose minimum gap after an `audio.end`
release is 3.60 s (0 of 108 within 2.0 s).

Corrections, gx10-1's and the planning session's: "four samples of slack
58" was four readings of ONE state (the startup seal, unchanged because he
had not spoken); ALIGN_HEAD costs 33 not 34 (the docstring's 34 is
overhead + 1), the unreachable window is d in [1, 33], 0 of 184 reseals
have landed in it, and a `grew` seal structurally cannot skip; the
planning session's "a skipped reseal costs his next turn 1,600 uncached
and is indistinguishable" was wrong on both halves (1,600 permanently
cached tokens, TTFT ~0; Part A's check would have seen it), STRUCK; the
naive `skipped` formula reads 0 on 184 of 184, so the guard is right and
its justification was not; and Ryan's last voice turn is 05:45:47.641Z
(ten landed 05:39:41 to 05:45:47Z), so C.2's post-change arm exists at n
10, p50 299.5, k=1 0.

RULED: gx10-2 builds (b) from results 96 B: the `grew` re-seal deferred so
his next turn pays the overhang and not the block, behind a knob
defaulting to today, gated on BOTH seal entry points and never on the
realign or prelude callers, with tests on the sequence seen to fail first
(a seal that grows with a warm deferred behind the speech hold and a turn
arriving before the warm; the same with the warm completed, which must
behave as today; a realign caller, untouched). gx10-1 lands at a gated
restart and reads the 12-of-99 mode against its control by the power
line (a mode of 12 in 99 against 0 clears at about 25 of his turns), with
the reseal line's `skipped` and slack quoted.

## Lever (b) built (2026-09-25 10:54Z, gx10-2, 8e8de7ed; 6,250 / 0); the landing ruled

`BRAIN_HISTORY_DEFER_RESEAL`, default OFF. Both entry points gated
(`_schedule_per_turn_seal`, `_on_history_reseed`'s per-turn branch), each
naming the other. `_defer_per_turn_seal` is `_defer_warm`'s shape: one
pending record per session latest-wins, registration as `if not
on_release(...)` because the valve can open between `held()` and
registering. BACKSTOP DRIVEN: 60 s (today's window p50 ~13 s), then seal
anyway, WARNING, counted in `seal_deferrals()`; the test lets no release
come and asserts the seal and `backstop == 1`. Seven tests failing before
(app.py alone stashed, tests kept). Stale citation separately (04abe9ab).
CORRECTIONS to results 96 B's caller names: `rebuild_prelude_and_rewarm`
is a module function in `context/prelude.py`, not a Brain method; in this
tree `reseal_history`'s other callers are `summarise_history` (app.py:3566)
and `_arm_summary_retry` (:4084), and `realign_and_rewarm` does not call
it directly; the test asserts none of the four contains the deferral.

RULED: (1) `seal_deferrals()` goes on `/health` beside
`prefix_warm_deferrals` (two lines and a test; the contract's row-key
implications named in the commit), gx10-2 now. (2) gx10-1 confirms the
four callers on its own tree before landing, then lands OFF at a gated
restart (a pure sanity pass: `/health` shows the field at zeros, the
aligner's lines unchanged), then ON at the next gated restart with the
knob in the unit's env by the file's convention, both while Ryan is
quiet; the read is the 12-of-99 mode against its control by the power
line, and `seal_deferrals()`'s deferred / resumed / backstop counts on
`/health`, a non-zero backstop meaning replies ending without an
`audio.end`, looked at rather than shrugged at.

## LIVE (2026-09-25 11:15Z, gx10-1): the lever ON since 11:11:45Z

Two gated restarts 35 s apart on 886d0f88 (6,259 green), the gate exiting
non-zero before systemctl each time. OFF: brain up 11:11:10Z, child
3567918, knob unset, `/health.history_seal_deferrals` at zeros, aligner
unchanged (13688 -> 14400 slack 678; 14527 -> 16000 slack 1439; skipped
0). ON: the knob added to brain.env by the file's convention with a
reasoning block (the measured cause, the expected 595 to 710 ms back on
~12 percent of his turns, the residual window p50 ~13 s to ~1.6 s against
a 3.60 s minimum arrival gap, which two entry points are gated and which
two are not, the way back); brain up 11:11:45Z, child 3568858,
`BRAIN_HISTORY_DEFER_RESEAL=1` on the child, health at zeros (no turn
since), aligner byte-identical. Two instrument faults of gx10-1's, caught
in the minute: the ON command's `||` printed "GATE SHUT -- NO RESTART"
after a successful restart because the environ read raced the child pid
(a verdict string printed by a branch that did not evaluate the verdict,
the 08:07Z fault with the opposite sign; the step line taken from a
second read); and `/health` curl'ed on :8600 read 000 where the brain's
port is 18792 (000 from the wrong port and from a dead service are one
string). The read: the 12-of-99 mode against its control by the power
line once he has spoken into the ON arm, and the health counts, a
non-zero backstop named by reply. Open: bench/106/'s scripts unrecorded
against the repo rule; the pause-row fix rides the next perception
publish.

## The lever's first live measurement (2026-09-25 16:56Z, gx10-1): it works

Three deferrals on his three replies (7580, 7582, 7584); the warm followed
every resume, none dropped. Deferral 2 is load-bearing: seal 16:40:20.320Z,
warm complete 16:40:23.167Z, 1.31 s before his utterance, and that turn's
`runs` row reads prompt 19,489 / cached 19,200, a full-cache hit on the
block the deferred-then-resumed warm had just prefilled; the measured
defect (deferred then DROPPED when he spoke) did not recur. Aligner:
16075 -> 17600, 17645 -> 19200, 19249 -> 20800, 20989 -> 22400, skipped 0
on all (189 of 189); ALIGN_HEAD 33 confirmed by arithmetic. READING RULE
CORRECTED: `backstop 0` means every deferral was resolved by SOME release
inside the 60 s bound (`app.py:1385`, hard-coded), and the releases seen
are two kinds, `audio.end` twice and `terminal final` once (7580); it does
not mean no reply ended without an audio.end. Longest hold 3,019 ms.

## The health field's reading rule, corrected (2026-09-25 17:10Z, gx10-1)

`deferred` and `resumed` do NOT pair 1:1, by design: `_seal_pending` is a
dict keyed by SESSION (`app.py:3869`, an overwrite), `_seal_deferred`
increments on every deferral attempt, and the release (`:3927-3937`)
counts pending records released, one per session; two turns deferring on
one session before a release give deferred +2 and resumed +1, and the
single seal that follows covers the whole region, losing nothing. The
invariant is `pending` EMPTY and `backstop` 0; `deferred - resumed` is the
coalescing count, not a loss count; a non-zero backstop is the thing to
look at, named by the replies that ended without a release inside 60 s.
At 17:0xZ the field read 14 / 7 / pending [] / backstop 0 across two
sessions (reachy, reachy-iv): healthy. The earlier 3/3 "every deferral
resumed" happened to pair because his replies were far apart.

## Part C: publish and read (gx10-1)

C.1. The next gated restart after the commit lands (one re-align and
re-warm; the warm's `prefix_tokens` against the engine's `prompt_tokens`
printed so a displaced block is seen, results 70's next-slice item).

C.2. Before/after on Ryan's next turns, same query as A.1: uncached
tokens p50 and first-request TTFT p50; the saving stated against the
230 ms ceiling; if it is under 50 ms, say so plainly and stop.

## For Part B's read (2026-09-25 06:02Z): the reseal margin

The aligner instrument's first live reading (task 104, 05:59:37Z) showed a
history reseal landing at `17508 -> 17600, slack 58`, inside twice the
34-token skip window and not skipping, while the bootstrap sits at slack
678. Part B's read of the re-seal-to-warm window also reads the reseal
path's slack distribution from the new lines as they accrue (how often a
reseal lands inside the window and skips a block), since a reseal that
skips costs his next turn 1,600 tokens by the same mechanism as the
warm-timing mode and would be indistinguishable from it in the uncached
count alone.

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

## Part A answered; Part B redirected (2026-09-25 05:40Z, results 96 at e7355b59)

The block is 1,600 and the pin is EXACT (the last warm read 19,217
prompt / 19,200 cached / 17 uncached), and the `/metrics` defusal in
task 104 was right for the wrong reason: "1,600 is an exact multiple of
4 and 16" is equally true of 1,568, `align.py`'s own default and the
value task 11 proved wrong on a 1,600-block engine; a test that passes
the known-bad value tests nothing. LIVE HAZARD: `METRICS_BLOCK_RE`
matches the live `/metrics` line and returns 4; the env pin
`BRAIN_PREFIX_BLOCK` is the only thing between the brain and a 4-token
block, and `align.py:23-26` still calls `/metrics` the authority; unset
the pin (a new unit, a fresh deploy, a container that does not inherit
the host env) and task 55 D repeats in full.

THE PRIZE IS NOT THE TAIL: n 99, p50 415 uncached, but the p90 of 1,827
is a MODE: 87 turns pay the tail only (p50 382) and 12 pay a whole extra
1,600-token block, about 754 ms, because Ryan spoke between a re-seal
and its warm. One turn in eight pays four times the entire tail prize,
and it is warm SCHEDULING. Step (c) saves exactly zero (no sub-block
caching, no second boundary inside the tail; the GCD of 2,201 cached
values is 1,600 with zero violations).

RULED: (1) Part B as written is STRUCK; the tail work is not taken. (2)
Part B becomes the re-seal-to-warm window: gx10-1 reads, from the rows
already in hand, the distribution of the gap between a re-seal and its
warm, what fires the re-seal (his turn's end, a fold, a room change), and
where his next turn's request fell inside it on the 12 turns that paid;
then the candidates, smallest first, each behind a knob defaulting to
today: (a) the warm issued at the instant of the re-seal rather than on
the warm loop's own cadence, while the robot is still speaking its reply
(the warm's own TTFT costs nobody anything then); (b) the re-seal
deferred until the warm can follow it at once; (c) a request that finds
a warm in flight waits for it up to a bound instead of prefilling the
block itself (bound from the warm's own p90, stated). gx10-2 builds the
chosen candidate with tests on the sequence (a re-seal, a warm in flight,
a turn arriving between them) from gx10-1's read; gx10-1 lands and reads
the 12-of-99 mode against its control, n by the power line (a mode of 12
in 99 against 0 clears p < 0.05 at about 25 turns of his). (3) The
`/metrics` hazard is its own item, gx10-1, small, in the same push as
the item 4 restart or the next: `BRAIN_PREFIX_BLOCK` becomes REQUIRED
with no default and no `/metrics` fallback, the brain refuses to start
without it and names the variable, `align.py:23-26`'s comment says why
`/metrics` is not the authority on this engine, and the migration
checklist gains the line; the test drives the unset case and the 1,568
default is deleted, since a default that is known wrong is a trap with a
name.
