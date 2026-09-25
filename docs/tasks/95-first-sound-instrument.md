# Task 95: the end-to-end first-sound instrument (gx10-2 builds, gx10-1 reads and publishes)

Written 2026-09-24 by the planning session from the turn-latency
architecture draft's recommended step 2 (`docs/tasks/drafts/
turn-latency-architecture.md`, the table row "Build the end-to-end
first-sound instrument"; results 69 B.1 marks eos to first heard "NOT
PRODUCED"). Ryan, 2026-09-24 07:3xZ: "The end-to-end first-sound
instrument seems valuable for gx10-2."

## Why

Every latency change of the last week has been judged by a leg (eos to
commit, TTFT, clause to first byte, the Pi's buffer) and the sum of legs
is marked inferred. The one number Ryan feels, from the moment he stops
talking to the moment the robot's first sound leaves the speaker, has no
instrument on this engine: the ledger field `eos_to_first_heard_ms`
exists in the marks chain (`brain/src/brain/gateway_voice/marks.py:153`,
`("eos_to_first_heard_ms", "eos", FIRST_HEARD)`) but results 69 found
`marks_ms.eos` NULL on all 9,896 rows, and `playback.py:431` records the
field reading −11,746 ms on the best reply from a stamp fault. Since then
task 82/83 added a `speech_end`-anchored marks row (the 05:57:48Z reading
of `eos_to_commit_ms` 511.977 sits on it) and body 0.8.3/0.8.4 gave the
Pi's `playback` frame `first_speech_sample` and the brain a `first_heard`
mark (`docs/contracts/body-protocol-v2.md:120-126`). The pieces may
already meet; nobody has read whether they do.

## Part A: the read (gx10-1, small, before anything is built)

A.1. On Ryan's turns since the `speech_end` anchor went live (its restart
time from the handoff), by `session_id='reachy'` only: how many turns
have `eos_to_first_heard_ms` populated, its p50/p90/max and min (a
negative or a value under 300 ms is the stamp fault, not a fast robot),
and beside it the legs the ledger already carries for the same turns
(eos→commit, commit→final, final→request 1, TTFT, first token→first
clause, clause→first byte, first byte→first heard). Query beside every
count; keys selected by name; no text. If the field is populated and
sane, Part B is a script, not a fix; if it is NULL or wrong, A.1 says
which mark is missing or misplaced, by file:line.

## Part B: the instrument (gx10-2, in the repo, disjoint from 91 and 94)

B.1. Anchor: `eos` is the VAD's `speech_end` on the brain's clock (the
stamp the 0.5 s wait counts from), never a later mark. End: the Pi's
`playback` frame carrying `first_speech_sample`, stamped on the BRAIN's
clock at the frame's arrival (one link latency of bias, stated; the two
boxes' clocks are skewed and the Pi is BST, so a Pi-clock stamp is never
subtracted from a brain-clock one). The field is written once per reply
on the reply's own row; a reply with no `playback` frame (cancelled,
silent) writes the field NULL with the reason in the row it already
carries, never 0.

B.2. The per-turn leg table as a script under `bench/95/`: for each of
Ryan's turns, the seven legs above plus the total, grouped by
`session_id` with bench sessions excluded before anything is counted; a
reconciliation column (sum of legs minus total, which should be within
the link's bias) so a displaced leg is seen; output as a table with n,
p50, p90, max per leg and the query that produced it. `turn_cut`'s
post-window is extended past 0.5 s as the draft names (in-flight §5) so
the cut rows join.

B.3. Tests on the sequence, each seen to fail first: (1) speech_end
stamped, a reply with a playback frame: the field equals arrival minus
speech_end; (2) a cancelled reply with no frame: NULL, not 0; (3) two
replies in flight (a barge and a new turn): each field on its own row;
(4) a frame arriving before speech_end (impossible in production, the
stamp fault's shape): refused and logged, never a negative.

B.4. Scope: `marks.py`, `playback.py`, `bench/95/`, tests under
`tests/`; NOT `session.py` (task 91 holds it) and NOT `gateway/types.py`,
`gateway/gateway.py`, `turn/engine.py` (task 94 holds them). If the
change needs a line in `session.py`, stop and say so; it waits for 91's
hand-back. One commit, hash to the planning session; gx10-1 publishes at
its next gated restart and runs B.2 on Ryan's next turns.

## Part D: `first_partial` negative (2026-09-25 05:48Z, from gx10-1's read, cfd78c33)

`first_partial` is negative on four of the last five `speech_end` rows
(-337.9, -457.8, -1,360.4, -910.9 ms against +436.2 on 7551): a partial
arriving before the end of the speech it is anchored to. Not the
`_audio_run_id` fault; its own question, now the majority case. D.1
(gx10-1, read): which anchor and which partial the field pairs (the first
partial of the utterance, which SHOULD precede speech_end, or the first
after it); whether the sign is the definition (a partial before
speech_end is the streaming STT working) or a pairing fault; against
results 82's partial-lag work. D.2: the field's definition written into
marks.py beside the mark, and the reader's rule for its sign, in the
same change as Part B, or the field dropped if it measures nothing.

TTS confirmed over the link at 05:46:52Z with five real syntheses since
the 05:42:42Z serve point at clause-to-first-byte 724.3 / 643.1 / 682.3
/ 607.5 / 583.7 ms, on results 95 A's leg 6 (p50 592.1, p90 641.3); the
Pi's playback leg unchanged (65.7 to 101.4 ms). 3f3c0f41.

## Part D answered (2026-09-25 06:02Z, gx10-1, 7cd620be): the sign is the definition

Negative `first_partial` is the DEFINITION, not a fault: `session.py:
1600-1602` stamps it on the first partial of THIS utterance, which
normally arrives while he is still speaking. Decided three ways:
spearman(leg, words) -0.855, -290 ms a word, median monotone from +607.6
ms at 0 words to -3,224.4 at 15; 0 of 4,123 rows show the carry-over
signature; the guard against carry-over is in the source. gx10-1's
"now the majority case" retracted: it has been the majority every day
the instrument has existed (74.7 to 92.8 percent), and the one positive
row is a 2-word turn, not a diarization follow-on. Results 44:803 had
said so in terms; two results files re-misdiagnosed it in one night
because the definition was never beside the mark. D.2 stands as ruled:
the definition written beside the writer (done in 7cd620be), the field
kept; four bench readers read it, nothing in brain/ or tests/ does. Both
results files carry dated corrections.

## Parts B and C built (2026-09-25 06:11Z, gx10-2, 61607927); rulings

make test 6,140 / 0, lint clean. Tests seen to fail first, graded: the two
on existing behaviour fail on the assertion (`'run-bbbb' != 'run-bbbb'`,
`'first_heard' != 'first_heard'`), both defects demonstrated; the three on
new code fail on ImportError, weaker, said so. (1) `session.py:4020` now
`_turn_run_id` alone. (2) DEPARTURE ACCEPTED as the intent: `first_heard`
is excluded from anchor candidacy entirely (ordered lookup and the
min(present) fallback), because ordering it last still lets it win when
it is the only mark present and the 15 zeros return. (3) The reader
`marks.first_heard_ms(row)`: anchor must be `speech_end` first, the 300
ms floor second; the floor also excludes the self-anchored zeros already
in the store, so the historical column cleans without a migration. Part
C: `stt_final` (the engine's final, setdefault), `turn_built`,
`request_sent`, four spans with `stt_final_to_request_sent_ms` so the
thirds reconcile with the whole; `request_sent` is the submit call
returning, not the byte on the wire, written in the mark's comment.
`test_turn_marks.py`'s exhaustive set updated, not loosened, with an
ordering assertion on a driven turn. A concurrent stash during a
background test run produced a "6 failed" describing no tree; discarded
and re-run alone, recorded.

ITEM (4) NOT DONE, rightly: the only per-STT row is `build_diarization_row`
(marks.py:275), per SESSION not per turn, so a run_id there would name
one of many runs; and e7355b59 was not on origin to read which row was
meant. RULED: gx10-1 names the row it joined on `socket_id` in results
95 when it lands B and C; if that row is per-session, item (4) is STRUCK
and the join stays `socket_id` plus time with that said in the reader;
if per-turn, gx10-2 adds the key then. Nobody guesses.

LANDING: gx10-1 pulls 61607927 into its worktree, green, then the gated
restart (the quiet rule), and the 24 h read against the 3,134.6 ms p50
with the anchor named on every row.

## B and C LIVE (2026-09-25 06:21Z, gx10-1): restart 06:20:04Z, child 2904876; B.5 added

HEAD 91852549, tree clean, gate open on four clauses, 1,887 s since his
05:48:35Z turn; whole tree 6,171 passed with 61607927 in it. The 24 h
read starts from this restart against the 3,134.6 ms p50, bucketed by
anchor, never pooled; whether B's fix writes a correct `first_heard` on a
real turn is unconfirmed until his next turn (no turn driven). The 58-token
reseal REPRODUCED exactly on the second restart (`17508 -> 17600, slack
58`), so it is where the reseal path lands from this conversation's size,
not a transient; task 96 B has its first two samples.

THE JOIN ROW: PER-SESSION. One `socket_id` (7c8e29f4) carried 24
`turn_marks` rows (11 `speech_end`, 11 `attach`) across 20 minutes; item
(4) as written is STRUCK. The reader's contract is `socket_id` plus time,
with its failure mode written in: a turn that produced no reply, or two,
shifts every later pairing on that socket by one, and every leg after it
is wrong while looking plausible; tonight's 21 pairs were 1:1 so the p50
stands; a session with a declined reply would not announce itself.

B.5 (gx10-2, small, RULED): the join made CHECKABLE, not merely possible.
The `speech_end` row cannot carry a run_id (no run exists at speech_end);
the `attach` row can carry the identity of the utterance it answers. The
gateway, which knows which committed utterance produced the run, writes
on the `attach` row the `speech_end` mark's timestamp (or the mark row's
id) it consumed; the reader joins by that key and falls back to
`socket_id` plus time only when the key is absent, saying so on the row
(`join='key'` / `join='time'`). Tests on the sequence, seen to fail first:
an unanswered utterance between two answered ones (the time join must be
shown wrong and the key join right); a socket rotation mid-turn. Lands at
a later gated restart; the 24 h read continues meanwhile on the time join
with its caveat.

## B.6 (ruled 2026-09-25 16:56Z): compute the true leg

`eos_to_first_heard_ms` on the reply row is attach-anchored, not
eos-anchored (`_ANCHOR_ORDER`), so it understates the end-of-utterance to
first-sound leg by ~1.4 s (attach-anchored 1,381 / 1,460 ms against the
true 2,813 / 2,858 on 7582 / 7584); all values positive, the negative
regression not recurring. The `speech_end_key` join (B.5) exists and
nothing computes the true leg with it. B.6 (gx10-2, small): the reader
computes and the reply row carries the speech_end-anchored leg by the key
join, labelled by anchor, with a test on the two-row shape seen to fail
first; the attach-anchored value stays under its own name. Lands at a
later gated restart.

## Hazards

No store on gx10-2: the read is gx10-1's; the code is tested with
fixtures. Nothing of Ryan's: the script prints legs and counts, never
text. Cross-box stamps are never subtracted (CLAUDE.md's clock rule).
The field's first live values are read against the legs' sum before they
are believed (a total that disagrees with its parts by more than the
link's bias is the instrument, not the robot).

## Record

`docs/results/95-first-sound-instrument.md` (gx10-2 Part B; gx10-1
Part A and the first live table as dated sections); the total becomes
the first line of `docs/rules/turn-latency-invariants.md`'s baseline.

## Amendment 2026-09-24 08:2xZ: item 3 deferred

Part B items 1, 2 and 4 landed (f22a5c22, live 08:12Z). Item 3 (the
missing legs) is deferred: gx10-2 read that `FIRST_HEARD` is set only when
the method f22a5c22 fixed returns a stamp (`session.py:3719`), so the
legless rows Part A counted were the rows wrongly given a stamp; after
the fix they stop carrying the field, and the genuine rows already carry
the audio legs. gx10-1 re-reads after a day of Ryan's turns (rows with
the field, negatives, legs on the survivors, and whether STT-path and
reply-path marks ever split across two rows given `_finish_turn`
clearing `self.marks` at `:3916`); item 3 is written then against a
real target, or closed.

## Amendment 2026-09-24 08:2xZ: task 90 D.5 for gx10-2 (placed here for the queue)

The preoccupation held-out 3/3 was one wording's result. D.5: three
paraphrased variants of the twelve held-out bundles (same facts, same
ids, different sentences; invented as before), run once each at
temperature 0 with the landed prompt and the resolving gate on, scored
by the corrected `resolved_clean`; the hard line holds if all three
variants read 3/3 on the resolved bundles, and the result is stated as
"3 of 3 wordings" or "k of 3". Same stand-in recipe; results 90 gains a
dated D.5 section.

## Part A answered, Part B re-ruled (2026-09-25 05:40Z, results 95 at e7355b59)

NEITHER BRANCH OF THE BRIEF. The mark is misplaced at `session.py:4020`,
which falls back to `_audio_run_id`, the id `_finish_turn` keeps past the
row, so the row is written with the instant the robot LAST spoke; the
file warns about that attribute at `:3529`. Proven 19 of 19 against the
previous `attach` row, under 2 ms. The 300 ms sanity check fires and is
not sufficient: of 66 populated rows, 20 negative, 15 exactly 0.000
(`first_heard` absent from `_ANCHOR_ORDER`, so it anchors on itself, a
tautology rendered as a measurement), 31 at or above 300 ms and 0 of
those `speech_end`-anchored (attach -> first_heard under an `eos_` name);
the filter that catches them is the ANCHOR, not the magnitude; with
`speech_end` required, usable readings are zero. Reconstructed across the
two rows the marks split over (joined on `socket_id`; the STT row's
`run_id` is JSON null on 21 of 21): eos -> first heard p50 3,134.6 ms,
range 2.6 to 4.8 s, the first number on this box that matches Ryan's
"2 to 4 seconds" (results 44), while the field reads -15.7 s. An
unclaimed ~690 ms sits between the STT final and the request leaving
the brain, measured by nothing and larger than TTFT.

RULED: B.4's scope bar LIFTS for `session.py`; Part B is the fix, not a
script. (1) The mark is taken on the CURRENT run (the id in hand at the
playback frame, never `_audio_run_id`), and the STT row's `run_id` is
written so the join needs no `socket_id` reconstruction. (2) `first_heard`
enters `_ANCHOR_ORDER` behind `speech_end`, so it can never be its own
anchor, and the reader REFUSES a value whose anchor is not `speech_end`
(the anchor is the filter; the 300 ms floor stays as a second line, never
the first). (3) Tests on the sequence, each seen to fail first: the
previous run's id present and a new turn's frame arriving (the :4020
shape); `first_heard` with no `speech_end` on the row (must refuse, not
read 0); the two-row split (must join by run_id). (4) NEW Part C, the
~690 ms: three marks on the brain's clock (STT final received; turn
assembled; request written to the socket), on the same row, no text,
so the gap is decomposed before anyone proposes a fix for it. gx10-2
builds Parts B and C in the repo from this section (repo-only work; the
tests run there); gx10-1 lands them at a gated restart and takes the
first 24 h read, publishing the leg table with the anchor named on every
row. The 3,134.6 ms p50 is the baseline the read is judged against.
