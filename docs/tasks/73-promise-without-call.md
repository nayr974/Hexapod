# Task 73: the robot promises to look something up and does not call the tool (gx10-1)

Box: **gx10-1**. Written 2026-09-23 by the planning session from
`bench/71/gx10-1/item3-tool-turn-refutation.md` (033748fd) and Ryan's
report of 08:1xZ ("it feels like it's failing at tool calls").

## What is known

- On 2026-09-23 between 08:07:09Z and 08:16:34Z the robot answered five
  of Ryan's lookup questions with a promise ("Give me a sec, let me pull
  it properly") and made no tool call: `tool_loop` rows with
  `tools_offered 9, iterations 0, calls 0, ms 0`. The row for
  `rcd616dccf825` (08:08:55Z) reads `requests 1, abort_used false`: the
  model emitted its promise and then end-of-sequence, fifteen tokens in,
  in the FIRST request. No continuation existed to lose.
- The clause lookahead (task 71) is refuted as the cause: the request
  path under `brain/src/brain/turn/` is byte-identical across the task
  71 commits, no cancel site sits at a tool boundary, and a sequence
  test that drives the real engine, registry, hub and voice session
  passes at lookahead 1 and 0 and reproduces the live row only when the
  model's own script returns prose instead of a tool call.
- The population defined by cause (assistant turns that OPEN with a
  look-it-up promise). AMENDED 2026-09-23 09:44Z after gx10-1's Part B
  (dac861f2): the first figure (144/134/72, 54 %) has no recorded
  predicate and cannot be rebuilt; the stated predicate gives 173 turns,
  164 with a `tool_loop` row, 96 kept (59 %), and 59 % leads, published
  with its query and run-id list under `bench/73/`. The runs of 12 and 9
  on 2026-09-12 were the `bench19-speak` replay harness, not Ryan's
  session; bench sessions are excluded by `session_id` from every
  population about his turns. On `reachy` alone tonight's five is the
  SECOND-largest live run, after a six of 2026-09-14. Misses still come
  in runs, but the conditional rate cannot test self-imitation: a
  burst-stratified permutation null gives p = 0.60 reachy-only and the
  stratified odds ratio collapses from 4.2 crude to below 1. Tonight's
  own six turns refute the aggregate at both ends (the run began with
  zero bare promises in the region; the 08:23:35Z turn that called
  carried three). No invariant is written from this.
- The model narrates the state itself. At 08:08:22Z it said,
  unprompted: "I've been saying 'give me a sec' twice and coming back
  with the same sentence both times," and that the thinking models were
  offline. The second is accurate about the config: NO promise turn in
  the store has ever run with thinking on (the flag is unrecorded before
  2026-09-17T22:27:57Z; of 46 recorded boots one had thinking on, for 42
  minutes, with no promise turn in it). The candidates in the order the
  data now supports them: thinking off (untested, arm 4 is the only
  route); the request's own shape (arm 2); ordinary variance at a 59 %
  base rate; self-imitation last (not supported by Part B, still
  cheap to test as arm 1).
- The ledger cannot tell a turn where the model never asked for a tool
  from a turn where the loop was stopped from asking: `iterations 0` is
  the same row for both, and request 1's finish reason is not recorded
  on the hold path (its usage block never arrives after the abort).
- The request bodies were never recorded: zero ledger rows match
  `"messages"`, `"tools":`, `"system"` or `"prompt":` against positive
  controls of thousands on the same reader, and the per-turn
  `system_context` directive (`turns.py:34`, "model-visible, never
  persisted") is unrecoverable. So every Part C arm is a RECONSTRUCTION
  of the failing body, labelled so everywhere it appears, with that
  fidelity floor named. The era split is degenerate (`brain_started`
  rows begin 2026-09-13T23:19:51Z, 98 of 164 promise turns have no era;
  the current era's eight promise turns are eight, never a rate).
- Ryan's standing wish is the intelligence of the robot, not its speed,
  and he asked for "the tools fixed" before the other work continues.
  He is away until the morning; the regression test he will run is three
  lookups in one sitting (handoff, 08:30Z).

## Goal

Find why the model stops at the promise, with a test that changes the
outcome and not only correlates with it, and fix the turn path so a
promise to look something up is followed by the call, in a form Ryan can
regress in the morning. The lookahead stays at 0 throughout; this brief
does not touch `gateway_voice/`.

## Hazards carried into this brief

- The robot's live session is Ryan's conversation. Nothing here sends a
  turn to it. Replays go to the engine directly on a bench session the
  Pi does not speak, or to `/v1/chat/completions` with no session at
  all; never through the voice gateway, so nothing is synthesised and
  gx10-2's TTS window is not disturbed.
- Every engine-side row carries the engine's own `_count` counter deltas
  (queue, prefill, inference) and is kept only when each is exactly 1;
  the engine serves about two background requests a minute (gist, SEV,
  warm, appraiser, inner voice) that the `runs` table cannot see.
- A replay runs at the three-clause quiet gate (latest state per run_id
  non-terminal: none; no engine-side ERROR since the serve line;
  `/v1/models` 200), read in the same call as the first request. Ryan
  is away, so his silence is not the gate; the clauses are.
- A restart is a publish: whole-tree tests on a clean tree with every
  agent finished, `git status` clean under `brain/` and `tests/`, the
  step line naming the commit; the gate read in the same call. A
  receipt is not taken from a tree an agent is writing to.
- No `docker exec` on the engine; no bulk write to the NVMe while the
  engine serves; the scratchpad's `du` read at the close.
- The request text of Ryan's turns is his; it is read on this box and
  quoted into results only as far as the finding needs (the promise
  sentence and the question shape), never wholesale.

## Part A: two ledger fields (no request cost)

A.1. Record on the `tool_loop` row (or a sibling row on the same run)
whether any `ToolCallDelta` arrived in the turn at all, including one
dropped for a falsy `tool_specs`, and request 1's own finish reason on
the hold path (`stop`, `length`, `tool_calls`, or `aborted` with the
abort's reason). Both are already in hand at the sites that see them;
no new request. A test per field seen to fail first; the whole tree
green on a clean tree before any restart. The restart for this part is
folded into Part D's, unless D does not land tonight, in which case it
is taken on its own so the morning test carries the fields.

A.2. From now on every request the turn engine sends records enough
to rebuild its body exactly, in the ledger on the run: a hash of the
body, a hash of the system prompt, the `system_context` directive by
chars and sha (CORRECTED 2026-09-23 10:28Z: the first wording said the
directive was "ours, not Ryan's, record it verbatim", and that is false
on the proposer path, where `deliver.py:528-543` renders his own turns
into the grounding block passed at `:643`; the bytes ride only behind
`Turn.system_context_ours=True`, per setter, default False, nothing set
tonight; presence.py:466 is the one setter that is safely ours), the
tools list by name, the thinking flag and budget, the history turn ids
and the fold state, and the sampling parameters. Ryan's text by length
and hash only. The next reconstruction
is then a replay. Same discipline as A.1: a test seen to fail first, the
tree green, the restart folded into D's.

## Part B: the conditional rate (a query, not a claim)

B.1. Over the 134 promise turns with a `tool_loop` row, for each turn
read the assistant turns that were IN ITS CONTEXT (the history the
request carried, or the ledger's previous assistant turns of the same
session inside the fold budget) and classify the most recent prior
promise turn as kept or missed. Report the four counts: kept-after-kept,
missed-after-kept, kept-after-missed, missed-after-missed, with the
query. If the miss rate after a miss is far above the miss rate after a
kept call, self-imitation is supported; if not, it is not, and Part C
tests the other candidates first. Do the same split by whether thinking
was on for the request and by engine era (the serve line the turn fell
under), with the queries.

B.2. For the five turns of tonight and the 04:26:05Z turn that kept its
call, diff the request bodies field by field (system prompt bytes,
tools list, thinking flag, sampling, history length in turns and tokens,
the last three assistant turns' opening words). Report what differs.

## Part C: the replay that changes the outcome

C.1. RECONSTRUCT the request body of `rcd616dccf825` (08:08:55Z, the
promise-and-stop turn) from the ledger and the code, and record what
could not be recovered (the `system_context` directive at least). At the quiet gate, on the engine directly (no
session, no voice), send it N = 8 times at production sampling and
count the completions that contain a tool call versus a bare promise
versus an answer. That is arm 0, the reproduction; if it does not
reproduce (most completions call), say so and the remaining arms are
still run but the finding is variance.

C.2. Arm 1, self-imitation: the same body with the unanswered promise
turns removed from the history (the assistant turns that open with a
promise and were followed by no tool result), nothing else changed,
N = 8. Arm 2, the system line: the same body as arm 0 with one sentence
added at the end of the system prompt, "When you say you will look
something up, make the tool call in the same reply; never announce a
lookup without calling," N = 8. Arm 3, both. Arm 4, thinking on with the
production budget (it was off in arm 0; it has been off for every
promise turn in the store), N = 8. Arm 4 LEADS: run it right after arm
0, before arms 1 to 3, because it is the only route to the candidate
the data now puts first.

C.3. The table: per arm, tool-call count, promise-only count, answer
count, and the per-request `_count` deltas and prompt/cached tokens
beside each row. Cached tokens are read, because arms 1 to 4 change the
prefix and pay a re-prefill; that cost is part of the finding for arm 1
(history editing changes the seal) and is recorded, not hidden.

C.4. AMENDED 2026-09-23 09:53Z on the first run (gx10-1): N = 8 per arm was
a round number and could not confirm anything against the control. Arm
0 reproduced at 5 of 32 (15.6 %; every non-call a bare promise, finish
reason stop, 5 to 17 completion tokens against the live 15). Arm 4
(thinking on) read 4 of 16 and is a NULL: it does not improve the kept
rate, so D.3 is moot and there is no trade to put to Ryan. Arm 1 at 0
of 16 (p = 0.154) is UNTESTED, not refuted, and is extended to n = 40
with the control to 64 if cheap at the gate. The reading rule, written
before the number arrives and CORRECTED before it arrived (gx10-1,
09:5xZ; the first version called 1/40 a landing at p = 0.082 and 4/40
a refutation whose interval still held a three-fold fix): 0 of 40
lands D.1 (Fisher p = 0.014 against 5 of 32); 1 to 3 of 40 is a
positive direction, not significant: D.5, recorded as untested with a
direction and the n it would need; 4 or more of 40 is no effect
detected at this power: D.5, explicitly not a refutation; a refutation
is not reachable tonight at any k against a control this wide
(5 of 32 is 5.3 to 32.8 %), and results 73 says so. The control goes
to 64 in preference to arm requests beyond 40 (0 of 32 against 10 of
64 reaches p = 0.028). The fidelity floor bounds all of it:
the reconstruction misses at 13.5 % against the live 46.3 %, and three
things cannot be carried (the `system_context` directive, the fold
summary overwritten at 08:10:36Z with 310 of 577 chars surviving, the
recall block empty against 357 chars over 3 hits); the reconstruction's
system_sha a3f96e609ca06c1e against the recorded d4f11f8207918327 is
published as the proof that it is a reconstruction.

## Part D: the fix, chosen by C

D.1. If arm 1 or 3 moves the outcome: history hygiene. An assistant turn
that opens with a look-it-up promise and produced no tool call is kept
in the ledger and the transcript as it was spoken, but is not carried
into the model's history as a bare promise. AMENDED 2026-09-23 10:04Z: it is
CUT from the model's history, because cutting is the intervention arm 1
measured (3/80 against 9/64); a bracketed note would be a third arm at
n = 0 and does not inherit arm 1's result. If cutting costs seal
stability, that cost is recorded in results 73 with its numbers (how
often a cut moves the seal, the re-prefill it causes), not traded for a
different intervention; the note can be its own arm another night. The
rule is a constant with a test that must fail first.

D.2. If arm 2 or 3 moves it: the system line, added at the END of the
system prompt. The end is right because everything before the inserted
sentence stays byte-identical, so the system prompt's own prefix-cache
blocks survive the deploy instead of every session paying a full
recompute; it is NOT because the seal holds. The seal is re-taken per
process: `seal()` takes `base_tokens` from the live aligned prefix
(assembly.py:620), a fresh process takes the "first" branch
(history.py:1595), and assembly.py:616-618 refuses a base measured with
a different tool set (gx10-1, 09:2xZ; amended 2026-09-23 09:22Z). So the
change ships with the restart it needs anyway, and the cost is a
one-time prefix-cache invalidation for every session on deploy: name it
in results 73 so the first post-deploy turn's cached_tokens is not read
as a regression. Part D's FIRST read, before arm 2's fix is written: a
fresh process rebuilds the region at `sealed_blocks == 0` rather than
restoring a persisted seal; arm 2's safety rests on that, and if it is
not so, the change needs a reseal trigger of its own. State the prefix
change in tokens.

D.3. If only arm 4 moves it: report it and stop; the thinking budget is
Ryan's trade (task 57) and is not changed by this brief. The results
put the kept rate at thinking on beside the TTFT cost of thinking on
from results 57 and 69, so he can make the trade in one read; the
planning session puts it in his morning list as the decision it is.

D.4. Whichever lands: whole-tree tests on a clean tree, the receipt,
the gated restart announced with the commit, and one synthetic check on
a bench session that a lookup question produces `calls >= 1` on the
live code, read from its row. Then the morning question for Ryan is
the three lookups already at the top of the handoff, unchanged.

D.5. If nothing lands tonight: results 73 says which arms were run and
what they showed, the lookahead stays at 0, Part A's restart is taken
on its own, and the morning test runs on the current behaviour with
the base rate stated so a miss is read against 59 % on the stated
predicate, not against zero.

## Record

Results in `docs/results/73-promise-without-call.md`; queries, bodies
(with Ryan's text reduced to the promise sentence and the question
shape), the replay script and the arm tables under `bench/73/`. Every
count with its query. No invariant is written from Part B
(the aggregate lift is inside the run structure and the per-turn table
refutes it); if Part C's arm produces a mechanism, that one goes into
`docs/rules/turn-latency-invariants.md` with its check and fix.

## Done means

A.1 fields live or scheduled with the morning restart; B.1 and B.2
tables with queries; C.1 to C.3 arm table with counters; D landed and
proven on a synthetic lookup, or D.5 written. Anything blocked is
recorded with why, and the brief stops there.
