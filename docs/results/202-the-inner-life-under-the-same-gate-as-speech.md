# Results 202: the inner life under the same gate as speech

Box: gx10-2 (builds). Brief: `docs/tasks/202-the-inner-life-under-the-same-gate-as-speech.md`.
Author: gx10-2, 2026-10-16. **Serves `docs/architecture/personality.md`
sections 4.1, 3.4, 3.5 and 5.2.** Ruled by Ryan, RYAN-DECISIONS 83, verbatim:
*"There should be no hard gate on inner life. ... No hard counters or timers,
only triggers and pressure up or down on needs."* The audit row that moved is
**4.1**, and section 14's `Dated` line is re-dated in the same push.

gx10-1 publishes 201 and 202 in ONE gated restart (brief step 5c); this box
builds only.

## 1. What the robot does differently

Before 202 the inner life decided for itself. It polled every 60 s, chose a
trigger, asked five hard gates and took a pass if all five agreed. After 202
it decides nothing: it offers a WANT, and the one gate that prices every
other want — a glance, a remark, an agenda obligation — prices this one too.

    before                                   after
    ------                                   -----
    run() every 60 s                         run() every 60 s
      choose a trigger                         arm the cursor
      QUIET_FLOOR >= 0.6                       (and nothing else)
      QUIET_MIN_GAP_S >= 1800
      not blocked (4 reasons)                MomentTask._mull_candidates
      PASSES_PER_HOUR < 6                      value = need + pending events
      IDEAS_PER_DAY budget                   Gate.decide
      -> take a pass                           -> perform -> InnerLife.mull

## 2. The mull is a candidate (step 1)

`rows.RUNG_MULL = 6` with `ACT_MULL`, in `BUILT_RUNGS` and `KIND_FOR_RUNG`.

**The rung number is an identity, not an order.** Checked before 6 was
chosen: every use of a rung in this tree is MEMBERSHIP in `BUILT_RUNGS`
(`perform.py:103`, `moment.py:3238`), never `<`, `>` or a sort. Said at the
site, with what breaks first if an escalation ever orders them.

`RUNG_COST[6] = 11.0`, the planning session's figure, between a remark's 8.0
and an opening's 14.0.

### 2a. The value scale, which would have made the whole task inert

The brief gave the mull a COST and no VALUE SCALE. `restless_level` is 0 to 1
and the gate's `value` is denominated in design section 7's table (an
obligation 30, a full curiosity 8, a rhythm deviation 6). An unconverted
level could reach at most 1.0 against a floor of 11.0 — refused on `cost` for
ever, behind a gate that looks as if it is deciding. **That is 139.1 exactly,
in a new source**: curiosity passed raw `effective_salience` and no curiosity
could clear rung 2's 3.0.

`drives.VALUE_PER_RESTLESS = 16.0`. Driven, not reasoned — at an idle,
untargeted want the gate's comparison reduces to `value + pressure > 11.0`
(gain 0 with no target, availability penalty 1, welcome 0.5 at the prior's
mean):

| restless | value | act_p @ gain 0 | floor | clears? |
|---|---|---|---|---|
| 1.00 | 16.00 | 16.00 | 11.0 | yes |
| 0.6875 | 11.00 | 11.00 | 11.0 | no (strict) |
| 0.50 | 8.00 | 8.00 | 11.0 | no, accumulates |
| 0.20 | 3.20 | 3.20 | 11.0 | no |
| 0.00 | — | — | 11.0 | no candidate at all |

So a fully starved need thinks on its own, a half-starved one must have been
asking, and the crossing is restless 0.6875 — **167.8 minutes of quiet** on
the 75-to-210-minute ramp. Accepted by the planning session as the starting
value and carried in the design document's conversions list.

### 2b. What a pending event adds

`drives.VALUE_PER_EVENT = 8.0`, one full curiosity's worth per trigger the
inner life has armed and not yet thought about. Driven:

| restless | armed | value | floor | |
|---|---|---|---|---|
| 0.0 | — | 0.0 | 11.0 | no candidate |
| 0.0 | `conversation_ended` | 8.0 | 11.0 | held, accrues |
| 0.5 | `conversation_ended` | 16.0 | 11.0 | acts |
| 0.0 | `conversation_ended` + `briefing` | 16.0 | 11.0 | acts |
| 0.0 | `scene_change` (stale key) | 0.0 | 11.0 | no candidate |
| 1.0 | — | 16.0 | 11.0 | acts |

An ending alone is HELD and clears about two and a half minutes later on
accrued pressure — by which time `W_HIS_TURN`'s fade has also run out. The
two mechanisms compose without being coordinated, which is the point of
putting one gate in front of everything.

**DEVIATION FROM THE BRIEF, with its reason.** Step 1 says the triggers
become pressure writers "through the existing `add_pressure` path".
`Moment.press` integrates a TIME GAP at a fixed rate and takes no amount, so
an event bump through it would mean inventing a synthetic gap — a second
spelling of the accumulation that module exists to own. The event term is on
the VALUE, where section 7's units live, and it ACCUMULATES by construction
because the inner life's cursor holds an event armed until a pass considers
it. The gap-integral still runs underneath on every `cost` refusal; the two
are different quantities and both are on the decision row (`value`,
`pressure`).

The retired `scene_change` key is excluded by `inner_life.TRIGGERS`, imported
and not typed: a cursor written before RYAN-DECISIONS 75 still carries it (it
is not swept, because sweeping would lose the record), and counting it would
raise this want for ever with nothing to spend it on.

## 3. The four doors (step 2), each with the term that replaced it

| door | was | replaced by |
|---|---|---|
| `QUIET_FLOOR` | 0.6 | the candidate's VALUE |
| `QUIET_MIN_GAP_S` | 1800 s | the DISCHARGE plus `acted_this_episode` |
| `PASSES_PER_HOUR` | 6 | the COST (11.0) plus the discharge |
| `IDEAS_PER_DAY` | 8 | the COST plus the agenda's `IDEA_SHELF_LIFE_S` (6 h) |
| `MIN_SINCE_HIS_TURN_S` | 120 s | `moment.W_HIS_TURN`, a fading damper |

`passes_this_hour`, `ideas_today`, `last_pass_at`, `_blocked`, `BLOCK_KINDS`,
`block_kind`, `_cap_cleared` and the block/cap episode machinery left with
them, and `Readings.last_pass_at` with the gap it fed.

### 3a. A BRIEF PREMISE CORRECTED: three of the five terms were not there

The brief said every door "has a term waiting in the gate the social layer
already runs (`gate.py:326-336`)". Measured by AST over `Gate._dampers`,
`_told_silent_damper` and `_his_turn_damper`:

    mind.gate defines    : W_CONVERSING, W_QUIET, W_RECENCY, W_RESTING, W_TOLD_SILENT
    the social Gate uses : W_CONVERSING, W_TOLD_SILENT   (+ W_HIS_TURN from 202)
    NOT applied here     : W_QUIET, W_RECENCY, W_RESTING

`mind.gate.dampers`, where those five weights live, has exactly ONE caller:
`mind/route.py:254` — the mind ROUTER. `Gate._dampers`'s own docstring says
so ("the subset the social path has evidence for"). So `QUIET_MIN_GAP_S` is
NOT replaced by `W_RECENCY`, which does not exist in this path; it is
replaced by the discharge plus the `acted_this_episode` refusal, and that is
what the code and the tests say.

Reported as a STOP; the planning session ruled the same day and corrected
4.1 and 3.5. Their words: *"Night is energy, not a gate"* (Ryan, 26.2).

### 3b. The night, as the gate actually decides it

Driven, a fully starved mull (value 16.0, untargeted, floor 11.0) at 03:00
local:

    asleep (rest depth 1.0) -> act=False  why='resting'  dampers=0.0
    awake  (rest depth 0.0) -> act=True   drive=16.0     floor=11.0

`resting` is a REFUSAL taken before the arithmetic, which is 81's "not while
sleeping" and decision 67.

**CORRECTED 2026-10-16T11:5xZ, FROM THE LIVE ROBOT, AND THE CORRECTION IS THE
USEFUL PART.** The table above is the GATE's answer, driven directly with a
mull candidate — and in production the candidate never reaches the gate.
`MomentTask._initiate` returns at `moment.py:1977`, BEFORE the drain:

    if speaking or self._moment.asleep():
        return []

That is 171 step 2's door, the cheapest of resting's three (it stops the
candidate drain, which is three store reads), and it predates 202. So while
he sleeps there is no mull candidate, no gate call, and — because
`self._append(initiate_row(...))` sits below that return inside the same
function — **no `social.initiate` row at all**.

Which makes the reading this section originally recommended impossible:
gx10-1 was told to read the night from the occasion rows' `refused` counts,
and on a sleeping robot there are none. Measured on the live box after the
201+202 restart: `notified` and `ticks` climbing in lockstep (190/190,
200/200, 213/213), `drained={}`, `decided=0`, 0 `social.initiate` rows since
the restart against 1,927 all-time. `drained={}` is the decisive field,
because `_drain` writes a key for every origin even at zero.

Two of my readings were wrong and both were reasoning where a read was
available: that an unchanging scene would produce no occasion (the scene row
moved 13.2 s apart, twice measured, in an empty house at 04:53), and that the
gate's `resting` refusal was the night's mechanism (it is `_initiate`'s, three
doors earlier).

**AND A REAL INSTRUMENT GAP FALLS OUT OF IT, ROUTED AS ITS OWN BRIEF.**
`moment.py:2074-2076` says the row is "written for every occasion, whether or
not anything was performed, so 'the gate refused' and 'the gate was never
asked' are different readings at last". There is a THIRD state it neither
names nor records — the occasion arose and `_initiate` declined before the
drain — and that state writes nothing. So 139.6's instrument is silent for
exactly the hours the inner life is most interesting, and the comment claims
the opposite in the row written to prevent it. That is `sev.py:2661-2684`'s
`filtered_absent` shape, cited in my own comment, in the row cited against
it (gx10-1's reading). Not fixed here: the repair is a decision — a row at
the early return, or the counters' delta published per occasion — and its
blast radius is every occasion on a sleeping or speaking robot. There is no quiet-hours term and no clock rule in
this gate, deliberately, and **a robot awake at 3 a.m. with a starved need
will mull** — once, after which the discharge resets the need. Recorded as
the design under 83 and 26.2, not as an oversight. **Ruled: no quiet damper
is added**, in 202 or its own brief.

What one WOULD do, for Ryan under 86 (the gradient he asked for). If
`Gate._dampers` applied `W_QUIET = 22.0`:

    pressure  0.000           -> drive  0.000 -> held
    pressure  8.656 (steady)  -> drive  2.656 -> held
    pressure 20.000 (the cap) -> drive 14.000 -> CLEARS
    clears above pressure 17.000

For scale, the damper this gate DOES apply: `W_CONVERSING` 20.0 alone holds a
fully starved mull at steady-state pressure (drive 4.656 against 11.0).

### 3c. `W_HIS_TURN`: a band, both ends driven

22.0, fading linearly to nothing by `HIS_TURN_FADE_S` 120.0. Not
`W_CONVERSING`, whose window is 10 s and would let a mull start eleven
seconds after he stops. Linear and not a half-life because 85's wording is
"gone by about 120 s" and a half-life never gets there.

    MULL, value 16.0 untargeted, floor 11.0, no pressure
      since   0 s -> damper 22.000  drive  0.000  held (no_drive)
      since  30 s -> damper 16.500  drive  0.000  held (no_drive)
      since  60 s -> damper 11.000  drive  5.000  held (cost)
      since  90 s -> damper  5.500  drive 10.500  held (cost)
      since 150 s -> damper  0.000  drive 16.000  ACTS
    OBLIGATION, value 30.0 at a present person, rung 4 floor 8.0
      since   0 s -> damper 22.000  act_p 10.000  ACTS

The brief's three values (30 s held, 90 s held, 150 s clear) and its other
clause (nothing clears inside the first minute) both hold. The weight must be
>= 20.0 to hold the mull at 90 s and < 23.6 to let a full obligation through
at 0 s; 22.0 sits inside that band and is design section 7's own magnitude
for a strong-but-not-absolute damper.

**The refusal's NAME is part of the result.** At 30 s it is `no_drive`, which
accrues nothing; at 90 s it is `cost`, which does. A door could not tell
those apart, and that difference is what 85 bought.

The reader is the inner life's `since_his_turn_s`, not a query typed in the
gate: `role='user'` IS NOT HIS TURN (the social layer writes `role='user'`
with `source='social'`), and the quiet gate paid that on 2026-10-13. `None`
is NO CONSTRAINT. One store read per tick, memoised on the monotonic instant
exactly as `_told_silent_damper` is.

## 4. The discharge (step 3)

A completed pass moves `mind.mood`'s `last_engaged_at`, which is the anchor
`restless_level` ramps from. **This gives rule 41's `mark_engaged` its first
production caller since the port** — one test, no call anywhere in `brain/`
or `mind/` — and its own docstring names the fault it was written against:
*"boredom (which only resets on emitting events) would never be relieved by
the quiet self-directed work it triggers"*. Before 202 a robot that had just
spent two minutes thinking was exactly as restless afterwards.

**It is read off the OUTCOME, not off the run id.** 198's `TierUnavailable`
is ADMITTED and dies, so `run_id` is truthy on exactly the passes that must
not discharge. `DISCHARGING_STATES = ("FINAL", "SILENT")`: a silent pass
thought and spent the engine time; an `ERROR`, an `ABORTED` and a timeout did
not. Results 198 measured the cost of the other reading — four receipt
windows consumed all six of the faculty's hourly passes on connection
refusals while the record said the outages cost nothing.

The row carries `discharged` either way, because an absence cannot answer the
question the first day's census asks. A missing mood row is `False` and
invents nothing.

## 5. The rows (step 4)

Unchanged, and that is the finding: the `mull` decision already gets a
`social.initiate`-shaped record, because `MomentTask` writes one row per
OCCASION with `drained` and `refused` as count dicts, and the pass writes
197's own row. A third row from `perform` would be one event in two spellings
with no field the other two lack.

So "the mull was wanted and held, by which term" is read off the occasion
rows — **bounded by scene changes rather than by a 60 s poll**, which is what
the ~384-rows-a-night exposure 5b names was about.

## 6. Tests (step 5)

49 arms in `test_inner_life.py`, 33 in `test_social_gate.py`, 20 in
`test_social_perform.py`, 14 in `test_social_decide_bind.py`, 9 in
`test_social_value_scales.py`.

The grep the brief asks for is an assertion instead: `not hasattr(il, ...)`
on each of the five constants, inside the arms that document their
replacement, so a reader who reaches the assertion also reaches the reason.

**Twenty-four arms and one helper were DELETED with the doors they asserted**,
and the deletion is recorded in the test file itself with the replacing term
for each group — a silent removal is the fault this repo's own rule warns
about. Two end-to-end pass arms were not deleted but RE-POINTED at
`InnerLife.mull`: the pass is unchanged and only its caller moved.

### 6a. What could not be driven end to end

**201 is not built.** `restless_level` still returns 0.0 in quiet hours, so
the brief's "non-zero need at 03:00" cannot be reached through the live
producer on this box. The night arm injects the value into the gate directly
and asserts what the GATE does; the live path from `drives.tick` through a
night need awaits 201. Recorded as untested rather than written as an arm
that passes for the wrong reason.

## 7. Faults of mine, found and fixed

1. **`_mull_candidates` read `mind.engagement`** — the invented key CLAUDE.md
   records by name. `read_state` fails open, so the fallback would have
   returned `None` for ever and been silently dead. The anchor is
   `state.mind.mood`'s `last_engaged_at`; an arm now drives the fallback at
   60, 75 and 210 minutes.
2. **`ACT_KINDS` carried a literal `"mull"`** beside `ACT_MULL`, two spellings
   in the module whose job is to be the one place a name lives.
3. **The discharge was read off `run_id`** until the arm for 198's class was
   written; `TierUnavailable` has a truthy run id.
4. **The block episode's tick count was off by one** on a kind change: the
   first cut incremented before closing the old episode.
5. **My own `-o addopts=` blinded a test run.** Dropping the whole addopts
   string took `--import-mode=importlib` with it and 23 arms failed
   `ModuleNotFoundError: No module named 'tests'` — the flags I chose removed
   the evidence, which is the fault 2026-10-14's `-q` doubling records, in a
   session that had read it. Re-run with only `-q` replaced.

## 8. Instrument faults found in OTHER people's tests, by adding a source

1. **`test_every_candidate_source_in_the_code_is_in_this_table` could not
   fail for the reason it named.** It derived `in_table` from the file's own
   table and compared it with a literal in the same file — the table asserted
   against itself, and a new producer in `moment.py` passed it untouched. It
   now reads the origin names out of `MomentTask._drain` BY AST.
2. **That table's rows were built at a wall that is 00:33 in the robot's
   zone**, and `restless_level` is 0.0 in quiet hours, so a mull row built
   there would have read 0.00 and "cannot act" — a source reported
   unreachable because the fixture was at night.
3. **`test_a_rung_THAT_IS_NOT_BUILT_is_refused_with_a_reason` typed `(6, 9)`**
   as the unbuilt rungs, in a test whose docstring says it does not restate
   the set. 202 built rung 6 and it went red correctly; the two smallest
   undesigned rungs are now derived from `BUILT_RUNGS`.
4. **197's blocked row had no per-episode guard** where the cap branch twenty
   lines below has had one since 186 (gx10-1's find, verified here at the
   writer). Latent only because the quiet trigger has never fired; 201 makes
   it fire at ~384 rows a night. Fixed at `e50f612a` as its own commit ahead
   of the door removal, because a fix that depends on two tasks landing in
   the right order is not a fix — and the reverse-apply reproduces the defect
   on the pre-fix code (60 rows for one episode), not merely a mutant of the
   fix. The branch then left with its door in the same task, and the guard
   stands as the protection for the window in which 201 lands first.

## 9. The reverse-apply

`bench/202/reverse_apply.py`, output at `bench/202/reverse-apply-2026-10-16.txt`.
**4 arms, 4 reproduced, 0 still green**, every file restored bytes-equal with
`git diff` identical to before and the baseline CLEAN.

| arm | restored | reproduced |
|---|---|---|
| 0 | the six production files from `origin/main`, as a SET | 6 failed |
| 1 | `VALUE_PER_RESTLESS = 1.0` (the raw level, 139.1) | 2 failed |
| 2 | `W_HIS_TURN = 0.0` (85's door, in its absence) | 5 failed, 1 passed |
| 3 | `DISCHARGING_STATES` widened to every terminal | 1 failed |

A whole-file restore does not decompose for this task — the four production
files import each other's new names, so restoring one alone reddens the
others for the wrong reason. Arm 0 restores the SET as a unit; arms 1 to 3
are line-level restores of the three load-bearing numbers, each asserting its
anchor count is exactly 1 before it writes.

Arm 2's one PASS is honest and is printed: with no damper the 150 s case
still clears, which is what that parameter asserts either way. An arm whose
every test reddens would mean the fade had no fixed end.

**This is the FOURTH hand-copy of this harness's shape** (152/164's, 189's,
192's, now this), and the fourth time its clauses have been re-typed. Brief
199 is the tool with the arms as data and is next in this box's queue.

`bench/192/reverse_apply.py` names three tests this task deleted. It is a
RECORD of 192's arm and is left alone; a reader who runs it today gets a
collection error, which is the honest state of a harness whose subject has
been replaced.

## 10. The receipts, and why there are two

**`gates202b` is the one this landed on.** Tree `0d4d5c13`, HEAD `305f798f`,
LIGHT by the classifier re-run on the real merged span (rc 0 over 22 paths),
10:50:40Z to 10:59:45Z: **`sum-of-exits 0 over 2 gates: lint 0 test 0`**,
8,973 passed, 25 skipped, `foreign=0` at every census, `dirty-lines-after 0`,
and the mid-gate control saw its own pytest (`own-cgroup=2 on attempt 2 of
20`), so the bracket zeros are readings and not arithmetic.

`gates202` ran first and is kept as what it is: a GREEN reading of MY TREE
ALONE (tree `ccccd4b5`, 10:35:15Z to 10:44:15Z, same verdict shape, 8,943
passed), superseded before it finished. I fetched during it and found origin
had moved eight CODE paths under me since `a1466a483` — 191's console commit
`0eb6fefd` with `app.py` (+12), four `brain/console/` files and three
contract test files. A rebase that changes a code path restarts the receipt,
so the union was taken rather than the first one pushed on.

**8,943 against 8,973 is +30, and it is reconciled per file**, not explained:
the thirty are 191's three contract files. A net is the shape that hides two
errors.

### 10a. What the two runs together establish, which neither does alone

The first whole-tree run of this work (10:45Z, before the union) read **23
failed, 8,920 passed**; `gates202b` reads **0 failed, 8,973 passed**. The
totals reconcile exactly (8,920 + 23 = 8,943), which is what says nothing was
hiding inside the reds. Of those 23:

* **5 were mine and real** — `test_social_initiate`'s `drained` set gaining
  `mull`, and four `test_social_told_silent` arms. The told_silent four are
  worth their own line: `base_wall`'s clock probe wrote `source='web'`, which
  IS one of `row_keys.HIS_TURN_SOURCES`, so from the moment `W_HIS_TURN`
  existed every gate in that file began life with a 22.0 damper **from a
  fixture**. The probe is the robot's own lane now (`source='social'`); it
  only ever existed to read the store's clock and prime the mining cursor.
  Three of the four then kept the damper in their expected totals rather than
  hiding it, because told_silent is CAPTURED FROM A TURN OF HIS: the two
  always co-occur, and the moment he says "not now" is by construction a
  moment his turn is 0 s old.
* **18 were not mine**, and are section 10b.

### 10b. A standing defect this task found and did not fix

All 18 were `tests/test_four_gates.py` arms that drive the REAL receipt
script, each voiding at exit 97 with no `RECEIPT end` line, because the box
census found a foreign pytest tree:

    VOID: census found 2 other pytest trees before lint
      CENSUS-PROC pid=299361 cgroup=…/hexapod-nightly-receipt.service

That is gx10-2's own nightly five-gate run, which fires at 09:30Z. **Those
arms stub `make` and then drive the real `tools/box_census.sh`**, which is
deliberately unforgeable — absolute path, no env override, the hole its own
tests left for ten days. So the nightly reds against any pytest on the box
INCLUDING ITS OWN SESSION'S, and the verdict becomes a property of what else
was running. gx10-1's framing is the one to keep: *the glob-parametrize fault
in a gate's clothing, where coverage was a function of disk state and here
the verdict is a function of process state.* A gate that fails on the clock
trains the push past it, and two red nightlies have already been attributed
to the tree.

The repair that keeps the census unforgeable is for those arms to drive a
COPY of the script in a tmpfs tree beside a stub census. Routed to the
planning session as its own brief; not taken inside 202.

**And the part of it that is mine**: I was running targeted `pytest
tests/rules/...` calls and one whole `make test` inside the nightly's own
gates. That is the 2026-10-02 overlap with the actor reversed, and the rule
it produced is the one I broke — two strands on one box are serialised by the
session that can see both, and a timer starting one of them does not change
who could see both. Recorded as a crossing in `docs/results/nightly-receipts.md`
and not absorbed into the nightly's verdict; the proof is unrecoverable
because pytest swept each `tmp_path`, so the mechanism is stated from my own
run's identical void and from the timing, never as a measurement of theirs.

### 10c. The union with 191, reconciled per file

gx10-1's 191 enumerates the five shapes `InnerLife._row` writes; 202 removed
three of them hours later. The enumeration kept is **theirs**, shrunk to two
shapes — the opposite of what we agreed, and better: it names each shape by
the keyword set its call site passes and prints an unknown shape's own line
and keywords, where mine asserted a bare count. My census is deleted and the
half that was only in mine is folded in beside theirs: `run` reaches neither
`_row` nor `_pass`, so the row rate is bounded by the gate's decisions and
not by `POLL_S`.

Their refusal assertions are STRONGER now rather than vestigial: `ledger` is
never pruned, so every historical `blocked`, `capped` and `cap_cleared` row
is still rendered by that view, and `_pass_line` draws a blocked row
byte-identically to a legitimate effect-free pass. The one honest loss is
that `cap_cleared`'s exclusion can no longer be EARNED — there is no writer
left to drive — so it is a fixture quoting the real call site, said in the
comment rather than hidden by the green.

**A leftover of mine their test caught**: 202 deleted `_cap_cleared` and
`_blocked` and left `TRIGGER_CAP_CLEARED` and `TRIGGER_BLOCK_CLEARED` behind
with no writer — the declared-and-unwired fault, from my own hand, found by
the test written for exactly that. The module already had the rule three
lines below in `TRIGGER_SCENE`: a spelling is kept when the ROWS carry it.
`cap_cleared` is kept (33 rows on his store plus every `capped` row behind
them); `block_cleared` is gone (`e50f612a` added that writer four hours
before 202 removed it and it never published, so no row anywhere carries it).
The test asserts the SPLIT, so the next shape has to say which side it is on.

## 11. The sum

Nine commits on `3f9edb8f`, on origin at `305f798f`, landed by
`merge-base --is-ancestor` after a fetch. gx10-1 publishes 201 and 202 in one
gated restart.
