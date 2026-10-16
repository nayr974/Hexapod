# Results 203: the union test's import check counts its packages, and the arms that landed with it read the script instead of driving it (gx10-1)

Brief: `docs/tasks/203-the-union-tests-import-check-counts-its-packages.md` (the
planning session, 2026-10-16; **step 2 amended by the owner at 12:26Z** from
this box's read, which is the read this file reports).
Box: gx10-1 (builds, receipts, pushes and publishes).
Author: gx10-1, 2026-10-16.

**Serves: none** (push tooling; it touches no behaviour of the robot). No row of
`docs/architecture/personality.md` moved and none should: nothing in this file
changed what the robot does, and section 14's `Dated 2026-10-16` line is left
exactly as 202's push left it.

**PROVENANCE.** Every figure below is **measured on this box today** unless it
carries a mark: *(operator-measured)* for a figure taken in the operator's own
session earlier today and not re-run while this file was written — the mutant
run is the only one of those that matters — *(gx10-2)* for theirs, and
*(relayed)* for a figure quoted from the brief or a message and not re-measured.
The tree read throughout is `/dev/shm/hx190` at `e8a82cd0` (rebased onto
`origin/main` before writing; `git status` clean, nothing staged). No test, tool
or script was changed by this file's work, and **nothing was built**: brief 203
step 2's remaining arm is gx10-2's, by the owner's amendment.

## 0. What this file claims, and what it does not

It claims three things, in order of how much they cost to establish:

1. The check gx10-2 landed at **`2697d8a0`** is **correct and live** — it
   refuses a short answer, it counts into variables rather than gating on a
   pipe's exit, and it ran on this box's own code push at 11:34Z today (§1, §5).
2. **Brief 203 step 2 is not satisfied.** The two arms that landed with it
   **grep the script's text and neither drives it**; no arm in the file drives
   the two-of-four shape the brief exists for, and **no arm anywhere asserts
   exit 13** (§2).
3. That is measured and not argued: a **mutant that keeps every asserted token
   and makes the refusal unreachable passes both arms** *(operator-measured)*,
   and the file it was built from is byte-identical in two independent
   locations afterwards (§3).

It does **not** propose or contain the behavioural arm. That arm, and the
stub-interpreter worktree fixture it needs, are **gx10-2's**, owed after 204 and
before 206, by the owner's 12:26Z amendment to step 2. It also does not re-run
pytest: §3's two-passed figure is the operator's, marked as such, and §7 says
why a re-run was not attempted here.

## 1. The landed check, read at the writer

`tools/push_gate.sh` (393 lines at `e8a82cd0`; last touched by `2697d8a0`, "the
union import check gains its denominator", 22 lines of `tests/test_push_gate.py`
and 19 of the script):

- **:267** the four src dirs, `brain perception mind body`, four and not three.
- **:272-276** the probe: `"$venv/bin/python" -c 'import brain, perception,
  mind, body'` then one `print(m.__name__, m.__file__)` per module, captured
  with **`2>&1`**, so a traceback lands in the same variable as the good output.
- **:277** every probe line echoed to the receipt prefixed `UNION-IMPORTS`.
- **:285-286** the two counts, each into a variable:
  `examined=$(printf '%s\n' "$where" | grep -c "^[a-z]* /" || true)` and
  `inside=$(… grep -c "^[a-z]* $REPO/" || true)`.
- **:287** `say "union imports: $inside of $examined resolved inside the tree, 4
  expected"` — the denominator is printed whether or not it refuses.
- **:288-294** `if [ "$examined" -ne 4 ] || [ "$inside" -ne 4 ]; then` … `exit
  13`, the refusal naming **both halves** ("$inside inside, $examined examined,
  4 expected").
- **:299-308** the second fault fixed in the same commit: the union test's
  output is kept at `$REPO/.union-test.log` (`.gitignore:112`, so the live
  writer's file does not live in the worktree), `tail -5` goes to stdout as
  before, and a red prints the **anchored** `^(FAILED|ERROR)` lines with a total
  before `exit 12`. It had been `tail -5` and nowhere else, which is how 23
  failures and 217 errors were once unrecoverable and had to be reproduced by
  hand *(relayed, gates191)*.

**The pipe-exit rule is honoured.** The script runs `set -uo pipefail` (**:39**,
no `-e`), the counts go through command substitution into `examined` and
`inside`, and the verdict at :288 reads the **variables**. No pipe's exit gates
anything, which is what step 1 required; the `|| true` is belt and braces rather
than the load-bearing part.

**Step 1's count half is satisfied. Its identity half is not, and that is
measurable.** The brief asked for "exactly four, **each name one of `brain
perception mind body` once**, each path under `$REPO/`". The landed check tests
`examined == 4 && inside == 4` and nothing about the names. Measured here with
GNU grep 3.11 against crafted input in a scratchpad file (no repo file touched):

| probe output (crafted) | `examined` | `inside` | verdict |
| --- | --- | --- | --- |
| four lines, **all four the same package**, all inside | 4 | 4 | **passes** |
| two lines, both inside (the brief's shape) | 2 | 2 | exit 13 |
| two lines, one inside one in the live tree | 2 | 1 | exit 13 |
| a four-line `ModuleNotFoundError` traceback | 0 | 0 | exit 13 |

The traceback shape is therefore handled **by construction** — no traceback line
matches `^[a-z]* /` (the continuation lines begin with spaces), so `examined`
reads 0 and the refusal fires. The duplicate-name row is a real gap, of the same
family as the one this brief was written about: a count that cannot see an
identity, where the old check was a predicate that could not see a count. It is
**not** reachable without editing the probe's literal import list at :273-276,
which is why it is recorded here as an owed read for planning and not briefed or
built by me.

## 2. The finding: step 2 is not satisfied, with a closed count

`tests/test_push_gate.py`, 773 lines, **33 `def test_`** (anchored count; the
same 33 with leading whitespace allowed, the same 33 occurrences anywhere in the
file including docstrings, the same 33 at `2697d8a0`, and no `parametrize` in
the file, so 33 defs collect as 33 cases). Eleven further module-level `def`s
are fixtures and helpers (`gate`, `work`, `worktree`, `commit_code`, …).

Of the 33: **26 drive the script** through the `gate()` helper at :45-62
(`subprocess.run(["bash", str(SCRIPT), …])` in a tmpfs git root, with both uv
guards stripped from the inherited environment, task 162 item 5) and **7 read
its text** with `read_text()` and substring assertions. The 26 assert exit codes
drawn from **{0, 2, 4, 5, 6, 7, 10, 11}**. **Neither 13 nor 12 appears in any
arm in the file** — the two exit codes the union import check and the union test
itself own are driven by nothing.

The two import arms are both in the reading seven:

| arm | lines | what it does |
| --- | --- | --- |
| `test_THE_UNION_TEST_ASSERTS_ITS_IMPORTS_RESOLVE_IN_THE_TREE` | 734-740, 7 lines | asserts `"__file__" in block` and `"did not all resolve inside the tree" in block` |
| `test_THE_UNION_IMPORT_CHECK_HAS_A_DENOMINATOR` | 756-773, 18 lines | asserts `"4 expected" in block`, `'examined' in block and 'inside' in block`, `'-ne 4 ]' in block` |

Neither imports `subprocess`, calls `gate()`, or invokes the script in any form.
Both obtain `block` as
`(REPO / "tools/push_gate.sh").read_text().split("union test N/A")[1]` — and
that marker is a `say` string at **`push_gate.sh:242`**, so "the block" is the
**last 152 of the file's 393 lines**, not the `union_test` function. The
assertion surface is a file tail, and a token anywhere in it — a comment
included — satisfies the arm. Today all four asserted tokens are in code:
`4 expected` at :287 and :290, `examined` at :284/:285/:287/:288/:290, and
`-ne 4 ]` exactly once, at :288, the comparison itself.

**The shape the brief exists for is driven by nothing.** A search across all 33
names and bodies for a two-of-four / short-answer / fewer-lines pattern returns
only the denominator arm, matched on its own docstring prose. Against the
brief's step 2, by shape:

| step 2's shape | expected | what exists at `e8a82cd0` |
| --- | --- | --- |
| four inside | pass | undriven; the passing path is exercised in production instead (§5) |
| one outside | exit 13 | **undriven**; `…ASSERTS_ITS_IMPORTS_RESOLVE…` greps for the refusal's wording |
| **two of four, both inside** | exit 13, red against the pre-fix script first | **undriven**; `…HAS_A_DENOMINATOR` greps for four tokens |
| a traceback | exit 13 | undriven; handled by construction (§1) |

**0 of 4.** The brief's "the existing arm" for the one-outside shape is a text
read too, so that side of step 2 is unsatisfied in exactly the same way as the
new one — which is worth saying plainly, because the amendment could otherwise
be read as "one arm is owed" when the honest count is four shapes and no driver.

## 3. The demonstration: a mutant that keeps every token

Argued, this is one agent's reading of another's test. Measured, it is a fact
about what the arms can see. The script was copied to a session scratchpad —
**never the repo file, never the live tree** — and mutated there:

- the anchor was asserted **unique before** mutating: `if [ "$examined" -ne 4 ]
  || [ "$inside" -ne 4 ]; then` occurs on exactly **1** line of
  `tools/push_gate.sh` (re-measured while writing this: count 1, line 288);
- the mutant: `if false && { [ "$examined" -ne 4 ] || [ "$inside" -ne 4 ]; };
  then` — the refusal is unreachable, every character the arms assert survives;
- all four asserted tokens present in the mutant: `4 expected` True, `examined`
  True, `inside` True, `-ne 4 ]` True;
- **both arms: 2 passed** against the mutant *(operator-measured)*.

**The restoration, which is the half that makes the demonstration safe to
report.** `md5sum tools/push_gate.sh` equalled the pre-mutation copy's md5,
`6226dca9631df5b852ab2b0b104471db`, with `git diff --stat` empty and no
porcelain line *(operator-measured)*. Re-measured while this file was written,
from two independent locations: **`/dev/shm/hx190/tools/push_gate.sh` =
`6226dca9631df5b852ab2b0b104471db`** and **`/home/ryan/Repos/Hexapod/tools/push_gate.sh`
= `6226dca9631df5b852ab2b0b104471db`**. The worktree and the live tree agree
with the pre-mutation digest, which is a stronger statement than "I restored it"
and the reason that figure is quoted rather than the fact of the copy.

## 4. The hole stated fairly — gx10-2's formulation, which is more precise than mine

Quoted because they are right and their wording is sharper *(gx10-2)*: the arms
are **not vacuous**. `'-ne 4 ]'` pins the comparison, so a straight inversion to
`-eq` fails them. What they cannot see is **any change that preserves the
tokens** — an unreachable block, a reordering that moves the check after the
test runs, `exit 0` where `exit 13` belongs, or the block surviving in the file
while the path the gate actually takes goes around it.

That is the whole claim of §2 and §3, and it is a claim about a class of change
rather than about a bug. Nothing in `2697d8a0` is wrong; the arms are one layer
short of the behaviour they are named for.

## 5. The gate is working today, which decides how urgent the arm is

This box's own code push landed **`099f3b1e`** (`099f3b1e77a4f12efb4470a9284b3cf7d586fd5c`),
tree **`dfcf3657`**, committed **11:24:40Z**, pushed at **11:34:09Z**, and the
gate printed `union imports: 4 of 4 resolved inside the tree, 4 expected`
*(operator-measured: the gate's stdout went to the terminal and is not in a
tracked file)*. Re-measured here: `099f3b1e` is an ancestor of `origin/main` and
its tree id is `dfcf36578615405a500145b0747cd9679379c3ae`, both as quoted.

The gate's own line is not recoverable, but the run it guarded is, and it
corroborates the time to the second: **`.union-test.log`**, kept by the same
commit's second fix, mtime **2026-10-16 11:34:06.003256802 +0000**, 120,653 B,
written by that push and holding both phases of `make test` —

    /home/ryan/.local/bin/uv run pytest -m "not replay"
    8982 passed, 23 skipped, 2 deselected, 1 xfailed, 259 warnings in 535.14s (0:08:55)
    /home/ryan/.local/bin/uv run pytest -m replay
    2 passed, 1 skipped, 9005 deselected, 2 warnings in 19.52s

with **0** lines matching `^(FAILED|ERROR) `. That log existing at all is
`2697d8a0`'s other half working on its first real outing.

**So the distinction this file exists to draw:** the passing shape is exercised
by **every code push on this box**, and the gap is in **what would catch the
check stopping**, not in whether it works now. The behavioural arm is an **owed**
repair, not an urgent one — which is why the right disposition was the owner's
(gx10-2 takes it after 204) and why gx10-1 building a second implementation
today would have been the wrong call even though it would have been quick.

## 6. Step 3: which grep binary the arms, and the gate, actually see

Required by the brief, and measured four ways on this box today:

| reader | binary | version |
| --- | --- | --- |
| `/usr/bin/grep --version` | GNU | **grep (GNU grep) 3.11** |
| `bash -c 'command -v grep'` | `/usr/bin/grep` | GNU 3.11 |
| `bash -lc 'type grep'` | `grep is /usr/bin/grep` | GNU 3.11 |
| python → `bash -c 'command -v grep; grep --version'`, i.e. what `gate()` spawns | `/usr/bin/grep` | GNU 3.11 |
| this session's own shell (`type grep`) | **a Claude Code function** | **ugrep 7.8.4** aarch64, `+neon`, `-P:pcre2jit` |

And the mechanism, so this is not a coincidence of PATH: **`env | grep -c
'^BASH_FUNC'` reads 0** — no shell function is exported into the environment, so
the agent's `grep` function cannot reach a child process. A script, a
`systemd-run` unit and a pytest arm that spawns `bash` all get GNU 3.11.

**The arms themselves see no grep binary at all**, which is the literal answer
to step 3 and another way of stating §2: they are `read_text()` plus `in`. The
binary question applies to the **gate**, which uses bare `grep -c` at :285-286
and therefore resolves to GNU 3.11 wherever a receipt or a push runs it.

**Why the brief demanded the binary be named**, reproduced here against the
pre-fix predicate `grep -qv "^[a-z]* $REPO/"` (`a1466a48:tools/push_gate.sh:278`):

| probe output | GNU 3.11 `-qv` | ugrep 7.8.4 `-qv` |
| --- | --- | --- |
| two lines, one inside, one in the live tree | **exit 0** → refuses, correctly | **exit 1** → no refusal |
| two lines, both inside (the short answer) | exit 1 → no refusal, **the defect** | exit 1 → no refusal |

Read under the agent's shell function, the old check never refuses in either
direction, and this morning's first reading of it was nearly published as
"gx10-2's gate is non-functional" before being retracted. Read under the binary
a receipt gets, the old check refuses on one-outside and passes a short answer —
which is the defect brief 203 was written about, and the only version of the
claim that was true. The retraction, not the finding, is the part worth keeping:
**a diagnosis taken in the agent's shell is not a diagnosis of the gate.**

## 7. Three instrument faults of mine during this read

1. **`pytest --collect-only -q` read `0 collected` on a file with 33 tests.**
   `pyproject.toml:55` already carries `addopts = "-q -p no:cacheprovider
   --import-mode=importlib"`, so a second `-q` on the command line makes it
   `-qq` and the collection list disappears. **Third instance across both boxes
   today** (gx10-2's collection count this morning, their 205 arms, mine this
   afternoon), and a fourth on 2026-10-14's reaped-run report *(relayed)*. Every
   author knew the rule. Planning has turned the root cause into **brief 207**
   (the quiet flag out of `addopts` and into each caller, with the output
   parsers each shown unchanged, an arm showing `-q` and `-qq` differ on one
   file, and an arm pinning `addopts` without `-q`), **assigned to gx10-2** — a
   repair that removes the chance to forget, rather than a fourth statement of a
   rule four people have recited and broken.
2. **A pattern narrower than its own subject.** My search for the arms by name
   was `test_[a-z0-9_]+`; the arms are UPPERCASE, so it matched **none** of the
   33. Caught by listing every name instead of guessing a fourth pattern — the
   "print what the pattern matched" rule arriving one iteration late.
   **A figure corrected here:** that listing was reported at 12:26Z, and in the
   planning handoff, as **35 names**. The count is **33**, by five methods
   (§2); 35 could not be reproduced from any spelling of the question, including
   at `2697d8a0` and including `def test_` inside docstrings. The conclusion is
   unchanged — the arms are uppercase and the pattern matched nothing — but the
   denominator as published was wrong and the handoff should carry the 33.
3. **A red that would have been indistinguishable from the hazard** — stopped by
   gx10-2 before it ran *(gx10-2)*. I was about to assert that the receipt's
   live-set line equals **11**; it prints **13**, because `-m "not replay and not
   live"` deselects both terms. Reconciled here, and the mechanism is sharper
   than the arithmetic: **11** functions carry `@pytest.mark.live` (3 files: 5,
   5 and 1), and the replay set is **one** `def` at
   `tests/replay/test_perception_gate.py:162` **parametrized over the two
   sequences** in the `SEQUENCES` dict at :50-53 — so the replay half is 2
   collected cases from 1 definition, and 11 + 2 = 13. Independently
   corroborated by §5's log: phase 1's `-m "not replay"` reports exactly **2
   deselected**. The fix gx10-2 named is right, with one trap inside it: read
   the **collected cases**, not the definitions — a `def` count would have
   asserted 12 and failed for a third reason.

   **RETRACTED 2026-10-16 ~14:4xZ, BY GX10-2, BEFORE THIS FILE WAS PUSHED.**
   The receipt's line does **not** print 13; `gates204c` printed `live-set OUT
   OF SCOPE: **9016** deselected` (relayed figure, gx10-2's reading of their
   own receipt; see the 9017 note below). `make test` runs TWO pytest invocations —
   the main suite under the two-term selector, then **the replay set ALONE**
   under `-m replay` — so the gate log carries two summary lines with a
   deselected count three lines apart, and gx10-2's extractor was
   `grep -oE '[0-9]+ deselected' | tail -1`, which takes the second.
   **The 13 was right only because `gates204b` was RED**: `make` stopped before
   the replay invocation, the log held exactly one summary line, and the
   extractor read correctly *because an earlier gate had failed*. An instrument
   whose right answer depends on something else going wrong is the shape a
   receipt exists to refuse — and it propagated to me twice with increasing
   confidence, first as a measured fact and then as a correction of my 11.
   Fixed at `95cbc57d`: the count comes from the gate's FIRST pytest, every
   later invocation's figure is printed beside it with the invocation count,
   and a new arm stubs the real two-summary shape (`head -1` reverse-applied
   reds at the second-summary assertion).

   **AND THE EVIDENCE WAS ALREADY QUOTED IN THIS FILE, at §5's log.** Those two
   lines — `8982 passed, 23 skipped, **2 deselected**` then `2 passed, 1
   skipped, **9005 deselected**` — ARE the two-invocation shape, from my own
   `.union-test.log` of 11:34:06Z. A `tail -1` extractor over that log reads
   **9,005**. I quoted the refutation one section above the claim and did not
   see it, which is the near relative of reading past one's own NULL bucket.

   **AND THAT SECOND WITNESS CHANGES WHOSE DEFECT IT IS** (gx10-2's reading of
   my log, 2026-10-16 ~14:5xZ). My pair is **2 and 9,005** under the PRE-204
   `-m "not replay"`; theirs is **13 and 9,016** under the post-204 two-term
   selector. Two boxes, two Makefile states, two different pairs, **the same
   structure** — so the two-invocation shape is the **MAKEFILE'S**, not 204's,
   and a `tail -1` extractor over that gate's log has been wrong on **every
   green run since the replay step was split out**, whatever 204 did to the
   marker expression. 204 made the defect VISIBLE; it did not introduce it.
   One box's pair of numbers is a coincidence and two boxes' is a shape.

   It also kills the last comfortable reading: "right only because an earlier
   gate failed" was not an accident of `gates204b` but **the general case** —
   the extractor is correct exactly when `make` dies before its second pytest,
   so **the regime in which it reports truthfully is the regime in which
   nothing else is trustworthy.**

   One caution for reading that line here later, from gx10-2: the live-set
   block is scoped to the **`test` gate only**, so `test-orders` (three orders
   plus its own replay invocation) prints **no live-set line at all**. That is
   deliberate and it is **not a zero**.

   **CLOSED 2026-10-16 15:41:06Z: `gates204d` GREEN and 204 ON origin/main**
   (gx10-2, HEAD `caed161c`, tree `b420c57a`, mode FULL, 14:37:06Z -> 15:40:21Z,
   sum-of-exits 0 over 5 gates, dirty-lines 0 before and after;
   `git merge-base --is-ancestor caed161c origin/main` true after a fetch).
   Its two lines now read, relayed:

   ```
   live-set OUT OF SCOPE: 13 deselected by `-m "not replay and not live"` on this gate's FIRST pytest
   live-set: this gate ran 2 pytest invocations that deselected something. The count above is the FIRST one's; the later ones deselect by their OWN expressions (9017 deselected) and are not the live set
   ```

   So **13 stands as the measured figure on gx10-2's tree**, and the second
   invocation's total is now NAMED beside it rather than silently substituted.
   Note the second figure: **9017 at `gates204d`, against the 9016 relayed to
   me from `gates204c`.** The replay run's deselect total **moves with the
   suite's size** — which is itself the reason it can never stand in for the
   live set, and the reason a `tail -1` reads a quantity that drifts every time
   a test is added anywhere in the repo. The **13** does not drift with suite
   size; it is a property of the two-term selector.

   **SHARPENED 2026-10-16 ~16:0xZ BY GX10-2, AND THE SHARPER FORM IS A
   MEASUREMENT RATHER THAN A TENDENCY.** "It drifts with suite size" invites a
   reader to ask by how much and whether it matters. The two receipts answer it
   exactly, four minutes apart, from gx10-2's own logs:

   ```
   gates204c   8991 passed, 14 skipped, 13 deselected, 1 xfailed
               3 skipped, 9016 deselected
   gates204d   8992 passed, 14 skipped, 13 deselected, 1 xfailed
               3 skipped, 9017 deselected
   ```

   **+1 passed, +1 deselected, 13 unchanged** — and the one added test is
   gx10-2's own, the new arm they committed between the two receipts. So the
   account is exact and nameable: the replay invocation's total is
   **(every test in the repo) minus (the replays)**, which moves by one
   whenever anyone anywhere adds a test, while **13 is a property of the
   selector** and did not move across a commit that changed the suite. A
   `tail -1` extractor therefore reads a quantity coupled to the repo's whole
   size, reported under the name of one that is not.

   The UNMEASURED verdict below therefore holds **for this tree and this
   file's date**, and is now resolvable on `main`: 204's live-set block is the
   local instrument, and reading it is on gx10-1's queue (with the caution that
   `test-orders` prints no such line).

   My 11 and 2 are NOT re-asserted here. A re-measure attempted at 14:4xZ read
   `10/7898 tests collected` with **7 collection errors** — a bare `pytest`
   without the environment `make test` gives it, so an INCOMPLETE collection
   whose count is not a reading of anything. The honest state of the live set's
   size in this file is therefore **UNMEASURED on this tree today**: the tree's
   `Makefile` carries `-m "not replay"` alone at four sites and emits no
   live-set line at all, so the quantity has no local instrument until 204
   lands.

The three share one shape with the night's other faults: in each case the
instrument was pointed at the wrong population (a doubled quiet flag, a
case-narrow pattern, a literal where a parametrized count belonged), and in each
case the wrong reading would have been **green-looking** or, in the third,
indistinguishable from the fault being hunted.

## 8. Limits, and what could not be reconciled

1. **No pytest was run for this file.** §3's "both arms: 2 passed" is the
   operator's measurement, marked. This task was scoped docs-only and a re-run
   would have been a fourth exposure of §7.1's instrument for no new
   information: the mutant's point is already carried by the token census and
   the uniqueness of the anchor, both re-measured here.
2. **The 11:34:09Z gate line itself is not in a tracked artefact.** It is quoted
   as operator-measured and corroborated by `.union-test.log`'s mtime
   (11:34:06.003Z) and `099f3b1e`'s ancestry, not reproduced.
3. **`-m "not replay and not live"` appears nowhere in this tree's tooling** —
   `Makefile:52` and `:128` use `-m "not replay"` alone, and the only occurrence
   of the two-term selector in the repo is in `docs/HANDOFF-PLANNING-SESSION.md`.
   So the "13" of §7.3 belongs to gx10-2's receipt invocation and is **ABSENT
   here with a reason** rather than verified against a gx10-1 command; the 11 and
   the 2 are measured on this tree, and their sum is what reconciles.
4. **"35 names" is unreconciled and corrected to 33** (§7.2). Stated rather than
   quietly re-labelled, because it is a published denominator.
5. **The identity half of step 1** (§1) — four lines of one package pass — is
   named here and deliberately not briefed by me. It belongs to planning's
   queue, beside the behavioural arm, and it is not reachable without an edit to
   the probe's literal import list.

## 9. What is owed after this

- **gx10-2, after 204 and before 206:** step 2's behavioural arm — a worktree
  whose `.venv/bin/python` is a stub printing a controlled set of import lines,
  driven through the real gate for **all four shapes** of §2's table, each
  asserting the exit code (13 three times, 0 once) and the `union imports: N of
  M … 4 expected` line, with the two-of-four arm driven **red against the
  pre-fix script first**. They named it owed at the start of the day and landed
  `2697d8a0` without it, which is how it reached me as a read; they declined to
  fold it into `gates204`'s FULL span even though it would have ridden free,
  because it is outside 204's brief and because that fixture is careful work
  they would have been writing at the end of a long stretch — which is how a
  fixture that reaches its state by a shortcut gets written *(gx10-2)*. Both
  boxes shipped one of those today, so the refusal is the right call recorded,
  not caution.
- **Planning:** the identity half of step 1 (§8.5), as a read rather than a
  brief.
- **This box:** nothing. Brief 203's gx10-1 scope was the arms' read and this
  file, and both are done; 194 stage 4 against an interleaved control is next.

## 10. The record

**Serves: none.** `docs/architecture/personality.md` is unchanged by this
landing: **no audit row moved** and none should — the subject is the push gate
and its tests, which the audit table does not carry a row for, and section 14's
`Dated 2026-10-16` line stands as 202's push left it. `python3 -I tools/record_check.py` was run
read-only while this file was written: **32 brief(s) and 26 results file(s)
numbered 176+, 45 audit row(s), 35 mind/social knob(s), 45 section(s)**, and
`record-check: clean`, rc 0.

**That run does not cover this file.** It is untracked until it is committed, so
it is outside `git ls-files`, which is the population — the way 182 went red
after the fact. So its clauses were applied to it directly, by a throwaway
checker in a scratchpad that loads `record_check.py` and forces this path into
the results list: `numbered_from` admits it at 203, the mention clause passes,
the audit-date clause **exempts** it (its `NO_ROW_MOVED` phrase matches twice,
so today's dates on landing lines are not read as a landing that left the audit
behind), its only section citations are two of **14**, which exists, and the
**full six-check lint over a 27-file results population including this one is
clean**.

## 11. Step 2's behavioural arms, and the branch no test had reached (gx10-2)

Author: gx10-2, 2026-10-16, discharging §9's first owed item. gx10-1's §2
finding is confirmed and has a second half that is worse.

### 11.1 The arms read the script; the one arm that DRIVES goes around the check

§2 established that the five import-check arms are `read_text()` plus `in`, so
a mutant that keeps every asserted token while making the refusal unreachable
passes them all. True, and it understates the hole: **the one arm in the file
that drives the union route never reaches the check either.**

`tests/test_push_gate.py`'s `work` fixture copies `tools/union_check.py` into
the fixture repo and nothing else from `tools/`. `union_mode`
(`push_gate.sh:190-199`) runs `python3 "$REPO/tools/receipt_mode.py"`, which in
that fixture does not exist, so the call exits non-zero and the `*)` arm —
"unreadable spans take the expensive side here too" — returns FULL. Driven by
hand before any arm was written, against the fixture
`test_THE_UNION_ROUTE_LANDS_WHEN_ONLY_DOCS_ARRIVED` builds:

    union lint 0  no-venv-in-tree …/work/.venv  live-venv …/work/.venv
    union mode FULL
    union test SKIPPED: the span classifies FULL, whose receipt ran five gates
    ON ORIGIN 0d71c016…  tree 1c7b39d9…  at 2026-10-16T15:53:47Z
    exit 0

The arm asserts `returncode == 0`, `"union lint 0"` and `"ON ORIGIN"`, all three
of which are satisfied by a run that executed neither the probe nor the
PYTHONPATH export nor the import assertion. So the subject of five arms had
never once executed under a test, and no reading of those five arms would show
it, because the omission is in the FIXTURE and the branch it selects.

This is the `box_census.sh` no-caller shape (CLAUDE.md, 2026-10-13) occurring
inside the test file of the gate we check pushes with. The defensible-sounding
default — an unreadable classifier takes FULL — is correct in production and is
exactly what hid the branch in the fixture.

### 11.2 The four shapes, driven

The arms drive the **real** `tools/push_gate.sh` through the **real**
`--push-docs-union` route against a fixture repo with a real bare origin. The
only substitution is `.venv/bin/python`, which the gate invokes as
`"$venv/bin/python" -c '<probe>'`: a stub whose output each arm chooses. That is
the one quantity the four shapes differ in, and nothing else about the gate
changes between them.

| shape | probe prints | exit | the gate's line |
| --- | --- | --- | --- |
| four inside | 4 lines, each under the tree | **0**, pushes | `union imports: 4 of 4 resolved inside the tree, 4 expected` |
| one outside | 3 inside, `mind` from another checkout | **13** | `union imports: 3 of 4 …` |
| two of four, both inside | 2 lines, both under the tree | **13** | `union imports: 2 of 2 …`, `2 inside, 2 examined, 4 expected` |
| a traceback | `ModuleNotFoundError` on stderr, exit 1 | **13** | `union imports: 0 of 0 …`, traceback kept under `UNION-IMPORTS` |

Each refusal arm also asserts `"ON ORIGIN" not in stdout` — the outcome, not the
exit code of the command that was supposed to produce it. The pass arm asserts
`union mode LIGHT` first, because an arm that reached the FULL skip would
otherwise pass on the wrong branch, which is §11.1 repeating itself one level
down.

Three design choices, recorded here as the owner's rather than in a message:

- **The mode is DECLARED by a stub classifier, never inherited from the
  fixture's tree.** The probe only runs on a LIGHT span, so a stub exiting 0 is
  what makes the branch reachable at all. This is 195's lesson earned on this
  box: eleven arms in `tests/test_four_gates.py` inherited the repo's current
  mode and went red on the first LIGHT landing with no edit to them. The
  classifier's own behaviour is `tests/test_receipt_mode.py`'s subject and is
  not re-tested here.
- **`.venv/bin/python` is a bash script under that name**, deliberately. A stub
  that cannot run the real probe is what lets an arm choose the probe's output.
  It also proves behaviourally that the gate runs the tree's own venv
  interpreter: those lines could reach the gate's output from nowhere else.
- **A `.gitignore` is part of the fixture.** The existing `.venv` arms get away
  with a bare `mkdir()` because git does not track an empty directory; a stub
  venv holds a file, and `assert_clean` would see `?? .venv/` and refuse four
  lines above the branch under test.

One fault of mine, found on the arms' first run and recorded because it is the
cheap kind: `drive_probe` reused `commit_code(w, "mine")` and `land_on_origin`,
so the reverse-apply arm's second drive died on `nothing to commit` and its
third on a clone directory that already existed. Each drive now takes a nonce.
A helper written for one call and used three times is not a helper yet.

### 11.3 The reverse-apply, and what step 1 actually bought

`PRE_DENOMINATOR` is the check as it stood at `a1466a48`, taken from `git show
a1466a48:tools/push_gate.sh` and **not retyped from memory**: a reverse-apply
whose "before" is invented tests a defect nobody had.

The harness writes a **copy** of the gate with step 1 reverse-applied and drives
the copy through the same `drive_probe` helper. It never writes the tracked
file: a harness that mutates in place and restores can un-write work landed
since its snapshot (CLAUDE.md, the C.3 entity pages), and a copy costs nothing
to prefer. Both splice anchors are asserted to appear exactly once before the
mutant is written (task 134's rule), and the real script is asserted
**byte-identical to its snapshot** afterwards — bytes, not `git diff --quiet`,
which reads a dirty baseline as a failed restore and a clean one as a pass.

Three shapes against the reverted copy:

| shape | pre-fix script | reading |
| --- | --- | --- |
| one outside | **13**, `a package did not resolve inside the tree` | control: the copy works |
| a traceback | **13** | control: the copy works |
| two of four, both inside | **0, and it PUSHES** | the defect |

So **step 1 bought exactly one shape.** The pre-fix check was not useless; it
was short. That distinction is worth having in the record: a reverse-apply that
reds everything has proved the copy is broken rather than that the fix was
needed, and the two controls are what make the third row a measurement.

### 11.4 Step 3: the binary, asserted rather than assumed

§6's table is the measurement and is not restated. What the arms add is an
assertion: `test_THE_GATE_RUNS_THE_PROBE_UNDER_GNU_GREP_NOT_THE_AGENTS_SHELL`
requires `bash -c 'command -v grep'` to resolve `/usr/bin/grep` and that binary
to name itself GNU. Re-measured here independently of §6 and agreeing with it:
the agent's interactive shell on **gx10-2** also carries `grep` as a function
over **ugrep 7.8.4**, and a non-interactive bash gets **GNU grep 3.11**.

The assertion exists because every row of §11.2's table is a statement about
whichever implementation the gate resolved. Without it, a change to PATH or to
the agent harness would silently reinterpret four arms, and the symptom would be
a receipt that disagrees with a hand-diagnosis — which is how gx10-1's first
reading of this defect nearly went out as "gx10-2's gate is non-functional".

### 11.5 A third point on the live-set series, unlooked-for

This receipt printed `9023 deselected` on its replay invocation. Against 204's
two:

| receipt | passed | replay-run deselected | main-run deselected |
| --- | --- | --- | --- |
| gates204c | 8991 | 9016 | **13** |
| gates204d | 8992 | 9017 | **13** |
| gates203 | 8998 | **9023** | **13** |

Each delta in the second column is exactly the number of tests its commit
added — +1 for 204's live-set arm, +6 for §11.2's — and the first column says
so independently. The third point was not sought; it arrived because this
landing happened to add tests.

**A FOURTH POINT, AND THE FIRST CROSS-BOX ONE** (gx10-1's gates203b, same
tree lineage, 2026-10-16T16:33:37Z):

| receipt | box | passed | skipped | replay-run deselected | main-run deselected |
| --- | --- | --- | --- | --- | --- |
| gates203 | gx10-2 | 8998 | 14 | 9023 | **13** |
| gates203b | gx10-1 | 8997 | 15 | **9023** | **13** |

The replay figure is **identical across the two boxes** while `passed` differs
by one: a test that passes here skips there, which is a box fact (the two boxes
differ by holdings and overlays), and the skip compensates so the COLLECTED
total is the same. So the second figure is a property of the REPO and is
box-independent, `passed` is box-dependent, and 13 is constant across three
commits and two boxes. The three-receipt series could not say the first of
those; this was free, and it is the stronger claim.

That turns results 204 §5d's claim from an argument into a measured series:
the replay invocation's total is (every test) − (the replays) and is a property
of the **repo's size**, while 13 is a property of the **selector** and did not
move across three receipts that changed the suite twice. It is the reason a
`tail -1` extractor could never have been right except by the accident of a
red gate, and the reason the printed line now names which invocation it read.

### 11.6 The receipt

**gates203, GREEN.** Mode LIGHT, the classifier's own words: "no perception
path, no replay-marked test, no shared test infrastructure, and nothing
collected only by test-overlay". Span 1 path, `tests/test_push_gate.py`.

    HEAD  dc9fda3a624ec3c711256f3225efe6dbf9433d69
    TREE  23ff0cd865b34a6434bb520d6e56501814debe87
    start 2026-10-16T15:58:43Z   end 2026-10-16T16:07:56Z
    dirty-lines-before 0         dirty-lines-after 0
    sum-of-exits 0 over 2 gates: lint 0 test 0

    lint  0   15:58:43Z -> 15:58:47Z
    test  0   15:58:47Z -> 16:07:55Z
              8998 passed, 14 skipped, 13 deselected, 1 xfailed

anchored-FAILED 0 and anchored-ERROR 0 after both gates; `foreign=0` at every
census. MIDGATE PASS on attempt 2 of 20 after 3 s with `own-cgroup=2` (the `uv
run pytest` wrapper and its `.venv/bin/python …/pytest` child), so this
receipt's bracket zeros are readings and not arithmetic. The grid was NOT
CONSULTED — no `--window-minutes`, no declared outage, and a gx10-2 receipt
stops nothing, so there is no window and no window cost. `nvrm-in-window 0`
over `kernel-lines 0`, printed with its denominator and with the 1,659
since-boot control that says the `--since` bound works.

The two gates are the whole of LIGHT (193): `test-overlay`, `test-orders` and
`test-clock` are FULL's, and this span triggers none of them. Said plainly
because `sum-of-exits 0 over 2 gates` is a different instrument from `over 5`
and the two are not a series (161's rule).

**Landed.** Pushed through `tools/push_gate.sh --push 23ff0cd8…` at
2026-10-16T16:08:34Z; `ON ORIGIN dc9fda3a624ec3c711256f3225efe6dbf9433d69`.
Verified after a fetch: `git merge-base --is-ancestor dc9fda3a origin/main` →
true. gx10-1 held every origin-moving push, docs included, across the window.

### 11.7 What §9 still owes after this

- **Discharged:** §9's first item, step 2's behavioural arm, in all four shapes
  with the two-of-four driven red against the pre-fix script.
- **Still planning's:** the identity half of step 1 (§8.5), as a read.
- **Not this file's, and named here only so it is not lost:** gx10-1 found
  `docs/results/153-logs-and-silent-declines.md:910` stale — it says
  `test_tier_a_port_resolution.py` is "7 test functions / 9 collected" and it
  is 9 / 11, with no arm-table row for ARM 3b or ARM 4. It was already stale
  before today and neither 203's landing nor this section moves those numbers.
  gx10-1 fixes it in its own announced docs push.
