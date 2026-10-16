# Results 195: the decay pass leaves a ledger row (gx10-2)

Brief: `docs/tasks/195-the-decay-pass-leaves-a-row.md` (the planning session,
2026-10-16). Box: gx10-2; no publish — gx10-1 publishes with its next gated
restart and names it from the diff.

**Serves `docs/architecture/personality.md` section 6.2** (curiosity's three
budgets and their decay). **The 6.2 audit row's note is gx10-1's to move at the
publish**, carrying the row's first appearance; this box cannot take that
reading because it has no store.

This file also carries **193 step 7's query** (`tools/window_cost.py`), ruled
into this landing because `mind/` plus a `tools/` query classifies LIGHT and
would otherwise have cost a second receipt.

## 1. The two rows

| | event | carries |
|---|---|---|
| the pass | `curiosity.decay` | `decayed`, `abandoned`, `over_cap`, `open_before`, `open_after`, `archived` (reasons by KIND) |
| a drop | `curiosity.drop` | `kind`, `budget` |

Both `source = "memory"`, which is a **deviation from the brief** and the one
engineering choice in this task worth arguing.

### 1a. Why `memory` and not `mind`

The brief says `source='mind'`. Read before writing:

* **There is no `source='mind'` anywhere in this tree.** Taking the brief
  literally would mint a new source named for the PACKAGE.
* **Every faculty's ledger source is named for the FACULTY** — `mood`, `loom`,
  `belief`, `becoming`, `replay`, `social`, `integration`.
* **`curiosity.py` already declares its own**: `LEDGER_SOURCE = "memory"` at
  `:69`, which until this task was **declared and never used** — the only
  reference in the file was its own assignment. A name with no writer, which
  is the week's recurring shape in miniature.

So the rows go where the module says curiosity's rows go, and the event names
carry the faculty, so a census of `memory` separates them by `$.event`. If the
planning session wants `mind`, it is one constant and I will move it — but a
source is a contract for readers, and a reader censusing curiosity's rows will
look where curiosity's other rows are.

### 1b. What the row carries, and what it must never

**Counts and kinds only.** A `curiosity.<slug>` key IS his content — that is
why the `state` table's keys are counted by prefix and never listed — so the
rows carry numbers and the archive REASONS as closed kinds. A parametrised
must-fail refuses any key named `slug`, `subject`, `text`, `question` or `key`,
**and** asserts the seeded curiosity's own key appears in no VALUE at any key,
because the first way this would leak is not a field called `slug`.

`open_before` is the denominator. Without it a row of zeros cannot distinguish
"nothing to do" from "nothing there", which is the distinction the brief's
second test exists for.

### 1c. The kind is the budget's name, not the writer's sentence

`drop_curiosity`'s `why` for an overflow is `over the ephemeral budget (10)` —
the cap's VALUE is in the string. Grouping on it would make the cap part of the
series key, so **changing a cap would split one series in two with nothing
saying so**. `drop_kind()` folds those to `over_cap:<budget>`, passes the three
declared reasons through, and maps anything else to `other` rather than
forwarding an unvetted string into a row whose whole contract is counts and
kinds.

## 2. Step 3: neither `row_keys` module declares mind rows, so nothing lands there

The brief made this conditional — "if either declares mind rows (read the
modules first)" — and the condition is **false**. Read:

* `brain/src/brain/row_keys.py` (3,202 lines) and
  `perception/src/perception/row_keys.py` (1,794) declare **perception's**
  ledger events and state keys: `tick_summary`, `person.enter`, the SEV events.
* Neither declares a mind LEDGER event. `grep -E '^[A-Z_]+ = "(mood_history|
  reflective_pass|curiosity\.[a-z]+|loom\.[a-z]+|belief\.[a-z]+)"'` over both:
  **none**. `mind.mood` appears in a comment about a STATE key; loom's pass row
  appears in prose.

Adding `curiosity.decay` would make it the first mind row in a perception
declaration and put a new name under the two-modules-agree test for no reader's
benefit. Recorded rather than done.

## 3. The drives, and the reverse-apply

`bench/195/reverse_apply.py --base origin/main`:

```
step 1  the decay pass records only a state row the next pass overwrites
  sanity `grep -c DECAY_EVENT`  post-195 2  ->  pre-195 0
  REPRODUCED  3 failed
step 2  drop_curiosity writes no ledger row
  sanity `grep -c curiosity.drop`  post-195 2  ->  pre-195 0
  REPRODUCED  2 failed
2 arm(s), 2 reproduced, 0 still green
```

Two arms and not one because the two writers live in different modules:
restoring `curiosity.py` alone leaves `drop_curiosity` writing its row, and an
arm that reddened for the other file's change would be measuring the wrong one.

**This is the fourth hand-copy of that harness** (152/164, 189, 192, 195).
Brief 199 makes it `tools/reverse_apply.py` with the arms as data; these four
stay as records of the runs they certified.

## 4. 193 step 7: `tools/window_cost.py`

Ruled 2026-10-16 to split — the query is gx10-2's, the wiring into
`window_receipt.sh`'s cost line is gx10-1's, because `[stop, serve line]` is a
window only the box with an engine has and the query needs a store this box
must never hold. **The grep that settled it: there is no cost line in
`tools/four_gates.sh` at all**, and the planning session has since corrected
the record to say none ever existed in the receipt.

**The finding it serves.** All 24 of the inner life's ERROR passes sat inside
four receipt windows — **six per window, the faculty's whole hourly budget** —
while the cost line read "0 of his turns". The line was TRUE and measured the
wrong population: his turns really were zero, and the window still ate
everything the faculty had.

**The column that names the caller is `gate`, not `writer`.** `runs.writer` is
`brain.turn` on 14,025 of 14,037 rows and identifies nothing. That is `$.why`
naming the trigger while `trigger` named the label, one table over — the column
that looks like the answer is not the one carrying it — so a test pins the tool
to `gate` and asserts it never filters on `writer`.

Its `--self-test` seeds a store whose window holds **one** of his turns and two
the social layer wrote, so a bare `role='user'` reads **3** against his **1**:
the fixture is built where a wrong reader and a right one differ, not where
they agree. Six inner-life ERROR passes in the window against seven all time,
so the bound is shown to bound. The cost line it prints:

```
window [...]: 1 of HIS turns, 6 faculty pass(es) eaten at gate gates:not-voice (reachy-iv 6)
```

## 5. A correction to results 192, now that the series exists

192 section 1d said the question of whether `last_pass_at`'s repair was
load-bearing or latent was **unfalsifiable from the record**, because no
`restless` series existed. 192 step 0a built one; it went live with gx10-1's
02:11:48Z restart and began at 02:26:50Z. gx10-1's first read: **`restless`
peaks 0.2058 against a floor of 0.6.**

So it is the FIRST clause that holds the quiet trigger shut, and **192 step 0
is a latent repair** — the trigger could not have fired whatever `last_pass_at`
returned. Recorded in results 192 section 1f and in the 4.1 audit row, which
had said "still undecided and must not be asserted either way".

The reading is young and the floor is **not** thereby called unreachable: one
short window on a quiet night in an empty house, and `restless_level` is a
function of `last_engaged_at`, so the population that matters is a day with him
in it. What changed is not the answer but the ability to have one.

## 6. gates195: the first LIGHT receipt, and the defect only it could find

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test
        infrastructure, and nothing collected only by test-overlay
span: 9 path(s)
GATE lint exit 0   05:31:29Z -> 05:31:33Z
GATE test exit 2   05:31:33Z -> 05:40:47Z
RECEIPT end 05:40:48Z sum-of-exits 2 over 2 gates
```

**The mode worked and the tree was red.** Two gates, nine minutes against the
sixty a FULL run costs, the mode on the header's first line, `dirty-lines` 0
both sides and MIDGATE PASS. Mechanically the brief's whole point, on its
first use.

Then eleven failures, every one in `tests/test_four_gates.py`, and **every one
mine**.

### 6a. I made the suite's verdict a function of the working tree's diff

193 made the gate list depend on the span. Every arm in `test_four_gates.py`
that drives the real script therefore inherited **whatever this repo's current
span classified as**, because none of them pinned a mode:

* `gates193b` ran five gates and those arms passed — its span touched
  `four_gates.sh`, so it was FULL.
* `gates195` is the first LIGHT span. The script correctly ran two gates, and
  eleven arms expecting five went red at once.

So between two landings, with no edit to those tests, their meaning changed.
**That is the fault 193 exists to prevent, committed inside 193**:
`test_align_head_candidate.py`'s glob made a case count a property of which
checkpoints were cached, and I made a gate count a property of what the
working tree happened to contain. Same shape, one layer up, in the mechanism
built to stop it.

The repair is 160's: declare what the test is ABOUT. `_stub_make` now pins the
mode and defaults to **FULL**, so an arm written without thinking about modes
keeps the meaning it was written with; an arm that wants LIGHT asks for it. A
new arm asserts the pin is still there, because without it the suite's verdict
moves with the diff and nothing says so.

### 6b. Why no earlier gate caught it

Nothing could have. The whole-tree pre-check, gates193 and gates193b all ran
on spans that classified FULL — the span that introduces a mode-dependent gate
list necessarily touches `four_gates.sh`, which is a FULL trigger by design.
**The first LIGHT span in the repository's history was the first input that
could expose it**, and it arrived one landing later.

That is worth stating plainly rather than filing as bad luck: a feature whose
two branches are selected by the diff cannot be fully tested by the landing
that introduces it, because that landing can only produce one of the branches.
The arms that drove LIGHT with a stubbed classifier were right and were not
enough — they proved the script runs two gates when told LIGHT, not that the
*rest of the suite* survives a LIGHT repo.

### 6c. The repair missed one arm, and the way it failed is the lesson

gates195b ran on the fix and came back with **one** failure left:
`test_THE_RECEIPT_PATH_IS_DRIVEN_with_a_stubbed_make`. It builds its own
`make` stub rather than calling `_stub_make`, so the repair — which went into
the shared helper — did not reach it. Fixing the helper and not the class is
how a second run gets spent.

**How it failed is worth more than that it failed.** The arm passed while the
fix sat uncommitted and went red the moment the fix was committed, because the
classifier REFUSES on a dirty tree (exit 2) and a refusal takes FULL. So its
verdict turned on whether the working tree was dirty — the same
state-dependence one layer further down, and a green that meant "you have not
committed yet".

Enumerated rather than patched: three arms build their own stub. The third
drives a PLANTED repo, which holds no `receipt_mode.py`, so it took FULL
**by accident** — and it passes `--engine-outage`, which a LIGHT receipt
refuses outright. Deterministic by accident is not deterministic: copying the
classifier into a fixture would have flipped it with nothing saying so. All
three now pin the mode through a `_mode_tool` factory, and a grep asserts no
unpinned env remains.

80 arms green in the file, and the suite's verdict no longer moves with the
diff or with whether I have committed.

## 7. gates195c: green, and what LIGHT actually cost

```
mode: LIGHT
RECEIPT start 2026-10-16T05:58:08Z   TREE 4c58ada3
GATE lint exit 0   05:58:08Z -> 05:58:13Z     (5 s)
GATE test exit 0   05:58:13Z -> 06:07:06Z     (8 m 53 s)
dirty-lines 0 before and after; MIDGATE PASS own-cgroup=2
8904 passed, 25 skipped, 2 deselected, 1 xfailed
RECEIPT end 06:07:07Z sum-of-exits 0 over 2 gates
```

**Eight minutes fifty-eight, against the 65 minutes gates193b took.** That is
the brief's whole claim, measured on the first span that qualified: the same
suite, the same box, the gates this span can actually reach.

On origin at `f28a7f5f`, three commits, and the pushed tree is **byte-identical
to the receipted one** — `--push` took the strict route because origin had not
moved, so there is no union here and the LIGHT union test did not apply. (It
applies when a union exists: the docs-union route runs `make test` on a LIGHT
span and says so, which is 193 §9a.)

### 7a. What three receipts bought

| run | mode | verdict | what it found |
|---|---|---|---|
| gates195 | LIGHT | red, 2 gates, 9 min | 11 arms: the gate list had reached its own tests |
| gates195b | LIGHT | red, 2 gates, 9 min | the 12th arm: the repair had gone into the helper, not the class |
| gates195c | LIGHT | **green**, 2 gates, 9 min | — |

Three receipts in 36 minutes of box time. The same three failures under the
old regime would have been three FULL runs, about three hours, and the second
and third would have been spent re-running `test-orders` and `test-clock`
over a defect that lived in neither.

That is the honest case for the mode, and it is not the case I expected to be
making: the saving did not come from the green run. It came from the two reds,
because a cheap receipt makes a red cheap to find and a mistake cheap to
correct — which matters most on exactly the nights when mistakes are being
made.
