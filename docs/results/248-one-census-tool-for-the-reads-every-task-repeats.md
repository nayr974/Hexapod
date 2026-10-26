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
