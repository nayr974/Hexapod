# 308: the census control bound was a space-stamped `datetime()`, and the window-cost delegation was a clause short

Brief: `docs/tasks/308-the-census-control-bound.md`. Box: **gx10-2**, worktree
`/home/ryan/build/wt-269`, branch `wt/281-names`. Serves
`docs/architecture/personality.md` section 11 (watching the mind work: the
census is an instrument of record).

no-row-moved: tooling only. Section 11's audit row names the console's
per-faculty views, not the census; no faculty, output or behaviour of the
robot changed, and nothing here is live on any box until gx10-1 pulls.

**gx10-2 has no `hexapod.db` and must never have one.** Every figure below is
derived either from this repo's own raw material or from a store this task
builds in memory, and the two figures that need the live store are named as
owed rather than restated. Raw under `bench/308/`.

## 1. What was wrong, and the shape it belongs to

`tools/census.py`'s `turns` control bound was built

    and ts >= datetime(?, ? || ' days') and ts < ?

`datetime()` returns a **space**-separated stamp and `' '` (0x20) sorts below
`'T'` (0x54), so against this column's ISO `T` stamps the bound admits every
row from the **start of that day**. The line above it reads "the preceding
equal interval"; the interval was not equal, and nothing in the output said
which interval it was.

This is the fault family the task sits inside: a reading taken without
establishing that its subject was observable. The control's subject was 21
hours wider than its reader believed, and the only cure that has ever worked
on it is sampling more than once and printing the three states where there
are three. So the bound now prints its two bounds, refuses a stamp that is
not ISO `T`, and has one owner both tools import.

## 2. The derivation, re-done here, and where it disagrees with the record

Not taken from the brief. The inputs are the `params:` lines `census.py`
printed beside its own query in `bench/248/turns.txt` and
`bench/248/turns-291-window.txt`; the script is `bench/308/derive_bound.py`
and its output `bench/308/derive_bound.txt`
(`/usr/bin/python3 -I bench/308/derive_bound.py`, sqlite 3.45.1, gx10-2,
2026-10-29T23:59Z).

| | 7-day run (`bench/248/turns.txt`) | 291 run (`turns-291-window.txt`) |
|---|---|---|
| window | `[2026-10-22T21:41:03, 2026-10-29T21:41:03]` | `[...T18:12:15.437, ...T18:56:46.360]` |
| params | `('2026-10-22T21:41:03', '-7.0')` | `('2026-10-29T18:12:15.437', '-0.0309134...')` |
| bound, `datetime()` | `'2026-10-15 21:41:03'` | `'2026-10-29 17:27:44'` |
| control it NAMES | 7 d | 44 m 30.9 s |
| control it SPANS | **7 d 21 h 41 m 03 s** | **18 h 12 m 15 s** |
| widening | 78,063 s, **+12.91%** of the named interval | 62,865 s, **24.5x** the named interval |
| printed control | 942 rows | 126 rows (against 15 in the window) |

Three disagreements with results 248 section 8.4(A), appended there as a dated
note rather than rewritten:

1. **The +16.0% and the widening are different quantities.** The interval is
   **12.91%** longer in TIME and the control printed **16.0%** more ROWS. Both
   can be right at once and they are not the same statement: the extra slice
   (2026-10-15T00:00 to 21:41) was busier than the window's own average. A
   reader who takes 16.0% as "the control is 16% too long" is wrong by a
   quarter, and a reader who takes 12.91% as "the count is 12.91% high" is
   wrong the other way.
2. **The widening generalises; the figure does not.** It is always exactly the
   TIME OF DAY of the true bound: **zero** on a window anchored at 00:00:00
   and 23:59:59 on one anchored a second before it. The defect is therefore
   invisible on the window a reader is most likely to try by hand, which is
   why the fix is a refusing function and not a corrected line, and why the
   `--check` fixture is anchored off midnight on purpose.
3. **The 812 has no raw file.** `grep -rnw 812 bench/` returns nothing; 942 is
   at `bench/248/turns.txt:52`. So "+130 rows, 16.0%" rests on one unrepeated
   read on gx10-1 whose query was not kept, which is the same shape as the
   defect it describes. **OWED, and it is the brief's step 4:** the before and
   after counts over one live window, read by gx10-1 at publish. This box
   cannot take them and did not guess them.

The larger instance was in the same raw file and went unread: the 291 run
asked for a 44-minute control and got **18 hours**, 24.5x, printing 126
against the 15 rows in the window it controls for. A ratio that large is the
one a reader would have caught; the 7-day run's 1.1x is the one that got
published.

## 3. The walk for the same construction

Not one grep. Every tracked file was read for `|| ' <unit>'` modifiers and for
`datetime(`, `julianday(`, `unixepoch(` and `strftime(` as SQL (not
`datetime.datetime`):

* **`tools/census.py`**, the control bound. The only live site. Fixed.
* **`tools/window_cost.py`**: no date function at all before this task; its
  bounds come in as arguments and are `rstrip("Z")`ed. It now owns the shared
  bound (below).
* `tools/quiet_gate.py` and `brain/social/decide.py` mention `datetime('now')`
  **in prose**, naming the trap; neither builds one.
* `brain/store/migrations/0012`, `0019` use
  `strftime('%Y-%m-%dT%H:%M:%fZ','now')` and `strftime('%s','now')` for WRITES,
  not for comparisons against an ISO column.
* `bench/` and `docs/results/` hold many historical occurrences. Raw material
  and dated records; never rewritten.

Pinned by `test_NEITHER_TOOL_BUILDS_A_BOUND_WITH_A_BARE_datetime`, **by AST,
not by text**: both files discuss the broken spelling at length and each
executes it once on purpose, so a text grep would red on the prose and teach
the next reader to delete the explanation. The arm reads the SQL string
literals outside `census.check()` and asserts none holds `datetime(`, and that
the one inside it is exactly the arm that drives the broken branch.

## 4. The fix

**One owner, both tools import it.** `window_cost.CONTROL_BOUND_SQL` and
`window_cost.control_bound(conn, anchor, days)`; `census.py` calls
`wc.control_bound`. Two modules agreeing on a spelling need one owner, and
`census.py` already imports `window_cost`.

    CONTROL_BOUND_SQL = "strftime('%Y-%m-%dT%H:%M:%f', ?, ? || ' days')"

**It refuses rather than returns.** A stamp without a `T`, or with a space,
raises `SystemExit` naming what a space bound would do. Naming a fault family
does not inoculate; only an assertion at the site does, and this one is at the
site the defect survived a receipt, a results file and a month of use in.

**NO TRAILING `Z`, and that is a recorded deviation from the brief's literal
spelling.** Brief 308 step 1 writes the cure as
`strftime('%Y-%m-%dT%H:%M:%SZ', ?, ? || ' days')`. That is CLAUDE.md's cutoff
recipe for a column whose stamps carry no fraction; **these carry one** (12,378
of 12,378 `turns` rows, results 248 section 8.3(e)), and

    '2026-10-15T21:41:03.123Z' >= '2026-10-15T21:41:03Z'   ->  False

so the brief's spelling drops its own boundary second -- the trap
`census.bounds()` exists to prevent, swapped for the one it repairs. `%f`
keeps the millisecond the column keeps. Shown in `bench/308/derive_bound.txt`
and pinned in `test_NEITHER_TOOL_BUILDS_A_BOUND_WITH_A_BARE_datetime`.

**The control prints its interval** (step 2). Every `turns` run now prints

    control interval [2026-10-15T21:41:03.000, 2026-10-22T21:41:03)  span 7.000000 d = 604800.0 s, the window's own span
    role='user' turns in the preceding equal interval: 28

**`census.py --check`** (step 2's self-check) proves the bound on a store built
in memory, needing none on disk -- the point on this box, where the defect
could only ever have been found by the other one. It seeds a uniform density
(one row every 6 h) across both intervals, anchored at 21:41:03 because a
midnight anchor reproduces nothing, and prints both spellings side by side
(`bench/308/census-check.txt`):

    window            [2026-10-22T21:41:03, 2026-10-29T21:41:03)            28
    control (fixed)   [2026-10-15T21:41:03.000, 2026-10-22T21:41:03)    28
    control (pre-fix) [2026-10-15 21:41:03, 2026-10-22T21:41:03)     32   <- a SPACE, so it reaches back to that day's 00:00
    the pre-fix control overstates by 4 rows, 14.3%

**+4 rows, +14.3%** at an equal seeded density: the 942/812 shape reproduced
in miniature, and the number is a consequence of the anchor's time of day, not
a copy of 16.0%.

## 5. Clause 3: `model_gateway` errors by tier, with an equal-length control

The window-cost rule names three populations. `window_cost.py` answered two;
the third had **zero** reads in `window_cost.py`, in `census.py` and in
`tools/window_receipt.sh`, while `census.py`'s header called the delegation
"193 step 7 as landed". `window_cost.read` now prints section 5:

* **errors by tier in the window**, and in an **equal-length control
  immediately before it**. Sections 2 to 4 control against all time, which
  answers "is this predicate dead"; the rule asks something else of this
  clause, and only an equal-length interval answers it.
* **the double encoding, read both ways.** `brain/gateway/ledger.py`'s sink is
  built with `encode=json.dumps`, so the column holds a JSON string literal and
  a plain `json_extract(json,'$.tier')` reads NULL on every such row.
  `json_type(json_extract(json,'$'))` cannot discriminate -- it unwraps first.
  The control is `json_type(json)` directly and it is **printed** beside the
  counts (`text` n, `object` n), because the count of each is not a constant.
* **the plan is pinned.** `source` and `ts` are compared bare and are the two
  columns of `ledger_source_ts`; the accessors sit in the SELECT and a residual
  clause. `bench/308/query-plan.txt`:
  `SEARCH ledger USING INDEX ledger_source_ts (source=? AND ts>? AND ts<?)`.
* **no row is in both intervals.** This tool's window is CLOSED (`ts <= hi`)
  where `census.py`'s is half-open (results 248 section 8.4(B)); an
  equal-length control written the same way would count a row sitting exactly
  on `lo` twice -- a control population containing the rows it controls for.
  The control is half-open at its top and the output says so.
* **the cost line carries three populations**, not two, and says they are
  three.

`window_receipt.sh` prints `window_cost.py`'s whole output rather than a grep
of it, so its cost line gains the clause with no change there. Verified by
reading the block, not assumed.

## 6. The tests, and the branch each drives

| arm | file | what reds it |
|---|---|---|
| `test_THE_CONTROL_IS_THE_EQUAL_INTERVAL_AND_THE_PRE_FIX_BOUND_IS_NOT` | `tests/test_census.py` | the control stops equalling the window at an equal density; and the pre-fix bound is run on the same rows and asserted strictly greater |
| `test_THE_CONTROL_PRINTS_ITS_TWO_BOUNDS_AS_ISO_BESIDE_ITS_COUNT` | same | the interval line goes away or stops being ISO |
| `test_THE_CHECK_PROVES_THE_BOUND_WITH_NO_STORE_AT_ALL` | same | `--check` stops being runnable storeless, or stops reproducing +4/+14.3% |
| `test_A_SPACE_SEPARATED_BOUND_IS_REFUSED_NOT_RETURNED` | same | the spelling regresses to `datetime()` and the refusal does not fire |
| `test_NEITHER_TOOL_BUILDS_A_BOUND_WITH_A_BARE_datetime` | same | a second bound appears, or a `Z` is added back |
| `test_THE_SELF_TEST_READS_ONE_ERROR_PER_TIER_AND_ITS_EQUAL_CONTROL` | `tests/test_window_cost.py` | the tier table or its control goes away |
| `test_THE_TIER_PREDICATE_USES_THE_LEDGER_INDEX_AND_THE_PLAN_IS_PINNED` | same | an accessor is hoisted into the leading predicate and the read becomes a scan |
| `test_NO_ROW_IS_IN_BOTH_THE_WINDOW_AND_ITS_CONTROL` | same | the control's top bound is made closed |
| `test_THE_UNWRAP_IS_LOAD_BEARING_ON_A_DOUBLE_ENCODED_ROW` | same | the unwrap is dropped; the same row read two ways is the discriminator |

**No date literal is a fuse.** The straddling fixture takes its DAY from a
seeded row and fixes only the time of day at 21:41:03, because the widening
this arm must see IS the time of day and a run starting at midnight would go
green over the defect. `--check` builds rows and window from one self-consistent
pair and calls no clock at all, so it is invariant under `make test-clock`.

**The fixture is where a wrong reader and a right one differ.** The errored
tier-`a` row in `window_cost.self_test` is written `json.dumps` twice, the way
the live sink writes it, and the `b` and `embed` ones as plain objects: a
fixture of plain objects would have agreed with a reader that never unwraps.

## 7. The record corrected

* `tools/census.py`'s header and its `window-cost` banner no longer say "193
  step 7 as landed": the phrase named a landing and was read as naming the
  rule. Both now name the three clauses and date the third.
* `tools/window_cost.py`'s header states what "as landed" meant and did not.
* `docs/results/248-...md` section 8.4(A) gains a dated SUPERSEDED-IN-PART note
  with the three corrections of section 2 above, and section 8.6 item 1 is
  marked CLOSED by 308. Neither row is rewritten.
* `docs/tasks/248-...md` step 1 also carries the phrase. A brief is a dated
  record of what was asked; left as written.
* `bench/248/window-cost.txt` carries the old banner in captured output. Raw
  material; never edited.
* **Section 11's audit row was NOT moved, and the condition is why.** The
  brief's step 4 says "moved if it names the census". The section 11 rows name
  the console's per-faculty views and the console's own surfaces; no row names
  `tools/census.py` or `tools/window_cost.py`, and nothing here changed a
  faculty or an output. Checked rather than assumed; declared in this file's
  header.

## 8. Owed, and not done here

1. **The before/after counts over one live window** (step 4). gx10-2 has no
   store. The asking is the brief's own one-line ask to the planning session;
   under decision 117 a subagent does not send it, so it rides this DONE.
2. **812's provenance.** Whoever re-reads the window should keep the query, so
   the figure has a raw file the next reader can check.
3. `tools/window_receipt.sh` needs no change, but has no arm of its own
   asserting the cost line carries the tier clause; `tests/test_window_receipt.py`
   is the place if it is ever wanted.

## 9. The receipt

`gates308b`, **LIGHT**, tree `c9dc6b46d0456daa04d41686cb053689e436c306`, HEAD
`84b80dd0a`, armed 00:08:07Z and ended 00:19:50Z on 2026-10-30, gx10-2. Log
`~/bench-archive/308/gates308b.log`, archive `~/bench-archive/308/gates308b/`.
The classifier's reason line, quoted:

> LIGHT: no perception path, no replay-marked test, no shared test
> infrastructure, and nothing collected only by test-overlay

    RECEIPT end 2026-10-30T00:19:50Z sum-of-exits 0 over 2 gates: lint 0 test 0
    10931 passed, 15 skipped, 17 deselected, 1 xfailed, 252 warnings in 685.93s
    per-file tests/test_census.py: 22 passed     tests/test_window_cost.py: 9 passed

Skipped gates, named: `test-orders`, `test-clock` and the overlay do not run
under LIGHT. The replay set is OUT OF SCOPE by count -- 6 of 10,963 collected,
not run (`REPLAY_GATE=0`). Pushed at 00:20:15Z, `84b80dd0a` on origin, carrying
306's results-receipt commit `f36fe3835` which was held behind gx10-1's window.

### 9.1 The first arm was VOID, and the reason is this task's own subject

`gates308a` exited 97 at 00:06:17Z: its census found **two other pytest trees
on the box** before lint -- `uv run pytest` and its child, in a terminal scope,
252 s elapsed -- and they were THIS session's own `make test`. Nothing
published; the census caught it exactly as designed, the arm cost four
minutes, the suite was stopped by task id (never by pattern), the box was
re-censused clear, and `gates308b` was armed on a still box.

**Why the box was not still: three background notifications reported readings
that were not in the files they named.** The first said `9372 passed, 23
skipped in 530.52s` for a `make test` whose output file held one line, `rc=0`,
and whose process was still running at 294 s; the arm was made on it. The
second and third announced this receipt GREEN and DONE, stamped 00:18:44Z and
00:19:02Z, while this box's clock read 00:09:11Z and 00:09:32Z, the log's last
write was 00:08:09Z and the unit was `active/running` -- and the second
carried `four_gates exit 0` beside `four_gates=97`, the VOID code of the arm
that had already ended. Each was read as a claim, checked against the file and
the unit, and refused; the real verdict above was read from the log 11 minutes
after the first notice claimed it.

This is the fault the brief warns of and the fault the brief repairs, in the
same hour: a reading taken without establishing that its subject was
observable. The cure was not better judgement about the number -- the numbers
were plausible, and one of them turned out to be nearly right about the
outcome -- it was sampling twice and giving the three states where there are
three. A notice ABOUT a reading is not the reading.
