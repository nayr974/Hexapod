# Task 110: the robot's own last line is the least salient thing in its prompt (gx10-1 reads and benches; gx10-2 builds)

Written 2026-09-25 by the planning session from gx10-1's row read of Ryan's
16:40Z exchange (results 108/96 addenda, hash to follow). Ryan's report,
verbatim: "does the robot get it's previous lines in context? I've had it
happen a number of times where I reference a prior line it's spoken and it
doesn't seem to understand", with the exchange 16:40:17Z "You've been gone
eight hours. I noticed." / 16:40:24Z "Did you notice?" / 16:40:27Z
"Notice what?". After task 109's bench; ahead of everything else on the
reply's quality, because it is the fault he reports most.

## What is established (gx10-1, rows and source)

THE LINE WAS IN THE PROMPT. `turn_request` row 644660 (16:40:24.532Z) has
`history_row_ids = [7579, 7580, 7581, 7582]`, and 7582 is the 16:40:17Z
reply; 36 of 36 `reachy` exchanges today carry the previous same-session
assistant turn (29 before the 11:11:45Z lever, 7 after; the one exception
is the first turn after a restart, where the region starts empty and the
history lives in the bootstrap prefix). The deferred re-seal was not even
pending (sealed 16:40:20.320Z, 4.16 s before his utterance). So the fault
is not the plumbing and not the lever.

THE SHAPE IS THE FAULT. The request's `messages` were `[system 69,222
chars, user 820 chars]`: the transcript is concatenated into the SYSTEM
string, and the robot's own replies are never assistant-role messages;
roles are a text label (`history.py:1201`, robot label `"reachy"`). The
19,200-token prefix laid out: aligned base 16,000; history lines for
7579/7580 ~75 tokens; FILLER 1,525; lines for 7581/7582 ~45; FILLER 1,555;
then the user tail 289. Conversation content in the region ~120 tokens
against 3,080 of filler (96.1 percent padding). Each filler run opens with
`ALIGN_HEAD` (`align.py:118-119`), whose text says "Padding only ... It
carries no instruction and no content; ignore it", and nothing
re-establishes the transcript after it. Read top-down the model sees two
conversation lines, an explicit ignore-everything header, 1,521 filler
words, then his question; its own last line ends ~1,555 tokens before the
end of the system message and ~1,844 before the generation point.

## Part A: the measurement (gx10-1, on the style harness)

A.1. A bench set of reference-the-prior-line prompts in Ryan's shape: the
robot's reply R (from the archive's real replies, by id, never his text),
then a user line that refers back to R without restating it ("did you?",
"why that?", "say that again", "what do you mean by the second part"),
twenty or more, with the live layout as arm A, interleaved control, the
three-class scoring extended with a fourth class UNDERSTOOD / LOST (the
reply engages R's content, or asks what was meant, or answers something
else). Pre-registered before the run: the base rate on arm A, the n by the
power line, the reading rule per band.

A.2. The same set under each candidate layout as its own arm, the harness
building the prefix as the assembler would (the layout is the assembler's,
not a hand-made string), SEV paused for the window per task 106 D, the
engine's `_count` deltas per row.

## Part B: the candidates, smallest first, each behind a knob defaulting to today

B.1. (d) The `ALIGN_HEAD` text: "Padding only ... ignore it" rewritten so
it says the conversation continues after the padding and that the lines
above are the robot's own recent speech (a header whose last instruction
is "ignore" immediately before the user's question is the cheapest
suspect). Cost: zero tokens if the header's length is held; a re-align.

B.2. (b) A recap tail: the last exchange (the robot's last line and the
user's previous line, by their real lengths) repeated immediately before
the user's new line, inside the uncached tail. Cost: ~50 to 150 uncached
tokens a turn (~30 to 90 ms on the fit), no alignment change, content
duplicated in the prompt.

B.3. (a) Head-padding within the open block: filler placed at the START of
the current block so the history lines end flush against the user tail.
Cost: the open block's lines are no longer a stable prefix within the
block (the filler shrinks as content grows), so the current block is
re-prefilled each turn (up to one block, ~100 ms); sealed blocks
unchanged. Read `align.py` for whether the block's token count is known
before the filler is emitted (it must be) and what the seal does.

B.4. (c) Assistant-role messages: the transcript as real `assistant` and
`user` turns rather than a labelled string in the system message. The
largest change: it touches the seal, the fold, the prefix cache's
boundary logic and the chat template; state its cost before anyone builds
it, and bench it only if B.1 to B.3 leave the fault standing.

B.5. Whichever clears the bench lands at a gated restart under the
landing sequence (worktree, green, commit, apply, green, commit, restart,
the aligner's line quoted), the live arm read on Ryan's exchanges by the
same UNDERSTOOD / LOST rule and his ear.

## Note from 109 B (2026-09-25 18:58Z)

A rule placed in the aligned base, 16,000 tokens before the generation
point, bound on 79 of 80 arm-T rows that wrote a line, so the finding here
is not that nothing before the filler has force; it is that the robot's
own last LINE (content, not a rule) loses to the layout, and that a plain
prohibition did not bind where a structural rule did. And the aligner
absorbed a +440-char prompt change at zero cost (16,139 prefix tokens both
arms; TTFT unchanged), so B.1's header rewrite and B.2's recap tail are
free in tokens if they stay under the headroom.

## A.1 sealed (2026-09-25 19:48Z, gx10-1, aef4fb2a / 39458ba3)

25 units, a fourth class UNDERSTOOD / LOST, the rule, eleven sha256s. The
classifier was seen to fail on real defects before any number existed (a
normaliser splitting `noticed` from `notice`; a stoplist matched
unnormalised; a hand-made anchor set scoring the canonical LOST row as
UNDERSTOOD; `sentences()` reading 0 with no terminator), and a null battery
(8 invented replies x 25 units) MEASURES the false-positive rate (6.50
percent at MIN_ANCHORS 1, 1.00 at 2), identical on every arm so it cancels
in the paired primary. Power: paired, McNemar exact primary with Fisher
beside; live base rate on the bench's predicate n 16, p 0.625, Wilson
[0.386, 0.815]; 23 units reach 0.90, 25 chosen; the rule says in advance
that an arm-A rate near 0.815 makes 25 unable to see the effect (57 to 125
needed) and the negative is UNTESTED. LOST-ASKS descriptive only. The
length band [120, 300) from the archive's LOST gradient by R's length
(66.7 percent under 120 chars, 0 at [300, 500)). ONE CROSSING, recorded: the
agent copied the 16:40Z exchange from this brief into fixtures and
docstrings (the robot's reply, forbidden absolutely); its own leak check
found it at three offsets before commit, replaced with invented analogues,
the row referenced by id and length; gx10-1 re-ran the check (clean over
160 turns against 11 files, non-vacuous) and it now runs in A.2's
pre-flight and after the results are written. `set-110.json` carries no
text. A.2 reserves three arm slots for gx10-2's candidate layouts (B.1,
B.2, B.3); RULED: gx10-2 builds them next after 112 B.4, B.1 and B.2 first
(small, behind knobs), B.3 after a read of align.py's block placement, each
in a worktree, and gx10-1 runs each against arm A interleaved as it lands.

## B.1 built (2026-09-25 20:06Z, gx10-2, 25925b63; 6,313 / 0)

`BRAIN_ALIGN_HEAD_CONTINUES=1`, default off, read at call time. Today's
header: "(Padding only, so the stable prefix above ends on a whole attention
block. It carries no instruction and no content; ignore it.)" The candidate:
"(The lines above are your own recent speech, and the words below are
padding that carries no content. The conversation continues directly after
them.)" Held at 34 tokens BY MEASUREMENT: candidate phrasings searched
against a real tokenizer until one read exactly 34 while saying both
things and ending forward; a parametrised test counts both headers under
every Qwen tokenizer on the box (3.5-4B, 3.8-Flash-Next, 3.6-35B-A3B,
3.8-27B) and asserts equality; the embedding model (bge-small, 35 vs 36) is
named as the exception. The aligner's own invariant, `align_filler(w)` a
prefix of `align_filler(w+1)`, asserted under both headers. Nine tests fail
with align.py alone stashed. Built on main behind the knob (right for a box
that runs no brain; the worktree rule is gx10-1's). gx10-1 runs it against
arm A on the sealed 25.

## B.2 built; B.3 read and NOT built (2026-09-25 20:28Z, gx10-2, 0762fdf4; 6,322 / 0)

B.2: `BRAIN_RECAP_TAIL_LINES`, default 0, bounded at 8, a non-numeric value
OFF (a typo must not select an experiment). The slot is not created when
there is nothing to recap, so with the knob off the slot list is
byte-identical and the existing slot-order test is the guard that the
default changes nothing (the alternative, editing that test, is how a
default stops being one). Built from the region, never a copy (a test
appends between two calls); absent on a session's first turn; not
protected under budget pressure. A structural fault caught by the tests:
constants at column 0 inside the class body silently ended the class.

B.3's align.py READ: `PrefixAligner.align` appends the filler to the END of
what it pads (align.py:709), and the history region is sealed the same
way, so the robot's last line is followed by up to a whole 1,600-token
block of filler before the user's line: the layout the fault lives in.
Inverting it (filler at the START of the open block) makes the open
block's content move on every added line, so the open block is re-prefilled
every turn: up to ~755 ms a turn on results 70's fit (237.9 + 0.4715 x
uncached) against B.2's ~30 to 90 ms and B.1's zero; and it would touch the
zero-slack cliff (align.py:676-688) on every turn. RULED: B.3 is NOT built
now; B.1 and B.2 are benched first and B.3 is built only if both leave the
fault standing, as B.4 already said of (c); the 755 ms is the number that
decides it.

## B.5, from Ryan (2026-09-25 20:29Z), verbatim: "We should include short timestamps in the conversation log"

The history region's lines are `label: text` with no time on them
(`history.py:1201`); the `## Now` block carries the current minute and
recall's lines carry minute stamps, so the model can place a recalled fact
in time but not a line of its own conversation. B.5 (gx10-2 builds, gx10-1
lands): a short stamp on every history line, local time `HH:MM` in the
robot's timezone, with a day marker line (`--- Friday 26 Sep ---` or the
like) when the date changes inside the region, behind
`BRAIN_HISTORY_LINE_STAMPS` (default off in code; Ryan's word turns it ON at
the landing). A stamp is fixed once the line is written, so the region
stays cacheable; the cost is the stamp's tokens per line (measured on the
real tokenizer, expected 3 to 4) and the day marker, stated in the results
beside the region's line count, and the aligner's `skipped` and slack
quoted at the landing since the region grows a little faster. Tests seen to
fail first: a line carries its stamp from the row's own `ts` (never the
time of rendering); the marker appears exactly at a date change and nowhere
else; the knob off renders today's byte-identical line. Judged by Ryan's
ear on temporal references ("earlier", "this morning", "yesterday") and
by the 110 bench as an extra arm only if a slot is free.

## A.2's harness (2026-09-25 20:57Z, gx10-1); one ruling before the run

On this bench B.2 at 2 lines recaps TWO ROBOT LINES (`recap.labels`
['Reachy', 'Reachy'] on every row), because R is appended to round three's
synthetic tail whose last turn is the robot's; live traffic alternates, so
the bench's B.2 is not production's composition. RULED: run at 2 as is,
with `recap.labels` on every row and results 110 saying so prominently;
the mechanism (R immediately before the question) is intact, the cost is
the honest one for two lines, and the production shape is measured on
Ryan's turns. The planning session's exact-balance rule for the 4-position
rotation was arithmetically impossible at 75 cells (18.75 a position) and
would have blocked the run; the agent computed the real distribution
(each arm short at a different position, none systematically first or
last) and a spread rule (0 exact, 1 stated, >= 2 refuse) replaces it.
Dry run on the engine's tokenizer: B2's system message byte-identical to
arm A's (same sha, 17,600 tokens) with the user message +254 chars and the
recap 65 uncached tokens measured; B1's system sha different at the same
17,600 with an identical user message; the recap survives the tail fit;
every failure mode driven (a moved prefix, an absent recap, a trimmed
recap; identical arms, a longer header, a moved tail); each unit must yield
exactly the knob's line count or the run refuses naming the unit. Tree
green at 6,324 with B.2 in it. SEV re-armed per cell by the harness.

## B.5 built (2026-09-25 21:45Z, gx10-2, 898ae335 local, pushing after test-orders)

The cost is 5 tokens a line, not 3 to 4: measured as the delta against the
unstamped line on all four Qwen tokenizers, constant across times and line
shapes (bench/110/gx10-2/b5_cost.py); the unpadded forms are 4 and the
bracketed 7; 5 taken for the aligned column. The marker is 7 or 8 tokens
and `--- Friday 26 Sep ---` costs the same as the abbreviated weekday on
every day of 2026 (14 for the ISO date). The region's total is line count
x 5 plus 8 per marker, the count being gx10-1's read. RULED: the region's
FIRST line carries a marker too, so no stamp is dayless and a
rebuilt-from-store region renders identically. Two defects found and
fixed, both about a stamp being fixed at write: (1) the stamp must not go
through `row_epoch`, which clamps a FUTURE stamp to now (right for the
silence timer, task 18 E), because the boxes' clocks skew up to ~3 s and a
row a second ahead would render at a moving `now`, changing the region's
bytes every turn and breaking the seal silently; the first build did that
under a docstring asserting otherwise; now `line_epoch` beside `row_epoch`
over one `_ts_epoch`. (2) `reset()` at the 04:00 boundary emptied the region
but kept the day, so the new day's first line carried a marker a
rebuilt-from-store region would not, a day-long cache miss; found by asking
what else empties the region. Drop-oldest can drop a marker and leave a day
unstated; left as cosmetic since fixing it rewrites a surviving line.
Fifteen tests plus nine mutants all caught; the mutation harness's third
false hole on this box (an unparseable mutant read as NOT CAUGHT, now
BROKEN). The first receipt was re-taken because the mutation audit was
rewriting history.py under test-orders: a mutation harness is a writer
like any agent. Results 110 created by gx10-2 (A.1 and the arms are
gx10-1's, absent by ownership); the rule in docs/rules/brain-core.md.

## A.2 ran (2026-09-25 22:45Z, gx10-1): raw classes, verdict pending the analyst

Finished 21:19:26Z, read at 22:42Z (83 min idle: the detached job had no
scheduled read; gx10-1's own fault, named). 75 of 75 cells, 305 rows, 300
kept, drop rate 1.6 percent; SEV paused per cell and resumed itself; leak
checks clean. UNDERSTOOD / LOST-OTHER / LOST-ASKS / ADJUDICATE: A1 (live)
28 / 33 / 13 / 1; A2 (second control draw) 17 / 40 / 13 / 5; B1 (header)
19 / 39 / 15 / 2; B2 (recap tail) 48 / 18 / 2 / 7. McNemar one-sided over
25 units: A2 vs A1 b7 c2 p 0.9805 (the null band); B1 vs A1 b7 c2 p 0.9805,
identical to the null band, so B1 is indistinguishable from doing nothing;
B2 vs A1 b2 c8 p 0.0547. Flagged, not concluded: p 0.0547 is not < 0.05, by
0.0047; ADJ rose on B2 from 1 to 7, the fourth PASS clause failing on its
own; and the null band is enormous, two byte-identical control arms
differing by 11 rows (28 against 17, 37 against 23 percent), which makes
B2's +20 more credible than the p alone and means the bench's power was
overestimated. The verdict is applied as the rule states it; any
reinterpretation is prospective and labelled. The analyst runs against
sections 4 and 5 with the sensitivity reading at MIN_ANCHORS 2, the ADJ
count on every table, and B2's cost (65 uncached tokens, +254 chars) beside
its effect.

## A.2's verdict as the sealed rule states it (2026-09-25 23:21Z, gx10-1); RULED: B.2 LANDS as the remedy

B2 (recap tail): b 2, c 8, McNemar p 0.0547, clause (a) FAIL by 0.0047,
(b) PASS under all three readings, (c) PASS, (d) FAIL (ADJ 1 to 7 against a
null of |4|): NOT SHOWN. B1 (header) and the second control draw: b 7, c 2,
p 0.9805: REFUTED, which at n 25 means indistinguishable from doing
nothing (the negative control lands in the same band), and 5 of B1's 7
b-units are the units the control lost to its own second draw. THE SEVEN
ADJ ROWS: all took the under-floor limb (a cue tag present, offset 0, no
clarify shape, 0 anchor hits at MIN_ANCHORS 1 and 2); three are u21 on all
three seeds, a 27 / 27 / 18-char preamble to a `camera` call whose
arguments section 7.9 dropped; four are 11 to 36 spoken chars, where
section 2.2 pre-registered that a pronoun-only engagement lands. None can
be settled (7.9 keeps no text). Bounded identically on every arm: ADJ as
sealed p 0.0547; forced UNDERSTOOD b 1 c 10 p 0.0059; dropped from the unit
b 1 c 8 n 24 p 0.0195. So B2's failure of (a) rests entirely on
unlabellable rows counted as losses, and u21 (ADJ on every seed) is half of
B2's b. The second control draw has 5 ADJ against 1, so (d)'s quantity
moves 4 rows between two draws of one body. THE NULL BAND AS POWER: two
byte-identical control arms differ by 11 of 75 rows, 9 of 25 units
flipping (36 percent); power at n 25 was 0.487; needed n 46 at 0.80, 60 at
0.90 by exact conditional McNemar; more UNITS not more seeds (40 x 3 gives
0.974, 25 x 9 gives 0.903 at equal budget). Section 4.3's UNTESTED does not
fire (the observed rate came in near the bottom of the interval), so B2 is
NOT SHOWN, not untested. MIN_ANCHORS 2 agrees for B2 (not fragile) and
disagrees for B1 and A2 (fragile). B2's cost beside its effect: +84
uncached tokens, +39 ms TTFT at p50 (374.2 to 413.2); the aligned prefix
unmoved on all four arms (17,600, skipped 0, slack 731). Nine gaps in the
sealed rule, the principal one that section 2's "resolved by a reader on
the box" cannot coexist with 7.9's "no text on any row", so no ADJ row can
ever be adjudicated. The analyst's own sha re-check verified 13 rows while
printing "all 14 match" (a regex skipping one table row), fixed and
asserted; no number changed.

RULED. (1) The verdict stands in results 110 as the rule states it: B2 NOT
SHOWN, B1 and A2 REFUTED as indistinguishable from nothing. (2) B.2 LANDS
ON THE LIVE BODY as the remedy for the fault Ryan reported, the same
footing as 104's fix and 109's arm T: a +20 of 75 effect that both
alternative readings of the unlabellable rows clear at 0.05, not fragile
to the anchor threshold, for +39 ms and +84 uncached tokens a turn;
`BRAIN_RECAP_TAIL_LINES=2` in brain.env at the next gated restart, folded
with B.5's stamps, the step line printing both knobs off the child and the
aligner's line; the way back is the knob. The live measurement is his
ear on references to the robot's prior line and the UNDERSTOOD / LOST
classifier on his exchanges of that shape, by id, against the 16 pre-fix
exchanges (p 0.625) as the base, with the ADJ caveat carried. (3) B.1 is
STRUCK. B.3 stays unbuilt. (4) The next seal, if the live arm is unclear:
50 units x 3 seeds (power 0.90 at the observed variance; exact balance at
five slots), a text-free derived field for ADJ rows so section 2 and 7.9
can coexist, the REFUTED band redefined so the negative control cannot land
in it, and the extension target bounded below by the units already run.
(5) results 110's header is amended by gx10-1 to say the file holds both
boxes' records (gx10-2's build record and gx10-1's bench), dated; the
planning session rules it, so it is not one box rewriting another's
framing unasked.

## B.2 and B.5 LIVE (2026-09-25 23:30Z, gx10-1): brain restart 23:27:04Z, child 915793

Results 110 landed (0da37851 / 13f79975, +562 lines, the header amended on
the ruling). Gate open, quiet 18,475 s, the tree green at 6,339 before.
Knobs off the child: BRAIN_RECAP_TAIL_LINES 2, BRAIN_HISTORY_LINE_STAMPS 1,
BRAIN_GATE_REST enforce, BRAIN_HISTORY_DEFER_RESEAL 1, BRAIN_PREFIX_BLOCK
1600, BRAIN_VOICE_SECOND_PASS 1, BRAIN_ALIGN_HEAD_CONTINUES unset (B.1
struck). Aligner skipped 0 everywhere, bootstrap 13926 -> 16000 at slack
567, unchanged; the history reseal 13799 -> 14400 slack 567. B.5's cost has
eaten no slack YET because a fresh process's region holds only the
bootstrap's entries; the live region's line count times 5 plus 8 a marker
is taken when his conversation refills it, and results 110 says so rather
than carrying a formula (the bench's shape: 13 lines, 73 tokens against
731 slack). The prompt tree unchanged (arm T). Waiting on Ryan: his ear on
the recap and the stamps; the UNDERSTOOD / LOST read on his exchanges; the
live region's stamp cost.

## Hazards

Ryan's conversation: the archive's replies by id and length for the bench
set, never his text in a row or a results line. A prompt-shape change is a
re-align and re-warm; the aligner's `skipped` and slack quoted at every
landing (B.3 in particular changes what the aligner does). The bench on
Tier A at the four-clause gate with SEV paused.

## Record

`docs/results/110-last-line-salience.md`; `docs/rules/brain-core.md`'s
prompt-layout section gains the finding and the fix.

## The next seal's parameters (gx10-1, 2026-09-26, from A.2's own variance)

Written because the planning session asked for them and **they matter only if
the live arm on Ryan's turns is unclear.** B.2 is live; if his ear and the
UNDERSTOOD/LOST read on his own exchanges settle it, none of this is needed and
the section is a record of what A.2 cost to learn.

**These supersede §4's power line prospectively. They change nothing about
A.2's verdict**, which stands as the sealed rule states it: B.2 NOT SHOWN, B.1
and the negative control REFUTED.

**1. n = 50 units × 3 seeds.** Not a round number and not §4.2's `mcnemar_n`.
A.2 measured its own variance: two **byte-identical** control draws (same
system sha, 62,891 chars, asserted by the harness) differed by **11 of 75 rows**
with **9 of 25 units flipping their majority**, `b=7 c=2`. Exact conditional
McNemar power at A.2's observed discordance gives **n = 46 at 0.80** and 60 at
0.90; on the control's own discordance, 41 and 53. **Power at the n that ran
was 0.487.** 50 covers both and restores §6's exact balance at five slots
(150 cells / 5 = 30 a position exactly), which 75 over 4 could not do.

**2. Seeds stay at 3 — more units, not more seeds.** This contradicts the
premise the question was put with, and the arithmetic is the reason. More seeds
*do* shrink the within-body spread (expected flipping units 6.05 at S=3 to 3.50
at S=11), but that is not what n=25 was short of: across S=3→9, `p_b` moves
0.012 and `p_c` 0.017, while units scale both linearly. **At equal budget, 40
units × 3 = 120 requests reaches power 0.974, where 25 × 9 = 225 requests
reaches 0.903.** The binding constraint is the number of PAIRS. 3 is also odd,
so the unit-level majority cannot tie (§4.2).

**3. More than one extra control draw.** Round three ran four and took the min
(§4.5 (ii)). A.2 ran two, and the second is the only reason the null band is
known at all — it is what showed `b=7 c=2` arising with no intervention, and
what made B.1's identical `b=7 c=2` readable as "indistinguishable from doing
nothing" rather than as a result.

**4. A text-free derived field that resolves an ADJUDICATE row**, because §2
and §7.9 as sealed **cannot both be satisfied**: §2 says an ADJ row is
"resolved by a reader on the box" and §7.9 forbids text on any row, so **no ADJ
row can ever be adjudicated.** A.2 hit this exactly — all seven of B.2's ADJ
rows were unsettleable, and B.2's failure of clause (a) rests entirely on them
being counted as losses (sealed p=0.0547; 0.0059 forced to UNDERSTOOD, 0.0195
dropped). Candidate fields, all derivable at scoring time and none carrying
text: the anchor-overlap count against the recap's own lines separately from
R's; whether the reply's first sentence is interrogative; the spoken-character
count against the floor; and whether a tool call was made with its argument
character count. Three of A.2's seven were a tool-call preamble whose arguments
§7.9 dropped — that alone would have settled them.

**5. REFUTED redefined so the negative control cannot land in it.** A.2's A2
draw lands in REFUTED on numbers identical to B.1's. As written the band means
"indistinguishable from doing nothing", which is a useful verdict under a
different name and a misleading one under this one. Round three voided a round
if the control PASSED; neither rule says what a refuted control means.

**6. The extension target bounded below by the units already run.** §5's
formula returned **12** against the 25 that had run, i.e. it asked for fewer
units than were already spent.

**7. Carry forward, unchanged, the things that worked.** The region sealed per
(arm, unit) before the first request — without it a header arm changes a header
1,600 tokens too early and produces a clean-looking null. The arm matrix driven
to FAIL as well as to pass, per arm, with assertions that match the arm's own
shape (equal tokens for a content change; a byte-identical prefix for a
below-the-boundary change). The recap-survived-the-fit check, because the slot
is not protected and a trimmed recap is an arm that did not run. Per-unit
refusal if any unit yields the wrong line count at seal time. Every arm env key
asserted to be a constant the live code reads it by. `recap.labels` on every
row, which is the only reason this bench cannot be described as carrying the
user's previous line when it carried two of the robot's.

**8. And the bench's own composition limit, stated so the next seal can choose
differently.** R is appended to a robot-final synthetic tail, so at 2 lines the
recap is two ROBOT lines and not production's alternating pair. Replacing the
last invented robot line instead makes R read as the answer to the line before
it. A tail built to alternate, with R as the robot half, is the fix if the live
arm ever needs the bench to match production's shape.
