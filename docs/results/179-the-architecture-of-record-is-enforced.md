# Results 179: the architecture of record is enforced

Box: gx10-2. Brief: `docs/tasks/179-the-architecture-of-record-is-enforced.md`
(the planning session, 2026-10-14, on Ryan's word: *"What needs to be enforced
is that this document is maintained and used as a guide / reference for our
work"*).

**Serves `docs/architecture/personality.md` section 13** (conventions for a new
system — convention 7, a knob is listed in 13.1).

## 0. What landed

`tools/record_check.py`, stdlib only, no imports from the tree, run by
`make lint` as its last step. Six checks, thirteen tests, **every clause driven
red on a planted input before the real tree was called green**. Population and
count printed before the verdict; a population that cannot be read is an error
and not an empty one.

```
record-check: 5 brief(s) and 0 results file(s) numbered 176+, 45 audit row(s),
              34 mind/social knob(s), 45 section(s) in docs/architecture/personality.md
record-check: clean
```

## 1. What the check found on its first run, before it could land

**Two audit rows carried a qualifier in the status column** — `| 2.5 | … |
LIVE, shadow |` and `| 3.1 | … | LIVE / building |`. The column is row data,
which this box moves, so both now hold exactly `LIVE` with the qualifier in the
note, losing nothing: 2.5 says it classifies and writes rows on the robot while
its verdict reaches no gate; 3.1 says the policy and rest scaling are live and
**the sleep pose is not yet on the robot** (176 lands it). Without that move the
tool reds the tree on its own first run.

**And `personality.md` mentioned NONE of the 34 `BRAIN_MIND_*` /
`BRAIN_SOCIAL_*` knobs.** Not a few — zero of thirty-four. By the check's own
criterion, 34 faculties were gated by switches the architecture of record never
named.

**That was not a worker's decision to resolve.** Landing the tool as specified
would have put `make lint` red on both boxes — gate 1 of every receipt and
every push gate — until the document gained 34 mentions, and that text is prose,
which is the planning session's. Weakening the clause to get the tool landed was
the alternative, and a check softened to pass is the shape this repo has paid
for repeatedly. It was put to planning with three options and a recommendation;
**ruled: the document gains the switches** (section 13.1, `bede2577`), verified
here against the same matcher — 34 of 34 — rather than taken.

The option argued against was "report but do not gate": a check that prints and
does not fail trains people to read past it, and `four_gates.sh` exiting 0 on a
red receipt until 2026-10-13 is this repo's own precedent for what that costs.

## 2. Two instrument faults of my own, both caught by reading the output

**The first knob count was 35 and it was wrong.** The matcher took any string
constant starting with the prefix and `isupper()`, which admits
`"BRAIN_SOCIAL_MOMENT=0"` out of a docstring — a prose fragment counted as a
knob. Caught by reading the list rather than trusting the number, which is the
only thing that catches an inflated denominator. `KNOB_NAME.fullmatch` now
requires a name, and `test_THE_KNOB_MATCHER_TAKES_A_NAME_AND_NOT_A_SENTENCE`
pins both directions.

**`git ls-files` failing read as an empty population.** The planted-tree test is
not a git repo, so `tracked()` raised `CalledProcessError` — and the fix that
mattered was not the test's: an unreadable population and an empty one are the
same `[]`, and the empty one **passes every check and reports clean**. `tracked()
now raises `NoPopulation` with the reason, `main` turns it into a named error,
and the two zeros have separate tests.

**And the check reddened the tree over its OWN FIXTURE.** `knob_names()`
scanned every tracked non-bench `.py`, which includes `tests/` — so
`"BRAIN_SOCIAL_GHOST"`, the deliberately-absent knob in
`test_A_PLANTED_KNOB_ABSENT_FROM_THE_DOCUMENT_IS_RED`, was counted as a real
knob and the document was required to mention it. **Found the moment the test
file was staged and entered `git ls-files`** — not before, because an untracked
file is outside the population, which is the population rule demonstrating
itself. The fix is not to rename the fixture: the population for "knobs that
gate a faculty" is PRODUCTION SOURCE, a name appearing only in a test gates
nothing, and that is the brief's own wording ("read by `MindConfig` and the
social layer's config"). `tests/` joins `bench/` in the exclusion, and the
planted-red test still works because it monkeypatches `knob_names` rather than
relying on its own string being scanned.

## 3. The deviation from the brief, and its direction

The brief says to read knob names **"from the dataclasses by AST"**.
`MindConfig`'s fields are `enabled`, `session_id`, `tz` — **the knob names are
not in the class body at all**. They live in `#:` comments and as arguments to
`flag("BRAIN_MIND_LOOP", …)`. A dataclass-scoped AST walk would have found
**zero knobs and passed vacuously**, which is the structurally-zero-denominator
fault the check exists to avoid.

So the matcher reads string constants matching the knob pattern across the
tracked non-bench tree: a **superset** of what the brief named. A superset is the
right error direction here — this clause exists to catch a knob nobody is
maintaining, so over-inclusion costs a sentence in the document and
under-inclusion costs the whole point. Ruled acceptable by planning as the
brief's reading.

## 4. The thirteen tests, and the two shapes that would have reddened good input

| test | what it would catch |
|---|---|
| `…parses_BOTH_section_shapes` | **the premise.** `**3.6 Deliberation (L4).**` is a bolded run-in, not an ATX heading; a headings-only matcher calls every 3.x and 4.x citation dangling and **reds a correct brief** |
| `…PLANTED_BRIEF_WITH_NO_SECTION_IS_RED` | the omission the convention is about |
| `…CITING_A_SECTION_THAT_DOES_NOT_EXIST_IS_RED` | a citation that resolves to nothing |
| `…SERVES_NONE_WITH_A_REASON` | the 2026-10-14 amendment, **both arms**: the statement is accepted, a bare `none` is not |
| `…RESULTS_FILE_WITHOUT_THE_MENTION_IS_RED` | a landing that moved a system and never looked at the record |
| `…PLANTED_FIFTH_STATUS_WORD_IS_RED` | the clause whose first catch was the tree itself |
| `…AUDIT_ROW_FILED_UNDER_A_SECTION_THAT_DOES_NOT_EXIST_IS_RED` | a row filed under nothing |
| `…RESULTS_FILE_NEWER_THAN_THE_AUDIT_DATE_IS_RED` | **landing-relative, not clock-relative**; the second arm proves a file that moved no row is silent whatever date it carries |
| `…PLANTED_KNOB_ABSENT_FROM_THE_DOCUMENT_IS_RED` | a faculty dropped silently |
| `…KNOB_MATCHER_TAKES_A_NAME_AND_NOT_A_SENTENCE` | the 35-against-34 inflation |
| `…UNREADABLE_POPULATION_IS_AN_ERROR_AND_NOT_AN_EMPTY_ONE` | git unavailable reading as "nothing to check" |
| `…EMPTY_AUDIT_TABLE_IS_AN_ERROR_AND_NOT_A_PASS` | every row clause passing vacuously |
| `…REAL_TREE_IS_GREEN_AND_ITS_POPULATION_IS_NOT_ZERO` | **last, and through the entry point as a subprocess** — a check that passes on import and dies at its own argv is the `check_live.py` fault |

**The clock clause is the one worth re-reading.** A freshness check against
`today` inside `make lint` would red every push with the passage of time and no
change to the tree — the `date.today()` trap, and a gate that fails on the clock
trains the push past it. This one reds only when a results file **says** a row
moved and carries a date later than the audit's.

## 5. How the gate scripts inherit it, verified by reading and not by grepping

`make lint` is the only wiring. **`tools/push_gate.sh:163`** runs `make lint`
directly. **`tools/four_gates.sh:603-612`** runs `make "$g"` over
`lint test test-orders test-clock` — so a grep for the literal `make lint` finds
nothing in that file and the inheritance is real anyway. Nothing was added to
either script: a direct call in a gate would be a second place to keep this, and
the one that goes stale.

## 6. What this does NOT do

* **It does not check that a mention is APT.** "A results file 176+ mentions
  `personality.md`" is satisfiable by a wrong sentence pasted faithfully, the
  same way "a count is reported with its query" is satisfied by a wrong query.
  It catches omission. Stated here rather than left for a reader to over-trust.
* **It does not read the prose.** Nothing checks that section 9 describes the
  briefing; only that a brief citing section 9 names a section that exists.
* **IT CHECKS ONLY THE FIRST CITATION IN A LIST, and that is a hole found
  before landing rather than after.** `CITATION` is
  `\bsections?\s+(\d+(?:\.\d+)?)`, which captures one number after the word, so
  brief 181's "**Serves ... sections 4.1 and 4.2**" is read as `4.1` alone and
  `"Serves section 4.1 and 99.9"` **passes**. Both 4.1 and 4.2 exist, so
  nothing in the tree is wrong today; the clause simply under-detects, which
  is why it was not worth restarting an hour of receipt for. It is "a grep for
  one spelling is not a search for the name" inside a regex. **Fixed in 180's
  commit** with a list-aware pattern and a planted red on the arm this version
  passes (a list whose second member does not exist), driven against a single
  citation, `4.1 and 4.2`, and `9, 13 and 14`.
  **LANDED 2026-10-14 in 180's commit** (results 180 section 8): a plural head
  takes the whole run, a singular head takes a further member only if it is
  dotted, so `section 3.6 and 86 items` stays one citation. The new stated
  limit is that `section 3 and 9` reads as one, pinned by its own test; it
  under-detects and never reds good input.

* **THIS TOOL MADE THREE DOCS FAMILIES INTO INPUTS OF `make lint`, AND THE
  DOCS-ONLY PUSH ROUTE CANNOT SEE IT** (found 2026-10-14 by gx10-1, verified
  at source here, after its 176 docs-union push). `record_check` reads
  `docs/architecture/personality.md` (`:43`), every brief numbered 176+ and
  every results file numbered 176+ (`:297-298`, through `git ls-files` on a
  directory PREFIX). `tools/union_check.py` passes all of them and is right
  to: its `READ_CALLS` looks for a path inside a read call's own expression,
  and this tool names no literal — there is no read dependency to find, so
  `rc 0` is the correct answer to the question that was asked.
  **The general form: a path classifier answers "does this publish code", not
  "does a gate read this", and those two questions had the same answer in
  this tree until this task.** What covers such a push is the union `make
  lint` the push gate re-runs, not the path classification — gx10-1 reported
  a hand read of fourteen `CLAUDE.md` mentions as the thing that made its
  push safe and corrected itself: right answer, wrong premise, in the
  direction of safety, which is the kind that goes stale silently. **The
  176 floor is part of the rule**: a results file numbered BELOW 176 is not a
  lint input, so "docs are special now" would be the wrong generalisation.

* **`make lint` does NOT run `ruff format`, and the repo is not
  format-clean.** gx10-1 measured 3 of the 5 files it touched for 176 as
  needing reformatting (2026-10-14) and deliberately left them: `make lint` is
  `ruff check .`, then `shadow_lint.py`, then this tool, and reformatting on
  the eve of a receipt to satisfy a check the gate does not run is how a green
  window goes red for a reason nobody asked for. Recorded here, beside the
  description of what the lint gate checks, so a later reader proposing
  `ruff format` in `make lint` knows it is a **tree-wide** change and not a
  one-file tidy.

* **The results clause has an empty population today** (0 files numbered 176+),
  so it is untested against the real tree and its planted red is all the
  evidence there is. The population line makes that visible on every run.
