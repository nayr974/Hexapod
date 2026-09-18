# Task 46: the turn's latency chain as one row across both sockets; the dark 1,079 ms

**Box:** gx10-1 (the brain's voice gateway). **Depends on:** results 44's
decomposition (6662fb9, 2026-09-18 22:00Z). **Results:**
`docs/results/46-turn-chain.md`, raw under `bench/46/gx10-1/`. Written
2026-09-18 22:05Z from results 44 "What this says, in order of size".

## Goal

Ryan's first-word delay is measured at last (results 44, 18 paired turns
21:43 to 21:56Z, 2026-09-18): turn-end to first-heard median 3,838 ms,
of which 2,428 ms is before any audio exists and 1,079 ms, between the
STT's final and the model's first token, is spanned by no mark pair.
The chain (`gateway_voice/marks.py` `_CHAIN`) is computed per socket
while a turn spans two sockets: the mic socket holds `eos` and `final`,
the driven socket holds `attach`, `first_delta`, `queued`, `floor`,
`first_clause` and `first_audio` (session.py:1681-1683, 1812, 1890),
and `submit` has no writer anywhere, so `final_to_send_ms`,
`send_to_first_delta_ms` and `queued_to_floor_ms` are n=0 on every mic
row: fields that exist and report nothing, the family of `unclaimed`
(results 44). The driven row's `eos` is synthesised from `attach`
(marks.py:203), so that row's `eos_to_first_heard_ms` reads 1.2 to 1.8 s
and must not be quoted; the model's TTFT (951 ms median, n=36) lives in
`model_gateway`, a second table joined by hand. This task makes the
chain one row per turn keyed by the run, with every segment written by
a named writer, and re-reads the decomposition on Ryan's next turns so
the next brief can be about the largest segment rather than about the
instrument. Reads and instruments only; no tuning.

## Correction, 2026-09-18 22:20Z, from results 46 Part A (ffc7342)

The goal's premise is withdrawn. The "dark 1,079 ms" was a residual
computed by subtracting a pooled TTFT from `final -> first token` as if
the two were disjoint; TTFT is nested inside it. Measured from the
rows, `final -> attach` is 1,838 ms = 44 ms + 1,463 ms TTFT (first call
of the run, n=18) + about 303 ms. The 951 ms TTFT quoted above pooled
the first call of each run (1,463 ms, the one that produces the first
word) with continuations after audio started (337 ms), n=36, the day's
fourth grouping error. `submit` has a writer (session.py:2657) that is
unreachable on the deployed mic (`_emit_final` returns at :2578 when
not drive; the mic is drive=0); `queued_to_floor_ms` at n=0 is the
instrument correctly reporting zero overlap; the three nulls had three
causes. Ryan's own first word, one span, every hour on record: 5.030,
2.863, 2.528 (task 26's DeepSeek pair, not task 28), 2.175 (task 28,
his turns), 3.748 tonight; never under 1.5 s, the 1.597 s being the
harness arm. Growth on his turns since task 28: +1,573 ms, of which
+1,050 ms is the first call's TTFT (0.413 to 1.463 s); STT and TTS
exonerated (+2 ms, about 0). Candidates inside the TTFT, ranked and
unproved: contention from work absent in task 28's hour (perception,
twelve ambient consumers; and the ambient yield holds jobs only from
the first token, so the whole eos-to-first-token window is
unprotected); and something between the gateway's call and the
engine's decode (the same engine read 0.441 s engine-side at 03:26Z
today on a warm 13.2 k prefix without tool specs, results 41). An
in-flight ambient call at turn start was not found to matter in this
window (5 of 18 aborted one; TTFT indistinguishable); the container
change and the scheduler policy are refuted for TTFT.

What changes below. Part A is closed. Part B stands with three
amendments: `submit` is written where a drive=0 mic's final becomes a
turn (the engine side, one constant; the site at :2657 retired or
reached); `queued_to_floor_ms` stays as the correct zero; the
gateway's `ttft_ms` becomes two fields, first call and continuation,
so the pooling cannot recur. Part D's decomposition stands. Two parts
added:

**Part B.0, before B, no robot:** rank 2's probe: the engine-side call
of results 41:1041 repeated at tonight's real shape (a prompt of the
live size with the nine tool specs, the live prefix warm, priority 0,
a bench session the Pi does not speak), ten calls, send to first delta
p50 beside the gateway's 1,463 ms and the 0.441 s probe; then the same
call through the gateway's path on the bench session, so the gateway's
overhead is a subtraction with both terms measured; the engine's own
TTFT from its metrics for the same calls if exposed. Clock 23:30Z.

**Part E, gated on B.0:** if the probe at the real shape reads near
0.44 s, the second is the gateway path and contention, and the fix to
test is the yield's hold window opening at the turn's submission
rather than at the first token, on Ryan's turns as its own announced
restart, first-call TTFT before and after. If the probe reads near
1.4 s, the engine at this shape is the floor, the hold window is not
the lever, and the prompt shape (size, the tool specs, the alignment)
is the next read. The numbers choose; the results say which.

## Correction, 2026-09-18 22:34Z, from results 46 B.0 and the contention read

B.0 chose the first branch: the engine at tonight's real shape reads
558 ms first-call TTFT direct and 552 ms through the gateway's own
stream_turn (gateway code −6 ms), the engine's own metric 541 ms.
Then the ledger refuted contention: four first calls submitted with
nothing else in flight read 1,445, 822, 1,462 and 1,543 ms (median
1,454) against the probe's 558 at the same shape, and first-call TTFT
against context size is r = 0.005 (n=22). The split by in-flight class
(inferred from spans; the ledger has no concurrency column,
gateway/ledger.py:33-57; `tags.burst` is a real column) puts nothing,
recall.write and mind.intent all near 1,450 ms, and only appraiser
concurrent with mind.intent higher (1,937 ms, 6 of 23), an outlier
mechanism for its own later item. The yield window claim is true in
code (the hold opens at the first non-empty assistant_delta,
driven.py:345, app.py:1781, hold.py:137; closes at audio.end or a
terminal; submission aborts only what is already out, engine.py:658)
but with contention refuted, opening it earlier is not predicted to
buy anything, so Part E's hold-window branch is withdrawn. Three
explanations are eliminated by measurement: the engine's floor at
this shape, the gateway's code, contention. About 905 ms lives where
the probe did not reproduce and the ledger does not name.

**Part E as it now stands:** two families that want opposite fixes:
(A) inside the engine, these calls really take about 1.4 s and the
probe differed somewhere that matters; (B) inside the brain's process,
the engine is fast and the live process observes the first delta late,
which a probe in a fresh process cannot see. In order: the ledger's
free columns on tonight's first calls (cached_tokens over
prompt_tokens, prefix_id, reasoning_tokens; a live first call missing
its prefix would explain about 900 ms by itself at block 800, results
41); the live-versus-probe request body diff; then the discriminator
that needs no robot: the same call inside the live brain process on a
bench session through the live gateway's own endpoint, ten calls, read
from the live ledger's ttft_ms with burst 1. Near 0.55 s is family A;
near 1.4 s is family B, whose next read is a stamp at the HTTP client's
first byte beside the first assistant_delta delivered, and an
event-loop lag instrument on health, published at the gate as its own
item. The numbers choose; the results say which.

## Correction, 2026-09-18 22:40Z: family A, by the ledger's own pairing; the mechanism is uncached tokens in the region rebuilt every turn

The discriminator was already in the ledger: `run_id` pairs a turn's
burst 1 and burst 2 seconds apart in one process, loop and audio
path; n=41 paired turns, burst 1 p50 1,445 ms, burst 2 p50 337 ms,
paired delta 1,107 ms. A process-side stall would land on both; it
lands on one. The family B instruments are withheld. Two of the
worker's earlier numbers corrected by it: TTFT against context size
(r = 0.005) was the wrong column, TTFT against uncached tokens
(prompt_tokens − cached_tokens) is r = 0.795 over n=158 first calls
since 2026-09-06 (against 0.309 for prompt_tokens); and B.0's 558 ms
is not the engine's floor, the probe carrying about 30 uncached
tokens and reading 221 ms slower than live continuations at 149. The
mechanism: the aligned bootstrap is sealed at 12,000 tokens but the
history region above it is rebuilt every turn, so a live first call
carries 766 to 1,612 uncached tokens (p50 1,084) where the probe
carried 30; two disjoint populations give the same slope (burst 1
0.975 ms per token, n=10; burst 2 0.888, n=35), and about 1,050 extra
uncached tokens at 0.9 ms is the gap. The cache is present
(cached over prompt 0.904 to 0.956), not missing; reasoning_tokens 0
on every row. Instrument defect for its own item: the abort at the
first clause (turn/engine.py:2524) forestalls the usage delta, so
prompt_tokens and cached_tokens are NULL on 32 of 37 first-call rows
tonight, the ledger blind on 86 percent of the population Ryan feels.
A confirming sweep runs with no restart and no live turn: the 12,000
prefix byte-identical, uncached in {30, 400, 800, 1200, 1600}, 6 to 8
calls a point, prediction fixed in advance at about 0.9 ms per
uncached token reaching about 1.4 s near 1,100; flat near 560 means
the slope is a confound and family A is not established.

**Part E's outcome, and Part F added.** If the sweep confirms, the fix
is context assembly, not the event loop, and it is what Ryan asked for
on 2026-09-18 ("can we proactively keep the cache warm and updated
with changes, so that actual speech never has a cache miss?"): not
warming harder, aligning what gets rebuilt. Part F, in order: (1) two
consecutive first-call prompts of his turns diffed byte for byte, each
region above the seal classed as appended or re-rendered, the first
differing byte located, the uncached cost of appending alone against
re-rendering; (2) the fix designed in one paragraph from that read:
stable prefix, then append-only history byte-stable between turns
and padded to 800-token blocks, then the volatile tail last, named as
a change to context assembly and the prefix aligner with any effect
on the model gateway contract; (3) the ledger's usage blindness fixed
first (continuous usage in the stream, or the first chunk's
prompt_tokens_details under the flag already on the launch line,
whichever the engine honours), so the fix can be measured on the
population that matters; (4) the fix published at the gate as its own
announced restart, uncached tokens and first-call TTFT on his turns
before and after, and his word on the first word. If the sweep stays
flat, stop at (1).

## Correction, 2026-09-18 22:50Z: the sweep and Part F are in; the cause is the fold, not a region rebuilt every turn

The sweep, with uncached verified against the engine's own prefix
cache counters on every call (35 of 35 clean, block 800 confirmed):
TTFT = 220 + 0.586 × uncached tokens, r = 0.957, over 65 to 1,200
uncached (flat and bimodal above), so uncached is the dominant term
on a 230 ms floor and not the whole of the 1,463; the earlier 0.9 ms
per token and the probe's "30 uncached" were both wrong (the probe
carried 560 and sits on the fit). Part F, from cached_tokens as the
recorded first differing token (the prompt is stored nowhere,
turn/engine.py:3062, and one summary slot overwrites the earlier
blocks, so it is not reconstructable): the first differing byte is
in the history region on 12 of 12 first calls, never in the
bootstrap, prelude or tool specs; the history region is NOT rebuilt
every turn (cached reaches 20,800), and the brief above had that
wrong; the fold is the re-render: six today, each dropping
prompt_tokens 4,800 to 6,400 and resetting cached to 13,600, the
next first call paying most (22:42:24Z, uncached 1,886, TTFT 2,118
ms). The split: appending alone costs the open partial block, p50
280 tokens, about 250 ms, irreducible; whole blocks re-prefilled
after a fold average 1,067 tokens, about 960 ms, which is the prize
and the 1,463 to 337 gap; continuations miss zero whole blocks on
all 35. Held back as not established: cached_tokens below the
preceding warm's floor on 6 of 12 first calls (warm-to-turn byte
divergence or KV eviction under the live sweep; one instrument).
Part G outstanding: whether the seal's 500-token overhang past a
block boundary found on the bench prefix (app.py:2426, the tool block
absorbed into `_calibrate()`'s overhead) is real on the live path.
Part F (2), the design, waits on G and chooses among: (a) the warm
firing on the fold with the assembler's byte-identical output so the
fold's blocks are re-prefilled between turns (needs the divergence
settled); (b) the fold landing on a block boundary with the folded
summary sealed into the stable prefix at the next boundary; (c) the
seal aligned if G finds the overhang live. Each with the number it
is worth from the split.

## The design, 2026-09-18 23:08Z, from results 46 Parts G to J (aee3b2c); the word given for (1) and (2)

Part H: the warm does not diverge (one Assembler.build on one
instance; every differing field lands in the tail; a read_only turn
is the exception). Part I: the fold fires every 8 blocks of one turn
each, a constant sized for a 1,568-token block and a 65,536 context
where the block is 800 and the engine serves 131,072; cached length
is free (slope −0.003 ms per token, n=38, and Part J's warm at
29,600 cached reads 377 ms, below the 403 seen at 13,600 to 20,800;
cold prefill 0.448 ms per token at 30k, so the fit's fold costs are
conservative); the fold already reseals and warms; the loss is
retention, eviction the inferred cause. Part J: KV is not binding
(0 preemptions, 0 capacity waits over 15.3 h and 239 requests; one
session at 16 blocks is 7.5 percent of the pool, a single instrument);
a fold twice as large costs +1.4 s measured on a call that fires half
as often, amortised 122 to 61 ms a turn. Three independent changes
in order, each with its number: (1) tokenizer.py:151, the calibration
probe against a like body so the wrapper cost reads 10 not 2,106,
496 tokens or about 291 ms on every first call, with the audit of
absolute readers of count(); (2) BRAIN_HISTORY_MAX_BLOCKS 8 to 16,
config only, restoring the 12,544 tokens the docstring meant, 16 not
24 because 24 is 3,700 tokens past the measured probe; it halves how
often a first call pays the 960 ms and the 2,118 ms tail; (3) the
warm fired when the engine's counters say the prefix is cold while a
voice session is open, Ryan's request in his words, about 220 ms of
engine time at the floor, after its instrument. Two instruments
ordered with (1) and (2) in one restart: usage on burst 1 (30 of 34
first calls report none) and a hash of the rendered system message
on both paths. The honest target: a first call near 700 to 800 ms
(the open partial block of about 280 tokens on a 230 ms floor), not
a continuation's 337. The read after: uncached tokens and first-call
TTFT on Ryan's next 20 first calls against 1,084 and 1,463, the fold
count over the evening, and his word on the first word.

## Part A: the read before the code

1. A table of every mark in `_ANCHOR_ORDER` and `_CHAIN`: its writer
   (file:line) and which socket writes it, or "no writer"; the reader
   for each; where the two rows are joined today (results 44 joined on
   `anchor_ts`) and what key each row carries for the run.
2. What the 1,079 ms is made of, as far as existing marks and logs
   allow before any new mark: the ingest's final to the turn's
   submission (the gate's admission, the fixups, the name gate, the
   rest gate), submission to the engine's ack, the ack to the first
   token (the gateway's `ttft_ms`, which includes the prefix warm and
   the engine's queue), with the journal lines for two of the 18
   turns quoted with stamps. Estimates are named as estimates.
3. The earlier numbers, side by side: every end-to-end or partial
   latency median recorded in `docs/results/` before tonight (results
   09's "end of speech to first audio", task 12's, task 21's live
   verification, task 26's ten-turn arm, task 28 Part F, task 34, task
   39's audio window) with the span each measured, the engine and load
   state of its hour, and the same span from tonight's 18 turns, so
   Ryan's recollection of an earlier figure under 1.5 s is matched to
   the span it was and the difference is a number with a cause, not an
   impression. The record's own figures (added 22:06Z): results
   28 Part E, `eos -> first audio` p50 1.597 s aligned (p90 3.033) on the
   ten-turn harness arm and 2.528 s on Ryan's own turns that hour
   (results 28's table, [C]); results 21, 1.705 s harness; task 15 [A],
   his own spoken turns 2.863 s p50 with TTFT 0.609 s; task 19 [B],
   TTFT 0.866 s. Tonight about 3.76 s on his own turns (3,838 less the
   79 ms link) with TTFT 951 ms. The like-for-like table is his own
   turns then and now, harness then, TTFT then and now, each hour's
   engine state beside it (perception's GPU share, results 41; the
   twelve ambient consumers and their cold starts, results 44; the
   scheduler flags; the prefix alignment), so the growth since task 28
   gets its candidates ranked by the numbers.

## Part B: the chain as one row per turn

1. One record per turn keyed by `run_id`, assembled from both sockets:
   `speech_end`/`commit`/`final` from the mic socket; `submit` written
   at the point the turn is handed to the engine (a new writer, one
   constant); `ack`; `first_token` carried from the model gateway's
   own measurement into the turn's marks (one span, one table);
   `first_delta`, `queued`, `floor`, `attach`, `first_clause`,
   `first_audio`, `first_heard` from the driven socket. Every key one
   constant shared by writer and reader; a reader whose key has no
   writer is a test failure, not a null.
2. The driven row's synthesised `eos` retired or renamed so nothing can
   quote it as turn-end; the turn's `eos` is the mic socket's.
3. The joined turn-end-to-first-heard computed in one place and put on
   `/health` as the session's last value and a rolling median over the
   last 20 turns, so the number Ryan feels is readable without a join.
4. A `body.turn_chain` (or as `row_keys` decides) ledger row per turn
   with every segment, replacing the hand join; the per-socket rows
   stay as they are.

## Part C: tests seen to fail

A chain built from marks on two fake sockets yields the joined span and
each segment; a key with no writer fails; the synthesised anchor is not
reported under the `eos` name; the health median over a fixed list.

## Part D: the read on Ryan's next turns

1. Publish at the quiet gate as its own announced restart.
2. Over his next 20 voice turns: results 44's table re-run with every
   segment measured and its mark pair, the largest segment named, the
   distribution of the former dark span split into its parts from B.1,
   and a one-paragraph statement of what the next brief should attack
   (the queue, the warm, the first clause, the TTS) with the number
   that says so. The `eos_to_first_partial_ms` negative value stated as
   correct where it appears.
3. Ryan's one judgement, asked once, unchanged from tonight: does the
   first word come sooner than yesterday.

## Out of scope

Any latency tuning; the mid-clause interpolation (results 44, 1 of 12,
word timing from the TTS, a gx10-2 read for a later brief); the
reasoning budget (deferred); the STT itself.

## Rules

CLAUDE.md's, all. A restart is a publish at the quiet gate with the
tree read in the same call; every count with its query; every check
seen to fail; a reader and a writer share the key as one constant;
tests that share a harness are not coverage of the paths it does not
drive (the two-socket chain is tested from two sockets); one line to
the planning session per push meant for Ryan. Part A's clock: 23:00Z
for the read committed, or the blocker; B to D at the quiet gate's
pace with a line per part.
