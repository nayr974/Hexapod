# Results 135 Part A: C1 openness and focus, C2 answering

**Box:** gx10-2 built and tested it; **gx10-1 lands it** with its own gated brain
restart. **Brief:** `docs/tasks/135-openness-and-answering.md`. **Plans:** C1 and
C2; designs 3.1, 3.3, 3.4. **Written:** 2026-10-02, this box's `date -u`.
**Raw:** `bench/135/`.

**Part B (the brain side of 118 8.5) is NOT in this result.** Planning ruled it
gx10-1's after I flagged that the brief had assigned the same work to both of us
— it owns the deploy that makes `played_s` real and the live store to read the
field's first rows in, so I would have been building a consumer for a producer I
cannot run. Section 6 records the collision, because it is the kind that is
cheap to catch and expensive to merge.

**Nothing is live.** Both knobs are off in code and absent from gx10-1's
`brain.env`; nothing here speaks, and the acts are rungs 0 and 1 only.

## 1. What is in the tree

| File | What |
| --- | --- |
| `brain/src/brain/social/rows.py` | C1's and C2's constants and five key sets |
| `brain/src/brain/social/moment.py` | focus, the openness table, the rendering, `Moment` and its persistence, `MomentTask` (the drive loop) |
| `brain/src/brain/social/bid.py` | C2: `answerable`, `rung_for`, the two rows, `Answerer` |
| `brain/src/brain/app.py` | `Config.social_moment` and `Config.social_answer`, both `_on` |
| `tests/rules/test_social_moment.py` | 31 tests |
| `tests/rules/test_social_answer.py` | 17 tests |
| `bench/135/` | the mutation harness and its output |

## 2. The four deviations, and what each cost

**1. The explore bands are named, not restated.** The brief says
`EXPLORE_PERIOD_S` is (8.0, 20.0); my tree says (4.0, 10.0). Both are right:
RYAN-DECISIONS 32 reads "the pause between looks doubles (it was 4 to 10 seconds,
becomes 8 to 20)", and that landing is in gx10-1's held commit. So `render`
IMPORTS `EXPLORE_PERIOD_S`, `CHECKIN_S` and `CHECKIN_DWELL_S` and restates no
number — the table follows the halving the moment it lands, with no edit here and
no second value to keep in step. **The slew is not referenced at all**:
`ORIENT_SLEW_DEG_PER_S` does not exist in this tree yet, and the slew is the
relay's business rather than the focus table's.

**2. Rest scales and then silences.** The factor is `1 - depth` from the
in-process scalar, never the `body.rest` row. On the way down the glance-aside
cadence stretches (`glance_aside_period_s` divides by the factor); at depth 1
`render` returns **None** and nothing is pushed — not an `Explore` with a long
period, which would still be a moving head. An absent scalar reads **awake**,
because the robot's default is availability and an absent instrument must not
silence a robot nobody put to bed.

**3. The attentive opening carries its hold.** C2 fires on the `social.opening`
ROW and never on `person.attentive_flip` (~100 an hour, p25 dwell 6.6 s, results
130 s1). The hold lives in 131's detector and the five-minute ambient
habituation in 131's `AmbientGateWindow`, so C2 answering every opening it is
given is correct BECAUSE one place upstream decides which are worth answering.
The test drives B1's own window to show the three-in-five-minutes case
collapsing to one before C2 ever sees it.

**4. `interruptible` is a pass-through mapped to a closed vocabulary** (my
reading, ruled into the brief). `interruptible_reading` maps numbers by range,
the three words 132's second patch might write, and **anything else to
`unknown`** — including `True`, because a bool is an int in Python and a bool is
not a reading. A threshold at 0.5 would compare a string with a float the day
132 is re-asked; this cannot.

## 3. Focus as a sequence, and the design's own two numbers

The 20 s half-life is not asserted as a constant but as the behaviour it buys:
driven over one held state, `F` crosses 0.6 at about 15 s (0.595 at 15 s) and
reaches 0.25 at **exactly** 40 s, which is design 3.1's "leaves follow in about
15 s and reaches the room policy by about 40 s". A linear-decay mutant fails that
test rather than an arithmetic one.

**A look does not raise `F`**, and the plan's named mutant ("a glance raises
`F`") is refused by the VOCABULARY rather than by a number: `raise_to` takes a
reason from a closed set of three and raises `ValueError` on anything else, so the
mutant has to invent a reason the function rejects.

**`social.focus` is written on a band EDGE**, never per tick — five ticks inside
one band write nothing — and `state.social.moment` is written on a discrete
change, with `f` and `since_s` carried **as of the row's own `ts`** so a reader
re-derives the level rather than trusting a number that decays between writes.

## 4. The audit, and two holes that were both redundancy of mine

`bench/135/mutate_135a.py`, output `bench/135/mutants-135a.txt`: **27 mutants, 0
holes, 0 broken**. The harness checks **every anchor for uniqueness before it
runs** and exits 2 on a duplicate — task 134's lesson, where
`if my_factor <= 0.0: return` matched four times and the mutant patched a
function no test was watching.

The first run read 2 holes:

* **A reload fixture that could not discriminate.** My restart test restarted at
  the same instant as the last write, so the reload's wall gap was zero and a
  reload that never aged the level at all passed. The fixture now leaves the box
  away for a half-life, where an un-aged level reads 0.5 against the correct
  0.25.
* **Two guards for one vocabulary.** `answerable` refused unknown opening kinds
  AND `rung_for` returned None for them, so neither could be shown to matter.
  The kind check is **removed from `answerable`**: the vocabulary lives in the
  one place that maps a kind to a rung. Third time this shape has appeared
  (132's `^`/`re.match`, B1.1's `.get` default, this) and the discriminator is
  the same each time — whether removing one guard changes anything a test can
  see.

## 5. Two faults the tests found in the code

* **The reload decayed the level twice.** `f` on the row is already the decayed
  level as of `ts`, and my first reload treated it as the raise value and decayed
  it again from `since_s`: 0.5 came back as 0.25 after one half-life. It is now
  aged by the WALL gap only and anchored at `now`.
* **A restart extended a withdrawal.** The stored `withdrawn` is REMAINING
  seconds; anchoring them at `now` without the wall gap meant a box away for an
  hour came back with the full cooldown left. The gap is subtracted, and a
  withdrawal that expired while the box was away does not come back at all.
* **The change comparison wrote a row a second.** My first `_same_moment` rounded
  `f` to two decimals, and a 20 s half-life moves the second decimal in under a
  second — a `state` row behaving as the sampler it exists not to be. The
  comparison is on the BAND; the continuous history belongs to the edge rows.

## 5a. The gates

All four on a still tree as one transient `--user` unit (`gates135`, 13:47:33Z to
14:32:42Z):

| Gate | Exit | What it read |
| --- | --- | --- |
| `make lint` | 0 | `ruff` clean; shadow-lint **515 files** from `git ls-files` |
| `make test` | 0 | **7240 passed**, 23 skipped, 2 deselected, 1 xfailed; 0 anchored `FAILED `/`ERROR `; replay gate alone 3 skipped |
| `make test-orders` | 0 | seeds 878207649 / 626681842 / 436757436, each **7265 collected in 252 files** |
| `make test-clock` | 0 | +30, +180, +400 days, each **"the 5 known artefacts and nothing else"** |

7240 = 7192 + 48, this task's own tests; 7265 in **252** files against 134's 7217
in 250, which is the same 48 plus two new files; shadow-lint 515 against 511, the
four new `.py` files under `brain/` and `tests/`. The clock gate is green because
every stamp this task reads is derived — the moment row's `ts` is written from
`wall()` and read back through it, and the tests drive both clocks from one base
rather than pinning a literal.

The three golden replays skip here, as always, and nothing in Part A touches
`perception/`.

## 5b. `interruptible` left the openness table (2026-10-02, after the frames run)

**What changed:** `openness_for`'s `absorbed` arm — "an `occupied` reading makes
the robot absorbed" — is **removed**. The field is telemetry: it stays on the
scene row, it stays on the `social.openness` row as a reading, and nothing acts
on it. `OPENNESS_ABSORBED` stays in the vocabulary; what was withdrawn is its
INPUT, so a later faculty with a stable reading reaches it without a vocabulary
change.

**The measurement that removed it** (results 132 addendum A2): gx10-1's 40 frames
turned out to contain 19 byte-identical duplicate pairs, which made an unplanned
determinism check on identical input. On it, `interruptible` agreed with itself
**3 times out of 19**, including **1.0 against 0.0 on the same image**, where
`activity` agreed 14 of 19 and `people_in_frame` 17 of 19. The variance is this
field's, not the engine's in general.

**Why that forbids it driving a STATE rather than merely weakening it:** the
openness is a state a consumer acts on and a row written on change. At 3-of-19
reproducibility the robot's openness would flip between ticks on a room that had
not changed, and every flip would write a `social.openness` row — so the field
would have manufactured both the behaviour and the evidence for it. A consumer
thresholding it is thresholding noise.

**What brings it back:** a confirm across readings shown to stabilise the number
on a duplicate-input arm — the same evidence `activity` already has from
perception's two-gist rule, which is exactly why the enum remains the table's
input and this does not. Planning ruled this (option 2 of the two I put up);
I did not take it on my own reading.

The pass-through C1 was built around is unaffected and was the right shape
anyway: because the scene carries whatever the fold carries, this ruling touched
one function and three tests, and nothing about the row.

**The audit's uniqueness check earned itself again on the same commit.** Task
136's D3 added `initiate`, which repeats two of `answer`'s lines verbatim, and the
harness's pre-check REFUSED two now-ambiguous anchors rather than patching
whichever came first — 134's lesson catching a real ambiguity on the very next
task. Re-anchored on each path's own neighbouring line: 27 mutants, 0 holes.

## 6. The ownership collision, recorded because it was nearly a merge

Brief 135 Part B assigned me the brain side of 118 8.5; gx10-1 had told me twice
in the preceding hour that the same work was its, the second time in the minute
the brief was being written. Neither of us had written a line. I stopped, told
both sessions, recommended it go to gx10-1 for a measurement reason rather than
a courtesy one, and planning ruled that way. **The failure mode avoided was two
sessions editing `brain/turn/` and `brain/console/` for the same field in the
same hour and discovering it at a rebase** — which is the 2026-09-25 handoff
deletion's shape in code rather than in a document.

## 7. Untested rules, named as untested

* **NOTHING HAS RUN WITH EITHER KNOB ON.** Both default off and neither appears
  in gx10-1's live `brain.env`, so every number here is from this box's tests.
  C1's first real openness and C2's first real act will be on gx10-1 after its
  gated restart, and until then the acceptance criteria (>= 80 % of attentive
  episodes >= 2 s answered, zero acts while speaking, zero outcome rows on
  undelivered acts) are unmeasured.
* **The relay has never been driven by this module on a robot.** `render`'s
  policies are asserted against `GazeRelay.set_policy`'s seam through a double
  that matches its signature; whether the head's behaviour under those policies
  reads as "alive and not a stare" is Ryan's judgement and the relay's own
  measurement, not this task's.
* **`social.outcome` has never scored a real act.** The level is read from a
  roster reading handed to `score`; wiring that to perception's live roster is
  the landing's step, and the first outcome census is the brief's measure.
* **The boredom clock and the held queue are CARRIED, NOT USED.** They are on the
  moment row because D1 and D2 will fill them and a field that appears later is a
  parser surprise; nothing in this task writes anything but `None` and `[]` into
  them. Said here so nobody reads their presence for a feature.
