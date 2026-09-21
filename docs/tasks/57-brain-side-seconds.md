# Task 57: the brain-side seconds found by tasks 55 and 56

**Box:** gx10-1. **Depends on:** results 55 (read 3, D.4 to D.7, Part
E), results 56. **Results:** `docs/results/57-brain-side-seconds.md`,
raw under `bench/57/gx10-1/`. Written 2026-09-21 09:02Z. Runs on whichever engine
Ryan chooses from results 56's table; every part below is engine-
independent and each is measured on the engine in force at its
publish, with the engine's identity on every row.

## Part A: the thinking budget field (results 55 read 3)

A voice turn sends `thinking_token_budget: 21` on both of its
requests with thinking off (the brain's own start line: "thinking
off, thinking_token_budget 21"), and on the recipe stack the field
cost 0.2 to 0.35 s per request (B/A 0.82, n=6, one 3.56 s outlier).
A.1 The builder at `gateway.py:1085` and every other site that sets
the field, with file:line; the setting that switches thinking off.
A.2 The change: the field is not sent when thinking is off; a test
that builds a body with thinking off and asserts the key is absent,
seen to fail first; a test with thinking on asserting it is present.
A.3 Measured before and after on the same engine with results 56's
turn-shape row (item 2) at identical uncached counts, n=6, and on
Ryan's next turns (request 1 TTFT). The vendor build may not charge
for the field; the number says.

## Part B: the warm's single pass (results 55 read 3, results 56)

Under mamba align the recipe stack caches one prefill chunk per
pass, so the first warm after a re-seal caches only to the first
chunk boundary and the turn behind it pays the rest (the 06:40:22Z
warm cached 16,800 of 19,217); the vendor build sealed in one pass.
B.1 The warm's code path and its ledger row; how a re-seal is
detected. B.2 The change: after any re-seal or fold, the warm
repeats until `cached_tokens` stops growing, cap 3 passes, the pass
count on its row; on an engine that seals in one pass this costs one
extra request per re-seal. B.3 Measured: the warm's `cached_tokens`
by pass on the engine in force, and request 1's uncached on the turn
after a re-seal, before and after.

## Part C: the collision (results 55 D7 and Part F; task 54)

A warm started within a second of Ryan's turn at 06:42:48Z and
prefilled 12,017 tokens beside his 2,000; his turn waited 23.4 s.
Priority orders the waiting queue and does not preempt a prefill in
flight (results 49 D). C.1 Why the warm's gate admitted beside a
one-second-old run: the gate's read, with file:line. C.2 The change:
the periodic warm, the appraiser and proactive speech are held on
task 54's onset file exactly as SEV is (no admission while an onset
is live or a voice run is PENDING or STREAMING), and a warm in
flight is aborted on onset the way SEV's describe is; counters
`warm_held`, `warm_aborted`, `appraiser_held`; the switch off
restoring today's behaviour. C.3 Tests of the sequence, seen to
fail: an onset with a warm in flight aborts it; a warm due during a
run is held and runs after; the appraiser likewise. C.4 On Ryan's
next hour of turns: collisions (a warm or appraiser row overlapping
a turn's request 1) before and after, with the queries.

## Part D: the lock (item 34)

The brain's start line reads `agrees=False` on `deploy/models.lock`
after every swap. D.1 At brain start, the pinned block
(`BRAIN_PREFIX_BLOCK`) is compared against the engine's own block
from its start line (docker logs, not /metrics, which reports 4), a
mismatch a WARNING on /health; the lock likewise compared to the
served model and revision. D.2 The lock updated to the engine Ryan
chose, once, with the old line quoted in the commit.

## Part E: the brain-side gap (results 56 item 5)

Send → first delta minus the turn's engine TTFT read 300 / 80 / 81 /
407 ms on arms A / B / C / D, and assembly calls the engine's
`/tokenize`. E.1 The calls between send and the engine request, each
timed on one turn (tokenize, recall, the gate, history), with
file:line. E.2 If `/tokenize` is the bulk of it, a local tokenizer
(the checkpoint's tokenizer files are byte-identical across all
four checkpoints, results 55 read 2) with a count equality test
against the engine's on the same text, seen to fail on a wrong
tokenizer; the gap measured before and after.

## Rules

CLAUDE.md's, all: the whole tree's tests before a publish; the
three-clause gate as worded; every publish an announced brain
restart with the tree clean and the commit named; a count with its
query; one line per push. Parts in the order A, C, B, D, E; each
part's publish is its own restart. Stand down after Part E's push.
