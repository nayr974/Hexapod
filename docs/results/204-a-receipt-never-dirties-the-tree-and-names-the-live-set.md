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

## 6. What this does not do

It does not change any of resting's three doors, and it does not make the
`live` tests runnable in a receipt — it makes them deliberately runnable
OUTSIDE one. Whether the live set should run anywhere automatically is 162's
question and is unchanged.

## 7. The receipt

To be written when it closes.
