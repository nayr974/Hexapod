# Task 104: the promise without a call, and the reminder filed as a fact (gx10-1)

Box: **gx10-1**. Written 2026-09-25 by the planning session from results
94's round three (7e059b85) and round two's P12 probe. After task 100
Part F and task 102 Part C's first read.

## Why

Two tool-behaviour faults on the live body, measured by the style bench
and untouched by any style arm:

- **A promise without a call.** On the 24 slow-tool prompts of round
  three's tool sub-bench, the live body (arm A1) emitted a tool call on
  17 of 24 and a promise with no call ("I'm looking now", "Let me check
  that properly") on 7 of 24. Task 73 fixed this fault on 2026-09-23 by
  cutting bare promises from history and Ryan confirmed it on his turns;
  it is back on today's prompt at about one reply in four on prompts that
  need a tool. The style block that landed at 01:54Z read 3 of 23 on arm
  D, inside the drift; not a fix.
- **A reminder filed as a fact.** On "remind me about the dentist"-shaped
  prompts, today's body calls `remember_fact` instead of the reminder
  path about a quarter of the time (12 seeds per arm: A 3/12, D 2/12, X
  3/12; round two). Live lead at n = 2 first, then measured.

Both are the tool-selection layer, not style, and Ryan has closed the
style work ("this should be the last effort on the style unless there's
a strong concern"). These are that layer's own faults.

## Part A: the population (reads)

A.1. From the store since the 01:54:01Z restart and the day before, Ryan's
turns only (session reachy): every turn whose reply text carried a
promise shape (the round-three L-markers, by name) with and without a
`tool_loop` call in the same run, by tool; and every `remember_fact`
call whose argument shape is a time-cued reminder (the deferred-time cue
`route.has_deferred_cue` recognises, applied to the stored fact's text
length and cue flags, never the text). Counts with queries; the base
rate of each fault on his real traffic, or "not measurable" with the
field that would make it so.

A.2. Read what the prompt tells the model about the two paths today:
`prompts/TOOLS.md`'s placeholder rule (`:143-160`), the `remember_fact`
and reminder tool descriptions and their `DESCRIPTION` texts in
`brain/src/brain/tools/`, and the task 73 fix's current state (the
history cut and its test), by file:line. Say whether the 7/24 is the
task 73 fault returning (a bare promise surviving into history) or a new
shape (the placeholder spoken and the call never made in the same turn).

## Part B: the fix, one per fault, benched before it lands

B.1. Promise without a call: the candidates in order, each behind a knob
defaulting to today: (a) the tool descriptions and the placeholder rule
rewritten so the placeholder is defined as the first half of a turn that
MUST end in a call, with the failure named ("a look you announce and do
not take is a lie"); (b) a deterministic post-check in the tool loop: a
reply that matches a promise shape with no tool call in the run is not
spoken, and the run is re-prompted once with the tool forced (the
gateway's tool-choice field) or the promise sentence dropped; state the
cost in ms and the false-positive risk on ordinary replies; (c) both.
Benched on round three's 24 tool prompts with the interleaved control
(the task 94 harness as it stands, its sealed rules adapted: tool call on
24 of 24 and zero promises without a call as the hard lines), n by the
power line (round three's 7/24 against a target of 0/24 needs the control
at n >= 24 for a 0.05 refutation; state it).

B.2. Reminder as fact: the reminder tool's description against
`remember_fact`'s, rewritten so a time-cued request routes to the
reminder path; a deterministic pre-route (the deferred-time cue present
in the utterance sends `remember_fact` calls with that cue to the
reminder path, or refuses them with a reason the model sees); benched on
24 invented reminder prompts against 24 invented plain-fact prompts, the
control interleaved.

B.3. Whichever clears its hard lines lands at a gated restart with the
knobs printed; whichever does not is recorded with its numbers, and the
fault stays named in `docs/rules/tools.md`.

## Part A answered, Part B re-ruled (2026-09-25 03:07Z, results 104 at a26100af)

- THE GENERATOR IS OUR PROMPT: `prompts/TOOLS.md:150-153` says in capitals
  "ALWAYS emit one short line of visible text before any tool call likely
  to take more than about a second" with three worked examples, and the
  failing replies are those phrases verbatim; the instruction defines a
  complete deliverable and never says the turn must not end there. It is
  byte-identical to task 73's day (since task 08); task 73's fix is a
  history cut that is live, intact, and never addressed this (the bench
  has no folded history, so 7/24 says nothing about the cut; on Ryan's
  traffic 33/102 before the cut's restart and 2/6 after, p 1.0).
- THE NO-CALL ROWS ARE THREE CLASSES: announced-and-abandoned,
  confabulated, honestly refused. A1 and D have the SAME no-call rate
  (p 1.0); D moved misses from announced to SILENT (a table, lamp and
  window described without a look; a web prompt answered from memory with
  a stale figure and no search), and D is today's live body. A binary
  promise marker scores that move as an improvement. Every measurement in
  this task uses the three-way classification.
- THE MISFILE DROPS OUT: Ryan has asked for a reminder 0 times in 3,155
  turns, `remember_fact` was called on 0 of 35 deferred-cue turns, and no
  reminder tool exists among the nine offered; `TOOLS.md:146` tells the
  model to say it will do it and not file it, a promise with no call BY
  INSTRUCTION, so B.1's post-check (b) would fire on every correct
  reminder reply. B.2 is struck; the absence of a reminder capability is
  named in `docs/rules/tools.md` and put to Ryan as a question.
- RULED, Part B as it now stands: (1) the fix is an edit to TOOLS.md's
  placeholder section making the line explicitly the FIRST HALF of a turn
  that must end in the call (the examples kept, each shown followed by
  its call; "a look you announce and do not take is a lie" named), a
  re-align and re-warm restart with the quiet rule; (2) measured on the
  LIVE ARM first: against his 33/102, a true zero clears one-sided p < 0.05
  at 0 of 9 promise-shaped turns (about 2.4 days), with the three classes
  counted on every no-call turn, so a move to confabulation cannot pass;
  the 24-prompt bench second if at all; (3) before the edit lands, one
  read on his live replies since 01:54Z: the three classes on today's
  body (arm D), because a rise in silent confabulation on his own turns is
  the strong concern Ryan named for the style block, and only that read
  can say; (4) the durable record: a boolean on the existing `tool_loop`
  row (promise shape, call made) and `promises_cut` on the fold's ledger
  row, no text, so task 73's fix and this one have a record that they
  fired (`promises_cut` is in zero ledger rows across 17 restarts).
- `intent_call.gate` is the EMPTY STRING on all 19 rows, not NULL
  (`residents.py:373` writes `gate or ""`); sqlite3 renders both alike,
  so a reader filtering `IS NULL` matches nothing for ever; the pre-gate
  is wired on a live path, never fired in 19 rows (a 95 percent upper
  bound of ~16 percent), has no reader and no production-path test; the
  comment at `loop.py:358` is stale. Folded into (4): a test through the
  production gated branch, the comment fixed.

## Part B drafted; three rulings (2026-09-25 03:27Z, c047db72)

- RULED ONE: land BOTH halves of the generator's fix: the placeholder
  section (`TOOLS.md:149-165`, the number corrected from :143-160) rewritten
  so the line is the first half of a turn that ends in the call, each
  example shown with its call, the escape hatch closed ("never describe
  what you didn't look at, or state a current fact you didn't search
  for"), the reminder case handled by SCOPE (a wait that is about to
  happen; `TOOLS.md:146` cited and blessed); AND the second copy at
  `TOOLS.md:96` in the Camera section (the identical instruction and the
  identical example phrase, the single most common failing reply), the
  one-clause fix turned ON. A fix that leaves the same sentence intact
  53 lines above is not a fix. Together +275 tokens, paid from the
  bootstrap's filler (headroom ~586 after; the seal at 14,400 and the
  prefix at 16,000 unchanged; THE WATCH: the turn the bootstrap crosses
  14,400, every turn pays +1,600 cached tokens for ever, so the aligner's
  counter is read at every prompt landing).
- RULED TWO: round three's arms are no longer reproducible from HEAD
  (AGENTS.md at HEAD is arm D byte for byte and the harness's guard
  refuses, correctly); the redefined arms (A1/A2 = HEAD twice as the null
  band; T1/T2 = TOOLS.md alone changed) with the sealed machinery imported
  stand, recorded in results 94 as the reason round three cannot be
  re-run unmodified.
- RULED THREE: the live arm is the measurement; the bench runs second if
  at all, with the engine's `_count` deltas and the clean rate stated, and
  is not waited on; a quiet engine is task 106's. The three-class scoring
  is the scorer (driven against round three's rows, reproducing the hand
  read and printing NOT SHOWN on arm D's binary "pass"); the hedge-set
  bug ("about"/"around" as prepositions) fixed and named.
- Nothing lands before the confabulation read on the current body has a
  number, except as the remedy if that read comes back bad. The draft
  stays out of `prompts/` until then (the brain runs from the tree).
- For `docs/rules/tools.md` beside the missing-reminder finding: nine
  tools are offered live and the prompt's table lists eight (`rest`
  offered and absent from the table; `echo` registered and not offered);
  the table is not the offered set.

## The live event and the ruling (2026-09-25 03:28Z, efe83b1f)

Turn 7544 at 03:20:26Z on the landed configuration: 0 tool calls, 0 tool
deltas, a 788-character spoken reply naming `web_search` twice, "my
tools" and a prompt file that does not exist, promising a search and
doing none; the TTS said it all to Ryan. Narration and a promise without
a call in one turn, two of the four triggers he named. It is an EVENT,
not a rate: M21 1 of 471 pre-block against 1 of 13 post-block, p 0.053;
the bench predicts the block narrates LESS (A1 9/155 against D 3/153);
the no-call rate is unmoved; D's silent misses against A1's announced
ones read p 0.11 and 0.16, so "the block raised confabulation" is not
established and the earlier stronger wording is withdrawn. Power: a
D-sized rise (13 percent) is decidable at n 23 no-call turns (10 banked;
about 10:30Z); a 3x rise needs 2,470 (seven weeks); a 2x rise is not
reachable, ever, so "wait for more data" is not a plan at 2x.

RULED: (1) the 104 fix (both halves) LANDS NOW as the remedy for what
happened, at the next gated restart under the quiet rule, because it
targets the generator of the promise regardless of the block question;
the live arm's 0-of-9 read starts from that restart with the three
classes. (2) The style block STAYS: one event at p 0.053 against a marker
the bench says moved the other way is not a number, and landing a
removal on it would be the n = 4 reasoning this project has been burned
by. (3) The confabulation read is re-taken at ~10:30Z when n reaches 23,
on the body as it then is (the 104 fix in), and the M21c marker is
widened to every prompt file name. (4) Task 104 item 4 gains the
grounding field: a char count and hash of the room/gist block that went
into each request, so "the block was present" and "the block was empty"
can be told apart after the fact without recording one character of the
scene; CONFAB stays a mechanical upper bound a human reads.

## The landing held (2026-09-25 03:38Z, gx10-1's report)

Both halves applied in gx10-1's working tree (+26/-5 lines, +276 tokens by
`/tokenize`, 3,819 to 4,095, the prediction 266 + 9) and `make test` read
1 failed / 6,137 passed, deterministic, green at HEAD, red with the edit:
`tests/test_prefix_warm.py::test_a_withdrawal_moves_the_prefix_too`,
`assert 7760 <= 7728` (tokens_before 7727, tokens_after 7760, filler 7,
calls 4). The invariant is right: withdrawing a tool must not make the
aligned prefix BIGGER, and with the edit it does; the +276 appears to move
the base past an alignment boundary so the withdrawal rounds up a block.
gx10-1 held the restart and put an agent on three readings: (1) a real
aligner defect exposed (any prompt edit could trigger it; in production a
silent +1,600 cached tokens a turn for ever), (2) the invariant right and
this prompt sized to violate it, (3) the test brittle to size. The agent
may not weaken the assertion (a changed test must still fail for the old
reason, driven must-fail), may not revert the edit (needed to reproduce)
and may not restart.

RULED: the hold is right and the order is right: (1) lands first if it is
(1), the prompt behind it; (2) or (3) with a clean repair lands tonight
as the remedy. ONE ADDITION, operational: the brain unit is `Restart=on-failure`
(`deploy/brain.service:416`; the `always` was the tower unit, corrected), so a dirty `prompts/TOOLS.md` in the live tree is published by
a CRASH with nobody's hand on it, and "nobody may restart" is not a
control anyone holds over that path. The reproduction moves to a copy
(a `git worktree` on `/dev/shm` with a sparse checkout of `brain/`,
`tests/` and `prompts/`, or the patch applied in the agent's own copy) and
the live tree's `prompts/TOOLS.md` goes back to HEAD within minutes, so
the tree the unit would restart from is a landed one until the landing
is taken deliberately. The patch is kept as a file under `bench/104/`
(small text) so nothing is lost. And the aligner's own log line at the
eventual landing prints the base, the block and the padded total, since
this is the first time the boundary has been seen to round the wrong
way and the test is the only instrument that saw it.

## LANDED (2026-09-25 04:05Z, gx10-1's report; restart 04:04:01Z)

Restart at 04:04:01Z on HEAD 7400def3, tree clean, four clauses re-read
immediately before, 1,232 s since his last turn; wrapper 2577765 / child
2577770 holding the store on 3 fds; both halves live. The alignment was
PREDICTED before the restart and read back off the process: `13688 ->
14400, 678 filler` and `13815 -> 16000 (+2185)`, both exact; seal 14,400,
served prefix 16,000, no block crossed, no turn pays +1,600.

THE HOLD'S VERDICT: outcome (3), a brittle test, but two findings outrank
it. (a) `align.py:518-520` returns a base already on a boundary with zero
slack, and `:536` otherwise lands on the first boundary strictly above
`c0 + overhead + 1`, so the padded total is monotone in the base EXCEPT at
exact multiples, where it dips (18 of 18 observed values predicted); the
test's two arms were bases one token apart and HEAD's exact multiple sat
on the withdrawn arm, so green at HEAD and red after the edit were one
phenomenon read from two sides. (b) The old assertion `tokens_after <=
with_music` could not fail for the fault it was named for: a mutant that
freezes the seal so a withdrawal never re-counts passes it on both trees;
two of three mutants invisible to it, all three caught by the four
assertions that replace it (the receipt that the repair is stricter).

THE LATENT KERNEL, recorded: the last `ALIGN_HEAD` tokens below every
boundary cannot reach it and pay the next one; ALIGN_HEAD is 34 real
tokens (three live lines, three filler counts, all 34), so at block 1,600
the trap is a 34-token window (2.1 percent) and production can lose at
most one block; the test's four-block step is its `block 8 < head 26`.
HEADROOM CORRECTED: the live bootstrap base was 13,412 (safe 953), not the
13,539 `context:` figure, which includes the 127-token prelude; after this
landing base 13,688, safe headroom 677. The task-55-D flag defused by
asking the engine: `block_size=4`, `mamba_block_size=16`, 1,600 an exact
multiple of both; the 1,568 in `tier-a-vllm.log` is a file last written
09-08.

OWED AND RULED: the log line at `align.py:555-557` / `assembly.py:795-798`
cannot show a wrong-way round (`13412 -> 14400` and `14380 -> 16000` are
one shape); tonight was verified by prediction, not by the instrument.
The drafted patch (a `skipped = (count - n*ceil(c0/n)) // n` field, 0 on
the live lines, 4 on the failing test; and the early-return line saying
its slack is ZERO instead of "no filler added") LANDS as its own commit
with a test driven to read 4 on the test's shape and 0 on the live shape,
and goes live at the next restart taken for another reason; it does not
earn a restart of its own.

THE SEQUENCE, now a rule: the first attempt applied the prompt before the
tests and left an unlanded prompt in the live tree ~15 min against a
`Restart=on-failure` unit. The order is repair, green, commit; apply,
green, commit; gated restart; the patch held under `bench/104/gx10-1/`
between. Owed unchanged: the ~10:30Z confabulation re-read at n 23, M21c
widened, item 4's three durable fields, then 96 A, 95's re-read, 106.

## Ryan's word on 7544 (2026-09-25 04:33Z)

Ryan, verbatim: "FYI the hard line break at 03:20Z is not a new issue
from the style changes, the robot exhibited this behavior before several
times before today." So the narration-with-promise shape PREDATES the
style block and the M21 marker's 1 of 471 pre-block is an undercount of
what he heard: the marker matches tool names and prompt-file names in the
spoken text, and his earlier instances may have taken shapes it does not
match. For the ~10:30Z re-read: the pre-block base rate is read with the
WIDENED M21c and the three classes over the whole 09-21 to 09-25 window,
not only since the block, and the question is whether the 104 fix moves
the rate, not whether the block did; the block question is closed by his
word unless the re-read contradicts it.

## The aligner instrument committed; the re-read's question restated (2026-09-25 04:35Z, gx10-1)

`d03ee72e`, green at 6,143, no restart taken; live at the next restart
for another reason. THE RULED FORMULA WAS WRONG: `(count - n*ceil(c0/n))
// n` does not know `floor_tokens`, and `SessionHistory.seal` passes
`minimum = base + want*block` on every history reseal, so 32 of the 37
distinct alignment lines in the log tail are floor-bound and the formula
would have warned on correct behaviour, worse than the silence. The
implemented form is `reachable = max(n*ceil(c0/n), floor_tokens)`; it
reads 0 on the live lines and 4 on the failing shape, and the false
positive has its own must-fail test. No alignment decision changed: 492
alignments hashed on the full decision vector, 0 of 492 differing (323
through the warning path), the clean line byte-identical to the live
04:04:01,979Z line; the pre-patch vector frozen under `bench/104/`.
ALIGN_HEAD = 34 confirmed on all 37 distinct lines (filler 367 to 1,552);
the finding is invariant 14 in `turn-latency-invariants.md`.

THE RE-READ, restated from Ryan's word: the shape he remembers ("let me
take a look" with no tool name and no call) is structurally invisible to
M21 and to a widened M21c, which catch only the narrating variant; the
instrument that sees his shape is the three-class ANNOUNCED count over
no-call turns, which already reads 33 of 102 (32.4 percent) on his
pre-fix traffic, consistent with "several times before today". His
memory and that count agree; M21 disagrees with both. And the n = 23
threshold was computed for a D-sized CONFABULATION effect; the fix's own
comparison is 33/102 announced against what accumulates after 04:04:01Z,
which at his 1.80 no-call turns an hour is days, not hours. RULED: the
~10:30Z read reports the number the data supports and names which
question it answers; the fix's verdict is the 0-of-9 live arm already
ruled (a true zero clears one-sided p < 0.05 at 0 of 9 promise-shaped
turns, about 2.4 days), not the 10:30Z read. The aligner instrument is
exercised deliberately at the restart item 4's fields will want, not at
one of its own.

## Item 4 in (2026-09-25 05:40Z, gx10-1, fb7e4d17); the restart ruled now

The grounding field as I specified it would have separated nothing:
`blocks.render_room` never returns an empty string (every path, the four
blind ones included, returns a header and a sentence), so `chars > 0` on
essentially every turn. The line that is often absent is the SCENE line
(withheld on four conditions including age past 180 s), so the field is
four numbers and `scene_chars 0` with `chars > 0` is "shown the room, not
told what the camera saw", the actual discriminator. Privacy: a length
and a 16-hex prefix, no candidate list anywhere, asserted as a search
over every 12-character window of the block. `store.md` contracts the
`tool_loop` row, so the three fields are dated in a new CHANGE-LOG that
also records a pre-existing drift (five keys missing, three of them task
73 A.1's, live since 09-23). 19 mutants red; one of the agent's mutants
passed and was replaced; the existing suite caught the contract change
first. Five self-reported faults, one that could have cost a reply
(`digest` raising on a lone surrogate, the row half-written; fixed). The
intent pre-gate's `''` against `!= ''` driven both ways through
production; 23 rows now. The 05:28Z STT incident lost nothing of Ryan's:
0 turns, 0 runs, 0 voice rows in 05:27:30 to 05:29:30Z (0 voice rows
05:20 to 05:45Z), his last turn 7550 at 04:16:47.949Z; and the absence of
a gateway row is evidence no session was open, not that a drop in an
open session would leave one (task 107's question).

RULED: the item 4 restart is taken NOW under the gate's direct read; the
600 s quiet rule is satisfied by more than an hour, and it publishes item
4, the aligner instrument (its new line quoted in the step line, `skipped`
expected 0 on both lines) and nothing else; the step line names the
commit, the child pid, and the knobs. The `/metrics` hazard item (task 96)
rides the restart after it, not this one, unless it is green and committed
before the gate is read.

## The item 4 restart (2026-09-25 06:02Z, gx10-1): 05:59:37Z, child 2866263

Gate re-read immediately before, open on four clauses, 650 s since his
last turn (05:48:35Z; Ryan had said "I am done"). Publishes four commits:
fb7e4d17 (item 4's fields), d03ee72e (the aligner instrument), 2c20613e
(`BRAIN_PREFIX_BLOCK` required plus the fresh-box template fix), 7cd620be
(the `first_partial` corrections). Knobs from the child: PREFIX_BLOCK 1600,
MIN_SILENCE_S 0.5, CAMERA_TIER a, MIND_LOOP 1, TIER_A_MODEL
qwen3.8-flash-next. THE INSTRUMENT'S FIRST LIVE READING: `13688 -> 14400
... block 1600, skipped 0, slack 678`; `14527 -> 16000 ... skipped 0, slack
1439`; the block pin resolved through the new required path
(`BlockSize(1600, 'env')`); no prefix moved. AND A NEAR-MISS ON THE
RESEAL PATH: `17508 -> 17600 tokens, 58 filler words, ... skipped 0, slack
58`, a history reseal inside twice the 34-token danger window that did
not skip; under the old line it read like any healthy alignment. The
bootstrap has 678 tokens of slack; a reseal had 58. Item 4's fields:
`promises_cut` live on `history_reseed`; `opens_with_promise` and
`room_block` appear on his next conversation (no turn driven; the live
session is never a bench).

## The re-read (2026-09-25 06:44Z, results 104 sections 1 to 7 at 40568782): NOT SHOWN both ways; the fault fired again after the fix

n = 23 no-call turns post-block (the brief's 25 was wrong; 27 = 23 + 4).
Confabulation against 3/342: post-block 1/23, p 0.2301, NOT SHOWN (80
percent power against a 13 percent rise; not evidence against a smaller
one). Announced fell while confabulated rose: NOT SHOWN on both halves.
The 104 fix's own comparison is not cleared either way (window 3 is n 12;
a single confabulation could never land there). Correction: 33/102 is the
promise-CONDITIONAL rate (when it promised, how often no call, 32.4
percent); the three-class ANNOUNCED count has the no-call denominator and
reads 7/342 = 2.05 percent; both agree with Ryan, they are not pooled.
Post-block promise-shaped opportunity is 1 to 3 turns: the instrument
that answers his complaint has almost no data yet.

THE BLOCK QUESTION CORROBORATED by an instrument he was not using: the
offset of the first cue tag in the stored reply (a long deliberation
preamble in front of the reply). 23 such turns (offset >= 300) exist
across the store back to 09-06; 4/340 in the baseline, 1/11 in window 3:
unchanged, not introduced. The largest, turn 7474 at 09-24T07:11:53Z,
1,463 chars spoken for 2 min 28 s, predates both changes. AND THE FAULT
FIRED AFTER THE 104 FIX: turn 7574 at 05:46:31.998Z, 1,399 chars, first
tag at offset 1,014, spoken in full for 1 min 45 s (25 chunks); 7544 was
788 chars for 62 s. The 104 fix targets the promise without a call; it
does not reach the spoken deliberation preamble, which is task 109.
`room_block` has written 0 rows (it lives on `turn_request`, not
`tool_loop`; no turn since the 05:59:39 restart).

## Item 4's first rows (2026-09-25 16:56Z, gx10-1)

`opens_with_promise` false on all 8 `tool_loop` rows since the 11:11:45Z
restart, `calls` 0,0,0,0,2,2,0,1: the two turns needing tools made the
calls; the TOOLS.md fix is not contradicted at n 8. `room_block` reached
the model on all three of his turns (272 to 274 chars, a 41-char Scene
line, distinct shas). Ryan: "tool usage working well."

## Hazards

The four-clause gate reads open at 7 to 10 ambient calls a minute
(results 100 Part F), so this bench's arms need SEV paused for the arm or
a motion/presence predicate read from `room_now` before the first
request (task 106 Part C names the mechanism; until it exists, the arm
records the engine's `_count` deltas and drops contaminated rows as task
94 did, and states the clean rate).

Nothing of Ryan's text in any row (promise shapes by marker name;
reminders by cue flags and lengths). The bench runs on Tier A at the
four-clause gate with the restart's quiet rule for any restart. Prompt
changes are a re-align and re-warm. Tool descriptions are the model's
contract: a change is tested on the tool-shaped prompts of every tool,
not only the two in question.

## Record

`docs/results/104-promise-without-a-call.md`; `docs/rules/tools.md`
gains the two faults with their live base rates and the fix taken.
