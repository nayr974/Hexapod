# Results 205: the receipt tests' verdict is not a function of the box's processes

Box: gx10-2. Brief: `docs/tasks/205-…md`. Author: gx10-2, 2026-10-16.
**Serves: none** (receipt tooling; no behaviour of the robot). No row of
`docs/architecture/personality.md` moved and none should.

## 1. What was wrong

`tests/test_four_gates.py` stubbed `make` and then drove the REAL
`tools/box_census.sh`. That tool is deliberately unforgeable — an absolute
`$REPO/tools/box_census.sh`, no env override — which is the property 161 spent
ten days earning and which must not be weakened. The consequence was that
**eighteen arms voided at exit 97 whenever any other pytest existed on the
box**, and the message they produced named the tree they were run against:

    VOID: census found 2 other pytest trees before lint
      CENSUS-PROC pid=299361 cgroup=…/hexapod-nightly-receipt.service

gx10-2's nightly runs `make test`; `make test` collects this file; the file
drove the real census; the census saw the nightly's own pytest. **A gate
reddening against its own session's work.** Both nightlies of 2026-10-16 came
back RED, and a reader who did not dig would have attributed both to the tree.

The shape is the glob-parametrize fault in a gate's clothing: there the
COVERAGE was a function of disk state, here the VERDICT is a function of
process state. A gate that fails on the clock trains the push past it, and a
nightly that reds on the box's own activity trains the morning reader to
ignore red — which is how the next real regression gets read past. (The
framing is gx10-1's; it is better than the one this box first used.)

## 2. The repair (step 1)

The arms drive a **copy** of `four_gates.sh` in a tmpfs tree beside a **stub**
census, so the tracked census stays unforgeable for every real receipt.

`_sandbox(tmp_path, census=…)` builds a root that is a real git repository —
the script compares its derived root against `git rev-parse --show-toplevel`,
so a bare directory is refused by design — carrying the two files the script
asserts (`pyproject.toml`, `Makefile`), the copied script, and the stub at the
path `$REPO/tools/box_census.sh` resolves to from the copy.

**Only the census is stubbed.** `module_level_skips.py` is COPIED, not
stubbed: the census is the one tool whose answer is a property of the whole
box rather than of the tree under test, and every other tool the script
reaches is deterministic given its input. Stubbing those would make the arms
agree with a fixture instead of with the tool.

Two faults of mine on the way, both found by driving rather than reading:

* **The stub keyed on the gate name and the mid-gate sampler read
  `own-cgroup=0`**, so the receipt VOIDed and the arm looked exactly like the
  defect 205 exists to remove. `four_gates.sh` calls `census before "$g"`,
  `census after "$g"` and `census during "$gate"`, and only the FIRST argument
  reaches the stub (`CENSUS_WHEN="$when"`). The key is the phase, not the gate.
* **The OWN row needs a live pid, and a literal would be dead by read time.**
  The stub expands `$PPID` — `four_gates.sh` itself, which is in the receipt's
  own cgroup, which is what `own-cgroup` counts.

`test_THE_STUB_CENSUS_PRINTS_THE_REAL_CENSUS_FORMAT` drives the real tool
through its own `--stdin` and compares field by field, so the stub cannot
drift from the thing a receipt runs.

## 3. The property, driven before and after (step 2)

`test_A_SECOND_PYTEST_ON_THE_BOX_DOES_NOT_CHANGE_THE_ARMS_VERDICT`: with a
real second pytest alive on the box, the sandboxed copy is green
(`sum-of-exits 0 over 5 gates`) and the TRACKED script, at the same instant
and against the same process, **voids at exit 97** — and the void is asserted
to name that process's own pid, so the arm cannot pass on somebody else's
tree.

**A FAULT IN THE FIRST VERSION OF THIS ARM, and it is the census being
right.** The forged pytest was a `subprocess.Popen`, which is a child of the
pytest running the test and therefore lands in the SAME cgroup as the
receipt — so `census()` counted it OWN, the tracked script ran GREEN, and the
"before" half proved nothing. The nightly's pytest was foreign because it ran
under `hexapod-nightly-receipt.service`, not merely because it was another
process. The forged tree is now a transient `--user` SERVICE, the only
launcher that gives a job its own cgroup here and the exact shape the nightly
has. It is stopped **by its unit name**, never by a pattern.

The precondition is READ, not slept on: the arm polls the real census until
the forged pid appears in it *and* its cgroup differs, and fails loudly if it
never does — otherwise the arm's premise would be a guess about scheduling.

## 4. The two failures the census does NOT explain (step 3)

The brief named them `test_arm_watcher` 1 and `test_reconcile_collection` 4.
**Read by name out of the log, the reconcile file is nine, not four** — the
brief carried a relayed count and the first version of the `nightly-receipts`
row repeated it. Ten in total.

They are **not open: they were a real defect, already fixed**, and the
disposition is a reproduction rather than an argument.

| tree | the two files |
|---|---|
| `b8f25d35` (the 00:59Z nightly's origin/main) | **10 failed**, 21 passed |
| `7a24dea6` (today) | **31 passed** |

Reproduced in the nightly's own shape — a detached worktree on `/dev/shm`
with `UV_PROJECT_ENVIRONMENT` and no `.venv` in the tree — so the environment
is excluded as the cause: at `7a24dea6` that same shape gives 31 passed. The
cause is in the failure's own words, `no interpreter at …/repo/.venv/bin/python`:
192's fixtures assumed a `.venv` that **no worktree has**, which gx10-1 had
already found and named in that very commit's own handoff. Fixed at
`4efed15b`, committed **02:07:44Z — 1 h 08 m after that nightly started and
7 minutes after it ended**.

**So the nightly's one GENUINE red of the day was invisible among the census
noise**, which is the cost of section 1 stated as a measurement rather than a
worry. What the nightly lacked was any line telling a known, already-fixed
defect from a new one — the same gap the census family leaves at the other
end.

### 4a. The chain, which is the strongest statement of why 205 exists

gx10-1's wording, and it is sharper than "the verdict is a function of
process state":

1. gx10-1 found the `.venv`-in-a-worktree fault and **wrote it into the
   handoff of `b8f25d35` itself**;
2. the 00:59Z nightly then ran against that very commit and carried its
   consequence as ten anonymous anchored reds;
3. the fix landed 1 h 08 m later at `4efed15b`;
4. and BOTH boxes read those ten as census noise for most of a day, because
   eighteen census-voids were sitting in the same column. The brief's relayed
   count of four, which this box repeated in the table, is the same noise one
   layer up.

**The defect was known, documented, and still invisible.** That is not a
census fault — it is a genuine red made invisible by one, which is a
different and worse thing than a gate crying wolf. A gate that cries wolf
trains a reader to ignore it; this one buried a real finding by its author's
own hand while the author was looking at it.

## 5. The attribution (step 4)

`docs/results/nightly-receipts.md` carries both of today's reds with their
causes, the 00:59Z row corrected from "a separate open question" to the fixed
defect above, and **gx10-2's own crossing named**: targeted `pytest
tests/rules/…` calls and one whole `make test` run inside the nightly's own
gates while 202 was being built. That is 2026-10-02's overlap with the actor
reversed, and the rule it produced is the one that was broken — two strands on
one box are serialised by the session that can see both, and a timer starting
one of them does not change who could see both.

## 6. Also in this push, found by gx10-1 and verified here

`moment.py`'s mull fallback cited `drives.py:288-298` and `:292`. **202's own
insertions moved them** — `VALUE_PER_RESTLESS` and `VALUE_PER_EVENT` sit above
`tick`, which is now `:339` with its `last_engaged_at=` read at `:348`. So
both citations were wrong the moment they were written: 167's case exactly, a
citation taken from a pre-edit read of a file the same change is editing,
which the author cannot catch by re-reading because the lines moved under
their own hand. gx10-1's replacement was itself one line off (`:347`), which
is the argument for the repair this repo already prescribes: **name the
pinned thing, not the number.** The comments now name `drives.tick` and its
`last_engaged_at=` keyword, and `mood.fresh_state` / `mood.mark_engaged`
rather than three more line numbers.

## 6a. gates205 went RED, on an arm I wrote two hours earlier

`sum-of-exits 2 over 2 gates: lint 0 test 2`, one anchored failure:
`test_social_told_silent.py::test_A_RAISING_READ_IS_NO_DAMPER_rather_than_a_full_one`,
mine, from 202's told_silent repair.

    assert 19.983516653378807 == 19.983333333333334 ± 2.0e-05

**A TOLERANCE FINER THAN THE CLOCK THE QUANTITY COMES FROM.** The arm
computed its expectation from the literal 11.0 s its MONOTONIC fixture clock
had advanced, while `W_HIS_TURN` is derived from `since_his_turn_s`, which
measures against the WALL from a `turns.ts` **the store wrote at its own
instant**. The millisecond between that write and the fixture's clock base
makes the true elapsed 11.001 s. At `rel=1e-6` the allowance is ±2.0e-5 and
one millisecond of elapsed moves the damper by 1.8e-4 — nine times the
tolerance.

It passed five times locally and failed in the receipt, which is the
signature exactly.

The repair is structural rather than a looser bound: the expectation now
comes from **the same reader the gate uses**, so the jitter appears on both
sides and cancels, and the arm becomes what it was meant to be — an assertion
about the FORMULA (a linear fade of `W_HIS_TURN` over `HIS_TURN_FADE_S`)
rather than about a clock. The tolerance stays tight without being a flake,
and the elapsed is bounded (`11.0 <= since < 11.1`) so a reader can see what
the arm assumes.

**THE SIBLINGS WERE CHECKED RATHER THAN ASSUMED**, because "I fixed the one
that failed" is how the second instance is found by somebody else. The two
other arms carrying the same term assert at `rel=1e-3`:

| arm | total | tolerance | 1 ms of jitter moves | margin |
|---|---|---|---|---|
| told_silent at +10 s | 45.870 | ±0.04587 | 0.00018 | 250x |
| the blame arm, muted + speaking | 75.870 | ±0.07587 | 0.00018 | 420x |
| **the arm that failed** | 19.983 | **±0.00002** | 0.00018 | **0.11x** |

And the `test_social_gate.py` arms are immune by construction: `_gate_at`
sets the wall to `stamp + since` exactly, so there is no store-written stamp
in their arithmetic at all.

Five green runs is not the evidence here and is not offered as it — at an
unknown failure rate five runs says very little. The evidence is the
mechanism: the jitter is now on both sides of the comparison.

### 6b. And it went red a SECOND time, on the bound I added to fix it

`gates205b`: `sum-of-exits 2 over 2 gates`, same arm.

    assert since is not None and 11.0 <= since < 11.1
    AssertionError: 10.999000072479248

**I had assumed the jitter could only run one way.** It cannot: `base_wall`
writes the CLOCK PROBE first and `say()` writes HIS turn a few milliseconds
later, and `since_his_turn_s` reads the latter — so the elapsed is 11.0
MINUS the gap between those two writes, never plus. Two reds on one arm: the
first from a tolerance finer than the clock, the second from reasoning about
a stamp instead of reading **which row it comes from**, which is this repo's
oldest lesson and which I had already applied correctly four lines above when
I made the probe `source='social'`.

The bound is now direction-agnostic (`abs(since - 11.0) < 0.1`) — loose
enough for the write gap, tight enough that a clock-domain crossing, which
moves this by an hour or a decade rather than a millisecond, still fails it.

**The honest shape of this section is that the receipt caught the same arm
twice and local runs caught it neither time.** That is the argument for the
receipt being what gates the push, stated as two events rather than one: a
local green cannot see a flake, and it is affordable to find out only because
ruling 76 made this mode LIGHT. gates202b caught nothing because there was
nothing to catch; gates205 and gates205b each caught something five and eight
local runs respectively could not.

## 7. What this does not do

It does not make the nightly green by itself: it removes one cause of red.
The acceptance asks for the first green nightly after the landing cited by
date, and that is **owed** — the next run is 2026-10-17T09:30Z and this file
is updated with its verdict then. Recorded as owed rather than implied.
