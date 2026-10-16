# Results 204: a receipt never dirties the tree it certifies, and the live set is deselected by name

Box: gx10-2. Brief: `docs/tasks/204-…md`. Author: gx10-2, 2026-10-16.
**Serves: none** (receipt tooling; no behaviour of the robot). No row of
`docs/architecture/personality.md` moved and none should.

## 1. The two defects, and why one of them reaches the robot

Both were made visible by LIGHT (193), and both lived in one fixture.

**`live_out_dir` wrote into the tracked tree.** `tests/conftest.py`'s
`LIVE_ROOT` was `bench/08/live/`, so a `live` test's output dirtied the tree
*during the gate that reads the tree*. gx10-1's gates191d: the push gate
refused the byte-identical receipted tree (`TREE DIRTY (1 lines)`), the
directory was moved aside by hand, and no two receipts could run back to back
because `receipt_mode.py` refuses a dirty tree at rc 2.

**And the reason the directory existed at all is the half that reaches the
robot.** The 11 `live` tests SKIPPED THEMSELVES when the tier was down, and a
FULL receipt stops Tier A before its gates (162) — so they had never run
inside one. LIGHT stops nothing. So under LIGHT the same `make test` RAN
them, **against the robot's serving engine**, as a side effect of certifying
a tree. A receipt that certifies a different set depending on which mode it
happens to run in, and that sends requests to the live engine to do it.

## 2. Deselected by name, in every mode (step 1)

    -m "not replay and not live"

in the Makefile's `test`, `test-orders` and `test-clock` recipes.

**In the Makefile and not in `four_gates.sh`**, because the gate invokes
`make <gate>` and the recipe owns the selector — a change in the script could
not reach it, and an arm asserting on a stubbed `make`'s argv would be
asserting about the stub. So the arm reads the recipes instead.

**A skip is a property of the box at that instant; a deselection is a
property of the command.** Only the second makes LIGHT and FULL certify the
same set, which is the whole point: before this, what a receipt covered
depended on whether the engine happened to be up.

`make test-live` is added as the deliberate runner 162 ruled must exist: "a
landing that touches a live test's subject runs the `live` set by hand with
the engine UP in the publish step line".

Measured: `-m live` collects **11**; `-m "not replay and not live"` collects
8,997 of 9,010, **13 deselected** (the 11 plus the 2 replay-marked).

## 3. The receipt names the live set OUT OF SCOPE, by count (step 1)

    live-set OUT OF SCOPE: 13 deselected by `-m "not replay and not live"`,
      so LIGHT and FULL certify the same set; `make test-live` runs it on
      purpose with the engine up (162)

**The count and not the fact**, because "deselected" with no number reads the
same whether 11 or 0 were held back. And the absent case is loud:

    live-set UNREAD: no 'N deselected' in test.log. THIS IS NOT A ZERO:
      the selector may have stopped matching, which would put the live tests
      back inside the receipt against the serving engine.

That branch earns its volume for gx10-1's reason: **it is the one failure of
204's that reaches the robot rather than the record.** A marker that silently
stopped matching would put eleven live tests back inside every receipt, and
the symptom would be a green receipt with POSTs to Tier A inside its own
window — a convincing green over the exact thing 204 removed.

## 4. The output leaves the tree (step 2)

`LIVE_ROOT` is `~/bench-archive/08-live/<stamp>/`. `HEXAPOD_LIVE_OUT_DIR`
still overrides. The committed `bench/08/live/` directories are untouched:
they are the record of the runs that made them and three are cited in results
files.

`~` and not a repo-relative path, deliberately: every receipt on gx10-1 is
taken in a WORKTREE, and a repo-relative default would put one run's output
in a tree that is about to be deleted. This is CLAUDE.md's long-running-writer
rule applied to a test fixture — a live writer's file does not live in the
worktree, and `bench/NN/` receives one deliberate copy when a record is
wanted.

**THE BRIEF SAID THREE USERS; THERE ARE TWO.** `test_model_gateway.py` and
`test_context.py` use the fixture (five call sites between them);
`test_enrolment_wake_replay.py:633` only MENTIONS `HEXAPOD_LIVE_OUT_DIR` in a
comment. A grep for the name finds prose as readily as a dependency, which is
the distinction `tools/union_check.py` exists for. No test ASSERTS the old
path; the docstrings that described it are updated.

## 5. The arms (step 3)

Six new, 90 in the file, all green.

| arm | what it pins |
|---|---|
| `…LIVE_SET_IS_DESELECTED_BY_NAME_IN_BOTH_MODES` | the selector in all three recipes, read out of the Makefile, plus `test-live` existing |
| `…NAMES_THE_LIVE_SET_OUT_OF_SCOPE_BY_COUNT` | the count reaches the receipt |
| `…LIVE_COUNT_READS_UNREAD_AND_NOT_ZERO…` | the absent case is loud, not clean |
| `…LEAVES_THE_TREE_IT_CERTIFIES_EXACTLY_AS_IT_FOUND_IT` | `git status` before == after, asserted from OUTSIDE the script as well as by its own `dirty-lines-after` |
| `…A_DIRTY_TREE_IS_NAMED_AND_NOT_ONLY_COUNTED` | the planted `bench/08/live/<stamp>/` appears by path |
| `…DIRTY_LIST_IS_BOUNDED_AND_CARRIES_PATHS_AND_NOT_CONTENT` | ten-path bound, and no file content in a published record |

### 5a. A dirty tree is NAMED and not only counted

`dirty-lines-before 1` says the tree is dirty and not **which file**. That is
precisely the ten minutes gates191d cost: the one line was
`bench/08/live/<stamp>/`, written by the receipt's own test gate, and finding
that out meant a `git status` by hand mid-push. The count stays —
`receipt_mode.py` refuses on it and a reader comparing before with after
wants the number — and up to ten paths go beside it.

**Bounded, and paths only.** A receipt is a published record: a tree with
three hundred dirty files would otherwise put three hundred lines in a record
whose count already says how many there are, and the tree can hold HIS WORDS
(a results file quoting a turn), so the list carries paths and never content.
An arm asserts both bounds.

### 5b. Two fixture faults of mine, both the same shape

**Git collapses an untracked tree to its topmost new directory.** Planting
`bench/08/live/<stamp>/gateway-live.txt` in a sandbox with nothing committed
under `bench/` gives `?? bench/` — so the first version of 5a's arm asserted
a path the real case never produces. In this repo `bench/08/live/` already
holds committed runs, so a new stamp directory shows at its own path. The
sandbox gained a `tracked` argument and the fixture now reaches the REAL
shape rather than the convenient one.

Same fault in the bound's arm: fourteen new files in one new directory is
ONE porcelain line, not fourteen. They are fourteen tracked files, modified.

Both are the fixture-reaches-the-state-by-the-production-path rule (171's):
a fixture that arrives at its state by a shortcut tests the shortcut.

## 5c. The count is the instrument, not the branch (gx10-1's gap)

**The line prints 13, not 11, and its first reader subtracted the wrong
way** — within the hour, and about to assert 11 against it on their next
receipt, which would have been a red that was the instrument working. That
is the worst kind of false finding, because it looks exactly like the hazard
being watched for. My wording caused it: I called it "the live set named out
of scope by count" and the count is the EXPRESSION's, `live` plus `replay`.
The line now says which part is which.

And the sharper half of their question: **can the number read right on a
tree where the marker matched nothing?** Working it through — if `live` were
renamed, `not live` would match every test, the `live` term would deselect
zero, and the line would read `2 deselected`. So the number does move. But
only a reader who knows 13 is expected can see it, and nothing in the tree
said so, which left the UNREAD branch carrying the whole weight.

`test_THE_DESELECTED_TOTAL_IS_TIED_TO_THE_TWO_SETS_IT_CLAIMS_TO_BE` closes
it, from the collections and never a literal: `-m live` must collect a
NON-ZERO set, `-m replay` likewise, the receipt's printed total must equal
their sum, and `everything - (not replay and not live)` must equal that sum
too — so the expression is read by what it DOES and not by the recipe's
text, which is the other arm's job. A renamed marker now fails the number
rather than printing a plausible figure.

**The arm's own reader was wrong first**, which is worth recording because
it is the same family: pytest prints `N/M tests collected (K deselected)`
with a marker and `N tests collected` without one, and the first version
knew only the first shape, so the whole-tree case failed on the reader
rather than on its subject.

**gates204 was stopped 70 seconds in to put this arm in**, by unit name, and
re-run. Landing 204 without it and adding it afterwards would have cost two
FULL receipts where stopping cost one. The stop is also the first live
reading of 192's own verdict logic: the watcher wrote `LOST MEASUREMENT
result=success exit=killed status=TERM`, not DONE — which is the fix 192
made after a killed unit reported DONE, confirmed by a kill nobody staged
for it.

## 5d. The live-set line was right only because the receipt was red

**gates204c was GREEN and its own new line was wrong.** Three lines below a
summary reading `13 deselected`, the receipt printed:

    live-set OUT OF SCOPE: 9016 deselected by `-m "not replay and not live"`

`make test` runs TWO pytest invocations: the main suite under
`-m "not replay and not live"`, then the Makefile's "the replay gate, alone:
nothing else in the suite is live" step under `-m replay`, which deselects
everything that is not a replay. The extractor took `tail -1` of the log's
`N deselected` matches, so it reported the replay-only run's figure as the
live set.

**It survived gates204b because that receipt was RED.** `make` stopped at the
failing main suite and never reached the second invocation, so the log held
one summary line and the number read 13 — right, and right only because an
earlier gate had failed. In gx10-1's words, which this section adopts:

> An instrument whose correct answer depends on something else going wrong
> cannot be validated by a green run.

I had quoted that 13 to gx10-1 twice before reading the green receipt's own
output, once as a measured fact and once as a correction of their 11. The
green receipt was not pushed.

**The second witness, and what it changes.** gx10-1's `.union-test.log` from
2026-10-16T11:34:06Z, on their tree and their Makefile state:

    8982 passed, 23 skipped, 2 deselected, 1 xfailed
    2 passed, 1 skipped, 9005 deselected

Two boxes, two Makefile states, two different pairs, the same structure. So
the two-invocation shape is **the Makefile's, not 204's**: a defect 204 made
VISIBLE, not one 204 introduced, and a `tail -1` extractor over that log has
been wrong on every green run since the replay step was split out. One box's
pair of numbers is a coincidence; two boxes' is a shape.

**The arm file was green over it.** Every prior arm in
`tests/test_four_gates.py` stubs `make` with ONE summary line — the stub was
tidier than the thing it stood for, in the file whose job this week was
closing exactly that gap.
`test_THE_LIVE_SET_COUNT_COMES_FROM_THE_FIRST_PYTEST_NOT_THE_LAST` drives the
real two-summary shape, asserts the FIRST figure is the one printed, asserts
the second is NOT, and asserts the new explanatory line names it. It was
reverse-applied to red (`head -1` back to `tail -1`: FAILED at the 9016
assertion) and the script restored byte-identical to its snapshot.

**The fix prints rather than chooses.** The extractor counts how many
invocations deselected anything; above one, a second line names the later
figures and says why they are not the live set. A figure silently chosen from
several is how this line was wrong twice.

**Scope.** The live-set block is inside `if [ "$g" = "test" ]`. `test-orders`
runs three pytest invocations and prints no live-set line at all. That is
deliberate and it is not a zero.

## 6. What this does not do

It does not change any of resting's three doors, and it does not make the
`live` tests runnable in a receipt — it makes them deliberately runnable
OUTSIDE one. Whether the live set should run anywhere automatically is 162's
question and is unchanged.

## 7. The receipt

**gates204d, GREEN.** Mode FULL. Reasons, all three the shared-test-
infrastructure clause of `receipt_mode.py`: `Makefile`, `tests/conftest.py`,
`tools/four_gates.sh`. Span 8 paths (`origin/main..HEAD`).

    HEAD  caed161cdf789da2ce723f5ca80e925593677a4a
    TREE  b420c57a36939850360bea40b97ba9a67a3f6bc4
    start 2026-10-16T14:37:06Z   end 2026-10-16T15:40:21Z
    dirty-lines-before 0         dirty-lines-after 0
    sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0
                                 test-orders 0 test-clock 0

    lint          0   14:37:06Z -> 14:37:10Z
    test          0   14:37:10Z -> 14:46:07Z
                      8992 passed, 14 skipped, 13 deselected, 1 xfailed
    test-overlay  0   14:46:07Z -> 14:46:34Z   34 passed
    test-orders   0   14:46:34Z -> 15:13:22Z   three orders, 8992 passed each
    test-clock    0   15:13:22Z -> 15:40:21Z

The clock gate's instrument is its own `--check` verdict line, never an
anchored `^FAILED ` count: it read `OK: the 5 known artefacts and nothing
else` at +30, +180 and +400, so the five FAILED lines per offset are the
declared artefacts and nothing of this span's is under them. anchored-FAILED
0 and anchored-ERROR 0 after every gate.

The midgate census PASSED on attempt 2 of 20 after 3 s (`own-cgroup=2`, the
`uv run pytest` wrapper and its `.venv/bin/python …/pytest` child), so the
ten bracket zeros in this receipt are readings and not arithmetic. foreign=0
at every census. The grid was NOT CONSULTED (no `--window-minutes`); no
outage was declared, and a gx10-2 receipt stops nothing.

**The live-set lines, read correctly for the first time:**

    live-set OUT OF SCOPE: 13 deselected by `-m "not replay and not live"`
      on this gate's FIRST pytest -- that total is the LIVE set PLUS the
      replay-marked tests, not the live set alone
    live-set: this gate ran 2 pytest invocations that deselected something.
      The count above is the FIRST one's; the later ones deselect by their
      OWN expressions (9017 deselected) and are not the live set

9017, not the 9016 of gates204c: the replay run's deselect total moves with
the suite's size, which is itself why it cannot stand in for the live set.

**Three receipts for one task.** gates204b red (one defect in five gates,
mine: §5b). gates204c green and unpublishable (§5d). gates204d green and
pushed. Each was announced per run directly to gx10-1 with its tree and due
time (183's rule), and gx10-1 held all pushes — code and docs — across the
window, so each receipt certified the union it was taken on.

**Landed.** Pushed through `tools/push_gate.sh --push b420c57a…` at
2026-10-16T15:41:06Z; `ON ORIGIN caed161cdf789da2ce723f5ca80e925593677a4a`.
Verified after a fetch:
`git merge-base --is-ancestor caed161c origin/main` → true.
