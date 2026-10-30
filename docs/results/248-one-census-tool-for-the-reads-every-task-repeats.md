# 248: one census tool for the reads every task repeats

Box gx10-2 (the build half), 2026-10-25. Brief
`docs/tasks/248-one-census-tool-for-the-reads-every-task-repeats.md`
(planning, 2026-10-22, on Ryan's order to cut token use). Serves none: an
operational tool, so no `personality.md` row moves. The **first live run is
gx10-1's** step 3, against the store this box does not have. Blobs:
`tools/census.py` `49027be2`, `tools/quiet_gate.py` `1106d77c`,
`tools/window_cost.py` `adea0996`.

**Order note.** The brief says "Order on gx10-2: after 247". Planning reordered
it on 2026-10-25 so that 246 and 247 follow gx10-1's 275 publish — an arm runs
the LIVE tree's `tools/`, and 275 step 5 fast-forwards that tree, so a 246/247
landing before it would put a rewrite of `four_gates.sh` into force on the
other box mid-receipt. 248 runs first because it touches neither file.

## 1. Step 0: the premises, and the four that do not reproduce

**(a) THE WINDOW-COST READ IS ALREADY A TRACKED TOOL.** The brief asks for a
`window-cost` subcommand implementing "193 step 7's window cost query as
landed". It is landed — as `tools/window_cost.py`, with
`read(db, *, start, end)`, its own `--self-test`, and stdlib-only imports.
So the subcommand **delegates** and does not re-implement. Re-typing that SQL
here would have been precisely the fault 248 exists to end, committed by 248
itself, and it is pinned: `test_THE_WINDOW_COST_SUBCOMMAND_DELEGATES_AND_DOES_NOT_RESPELL`
asserts `wc.read(` is called and that this file holds no `from runs` query
of its own.

**(b) THE CLASSIFIER'S CITATION POINTS ONE FUNCTION SHORT.** The brief cites
`tools/quiet_gate.py:573-640` for "the turn-source classifier". That range is
the CONSTANTS block (`TURN_SOURCES`, `RYAN_SOURCES`, `OVERHEARD_SOURCES`,
`ROBOT_SOURCES`); the callable is `source_bucket` at `:648`. Both are
imported. `quiet_gate.py` is stdlib-only, so importing it does not cost this
tool its own `/usr/bin/python3` constraint — checked, not assumed.

**(c) "THE THREE THE RULED CLASSIFICATION DOES NOT NAME" DOES NOT REPRODUCE.**
Step 2 asks for a turns row per declared source "including the three the ruled
classification does not name". There are none. The schema CHECK
(`brain/src/brain/store/schema.sql:63-65`) and `TURN_SOURCES` agree exactly
at seven values, and task 163 named `presence`, `iv_proposal` and
`iv_proposal_deliver` in `ROBOT_SOURCES` on 2026-10-14 — eight days before
the brief was written. The arm asserts the property that still has teeth:
**every declared source lands in a bucket**, so a migration that appends one
reds it. NULL is the eighth state and is named, not folded.

**(d) THERE IS NO REDACTION HELPER IN THE TREE.** The brief says to read "the
key-name redaction helper if one exists". None exists (looked for,
2026-10-25). So the discipline is selection BY NAME at every call site, and
the guard is a test rather than a helper.

**A NAME THREE COMPONENTS SPELL IS SPELLED THREE WAYS.** `("voice", "web")`
— his channels — is spelled independently in three tracked places:

| where | name | form |
|---|---|---|
| `brain/src/brain/row_keys.py` | `HIS_TURN_SOURCES` | literal tuple |
| `tools/quiet_gate.py` | `RYAN_SOURCES` | slice of `TURN_SOURCES` |
| `tools/window_cost.py` | `HIS_SOURCES` | **bare literal** |

while `quiet_gate.py`'s own comment on that slice says *"there is no second
copy anywhere"*. It is the repo's own named fault — "a name two components
both spell will be spelled two ways" — with the comment that denies it sitting
on one of the copies. **248 does not repair it**: two of the three are outside
this brief's named files, and `window_cost.py` is a file a receipt runs. It
is PINNED instead, by
`test_HIS_CHANNELS_ARE_SPELLED_THREE_TIMES_AND_THIS_PINS_THEM_EQUAL`, so the
next divergence is loud; the repair wants an owner.

**A fourth stale-citation note, for the record.** `quiet_gate.py:573` opens
"THIS QUOTE HAS NOW GONE STALE TWICE, AND IT IS THE CITATION THE WHOLE DESIGN
RESTS ON" — the schema quote above `TURN_SOURCES` was wrong twice while the
tuple was right both times. That is the fifth instance this week of a comment
outliving the code it describes, and the reason every citation in this file
carries a blob.

## 2. Step 1: the tool

`tools/census.py`, stdlib only, `?mode=ro` by URI, the store path a
required argument that is never derived. Six subcommands, each taking the
window as two ISO bounds and printing **its query, its denominator and a
control** beside the figure:

| subcommand | reads | notes |
|---|---|---|
| `turns` | rows per day by `source`, bucketed by `quiet_gate.source_bucket` | control is the equal-length interval before |
| `gates` | `source='gateway'`, `$.kind='gate'` by gate/admit/reason | **the key list prints first** |
| `presence` | `person.enter`/`person.leave` per hour by rung | `json_type($.rung)` beside the count |
| `window-cost` | **delegates to `window_cost.read`** | 193 step 7 has one owner |
| `nightly` | `jobs` legs by `last_status` | prints that `jobs` is keyed, not a history |
| `events` | `$.event` census over a source | **NULL bucket first**, `$.kind` beside |

Three decisions worth stating:

**Counts carry `json_type`.** An absent key and a JSON null are two rows and
never one. 281's census turned on exactly this distinction (`last_noted` was
json-null on 12 of 12, not absent, which made a design over it a design over
an empty column), and 249's `attempts` reads 0 when absent — where absent and
0 want different repairs.

**The trailing `Z` is stripped, in a named function.** `ts` is ISO with a
`T` and no zone suffix, so a bound written `...:00Z` drops every row in its
own boundary second: `.` sorts below `Z`. `window_cost.py` strips for the
same reason; this is the second place the rule must hold, which is why it is
`bounds()` and not two `rstrip` calls. An arm asserts the ordering fact
itself, so the reason survives the function.

**`nightly` prints what its table is.** `jobs` is keyed, one row per job,
not a run history (249's step 0), so each count is a leg's CURRENT state. A
reader who thinks otherwise reads "2 error" as two failures rather than two
legs now holding an error. The output says so.

## 3. Step 2: the arms

`tests/test_census.py`, **17 arms, all green**. Every fixture row is written
by `Store.append` — the writer the brain itself calls — so no arm can pass
against a shape the brain does not write. The tool is driven as a
**subprocess through its own argv**, because a tool that passes when imported
and dies at its argv is the `check_live.py` fault.

**The mutant arm, and the proof it has teeth.**
`test_NO_SUBCOMMAND_PRINTS_A_TEXT_BEARING_VALUE` seeds a transcript, a
`turn_cut.partial`, a `tts_trace` clause list and a `curiosity.<slug>`
state key, each carrying a sentinel that appears nowhere else, and asserts no
subcommand's stdout contains it. Verified by mutation rather than by passing:
replacing `gates`' key-by-name select with `select ledger.json` **reds it**,
and restoring greens it again. A guard that has never been seen to fail is a
preference.

Also pinned: every subcommand is zero and does not crash on an empty store;
every figure carries its query and a denominator; the key list precedes the
counts; the NULL bucket precedes the named events; and a missing store exits
non-zero **without creating the file** — on a box whose rule is that
`hexapod.db` must not exist, a reader that creates an empty one is the whole
fault.

## 4. What is owed, and from where

**Step 3 is gx10-1's**: each subcommand once over the last seven days, the
outputs into this file as the tool's own tables, and one line per subcommand
saying which earlier results file's hand-typed read it reproduces **or
contradicts**. gx10-2 has no store, so every figure here is from fixtures and
this file contains no live reading at all.

The three-way duplication of `("voice", "web")` is recorded above and
**unowned**: it wants a brief, and it is not this one.

## 5. The receipt, and a claim this receipt refuted before it landed

`gates248`, mode **LIGHT**, tree `a9ef95c5`, HEAD `f357dc99` over origin/main
`ac9988f8`, sum-of-exits 0 over 2 gates (lint 0, test 0), 18:20:34Z to
18:31:21Z, archive `~/bench-archive/248/gates248a`. Counts: **10447 passed, 14
skipped, 17 deselected, 1 xfailed**, and the replay invocation separately **7
skipped, 10472 deselected**.

The brief names no mode and this file does not pick one. `tools/receipt_mode.py
--base origin/main --head HEAD` returns LIGHT over the span's three paths, and
its reason line verbatim:

    LIGHT: no perception path, no replay-marked test, no shared test
    infrastructure, and nothing collected only by test-overlay

**The part I wrote before the run and the receipt then refuted.** This section
first said that because `make test` is three commands whose third is the replay
gate alone (`Makefile:67-71`, "the row-keys lint, then the suite, then the
replay gate ALONE"), a LIGHT receipt on this box is exposed to a replay SIGSEGV
exactly as a FULL one is. Half of that is right and half is not, and the
receipt's own log is what separates them.

Right: the mode does not decide which tests run. A LIGHT receipt runs the
replay invocation exactly as a FULL one does; the mode governs the five gates
and the engine outage. That was worth writing down, because gx10-1 and I had
both been reading LIGHT as `-m "not replay"` earlier the same afternoon.

Wrong: that gx10-2 is exposed to it. The replay invocation here is **7 skipped,
nothing run**. `tests/replay/test_perception_gate.py:55` points
`ARCHIVE` at `~/bench-archive/31`, which exists on gx10-1 and not on this box,
so every case skips with "this gate runs on gx10-1, where the sequences live
outside the repo (CLAUDE.md's 5 MB rule)" -- and the file's own docstring says
so in point 3: "this gate is skipped, not failed, anywhere else". **No replay
child runs on gx10-2 at all**, so no receipt of mine can take that SIGSEGV. The
exposure is real and it is gx10-1's.

The shape is the one this file is about. I reasoned from the Makefile to a
conclusion about a box, correctly as far as the Makefile goes, and did not open
the file that decides it -- while writing a results section whose subject is
reads that get re-derived instead of re-read. The receipt refuted it eleven
minutes later and the correction cost a docs push.

**The NVRM baseline, which stands for a different reason than I filed it
under.** It was taken before the receipt as the attribution baseline for a red
that, it turns out, cannot happen here. It keeps its value as the cross-box
control: gx10-2 carries 559 `NV_ERR_NO_MEMORY` lines this boot and every one is
`_memdescAllocInternal(pMemDesc) @ mem_desc.c`, not one through
`kgrctxAllocMainCtxBuffer -> kgrctxAllocCtxBuffers @ kernel_graphics_object.c`,
the chain results 130 tallies 7-for-7 on gx10-1. Same `NV_ERR_NO_MEMORY`,
different allocation path, 0-for-559, so 130's chain is **the chain on gx10-1**
rather than the chain -- a verdict wider than its subject, and a second box is
what shows it. The count also needs its distribution or it reads backwards: all
559 sit in one burst on 2026-10-24, 556 in the 20:00Z hour and 3 at 22:13:46Z,
on a boot from 2026-10-22, nothing since. 559 looks like noise and is a quiet
line with one spike. Read unprivileged with `journalctl -k`; `dmesg_restrict`
is 1 on this box too and `journalctl -k` is still the route, which is the
generalisation of 275's rule to a second box.

**A count correction that applies to every skip figure in this file's
neighbours.** `tests/rules/test_perception_sev.py:81` is a column-0
`pytest.importorskip("cv2")`: it stops collection, so it is reported as one
`skipped` and is not an item, and it is not deselected by `-m` because
collection never reaches marker selection. Every selection in this repo
therefore carries one free non-item skip. On this tree `pytest -m replay
--collect-only -rs` prints `collected 10478 items / 10472 deselected / 1
skipped / 6 selected`: the replay population is SIX, and the seventh outcome in
a replay log is that module. This is task 160 A.3's file and
`tools/module_level_skips.py` declares the set; the finding is a pointer, not
news.

It reconciles the two boxes exactly, which is the use of it. This receipt:
10447 + 14 + 1 = 10462 outcomes, less the one non-item = 10461 items, plus 17
deselected = **10478**. gx10-1's `gates275b` on tree `5613acb1`: 10428 + 16 + 1
= 10445 outcomes, less one = 10444 items, plus 17 = **10461**. The difference
is 17, which is `tests/test_census.py`, this task's own file. A suite count
difference reconciled per file, as CLAUDE.md asks.

The 14 skips here against gx10-1's 16 are therefore 13 item skips against 15,
and the **15 -> 14 difference this box has carried as UNRESOLVED was comparing
two numbers that each silently included a non-item**. That does not resolve it
-- 246 step 6 is still the brief -- but both denominators were wrong and that
is worth knowing before anyone measures.

## 6. A 262 MB artefact the push gate caught, and its removal

`tools/push_gate.sh --push-docs` refused this task's correction with a clean
diff and union lint exit 0: **a `.venv` existed under the worktree being
pushed**, `/home/ryan/build/wt-269/.venv`, 262 MB, born 2026-10-25 04:36:32
-0700 -- inside this session's own earlier window, so one of this box's own
`uv run` calls made it without the two guards. It is the 2026-10-13 fault's
artefact, the one `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1` exist to prevent,
and it is gitignored (`.gitignore:4`), so nothing in the push CONTENT was
affected and no lint gate would ever have seen it.

The gate refuses anyway, and says why in its own line: "removing it is the
operator's call, not this gate's". That is the right split. A tool that deletes
262 MB because it is in the way is a tool nobody can run safely.

It was moved first and deleted second, on the facts read in the same call: no
process held it (a walk of `/proc/*/cwd` and `/proc/*/exe` for the path found
none), it was gitignored and untracked, and a venv is reconstructible by
definition. Moved to `/home/ryan/.cache/stray-wt269-venv-20261025T1836Z`,
then removed after the planning session confirmed, with the path named and
`du -sh` read in the same call as the `rm`: 262M, 4 entries at top level, and
both `ls` checks after it empty.

The reason to record a removal this ordinary is that the gate's refusal is the
only reason anyone knows it was there. A green docs push would have left a
262 MB venv in a worktree indefinitely, and the next `uv run` without guards
would have resolved against it instead of the live venv -- which is how the
2026-10-13 fault produces a suite that passes against the wrong tree.

## 7. A date literal in this file's tests was a fuse, six days long

**Found by gx10-1's gates282, 2026-10-25**, as four CALENDAR FINDINGS identical
at +30, +180 and +400 days, one of them reading `tests/test_census.py:181
ValueError: substring not found`:
`test_TURNS_COUNTS_EVERY_DECLARED_SOURCE_AND_NAMES_THE_NULL`,
`test_GATES_PRINTS_ITS_KEY_LIST_BEFORE_ITS_COUNTS`,
`test_PRESENCE_COUNTS_BOTH_EVENTS_WITH_THE_RUNGS_TYPE`,
`test_EVENTS_PRINTS_THE_NULL_BUCKET_FIRST`.

**The cause.** The file pinned its query window as literals -- `START, END =
"2026-10-01T00:00:00", "2026-11-01T00:00:00"` and `AT = 2026-10-20` -- while
`Store.append` stamps `ts` from the clock the suite runs under. A shifted run
seeded rows outside the window it then asked for, every subcommand printed no
buckets, and `out.index("$.event")` raised. A calendar fault wearing a parse
error's clothes.

**It was not a test-clock artefact, and this box called it one.** gx10-1
measured the real bound at `origin/main` 2e926865: +6 days 1 passed, **+7 days
4 failed**. The four tests go red under plain `make test` on EVERY receipt on
BOTH boxes from **2026-11-01T00:00:00Z**, six days out. The narrower reading
was this box's and the planning session corrected it; the rule line and
incident are at `0bd859f3`.

**How it got in, in the rule's own words.** 248's receipt was LIGHT, and
test-clock runs only in FULL -- so no gate on this box ever walked the seam the
file introduced. CLAUDE.md already says a `tests/` fix to a clock seam is
proven by `make test-clock` in the worktree and that the LIGHT receipt is
protocol only. The LIGHT receipt was taken and nothing else was.

**The fix: no stamp in the file is written down.** The fixture stamps `now` in
the subject's own clock domain, and the window is read back FROM THE SEEDED
ROWS -- `min`/`max` of `ts` across `turns` and `ledger`, bracketed by a day
either side.

The planning session prescribed `END = now+1d, START = END-31d, AT relative`,
and this box deviated with the reason stated before acting; the deviation was
accepted as the rule's own wording ("derives its day from the row it seeds").
**A window computed from `now` independently of the writer is a SECOND CLOCK
READ**, and two reads can disagree on a slow run or across a boundary second --
which is the trailing-`Z` trap `census.bounds()` exists for in this very tool.
Deriving from the row cannot drift past it by construction. A store with no
rows, and a store that is not there at all, fall back to a window around now,
so the refusal arm still refuses for its own reason rather than for a usage
error in the fixture.

**Seen to fail before it was trusted.** The PRE-FIX file, run at +7 days,
fails exactly the four tests gates282 named; at +400 the same four. The fixed
file passes 17 at +6, +7, +8, +45, +30, +180 and +400.

No ARTEFACTS entry was added. An artefact entry would have recorded that the
suite is expected to fail here, which is the opposite of the repair.

**The proof, from this worktree** (`/home/ryan/build/wt-248clock`, so no other
tree could change under the gate):

    === +30 days ===   OK: the 5 known artefacts and nothing else
    === +180 days ===  OK: the 5 known artefacts and nothing else
    === +400 days ===  OK: the 5 known artefacts and nothing else
    test-clock: no literal in tests/ is inside a window the clock is
      walking towards, out to 400 days.

The verdict is `--check`'s own line, never a `grep -c '^FAILED '`: an anchored
FAILED count reads 5 both when the five known artefacts fail and when five
OTHER tests do.

**Confirmed independently on the other box, which is the reading that matters
for a calendar fix.** gx10-1 ran `tests/test_census.py` in their own rebased
tree at +0, +30 and +400 days and got 17 passed at each, with the clock plugin
asserted as importing from their worktree and not from a stale copy. The fuse
was measured on both boxes before the fix (red on plain `make test` from
2026-11-01, six days out) and the fix is now measured on both boxes after it.
A date fix verified on one box proves only that one box's clock was shifted.

Carried from 246's second receipt, where the same file ran four more times
under the clock gate: `test-clock` OK at +30, +180 and +400 -- "the 5 known
artefacts and nothing else" -- against the landed fix rather than a worktree
copy of it.

## 8. gx10-1, step 3: the first live run — six subcommands, six comparisons

**DONE.** All **six** subcommands the parser declares ran once over the last
seven days (`{turns, gates, presence, window-cost, nightly, events}`, read from
`census.py --help`, not from the brief's list of five), each exit 0, and **six**
of them were compared against an earlier results file's hand-typed read: four
REPRODUCE, one reproduces its ratio and **CONTRADICTS the window its figure was
attributed to**, one is a shape-only reproduction with a fixture on the other
side. Raw output for every run is under `bench/248/` (12 files, 751 lines).

Window: **`[2026-10-22T21:41:03Z, 2026-10-29T21:41:03Z]`**, this box's clock
(`gx10-1`, `Etc/UTC`), read in the same call as the run. Tool run from
`/home/ryan/wt/248-live` with `census.__file__`, `quiet_gate.__file__` and
`window_cost.__file__` all asserted inside the worktree before the first read.
Store opened by the tool as `file:...?mode=ro` through `connect()` — the mode
the brief requires, verified by reading the function, not the docstring.

### 8.1 The tool's own tables (abridged; the full tables are in `bench/248/`)

| subcommand | figure, in the window | denominator | control |
|---|---|---|---|
| `turns` | HIS **200** (`voice` 198, `web` 2); `overheard` 894; the robot's own 128 (`social` 81, `presence` 47); NULL 74 — **1,296** `role='user'` rows | 6,815 `role='user'` all time | preceding interval 942 — **and that figure is wrong, §8.4(A)** |
| `gates` | **1,143** gate rows, 198 admit=1, **945** admit=0, 21 distinct gate strings; 929 refusals at `addressing:overheard` | 489,008 `source='gateway'` rows | 2026-10-24, same clock window: 0 gate rows over 224 gateway rows |
| `presence` | **1,990** `person.enter`, **364** `person.leave`, per hour over 7 days | 336,459 perception rows | **110** of the window's 168 hours carry a row (206 table rows) |
| `window-cost` | **200** of HIS turns; 27 faculty passes eaten at `gates:not-voice` (`reachy-iv` 17, `reachy` 10); ERROR runs also 4 + 3 at two addressing gates | 1,296 bare `role='user'` printed beside it as NOT his | all-time ERROR at that gate **180** over 17,384 `runs` rows |
| `nightly` | **147** legs, all `success` | 1,016 `nightly:%` legs all dates — **1,014 success + 2 abandoned** | the two non-success legs are dated outside any 7-day window |
| `events` | **36** named `$.event` values in the window, **0 NULL**; largest `object.re_mint` 132,754 | 336,459 perception rows | all-time: 42 names, 1,233,876 rows |

Two independent spellings agree where they must: `turns` sums HIS to **200**
through `quiet_gate.RYAN_SOURCES`, and `window-cost` reads **200** through
`window_cost.HIS_SOURCES`, a bare literal in another file; the bare
`role='user'` figure is **1,296** on both paths.

### 8.2 The six comparisons, with both figures

**`turns` — REPRODUCES results 291 §4.1/§4.3.** 291 read the window
`[18:12:15.437Z, 18:56:46.359Z]` by hand as "fourteen turns in 47 minutes".
`census.py turns` over those exact bounds prints **HIS 14** (plus one
`overheard`), i.e. the same 14, from a filter nobody retyped. 291 then
EXCLUDED three of those rows by id (§4.3); the subcommand has no exclusion
column and cannot, so **14 is the population and 10 was 291's analysed n** —
both numbers are right about different questions.

**`gates` — REPRODUCES results 228 §9.1's segment-A row, exactly.** 228's mode
table reads `A 00:04:48–02:16:44 | enforce | 21 gate rows | admit=1 10 |
admit=0 11`. The subcommand over `[2026-10-23T00:04:48Z, 02:16:44Z]` prints
**11** at `addressing:overheard` admit=0 and **7+1+1+1 = 10** admit=1, **21**
in all: 21/10/11 against 21/10/11. One spelling note, not a contradiction:
228's prose says every refusal carried `why=overheard`; the gate row's keys are
`gate` and `reason` (`not addressed to the robot; stored as overheard`) and the
12-key list the subcommand prints first holds **no `why` at all** — 228's
`why` is another row type's key.

**`presence` — the ratio reproduces, the ATTRIBUTION CONTRADICTS, results 228
§9.2.** 228: "Across segment A, **71 of 86** `person.enter` rows carry
`retired_from`". Over segment A as 228's own table bounds it
(`00:04:48–02:16:44`) the store holds **52** enters, **43** with
`retired_from` — 82.7% against 228's 82.6%, so the conclusion ("the count
measures churn, not presence") stands untouched. The 86 is the count over
`[00:04:48, 03:45)` — segments A **and B and C**, the whole night, measured
here four ways: 52/43 at 02:16:44, 59/50 at 02:25:28, **86/71** at 03:45:00,
86/71 at 04:00:00. A sentence wider than its input, and the figure it names is
not segment A's.

**`nightly` — REPRODUCES results 249 §9.** 249: 1,016 `nightly:%` legs, 1,014
`success`, and both repaired legs `abandoned` as of 20:30:28.583Z. Today:
**1,016 legs, 1,014 `success`, 2 `abandoned`, 0 `error`, 0 `timeout`**, the two
being `nightly:people@2026-09-12` and `nightly:becoming@2026-09-28` — 249's
own two rows, in `jobs`, which is where they live and not `state`.

**`window-cost` — the SHAPE reproduces results 195 §4; 282 is ABSENT.** The
brief points at "results 282's window cost section"; 282 has no `window_cost`
output (`grep gates:not-voice 282-*.md` → nothing). What 282 §8.1 calls "the
window and its cost" is a Tier-A-down interval from a receipt, a different
quantity. The landed shape is published in **results 195 §4**, as a
`--self-test` cost line (`1 of HIS turns, 6 faculty pass(es) eaten...`): the
live run prints the same six sections and the same sentence form with live
figures, so this is a shape reproduction and the numbers are not comparable.
The checkable figure is **results 194's** hand-typed all-time control for
193 step 7's exact predicate — `state='ERROR' AND gate='gates:not-voice'`,
**126** on 2026-10-16 (`reachy` 78, `reachy-iv` 48) — which reads **180** here
13 days later: monotone, same predicate, reproduced.

**`events` — REPRODUCES results 272 §17.5.** 272: "the perception `$.event`
census now names **41** events with **0 NULL**", over 979,140 perception rows.
Here, all-time: **42 names, 0 NULL**, over **1,233,876** rows, with every named
figure 272 published up and none down — `person.enter` 8,319 (was 6,726),
`object.re_mint` 344,229 (244,565), `object.enter` 159,678 (131,824),
`gist_call` 54,548 (47,244), `sev_call` 167,906 (130,194). One event name
arrived since 272's read and is not identified here: an ARRIVING instrument,
filed as such.

**Results 300 §12 — ABSENT, by construction, and the reason is one line of
SQL.** 300 arm A's population is the robot's own spoken lines
(`role='assistant' AND session_id='reachy' AND speech_outcome='spoken' AND
spoken_ms>0`, M=2,446, `bench19-speak` and `t21b8` excluded), and §12 measured
those predicates disagreeing on 382 rows. **No subcommand of `census.py` can
reach it:** `turns` is the only one that touches the table and its query is
`where role='user'` (`census.py:145`, blob `49027be2`), so the tool has no read of
`role='assistant'` at all and names neither `speech_outcome` nor `spoken_ms`.
Not a contradiction and not a reproduction — a population the tool does not
cover, filed here so the next worker does not look for it. Relayed figures,
not measured here.

### 8.3 Step 0, re-read on this box: what does not reproduce

**(a) The brief's classifier citation is stale, and so is §1(b)'s correction of
it.** `tools/quiet_gate.py:573-640` (brief) holds task **294**'s
`SERVE_TAIL_DEPTHS` tail-ladder block and the opening of `TURN_SOURCES`, not
the classifier. §1(b) above corrected it to `:648` on 2026-10-25; **today the
callable is `source_bucket` at `:691-701`** (constants `:629-660`,
`UNCLASSIFIED_BUCKET` `:680`), blob `f4be94f4`. A citation right when written,
moved by another commit — the third instance this week, and this time the
moved citation was our own repair of the first one.

**(b) The premise that the tool CALLS the classifier HOLDS, read at the call
and not at the comment.** `census.py` (blob `49027be2`) `:65` imports
`quiet_gate`; `:141-142` prints `qg.RYAN_SOURCES`/`OVERHEARD_SOURCES`/
`ROBOT_SOURCES`; `:152` calls `qg.source_bucket(src)` per row. `grep` for a
`'voice'` or `'web'` literal in `census.py` returns **one hit, in the
docstring** — no fourth spelling.

**(c) "193 step 7 as landed" is TWO CLAUSES SHORT of the rule it serves.**
The brief's step 1 describes `window-cost` as "`model_gateway` errors by tier,
each against the equal-length interval before". The landed
`tools/window_cost.py` (blob `adea0996`) has **neither**: `grep -n
model_gateway tools/window_cost.py` → 0 hits, and `tools/window_receipt.sh` →
0 hits; its controls are **all-time**, by its own §(docstring item 4). So
CLAUDE.md's window-cost rule has three clauses (his turns; ERROR runs by
`runs.gate` and `session_id`; `model_gateway` errors by tier) and
`census.py window-cost` delegates a tool that answers **two of three**. A
worker who closes a window with this subcommand alone has not read the tier
half. OWED, named in §8.5.

**(d) `presence --by rung` has no subject.** Step 1 asks for `person.enter`/
`person.leave` "per hour by rung". The key list over those rows in the window
is **`at, event, identity, key, pid, retired_from`** — six names, **no
`rung`** — so `$.rung` and `json_type($.rung)` print `None` on **100%** of
1,990 + 364 rows. Non-zero control: `rung` is a key on **39** perception rows
in the same window (against `event` on 336,459), so the key exists in the
store and not on these events. The column classifies nothing, and `presence`
is the one subcommand that prints **no key list** (`gates` prints one).

**(e) `bounds()`' stated premise about `ts` is false; its behaviour is right
and more load-bearing than it says.** The docstring says "`ts` is ISO with a
`T` and no zone suffix". Census of the column: **12,378 of 12,378** `turns`
rows end in `Z` **and** carry fractional seconds. Keeping the `Z` on a bound
would therefore drop the whole boundary second (`.` < `Z`), which is exactly
why the strip is correct — the function is right for a reason its own comment
misdescribes.

**(f) Results 282 §8.2's four calendar findings in `tests/test_census.py` are
REPAIRED, not open** (`dfcd8305`, "the census test window is derived from the
rows it seeds"): the eight remaining `2026-` literals are comments and one
string-ordering assertion, no window. Checked because a dated defect entry of
our own is a log, not a present tense.

### 8.4 Three faults in the tool's own output

**(A) `turns`' control is NOT the equal-length interval it says it is.** The
bound is built `datetime(?, ? || ' days')`, which returns a **space-separated**
stamp (`2026-10-15 21:41:03`), and `' '` sorts below `'T'`, so the bound admits
every row from **`2026-10-15T00:00`** onward. The printed control is
**942**; the true preceding 7 days is **812**. The control interval is
7 d 21 h 41 m wide — **+130 rows, +16.0%** — under a line that reads "the
preceding equal interval". The figure is a real count and the sentence is wider
than its input. Cure: `strftime('%Y-%m-%dT%H:%M:%S', ?, ? || ' days')`, or
epoch arithmetic, in the one place `bounds()` already owns.

> **SUPERSEDED IN PART by 308 (gx10-2, 2026-10-29, results
> `docs/results/308-the-census-control-bound.md`).** The defect is repaired:
> the bound is `window_cost.control_bound`, which both tools import, and the
> control prints its two ISO bounds beside its count. Three corrections to
> the paragraph above, derived on gx10-2 from this file's own raw material
> (`bench/248/turns.txt`, params `('2026-10-22T21:41:03', '-7.0')`) and not
> re-taken from the store, which this box does not have: (1) the widened
> interval is 7 d **21 h 41 m 03 s**, 78,063 s, which is **12.91%** more TIME,
> where the **+16.0%** above is in ROWS — the extra slice was busier than the
> window's own average and the two percentages are not the same quantity;
> (2) the widening is always exactly the TIME OF DAY of the true bound, so the
> defect is zero on a window anchored at midnight and 23:59:59 on one anchored
> a second before it — the span, not the figure, is what generalises;
> (3) the **812** has no raw file anywhere in the tree (`bench/248/` holds the
> 942 print and nothing for 812), so the +130 and the +16.0% rest on one
> unrepeated read whose query was not kept. The second instance in the same
> raw material is larger and was not noticed: `bench/248/turns-291-window.txt`
> asks for a **44 m 31 s** control and gets **18 h 12 m 15 s**, **24.5x** too
> wide, printing 126 against the 15 rows in the window itself.


**(B) The window is half-open in five subcommands and CLOSED in the sixth.**
`census.py` reads `ts >= lo AND ts < hi`; the delegated `window_cost.read`
reads `ts >= lo AND ts <= hi`. Two conventions behind one `--start/--end` pair:
at most one row on this window, and a silent off-by-one on a bound chosen to
sit on a row.

**(C) `presence` cannot be read as arrivals, and the discriminator is on the
row it already selects.** 1,990 `person.enter` in the window = **1,783 with
`retired_from`** (track re-keys) + **207** without; `person.leave` 364 = 17 +
347. The subcommand prints the 1,990 and not the split, although
`retired_from` is one of the six keys on the row. Any presence claim built from
this output is a churn count, and 228 §9.2 is the precedent.

**(D) `events`' NULL bucket prints first and is EMPTY for `$.event`, while the
`$.kind` half beside it is 96% NULL.** `$.event`: 0 of 336,459 in-window and 0
of 1,233,876 all-time, so the ordering clause the brief asked for is
**untested against live data on this source** — a correct instrument with no
subject here. `$.kind` on the same rows: `(NULL or absent)` **325,881 of
336,459 = 96.9%** in-window (1,184,766 of 1,233,876 = 96.0% all-time), i.e.
the `$.kind` half classifies **3.1%** of its input and by the repo's own rule
has classified nothing; its second bucket is a blank string on 3,306 rows.

### 8.5 The phantom turn, counted and named

`2026-10-29T18:40:25.984Z` is a `role='user'`, `source='voice'` row with
`speaker`, `speech_outcome`, `spoken_ms` and `chunks` all NULL, `text` 9
characters and a `run_id` — results 291 §4.3 and 301 identify it as a
second-pass turn invented over 2.944 s of silence. **Every source-based census
counts it**: it is 1 of the **41** `voice` rows on 2026-10-29, 1 of the **200**
HIS turns in the 7-day window, and 1 of the **14** in 291's window. `turns` has
no column that separates it, so a per-day HIS figure from this tool is
inflated by one row on that day and the inflation is invisible in the output.
Relayed from the orchestrator as context and not measured here: readings of
"13 voice since 18:12:15.437Z" and "12 since 20:27:30.959Z"; the same anchors
read **31** and **17** at 21:40Z, so those were reads on a still-filling
population and are not comparable to a bounded census.

### 8.6 Reads this tool cannot do, found by needing them

1. `model_gateway` errors by tier for a window — clause 3 of the window-cost
   rule, absent from `window_cost.py` and from `window_receipt.sh` (§8.3c).
   **CLOSED by 308 (gx10-2, 2026-10-29):** `window_cost.read` prints the tier
   table with an equal-length control immediately before the window, the
   double-encoded `json` unwrapped and `json_type(json)` printed as the
   control for that shape, the plan pinned on `ledger_source_ts`;
   `window_receipt.sh` prints the whole output, so its cost line carries it
   with no change there. The phrase "193 step 7 as landed" is corrected where
   this repo states it as fact (`tools/census.py`'s header and its
   `window-cost` banner): it named a landing and was read as naming the rule.
2. `person.enter` split by `retired_from` — arrivals against re-keys (§8.4(C)).
3. An all-time figure without inventing bounds: every subcommand requires
   `--start/--end`, so all-time is spelled `2000-01-01..2030-01-01` (used in
   §8.2 to meet 272's table). A `--all-time` flag would stop that guess.
4. `runs` ERROR by `session_id` **all time** — `window-cost`'s session split is
   windowed, so 194's `reachy` 78 / `reachy-iv` 48 could only be compared on
   the total, not the split.
5. `nightly`'s window is the **date in the key** (`substr(key,-10)`, a date on
   1,016 of 1,016 legs), never `last_start`/`last_end`: `--start/--end` mean
   the leg's target date and not when it ran, which is why both `abandoned`
   legs (2026-09-12, 2026-09-28) are invisible to every 7-day window and only
   the all-time denominator carries 249's finding.

### 8.7 What step 3 leaves owed

1. **The `datetime()` control bound** (§8.4(A)) — a one-line fix in `bounds()`'s
   file, wanted with an arm that asserts the control's own span.
2. **The tier clause** (§8.3c) — either `window_cost.py` grows the
   `model_gateway`-by-tier read, or the rule and the brief stop claiming it is
   landed. gx10-2 owns that file.
3. **`presence`'s `retired_from` split and key list** (§8.3(d), §8.4(C)).
4. **`--all-time`, and one boundary convention** (§8.4(B), §8.6.3).
5. Not owed, recorded: the three spellings of `("voice","web")` remain three
   (§1 above); this run confirmed they still agree, at 200.

### 8.8 Provenance

**One correction made before the push, in this file about instruments:** the
`presence` control cell in §8.1 first read "non-zero in 180 hours", a figure I
had not measured. Re-derived: **110 distinct hours** of the window's 168 carry
a `person.enter`/`person.leave` row, and the tool's table is 206 rows. The
pattern is the one this task exists to end — a control sentence written from
the shape of the output instead of from a query.

Measured here on gx10-1 unless marked. Tool and callees read from
`/home/ryan/wt/248-live` at `5ed8290c`, blobs `49027be2` (census.py),
`f4be94f4` (quiet_gate.py), `adea0996` (window_cost.py). Every store read
read-only (`file:...?mode=ro`); **checked, since the brief says another open
mode would be a finding**: `census.py:83` and `window_cost.py:66`/`:188` are
URI read-only, and the one writable `sqlite3.connect(db)` in either file is
`window_cost.py:164`, inside `self_test()` on a `tempfile.TemporaryDirectory`
fixture — it cannot reach the live store. No `Store.open`; every `ledger` query carries
an explicit `source=`; nothing printed a `json` column, a `curiosity.` key, a
transcript or a partial. Store `~/.local/share/hexapod/hexapod.db`. Nothing was
restarted, muted or spoken to. Figures from earlier results files are quoted
from those files and re-derived here where a re-derivation was possible.
**Deviation:** this file now holds 573 lines across two boxes' parts; this box's
section is 237 of them, over the 300-line budget only in the file's total and gx10-2's part is not
rewritten.
