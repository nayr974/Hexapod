# Results 163: the robot-written turn paths `turns.source` did not name

Box: gx10-2. Brief: `docs/tasks/163-the-unlabelled-robot-turns.md`.
Provenance: `(measured here)` is gx10-2's own run; `(gx10-1, measured there)` is
a figure from the box that holds `hexapod.db`. gx10-2 has no store.

## 0. What was wrong, in one paragraph

`turn/engine.py`'s `_turn_source` said `turns.source` "is the only column that
can say" a `role='user'` row is the robot's own impulse rather than a person's.
**It said so for one of the four paths that write such a row.** The other three
returned NULL — and NULL is also what a person on an unrecognised channel gets
— so for every reader the docstring lists, three classes of the robot's own
turns were indistinguishable from Ryan's. 442 such rows between
2026-09-06T23:34:29Z and 2026-10-13T15:25:45Z, 4 on the last day against 64
voice turns (gx10-1, measured there, no text read). No test caught it because
**a classifier whose docstring states it is total was tested against the path
somebody remembered.**

## 1. Four paths, not three — the brief's table merged two

Read at the builders rather than taken from the brief (measured here):

| path | trigger constant | value | source now |
|---|---|---|---|
| `mind_loop/presence.py:736` | `TRIGGER` | `presence` | **`presence`** |
| `mind_loop/deliver.py:657` | `PROPOSER_TRIGGER` | `iv_proposal` | **`iv_proposal`** |
| `mind_loop/deliver.py:680` | `DELIVER_TRIGGER` | `iv_proposal_deliver` | **`iv_proposal_deliver`** |
| `social/submit.py:199` | `SOCIAL_TRIGGER` | `proactive` | `social` (since 137 E2) |

The brief listed `deliver.py:658,681` as one row, "the proposer", and asked for a
single `proposer` value over both. **That is the widening its own step 1 forbids
in the next breath** — *"so a FOURTH internal path appears as a new NULL instead
of hiding in an existing bucket"* — and the two are different acts rather than
two spellings of one: `iv_proposal` is the robot THINKING (an observation,
`read_only=True`, the registry's read-only tools, admission 40) and
`iv_proposal_deliver` is the robot SAYING a chosen proposal out loud
(`DELIVER_TEXT`, the render block and its shape directive, admission 15). Folded
together, "which of the two spoke" would be unanswerable and the docstring's
claim of totality would be false again the first time anyone asked.

Put to the planning session with that reasoning and **ruled: three values named
1:1 after their triggers.** `PRIORITY` holds eight triggers; `inner_voice` (40)
and `ritual` (20) build no turn at all (no `trigger=` site in the tree names
either), so they are correctly absent, and a fifth path reads NULL and is
visible rather than folded into an existing name — asserted by a test.

## 2. The order was load-bearing: the CHECK first

`turns.source` is constrained, so the first presence turn after a label change
would have been an `IntegrityError` on the live robot. Migration **0021** widens
it from four values to seven by 0020's method (SQLite cannot widen a CHECK in
place).

**Seven values, EIGHT states.** The CHECK is `source IS NULL OR source IN (…)`,
so NULL is a state the column admits and is not a member of the tuple. Getting
this wrong is easy and three of us did: my message to the planning session said
"NULL plus six", this migration's own header said "seven states" twice before it
was corrected, and the first ruling repeated the six (corrected by gx10-1 within
the hour, which is also why `quiet_gate.py`'s `ROBOT_SOURCES` re-slice is `[3:7]`
and not the `[3:6]` I had given it). The tuple is what a bucket list slices; the
state count is what a census must print lines for.

**The column list is the live one, re-read.** 0020's header records what a copy
of 0002 would have destroyed: four columns and two indexes that arrived after
it, with nothing failing at the time. So this was checked rather than inherited
— 15 columns and 5 indexes today, identical to 0020's list, nothing gained since
— and the equality is the *result* of the check, not its premise. Proven by a
diff of the two `CREATE TABLE` blocks, which is byte-identical apart from the
CHECK.

Its test runs the migration's SQL **again** over a store holding a row with
every column filled and asserts the VALUES back, not the shape — the 137 rule.
An undeclared value (`proposer`, as it happens) is still refused, so the CHECK
is still a CHECK.

## 3. Backfill was refused, and the refusal is load-bearing

The 442 historical NULLs stay NULL. The trigger is not on the row, so
relabelling them would be a guess dressed as a backfill. A reader that wants
them treats NULL as "an internal path written before 163", and `_turn_source`'s
docstring now says so.

**This is why the renderer's NULL control is a test and not a footnote**: had I
implemented the ruling's wording literally — *"the readers take 'not in the
person set'"* — then NULL and `overheard` would both have flipped to the robot's
label, silently relabelling 442 historical rows in the history the model reads
and every overheard human's turn with them. The readers instead test **positive
membership in the robot's four named sources**, so NULL and `overheard` render
exactly as they did yesterday. Stated here because it is a deliberate deviation
from the ruling's phrasing, taken for the behaviour and not the words.

## 4. THE THREE RENDER SITES ARE ONE DEFAULT

gx10-1's framing, and it is the right one: these are not three bugs but one
default — **attribute to Ryan whatever you do not recognise** — in a history, a
grounding block and a UI.

| site | was | a robot row did |
|---|---|---|
| `context/history.py:1312` | `== SOCIAL_SOURCE` | fell to `else` → **Ryan's label** |
| `mind_loop/deliver.py:555` | `== SOCIAL_SOURCE` | fell to `else` → **`who = "Ryan"`** |
| `console/index.html:1378` | `row.speaker \|\| "you"` | rendered **"you"** with a source chip |

All three now test membership in the robot's source set. **Naming the sources
without fixing all three would have been worse than leaving them NULL**: a NULL
that falls through does not claim to be labelled, whereas a named row that falls
through asserts it is a person's.

The console was the third site and neither of us had looked at it; its chip was
never wrong, but a label reading "you" with a chip beside it is read as him on a
channel, not as the robot. It now reads `reachy · presence`.

**The phrases are a table, not one shared marker**, because "spoke first,
unprompted" is true of a remark and FALSE of a presence wake — folding the four
would have put a precise lie in front of the inner voice instead of a vague one.
And `presence` KEEPS ITS TEXT in both readers: `wake.text` ("Ryan just arrived")
is a short description of what the robot noticed and is worth keeping, so only
its attribution was wrong. A test pins that asymmetry so it is not tidied away.

## 5. Four spellings of the source set, and why none can be an import

`turn/engine.py:96` imports `context.history`, so that module importing
`turn.states` back **is a cycle** — the same bind `social/rows.py` is in. And
`console/index.html` is JavaScript, which cannot import Python at all. So the
set is spelled in four places and held equal by a test, the `row_keys`
arrangement, with the console's list parsed out of the HTML because a comment
claiming the lists agree is not a check.

**My audit flagged `history.py:222`'s duplicate as possibly wrong to fix by
importing, and said the import graph had to be read first. Reading it settled
it: the duplicate is correct and necessary.** What was actually wrong is that
**it was held equal by nothing** — `test_social_submit.py:338-340` covers
`states`, `social/rows`, `submit` and `deliver`, and not the render site whose
own comment calls itself "THE ONE PLACE A WRONG LABEL PUTS THE ROBOT'S WORDS IN
RYAN'S MOUTH". That gap is closed here.

## 6. Driven red on the pre-fix source (measured here)

Three fixes, three arms in `bench/152/reverse_apply.py`, each reproducing the
live defect rather than killing a mutant of the fix:

| arm | reverse-applied failure |
|---|---|
| `turn_source` | `{'social': 'social', 'presence': None, 'iv_proposal': None, 'iv_proposal_deliver': None}` |
| `grounding_site` | the inner voice shown the robot's own turns as Ryan's |
| `history_site` | `a presence row renders under 'user', not the robot's` |

**The `history_site` arm came back EXIT 0 the first time, and that was the most
useful thing to happen in this task.** My test asserted the TABLE's keys, which
stay true when the BRANCH is reverted — so the history fix had no test that
could fail for it. That is precisely the fault this task is about (a fix
validated against a mutant of itself), committed inside its own test file, and
only the reverse-apply harness could see it: 17 tests were green and one of the
three fixes was unguarded. The arm is now pointed at a test that drives `_entry`
per source and it goes red naming the label.

`tests/rules/test_turn_source.py`, 17 tests, 0 anchored FAILED; 43 with
`test_social_submit.py`; 1,259 passed across everything touching history,
deliver, presence, migrations, console and row_keys (measured here).

## 7. The census, and a join trap worth naming

`bench/163/census.sql`, run by gx10-1 before the publishing restart and again
after the first presence or inner-voice turn. `bench/163/dry_run_census.py`
drives every statement against a synthetic store first — 169's lesson, where a
file handed over unrun cost three round trips through another session's
terminal. Driven red on a planted bad column and restored byte-identically.

`typeof(source)` is in the grouping because sqlite3's shell renders NULL and
`''` identically, and the dry run shows the two coming back apart —
`(NULL)/null/2` beside `''/text/1`. Query (2) flags any value outside the
declared domain; on the synthetic store it correctly fires on the planted empty
string.

**THE TWO DOMAINS SHARE THREE SPELLINGS AND DIFFER ON THE FOURTH** (gx10-1's
observation): `presence`, `iv_proposal` and `iv_proposal_deliver` are spelled
the same in `turns.source` and in `turn_admitted.trigger`, while `turns.source`
reads `social` where the trigger reads `proactive`. So a naive join on the
string works for three of four and **silently drops the remark population** —
the largest of them (proactive 89 admits since 2026-10-05 against presence 44,
iv_proposal 2, iv_proposal_deliver 1; gx10-1, measured there). Anyone joining
these two columns needs that one translation, and a join that looks clean
because three quarters of it worked is the shape this repo keeps paying for.

## 7a. The first receipt went RED, exactly as brief 163 said it would

`gates163` (04:57:22Z, tree `2de8798e`): lint 0, **test 1 failed**, test-overlay
0, **test-orders exit 2 with the same 1 failure in all three orders** — a
consistent red, not an order artefact. 8,465 passed beside it.

```
FAILED tests/test_quiet_gate.py::test_the_turns_source_domain_is_classified_into_exactly_three_buckets
AssertionError: turns.source now admits 7 values, not 4: (...). PICK A BUCKET
for each new one in tools/quiet_gate.py -- RYAN_SOURCES, ROBOT_SOURCES or
OVERHEARD_SOURCES -- then widen this literal.
docs/tasks/163-the-unlabelled-robot-turns.md owns that decision.
```

**The test did precisely what its docstring says it exists to do** — *"THIS TEST
EXISTS IN ORDER TO GO RED… which is how the next reader is HANDED the bucket
decision instead of inheriting whatever `source IN ('voice','web')` happens to
do with a value nobody classified"* — and it named my brief as the owner in its
own failure message. Brief 163 step 4 predicted this red by name.

**Who takes it.** The planning session had ruled the re-slice to gx10-1 and that
the gate printing `UNCLASSIFIED` until then was the designed behaviour. That is
true of the gate's OUTPUT and not of its TEST, which fails rather than prints —
so with gx10-1 holding its 168 window for my done and my receipt unable to go
green without the re-slice, the two boxes were waiting on each other. I took it:
the brief assigns the bucket decision to this task, the failure message assigns
it to this task, and a deadlock is not a tie to be admired. It is four lines.

**What changed, and what did NOT.** `TURN_SOURCES` is the CHECK verbatim again
and `ROBOT_SOURCES` is `TURN_SOURCES[3:7]`; all four robot paths bucket as "the
robot's own". **Clause 5's verdict is unchanged**: those rows were `source IS
NULL` before and are named now, and neither NULL nor any of the three names is
in `RYAN_SOURCES`, so none of them moved his quiet timer before and none does
now. 163 cannot regress the gate — what changes is that the census NAMES them
instead of pooling them into the `(NULL)` line.

**And the "verbatim" quote had gone stale a SECOND time.**
`tools/quiet_gate.py:562-566` quotes the CHECK in a comment and slices all three
buckets out of a tuple it claims matches that quote. It said three values until
2026-10-13 (`social` arrived in 0020 and nobody swept it) and four until today
(my own 0021 widened the tuple in the same edit and left the quote). Both times
the tuple was right and the sentence claiming to quote the schema was wrong,
**which is worse than no citation, because a reader checks the comment instead
of the file**. The line numbers had moved too (55-56 → 63-65) and were re-read
rather than adjusted by arithmetic.

A comment that rots twice gets pinned, not rewritten a third time:
`test_QUIET_GATES_VERBATIM_QUOTE_OF_THE_CHECK_IS_ACTUALLY_VERBATIM` parses the
values AND their order out of the comment and compares both against
`schema.sql`, so the next migration either sweeps the quote or goes red. Driven
red on the planted fault — it reports *"says ['overheard', 'social', 'voice',
'web'] and schema.sql says [… seven …] — sweep the comment"* — and restored
byte-identically.

**The receipt was stopped at `test-clock` through its UNIT** rather than left to
spend twenty more minutes on a verdict already determined by two gates. The red
is the record; `stopped.txt` beside the logs says why.

## 8. What this does not claim

* **Nothing here ran on the robot.** The publishing restart is gx10-1's. The
  arming read is census query (4): zero for the three new names before it by
  construction, so a non-zero is 163 live. A step line reading "0 ERROR in the
  first minute" would be satisfied by a fail-open path that labelled nothing.
* The 442 NULLs are unchanged **by design**, and census query (3) asserts that
  count is the same across the restart rather than noting it.
* `tools/quiet_gate.py`'s `ROBOT_SOURCES` re-slice to `[3:7]` is gx10-1's, named
  to it by the planning session. Until it lands, the gate prints
  `UNCLASSIFIED -- pick a bucket (brief 163)` for the three new names, which is
  that gate's designed behaviour and not a break.
* The `live` tests are out of scope of any receipt by count, not by passing.
