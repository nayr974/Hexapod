# 305: `abandoned` is widened in words to cover a leg retired by a named repair

Box **gx10-2**, 2026-10-29. Brief `docs/tasks/305-abandoned-widened-in-words.md`.
Serves `docs/architecture/personality.md` section **7.3** (the nightly becoming
and its retry); the **audit row is moved** in this push and **7.3's prose at
`:570` is untouched** — it is the planning session's. Raw material under
`bench/305/`. Third person. Small task: two comment blocks, one test file, one
audit row, nothing written to any store.

Sites are cited **by symbol**, not `file:line`: `mind/src/mind/nightly.py` is
the file both this task and 249's record describe.

## 0. The verdict, one line each

1. **The definition widened at both sites and the narrower sentence stayed.**
   `abandoned` is now defined as terminal and not success, reached by
   exhausting attempts *or* by a one-off repair naming its reason in
   `abandoned_reason`, with `abandoned_after` reading whatever `attempts_of`
   returns — `0` for a leg never offered. Section 2.
2. **The test is a definition pin, and it was seen to fail first.** The words
   arm reds on the pre-305 tree (`abandon_exhausted`'s docstring "no longer
   names: ['narrower original case', 'exhausted by attempts', 'retired by a
   one-off repair', 'abandoned_reason', 'never offered', 'attempts_of',
   'terminal and not success']"), and reds again if *either* case is deleted
   or a seventh state arrives. Sections 3 and 4.
3. **The vocabulary is stated in exactly two places in code**, and the census
   that establishes it is a command, not a description. Two unrelated
   populations share the spelling and were deliberately left. Section 5.
4. **This closes results 249's 9.2 open item** (the docstring disagreement)
   and **lands the 7.3 annotation 249's 9.3 recorded as owed after 305**.
   Section 6.

## 1. What was false, and about which rows

249's data repair ran on gx10-1 at **2026-10-29T20:30:28.583Z** on ruling
`fedf75064` and wrote `abandoned` onto two legs that predate 232's retry
mechanism: `nightly:becoming@2026-09-28` (frozen at `error`, a held call where
nothing answered) and `nightly:people@2026-09-12` (frozen at `timeout`, a real
904.6 s run). Neither was ever offered once — they sat 31 and 47 days outside
both walks — so each carries `abandoned_after: 0`, a **written integer** and
`attempts_of`'s own reading, with the `attempts` key still **ABSENT**, plus a
per-leg `abandoned_reason` naming the repair, the ruling and that leg's own
reading (results 249 sections 9 and 9.1; `bench/249/readback-20261029T2033Z.txt`).

`abandon_exhausted`'s docstring opened "Stamp `abandoned` on every leg that
used its last offer", and the `STATUS` comment block glossed the state as "it
was owed for `RETRY_MAX_ATTEMPTS` and is now a gap its dependants can see".
Both sentences were false of two of the state's own rows — and of **all** of
its rows, since those two are the whole of `abandoned` in production: 1,016
`nightly:%` legs at the read-back, 1,014 `success`, 2 `abandoned`, 0 `error`,
0 `timeout`, and the walk that the old definition describes **has never fired**.

The amendment proposing a separate `retired` state was **withdrawn** at
`f048d2d27`. So the rows stay, nothing is migrated, and the words move.

## 2. The two sites, widened

Both edits are comment text only. `abandon_exhausted`'s body, `STATUS`'s
contents, `retryable`, `stamped`, `attempts_of` and every caller are
byte-identical; the diff is 52 inserted lines and 0 deleted in
`mind/src/mind/nightly.py`.

**2.1 The `STATUS` comment block.** The 232 sentence is kept verbatim as the
narrower original case, and a block follows it: `abandoned` is terminal and
not success and a leg reaches it two ways — exhausted by attempts
(`abandon_exhausted`'s own walk, `abandoned_after` a count) or retired by a
one-off repair that names its reason in a per-leg `abandoned_reason`. 249's
two legs are named with their date and their `abandoned_after: 0`, and a
reader meeting that 0 is told in the same place that it is not a bug. The
block closes on what the state is **not**: there is no `retired` state, the
dict stays at six words, and `abandoned_reason` carries the difference.

**2.2 `abandon_exhausted`'s docstring.** The first line is kept and is now
*named* as the narrower original case — "kept and not replaced: it describes
what this walk writes, and keeping it is what makes the second case legible as
a widening rather than as the definition having always been loose". Then the
two cases as a list, the second carrying the dates, both legs' readings, and
the sentence a reader of a 0 needs: `abandoned_after` is `attempts_of`'s
DEFAULT for an absent key, written as an integer, so it is a reading and not a
count of spent offers. It closes on the withdrawn amendment, that this
function is unchanged and still retires only the first case, and that nothing
in the tree writes the second (the repair is a one-off under `bench/249/`).

**Why the old sentence stays.** Deleting it would lose the before-picture that
made the distinction visible at all — 232's author objected *from* that
sentence, which is how the disagreement was found (results 249 section 9.2).
It is the same reason a pinning test is never deleted to make a change green.

## 3. The test, and the red it was seen to produce first

`tests/rules/test_305_abandoned_covers_a_repaired_leg.py`, 5 tests, LIGHT-mode
set, `-m "not live"`.

| arm | what it pins |
|---|---|
| `STATUS_IS_EXACTLY_ITS_SIX_WORDS_AND_RETIRED_IS_NOT_ONE` | the closed vocabulary by exact dict equality, the six words listed and sorted, and `retired` absent from keys and values |
| `BOTH_SITES_DEFINE_ABANDONED_AS_BOTH_CASES` | **the definition may not narrow in either direction**: each site must name the narrower original case *and* the repair case |
| `A_REPAIRED_LEG_IS_TERMINAL_TO_BOTH_WALKS_AND_STILL_A_GAP` (×2 legs) | the three readers against the repaired row, each with a control |
| `A_FOLD_OVER_EVERY_NIGHTLY_ROW_KNOWS_EVERY_STATE` | `unknown == 0` over the whole `nightly:%` population, the fold asserting it reduced its input |

**Seen to fail before it was trusted.** `bench/305/vocabulary-test-runs.txt`
carries both arms with the blob hash of the file under test:
`c52ea8e8ed9c3dd6a87542cee9d1c4fdce1acdbc` (pre-305) → **1 failed, 4 passed**,
the failure being the words arm with the seven phrases it could not find;
`1e1e2e413736b70618c9cb29cc3b4e377f6ae8fc` (305) → **5 passed**. The four
row-reading arms pass on both, which is the point: the rows did not change, so
a purely behavioural test would have been green over the defect. The whole
nightly set on the 305 tree — `test_nightly_retry.py`,
`test_nightly_month.py` and this file — is **43 passed**.

**The fixture is built by calling the writer.** The row is composed by
importing `bench/249/repair_frozen_legs.py` by path and calling its own
`proposed(before, "abandoned-ruled", n)` — the function that composed the live
write — then decoding its JSON once, because `Store.set` owns the encoding of
`jobs.after_guards` and refuses an already-serialised string. The pre-repair
row handed to it carries no `attempts` key, which is the only property of it
results 249 establishes; its `ts` is seeded from the leg's own target date and
is said to be seeded, because results 249 publishes the pre-repair
`updated_at` and a fixture may not invent a reading.

**No date here is a fuse.** Every target date comes out of the leg's own key
and every walk is handed a `today` derived from it (`day + 1 day`), so nothing
reads a clock and no window moves with the calendar. **No store on this box**:
the fixture DB is `tmp_path/nightly-305.db` and is deliberately **not** named
`hexapod.db`.

## 4. The readings, each against a control that proves the walk arrived

A negative from a walk that never reached the date would prove nothing, so for
each leg two sibling faculties are seeded **on that same date** in states the
walks must act on, and the control's positive result is asserted first:
`mood_integrate` `deferred` at 1 attempt (the retry walk must offer it) and
`curiosity` `deferred` at `RETRY_MAX_ATTEMPTS` (the abandon walk must retire
it). Both controls are other faculties, never the rows under test.

| reader | the control | the repaired leg |
|---|---|---|
| retry walk, `owed_dates` / `retryable` | `owed_dates` names `mood_integrate` for that date; `retryable` True | the leg is **absent** from that date's list; `retryable` **False** |
| abandon walk, `abandon_exhausted` | retires `curiosity` **in the same call** | returns only the control; the leg's `after_guards` and `last_status` are **equal before and after**, `writer` still `mind.nightly.repair249` |
| the dependants' gap view, `stamped` | — | **False**: still not a success, so the gap stays visible to `/health.nightly` and `digest.gaps` |

The row's own reading is asserted beside them: `abandoned_after == 0` and
`isinstance(..., int)`, `"attempts" not in guards`, `attempts_of(row) == 0`,
and `"249 step 2's data repair"` in the reason. **`retryable` returning False
is load-bearing here and the status is what does it**: `attempts_of` reads 0,
so the attempt predicate `0 < 3` would be True and the leg would be offered
for ever if the terminal-status check above it were removed. That is precisely
the narrowing this test exists to catch.

## 5. Where the vocabulary is stated — a command, not a description

`bench/305/vocabulary-census.txt`, population `git ls-files` (10,397 tracked
files), never a disk walk. Searched by **symbol** (`ABANDONED`), by **literal**
(`"abandoned"`), by **field name** (`abandoned_after`, `abandoned_reason`) and
across `docs/` outside `results/` and `tasks/`.

**The nightly state's definition is stated in exactly two places in code**,
and both are the ones widened. The other hits were read and left, with reasons:

- `brain/src/brain/scheduler/nightly.py`, the caller — `out["abandoned"] =
  retired` and one log line. It names the state; it **defines** nothing, so
  there is nothing to widen. Unchanged.
- `mind/src/mind/curiosity.py` / `mind/src/mind/residents.py` /
  `tools/arm_expiry_repair.py` — `("archived", "abandoned", "resolved")`, a
  **curiosity** lifecycle status, and a `counts["abandoned"]` on the decay
  row. A different population that shares the spelling.
- `brain/src/brain/integrations/roon.py` — `BROWSE_ABANDONED`, a browse-call
  state. A third population, also unrelated.
- `docs/rules/mind-faculties.md` — "abandoned after 10800 s untouched" and
  ">45 d → abandoned" are the curiosity and goal lifecycles, not this state.
  **No `docs/rules/` file states the nightly `abandoned` definition.**
- `tests/rules/test_nightly_retry.py` — 232's own arms, which assert the
  walk's row (`abandoned_after == RETRY_MAX_ATTEMPTS`, "never completed"). They
  describe the **first** case and stay exactly as they are; 305's file carries
  the second. They remain green.

So the answer to "is it stated in more than one place" is: **two in code, one
audit row, one line of section 7.3's prose.** The prose is the planning
session's and is not touched by a worker; it reads "then abandoned with the
count", which is the first case and is still true of it.

## 6. The audit row, and the two open items this closes

`personality.md`'s 7.3 row *"a failed nightly leg is retried for the same
date"* said "after which `abandoned` records a gap its dependants can still
see" and "THE TWO FROZEN LEGS ARE NOT REPAIRED BY THIS" — both statements
about this vocabulary, so the row is moved. A dated clause is **appended**,
nothing rewritten (the diff deletes exactly one line, the row itself, and
re-adds it extended): the repair's stamp and writer, `abandoned_after` as a
written integer 0 with `attempts` absent, the 1,016/1,014/2 population, the
withdrawn amendment, what 305 widened at which two sites, and that the
function, the rows and the six-word vocabulary are unchanged. Status column
stays **LIVE**.

Two items close with it: results **249 section 9.2** recorded the docstring
disagreement as fixed "at the docstring, not at the rows" by this brief, and
**249 section 9.3** recorded the 7.3 annotation as "owed to planning, after
305" on the ground that a row written that night would state a definition
about to move. It has moved; the row now states the moved one.

## 7. What this task did not touch

No store (this box has none and must never grow a `hexapod.db`); no live unit
(`stt-nemo-speech`, `stt-second-pass`, `tts-qwen3-vc`, the Tier B container);
no TTS bench and nothing of queue item 304; `abandon_exhausted`'s body and
every other function in the file; the six-word `STATUS` vocabulary; 232's own
tests; `personality.md`'s prose. Nothing changes at runtime — gx10-1 publishes
words and a test at its next gated restart.

## 8. The receipt

`gates305a`, **LIGHT**, armed detached (`tools/arm_watcher.sh`, transient
`--user` unit, derived ceiling 6177 s) on tree
**79cf6369b326c35f020f7ef37bebc3cade6cdc74**, HEAD `c0c09181261e9552efb7562b3981dfeb86622698`,
base `origin/main 0be721b14`. Log `/home/ryan/bench-archive/305/gates305a.log`,
gates under `/home/ryan/bench-archive/305/gates305a/gates/` (a per-run archive
directory, so `four_gates.sh` has no non-empty one to refuse at exit 93).

**The mode is the classifier's**, quoted from the receipt's own `######## MODE`
line: `LIGHT: no perception path, no replay-marked test, no shared test
infrastructure, and nothing collected only by test-overlay` (span 6 paths,
`origin/main..HEAD`); the wrapper and the header agree. No Tier A outage, no
engine stop, nothing restored — "NOT ZERO — not measured, because nothing was
taken away. Tier A served throughout."

    RECEIPT end 2026-10-29T20:58:04Z sum-of-exits 0 over 2 gates: lint 0 test 0
    GATE lint exit 0   20:46:23Z -> 20:46:28Z
    GATE test exit 0   20:46:28Z -> 20:58:02Z
    10902 passed, 15 skipped, 17 deselected, 1 xfailed  (690.64 s)
    dirty-lines-before 0 / dirty-lines-after 0
    census foreign=0 matched=0 own-cgroup=0 at both edges (2 own-cgroup mid-test)

`^FAILED ` and `^ERROR ` in the receipt's own log: **0**. The verdict was read
from the receipt file and from `systemctl --user show` (`Result=success`,
`ExecMainStatus=0`, `ActiveState=inactive`), not from a background notice.

**The skip set, 15, named by reason**: 11 perception/SEV arms needing the
`opencv-python-headless==5.0.0.93` overlay, 1 faces arm likewise, 1
`test_align_head_candidate` (no `nvidia/Qwen3.8-Flash-Next-FP4-Local` snapshot
on this box), 1 `test_d9d10_records` (this box reproduces the evidence), 1
`test_receipt_mode` arm needing `.venv` (absent in a worktree). None is in
this span's subject. The `live` set is out of scope by mode: a LIGHT receipt
takes no outage and this task touches no live surface.

**ON ORIGIN c0c09181261e9552efb7562b3981dfeb86622698**, tree
79cf6369b326c35f020f7ef37bebc3cade6cdc74, at 2026-10-29T20:58:36Z, by
`tools/push_gate.sh --push <tree>`; `merge-base --is-ancestor` against
`origin/main` confirmed after a fetch, and `git ls-remote origin
'refs/push-take/*'` is **empty** — the window take ref has left origin.

**Origin moved twice under this task and both times it was a rebase, not a
routine.** `arm_watcher.sh` refused the first arm at exit 11 ("origin/main is
NOT an ancestor of HEAD... 1 commit behind"), which is the check `push_gate.sh`
makes at the other edge; both movements were gx10-1/planning docs-only commits
(`a3ddec683`, then `0be721b14`). Each time: rebase, re-run `make precheck`
(the tree id changes, so the marker must), arm again. The precheck marker for
the receipted tree is `.precheck/79cf6369b326c35f020f7ef37bebc3cade6cdc74`,
written green at 20:46:08Z, 631 tests over the span's own files.

The hold line went to both sessions by bridge id once the unit was armed and
the take ref was on origin, carrying the classifier's mode.
